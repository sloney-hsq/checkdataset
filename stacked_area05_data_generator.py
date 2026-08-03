#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_05 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_05"
CHART_TYPE = "stacked_area"

ACTIVITIES: Tuple[str, ...] = (
    "live_class",
    "guided_practice",
    "peer_group",
    "revision_drill",
    "last_minute_cram",
    "independent_study",
    "assessment_prep",
)

ACTIVITY_ORDER = {a: i for i, a in enumerate(ACTIVITIES)}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"struct_drop": 0.62, "cram_gain": 0.92, "rev_gain": 0.78, "total_wobble": 0.055},
    "hidden_component_decline": {"struct_drop": 0.72, "cram_gain": 1.05, "rev_gain": 0.88, "total_wobble": 0.045},
    "component_handoff": {"struct_drop": 0.58, "cram_gain": 1.18, "rev_gain": 0.95, "total_wobble": 0.06},
    "normalized_share_shift": {"struct_drop": 0.68, "cram_gain": 0.98, "rev_gain": 0.82, "total_wobble": 0.05},
    "optional_event_perturbation": {"struct_drop": 0.65, "cram_gain": 1.1, "rev_gain": 0.9, "total_wobble": 0.065},
}

NUMERIC_RANGES = {
    "week_index": (1, 156),
    "study_hours": (50.0, 8500.0),
    "readiness_score": (0.1, 1.0),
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


def term_phase_for_week(w: int) -> str:
    if w <= 51:
        return "foundation"
    if w <= 104:
        return "midterm"
    if w <= 130:
        return "advanced"
    return "final_prep"


def event_stage_label_for_week(w: int) -> str:
    if w < 52:
        return "before_midterm"
    if w < 130:
        return "post_midterm_decline"
    return "cram_phase"


def _shares_for_week(
    week: int,
    rng: random.Random,
    mode_params: Dict[str, float],
    profile_jitter: float,
) -> Dict[str, float]:
    post = clamp((week - 52) / 104.0, 0.0, 1.0) if week >= 52 else 0.0
    handoff = clamp((week - 78) / 78.0, 0.0, 1.0) if week >= 78 else 0.0
    season_wave = math.sin(week / 11.0)
    sd = mode_params["struct_drop"]
    cg = mode_params["cram_gain"]
    rg = mode_params["rev_gain"]
    j = 1.0 + 0.04 * profile_jitter

    live = 0.30 * (1.0 - sd * post) * j + 0.006 * season_wave
    guided = 0.25 * (1.0 - 0.85 * sd * post) * j + 0.004 * max(0.0, -season_wave)
    peer = 0.07 * (1.0 - 0.15 * post) + 0.003 * season_wave
    rev = 0.12 * (1.0 + rg * post) + 0.012 * handoff * cg
    cram = 0.08 * (1.0 + cg * post) + 0.018 * handoff * cg
    indep = 0.10 * (1.0 - 0.08 * post)
    assess = 0.08 * (1.0 - 0.05 * post)

    if 52 <= week <= 70:
        rev += 0.006 + 0.004 * profile_jitter
        live -= 0.005
    if week >= 104:
        cram += 0.04 * post
        live -= 0.02 * post

    base = {
        "live_class": max(0.02, live),
        "guided_practice": max(0.02, guided),
        "peer_group": max(0.02, peer),
        "revision_drill": max(0.02, rev),
        "last_minute_cram": max(0.02, cram),
        "independent_study": max(0.02, indep),
        "assessment_prep": max(0.02, assess),
    }
    for k in list(base.keys()):
        base[k] *= 1.0 + rng.uniform(-0.045, 0.045)
        base[k] = max(0.018, base[k])

    s = sum(base.values()) or 1.0
    return {k: v / s for k, v in base.items()}


def _total_for_week(week: int, rng: random.Random, mode_params: Dict[str, float]) -> float:
    tw = mode_params["total_wobble"]
    mean_t = 48500.0
    wave = mean_t * tw * math.sin((week - 1) / 17.0)
    wave2 = mean_t * (tw * 0.55) * math.sin((week + 3) / 9.0)
    noise = rng.uniform(-380.0, 380.0)
    total = mean_t + wave + wave2 + noise
    return clamp(total, 42000.0, 54000.0)


def _rank_positions(rows: List[Dict[str, Any]], value_key: str) -> Dict[str, int]:
    ordered = sorted(
        rows,
        key=lambda r: (-float(r[value_key]), ACTIVITY_ORDER.get(str(r["activity_type"]), 99)),
    )
    return {str(r["activity_type"]): i + 1 for i, r in enumerate(ordered)}


def _readiness_for(activity: str, week: int, rng: random.Random) -> float:
    post = clamp((week - 52) / 104.0, 0.0, 1.0)
    if activity == "live_class":
        v = 0.84 - 0.06 * post + rng.uniform(-0.03, 0.03)
    elif activity == "guided_practice":
        v = 0.74 - 0.05 * post + rng.uniform(-0.03, 0.03)
    elif activity == "last_minute_cram":
        v = 0.28 + 0.04 * post + rng.uniform(-0.03, 0.03)
    elif activity == "revision_drill":
        v = 0.52 + 0.05 * post + rng.uniform(-0.03, 0.03)
    elif activity == "peer_group":
        v = 0.58 + rng.uniform(-0.03, 0.03)
    elif activity == "independent_study":
        v = 0.61 + rng.uniform(-0.03, 0.03)
    else:
        v = 0.56 + rng.uniform(-0.03, 0.03)
    return round(clamp(v, *NUMERIC_RANGES["readiness_score"]), 4)


def _enforce_week_rank_constraints(rows: List[Dict[str, Any]], week: int) -> None:
    """Adjust study_hours in-place so package rank windows hold."""
    for _ in range(28):
        ranks = _rank_positions(rows, "study_hours")
        ok = True
        if 1 <= week <= 26:
            if ranks.get("live_class", 99) > 2:
                ok = False
                for r in rows:
                    if r["activity_type"] == "live_class":
                        r["study_hours"] = float(r["study_hours"]) * 1.08
                    elif r["activity_type"] != "live_class":
                        r["study_hours"] = float(r["study_hours"]) * 0.988
        if 52 <= week <= 104:
            if ranks.get("revision_drill", 99) > 3:
                ok = False
                for r in rows:
                    if r["activity_type"] == "revision_drill":
                        r["study_hours"] = float(r["study_hours"]) * 1.09
                    else:
                        r["study_hours"] = float(r["study_hours"]) * 0.985
        if 130 <= week <= 156:
            if ranks.get("last_minute_cram", 99) > 2:
                ok = False
                for r in rows:
                    if r["activity_type"] == "last_minute_cram":
                        r["study_hours"] = float(r["study_hours"]) * 1.09
                    else:
                        r["study_hours"] = float(r["study_hours"]) * 0.985
        for r in rows:
            r["study_hours"] = round(clamp(float(r["study_hours"]), *NUMERIC_RANGES["study_hours"]), 2)
        if ok:
            break


def _renormalize_week_total(rows: List[Dict[str, Any]], target: float) -> None:
    cur = sum(float(r["study_hours"]) for r in rows) or 1.0
    scale = target / cur
    for r in rows:
        r["study_hours"] = round(clamp(float(r["study_hours"]) * scale, *NUMERIC_RANGES["study_hours"]), 2)


def build_records(rng: random.Random, mode: str, profile_jitter: float) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mode_params = dict(MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"]))
    records: List[Dict[str, Any]] = []
    per_week_rows: Dict[int, List[Dict[str, Any]]] = {}
    weekly_totals: List[float] = []

    for week in range(1, 157):
        shares = _shares_for_week(week, rng, mode_params, profile_jitter)
        total = _total_for_week(week, rng, mode_params)
        day_rows: List[Dict[str, Any]] = []
        for act in ACTIVITIES:
            share = clamp(shares[act], 0.015, 0.95)
            hrs = total * share + rng.uniform(-140.0, 140.0)
            row = {
                "week_index": week,
                "activity_type": act,
                "study_hours": round(clamp(hrs, *NUMERIC_RANGES["study_hours"]), 2),
                "readiness_score": _readiness_for(act, week, rng),
                "term_phase": term_phase_for_week(week),
                "event_stage_label": event_stage_label_for_week(week),
            }
            day_rows.append(row)

        _enforce_week_rank_constraints(day_rows, week)
        tgt = total
        _renormalize_week_total(day_rows, tgt)
        _enforce_week_rank_constraints(day_rows, week)

        wtot = sum(float(r["study_hours"]) for r in day_rows)
        weekly_totals.append(wtot)
        per_week_rows[week] = day_rows
        records.extend(day_rows)

    # live_class highest readiness vs last_minute_cram lowest (soft check in story)
    story = {
        "record_count": len(records),
        "midterm_week": 52,
        "weekly_total_mean": round(statistics.fmean(weekly_totals), 2),
        "weekly_total_min": round(min(weekly_totals), 2),
        "weekly_total_max": round(max(weekly_totals), 2),
        "mode": mode,
    }
    return records, {"per_week_rows": per_week_rows, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 156 * len(ACTIVITIES):
        errs.append(f"record_count={len(records)} expected={156 * len(ACTIVITIES)}")

    per_week_rows: Dict[int, List[Dict[str, Any]]] = aux["per_week_rows"]
    totals: List[float] = []
    for week in range(1, 157):
        rows = per_week_rows[week]
        ranks = _rank_positions(rows, "study_hours")
        if 1 <= week <= 26 and ranks.get("live_class", 99) > 2:
            errs.append(f"live_class rank>2 week={week} ranks={ranks}")
            break
        if 52 <= week <= 104 and ranks.get("revision_drill", 99) > 3:
            errs.append(f"revision_drill not top3 week={week}")
            break
        if 130 <= week <= 156 and ranks.get("last_minute_cram", 99) > 2:
            errs.append(f"last_minute_cram rank>2 week={week}")
            break
        totals.append(sum(float(r["study_hours"]) for r in rows))
        for r in rows:
            if str(r["activity_type"]) not in ACTIVITY_ORDER:
                errs.append(f"bad activity={r['activity_type']}")
            if not (1 <= int(r["week_index"]) <= 156):
                errs.append("week_index out of range")
            if not (NUMERIC_RANGES["study_hours"][0] <= float(r["study_hours"]) <= NUMERIC_RANGES["study_hours"][1]):
                errs.append(f"study_hours range week={week} act={r['activity_type']}")
            if not (NUMERIC_RANGES["readiness_score"][0] <= float(r["readiness_score"]) <= NUMERIC_RANGES["readiness_score"][1]):
                errs.append("readiness_score range")

    if totals:
        m = statistics.fmean(totals)
        if m > 0 and (max(totals) - min(totals)) / m > 0.15:
            errs.append(f"weekly total drift ratio too high: {(max(totals)-min(totals))/m:.4f}")

    lc = [float(r["readiness_score"]) for r in records if r["activity_type"] == "live_class"]
    cr = [float(r["readiness_score"]) for r in records if r["activity_type"] == "last_minute_cram"]
    if lc and cr and statistics.fmean(lc) <= statistics.fmean(cr):
        errs.append("live_class readiness must exceed last_minute_cram on average")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "activity_type"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["study_hours", "readiness_score"]),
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
            "masked_lower_layer_signal",
        ],
        "applied_events": [
            {
                "type": "midterm_benchmark",
                "week": 52,
                "targets": ["live_class", "guided_practice", "revision_drill", "last_minute_cram"],
            }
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_05_package_re.json"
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
