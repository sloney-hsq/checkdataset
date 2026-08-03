#!/usr/bin/env python3
"""parallel_05 — package-driven parallel coordinates data (stdlib only).

Domain: low-emission building retrofit designs vs peak-load / comfort trade-offs.
Groups : ventilation_strategy (5 levels)
Stages : heat_event_stage (before / in / after)
"""

from __future__ import annotations

import argparse
import bisect
import json
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_JSON_COMPACT_SEP = (",", ":")

THEME_SLUG = "parallel_05"
CHART_TYPE = "parallel"

# Design count per dataset; each design emits 3 rows (heat_event stages).
CONFIG_COUNT_MIN = 60
CONFIG_COUNT_MAX = 70

VENTILATION_STRATEGIES: Tuple[str, ...] = (
    "passive_stack",
    "hybrid_balanced",
    "mechanical_demand",
    "natural_cross",
    "energy_recovery",
)

STRATEGY_WEIGHTS = (0.30, 0.26, 0.18, 0.14, 0.12)


def _min_records_per_strategy() -> int:
    """Floor for records per strategy: 3 rows/design × min-weight bucket at CONFIG_COUNT_MIN."""
    return 3 * max(1, int(min(STRATEGY_WEIGHTS) * CONFIG_COUNT_MIN))


BUILDING_TYPES: Tuple[str, ...] = (
    "lecture_hall",
    "laboratory",
    "library",
    "dormitory",
    "office_block",
    "research_center",
)

STAGES = ("before_heat_event", "in_heat_event", "after_heat_event")
STAGE_LABELS: Dict[str, str] = {
    "before_heat_event": "Before Heat Event",
    "in_heat_event": "During Heat Event",
    "after_heat_event": "After Heat Event",
}

DIMENSION_KEYS: List[str] = [
    "annual_energy_use",
    "retrofit_cost",
    "indoor_air_quality",
    "summer_peak_load",
    "occupant_comfort",
    "maintenance_complexity",
    "backup_resilience",
    "winter_heating_demand",
    "daylight_autonomy",
    "acoustic_performance",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "annual_energy_use", "label": "Annual Energy Use", "higher_is_better": False, "range": [65.0, 180.0]},
    {"key": "retrofit_cost", "label": "Retrofit Cost", "higher_is_better": False, "range": [180.0, 950.0]},
    {"key": "indoor_air_quality", "label": "Indoor Air Quality", "higher_is_better": True, "range": [55.0, 98.0]},
    {"key": "summer_peak_load", "label": "Summer Peak Load", "higher_is_better": False, "range": [2.1, 6.8]},
    {"key": "occupant_comfort", "label": "Occupant Comfort", "higher_is_better": True, "range": [42.0, 95.0]},
    {"key": "maintenance_complexity", "label": "Maintenance Complexity", "higher_is_better": False, "range": [15.0, 88.0]},
    {"key": "backup_resilience", "label": "Backup Resilience", "higher_is_better": True, "range": [28.0, 94.0]},
    {"key": "winter_heating_demand", "label": "Winter Heating Demand", "higher_is_better": False, "range": [35.0, 145.0]},
    {"key": "daylight_autonomy", "label": "Daylight Autonomy", "higher_is_better": True, "range": [22.0, 78.0]},
    {"key": "acoustic_performance", "label": "Acoustic Performance", "higher_is_better": True, "range": [38.0, 92.0]},
]

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)
NUMERIC_RANGES: Dict[str, Tuple[float, float]] = {m["key"]: tuple(m["range"]) for m in AXIS_META}  # type: ignore

METRIC_DIRECTIONS: Dict[str, str] = {
    "annual_energy_use": "Lower is better",
    "retrofit_cost": "Lower is better",
    "indoor_air_quality": "Higher is better",
    "summer_peak_load": "Lower is better",
    "occupant_comfort": "Higher is better",
    "maintenance_complexity": "Lower is better",
    "backup_resilience": "Higher is better",
    "winter_heating_demand": "Lower is better",
    "daylight_autonomy": "Higher is better",
    "acoustic_performance": "Higher is better",
}


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def energy_band(aeu: float) -> str:
    if aeu < 85:
        return "ultra_low_energy"
    if aeu < 110:
        return "low_energy"
    if aeu < 145:
        return "mid_energy"
    return "high_energy"


