#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_04 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_04"
CHART_TYPE = "stacked_area"

CORRIDORS: Tuple[str, ...] = (
    "coastal_express",
    "festival_shuttle",
    "freight_accompany",
    "harbor_commute",
    "inter_island",
    "island_leisure",
    "medical_access",
)

CORRIDOR_INDEX = {c: i for i, c in enumerate(CORRIDORS)}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"fest_boost": 2.8, "harbor_decay": 0.42, "total_vol": 0.04},
    "hidden_component_decline": {"fest_boost": 3.1, "harbor_decay": 0.48, "total_vol": 0.03},
    "component_handoff": {"fest_boost": 3.4, "harbor_decay": 0.45, "total_vol": 0.04},
    "normalized_share_shift": {"fest_boost": 2.9, "harbor_decay": 0.46, "total_vol": 0.02},
    "optional_event_perturbation": {"fest_boost": 3.6, "harbor_decay": 0.44, "total_vol": 0.05},
}

NUMERIC_RANGES = {
    "week_index": (1, 156),
    "passenger_count": (500.0, 85000.0),
    "share_value": (0.05, 0.45),
    "fare_yield": (8.5, 42.0),
}

EVENT_STAGE_BY_WEEK: List[str] = []
for w in range(1, 157):
    if w <= 44:
        EVENT_STAGE_BY_WEEK.append("before_festival_1")
    elif w <= 52:
        EVENT_STAGE_BY_WEEK.append("in_festival_1")
    elif w <= 96:
        EVENT_STAGE_BY_WEEK.append("between_festivals")
    elif w <= 104:
        EVENT_STAGE_BY_WEEK.append("in_festival_2")
    else:
        EVENT_STAGE_BY_WEEK.append("after_festival_2")

