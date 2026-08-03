#!/usr/bin/env python3
"""Package-driven data generator for line_01 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_01"
CHART_TYPE = "line"

FORMULATIONS: Tuple[str, ...] = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8")
VULNERABLE = frozenset({"F1", "F2", "F3", "F4"})
RESILIENT = frozenset({"F5", "F6", "F7", "F8"})

NUMERIC_RANGES = {
    "pass_yield": (0.65, 0.98),
    "rework_rate": (0.02, 0.35),
    "cooling_cycle_count": (0, 45),
    "batch_volume": (50, 500),
}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_progression":   {"f3_early_adv": 0.10, "f3_late_drop": 0.15, "shock_mag": 0.20, "jitter": 0.030},
    "local_global_mismatch":  {"f3_early_adv": 0.12, "f3_late_drop": 0.18, "shock_mag": 0.25, "jitter": 0.040},
    "lagged_response":        {"f3_early_adv": 0.09, "f3_late_drop": 0.13, "shock_mag": 0.22, "jitter": 0.025},
    "regime_shift":           {"f3_early_adv": 0.11, "f3_late_drop": 0.20, "shock_mag": 0.28, "jitter": 0.045},
    "event_perturbation":     {"f3_early_adv": 0.13, "f3_late_drop": 0.16, "shock_mag": 0.30, "jitter": 0.050},
}

PHASE_WINDOWS = [
    (1,   40,  "ramp_up"),
    (41,  80,  "stable_production"),
    (81,  120, "stress_test"),
    (121, 180, "final_validation"),
]

STAGE_WINDOWS = [
    (1,   84,  "before_thermal_shock"),
    (85,  95,  "in_thermal_shock"),
    (96,  180, "after_thermal_shock"),
]


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def phase_for_day(day: int) -> str:
    for lo, hi, label in PHASE_WINDOWS:
        if lo <= day <= hi:
            return label
    return "final_validation"


def stage_for_day(day: int) -> str:
    for lo, hi, label in STAGE_WINDOWS:
        if lo <= day <= hi:
            return label
    return "after_thermal_shock"


def _base_pass_yield(form: str, day: int, params: Dict[str, float], frng: random.Random) -> float:
    adv = params["f3_early_adv"]
    drop = params["f3_late_drop"]
    jitter = params["jitter"]

    if form == "F3":
        early = min(day / 40.0, 1.0)
        base = 0.82 + adv * early
        if day > 85:
            decline = min((day - 85) / 95.0, 1.0) * (drop + 0.05)
            base -= decline
        noise = frng.gauss(0, jitter * 0.5)
    elif form == "F5":
        base = 0.72 + 0.14 * min(day / 140.0, 1.0)
        noise = frng.gauss(0, jitter * 0.4)
    elif form == "F8":
        if day < 60:
            base = 0.70 + frng.uniform(-0.02, 0.02)
        else:
            base = 0.70 + 0.12 * min((day - 60) / 120.0, 1.0)
        noise = frng.gauss(0, jitter * 0.5)
    elif form == "F1":
        base = 0.78 + 0.04 * min(day / 90.0, 1.0)
        if day > 90:
            base -= min((day - 90) / 90.0, 1.0) * 0.06
        noise = frng.gauss(0, jitter)
    elif form == "F2":
        base = 0.76 + 0.03 * min(day / 90.0, 1.0)
        if day > 95:
            base -= min((day - 95) / 85.0, 1.0) * 0.05
        noise = frng.gauss(0, jitter)
    elif form == "F4":
        base = 0.74 + 0.05 * min(day / 90.0, 1.0)
        if day > 88:
            base -= min((day - 88) / 92.0, 1.0) * 0.07
        noise = frng.gauss(0, jitter)
    elif form == "F6":
        base = 0.75 + 0.04 * min(day / 120.0, 1.0)
        noise = frng.gauss(0, jitter * 0.8)
    else:  # F7
        base = 0.73 + 0.05 * min(day / 130.0, 1.0)
        noise = frng.gauss(0, jitter * 0.9)

    return clamp(base + noise, *NUMERIC_RANGES["pass_yield"])


def _base_rework_rate(form: str, day: int, params: Dict[str, float], frng: random.Random) -> float:
    shock_mag = params["shock_mag"]

    if form in RESILIENT:
        return clamp(0.04 + frng.gauss(0, 0.008), 0.02, 0.085)

    base = 0.04 + frng.gauss(0, 0.008)
    if form == "F3" and day > 85:
        progress = min((day - 85) / 55.0, 1.0)
        base += shock_mag * progress
    elif form in VULNERABLE and day > 92:
        progress = min((day - 92) / 60.0, 1.0)
        base += shock_mag * 0.45 * progress

    return clamp(base, *NUMERIC_RANGES["rework_rate"])


def _cooling_cycle(form: str, day: int, frng: random.Random) -> int:
    rate = 0.22 if form in VULNERABLE else 0.16
    return int(clamp(day * rate + frng.gauss(0, 1.5), *NUMERIC_RANGES["cooling_cycle_count"]))


def build_records(
    rng: random.Random, mode: str, profile_jitter: float
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    params = dict(MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_progression"]))
    jscale = 1.0 + profile_jitter * rng.uniform(-0.25, 0.25)
    params = {k: v * jscale for k, v in params.items()}

    form_seeds = {f: rng.randint(1, 100000) for f in FORMULATIONS}

    # per_day: day -> form -> record_dict (same objects as in records list)
    per_day: Dict[int, Dict[str, Dict[str, Any]]] = {}
    records: List[Dict[str, Any]] = []

    for day in range(1, 181):
        phase = phase_for_day(day)
        stage = stage_for_day(day)
        day_data: Dict[str, Dict[str, Any]] = {}
        for form in FORMULATIONS:
            frng = random.Random(form_seeds[form] + day * 97 + 13)
            py = _base_pass_yield(form, day, params, frng)
            rr = _base_rework_rate(form, day, params, random.Random(form_seeds[form] + day * 97 + 37))
            cc = _cooling_cycle(form, day, random.Random(form_seeds[form] + day * 97 + 61))
            bv = int(clamp(200 + random.Random(form_seeds[form] + day * 97 + 79).gauss(0, 80), *NUMERIC_RANGES["batch_volume"]))
            rec = {
                "series_id": form,
                "day_index": day,
                "pass_yield": round(py, 4),
                "rework_rate": round(rr, 4),
                "cooling_cycle_count": cc,
                "batch_volume": bv,
                "phase_label": phase,
                "event_1_stage_label": stage,
                "event_1_stage": stage,
            }
            day_data[form] = rec
            records.append(rec)
        per_day[day] = day_data

    # Enforce rank constraints (in-place, same dict objects)

    # 1. F3 rank 1 on pass_yield at days 1-70
    for day in range(1, 71):
        d = per_day[day]
        f3_py = d["F3"]["pass_yield"]
        max_other = max(d[f]["pass_yield"] for f in FORMULATIONS if f != "F3")
        if f3_py <= max_other:
            boost = max_other - f3_py + random.Random(day * 31 + 1).uniform(0.012, 0.022)
            d["F3"]["pass_yield"] = round(clamp(f3_py + boost, *NUMERIC_RANGES["pass_yield"]), 4)

    # 2. F3 rank 4+ on pass_yield at days 71-110
    for day in range(71, 111):
        d = per_day[day]
        f3_py = d["F3"]["pass_yield"]
        others_sorted = sorted(
            [d[f]["pass_yield"] for f in FORMULATIONS if f != "F3"], reverse=True
        )
        rank = sum(1 for f in FORMULATIONS if f != "F3" and d[f]["pass_yield"] > f3_py) + 1
        if rank < 4 and len(others_sorted) >= 3:
            target = others_sorted[2] - random.Random(day * 53 + 3).uniform(0.010, 0.018)
            d["F3"]["pass_yield"] = round(clamp(target, *NUMERIC_RANGES["pass_yield"]), 4)

    # 3. F5 rank 1 on pass_yield at days 141-180
    for day in range(141, 181):
        d = per_day[day]
        f5_py = d["F5"]["pass_yield"]
        max_other = max(d[f]["pass_yield"] for f in FORMULATIONS if f != "F5")
        if f5_py <= max_other:
            boost = max_other - f5_py + random.Random(day * 79 + 7).uniform(0.010, 0.018)
            d["F5"]["pass_yield"] = round(clamp(f5_py + boost, *NUMERIC_RANGES["pass_yield"]), 4)

    # 4. Ensure resilient formulations rework_rate < 0.10
    for day in range(1, 181):
        for form in RESILIENT:
            if per_day[day][form]["rework_rate"] > 0.09:
                per_day[day][form]["rework_rate"] = round(
                    random.Random(day * 97 + ord(form[1])).uniform(0.03, 0.08), 4
                )

    # Story metadata
    f3_py_day70 = per_day[70]["F3"]["pass_yield"]
    f5_py_day180 = per_day[180]["F5"]["pass_yield"]
    f3_rework_max = max(per_day[d]["F3"]["rework_rate"] for d in range(85, 181))
    f5_rework_all = [per_day[d]["F5"]["rework_rate"] for d in range(1, 181)]

    story = {
        "record_count": len(records),
        "mode": mode,
        "f3_pass_yield_day70": round(f3_py_day70, 4),
        "f5_pass_yield_day180": round(f5_py_day180, 4),
        "f3_rework_rate_post_shock_max": round(f3_rework_max, 4),
        "f5_rework_rate_mean": round(statistics.fmean(f5_rework_all), 4),
        "shock_window": {"start_day": 85, "end_day": 95},
    }

    return records, {"per_day": per_day, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    per_day = aux["per_day"]

    expected_count = len(FORMULATIONS) * 180
    if len(records) != expected_count:
        errs.append(f"record_count={len(records)} expected={expected_count}")

    # F3 rank 1 at day 70
    if 70 in per_day:
        py70 = {f: per_day[70][f]["pass_yield"] for f in FORMULATIONS}
        rank_f3 = sum(1 for f in FORMULATIONS if f != "F3" and py70[f] > py70["F3"]) + 1
        if rank_f3 != 1:
            errs.append(f"F3 rank={rank_f3} at day70, expected 1")

    # F3 rank 4+ at day 90
    if 90 in per_day:
        py90 = {f: per_day[90][f]["pass_yield"] for f in FORMULATIONS}
        rank_f3 = sum(1 for f in FORMULATIONS if f != "F3" and py90[f] > py90["F3"]) + 1
        if rank_f3 < 4:
            errs.append(f"F3 rank={rank_f3} at day90, expected >= 4")

    # F5 rank 1 at day 160
    if 160 in per_day:
        py160 = {f: per_day[160][f]["pass_yield"] for f in FORMULATIONS}
        rank_f5 = sum(1 for f in FORMULATIONS if f != "F5" and py160[f] > py160["F5"]) + 1
        if rank_f5 != 1:
            errs.append(f"F5 rank={rank_f5} at day160, expected 1")

    # Resilient rework_rate < 0.10
    for day in range(1, 181):
        for form in RESILIENT:
            rr = per_day[day][form]["rework_rate"]
            if rr > 0.10:
                errs.append(f"{form} rework_rate={rr} > 0.10 at day {day}")
                break

    # Field ranges
    for rec in records:
        if not (NUMERIC_RANGES["pass_yield"][0] <= float(rec["pass_yield"]) <= NUMERIC_RANGES["pass_yield"][1]):
            errs.append(f"pass_yield={rec['pass_yield']} OOR at {rec['series_id']} d{rec['day_index']}")
            break
        if not (NUMERIC_RANGES["rework_rate"][0] <= float(rec["rework_rate"]) <= NUMERIC_RANGES["rework_rate"][1]):
            errs.append(f"rework_rate={rec['rework_rate']} OOR at {rec['series_id']} d{rec['day_index']}")
            break

    return errs


def choose_mode(rng: random.Random, package: Dict[str, Any]) -> str:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or MODE_DEFAULTS.keys())
    priors = sp.get("mode_priors") or {}
    if not priors:
        return modes[rng.randrange(len(modes))]
    valid = [m for m in modes if m in priors]
    if not valid:
        return modes[rng.randrange(len(modes))]
    weights = [float(priors.get(m, 0.1)) for m in valid]
    total = sum(weights) or 1.0
    pick = rng.random() * total
    acc = 0.0
    for m, w in zip(valid, weights):
        acc += w
        if pick <= acc:
            return m
    return valid[-1]


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "day_index"),
        "group_by_field": str(sc.get("group_by_field") or "series_id"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["pass_yield", "rework_rate"]),
        "tooltip_contract": ((package.get("theme_spec") or {}).get("tooltip_contract") or {}),
    }


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or MODE_DEFAULTS.keys()))
    profiles: List[Dict[str, Any]] = []
    for i, sd in enumerate(seeds[:10]):
        profiles.append({
            "seed_id": f"seed_{i+1:02d}",
            "derived_seed": sd,
            "scenario_mode": modes[i % len(modes)],
            "profile_jitter": round((i % 5) * 0.11, 3),
        })
    return profiles


def build_instance_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    profile: Dict[str, Any],
    scenario_mode: str,
    story: Dict[str, Any],
    instance_index: int,
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    theme_id = str(theme.get("theme_id") or THEME_SLUG)
    slug = str(package.get("theme_package_id") or THEME_SLUG)
    instance_id = f"{slug}_{profile.get('seed_id')}_{instance_index:04d}"
    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": slug,
        "title": str(theme.get("title") or "Line chart demo"),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": profile.get("seed_id"),
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "visual_profile": (
                "event_driven_regime_shift"
                if scenario_mode in ("regime_shift", "event_perturbation")
                else "gradual_reversal"
            ),
        },
        "applied_mechanisms": [
            "crossing_trajectories",
            "lagged_response",
            "regime_shift",
            "secondary_metric_qualification",
        ],
        "applied_events": [
            {"type": "thermal_shock", "window": [85, 95], "targets": ["F1", "F2", "F3", "F4"]}
        ],
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "payload": {"kind": "tabular", "records": records},
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def generate_one(
    package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 16
) -> Dict[str, Any]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        records, aux = build_records(rng, mode, float(profile.get("profile_jitter") or 0.0))
        errs = validate_records(records, aux)
        if not errs:
            profile2 = dict(profile)
            profile2["derived_seed"] = derived_seed
            return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_01 data generator (stdlib only)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / "zzz_line_01_package_re.json"
    package = load_json(package_path)
    profiles = build_seed_profiles(package)
    base_seed = int(args.seed) if args.seed is not None else int(profiles[0]["derived_seed"])

    if args.seed_plan:
        run_profiles = [dict(p) for p in profiles]
        if args.seed is not None:
            for i, p in enumerate(run_profiles):
                p["derived_seed"] = base_seed + i * 17
    else:
        n = max(1, int(args.count))
        run_profiles = []
        for i in range(n):
            if i < len(profiles):
                p = dict(profiles[i])
                if args.seed is not None:
                    p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)
            else:
                run_profiles.append({
                    "seed_id": f"seed_{i+1:02d}",
                    "derived_seed": base_seed + i * 131,
                    "scenario_mode": list(MODE_DEFAULTS.keys())[i % len(MODE_DEFAULTS)],
                    "profile_jitter": round((i % 5) * 0.11, 3),
                })

    out_arg = Path(args.output) if args.output else None
    if out_arg and out_arg.suffix.lower() == ".json":
        out_dir = out_arg.parent
        force_single_name = out_arg.name if len(run_profiles) == 1 else None
    else:
        out_dir = out_arg if out_arg else root / "outputs" / "data_json"
        force_single_name = None
    out_dir.mkdir(parents=True, exist_ok=True)

    slug = str(package.get("theme_package_id") or THEME_SLUG)
    for i, prof in enumerate(run_profiles):
        payload = generate_one(package, prof, int(args.instance_index) + i)
        fname = force_single_name or seed_filename(slug, str(prof.get("seed_id")), i + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing overwrite: {target}")
        target.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        print(f"[ok] {target}")


if __name__ == "__main__":
    main()
