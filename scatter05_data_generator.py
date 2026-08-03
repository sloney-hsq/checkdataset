#!/usr/bin/env python3
"""scatter_05 — cold-chain route-day scatter (stdlib only). Reads zzz_scatter_05_package_re.json."""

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
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_05_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_05"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_05"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "dense_overlap_masking",
    "sparse_minority_signal",
    "optional_event_perturbation",
]

VEHICLE_CLASSES = [
    "refrigerated_van",
    "refrigerated_truck",
    "ambient_van",
    "ambient_truck",
    "motorcycle_courier",
    "cargo_bike",
]
LOADING_DOCKS = ["dock_a", "dock_b", "dock_c", "dock_d", "dock_e", "dock_f", "dock_g", "dock_h"]

STAGE_LABELS = {
    "before_event_1": "Before Event 1",
    "in_event_1": "During Event 1",
    "after_event_1": "After Event 1",
}

REF_SET = frozenset({"refrigerated_van", "refrigerated_truck"})
AMBIENT_SET = frozenset({"ambient_van", "ambient_truck"})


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


def pick_stage(rng: random.Random, event_share: float) -> str:
    r = rng.random()
    if r < event_share:
        return "in_event_1"
    if r < event_share + 0.42:
        return "before_event_1"
    return "after_event_1"


def vehicle_weights_for_mode(scenario_mode: str, rng: random.Random) -> Dict[str, float]:
    base = {
        "refrigerated_van": 0.44,
        "refrigerated_truck": 0.25,
        "ambient_van": 0.16,
        "ambient_truck": 0.09,
        "motorcycle_courier": 0.04,
        "cargo_bike": 0.02,
    }
    if "overlap" in scenario_mode or "masking" in scenario_mode:
        base["refrigerated_van"] += 0.03
        base["refrigerated_truck"] += 0.02
    if "sparse" in scenario_mode:
        base["refrigerated_truck"] -= 0.02
        base["ambient_van"] += 0.02
    if scenario_mode.endswith("perturbation"):
        base["refrigerated_truck"] += 0.04
        base["refrigerated_van"] -= 0.02
    # jitter
    for k in list(base.keys()):
        base[k] = max(0.01, base[k] + rng.uniform(-0.012, 0.012))
    s = sum(base.values())
    return {k: v / s for k, v in base.items()}


def sample_vehicle(rng: random.Random, weights: Dict[str, float]) -> str:
    r = rng.random()
    acc = 0.0
    for vc, w in weights.items():
        acc += w
        if r <= acc:
            return vc
    return "refrigerated_van"


def sample_dock(rng: random.Random, bias_c_e: bool) -> str:
    if not bias_c_e:
        return rng.choice(LOADING_DOCKS)
    r = rng.random()
    if r < 0.22:
        return "dock_c"
    if r < 0.4:
        return "dock_e"
    return rng.choice([d for d in LOADING_DOCKS if d not in ("dock_c", "dock_e")])


