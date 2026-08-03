#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_01 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_01"
CHART_TYPE = "stacked_area"

SOURCES: Tuple[str, ...] = (
    "solar",
    "wind",
    "gas_peaker",
    "hydro_reserve",
    "imported_power",
    "battery_storage",
    "coal_baseload",
)

SOURCE_ORDER = {
    "coal_baseload": 0,
    "hydro_reserve": 1,
    "wind": 2,
    "solar": 3,
    "imported_power": 4,
    "gas_peaker": 5,
    "battery_storage": 6,
}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"hydro_drop": 0.48, "gas_gain": 0.82, "import_gain": 0.56, "total_vol": 0.04},
    "hidden_component_decline": {"hydro_drop": 0.62, "gas_gain": 1.05, "import_gain": 0.72, "total_vol": 0.03},
    "component_handoff": {"hydro_drop": 0.55, "gas_gain": 1.25, "import_gain": 0.58, "total_vol": 0.04},
    "normalized_share_shift": {"hydro_drop": 0.66, "gas_gain": 0.98, "import_gain": 0.78, "total_vol": 0.02},
    "optional_event_perturbation": {"hydro_drop": 0.58, "gas_gain": 1.1, "import_gain": 0.68, "total_vol": 0.05},
}

NUMERIC_RANGES = {
    "day_index": (1, 540),
    "megawatt_hours": (500.0, 85000.0),
    "share_value": (0.02, 0.45),
    "reserve_margin": (0.05, 0.35),
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def choose_mode(rng: random.Random, package: Dict[str, Any]) -> str:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or MODE_DEFAULTS.keys())
    priors = sp.get("mode_priors") or {}
    if not priors:
        return modes[rng.randrange(0, len(modes))]
    valid = [m for m in modes if m in priors]
    if not valid:
        return modes[rng.randrange(0, len(modes))]
    weights = [float(priors.get(m, 0.1)) for m in valid]
    total = sum(weights) or 1.0
    pick = rng.random() * total
    acc = 0.0
    for m, w in zip(valid, weights):
        acc += w
        if pick <= acc:
            return m
    return valid[-1]


def season_regime_for_day(day: int) -> str:
    if 1 <= day <= 180:
        return "wet_season"
    if 181 <= day <= 240:
        return "transition"
    if 241 <= day <= 420:
        return "dry_season"
    return "transition" if day <= 460 else "wet_season"


def drought_phase_label(day: int) -> str:
    if day < 300:
        return "before_drought"
    if day <= 420:
        return "in_drought"
    return "after_drought"


def drought_progress(day: int) -> float:
    if day < 300:
        return 0.0
    if day > 420:
        return 1.0
    return (day - 300) / 120.0


def _shares_for_day(day: int, rng: random.Random, mode_params: Dict[str, float], profile_jitter: float) -> Dict[str, float]:
    t = drought_progress(day)
    season_wave = math.sin(day / 26.0)
    solar_wave = max(0.0, math.sin((day - 20) / 18.0))
    wind_wave = math.sin((day + 37) / 21.0)

    hydro = 0.275 * (1.0 - mode_params["hydro_drop"] * t) + 0.012 * season_wave
    gas = 0.078 * (1.0 + mode_params["gas_gain"] * t) + 0.004 * max(0.0, -season_wave)
    imported = 0.118 * (1.0 + mode_params["import_gain"] * t) + 0.003 * max(0.0, season_wave)
    coal = 0.246 - 0.018 * t + 0.004 * math.sin(day / 31.0)
    solar = 0.122 + 0.03 * solar_wave
    wind = 0.098 + 0.016 * wind_wave
    battery = 0.063 + 0.014 * t + 0.005 * max(0.0, -wind_wave)

    if 325 <= day <= 365:
        gas += 0.012 + 0.008 * profile_jitter
        hydro -= 0.016 + 0.006 * profile_jitter
    if 350 <= day <= 390:
        imported += 0.009
        coal -= 0.005

    # Enforce package rank constraints in drought window (300-420):
    # hydro must be weak, gas/import/battery should rise.
    if day >= 300:
        d = clamp((day - 300) / 120.0, 0.0, 1.0)
        hydro *= 0.34 - 0.10 * d
        gas *= 2.20 + 0.30 * d
        imported *= 1.34 + 0.14 * d
        battery *= 1.62 + 0.26 * d
        coal *= 0.94 - 0.06 * d

    base = {
        "solar": solar,
        "wind": wind,
        "gas_peaker": gas,
        "hydro_reserve": hydro,
        "imported_power": imported,
        "battery_storage": battery,
        "coal_baseload": coal,
    }
    for key in list(base.keys()):
        base[key] = max(0.02, base[key] * (1.0 + rng.uniform(-0.06, 0.06)))

    s = sum(base.values()) or 1.0
    return {k: v / s for k, v in base.items()}