def pick_strategy_counts(rng: random.Random, total: int) -> Dict[str, int]:
    raw = [max(1, int(round(w * total))) for w in STRATEGY_WEIGHTS]
    s = sum(raw)
    while s > total:
        i = raw.index(max(raw))
        raw[i] = max(1, raw[i] - 1)
        s -= 1
    while s < total:
        raw[0] += 1
        s += 1
    return {VENTILATION_STRATEGIES[i]: raw[i] for i in range(len(VENTILATION_STRATEGIES))}


def sample_annual_energy(strategy: str, rng: random.Random) -> float:
    if strategy == "passive_stack":
        if rng.random() < 0.78:
            return rng.uniform(65.0, 88.0)
        return rng.uniform(88.0, 140.0)
    if strategy == "hybrid_balanced":
        return rng.uniform(68.0, 118.0)
    if strategy == "mechanical_demand":
        return rng.uniform(88.0, 155.0)
    if strategy == "natural_cross":
        return rng.uniform(70.0, 150.0)
    return rng.uniform(78.0, 165.0)


def build_core_metrics(
    rng: random.Random,
    strategy: str,
    aeu: float,
) -> Tuple[float, float, float, float, float, float, float, float, float, float, bool]:
    """Returns spl0, comfort0, retrofit, iaq, maint, backup, winter, daylight, acoustic, risk_flag (before stage)."""
    retrofit = clamp(180.0 + (aeu - 65.0) * 3.2 + rng.gauss(0, 35), *NUMERIC_RANGES["retrofit_cost"])
    iaq = clamp(72.0 - (aeu - 80.0) * 0.08 + rng.gauss(0, 6), *NUMERIC_RANGES["indoor_air_quality"])

    low_e = aeu <= 85.0
    if strategy == "passive_stack" and low_e:
        if rng.random() < 0.72:
            comfort0 = rng.uniform(42.0, 59.0)
        else:
            comfort0 = rng.uniform(59.0, 68.0)
        spl0 = rng.uniform(4.55, min(6.75, NUMERIC_RANGES["summer_peak_load"][1]))
    elif strategy == "hybrid_balanced" and 65.0 <= aeu <= 95.0:
        comfort0 = rng.uniform(73.0, 92.0)
        spl0 = rng.uniform(2.15, 3.78)
    elif strategy == "passive_stack":
        comfort0 = rng.uniform(52.0, 82.0)
        spl0 = rng.uniform(3.2, 6.2)
    elif strategy == "hybrid_balanced":
        comfort0 = rng.uniform(70.0, 93.0)
        spl0 = rng.uniform(2.2, 4.5)
    else:
        comfort0 = rng.uniform(55.0, 88.0)
        spl0 = rng.uniform(2.8, 5.8)

    maint = clamp(28.0 + rng.random() * 48.0, *NUMERIC_RANGES["maintenance_complexity"])
    if strategy == "mechanical_demand":
        maint = clamp(maint + rng.uniform(8.0, 22.0), *NUMERIC_RANGES["maintenance_complexity"])

    backup = clamp(40.0 + rng.random() * 48.0, *NUMERIC_RANGES["backup_resilience"])
    winter = clamp(40.0 + aeu * 0.35 + rng.gauss(0, 12), *NUMERIC_RANGES["winter_heating_demand"])
    daylight = clamp(30.0 + rng.random() * 42.0, *NUMERIC_RANGES["daylight_autonomy"])
    acoustic = clamp(45.0 + rng.random() * 42.0, *NUMERIC_RANGES["acoustic_performance"])

    risk = bool(strategy == "passive_stack" and low_e and comfort0 < 60.0)
    return spl0, comfort0, retrofit, iaq, maint, backup, winter, daylight, acoustic, risk


