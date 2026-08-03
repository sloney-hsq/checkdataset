#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_07 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_07"
CHART_TYPE = "stacked_area"

CHANNELS: Tuple[str, ...] = (
    "organic_following",
    "paid_video_ads",
    "affiliate_mentions",
    "homepage_promo",
    "retention_return",
    "influencer_collab",
    "search_discovery",
)

# Tie-break when values equal: lower order value ranks higher (larger reach)
RANK_TIE_ORDER = {c: i for i, c in enumerate(CHANNELS)}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"organic_pre": 0.36, "paid_growth": 0.9, "noise": 0.04},
    "hidden_component_decline": {"organic_pre": 0.38, "paid_growth": 1.05, "noise": 0.03},
    "component_handoff": {"organic_pre": 0.35, "paid_growth": 1.2, "noise": 0.04},
    "normalized_share_shift": {"organic_pre": 0.37, "paid_growth": 1.0, "noise": 0.02},
    "optional_event_perturbation": {"organic_pre": 0.34, "paid_growth": 1.12, "noise": 0.05},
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


def _rank_reach(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    """Rank 1 = highest reach."""
    ordered = sorted(
        rows,
        key=lambda r: (-float(r["audience_reach"]), RANK_TIE_ORDER[str(r["acquisition_channel"])]),
    )
    return {str(r["acquisition_channel"]): i + 1 for i, r in enumerate(ordered)}


def _rank_ewt(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    ordered = sorted(
        rows,
        key=lambda r: (-float(r["engaged_watch_time"]), RANK_TIE_ORDER[str(r["acquisition_channel"])]),
    )
    return {str(r["acquisition_channel"]): i + 1 for i, r in enumerate(ordered)}


def _week_rows(records: List[Dict[str, Any]], week: int) -> List[Dict[str, Any]]:
    return [r for r in records if int(r["week_index"]) == week]


def base_weights_for_week(week: int, rng: random.Random, mp: Dict[str, float]) -> Dict[str, float]:
    """Target composition; normalized later."""
    t_pre = clamp((40 - week) / 39.0, 0.0, 1.0) if week <= 40 else 0.0
    t_inc = clamp((week - 41) / 14.0, 0.0, 1.0) if 41 <= week <= 55 else (1.0 if week > 55 else 0.0)
    t_rec = clamp((week - 69) / 40.0, 0.0, 1.0) if week >= 70 else 0.0

    organic_pre = mp["organic_pre"] + rng.uniform(-0.02, 0.02)
    # Early: organic dominant
    w_org = organic_pre * (0.55 + 0.45 * t_pre) * (1.0 - 0.85 * t_inc) * (0.35 + 0.65 * (1.0 - t_rec))
    # Incident crash
    if 42 <= week <= 55:
        w_org *= 0.18 + rng.uniform(0, 0.06)
    # Recovery: paid leads
    w_paid = (0.16 + 0.02 * rng.random()) * (1.0 + 0.2 * t_pre) * (1.0 + 1.1 * t_inc) * (1.35 + 0.85 * t_rec) * mp["paid_growth"]
    w_home = (0.10 + 0.01 * rng.random()) * (1.0 + 0.9 * t_inc) * (1.0 + 0.7 * t_rec)
    w_aff = (0.12 + rng.uniform(-0.01, 0.01)) * (1.0 - 0.15 * t_inc)
    w_ret = (0.14 + rng.uniform(-0.01, 0.01)) * (1.0 - 0.35 * t_rec)
    w_inf = (0.07 + rng.uniform(0, 0.02)) * (1.0 + 0.25 * t_rec)
    w_srch = (0.045 + rng.uniform(0, 0.01))

    w = {
        "organic_following": max(0.01, w_org),
        "paid_video_ads": max(0.01, w_paid),
        "affiliate_mentions": max(0.01, w_aff),
        "homepage_promo": max(0.01, w_home),
        "retention_return": max(0.01, w_ret),
        "influencer_collab": max(0.01, w_inf),
        "search_discovery": max(0.01, w_srch),
    }
    s = sum(w.values()) or 1.0
    return {k: v / s for k, v in w.items()}


def _efficiency(ch: str, rng: random.Random) -> float:
    if ch == "retention_return":
        return rng.uniform(1.05, 1.35)
    if ch == "organic_following":
        return rng.uniform(0.72, 0.95)
    if ch == "paid_video_ads":
        return rng.uniform(0.22, 0.38)
    if ch == "homepage_promo":
        return rng.uniform(0.28, 0.42)
    if ch == "affiliate_mentions":
        return rng.uniform(0.45, 0.62)
    if ch == "influencer_collab":
        return rng.uniform(0.5, 0.68)
    return rng.uniform(0.4, 0.55)


def campaign_phase_for_week(week: int) -> str:
    if week < 42:
        return "before_event_1"
    if week <= 70:
        return "in_event_1"
    return "after_event_1"


def stage_label_for_week(week: int) -> str:
    if week < 42:
        return "Pre-Misfire"
    if week <= 50:
        return "Misfire Period"
    return "Recovery Phase"


def build_records(rng: random.Random, mode: str, profile_jitter: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mp = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"])
    records: List[Dict[str, Any]] = []
    per_week: Dict[int, List[Dict[str, Any]]] = {}

    for week in range(1, 157):
        seasonal = 1.0 + 0.06 * math.sin(week / 11.0) + profile_jitter * 0.02
        incident_dip = 0.62 if 42 <= week <= 50 else 1.0
        recovery_boost = 1.0 + 0.12 * clamp((week - 51) / 25.0, 0.0, 1.0) if week >= 51 else 1.0
        baseline_total = 420000.0 * seasonal * incident_dip * recovery_boost
        baseline_total *= rng.uniform(0.92, 1.08)
        baseline_total = clamp(baseline_total, 120000.0, 920000.0)

        shares = base_weights_for_week(week, rng, mp)
        jittered = {c: shares[c] * rng.uniform(0.94, 1.06) for c in CHANNELS}
        sj = sum(jittered.values()) or 1.0
        jittered = {c: jittered[c] / sj for c in CHANNELS}

        week_rows: List[Dict[str, Any]] = []
        for ch in CHANNELS:
            reach = baseline_total * jittered[ch]
            reach = clamp(reach, 5000.0, 800000.0)
            eff = _efficiency(ch, rng)
            ewt = reach * eff * rng.uniform(0.88, 1.12)
            ewt = clamp(ewt, 100.0, 450000.0)
            phase = campaign_phase_for_week(week)
            inc = bool(42 <= week <= 50)
            row = {
                "week_index": week,
                "acquisition_channel": ch,
                "audience_reach": round(reach, 2),
                "engaged_watch_time": round(ewt, 2),
                "campaign_phase": phase,
                "incident_flag": inc,
                "stage_label": stage_label_for_week(week),
            }
            week_rows.append(row)
        per_week[week] = week_rows
        records.extend(week_rows)

    # Enforce rank constraints by small multiplicative nudges (iterative)
    for _ in range(6):
        ok = True
        for week in range(1, 157):
            rows = per_week[week]
            rr = _rank_reach(rows)
            er = _rank_ewt(rows)
            if 1 <= week <= 40 and rr["organic_following"] > 2:
                ok = False
                for r in rows:
                    if r["acquisition_channel"] == "organic_following":
                        r["audience_reach"] = round(float(r["audience_reach"]) * 1.12, 2)
                    elif r["acquisition_channel"] in ("paid_video_ads", "homepage_promo"):
                        r["audience_reach"] = round(float(r["audience_reach"]) * 0.94, 2)
            if 41 <= week <= 55 and rr["organic_following"] < 5:
                ok = False
                for r in rows:
                    if r["acquisition_channel"] == "organic_following":
                        r["audience_reach"] = round(float(r["audience_reach"]) * 0.88, 2)
                    elif r["acquisition_channel"] in ("paid_video_ads", "homepage_promo", "affiliate_mentions"):
                        r["audience_reach"] = round(float(r["audience_reach"]) * 1.05, 2)
            if week >= 70:
                if rr["paid_video_ads"] != 1:
                    ok = False
                    for r in rows:
                        if r["acquisition_channel"] == "paid_video_ads":
                            r["audience_reach"] = round(float(r["audience_reach"]) * 1.15, 2)
                        elif r["acquisition_channel"] != "paid_video_ads":
                            r["audience_reach"] = round(float(r["audience_reach"]) * 0.96, 2)
                if rr["organic_following"] < 4:
                    ok = False
                    for r in rows:
                        if r["acquisition_channel"] == "organic_following":
                            r["audience_reach"] = round(float(r["audience_reach"]) * 0.9, 2)
                        elif r["acquisition_channel"] in ("affiliate_mentions", "influencer_collab", "search_discovery"):
                            r["audience_reach"] = round(float(r["audience_reach"]) * 1.04, 2)
                if er["retention_return"] > 2:
                    ok = False
                    for r in rows:
                        if r["acquisition_channel"] == "retention_return":
                            r["engaged_watch_time"] = round(float(r["engaged_watch_time"]) * 1.18, 2)
                        elif r["acquisition_channel"] == "organic_following":
                            r["engaged_watch_time"] = round(float(r["engaged_watch_time"]) * 0.95, 2)
            for r in rows:
                r["audience_reach"] = clamp(float(r["audience_reach"]), 5000.0, 800000.0)
                r["engaged_watch_time"] = clamp(float(r["engaged_watch_time"]), 100.0, 450000.0)
        if ok:
            break

    story = {
        "record_count": len(records),
        "weeks": 156,
        "channels": len(CHANNELS),
        "mode": mode,
    }
    return records, {"per_week": per_week, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 156 * len(CHANNELS):
        errs.append(f"record_count={len(records)} expected={156 * len(CHANNELS)}")

    per_week: Dict[int, List[Dict[str, Any]]] = aux["per_week"]
    r30 = _rank_reach(_week_rows(records, 30))
    r50 = _rank_reach(_week_rows(records, 50))

    for week in range(1, 157):
        rows = per_week[week]
        rr = _rank_reach(rows)
        er = _rank_ewt(rows)
        if 1 <= week <= 40 and rr["organic_following"] > 2:
            errs.append(f"organic not top2 week={week} rank={rr['organic_following']}")
        if 41 <= week <= 55 and rr["organic_following"] < 5:
            errs.append(f"organic not low enough week={week} rank={rr['organic_following']}")
        if week >= 70:
            if rr["paid_video_ads"] != 1:
                errs.append(f"paid not rank1 week={week} rank={rr['paid_video_ads']}")
            if rr["organic_following"] < 4:
                errs.append(f"organic too high week={week} rank={rr['organic_following']}")
            if er["retention_return"] > 2:
                errs.append(f"retention ewt not top2 week={week} rank={er['retention_return']}")
        for r in rows:
            if int(r["week_index"]) != week:
                errs.append("week mismatch")
                break
            ar = float(r["audience_reach"])
            ew = float(r["engaged_watch_time"])
            if not (5000 <= ar <= 800000):
                errs.append(f"audience_reach range week={week} ch={r['acquisition_channel']}")
            if not (100 <= ew <= 450000):
                errs.append(f"engaged_watch_time range week={week} ch={r['acquisition_channel']}")

    if r30.get("organic_following", 9) <= 2 and r50.get("organic_following", 0) >= 5:
        if r50["organic_following"] - r30["organic_following"] < 3:
            errs.append("organic rank drop from w30 to w50 < 3")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "acquisition_channel"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["audience_reach", "engaged_watch_time"]),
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 32) -> Dict[str, Any]:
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_07_package_re.json"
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
