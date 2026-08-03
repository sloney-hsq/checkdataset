#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_03 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_03"
CHART_TYPE = "stacked_area"

SOURCES: Tuple[str, ...] = (
    "economy",
    "standard",
    "expedited",
    "replacement",
    "store_transfer",
    "warehouse_direct",
    "partner_fulfillment",
)

SOURCE_ORDER = {
    "economy": 0,
    "standard": 1,
    "expedited": 2,
    "replacement": 3,
    "store_transfer": 4,
    "warehouse_direct": 5,
    "partner_fulfillment": 6,
}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"eco_drop": 0.52, "exp_gain": 0.95, "rep_gain": 0.78, "total_vol": 0.03},
    "hidden_component_decline": {"eco_drop": 0.60, "exp_gain": 1.05, "rep_gain": 0.88, "total_vol": 0.04},
    "component_handoff": {"eco_drop": 0.58, "exp_gain": 1.18, "rep_gain": 0.92, "total_vol": 0.03},
    "normalized_share_shift": {"eco_drop": 0.62, "exp_gain": 1.02, "rep_gain": 0.85, "total_vol": 0.02},
    "optional_event_perturbation": {"eco_drop": 0.56, "exp_gain": 1.12, "rep_gain": 0.90, "total_vol": 0.05},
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


def recovery_phase_for_day(day: int) -> str:
    if day <= 27:
        return "pre_incident"
    if day <= 42:
        return "incident_active"
    if day <= 90:
        return "post_fix"
    return "stabilization"


def incident_flag_for_day(day: int) -> bool:
    return 28 <= day <= 42


def smoothstep(a: float, b: float, x: float) -> float:
    if x <= a:
        return 0.0
    if x >= b:
        return 1.0
    t = (x - a) / (b - a)
    return t * t * (3.0 - 2.0 * t)


def _shares_for_day(day: int, rng: random.Random, mp: Dict[str, float]) -> Dict[str, float]:
    inc = smoothstep(27.5, 42.5, float(day))
    post = smoothstep(40.0, 95.0, float(day))
    eco_drop = mp["eco_drop"]
    t = post * eco_drop
    economy = 0.33 * (1.0 - 0.62 * t) + 0.02 * math.sin(day / 11.0)
    expedited = 0.14 + 0.24 * post * mp["exp_gain"] + 0.06 * inc
    replacement = 0.045 + 0.14 * inc * mp["rep_gain"] + 0.07 * post
    standard = 0.21 - 0.03 * post + 0.01 * math.cos(day / 17.0)
    store_transfer = 0.075 + 0.012 * post
    warehouse_direct = 0.065 + 0.01 * inc
    partner = 0.05 + 0.008 * post

    base = {
        "economy": max(0.03, economy),
        "standard": max(0.03, standard),
        "expedited": max(0.03, expedited),
        "replacement": max(0.03, replacement),
        "store_transfer": max(0.03, store_transfer),
        "warehouse_direct": max(0.03, warehouse_direct),
        "partner_fulfillment": max(0.03, partner),
    }
    for k in list(base.keys()):
        base[k] *= 1.0 + rng.uniform(-0.05, 0.05)
    s = sum(base.values()) or 1.0
    return {k: v / s for k, v in base.items()}


def _total_for_day(day: int, rng: random.Random, mp: Dict[str, float]) -> float:
    base = 8200.0
    seasonal = 900.0 * math.sin(day / 22.0) + 420.0 * math.sin((day + 5) / 13.0)
    incident_mask = 1.0 - mp["total_vol"] * (0.35 if 28 <= day <= 42 else 0.0)
    noise = rng.uniform(-420.0, 420.0)
    total = (base + seasonal + noise) * incident_mask
    return clamp(total, 5200.0, 11200.0)


def _rank_map(day_rows: List[Dict[str, Any]], value_key: str) -> Dict[str, int]:
    ordered = sorted(
        day_rows,
        key=lambda r: (float(r[value_key]), -SOURCE_ORDER.get(str(r["shipping_mode"]), 99)),
        reverse=True,
    )
    return {str(r["shipping_mode"]): i + 1 for i, r in enumerate(ordered)}


def _margin_for_mode(mode: str, day: int, rng: random.Random) -> float:
    if mode == "expedited":
        v = rng.uniform(-130.0, -35.0)
        return clamp(v, -150.0, 450.0)
    if mode == "economy":
        return clamp(rng.uniform(260.0, 350.0), -150.0, 450.0)
    if mode == "replacement":
        return clamp(rng.uniform(-40.0, 180.0), -150.0, 450.0)
    if mode == "standard":
        return clamp(rng.uniform(40.0, 220.0), -150.0, 450.0)
    return clamp(rng.uniform(-20.0, 160.0), -150.0, 450.0)