def apply_stage_deltas(
    rng: random.Random,
    strategy: str,
    stage: str,
    spl0: float,
    comfort0: float,
) -> Tuple[float, float]:
    if stage == "before_heat_event":
        return spl0, comfort0
    if stage == "in_heat_event":
        if strategy == "passive_stack":
            spl = spl0 * rng.uniform(1.22, 1.30)
            oc = comfort0 - rng.uniform(12.0, 17.0)
        elif strategy == "hybrid_balanced":
            spl = spl0 * rng.uniform(1.02, 1.06)
            oc = comfort0 - rng.uniform(0.5, 2.5)
        else:
            spl = spl0 * rng.uniform(1.05, 1.12)
            oc = comfort0 - rng.uniform(3.0, 8.0)
        return clamp(spl, *NUMERIC_RANGES["summer_peak_load"]), clamp(oc, *NUMERIC_RANGES["occupant_comfort"])
    # after_heat_event
    if strategy == "passive_stack":
        spl = spl0 * rng.uniform(1.08, 1.15)
        oc = comfort0 - rng.uniform(6.0, 11.0)
    elif strategy == "hybrid_balanced":
        spl = spl0 * rng.uniform(1.01, 1.03)
        oc = comfort0 - rng.uniform(0.2, 1.2)
    else:
        spl = spl0 * rng.uniform(1.03, 1.08)
        oc = comfort0 - rng.uniform(2.0, 5.0)
    return clamp(spl, *NUMERIC_RANGES["summer_peak_load"]), clamp(oc, *NUMERIC_RANGES["occupant_comfort"])


def build_one_design(
    rng: random.Random,
    strategy: str,
    design_id: str,
    building_type: str,
    scenario_mode: str,
) -> List[Dict[str, Any]]:
    aeu = round(sample_annual_energy(strategy, rng), 2)
    spl0, comfort0, retrofit, iaq, maint, backup, winter, daylight, acoustic, risk = build_core_metrics(
        rng, strategy, float(aeu)
    )
    out: List[Dict[str, Any]] = []
    for stage in STAGES:
        spl, oc = apply_stage_deltas(rng, strategy, stage, spl0, comfort0)
        rec: Dict[str, Any] = {
            "design_id": design_id,
            "ventilation_strategy": strategy,
            "building_type": building_type,
            "heat_event_stage": stage,
            "heat_event_stage_label": STAGE_LABELS[stage],
            "annual_energy_use": aeu,
            "retrofit_cost": round(retrofit, 1),
            "indoor_air_quality": round(iaq, 1),
            "summer_peak_load": round(spl, 2),
            "occupant_comfort": round(oc, 1),
            "maintenance_complexity": round(maint, 1),
            "backup_resilience": round(backup, 1),
            "winter_heating_demand": round(winter, 1),
            "daylight_autonomy": round(daylight, 1),
            "acoustic_performance": round(acoustic, 1),
            "low_energy_comfort_risk": risk,
            "energy_band": energy_band(float(aeu)),
        }
        if scenario_mode == "optional_event_perturbation" and stage == "in_heat_event" and strategy == "passive_stack":
            rec["summer_peak_load"] = round(
                clamp(float(rec["summer_peak_load"]) * rng.uniform(1.03, 1.06), *NUMERIC_RANGES["summer_peak_load"]),
                2,
            )
        out.append(rec)
    return out


def build_records(
    rng: random.Random,
    theme_spec: Dict[str, Any],
    profile: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str]:
    scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))
    total = rng.randint(CONFIG_COUNT_MIN, CONFIG_COUNT_MAX)
    counts = pick_strategy_counts(rng, total)

    records: List[Dict[str, Any]] = []
    idx = 0
    for strategy in VENTILATION_STRATEGIES:
        n = counts[strategy]
        for _ in range(n):
            idx += 1
            design_id = f"DES-{idx:04d}"
            building_type = str(rng.choice(BUILDING_TYPES))
            records.extend(build_one_design(rng, strategy, design_id, building_type, scenario_mode))

    enrich_percentiles(records)
    return records, scenario_mode


def pick_scenario_mode(rng: random.Random, theme_spec: Dict[str, Any]) -> str:
    sp = theme_spec.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or ["baseline_profile_comparison"])
    priors = sp.get("mode_priors") or {}
    if priors:
        items = [m for m in modes if m in priors]
        ws = [float(priors.get(m, 0.1)) for m in items]
        t = sum(ws) or 1.0
        u = rng.random() * t
        acc = 0.0
        for m, w in zip(items, ws):
            acc += w
            if u <= acc:
                return m
        return items[-1]
    return modes[rng.randrange(0, len(modes))]


def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for key in DIMENSION_KEYS:
        global_values = sorted(float(r[key]) for r in records)
        by_grp: Dict[str, List[float]] = {}
        for r in records:
            by_grp.setdefault(str(r["ventilation_strategy"]), []).append(float(r[key]))
        by_sorted = {g: sorted(v) for g, v in by_grp.items()}
        n_g = len(global_values)
        for r in records:
            val = float(r[key])
            g_pct = bisect.bisect_right(global_values, val) / n_g * 100 if n_g else 0.0
            mv = by_sorted[r["ventilation_strategy"]]
            m_pct = bisect.bisect_right(mv, val) / len(mv) * 100 if mv else 0.0
            r.setdefault("percentiles_within_strategy", {})[key] = round(m_pct, 1)
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)


