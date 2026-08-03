#!/usr/bin/env python3
"""scatter_09 — supplier frontier vs reliability (stdlib only). Reads zzz_scatter_09_package_re.json."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_09_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_09"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_09"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "frontier_collapse",
    "optional_event_perturbation",
]

MINERAL_TYPES = [
    "pegmatite_hardrock",
    "laterite_tropical",
    "brine_salar",
    "recycled_cathode",
    "spodumene_concentrate",
    "clay_ion_exchange",
    "deep_sea_nodule",
]

# Target shares (sum ~1.0); peg dominates frontier; brine+recycled >= 0.30
TYPE_WEIGHTS: Dict[str, float] = {
    "pegmatite_hardrock": 0.30,
    "laterite_tropical": 0.12,
    "brine_salar": 0.18,
    "recycled_cathode": 0.15,
    "spodumene_concentrate": 0.11,
    "clay_ion_exchange": 0.09,
    "deep_sea_nodule": 0.05,
}

STAGE_LABELS = {
    "before_event_1": "Before Event 1",
    "in_event_1": "During Event 1",
    "after_event_1": "After Event 1",
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def pearson_r(xs: List[float], ys: List[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs) / max(1, len(xs) - 1))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys) / max(1, len(ys) - 1))
    if sx < 1e-9 or sy < 1e-9:
        return 0.0
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(1, len(xs) - 1)
    return max(-1.0, min(1.0, cov / (sx * sy)))


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def pick_stage(rng: random.Random, scenario_mode: str) -> str:
    if scenario_mode == "optional_event_perturbation":
        r = rng.random()
        if r < 0.19:
            return "in_event_1"
        if r < 0.55:
            return "before_event_1"
        return "after_event_1"
    r = rng.random()
    if r < 0.12:
        return "in_event_1"
    if r < 0.48:
        return "before_event_1"
    return "after_event_1"


def sample_tonnage(rng: random.Random, mtype: str) -> float:
    if mtype in ("pegmatite_hardrock", "laterite_tropical"):
        u = rng.random()
        base = 600 + (u**0.52) * 7800
        return clamp(base + rng.gauss(0, 420), 50.0, 8500.0)
    if mtype == "brine_salar":
        return clamp(rng.uniform(400, 7800) + rng.gauss(0, 300), 50.0, 8500.0)
    if mtype == "recycled_cathode":
        return clamp(rng.uniform(200, 7200) + rng.gauss(0, 280), 50.0, 8500.0)
    return clamp(rng.uniform(300, 8200) + rng.gauss(0, 400), 50.0, 8500.0)


def build_one_record(
    rng: random.Random,
    seq: int,
    mtype: str,
    scenario_mode: str,
) -> Dict[str, Any]:
    t = sample_tonnage(rng, mtype)
    stage = pick_stage(rng, scenario_mode)
    in_ev = stage == "in_event_1" and mtype in ("pegmatite_hardrock", "laterite_tropical")

    # Efficiency (accepted_cells_per_ton)
    if mtype == "pegmatite_hardrock":
        eff = 6200 + 0.00035 * max(0.0, t - 1200) ** 1.08 + rng.gauss(0, 520)
        eff = clamp(eff, 5200, 9800)
    elif mtype == "laterite_tropical":
        eff = 5600 + 0.00028 * max(0.0, t - 1000) ** 1.05 + rng.gauss(0, 480)
        eff = clamp(eff, 4800, 9600)
    elif mtype == "brine_salar":
        eff = 3600 + rng.gauss(0, 700) + 0.00005 * t
        eff = clamp(eff, 1200, 7600)
    elif mtype == "recycled_cathode":
        eff = 3200 + rng.gauss(0, 650) + 0.00006 * t
        eff = clamp(eff, 1200, 7200)
    elif mtype == "spodumene_concentrate":
        eff = 4200 + rng.gauss(0, 900) + 0.00012 * t
        eff = clamp(eff, 1200, 8800)
    elif mtype == "clay_ion_exchange":
        eff = 3800 + rng.gauss(0, 850) + 0.00008 * t
        eff = clamp(eff, 1200, 8200)
    else:  # deep_sea_nodule
        eff = 3000 + rng.gauss(0, 800)
        eff = clamp(eff, 1200, 7800)

    # Reliability (month_to_month_yield_variation)
    if mtype == "pegmatite_hardrock":
        var = 26 + 0.0021 * (t - 400) + rng.gauss(0, 3.8)
        if t > 5000:
            var += 0.0015 * (t - 5000) + rng.gauss(0, 2.2)
        if in_ev:
            var += rng.uniform(2.5, 9.0)
        var = clamp(var, 28.0, 47.0)
    elif mtype == "laterite_tropical":
        var = 22 + 0.0016 * (t - 400) + rng.gauss(0, 3.5)
        if in_ev:
            var += rng.uniform(1.5, 7.0)
        var = clamp(var, 18.0, 44.0)
    elif mtype == "brine_salar":
        var = rng.gauss(8.0, 2.0)
        var = clamp(var, 4.0, 12.0)
    elif mtype == "recycled_cathode":
        var = rng.gauss(5.2, 1.6)
        var = clamp(var, 2.0, 9.0)
    elif mtype == "spodumene_concentrate":
        var = 14 + rng.gauss(0, 4.0)
        var = clamp(var, 6.0, 32.0)
    elif mtype == "clay_ion_exchange":
        var = 16 + rng.gauss(0, 5.0)
        var = clamp(var, 8.0, 38.0)
    else:
        var = 12 + rng.gauss(0, 4.5)
        var = clamp(var, 6.0, 28.0)

    # Blending & rejection
    if mtype == "recycled_cathode":
        blend = clamp(rng.uniform(80.0, 98.0), 12.0, 98.0)
    elif mtype == "brine_salar":
        blend = clamp(70 + rng.gauss(0, 10), 12.0, 98.0)
    elif mtype == "pegmatite_hardrock":
        blend = clamp(110 - var * 1.15 + rng.gauss(0, 5), 12.0, 85.0)
    else:
        blend = clamp(85 - var * 0.9 + rng.gauss(0, 6), 12.0, 96.0)

    rej = int(clamp(rng.gauss(4.0, 3.0) + (var / 47.0) * 10 + (t / 8500.0) * 4, 0.0, 23.0))
    if in_ev:
        rej = int(clamp(rej * 1.45 + rng.uniform(1, 5), 0.0, 23.0))

    # Contract share: larger on frontier types
    if mtype in ("pegmatite_hardrock", "laterite_tropical") and t > 4200 and eff > 6800:
        cs = rng.uniform(48.0, 94.0)
    elif mtype == "recycled_cathode":
        cs = rng.uniform(8.0, 55.0)
    else:
        cs = rng.uniform(3.0, 88.0)
    cs = clamp(cs, 3.0, 94.0)

    rid = f"SUP-MON-{seq:04d}"
    return {
        "record_id": rid,
        "observation_unit": "supplier_month",
        "delivered_tonnage": round(t, 2),
        "accepted_cells_per_ton": round(eff, 2),
        "month_to_month_yield_variation": round(var, 2),
        "mineral_source_type": mtype,
        "contract_share": round(cs, 2),
        "rejection_spike_count": rej,
        "blending_consistency_score": round(blend, 2),
        "stage_code": stage,
        "stage_label": STAGE_LABELS[stage],
    }


def allocate_counts(n_target: int, rng: random.Random) -> Dict[str, int]:
    raw = {k: TYPE_WEIGHTS[k] * n_target for k in MINERAL_TYPES}
    counts = {k: max(50, int(raw[k])) for k in MINERAL_TYPES}
    diff = n_target - sum(counts.values())
    order = sorted(MINERAL_TYPES, key=lambda x: -TYPE_WEIGHTS[x])
    i = 0
    while diff != 0 and i < 5000:
        k = order[i % len(order)]
        if diff > 0:
            counts[k] += 1
            diff -= 1
        elif counts[k] > 50:
            counts[k] -= 1
            diff += 1
        i += 1
    return counts


def build_records(rng: random.Random, scenario_mode: str, n_target: int) -> List[Dict[str, Any]]:
    counts = allocate_counts(n_target, rng)
    records: List[Dict[str, Any]] = []
    seq = 0
    for mtype in MINERAL_TYPES:
        for _ in range(counts[mtype]):
            seq += 1
            records.append(build_one_record(rng, seq, mtype, scenario_mode))
    rng.shuffle(records)
    return records


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_m: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_m[r["mineral_source_type"]].append(r)

    for mtype, rows in by_m.items():
        effs = sorted(float(x["accepted_cells_per_ton"]) for x in rows)
        vars_ = sorted(float(x["month_to_month_yield_variation"]) for x in rows)
        med_eff = statistics.median(effs)
        n = len(rows)
        for r in rows:
            ev = float(r["accepted_cells_per_ton"])
            vv = float(r["month_to_month_yield_variation"])
            r["efficiency_vs_source_median"] = round(ev - med_eff, 3)
            rank_v = sum(1 for v in vars_ if v < vv)
            tie_v = sum(1 for v in vars_ if v == vv)
            r["variation_percentile_in_source"] = round((rank_v + 0.5 * tie_v) / max(1, n) * 100.0, 2)

    order_cs = sorted(range(len(records)), key=lambda i: records[i]["contract_share"])
    for rank_pos, idx in enumerate(order_cs):
        records[idx]["contract_share_rank"] = rank_pos + 1


def validate(records: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    def med(mtype: str, field: str) -> float:
        sub = [float(r[field]) for r in records if r["mineral_source_type"] == mtype]
        return statistics.median(sub) if sub else 0.0

    def var_var(mtype: str) -> float:
        sub = [float(r["month_to_month_yield_variation"]) for r in records if r["mineral_source_type"] == mtype]
        if len(sub) < 3:
            return 0.0
        return statistics.pvariance(sub)

    peg_e, brine_e = med("pegmatite_hardrock", "accepted_cells_per_ton"), med("brine_salar", "accepted_cells_per_ton")
    if peg_e <= brine_e + 200:
        errs.append("pegmatite efficiency median must exceed brine_salar by margin")

    peg_v, brine_v = med("pegmatite_hardrock", "month_to_month_yield_variation"), med("brine_salar", "month_to_month_yield_variation")
    if peg_v <= brine_v + 8:
        errs.append("pegmatite variation median must exceed brine_salar")

    vv_peg, vv_brine = var_var("pegmatite_hardrock"), var_var("brine_salar")
    if vv_brine < 1e-6 or vv_peg < 2.0 * vv_brine:
        errs.append("pegmatite variation variance should be >= 2x brine")

    peg = [r for r in records if r["mineral_source_type"] == "pegmatite_hardrock"]
    if len(peg) >= 30:
        tx = [float(r["delivered_tonnage"]) for r in peg]
        ty = [float(r["month_to_month_yield_variation"]) for r in peg]
        if pearson_r(tx, ty) < 0.08:
            errs.append("pegmatite tonnage vs variation correlation too weak")

    br = [r for r in records if r["mineral_source_type"] == "brine_salar"]
    if len(br) >= 30:
        bx = [float(r["delivered_tonnage"]) for r in br]
        byy = [float(r["month_to_month_yield_variation"]) for r in br]
        if abs(pearson_r(bx, byy)) > 0.22:
            errs.append("brine tonnage vs variation should be near-flat")

    recy = [r for r in records if r["mineral_source_type"] == "recycled_cathode"]
    if recy:
        mv = statistics.median(float(r["month_to_month_yield_variation"]) for r in recy)
        mb = statistics.fmean(float(r["blending_consistency_score"]) for r in recy)
        if mv > 9.5:
            errs.append("recycled_cathode median variation too high")
        if mb < 80.0:
            errs.append("recycled_cathode mean blending too low")

    # Frontier density: upper-right dominated by pegmatite + laterite
    ur = [
        r
        for r in records
        if float(r["delivered_tonnage"]) > 4000 and float(r["accepted_cells_per_ton"]) > 7000
    ]
    if ur:
        top2 = sum(1 for r in ur if r["mineral_source_type"] in ("pegmatite_hardrock", "laterite_tropical"))
        if top2 / len(ur) < 0.52:
            errs.append("upper-right quadrant not dominated by frontier source types")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

    for mtype in MINERAL_TYPES:
        c = sum(1 for r in records if r["mineral_source_type"] == mtype)
        if c < 50:
            errs.append(f"subgroup {mtype} count {c} < 50")

    return len(errs) == 0, errs


def build_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    derived_seed: int,
    seed_id: str,
    instance_index: int,
    scenario_mode: str,
    profile: Dict[str, Any],
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    title = str(theme.get("title") or "Supplier frontier (scatter)")
    scenario = str(theme.get("scenario") or "")

    peg = [r for r in records if r["mineral_source_type"] == "pegmatite_hardrock"]
    br = [r for r in records if r["mineral_source_type"] == "brine_salar"]
    peg_med_eff = statistics.median(float(r["accepted_cells_per_ton"]) for r in peg) if peg else 0.0
    br_med_var = statistics.median(float(r["month_to_month_yield_variation"]) for r in br) if br else 0.0

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "visible_frontier_sources": ["pegmatite_hardrock", "laterite_tropical"],
        "hidden_stability_sources": ["brine_salar", "recycled_cathode"],
        "pegmatite_median_efficiency": round(peg_med_eff, 2),
        "brine_median_variation": round(br_med_var, 2),
        **profile,
    }

    ts = package.get("theme_spec") or {}
    field_roles = {
        "x_field": "delivered_tonnage",
        "y_field": "accepted_cells_per_ton",
        "group_by_field": "mineral_source_type",
        "size_field": "contract_share",
        "tooltip_contract": ts.get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": ts.get("series_configuration") or {},
        "metric_pairs": ts.get("metric_pairs") or {},
    }

    instance_id = f"{THEME_SLUG}_{seed_id}_{instance_index:04d}_{derived_seed}"

    return {
        "instance_id": instance_id,
        "theme_id": THEME_SLUG,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_SLUG,
        "theme_package_id": package.get("theme_package_id") or PACKAGE_THEME_ID,
        "title": title,
        "scenario": scenario,
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": derived_seed,
        "variation_profile": profile,
        "applied_mechanisms": [
            "subgroup_slope_variation",
            "masking_effect",
            "heteroskedastic_variance",
            "sparse_high_risk_minority",
        ],
        "applied_events": ["ore_blend_disruption"] if scenario_mode == "optional_event_perturbation" else [],
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "accepted_cells_per_ton",
        "alternative_metrics": ["month_to_month_yield_variation"],
        "payload": {"kind": "tabular", "records": records},
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def parse_seed_plan_count(arg: Optional[str]) -> int:
    if not arg:
        return len(RECOMMENDED_SEEDS)
    m = re.match(r"^(\d+)$", arg.strip())
    return int(m.group(1)) if m else len(RECOMMENDED_SEEDS)


def main() -> int:
    ap = argparse.ArgumentParser(description="scatter_09 tabular data generator")
    ap.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    ap.add_argument("--output", type=Path, default=None, help="Output file or directory")
    ap.add_argument("--seed", type=int, default=None, help="Override base seed for single run")
    ap.add_argument("--count", type=int, default=1, help="Number of instances (single mode)")
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", nargs="?", const="10", help="Emit all recommended seeds (10)")
    args = ap.parse_args()

    package_path = args.package
    if not package_path.is_file():
        print(f"[error] package not found: {package_path}", file=sys.stderr)
        return 1

    package = load_json(package_path)
    out_base = args.output or DEFAULT_OUT_DIR

    if args.seed_plan is not None:
        n_seeds = parse_seed_plan_count(args.seed_plan)
        seeds = RECOMMENDED_SEEDS[:n_seeds]
        ok_n = 0
        for i, ds in enumerate(seeds):
            seed_label = f"seed{i + 1:02d}"
            out_path = out_base if out_base.suffix.lower() == ".json" else out_base / f"{THEME_SLUG}_{seed_label}.json"
            if out_path.is_file() and not args.overwrite:
                print(f"[skip] {out_path.name} (use --overwrite)")
                continue
            scenario_mode = SCENARIO_MODES[i % len(SCENARIO_MODES)]
            profile = {
                "seed_index": i + 1,
                "recommended_seed": ds,
                "primary_mode": scenario_mode,
            }
            for attempt in range(22):
                rng = random.Random(ds + attempt * 9973)
                n_target = 1100 + (ds % 301)
                records = build_records(rng, scenario_mode, n_target)
                compute_derived(records)
                good, errs = validate(records)
                if good:
                    payload = build_payload(package, records, ds, seed_label, args.instance_index, scenario_mode, profile)
                    write_json(out_path, payload)
                    print(f"[ok] {out_path} ({len(records)} points)")
                    ok_n += 1
                    break
                if attempt == 21:
                    print(f"[error] {seed_label} failed: {errs}", file=sys.stderr)
        print(json.dumps({"ok": ok_n, "total": len(seeds)}, ensure_ascii=False))
        return 0 if ok_n == len(seeds) else 1

    base = args.seed if args.seed is not None else RECOMMENDED_SEEDS[0]
    count = max(1, args.count)
    out_arg = args.output
    if out_arg and out_arg.suffix.lower() == ".json":
        out_dir = out_arg.parent
        force_single_name = out_arg.name if count == 1 else None
    else:
        out_dir = out_arg or DEFAULT_OUT_DIR
        force_single_name = None
    out_dir.mkdir(parents=True, exist_ok=True)

    for k in range(count):
        derived = base + k * 131
        scenario_mode = SCENARIO_MODES[k % len(SCENARIO_MODES)]
        profile = {"seed_index": k + 1, "recommended_seed": derived, "primary_mode": scenario_mode}
        fname = force_single_name or seed_filename(THEME_SLUG, f"seed_{k+1:02d}", k + 1)
        out_path = out_dir / fname
        if out_path.is_file() and not args.overwrite:
            print(f"[skip] {out_path}")
            continue
        done = False
        errs: List[str] = []
        for attempt in range(22):
            rng = random.Random(derived + attempt * 7919)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target)
            compute_derived(records)
            good, errs = validate(records)
            if good:
                payload = build_payload(
                    package,
                    records,
                    derived,
                    f"seed{k + 1:02d}",
                    args.instance_index + k,
                    scenario_mode,
                    profile,
                )
                write_json(out_path, payload)
                print(f"[ok] {out_path}")
                done = True
                break
        if not done:
            print(f"[error] failed validation: {errs}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