def base_on_time(transit: float, rng: random.Random, vc: str) -> float:
    """Global negative trend + subgroup offsets."""
    core = 92.0 - 0.26 * transit + rng.gauss(0, 2.4)
    if vc in REF_SET:
        core += 1.2 + rng.uniform(0, 1.5)
    elif vc in AMBIENT_SET:
        core -= 4.5 + rng.uniform(0, 3.0)
    elif vc == "motorcycle_courier":
        core += rng.uniform(-6, 8)
    else:
        core += rng.uniform(-2, 4)
    return clamp(core, 42.0, 98.0)


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
    seed: int,
) -> List[Dict[str, Any]]:
    weights = vehicle_weights_for_mode(scenario_mode, rng)
    event_share = 0.11 + rng.uniform(-0.02, 0.03)
    if scenario_mode.endswith("perturbation"):
        event_share = clamp(event_share + 0.02, 0.10, 0.16)

    pocket_n = 80 + (seed % 41)
    dominant_dock = "dock_c" if seed % 2 == 0 else "dock_e"
    other_dock = "dock_e" if dominant_dock == "dock_c" else "dock_c"

    records: List[Dict[str, Any]] = []
    seq = 0

    def add_point(
        transit: float,
        on_time: float,
        exc: float,
        vc: str,
        dock: str,
        stage: str,
        volume: int,
        age: float,
    ) -> None:
        nonlocal seq
        seq += 1
        rid = f"RT-{seq:05d}"
        records.append(
            {
                "record_id": rid,
                "transit_minutes": round(transit, 1),
                "on_time_delivery_rate": round(on_time, 1),
                "temperature_excursion_count": int(round(exc)),
                "vehicle_class": vc,
                "shipment_volume": volume,
                "loading_dock_id": dock,
                "trailer_unit_age": round(age, 2),
                "stage_code": stage,
                "stage_label": STAGE_LABELS[stage],
            }
        )

    # --- Failure pocket: refrigerated in 25-45, high punctuality mask, excursions >= 3
    n_dom = int(pocket_n * (0.45 + rng.uniform(0, 0.12)))
    n_other = pocket_n - n_dom
    for i in range(pocket_n):
        transit = rng.uniform(25.0, 45.0)
        vc = rng.choice(["refrigerated_van", "refrigerated_truck"])
        if i < n_dom:
            dock = dominant_dock
        else:
            dock = other_dock
        exc_lo, exc_hi = 3, min(12, 8 + seed % 5)
        if dock == dominant_dock:
            exc = float(rng.randint(max(exc_lo, 4), exc_hi))
        else:
            exc = float(rng.randint(exc_lo, min(exc_hi, max(exc_lo, exc_hi - 1))))
        if scenario_mode.endswith("perturbation") and vc == "refrigerated_truck" and rng.random() < 0.35:
            exc = float(rng.randint(4, 10))
        on_time = clamp(86.0 + rng.gauss(0, 2.0) - 0.05 * (transit - 35.0), 82.0, 94.0)
        vol = int(rng.uniform(180, 2200))
        if scenario_mode.endswith("perturbation") and vc == "refrigerated_truck" and rng.random() < 0.5:
            vol = int(rng.uniform(900, 2400))
        age = clamp(rng.uniform(2.0, 12.0), 0.5, 14.0)
        stage = pick_stage(rng, event_share)
        if scenario_mode.endswith("perturbation") and rng.random() < 0.55:
            stage = "in_event_1"
        add_point(transit, on_time, exc, vc, dock, stage, vol, age)

    # --- Remaining bulk
    guard = 0
    while len(records) < n_target:
        guard += 1
        if guard > n_target * 80:
            raise RuntimeError("bulk generation stuck; adjust distributions")
        vc = sample_vehicle(rng, weights)
        stage = pick_stage(rng, event_share)
        dock = sample_dock(rng, bias_c_e=False)

        if vc in REF_SET:
            transit = rng.betavariate(2.2, 1.4) * 165 + 12
        elif vc in AMBIENT_SET:
            transit = rng.betavariate(1.8, 1.9) * 150 + 15
        elif vc == "motorcycle_courier":
            transit = rng.uniform(8, 22)
        else:
            transit = rng.uniform(8, 28)

        transit = clamp(transit, 8.0, 180.0)
        on_time = base_on_time(transit, rng, vc)

        if vc in AMBIENT_SET:
            exc = float(rng.randint(0, 1))
        elif vc in REF_SET:
            if 25 <= transit <= 45 and rng.random() < 0.02:
                exc = float(rng.randint(0, 2))
            else:
                exc = float(rng.choices([0, 1, 2], weights=[0.55, 0.32, 0.13])[0])
        else:
            exc = float(rng.randint(0, 3))

        if vc in REF_SET and 25 <= transit <= 45 and exc >= 3:
            continue

        vol = int(clamp(rng.lognormvariate(math.log(120), 0.55), 15, 2400))
        age = clamp(rng.uniform(0.5, 13.5), 0.5, 14.0)

        if scenario_mode.endswith("perturbation") and vc == "refrigerated_truck" and stage == "in_event_1" and rng.random() < 0.12:
            transit = clamp(rng.uniform(22, 48), 8, 180)
            exc = float(rng.randint(4, min(12, 9)))
            on_time = clamp(base_on_time(transit, rng, vc) + 1.5, 42, 98)
            vol = int(rng.uniform(700, 2400))

        add_point(transit, on_time, exc, vc, dock, stage, vol, age)

    rng.shuffle(records)
    return records[:n_target]


def percentile_rank(sorted_vals: List[float], v: float) -> float:
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    rank = sum(1 for x in sorted_vals if x < v)
    tie = sum(1 for x in sorted_vals if x == v)
    return (rank + 0.5 * tie) / max(1, n) * 100.0


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_vc: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_dock: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_vc[str(r["vehicle_class"])].append(r)
        by_dock[str(r["loading_dock_id"])].append(r)

    for vc, rows in by_vc.items():
        ots = sorted(float(x["on_time_delivery_rate"]) for x in rows)
        excs = sorted(float(x["temperature_excursion_count"]) for x in rows)
        med_ot = statistics.median(ots) if ots else 0.0
        for r in rows:
            ot = float(r["on_time_delivery_rate"])
            ex = float(r["temperature_excursion_count"])
            r["punctuality_vs_class_median"] = round(ot - med_ot, 3)
            r["excursion_percentile_in_class"] = round(percentile_rank(excs, ex), 2)

    for dock, rows in by_dock.items():
        excs = [float(x["temperature_excursion_count"]) for x in rows]
        med_ex = statistics.median(excs) if excs else 0.0
        for r in rows:
            ex = float(r["temperature_excursion_count"])
            r["dock_excursion_avg"] = round(ex - med_ex, 3)