def compute_story_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    def mean_for(strat: str, key: str) -> float:
        rows = [r for r in records if r["ventilation_strategy"] == strat]
        if not rows:
            return 0.0
        return float(statistics.fmean(float(x[key]) for x in rows))

    best_comfort_strat = max(VENTILATION_STRATEGIES, key=lambda s: mean_for(s, "occupant_comfort"))
    thr = 85.0
    passive_risk = [
        r
        for r in records
        if r["ventilation_strategy"] == "passive_stack"
        and float(r["annual_energy_use"]) < thr
        and float(r["occupant_comfort"]) < 60.0
    ]
    hybrid_ok = [
        r
        for r in records
        if r["ventilation_strategy"] == "hybrid_balanced"
        and float(r["annual_energy_use"]) < thr
        and float(r["occupant_comfort"]) >= 72.0
    ]
    n_cfg = len(records) // 3 if len(records) % 3 == 0 else 0
    return {
        "record_count": len(records),
        "config_count": n_cfg,
        "visible_leader_strategy": "passive_stack",
        "hidden_robust_strategy": best_comfort_strat,
        "energy_brush_threshold_kwh_m2": thr,
        "passive_low_energy_low_comfort_rows": len(passive_risk),
        "hybrid_low_energy_comfort_ok_rows": len(hybrid_ok),
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n_rec = len(records)
    if n_rec % 3 != 0:
        errs.append(f"record_count {n_rec} not divisible by 3 (expected one row per stage per design)")
    n_cfg = n_rec // 3
    if n_cfg < CONFIG_COUNT_MIN or n_cfg > CONFIG_COUNT_MAX:
        errs.append(
            f"config_count {n_cfg} not in [{CONFIG_COUNT_MIN}, {CONFIG_COUNT_MAX}] (records={n_rec})"
        )

    min_per = _min_records_per_strategy()
    for strat in VENTILATION_STRATEGIES:
        c = sum(1 for r in records if r["ventilation_strategy"] == strat)
        if c < min_per:
            errs.append(f"{strat} record count {c} < {min_per}")

    passive_low = [
        r
        for r in records
        if r["ventilation_strategy"] == "passive_stack"
        and r["heat_event_stage"] == "before_heat_event"
        and float(r["annual_energy_use"]) <= 85.0
    ]
    if passive_low:
        frac_bad = sum(1 for r in passive_low if float(r["occupant_comfort"]) < 60.0) / len(passive_low)
        if frac_bad < 0.55:
            errs.append(f"passive_stack low-energy comfort rule: frac<60 = {frac_bad:.2f}")

    for r in records:
        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo - 1e-6 or v > hi + 1e-6:
                errs.append(f"{r['design_id']} {k}={v} out of range")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "ventilation_strategy"),
        "id_field": str(sc.get("id_field") or "design_id"),
        "dimension_fields": list(sc.get("dimensions") or DIMENSION_KEYS),
        "tooltip_contract": ts.get("tooltip_contract"),
    }


def build_output_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    scenario_mode: str,
    profile: Dict[str, Any],
    derived_seed: int,
    instance_id: str,
    story: Dict[str, Any],
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    theme_id = str(theme.get("theme_id") or THEME_SLUG)
    title = str(theme.get("title") or "Parallel coordinates")
    scenario = str(theme.get("scenario") or "")
    tensions = list(theme.get("analysis_tensions") or [])

    variation_profile = {
        "seed_id": profile.get("seed_id"),
        "derived_seed": derived_seed,
        "scenario_mode": scenario_mode,
    }

    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": str(package.get("theme_package_id") or THEME_SLUG),
        "title": title,
        "scenario": scenario,
        "analysis_tensions": tensions,
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id", "")),
        "derived_seed": int(derived_seed),
        "variation_profile": variation_profile,
        "applied_mechanisms": [
            "cross_axis_tradeoff",
            "bottleneck_dimension",
            "subgroup_pathway_divergence",
            "profile_bundle_structure",
        ],
        "applied_events": [{"type": "heat_emergency_stress", "stage": "in_heat_event", "targets": ["passive_stack"]}],
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "axis_meta": AXIS_META,
        "default_axis_order": DEFAULT_AXIS_ORDER,
        "metric_directions": METRIC_DIRECTIONS,
        "anchors": story,
        "payload": {"kind": "tabular", "records": records},
    }