def _total_for_day(day: int, rng: random.Random, mode_params: Dict[str, float]) -> float:
    base = 75500.0
    seasonal = 3600.0 * math.sin(day / 40.0) + 2200.0 * math.sin((day + 12) / 15.0)
    drought_mask = 1.0 - mode_params["total_vol"] * (0.55 if 300 <= day <= 420 else 0.0)
    noise = rng.uniform(-1100.0, 1100.0)
    total = (base + seasonal + noise) * drought_mask
    return clamp(total, 65000.0, 82000.0)


def _rank_map(day_rows: List[Dict[str, Any]], value_key: str) -> Dict[str, int]:
    ordered = sorted(day_rows, key=lambda r: (float(r[value_key]), -SOURCE_ORDER.get(r["generation_source"], 99)), reverse=True)
    return {r["generation_source"]: i + 1 for i, r in enumerate(ordered)}


def build_records(rng: random.Random, mode: str, profile_jitter: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mode_params = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"])
    records: List[Dict[str, Any]] = []
    per_day_rows: Dict[int, List[Dict[str, Any]]] = {}
    drought_days: List[int] = []
    hydro_share_track: List[float] = []
    gas_import_share_track: List[float] = []
    reserve_margin_track: List[float] = []

    for day in range(1, 541):
        shares = _shares_for_day(day, rng, mode_params, profile_jitter)
        total = _total_for_day(day, rng, mode_params)
        season = season_regime_for_day(day)
        phase_label = drought_phase_label(day)
        shock_flag = bool(300 <= day <= 420)
        if shock_flag:
            drought_days.append(day)
        day_rows: List[Dict[str, Any]] = []
        for src in SOURCES:
            share = clamp(shares[src], NUMERIC_RANGES["share_value"][0], NUMERIC_RANGES["share_value"][1])
            mwh = clamp(total * share + rng.uniform(-180.0, 180.0), *NUMERIC_RANGES["megawatt_hours"])
            row = {
                "day_index": day,
                "generation_source": src,
                "megawatt_hours": round(mwh, 2),
                "share_value": round(share, 4),
                "reserve_margin": 0.0,  # recompute after day-level aggregate
                "season_regime": season,
                "shock_flag": shock_flag,
                "drought_phase_label": phase_label,
            }
            day_rows.append(row)

        day_total = sum(float(r["megawatt_hours"]) for r in day_rows) or 1.0
        share_by_src = {r["generation_source"]: float(r["megawatt_hours"]) / day_total for r in day_rows}
        hydro_s = share_by_src["hydro_reserve"]
        gas_s = share_by_src["gas_peaker"]
        imp_s = share_by_src["imported_power"]
        reserve = 0.17 + 0.42 * hydro_s - 0.21 * gas_s - 0.16 * imp_s + rng.uniform(-0.012, 0.012)
        reserve = clamp(reserve, *NUMERIC_RANGES["reserve_margin"])
        for r in day_rows:
            # Derived field recompute after all perturbations: same daily reserve context.
            r["reserve_margin"] = round(reserve, 4)

        hydro_share_track.append(hydro_s)
        gas_import_share_track.append(gas_s + imp_s)
        reserve_margin_track.append(reserve)
        per_day_rows[day] = day_rows
        records.extend(day_rows)

    story = {
        "record_count": len(records),
        "drought_window": {"start_day": 300, "end_day": 420},
        "hydro_mean_share_pre_drought": round(statistics.fmean(hydro_share_track[:280]), 4),
        "hydro_mean_share_drought": round(statistics.fmean(hydro_share_track[299:420]), 4),
        "gas_import_mean_share_pre_drought": round(statistics.fmean(gas_import_share_track[:280]), 4),
        "gas_import_mean_share_drought": round(statistics.fmean(gas_import_share_track[299:420]), 4),
        "reserve_margin_min": round(min(reserve_margin_track), 4),
        "reserve_margin_drought_mean": round(statistics.fmean(reserve_margin_track[299:420]), 4),
        "mode": mode,
    }
    return records, {"per_day_rows": per_day_rows, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 540 * len(SOURCES):
        errs.append(f"record_count={len(records)} expected={540 * len(SOURCES)}")

    per_day_rows: Dict[int, List[Dict[str, Any]]] = aux["per_day_rows"]
    hydro_below_battery_days = 0
    drought_totals: List[float] = []
    all_totals: List[float] = []
    for day in range(1, 541):
        rows = per_day_rows[day]
        ranks = _rank_map(rows, "megawatt_hours")
        if 1 <= day <= 180 and ranks.get("hydro_reserve", 99) > 2:
            errs.append(f"hydro rank >2 in early window day={day}")
            break
        if 300 <= day <= 420:
            if ranks.get("hydro_reserve", 0) < 5:
                errs.append(f"hydro rank <5 in drought day={day}")
                break
            if ranks.get("gas_peaker", 99) > 3:
                errs.append(f"gas_peaker rank >3 in drought day={day}")
                break
        if ranks.get("hydro_reserve", 0) > ranks.get("battery_storage", 99):
            hydro_below_battery_days += 1
        day_total = sum(float(r["megawatt_hours"]) for r in rows)
        all_totals.append(day_total)
        if 300 <= day <= 420:
            drought_totals.append(day_total)

        for r in rows:
            if r["generation_source"] not in SOURCES:
                errs.append(f"invalid source={r['generation_source']}")
            if not (1 <= int(r["day_index"]) <= 540):
                errs.append("day_index out of range")
            if not (0.02 <= float(r["share_value"]) <= 0.45):
                errs.append(f"share_value out of range day={day}")
            if not (0.05 <= float(r["reserve_margin"]) <= 0.35):
                errs.append(f"reserve_margin out of range day={day}")

    if hydro_below_battery_days < 1:
        errs.append("need at least one hydro_reserve below battery_storage rank day")

    if drought_totals and all_totals:
        baseline = statistics.fmean(all_totals[:240])
        d_mean = statistics.fmean(drought_totals)
        ratio = abs(d_mean - baseline) / baseline
        if ratio > 0.15:
            errs.append(f"drought total drift ratio too high: {ratio:.4f}")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "day_index"),
        "group_by_field": str(sc.get("group_by_field") or "generation_source"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["megawatt_hours", "share_value", "reserve_margin"]),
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
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": sd,
                "scenario_mode": modes[i % len(modes)],
                "profile_jitter": round((i % 5) * 0.11, 3),
            }
        )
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
        "title": str(theme.get("title") or "Stacked area demo"),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": profile.get("seed_id"),
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "visual_profile": "event_driven_sudden_change" if scenario_mode in ("component_handoff", "optional_event_perturbation") else "gradual_takeover",
        },
        "applied_mechanisms": [
            "total_growth_with_hidden_decline",
            "component_handoff",
            "normalized_share_reversal",
            "masked_lower_layer_signal",
        ],
        "applied_events": [
            {"type": "drought_regime", "window": [300, 420], "targets": ["hydro_reserve", "gas_peaker", "imported_power"]}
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 16) -> Dict[str, Any]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        records, aux = build_records(rng, mode, float(profile.get("profile_jitter") or 0.0))
        errs = validate_records(records, aux)
        if errs:
            continue
        profile2 = dict(profile)
        profile2["derived_seed"] = derived_seed
        return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_01_package_re.json"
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
                run_profiles.append(
                    {
                        "seed_id": f"seed_{i+1:02d}",
                        "derived_seed": base_seed + i * 131,
                        "scenario_mode": list(MODE_DEFAULTS.keys())[i % len(MODE_DEFAULTS)],
                        "profile_jitter": round((i % 5) * 0.11, 3),
                    }
                )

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
        target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"[ok] wrote {target.resolve()}")


if __name__ == "__main__":
    main()
