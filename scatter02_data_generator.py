#!/usr/bin/env python3
"""scatter_02 — Metroville rent vs energy scatter (stdlib only). Reads zzz_scatter_02_package_re.json."""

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
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_02_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_02"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_02"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "local_global_mismatch",
    "threshold_regime_split",
    "optional_event_perturbation",
]

COHORTS = [
    "pre_retrofit",
    "mid_cycle",
    "post_retrofit",
    "heritage_preserved",
    "new_construction",
    "transitional",
]

FACADES = [
    "brick_classic",
    "glass_curtain",
    "concrete_panel",
    "mixed_material",
    "heritage_stone",
]

STAGE_LABELS = {
    "before_policy_shift": "Before policy shift",
    "during_policy_shift": "During policy shift",
    "after_policy_shift": "After policy shift",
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


def regression_slope(xs: List[float], ys: List[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return 0.0 if den < 1e-9 else num / den


def pick_stage(rng: random.Random, scenario_mode: str) -> str:
    if scenario_mode == "optional_event_perturbation":
        r = rng.random()
        if r < 0.22:
            return "during_policy_shift"
        if r < 0.62:
            return "before_policy_shift"
        return "after_policy_shift"
    r = rng.random()
    if r < 0.48:
        return "before_policy_shift"
    if r < 0.78:
        return "after_policy_shift"
    return "during_policy_shift"


def cohort_counts(n_target: int, rng: random.Random) -> Dict[str, int]:
    """Target shares loosely following package subgroup_sampling_contract."""
    raw = {
        "pre_retrofit": 0.34 + rng.uniform(-0.02, 0.02),
        "mid_cycle": 0.24 + rng.uniform(-0.02, 0.02),
        "post_retrofit": 0.19 + rng.uniform(-0.02, 0.02),
        "heritage_preserved": 0.07 + rng.uniform(-0.01, 0.01),
        "new_construction": 0.09 + rng.uniform(-0.01, 0.01),
        "transitional": 0.07 + rng.uniform(-0.01, 0.01),
    }
    s = sum(raw.values())
    raw = {k: v / s for k, v in raw.items()}
    counts = {k: max(30, int(n_target * raw[k])) for k in COHORTS}
    diff = n_target - sum(counts.values())
    order = sorted(COHORTS, key=lambda c: -raw[c])
    i = 0
    while diff != 0 and i < 5000:
        k = order[i % len(order)]
        if diff > 0:
            counts[k] += 1
            diff -= 1
        elif counts[k] > 25:
            counts[k] -= 1
            diff += 1
        i += 1
    return counts


def sample_rent(cohort: str, rng: random.Random) -> float:
    # Keep rent>2400 mostly post_retrofit so P(post | rent>2400) stays high (package threshold).
    if cohort == "post_retrofit":
        u = rng.betavariate(2.0, 1.0)
        return clamp(2320.0 + u * (4200.0 - 2320.0), 850.0, 4200.0)
    if cohort == "pre_retrofit":
        return clamp(rng.uniform(1450.0, 2380.0), 850.0, 4200.0)
    if cohort == "mid_cycle":
        return clamp(rng.gauss(2180.0, 280.0), 850.0, 2380.0)
    if cohort == "heritage_preserved":
        return clamp(rng.uniform(880.0, 1620.0), 850.0, 4200.0)
    if cohort == "new_construction":
        if rng.random() < 0.82:
            return clamp(rng.uniform(2100.0, 2380.0), 850.0, 4200.0)
        return clamp(rng.uniform(2400.0, 4000.0), 850.0, 4200.0)
    return clamp(rng.uniform(1050.0, 2380.0), 850.0, 4200.0)


def sample_energy(
    cohort: str,
    rent: float,
    rng: random.Random,
    scenario_mode: str,
    stage: str,
) -> float:
    r = rent
    if cohort == "post_retrofit":
        base = 178.0 - 0.031 * (r - 2400.0)
        noise = rng.gauss(0, 14.0)
    elif cohort == "pre_retrofit":
        base = 142.0 + 0.042 * (r - 1450.0)
        noise = rng.gauss(0, 22.0)
    elif cohort == "mid_cycle":
        base = 148.0 + 0.036 * (r - 1700.0)
        noise = rng.gauss(0, 18.0)
    elif cohort == "heritage_preserved":
        base = 218.0 + rng.gauss(0, 38.0)
        noise = rng.gauss(0, 12.0)
    elif cohort == "new_construction":
        base = 152.0 - 0.022 * (r - 2600.0)
        noise = rng.gauss(0, 16.0)
    else:
        base = 195.0 + 0.008 * (r - 2000.0)
        noise = rng.gauss(0, 35.0)

    e = base + noise
    if scenario_mode == "optional_event_perturbation" and stage == "during_policy_shift" and r > 2500.0:
        if rng.random() < 0.45:
            e += rng.uniform(22.0, 48.0)
    e = clamp(e, 95.0, 340.0)
    return e


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
) -> List[Dict[str, Any]]:
    counts = cohort_counts(n_target, rng)
    records: List[Dict[str, Any]] = []
    for cohort in COHORTS:
        prefix = {
            "pre_retrofit": "PRE",
            "mid_cycle": "MID",
            "post_retrofit": "POST",
            "heritage_preserved": "HER",
            "new_construction": "NEW",
            "transitional": "TRA",
        }[cohort]
        for index in range(1, counts.get(cohort, 0) + 1):
            rent = sample_rent(cohort, rng)
            stage_key = pick_stage(rng, scenario_mode)
            energy = sample_energy(cohort, rent, rng, scenario_mode, stage_key)

            uc = int(round(clamp(rng.lognormvariate(math.log(80), 0.55), 12.0, 280.0)))
            cool = clamp(18.0 + 0.18 * energy + rng.gauss(0, 6.5), 15.0, 85.0)

            facade = rng.choice(FACADES)
            # Cohort-prefixed IDs are visible in the tooltip and make small,
            # explicit QA samples addressable without a hidden sort operation.
            record_id = f"{prefix}-{index:03d}"

            records.append(
                {
                    "record_id": record_id,
                    "observation_unit": "apartment_building",
                    "monthly_rent_per_unit": round(rent, 2),
                    "annual_energy_use_per_sq_m": round(energy, 2),
                    "renovation_cohort": cohort,
                    "unit_count": uc,
                    "facade_type": facade,
                    "cooling_system_load": round(cool, 2),
                    "stage_label": STAGE_LABELS[stage_key],
                    "_stage_key": stage_key,
                }
            )

    rng.shuffle(records)
    mid_band = sum(1 for r in records if 1500.0 <= r["monthly_rent_per_unit"] <= 2800.0)
    need_mid = int(0.36 * len(records))
    if mid_band < need_mid:
        for r in records:
            if mid_band >= need_mid:
                break
            if not (1500.0 <= r["monthly_rent_per_unit"] <= 2800.0):
                if r["renovation_cohort"] in ("pre_retrofit", "mid_cycle", "transitional"):
                    r["monthly_rent_per_unit"] = round(
                        clamp(rng.uniform(1520.0, 2780.0), 850.0, 4200.0), 2
                    )
                    r["annual_energy_use_per_sq_m"] = round(
                        sample_energy(r["renovation_cohort"], r["monthly_rent_per_unit"], rng, scenario_mode, r["_stage_key"]),
                        2,
                    )
                    mid_band += 1

    for r in records:
        del r["_stage_key"]
    return records


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_c: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_c[r["renovation_cohort"]].append(r)

    max_cool = max(float(r["cooling_system_load"]) for r in records) if records else 85.0

    for cohort, rows in by_c.items():
        rents = sorted(float(x["monthly_rent_per_unit"]) for x in rows)
        energies = [float(x["annual_energy_use_per_sq_m"]) for x in rows]
        med_e = statistics.median(energies) if energies else 0.0
        n = len(rows)
        for r in rows:
            rv = float(r["monthly_rent_per_unit"])
            yv = float(r["annual_energy_use_per_sq_m"])
            rank = sum(1 for v in rents if v < rv)
            tie = sum(1 for v in rents if v == rv)
            pct = (rank + 0.5 * tie) / max(1, n) * 100.0
            r["rent_percentile_within_cohort"] = round(pct, 2)
            r["energy_vs_cohort_median"] = round(yv - med_e, 3)
            r["cooling_load_ratio"] = round(100.0 * float(r["cooling_system_load"]) / max(1e-6, max_cool), 2)

            rent = rv
            eng = yv
            r["outlier_flag"] = bool(eng > 320.0 and rent < 1600.0 and cohort == "heritage_preserved")
            r["boundary_case_flag"] = bool(2400.0 <= rent <= 2600.0)
            r["dense_cluster_flag"] = bool(
                1500.0 <= rent <= 2800.0 and cohort in ("pre_retrofit", "mid_cycle")
            )
            r["anomaly_quadrant_flag"] = bool(
                rent > 2800.0 and eng > 250.0 and cohort in ("post_retrofit", "new_construction")
            )


def subgroup_corr(records: List[Dict[str, Any]], cohort: str) -> float:
    sub = [r for r in records if r["renovation_cohort"] == cohort]
    if len(sub) < 40:
        return 0.0
    xs = [float(r["monthly_rent_per_unit"]) for r in sub]
    ys = [float(r["annual_energy_use_per_sq_m"]) for r in sub]
    return pearson_r(xs, ys)


def validate(records: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    xs = [float(r["monthly_rent_per_unit"]) for r in records]
    ys = [float(r["annual_energy_use_per_sq_m"]) for r in records]
    agg_r = pearson_r(xs, ys)
    if agg_r >= -0.02:
        errs.append(f"aggregate rent-energy correlation {agg_r:.4f} not sufficiently negative")

    pr = subgroup_corr(records, "pre_retrofit")
    mc = subgroup_corr(records, "mid_cycle")
    po = subgroup_corr(records, "post_retrofit")
    if pr < 0.04:
        errs.append(f"pre_retrofit within-cohort r {pr:.4f} not positive enough")
    if mc < 0.04:
        errs.append(f"mid_cycle within-cohort r {mc:.4f} not positive enough")
    if po > 0.02:
        errs.append(f"post_retrofit within-cohort r {po:.4f} not negative/neutral enough")

    hi_rent = [r for r in records if float(r["monthly_rent_per_unit"]) > 2400.0]
    if hi_rent:
        post_share = sum(1 for r in hi_rent if r["renovation_cohort"] == "post_retrofit") / len(hi_rent)
        if post_share < 0.68:
            errs.append(f"rent>2400 post_retrofit share {post_share:.3f} < 0.68")

    midn = sum(1 for r in records if 1500.0 <= float(r["monthly_rent_per_unit"]) <= 2800.0)
    if midn / max(1, n) < 0.33:
        errs.append("middle rent band 1500-2800 below 33%")

    post = [r for r in records if r["renovation_cohort"] == "post_retrofit"]
    if post:
        post_hi = sum(1 for r in post if float(r["monthly_rent_per_unit"]) > 2400.0) / len(post)
        if post_hi < 0.58:
            errs.append(f"post_retrofit above-2400 share {post_hi:.3f} < 0.58")

    hp = [float(r["annual_energy_use_per_sq_m"]) for r in records if r["renovation_cohort"] == "heritage_preserved"]
    pp = [float(r["annual_energy_use_per_sq_m"]) for r in records if r["renovation_cohort"] == "post_retrofit"]
    if hp and pp:
        if statistics.pstdev(hp) < statistics.pstdev(pp) * 1.15:
            errs.append("heritage_preserved energy variance not wider than post_retrofit")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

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
    title = str(theme.get("title") or "Rent vs energy (scatter)")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["monthly_rent_per_unit"]) for r in records]
    ys = [float(r["annual_energy_use_per_sq_m"]) for r in records]
    agg_r = pearson_r(xs, ys)

    by_c: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        by_c[r["renovation_cohort"]].append(float(r["annual_energy_use_per_sq_m"]))

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "aggregate_rent_energy_r": round(agg_r, 4),
        "visible_leader_cohort": "post_retrofit",
        "hidden_pattern_cohorts": ["pre_retrofit", "mid_cycle"],
        "middle_rent_band_density": round(
            sum(1 for r in records if 1500.0 <= float(r["monthly_rent_per_unit"]) <= 2800.0) / max(1, len(records)),
            4,
        ),
        **profile,
    }

    field_roles = {
        "x_field": "monthly_rent_per_unit",
        "y_field": "annual_energy_use_per_sq_m",
        "group_by_field": "renovation_cohort",
        "size_field": "unit_count",
        "tooltip_contract": (package.get("theme_spec") or {}).get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": {
            "x_axis_field": "monthly_rent_per_unit",
            "y_axis_fields": ["annual_energy_use_per_sq_m"],
            "group_by_field": "renovation_cohort",
            "id_field": "record_id",
            "size_field": "unit_count",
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
            "cluster_density_pattern",
            "threshold_effect",
            "heteroskedastic_variance",
        ],
        "applied_events": (
            ["policy_shift_introduction"] if scenario_mode == "optional_event_perturbation" else []
        ),
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "annual_energy_use_per_sq_m",
        "alternative_metrics": ["cooling_system_load", "energy_vs_cohort_median"],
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
    ap = argparse.ArgumentParser(description="scatter_02 tabular data generator")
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
            out_path = (
                out_base
                if out_base.suffix.lower() == ".json"
                else out_base / f"{THEME_SLUG}_{seed_label}.json"
            )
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
                    payload = build_payload(
                        package, records, ds, seed_label, args.instance_index, scenario_mode, profile
                    )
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