def write_dataset_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pl = payload.get("payload") or {}
    records = pl.get("records")
    if not isinstance(records, list):
        with path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=_JSON_COMPACT_SEP)
        return

    meta = {k: v for k, v in payload.items() if k != "payload"}
    kind = pl.get("kind", "tabular")
    with path.open("w", encoding="utf-8") as f:
        f.write("{")
        first = True
        for key, val in meta.items():
            if not first:
                f.write(",")
            first = False
            f.write(json.dumps(key, ensure_ascii=False))
            f.write(":")
            f.write(json.dumps(val, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
        f.write(',"payload":{"kind":')
        f.write(json.dumps(kind, ensure_ascii=False))
        f.write(',"records":[\n')
        last = len(records) - 1
        for i, row in enumerate(records):
            f.write(json.dumps(row, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
            if i != last:
                f.write(",")
            f.write("\n")
        f.write("]}}\n")


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    sp0 = (package.get("theme_spec") or {}).get("sampling_policy") or {}
    modes = list(sp0.get("scenario_modes") or ["baseline_profile_comparison"])
    profiles: List[Dict[str, Any]] = []
    for i, ds in enumerate(seeds[: max(10, len(seeds))]):
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": ds,
                "scenario_mode": modes[i % len(modes)],
                "event_strength_jitter": (i % 7) * 0.07,
            }
        )
    return profiles[:10] if len(profiles) >= 10 else profiles


def build_seed_json_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    sid = str(seed_id or "").strip()
    m = re.match(r"^seed_?(\d+)$", sid, re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", sid).strip("_")
    if safe:
        return f"{theme_slug}_{safe}.json"
    return f"{theme_slug}_seed{ordinal:02d}.json"


def generate_one(
    package: Dict[str, Any],
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 32,
) -> Dict[str, Any]:
    derived_seed = int(profile.get("derived_seed") or 101)
    last_err: Optional[Exception] = None
    theme_spec = package.get("theme_spec") or {}

    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 9973)
        records, scenario_mode = build_records(rng, theme_spec, profile)
        story = compute_story_metadata(records)
        errs = validate_records(records)
        if errs:
            last_err = RuntimeError("; ".join(errs[:8]))
            continue

        slug = str(package.get("theme_package_id") or THEME_SLUG)
        instance_id = f"{slug}_{profile.get('seed_id', 's')}_{int(instance_index):04d}"
        return build_output_payload(
            package,
            records,
            scenario_mode,
            profile,
            derived_seed,
            instance_id,
            story,
        )

    raise RuntimeError(f"failed after {max_attempts} attempts: {last_err}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_05_package_re.json"
    package = load_spec(pkg_path)
    profiles = build_seed_profiles(package)

    base_seed = int(args.seed) if args.seed is not None else int(profiles[0].get("derived_seed") or 101)

    if args.seed_plan:
        run_profiles = profiles
    else:
        n = max(1, int(args.count))
        if n <= len(profiles):
            run_profiles = profiles[:n]
        else:
            run_profiles = []
            for i in range(n):
                p = dict(profiles[i % len(profiles)])
                p["seed_id"] = f"seed_{i+1:02d}"
                p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)

    out_arg = Path(args.output) if args.output else None
    theme_slug = str(package.get("theme_package_id") or THEME_SLUG)

    if args.seed_plan or int(args.count) > 1:
        out_dir = out_arg if out_arg and (out_arg.suffix.lower() != ".json") else root / "outputs" / "data_json"
        if out_arg and out_arg.suffix.lower() == ".json":
            out_dir = out_arg.parent
    else:
        out_dir = root / "outputs" / "data_json"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i, prof in enumerate(run_profiles):
        if args.seed_plan:
            prof = dict(prof)
            if args.seed is not None:
                prof["derived_seed"] = base_seed + i * 17
        idx = int(args.instance_index) + i
        payload = generate_one(package, prof, idx)
        fname = build_seed_json_filename(theme_slug, str(prof.get("seed_id", "")), idx + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing to overwrite: {target}")
        write_dataset_json(target, payload)
        print(f"[ok] wrote {target}")


if __name__ == "__main__":
    try:
        main()
    except FileExistsError as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