def failure_pocket_filter(r: Dict[str, Any]) -> bool:
    t = float(r["transit_minutes"])
    vc = str(r["vehicle_class"])
    ex = int(r["temperature_excursion_count"])
    return 25 <= t <= 45 and vc in REF_SET and ex >= 3


def validate(records: List[Dict[str, Any]], dominant_dock: str) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    xs = [float(r["transit_minutes"]) for r in records]
    ys = [float(r["on_time_delivery_rate"]) for r in records]
    pr = pearson_r(xs, ys)
    if pr > -0.02:
        errs.append(f"aggregate correlation {pr:.4f} not sufficiently negative")

    pocket = [r for r in records if failure_pocket_filter(r)]
    pn = len(pocket)
    if pn < 80 or pn > 120:
        errs.append(f"failure pocket count {pn} not in [80,120]")

    amb_bad = [r for r in records if str(r["vehicle_class"]) in AMBIENT_SET and int(r["temperature_excursion_count"]) > 1]
    if amb_bad:
        errs.append("ambient vehicles must have temperature_excursion_count <= 1")

    if pocket:
        by_d: Dict[str, List[float]] = defaultdict(list)
        for r in pocket:
            by_d[str(r["loading_dock_id"])].append(float(r["temperature_excursion_count"]))
        means = {d: statistics.fmean(v) for d, v in by_d.items() if v}
        if means:
            top = max(means, key=means.get)
            if top not in ("dock_c", "dock_e"):
                errs.append("dock_c/dock_e should lead mean excursions in failure pocket")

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
    dominant_dock: str,
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    title = str(theme.get("title") or "Cold chain scatter")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["transit_minutes"]) for r in records]
    ys = [float(r["on_time_delivery_rate"]) for r in records]
    pocket = [r for r in records if failure_pocket_filter(r)]

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "aggregate_correlation_r": round(pearson_r(xs, ys), 4),
        "failure_pocket_point_count": len(pocket),
        "dominant_risk_dock_in_pocket": dominant_dock,
        "refrigerated_failure_pocket_share": round(
            sum(1 for r in pocket if str(r["vehicle_class"]) == "refrigerated_van") / max(1, len(pocket)),
            4,
        ),
        **profile,
    }

    field_roles = {
        "x_field": "transit_minutes",
        "y_field": "on_time_delivery_rate",
        "group_by_field": "vehicle_class",
        "size_field": "shipment_volume",
        "tooltip_contract": (package.get("theme_spec") or {}).get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": {
            "x_axis_field": "transit_minutes",
            "y_axis_fields": ["on_time_delivery_rate", "temperature_excursion_count"],
            "group_by_field": "vehicle_class",
            "id_field": "record_id",
            "size_field": "shipment_volume",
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
            "sparse_high_risk_minority",
            "masking_effect",
            "local_window_deviation",
            "outlier_injection" if scenario_mode.endswith("perturbation") else "baseline_variance",
        ],
        "applied_events": ["compressor_cycling_fault"] if scenario_mode.endswith("perturbation") else [],
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "on_time_delivery_rate",
        "alternative_metrics": ["temperature_excursion_count", "punctuality_vs_class_median"],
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
    ap = argparse.ArgumentParser(description="scatter_05 tabular data generator")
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
            dominant_dock = "dock_c" if ds % 2 == 0 else "dock_e"
            profile = {
                "seed_index": i + 1,
                "recommended_seed": ds,
                "primary_mode": scenario_mode,
                "dominant_risk_dock_hint": dominant_dock,
            }
            for attempt in range(22):
                rng = random.Random(ds + attempt * 9973)
                n_target = 1100 + (ds % 301)
                records = build_records(rng, scenario_mode, n_target, ds)
                compute_derived(records)
                good, errs = validate(records, dominant_dock)
                if good:
                    payload = build_payload(
                        package,
                        records,
                        ds,
                        seed_label,
                        args.instance_index,
                        scenario_mode,
                        profile,
                        dominant_dock,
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
        dominant_dock = "dock_c" if derived % 2 == 0 else "dock_e"
        profile = {"seed_index": k + 1, "recommended_seed": derived, "primary_mode": scenario_mode}
        fname = force_single_name or seed_filename(THEME_SLUG, f"seed_{k+1:02d}", k + 1)
        out_path = out_dir / fname
        if out_path.is_file() and not args.overwrite:
            print(f"[skip] {out_path}")
            continue
        done = False
        for attempt in range(22):
            rng = random.Random(derived + attempt * 7919)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target, derived)
            compute_derived(records)
            good, errs = validate(records, dominant_dock)
            if good:
                payload = build_payload(
                    package,
                    records,
                    derived,
                    f"seed{k + 1:02d}",
                    args.instance_index + k,
                    scenario_mode,
                    profile,
                    dominant_dock,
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
