#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_09 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_09"
CHART_TYPE = "stacked_area"

CROPS: Tuple[str, ...] = (
    "orchard",
    "leafy_greens",
    "pulses",
    "greenhouse_vines",
    "reseeded_fields",
    "cover_crops",
    "fallow_rotation",
)

CROP_ORDER = {c: i for i, c in enumerate(CROPS)}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"reseed_crush": 0.62, "winner_boost": 0.95, "total_wobble": 0.04},
    "hidden_component_decline": {"reseed_crush": 0.72, "winner_boost": 1.0, "total_wobble": 0.035},
    "component_handoff": {"reseed_crush": 0.58, "winner_boost": 1.12, "total_wobble": 0.045},
    "normalized_share_shift": {"reseed_crush": 0.68, "winner_boost": 1.0, "total_wobble": 0.04},
    "phase_regime_change": {"reseed_crush": 0.65, "winner_boost": 1.05, "total_wobble": 0.05},
    "optional_event_perturbation": {"reseed_crush": 0.70, "winner_boost": 1.08, "total_wobble": 0.055},
}

NUMERIC_RANGES = {
    "week_index": (1, 156),
    "productive_output": (50.0, 85000.0),
    "share_value": (0.05, 0.35),
    "water_use_efficiency": (0.8, 4.5),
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


def growth_phase_for_week(w: int) -> str:
    if w <= 51:
        return "pre_event"
    if w <= 65:
        return "in_event"
    if w <= 100:
        return "early_recovery"
    return "late_recovery"


def salinity_stage_for_week(w: int) -> str:
    if w < 52:
        return "before_salinity"
    if w <= 65:
        return "during_salinity"
    return "after_salinity"


def salinity_stage_label(w: int) -> str:
    m = {"before_salinity": "Before salinity", "during_salinity": "During salinity", "after_salinity": "After salinity"}
    return m[salinity_stage_for_week(w)]


def _share_weights(week: int, rng: random.Random, mp: Dict[str, float]) -> Dict[str, float]:
    t = (week - 1) / 155.0
    boost = mp["winner_boost"]
    s0 = {
        "orchard": 0.28,
        "leafy_greens": 0.10,
        "pulses": 0.15,
        "greenhouse_vines": 0.12,
        "reseeded_fields": 0.18,
        "cover_crops": 0.10,
        "fallow_rotation": 0.07,
    }
    s1 = {
        "orchard": 0.17,
        "leafy_greens": 0.09,
        "pulses": 0.21,
        "greenhouse_vines": 0.28,
        "reseeded_fields": 0.05,
        "cover_crops": 0.11,
        "fallow_rotation": 0.10,
    }
    wmap: Dict[str, float] = {}
    for k in CROPS:
        wmap[k] = s0[k] * (1 - t) + s1[k] * t
    if 52 <= week <= 65:
        ev = (week - 52) / 14.0
        wmap["reseeded_fields"] *= 0.22 + 0.12 * ev
    if week > 65:
        g = (week - 65) / 91.0
        wmap["greenhouse_vines"] *= 1.0 + 0.28 * boost * g + rng.uniform(-0.015, 0.015)
        wmap["pulses"] *= 1.0 + 0.20 * boost * g + rng.uniform(-0.015, 0.015)
        wmap["orchard"] *= 1.0 - 0.12 * g
        wmap["reseeded_fields"] *= 0.32 + 0.22 * math.exp(-(week - 66) / 14.0)
    if week >= 90:
        wmap["greenhouse_vines"] *= 1.06
        wmap["orchard"] *= 0.94
    for k in CROPS:
        wmap[k] *= 1.0 + rng.uniform(-0.025, 0.025)
        wmap[k] = max(0.012, wmap[k])
    ssum = sum(wmap.values()) or 1.0
    return {k: wmap[k] / ssum for k in CROPS}


def _total_for_week(week: int, rng: random.Random, mp: Dict[str, float]) -> float:
    t = (week - 1) / 155.0
    base = 52000.0 + 20500.0 * t
    wob = mp["total_wobble"]
    noise = rng.uniform(-900.0, 900.0) * (8.0 * wob + 0.5)
    wave = 1200.0 * math.sin((week - 1) / 19.0)
    return clamp(base + noise + wave, 18000.0, 88000.0)


def _water_eff(crop: str, week: int, rng: random.Random) -> float:
    base = {
        "orchard": 2.1,
        "leafy_greens": 2.4,
        "pulses": 2.8,
        "greenhouse_vines": 3.2,
        "reseeded_fields": 2.0,
        "cover_crops": 1.9,
        "fallow_rotation": 1.5,
    }[crop]
    if 52 <= week <= 65 and crop == "reseeded_fields":
        base *= 0.75
    if week > 90 and crop in ("greenhouse_vines", "pulses"):
        base += 0.15
    v = base + rng.uniform(-0.25, 0.25)
    return round(clamp(v, *NUMERIC_RANGES["water_use_efficiency"]), 3)


def _rank_by_field(rows: List[Dict[str, Any]], field: str) -> Dict[str, int]:
    ordered = sorted(rows, key=lambda r: (-float(r[field]), CROP_ORDER.get(str(r["crop_block"]), 99)))
    return {str(r["crop_block"]): i + 1 for i, r in enumerate(ordered)}


def build_records(rng: random.Random, mode: str, profile_jitter: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mp = dict(MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"]))
    mp["reseed_crush"] = clamp(float(mp["reseed_crush"]) * (1.0 + 0.08 * profile_jitter), 0.4, 0.85)
    records: List[Dict[str, Any]] = []
    per_week_rows: Dict[int, List[Dict[str, Any]]] = {}
    weekly_totals: List[float] = []

    for week in range(1, 157):
        weights = _share_weights(week, rng, mp)
        total = _total_for_week(week, rng, mp)
        day_rows: List[Dict[str, Any]] = []
        for crop in CROPS:
            sh = weights[crop]
            raw = total * sh + rng.uniform(-220.0, 220.0)
            po = clamp(raw, *NUMERIC_RANGES["productive_output"])
            row = {
                "week_index": week,
                "crop_block": crop,
                "productive_output": round(po, 2),
                "share_value": 0.0,
                "water_use_efficiency": _water_eff(crop, week, rng),
                "growth_phase": growth_phase_for_week(week),
                "event_flag": bool(52 <= week <= 65),
                "salinity_stage": salinity_stage_for_week(week),
                "salinity_stage_label": salinity_stage_label(week),
            }
            day_rows.append(row)

        wtot = sum(float(r["productive_output"]) for r in day_rows) or 1.0
        for r in day_rows:
            r["share_value"] = round(float(r["productive_output"]) / wtot, 4)
        weekly_totals.append(wtot)
        per_week_rows[week] = day_rows
        records.extend(day_rows)

    story = {
        "record_count": len(records),
        "salinity_window": {"start_week": 52, "end_week": 65},
        "weekly_total_w1": round(weekly_totals[0], 2),
        "weekly_total_w156": round(weekly_totals[155], 2),
        "growth_ratio": round(weekly_totals[155] / weekly_totals[0], 4) if weekly_totals[0] else 0.0,
        "mode": mode,
    }
    return records, {"per_week_rows": per_week_rows, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 156 * len(CROPS):
        errs.append(f"record_count={len(records)} expected={156 * len(CROPS)}")

    per_week_rows: Dict[int, List[Dict[str, Any]]] = aux["per_week_rows"]
    totals: List[float] = []
    for week in range(1, 157):
        rows = per_week_rows[week]
        totals.append(sum(float(r["productive_output"]) for r in rows))
        for r in rows:
            if str(r["crop_block"]) not in CROP_ORDER:
                errs.append(f"bad crop={r['crop_block']}")
            if not (1 <= int(r["week_index"]) <= 156):
                errs.append("week_index out of range")
            if not (NUMERIC_RANGES["productive_output"][0] <= float(r["productive_output"]) <= NUMERIC_RANGES["productive_output"][1]):
                errs.append(f"productive_output range week={week}")
            if not (NUMERIC_RANGES["water_use_efficiency"][0] <= float(r["water_use_efficiency"]) <= NUMERIC_RANGES["water_use_efficiency"][1]):
                errs.append("water_use_efficiency range")
            sv = float(r["share_value"])
            if not (0.012 <= sv <= 0.45):
                errs.append(f"share_value implausible week={week} crop={r['crop_block']}")

    if totals:
        if totals[155] < totals[0] * 1.34:
            errs.append(f"total growth too low: {totals[155]/totals[0]:.4f}")

    rows100 = per_week_rows.get(100, [])
    if rows100:
        ranks = _rank_by_field(rows100, "share_value")
        if ranks.get("greenhouse_vines", 99) >= ranks.get("orchard", 99):
            errs.append("greenhouse_vines should rank above orchard by share at week 100")
        rf = next((r for r in rows100 if r["crop_block"] == "reseeded_fields"), None)
        if rf and float(rf["share_value"]) > 0.09:
            errs.append("reseeded_fields share too high post-event")

    for week in range(66, 157):
        rows = per_week_rows[week]
        rf = next((r for r in rows if r["crop_block"] == "reseeded_fields"), None)
        if rf and float(rf["share_value"]) > 0.085:
            errs.append(f"reseeded_fields share cap week={week}")
            break

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    yf = list(sc.get("y_axis_fields") or ["productive_output"])
    for extra in ("share_value", "water_use_efficiency"):
        if extra not in yf:
            yf.append(extra)
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "crop_block"),
        "y_axis_fields": yf,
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
            "visual_profile": (
                "event_driven_sudden_change" if scenario_mode in ("component_handoff", "optional_event_perturbation") else "gradual_takeover"
            ),
        },
        "applied_mechanisms": [
            "total_growth_with_hidden_decline",
            "component_handoff",
            "normalized_share_reversal",
            "composition_regime_shift",
        ],
        "applied_events": [{"type": "salinity_intrusion", "window": [52, 65], "targets": ["reseeded_fields", "greenhouse_vines", "pulses"]}],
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 48) -> Dict[str, Any]:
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_09_package_re.json"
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