def build_records(rng: random.Random, mode: str, profile_jitter: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mp = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"])
    mp = {
        "eco_drop": clamp(mp["eco_drop"] * (1.0 + 0.08 * profile_jitter), 0.35, 0.75),
        "exp_gain": clamp(mp["exp_gain"] * (1.0 + 0.05 * profile_jitter), 0.7, 1.4),
        "rep_gain": clamp(mp["rep_gain"] * (1.0 + 0.06 * profile_jitter), 0.6, 1.2),
        "total_vol": clamp(mp["total_vol"] * (1.0 + 0.1 * profile_jitter), 0.01, 0.08),
    }
    records: List[Dict[str, Any]] = []
    per_day_rows: Dict[int, List[Dict[str, Any]]] = {}
    eco_track: List[float] = []
    exp_track: List[float] = []

    for day in range(1, 157):
        shares = _shares_for_day(day, rng, mp)
        total = _total_for_day(day, rng, mp)
        phase = recovery_phase_for_day(day)
        inc_flag = incident_flag_for_day(day)
        day_rows: List[Dict[str, Any]] = []
        for src in SOURCES:
            share = clamp(shares[src], 0.02, 0.55)
            fo = clamp(total * share + rng.uniform(-140.0, 140.0), 50.0, 8500.0)
            mi = _margin_for_mode(src, day, rng)
            row = {
                "day_index": day,
                "shipping_mode": src,
                "fulfilled_orders": round(fo, 2),
                "margin_impact": round(mi, 2),
                "recovery_phase": phase,
                "incident_flag": inc_flag,
                "phase_label": phase,
            }
            day_rows.append(row)

        if day > 42:
            eco_row = next(r for r in day_rows if r["shipping_mode"] == "economy")
            if float(eco_row["fulfilled_orders"]) >= 1500.0:
                scale = 1350.0 / float(eco_row["fulfilled_orders"])
                for r in day_rows:
                    if r["shipping_mode"] == "economy":
                        r["fulfilled_orders"] = round(float(r["fulfilled_orders"]) * scale, 2)

        if day > 90:
            exp_row = next(r for r in day_rows if r["shipping_mode"] == "expedited")
            if float(exp_row["fulfilled_orders"]) <= 3000.0:
                need = 3100.0 - float(exp_row["fulfilled_orders"])
                exp_row["fulfilled_orders"] = round(float(exp_row["fulfilled_orders"]) + max(0.0, need), 2)

        if 28 <= day <= 42:
            rep_row = next(r for r in day_rows if r["shipping_mode"] == "replacement")
            if float(rep_row["fulfilled_orders"]) < 1050.0:
                rep_row["fulfilled_orders"] = round(rng.uniform(1100.0, 2200.0), 2)

        for r in day_rows:
            r["fulfilled_orders"] = clamp(float(r["fulfilled_orders"]), 50.0, 8500.0)
            r["margin_impact"] = round(clamp(float(r["margin_impact"]), -150.0, 450.0), 2)
            if r["shipping_mode"] == "expedited":
                r["margin_impact"] = round(clamp(float(r["margin_impact"]), -150.0, -1.0), 2)

        eco = next(r for r in day_rows if r["shipping_mode"] == "economy")
        ex = next(r for r in day_rows if r["shipping_mode"] == "expedited")
        eco_track.append(float(eco["fulfilled_orders"]) / max(1e-6, total))
        exp_track.append(float(ex["fulfilled_orders"]) / max(1e-6, total))

        per_day_rows[day] = day_rows
        records.extend(day_rows)

    story = {
        "record_count": len(records),
        "incident_window": {"start_day": 28, "end_day": 42},
        "economy_mean_share_pre": round(statistics.fmean(eco_track[:20]), 4),
        "economy_mean_share_post": round(statistics.fmean(eco_track[100:]), 4),
        "expedited_mean_share_post": round(statistics.fmean(exp_track[90:]), 4),
        "mode": mode,
    }
    return records, {"per_day_rows": per_day_rows, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 156 * len(SOURCES):
        errs.append(f"record_count={len(records)} expected={156 * len(SOURCES)}")

    per_day_rows: Dict[int, List[Dict[str, Any]]] = aux["per_day_rows"]
    for day in range(1, 157):
        rows = per_day_rows[day]
        ranks = _rank_map(rows, "fulfilled_orders")
        if day <= 20 and ranks.get("economy", 99) > 1:
            errs.append(f"economy not rank1 early day={day}")
            break
        if day >= 120 and ranks.get("expedited", 99) > 1:
            errs.append(f"expedited not rank1 late day={day}")
            break
        for r in rows:
            mode = str(r["shipping_mode"])
            fo = float(r["fulfilled_orders"])
            mi = float(r["margin_impact"])
            if mode not in SOURCES:
                errs.append(f"invalid shipping_mode={mode}")
            if mode == "expedited" and mi >= 0:
                errs.append("expedited margin must be negative")
                break
            if day > 42 and mode == "economy" and fo >= 1500.0:
                errs.append(f"economy fo too high day={day}")
                break
            if day > 90 and mode == "expedited" and fo <= 3000.0:
                errs.append(f"expedited fo too low day={day}")
                break
            if 28 <= day <= 42 and mode == "replacement" and fo <= 1000.0:
                errs.append(f"replacement spike weak day={day}")
                break
        if errs:
            break

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "day_index"),
        "group_by_field": str(sc.get("group_by_field") or "shipping_mode"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["fulfilled_orders", "margin_impact"]),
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
            "visual_profile": "event_driven_spike" if scenario_mode in ("optional_event_perturbation", "component_handoff") else "gradual_takeover",
        },
        "applied_mechanisms": [
            "total_growth_with_hidden_decline",
            "component_handoff",
            "normalized_share_reversal",
            "event_driven_mix_change",
        ],
        "applied_events": [{"type": "automation_glitch", "window": [28, 42], "targets": ["economy", "expedited", "replacement"]}],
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 24) -> Dict[str, Any]:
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_03_package_re.json"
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
