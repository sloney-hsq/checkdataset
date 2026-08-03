#!/usr/bin/env python3
"""scatter_01 — facility mix reversal scatter (stdlib only). Reads zzz_scatter_01_package_re.json."""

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
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_01_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_01"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_facility_mix_reversal"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "local_global_mismatch",
    "threshold_regime_split",
    "optional_event_perturbation",
]

FACILITIES = [
    "Aurora",
    "Meridian",
    "Summit",
    "Ridgeline",
    "Coastal",
    "Valley",
    "Harbor",
    "Pinecrest",
]
NEG_SLOPE_HIGH_TP = {"Aurora", "Meridian", "Summit"}
POS_SLOPE_LOW = {"Valley", "Harbor", "Pinecrest"}
STAFFING = ["fixed_crew", "flex_pool", "hybrid"]

STAGE_LABELS = {
    "before_event_1": "Before Event 1",
    "in_event_1": "During Event 1",
    "after_event_1": "After Event 1",
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def regression_slope(xs: List[float], ys: List[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx = statistics.fmean(xs)
    my = statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return 0.0 if den == 0 else num / den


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


def pick_stage(rng: random.Random, target_event_share: float) -> str:
    r = rng.random()
    if r < target_event_share:
        return "in_event_1"
    if r < target_event_share + 0.42:
        return "before_event_1"
    return "after_event_1"


def facility_u_center(fid: str, seed_mix: int) -> float:
    """Base throughput center by facility (composition: high-capability → upper-right)."""
    base = {
        "Aurora": 305,
        "Meridian": 288,
        "Summit": 272,
        "Ridgeline": 215,
        "Coastal": 198,
        "Valley": 138,
        "Harbor": 128,
        "Pinecrest": 118,
    }
    jitter = (seed_mix % 7) * 2.3
    return base[fid] + jitter


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
) -> List[Dict[str, Any]]:
    """Generate raw records; derived fields added later."""
    # Point budget per facility (more points for story-heavy sites)
    weights = {
        "Aurora": 1.35,
        "Meridian": 1.25,
        "Summit": 1.1,
        "Ridgeline": 1.0,
        "Coastal": 1.0,
        "Valley": 1.05,
        "Harbor": 0.95,
        "Pinecrest": 0.9,
    }
    tw = sum(weights.values())
    counts = {f: max(40, int(n_target * weights[f] / tw)) for f in FACILITIES}
    # adjust to n_target
    diff = n_target - sum(counts.values())
    order = sorted(FACILITIES, key=lambda x: -weights[x])
    i = 0
    while diff != 0 and i < 1000:
        k = order[i % len(order)]
        counts[k] += 1 if diff > 0 else -1
        diff += -1 if diff > 0 else 1
        i += 1

    event_share = 0.125 + rng.uniform(-0.02, 0.02)
    if "event" in scenario_mode:
        event_share = clamp(event_share + 0.02, 0.10, 0.15)

    records: List[Dict[str, Any]] = []
    seq = 0
    seed_mix = rng.randint(0, 9999)

    for fid in FACILITIES:
        u_c = facility_u_center(fid, seed_mix)
        spread = 48 + rng.uniform(0, 18)
        if fid in NEG_SLOPE_HIGH_TP:
            spread = 52 + rng.uniform(0, 22)
        if fid in POS_SLOPE_LOW:
            spread = 36 + rng.uniform(0, 14)

        for _ in range(counts[fid]):
            seq += 1
            stage = pick_stage(rng, event_share)
            staffing_model = rng.choice(STAFFING)

            u = clamp(rng.gauss(u_c, spread), 45.0, 380.0)

            # Heteroskedastic noise
            noise_scale = 1.2 + 0.014 * max(0.0, u - 180.0)
            e = rng.gauss(0, noise_scale)

            # Base yield: between-facility uplift for high-u centers (masking)
            uplift = 0.0
            if fid in NEG_SLOPE_HIGH_TP:
                uplift = 16.0 + rng.uniform(0, 4)
            elif fid in {"Ridgeline", "Coastal"}:
                uplift = 4.0
            else:
                uplift = -2.0

            # Mild global positive trend
            y = 62.0 + 0.055 * u + uplift + e

            # Within-facility structure
            if fid in NEG_SLOPE_HIGH_TP:
                y += 0.04 * (u - u_c)
                if u > 280:
                    y -= 0.19 * (u - 280) ** 1.05
                # local window dip 260-320
                if 260 <= u <= 320:
                    y -= rng.uniform(0.4, 2.2)
            elif fid in POS_SLOPE_LOW:
                y += 0.09 * (u - 95.0)
            else:
                y += 0.015 * (u - 200.0)

            overtime_share = clamp(rng.gauss(18.0, 8.0), 0.0, 45.0)
            maint = clamp(rng.gauss(22.0, 16.0), 0.0, 72.0)

            if stage == "in_event_1":
                if fid in {"Aurora", "Meridian"} and rng.random() < 0.55:
                    u = clamp(u + rng.uniform(12, 38), 45.0, 380.0)
                overtime_share = clamp(overtime_share + rng.uniform(8, 22), 0.0, 45.0)
                y -= rng.uniform(2.5, 7.5)
                if rng.random() < 0.35:
                    maint = clamp(maint + rng.uniform(10, 28), 0.0, 72.0)

            if stage == "after_event_1":
                y += rng.gauss(0, 0.8)

            # High speed strain
            if u > 300 and overtime_share > 32:
                y -= rng.uniform(1.0, 4.0)

            # Rank constraint: Aurora remains aggregate mean-yield leader vs other facilities
            if fid == "Aurora":
                y += 2.8 + rng.uniform(0, 1.2)

            y = clamp(y, 62.0, 98.0)

            record_id = f"SHIFT-{seq:04d}"
            records.append(
                {
                    "record_id": record_id,
                    "observation_unit": "assembly_shift",
                    "units_per_hour": round(u, 2),
                    "first_pass_yield": round(y, 2),
                    "facility_id": fid,
                    "staffing_model": staffing_model,
                    "maintenance_backlog_hours": round(maint, 2),
                    "overtime_share": round(overtime_share, 2),
                    "stage_code": stage,
                    "stage_label": STAGE_LABELS[stage],
                }
            )

    rng.shuffle(records)
    return records


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_f: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_f[r["facility_id"]].append(r)

    for fid, rows in by_f.items():
        ys = sorted(float(x["first_pass_yield"]) for x in rows)
        med = statistics.median(ys)
        n = len(rows)
        for r in rows:
            yv = float(r["first_pass_yield"])
            r["relative_to_facility_median"] = round(yv - med, 3)
            # percentile 0-100
            rank = sum(1 for v in ys if v < yv)
            tie = sum(1 for v in ys if v == yv)
            pct = (rank + 0.5 * tie) / max(1, n) * 100.0
            r["yield_percentile_in_facility"] = round(pct, 2)

    # throughput rank among all records (1 = slowest)
    order_u = sorted(range(len(records)), key=lambda i: records[i]["units_per_hour"])
    for rank_pos, idx in enumerate(order_u):
        records[idx]["throughput_rank"] = rank_pos + 1


def validate(
    records: List[Dict[str, Any]],
) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    xs = [float(r["units_per_hour"]) for r in records]
    ys = [float(r["first_pass_yield"]) for r in records]
    if pearson_r(xs, ys) <= 0.02:
        errs.append("aggregate correlation too low")

    aur_hi = [
        r
        for r in records
        if r["facility_id"] == "Aurora" and float(r["units_per_hour"]) > 280
    ]
    if len(aur_hi) >= 8:
        ax = [float(r["units_per_hour"]) for r in aur_hi]
        ay = [float(r["first_pass_yield"]) for r in aur_hi]
        if regression_slope(ax, ay) >= -0.001:
            errs.append("Aurora high-throughput slope not negative enough")

    neg_fac_slopes = 0
    for fid in FACILITIES:
        sub = [r for r in records if r["facility_id"] == fid and float(r["units_per_hour"]) > 270]
        if len(sub) < 12:
            continue
        sx = [float(r["units_per_hour"]) for r in sub]
        sy = [float(r["first_pass_yield"]) for r in sub]
        if regression_slope(sx, sy) < -0.002:
            neg_fac_slopes += 1
    if neg_fac_slopes < 3:
        errs.append("need >=3 facilities with negative high-throughput slope")

    ev = sum(1 for r in records if r["stage_code"] == "in_event_1")
    evr = ev / max(1, n)
    if evr < 0.09 or evr > 0.16:
        errs.append(f"event share {evr:.3f} not in ~0.10-0.15")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

    means: Dict[str, float] = {}
    for fid in FACILITIES:
        rows = [r for r in records if r["facility_id"] == fid]
        if rows:
            means[fid] = statistics.fmean(float(x["first_pass_yield"]) for x in rows)
    if means:
        leader = max(means, key=means.get)
        if leader != "Aurora":
            errs.append("aggregate mean yield leader must be Aurora")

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
    title = str(theme.get("title") or "Facility mix reversal (scatter)")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["units_per_hour"]) for r in records]
    ys = [float(r["first_pass_yield"]) for r in records]

    by_f: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        by_f[r["facility_id"]].append(float(r["first_pass_yield"]))

    aur_mean = statistics.fmean(by_f["Aurora"]) if by_f["Aurora"] else 0.0
    val_mean = statistics.fmean(by_f["Valley"]) if by_f["Valley"] else 0.0

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "visible_leader_facility": "Aurora",
        "hidden_robust_facility": "Valley",
        "fragile_high_speed_facility": "Meridian",
        "aggregate_correlation_r": round(pearson_r(xs, ys), 4),
        "aurora_mean_yield": round(aur_mean, 3),
        "valley_mean_yield": round(val_mean, 3),
        **profile,
    }

    field_roles = {
        "x_field": "units_per_hour",
        "y_field": "first_pass_yield",
        "group_by_field": "facility_id",
        "size_field": "overtime_share",
        "shape_field": "staffing_model",
        "tooltip_contract": (package.get("theme_spec") or {}).get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": {
            "x_axis_field": "units_per_hour",
            "y_axis_fields": ["first_pass_yield"],
            "group_by_field": "facility_id",
            "id_field": "record_id",
            "size_field": "overtime_share",
        },
        "metric_pairs": (package.get("theme_spec") or {}).get("metric_pairs") or {},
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
            "threshold_effect",
            "heteroskedastic_variance",
        ],
        "applied_events": ["capacity_push_event"] if scenario_mode.endswith("perturbation") else [],
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "first_pass_yield",
        "alternative_metrics": ["maintenance_backlog_hours", "overtime_share"],
        "payload": {"kind": "tabular", "records": records},
    }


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
    ap = argparse.ArgumentParser(description="scatter_01 tabular data generator")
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
            for attempt in range(18):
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
                if attempt == 17:
                    print(f"[error] {seed_label} failed: {errs}", file=sys.stderr)
        print(json.dumps({"ok": ok_n, "total": len(seeds)}, ensure_ascii=False))
        return 0 if ok_n == len(seeds) else 1

    # single / count mode
    base = args.seed if args.seed is not None else RECOMMENDED_SEEDS[0]
    count = max(1, args.count)
    for k in range(count):
        derived = base + k * 131
        scenario_mode = SCENARIO_MODES[k % len(SCENARIO_MODES)]
        profile = {"seed_index": k, "recommended_seed": derived, "primary_mode": scenario_mode}
        out_path = (
            out_base
            if out_base.suffix.lower() == ".json"
            else out_base / f"{THEME_SLUG}_manual_{derived}.json"
        )
        if out_path.is_file() and not args.overwrite:
            print(f"[skip] {out_path}")
            continue
        done = False
        for attempt in range(18):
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
                    f"manual_{k}",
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
