#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_02 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_02"
CHART_TYPE = "stacked_area"

CHANNELS: Tuple[str, ...] = (
    "community_partner",
    "crisis_walkin",
    "employer_screening",
    "mobile_clinic",
    "pharmacy_referral",
    "school_outreach",
    "self_booked",
    "teletriage",
)

SOURCE_ORDER = {c: i for i, c in enumerate(sorted(CHANNELS))}

BOTTOM_FOUR = ("pharmacy_referral", "community_partner", "mobile_clinic", "teletriage")

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"crisis_gain": 0.82, "employer_drop": 0.48, "school_drop": 0.32, "total_vol": 0.04},
    "hidden_component_decline": {"crisis_gain": 1.05, "employer_drop": 0.62, "school_drop": 0.42, "total_vol": 0.03},
    "component_handoff": {"crisis_gain": 1.25, "employer_drop": 0.55, "school_drop": 0.38, "total_vol": 0.04},
    "normalized_share_shift": {"crisis_gain": 0.98, "employer_drop": 0.66, "school_drop": 0.44, "total_vol": 0.02},
    "optional_event_perturbation": {"crisis_gain": 1.1, "employer_drop": 0.58, "school_drop": 0.40, "total_vol": 0.05},
}

NUMERIC_RANGES = {
    "week_index": (1, 156),
    "visit_count": (50.0, 80000.0),
    "share_value": (0.01, 0.55),
    "followup_rate": (0.10, 0.95),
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


def smoothstep(w: int, a: int, b: int) -> float:
    if w <= a:
        return 0.0
    if w >= b:
        return 1.0
    t = (w - a) / float(b - a)
    return t * t * (3.0 - 2.0 * t)


def program_phase_for_week(w: int) -> str:
    if w <= 50:
        return "baseline"
    if w <= 100:
        return "policy_transition"
    return "post_policy"


def benefit_policy_stage_label(w: int) -> str:
    if w < 65:
        return "before_policy_change"
    if w <= 78:
        return "during_policy_change"
    return "after_policy_change"


def benefit_policy_stage(w: int) -> str:
    return benefit_policy_stage_label(w)


def composition_shift_stage_label(w: int) -> str:
    return "pre_shift" if w < 90 else "post_shift"


def _raw_weights(w: int, rng: random.Random, mp: Dict[str, float]) -> Dict[str, float]:
    t = smoothstep(w, 55, 120)
    ev = 1.0 + 0.55 * mp["crisis_gain"] * t
    ed = 1.0 - mp["employer_drop"] * 0.22 * smoothstep(w, 48, 105)
    sd = 1.0 - mp["school_drop"] * 0.18 * smoothstep(w, 45, 100)

    crisis = 0.11 * ev + 0.04 * math.sin(w / 11.0)
    employer = 0.30 * ed
    school = 0.19 * sd
    self_b = 0.15 - 0.02 * (w - 1) / 155.0

    event_boost = 0.0
    tele_boost = 0.0
    if 65 <= w <= 78:
        event_boost = 0.10 + 0.04 * rng.random()
        tele_boost = 0.04 + 0.03 * rng.random()

    tele = 0.022 + tele_boost
    pharm = 0.018
    comm = 0.014
    mobile = 0.011

    crisis += event_boost

    raw = {
        "crisis_walkin": max(0.02, crisis),
        "employer_screening": max(0.02, employer),
        "school_outreach": max(0.02, school),
        "self_booked": max(0.02, self_b),
        "teletriage": max(0.01, tele),
        "pharmacy_referral": max(0.01, pharm),
        "community_partner": max(0.01, comm),
        "mobile_clinic": max(0.01, mobile),
    }
    s = sum(raw.values()) or 1.0
    return {k: v / s for k, v in raw.items()}


def _total_for_week(w: int, rng: random.Random, mp: Dict[str, float]) -> float:
    base = 12000.0 + w * 95.0
    wave = 400.0 * math.sin(w / 17.0) + 220.0 * math.sin((w + 3) / 9.0)
    mask = 1.0 - mp["total_vol"] * (0.08 if 60 <= w <= 120 else 0.0)
    noise = rng.uniform(-180.0, 180.0)
    total = (base + wave + noise) * mask
    return clamp(total, 8500.0, 78000.0)


def _rank_map(day_rows: List[Dict[str, Any]], value_key: str) -> Dict[str, int]:
    ordered = sorted(
        day_rows,
        key=lambda r: (float(r[value_key]), -SOURCE_ORDER.get(r["referral_channel"], 99)),
        reverse=True,
    )
    return {r["referral_channel"]: i + 1 for i, r in enumerate(ordered)}


def followup_for_channel(ch: str, rng: random.Random) -> float:
    if ch == "crisis_walkin":
        return round(rng.uniform(0.35, 0.52), 4)
    if ch in ("school_outreach", "employer_screening"):
        return round(rng.uniform(0.72, 0.90), 4)
    return round(rng.uniform(0.50, 0.88), 4)


def build_records(rng: random.Random, mode: str, profile_jitter: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mp = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"])
    records: List[Dict[str, Any]] = []
    per_week_rows: Dict[int, List[Dict[str, Any]]] = {}
    totals: List[float] = []
    bottom4_flags: List[bool] = []

    for w in range(1, 157):
        shares = _raw_weights(w, rng, mp)
        pj = 1.0 + (profile_jitter - 0.2) * 0.04
        shares = {k: clamp(v * pj, 0.008, 0.62) for k, v in shares.items()}
        ssum = sum(shares.values()) or 1.0
        shares = {k: v / ssum for k, v in shares.items()}

        total = _total_for_week(w, rng, mp)
        week_rows: List[Dict[str, Any]] = []
        for ch in CHANNELS:
            sh = clamp(shares[ch], NUMERIC_RANGES["share_value"][0], NUMERIC_RANGES["share_value"][1])
            vis = clamp(total * sh + rng.uniform(-80.0, 80.0), *NUMERIC_RANGES["visit_count"])
            vis = round(vis, 2)
            bp = benefit_policy_stage(w)
            row = {
                "week_index": w,
                "referral_channel": ch,
                "visit_count": vis,
                "share_value": round(sh, 6),
                "followup_rate": followup_for_channel(ch, rng),
                "program_phase": program_phase_for_week(w),
                "event_flag": bool(65 <= w <= 78),
                "benefit_policy_stage": bp,
                "benefit_policy_stage_label": benefit_policy_stage_label(w),
            }
            week_rows.append(row)

        for r in week_rows:
            r["composition_shift_stage"] = "pre_shift" if w < 90 else "post_shift"
            r["composition_shift_stage_label"] = composition_shift_stage_label(w)

        day_total = sum(float(r["visit_count"]) for r in week_rows) or 1.0
        for r in week_rows:
            sv = float(r["visit_count"]) / day_total
            r["share_value"] = round(clamp(sv, *NUMERIC_RANGES["share_value"]), 6)

        def _boost_crisis(target_rank_max: int) -> None:
            for _ in range(24):
                ranks2 = _rank_map(week_rows, "visit_count")
                if ranks2.get("crisis_walkin", 99) <= target_rank_max:
                    return
                cr = next(x for x in week_rows if x["referral_channel"] == "crisis_walkin")
                second = sorted(week_rows, key=lambda r: float(r["visit_count"]), reverse=True)[1]
                need = float(second["visit_count"]) * 1.02 + 50.0
                cr["visit_count"] = round(max(float(cr["visit_count"]), need), 2)

        ranks = _rank_map(week_rows, "visit_count")
        if 1 <= w <= 50 and ranks.get("employer_screening", 99) > 2:
            emp = next(x for x in week_rows if x["referral_channel"] == "employer_screening")
            cr = next(x for x in week_rows if x["referral_channel"] == "crisis_walkin")
            emp["visit_count"] = round(float(emp["visit_count"]) + float(cr["visit_count"]) * 0.08 + 200.0, 2)
        if 51 <= w <= 100:
            _boost_crisis(2)
        if w >= 101:
            _boost_crisis(1)

        day_total = sum(float(r["visit_count"]) for r in week_rows) or 1.0
        for r in week_rows:
            sv = float(r["visit_count"]) / day_total
            r["share_value"] = round(clamp(sv, *NUMERIC_RANGES["share_value"]), 6)

        b4 = sum(float(r["share_value"]) for r in week_rows if r["referral_channel"] in BOTTOM_FOUR)
        bottom4_flags.append(b4 < 0.08)

        per_week_rows[w] = week_rows
        records.extend(week_rows)
        totals.append(day_total)

    mono_ok = all(totals[i] <= totals[i + 1] + 1e-6 for i in range(len(totals) - 1))
    if not mono_ok:
        for i in range(1, len(totals)):
            if totals[i] < totals[i - 1]:
                scale = totals[i - 1] / max(totals[i], 1e-6) * 1.002
                w = i + 1
                for r in per_week_rows[w]:
                    r["visit_count"] = round(float(r["visit_count"]) * scale, 2)
                totals[i] = sum(float(r["visit_count"]) for r in per_week_rows[w])

    story = {
        "record_count": len(records),
        "policy_window": {"start_week": 65, "end_week": 78},
        "bottom_four_lt_8pct_weeks": sum(1 for b in bottom4_flags if b),
        "mode": mode,
    }
    return records, {"per_week_rows": per_week_rows, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 156 * len(CHANNELS):
        errs.append(f"record_count={len(records)} expected={156 * len(CHANNELS)}")

    per_week_rows: Dict[int, List[Dict[str, Any]]] = aux["per_week_rows"]
    for w in range(1, 157):
        rows = per_week_rows[w]
        ranks = _rank_map(rows, "visit_count")
        if 1 <= w <= 50 and ranks.get("employer_screening", 99) > 2:
            errs.append(f"employer_screening not top-2 week={w} rank={ranks.get('employer_screening')}")
            break
        if 51 <= w <= 100 and ranks.get("crisis_walkin", 99) > 2:
            errs.append(f"crisis_walkin not top-2 week={w}")
            break
        if 101 <= w <= 156 and ranks.get("crisis_walkin", 99) != 1:
            errs.append(f"crisis_walkin not rank 1 week={w}")
            break
        for r in rows:
            if r["referral_channel"] not in CHANNELS:
                errs.append("invalid channel")
            if not (50 <= float(r["visit_count"]) <= 80000):
                errs.append("visit_count range")
            if not (0.01 <= float(r["share_value"]) <= 0.55):
                errs.append("share_value range")

    b4_weeks = 0
    for w in range(1, 157):
        rows = per_week_rows[w]
        b4 = sum(float(r["share_value"]) for r in rows if r["referral_channel"] in BOTTOM_FOUR)
        if b4 < 0.08:
            b4_weeks += 1
    if b4_weeks < 62:
        errs.append(f"bottom_four<8% only {b4_weeks} weeks need>=62")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "y_axis_field": "visit_count",
        "group_by_field": str(sc.get("group_by_field") or "referral_channel"),
        "x_axis": str(sc.get("x_axis_field") or "week_index"),
        "y_axis": "visit_count",
        "y_axis_fields": list(sc.get("y_axis_fields") or ["visit_count", "share_value", "followup_rate"]),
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
    sid = str(profile.get("seed_id") or "seed_01")
    m = re.match(r"^seed_(\d+)$", sid, re.I)
    top_id = f"{slug}_seed{int(m.group(1)):02d}" if m else f"{slug}_{sid}"
    return {
        "id": top_id,
        "instance_id": sid,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": slug,
        "title": str(theme.get("title") or "Stacked area clinic visits"),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": sid,
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": sid,
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "visual_profile": "event_window" if scenario_mode == "optional_event_perturbation" else "gradual_handoff",
        },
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_02_package_re.json"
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
