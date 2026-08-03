#!/usr/bin/env python3
"""scatter_07 — pressure-output variance fan (stdlib only). Reads zzz_scatter_07_package_re.json."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_07_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_07"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_07"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "threshold_regime_split",
    "optional_event_perturbation",
]

RESINS = [
    "polypropylene_std",
    "polyamide_66",
    "abs_blend",
    "pet_g",
    "hdpe_recycled",
    "polycarbonate_clear",
]
UNSTABLE = {"polyamide_66", "abs_blend"}
STABLE = {"polypropylene_std", "hdpe_recycled"}
MID_GRADES = {"pet_g", "polycarbonate_clear"}

REGIME_DISPLAY = {
    "stable_low_pressure": "Stable low pressure",
    "transition_zone": "Transition zone",
    "unstable_high_pressure": "Unstable high pressure",
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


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


def threshold_bar(derived_seed: int) -> float:
    """~28 bar with per-seed jitter (about ±2 bar across the seed list)."""
    return 26.0 + float((derived_seed // 3) % 9) * 0.5  # 26.0 .. 30.0 step 0.5


def assign_regime(p: float, rng: random.Random) -> str:
    if p < 22.5 + rng.uniform(-0.4, 0.4):
        return "stable_low_pressure"
    if p <= 33.0 + rng.uniform(-0.6, 0.6):
        return "transition_zone"
    return "unstable_high_pressure"


def sample_pressure(rng: random.Random, scenario_mode: str) -> float:
    r = rng.random()
    if scenario_mode == "threshold_regime_split" and r < 0.42:
        return clamp(rng.uniform(24.0, 32.0), 8.0, 42.0)
    if r < 0.58:
        return clamp(rng.uniform(8.0, 29.0), 8.0, 42.0)
    return clamp(rng.uniform(18.0, 42.0), 8.0, 42.0)


def grade_bias_output(resin: str, p: float, th: float) -> float:
    if resin == "polyamide_66":
        return 55.0 + 2.2 * max(0.0, p - th)
    if resin == "abs_blend":
        return 38.0 + 1.4 * max(0.0, p - th)
    if resin == "polypropylene_std":
        return 8.0 + 0.35 * (p - 8.0)
    if resin == "hdpe_recycled":
        return 5.0 + 0.28 * (p - 8.0)
    if resin == "pet_g":
        return 18.0 + 0.55 * (p - 20.0)
    return 22.0 + 0.5 * (p - 15.0)  # polycarbonate_clear


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
    th: float,
) -> List[Dict[str, Any]]:
    weights = {
        "polyamide_66": 1.25,
        "abs_blend": 1.1,
        "polypropylene_std": 1.15,
        "hdpe_recycled": 1.0,
        "pet_g": 1.05,
        "polycarbonate_clear": 1.0,
    }
    tw = sum(weights.values())
    counts = {g: max(35, int(n_target * weights[g] / tw)) for g in RESINS}
    diff = n_target - sum(counts.values())
    order = sorted(RESINS, key=lambda x: -weights[x])
    i = 0
    while diff != 0 and i < 2000:
        k = order[i % len(order)]
        if diff > 0:
            counts[k] += 1
            diff -= 1
        elif counts[k] > 35:
            counts[k] -= 1
            diff += 1
        i += 1

    base_day = date(2024, 1, 10)
    records: List[Dict[str, Any]] = []
    seq = 0

    for resin in RESINS:
        for _ in range(counts[resin]):
            seq += 1
            p = sample_pressure(rng, scenario_mode)
            regime = assign_regime(p, rng)

            slope_base = (890.0 - 120.0) / (42.0 - 8.0)
            mean_line = 120.0 + (p - 8.0) * slope_base * 0.78 + grade_bias_output(resin, p, th)

            pre = p <= th
            if resin in UNSTABLE:
                if pre:
                    sig = 20.0 + rng.uniform(0, 9)
                else:
                    sig = 36.0 + (p - th) * 7.2 + rng.uniform(12, 48)
                    if scenario_mode.endswith("perturbation") and rng.random() < 0.08:
                        sig *= 1.35
            elif resin in STABLE:
                if pre:
                    sig = 14.0 + rng.uniform(0, 8)
                else:
                    sig = 14.0 + (p - th) * 1.05 + rng.uniform(0, 7)
            else:
                if pre:
                    sig = 18.0 + rng.uniform(0, 9)
                else:
                    sig = 22.0 + (p - th) * 2.8 + rng.uniform(4, 18)

            noise = rng.gauss(0.0, sig)
            out = mean_line + noise

            if p > 34 and resin in UNSTABLE and rng.random() < 0.12:
                out -= rng.uniform(120, 320)
            if scenario_mode == "subgroup_conflict" and resin in MID_GRADES and 26 <= p <= 34:
                out += rng.gauss(0, 35)

            out = clamp(out, 120.0, 890.0)

            d_base = 0.75 + 0.095 * (p - 8.0) + rng.gauss(0, 0.45)
            if resin in UNSTABLE and p > th:
                d_base += 2.8 + (p - th) * 0.42 + abs(noise) * 0.018
                if p > 30:
                    d_base += rng.uniform(2, 6)
            elif resin in STABLE:
                d_base += rng.gauss(0, 0.35)
                if p > th:
                    d_base += (p - th) * 0.06

            d_base += max(0.0, (sig - 25.0) * 0.04)
            defect = clamp(d_base + rng.gauss(0, 0.85), 0.3, 14.2)

            die = clamp(rng.gauss(38.0, 14.0), 12.0, 68.0)
            melt_spread = clamp(rng.gauss(11.0, 5.5), 2.0, 28.0)
            if not pre and resin in UNSTABLE:
                melt_spread = clamp(melt_spread + rng.uniform(2, 10), 2.0, 28.0)

            day_off = rng.randint(0, 89)
            run_dt = base_day + timedelta(days=day_off)
            ts = f"{run_dt.isoformat()}T{rng.randint(6,22):02d}:{rng.randint(0,59):02d}:00"

            rid = f"RUN-{seq:05d}"
            records.append(
                {
                    "record_id": rid,
                    "nozzle_pressure": round(p, 3),
                    "output_kg_per_hour": round(out, 3),
                    "dimensional_deviation_rate": round(defect, 3),
                    "resin_grade": resin,
                    "die_width": round(die, 3),
                    "melt_temperature_spread": round(melt_spread, 3),
                    "regime_label": regime,
                    "run_timestamp": ts,
                }
            )

    rng.shuffle(records)
    return records


def pressure_bin(p: float, width: float = 4.0) -> int:
    return int((p - 8.0) // width)


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_grade: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_grade[str(r["resin_grade"])].append(r)

    for grade, rows in by_grade.items():
        ps = sorted(float(x["nozzle_pressure"]) for x in rows)
        n = len(rows)
        for r in rows:
            p = float(r["nozzle_pressure"])
            rank = sum(1 for v in ps if v < p)
            tie = sum(1 for v in ps if v == p)
            pct = (rank + 0.5 * tie) / max(1, n) * 100.0
            r["pressure_percentile"] = round(pct, 2)

    cell_medians: Dict[Tuple[str, int], float] = {}
    cell_groups: Dict[Tuple[str, int], List[float]] = defaultdict(list)
    for r in records:
        g = str(r["resin_grade"])
        b = pressure_bin(float(r["nozzle_pressure"]))
        cell_groups[(g, b)].append(float(r["output_kg_per_hour"]))
    for k, vals in cell_groups.items():
        cell_medians[k] = statistics.median(vals)

    band_groups: Dict[int, List[Tuple[float, int]]] = defaultdict(list)
    for i, r in enumerate(records):
        b2 = int((float(r["nozzle_pressure"]) - 8.0) // 2.0)
        band_groups[b2].append((float(r["dimensional_deviation_rate"]), i))

    rank_maps: Dict[int, List[int]] = {}
    for b2, arr in band_groups.items():
        sorted_idx = [i for _, i in sorted(arr, key=lambda x: x[0])]
        rank_maps[b2] = sorted_idx

    idx_in_band: Dict[int, Dict[int, int]] = {}
    for b2, order in rank_maps.items():
        idx_in_band[b2] = {idx: pos + 1 for pos, idx in enumerate(order)}

    for i, r in enumerate(records):
        g = str(r["resin_grade"])
        b = pressure_bin(float(r["nozzle_pressure"]))
        med = cell_medians.get((g, b), float(r["output_kg_per_hour"]))
        r["output_vs_grade_median"] = round(float(r["output_kg_per_hour"]) - med, 3)
        b2 = int((float(r["nozzle_pressure"]) - 8.0) // 2.0)
        rm = idx_in_band.get(b2, {})
        r["variance_zone_indicator"] = rm.get(i, 1)
        rl = str(r.get("regime_label") or "")
        r["regime_label_display"] = REGIME_DISPLAY.get(rl, rl.replace("_", " ").title())


def validate(records: List[Dict[str, Any]], th: float) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    xs = [float(r["nozzle_pressure"]) for r in records]
    ys = [float(r["output_kg_per_hour"]) for r in records]
    if pearson_r(xs, ys) < 0.08:
        errs.append("aggregate correlation too low")

    post = [r for r in records if float(r["nozzle_pressure"]) > th]
    unst_post = [r for r in post if r["resin_grade"] in UNSTABLE]
    stab_post = [r for r in post if r["resin_grade"] in STABLE]

    if len(unst_post) > 80 and len(stab_post) > 80:
        vu = [float(r["output_kg_per_hour"]) for r in unst_post]
        vs = [float(r["output_kg_per_hour"]) for r in stab_post]
        if len(vu) > 2 and len(vs) > 2:
            su = statistics.pstdev(vu)
            ss = statistics.pstdev(vs)
            if su < ss * 1.45:
                errs.append("unstable post-threshold variance not wide enough vs stable")

    hi_pa = [r for r in records if r["resin_grade"] == "polyamide_66" and float(r["nozzle_pressure"]) > 32.0]
    hi_pp = [r for r in records if r["resin_grade"] == "polypropylene_std" and float(r["nozzle_pressure"]) > 32.0]
    if hi_pa and hi_pp:
        if statistics.fmean(float(r["output_kg_per_hour"]) for r in hi_pa) < statistics.fmean(
            float(r["output_kg_per_hour"]) for r in hi_pp
        ):
            errs.append("polyamide_66 should lead mean output at high pressure")

    crit_u = [
        r
        for r in records
        if r["resin_grade"] in UNSTABLE and float(r["nozzle_pressure"]) > max(th, 27.5)
    ]
    if crit_u:
        hi_def = sum(1 for r in crit_u if float(r["dimensional_deviation_rate"]) >= 8.0)
        if hi_def / len(crit_u) < 0.28:
            errs.append("unstable high-pressure defect rate concentration too low")

    trans = [r for r in records if 24.0 <= float(r["nozzle_pressure"]) <= 32.0]
    grades_in_trans = {str(r["resin_grade"]) for r in trans}
    if len(grades_in_trans) < len(RESINS):
        errs.append("transition band missing some resin grades")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

    unst_thr = [r for r in records if r["resin_grade"] in UNSTABLE and float(r["nozzle_pressure"]) > th + 0.5]
    stab_thr = [r for r in records if r["resin_grade"] in STABLE and float(r["nozzle_pressure"]) > th + 0.5]
    if len(unst_thr) > 50 and len(stab_thr) > 50:
        du = [float(r["dimensional_deviation_rate"]) for r in unst_thr]
        ds = [float(r["dimensional_deviation_rate"]) for r in stab_thr]
        if statistics.fmean(du) < statistics.fmean(ds) * 1.25:
            errs.append("defect gap unstable vs stable post-threshold too small")

    return len(errs) == 0, errs


def build_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    derived_seed: int,
    seed_id: str,
    instance_index: int,
    scenario_mode: str,
    profile: Dict[str, Any],
    th: float,
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    title = str(theme.get("title") or "Scatter")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["nozzle_pressure"]) for r in records]
    ys = [float(r["output_kg_per_hour"]) for r in records]

    pa_hi = [r for r in records if r["resin_grade"] == "polyamide_66" and float(r["nozzle_pressure"]) > th]
    pp_hi = [r for r in records if r["resin_grade"] == "polypropylene_std"]

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "pressure_threshold_bar": round(th, 2),
        "default_visible_leader_grade": "polyamide_66",
        "hidden_reliable_grade": "polypropylene_std",
        "high_risk_grade": "abs_blend",
        "aggregate_correlation_r": round(pearson_r(xs, ys), 4),
        "mean_output_polyamide_high_p": round(
            statistics.fmean(float(r["output_kg_per_hour"]) for r in pa_hi), 3
        )
        if pa_hi
        else 0.0,
        "mean_defect_polyamide_high_p": round(
            statistics.fmean(float(r["dimensional_deviation_rate"]) for r in pa_hi), 3
        )
        if pa_hi
        else 0.0,
        "mean_defect_polypropylene_all_p": round(
            statistics.fmean(float(r["dimensional_deviation_rate"]) for r in pp_hi), 3
        )
        if pp_hi
        else 0.0,
        **profile,
    }

    ts = package.get("theme_spec") or {}
    field_roles = {
        "x_field": "nozzle_pressure",
        "y_field": "output_kg_per_hour",
        "group_by_field": "resin_grade",
        "size_field": "die_width",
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
            "threshold_effect",
            "subgroup_slope_variation",
            "heteroskedastic_variance",
            "masking_effect",
        ],
        "applied_events": ["regime_boundary"] if scenario_mode.endswith("perturbation") else [],
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "output_kg_per_hour",
        "alternative_metrics": ["dimensional_deviation_rate", "melt_temperature_spread"],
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


def parse_seed_plan_count(arg: str | None) -> int:
    if not arg:
        return len(RECOMMENDED_SEEDS)
    m = re.match(r"^(\d+)$", arg.strip())
    return int(m.group(1)) if m else len(RECOMMENDED_SEEDS)


def main() -> int:
    ap = argparse.ArgumentParser(description="scatter_07 tabular data generator")
    ap.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    ap.add_argument("--output", type=Path, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", nargs="?", const="10", help="Emit all recommended seeds")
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
            out_path = (
                out_base
                if out_base.suffix.lower() == ".json"
                else out_base / f"{THEME_SLUG}_{seed_label}.json"
            )
            if out_path.is_file() and not args.overwrite:
                print(f"[skip] {out_path.name} (use --overwrite)")
                continue
            scenario_mode = SCENARIO_MODES[i % len(SCENARIO_MODES)]
            th = threshold_bar(ds)
            profile = {
                "seed_index": i + 1,
                "recommended_seed": ds,
                "primary_mode": scenario_mode,
                "threshold_bar": round(th, 2),
            }
            for attempt in range(20):
                rng = random.Random(ds + attempt * 9973)
                n_target = 1100 + (ds % 301)
                records = build_records(rng, scenario_mode, n_target, th)
                compute_derived(records)
                good, errs = validate(records, th)
                if good:
                    payload = build_payload(
                        package, records, ds, seed_label, args.instance_index, scenario_mode, profile, th
                    )
                    write_json(out_path, payload)
                    print(f"[ok] {out_path} ({len(records)} points)")
                    ok_n += 1
                    break
                if attempt == 19:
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
        th = threshold_bar(derived)
        profile = {"seed_index": k + 1, "recommended_seed": derived, "primary_mode": scenario_mode, "threshold_bar": round(th, 2)}
        fname = force_single_name or seed_filename(THEME_SLUG, f"seed_{k+1:02d}", k + 1)
        out_path = out_dir / fname
        if out_path.is_file() and not args.overwrite:
            print(f"[skip] {out_path}")
            continue
        done = False
        errs: List[str] = []
        for attempt in range(20):
            rng = random.Random(derived + attempt * 7919)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target, th)
            compute_derived(records)
            good, errs = validate(records, th)
            if good:
                payload = build_payload(
                    package,
                    records,
                    derived,
                    f"seed{k + 1:02d}",
                    args.instance_index + k,
                    scenario_mode,
                    profile,
                    th,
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