EVENT_LABELS = {
    "before_festival_1": "Before Festival 1",
    "in_festival_1": "In Festival 1",
    "between_festivals": "Between Festivals",
    "in_festival_2": "In Festival 2",
    "after_festival_2": "After Festival 2",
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


def season_phase_for_week(w: int) -> str:
    c = (w - 1) % 52
    if c < 16:
        return "off_peak"
    if c < 36:
        return "shoulder"
    return "peak_season"


def corridor_rank_order(w: int) -> List[str]:
    """Highest passenger_count first."""
    others_mid = ["festival_shuttle", "coastal_express", "freight_accompany", "medical_access", "inter_island"]
    if 1 <= w <= 44:
        return ["island_leisure", "harbor_commute"] + others_mid
    if 45 <= w <= 52:
        return ["festival_shuttle", "island_leisure", "coastal_express", "harbor_commute", "freight_accompany", "medical_access", "inter_island"]
    if 53 <= w <= 96:
        return ["island_leisure", "festival_shuttle", "coastal_express", "harbor_commute", "freight_accompany", "medical_access", "inter_island"]
    if 97 <= w <= 104:
        return ["festival_shuttle", "island_leisure", "coastal_express", "harbor_commute", "freight_accompany", "medical_access", "inter_island"]
    return ["island_leisure", "coastal_express", "festival_shuttle", "harbor_commute", "freight_accompany", "medical_access", "inter_island"]


def week_total_energy(w: int, rng: random.Random, t1: float) -> float:
    t = (w - 1) / 155.0
    seasonal = 2800.0 * math.sin(w / 11.0) + 900.0 * math.sin((w + 3) / 7.0)
    base = t1 * (1.0 + 0.25 * t)
    noise = rng.uniform(-900.0, 900.0)
    return clamp(base + seasonal + noise, 52000.0, 88000.0)


def harbor_target_abs(w: int, h1: float) -> float:
    t = (w - 1) / 155.0
    return clamp(h1 * (1.0 - 0.4 * t), 500.0, 85000.0)


def allocate_counts(total: float, hw: float, order: List[str], rng: random.Random) -> Dict[str, float]:
    """Assign strictly decreasing counts along ``order`` (index 0 = largest); fix harbor to ``hw``."""
    hb_i = order.index("harbor_commute")
    ratio = 0.58
    raw = [1000.0 * (ratio ** i) for i in range(7)]
    s0 = sum(raw)
    raw = [total * (x / s0) for x in raw]
    raw[hb_i] = hw
    others_idx = [i for i in range(7) if i != hb_i]
    old_oth = sum(raw[i] for i in others_idx)
    tgt_oth = total - hw
    if old_oth > 1e-6:
        fac = tgt_oth / old_oth
        for i in others_idx:
            raw[i] *= fac
    for i in range(6):
        if raw[i] <= raw[i + 1]:
            d = raw[i + 1] - raw[i] + 400.0 + rng.uniform(20.0, 180.0)
            raw[i] += d
            raw[i + 1] = max(500.0, raw[i + 1] - d * 0.35)
    s1 = sum(raw)
    raw = [x * total / s1 for x in raw]
    raw[hb_i] = hw
    oth_sum = sum(raw[i] for i in others_idx) or 1.0
    fac2 = (total - hw) / oth_sum
    for i in others_idx:
        raw[i] *= fac2
    raw[hb_i] = hw
    for i in range(6):
        if raw[i] <= raw[i + 1]:
            d = raw[i + 1] - raw[i] + 500.0
            raw[i] += d
            raw[i + 1] = max(500.0, raw[i + 1] - d * 0.5)
    s2 = sum(raw)
    raw = [x * total / s2 for x in raw]
    raw[hb_i] = hw
    for i in others_idx:
        raw[i] *= (total - hw) / sum(raw[j] for j in others_idx)
    raw[hb_i] = hw
    return {order[i]: max(500.0, raw[i]) for i in range(7)}


def _rank_map(day_rows: List[Dict[str, Any]], value_key: str) -> Dict[str, int]:
    ordered = sorted(day_rows, key=lambda r: float(r[value_key]), reverse=True)
    return {r["route_corridor"]: i + 1 for i, r in enumerate(ordered)}


def build_records(rng: random.Random, mode: str, profile_jitter: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    t1 = 69500.0 + rng.uniform(-800.0, 800.0)
    h1 = 15400.0 * (1.0 + profile_jitter * 0.04)

    records: List[Dict[str, Any]] = []
    per_week: Dict[int, List[Dict[str, Any]]] = {}
    totals_track: List[float] = []
    harbor_track: List[float] = []

    for w in range(1, 157):
        total = week_total_energy(w, rng, t1)
        hw = harbor_target_abs(w, h1)
        order = corridor_rank_order(w)
        counts = allocate_counts(total, hw, order, rng)

        day_rows: List[Dict[str, Any]] = []
        es = EVENT_STAGE_BY_WEEK[w - 1]
        sp = season_phase_for_week(w)
        st = sum(counts[c] for c in CORRIDORS) or 1.0

        for c in sorted(CORRIDORS):
            jitter = 1.0 + rng.uniform(-0.006, 0.006) * (1.0 + abs(profile_jitter))
            pc = clamp(counts[c] * jitter, *NUMERIC_RANGES["passenger_count"])
            share = clamp(pc / st, *NUMERIC_RANGES["share_value"])
            fy = clamp(12.0 + rng.uniform(-2.0, 2.0) * profile_jitter + CORRIDOR_INDEX.get(c, 0) * 0.35, *NUMERIC_RANGES["fare_yield"])
            row = {
                "week_index": w,
                "route_corridor": c,
                "passenger_count": round(pc, 2),
                "share_value": round(share, 6),
                "fare_yield": round(fy, 2),
                "season_phase": sp,
                "event_stage": es,
                "event_stage_label": EVENT_LABELS.get(es, es),
            }
            day_rows.append(row)

        st2 = sum(float(r["passenger_count"]) for r in day_rows) or 1.0
        for r in day_rows:
            r["share_value"] = round(clamp(float(r["passenger_count"]) / st2, *NUMERIC_RANGES["share_value"]), 6)

        per_week[w] = day_rows
        records.extend(day_rows)
        totals_track.append(sum(float(r["passenger_count"]) for r in day_rows))
        harbor_track.append(next(float(r["passenger_count"]) for r in day_rows if r["route_corridor"] == "harbor_commute"))

    story = {
        "record_count": len(records),
        "week_total_w1": round(totals_track[0], 2),
        "week_total_w156": round(totals_track[-1], 2),
        "harbor_w1": round(harbor_track[0], 2),
        "harbor_w156": round(harbor_track[-1], 2),
        "mode": mode,
    }
    return records, {"per_week": per_week, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    per_week: Dict[int, List[Dict[str, Any]]] = aux["per_week"]
    if len(records) != 156 * len(CORRIDORS):
        errs.append(f"record_count={len(records)} expected={156 * len(CORRIDORS)}")

    h1 = None
    t1 = None
    h156 = None
    t156 = None

    for w in range(1, 157):
        rows = per_week[w]
        ranks = _rank_map(rows, "passenger_count")
        fs = "festival_shuttle"
        il = "island_leisure"
        hc = "harbor_commute"

        if 1 <= w <= 44:
            if ranks.get(il, 99) != 1 or ranks.get(hc, 99) != 2:
                errs.append(f"rank window 1-44 week={w} il={ranks.get(il)} hc={ranks.get(hc)}")
                break
        if 45 <= w <= 52:
            if ranks.get(fs, 99) != 1 or ranks.get(il, 99) != 2:
                errs.append(f"rank festival1 week={w}")
                break
        if 53 <= w <= 96:
            if ranks.get(il, 99) != 1 or ranks.get(hc, 99) < 3:
                errs.append(f"rank mid week={w} hc_rank={ranks.get(hc)}")
                break
        if 97 <= w <= 104:
            if ranks.get(fs, 99) != 1 or ranks.get(il, 99) != 2:
                errs.append(f"rank festival2 week={w}")
                break
        if 105 <= w <= 156:
            if ranks.get(il, 99) != 1 or ranks.get(hc, 99) < 4:
                errs.append(f"rank late week={w} hc_rank={ranks.get(hc)}")
                break

        for r in rows:
            if not (500 <= float(r["passenger_count"]) <= 85000):
                errs.append(f"passenger_count range week={w}")
            if not (0.05 <= float(r["share_value"]) <= 0.45):
                errs.append(f"share_value range week={w}")

        if w == 1:
            t1 = sum(float(r["passenger_count"]) for r in rows)
            h1 = next(float(r["passenger_count"]) for r in rows if r["route_corridor"] == hc)
        if w == 156:
            t156 = sum(float(r["passenger_count"]) for r in rows)
            h156 = next(float(r["passenger_count"]) for r in rows if r["route_corridor"] == hc)

    if h1 and h156 and h156 > h1 * 0.62:
        errs.append(f"harbor decline check failed h1={h1} h156={h156}")
    if t1 and t156 and t156 < t1 * 1.22:
        errs.append(f"total growth check failed t1={t1} t156={t156}")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "route_corridor"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["passenger_count", "share_value", "fare_yield"]),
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
            "event_driven_mix_change",
        ],
        "applied_events": [
            {"type": "festival_window", "windows": [[45, 52], [97, 104]], "targets": ["festival_shuttle", "island_leisure"]},
            {"type": "commute_erosion", "window": [1, 156], "targets": ["harbor_commute"]},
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_04_package_re.json"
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
