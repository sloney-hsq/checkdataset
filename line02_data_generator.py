#!/usr/bin/env python3
"""Package-driven data generator for line_02 (stdlib only). Telehealth missed-visit rates, 156 weeks x 7 regions."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_02"
CHART_TYPE = "line"

REGIONS: Tuple[str, ...] = (
    "Metro_North",
    "Metro_Central",
    "Metro_South",
    "Rural_East",
    "Rural_West",
    "Rural_Central",
    "Hybrid_Mixed",
)

METRO = frozenset({"Metro_North", "Metro_Central", "Metro_South"})
RURAL = frozenset({"Rural_East", "Rural_West", "Rural_Central"})

STAFFING: Dict[str, str] = {
    "Metro_North": "dedicated_staff",
    "Metro_Central": "shared_staff",
    "Metro_South": "contract_staff",
    "Rural_East": "shared_staff",
    "Rural_West": "contract_staff",
    "Rural_Central": "dedicated_staff",
    "Hybrid_Mixed": "shared_staff",
}

SCENARIO_MODES = [
    "baseline_progression",
    "local_global_mismatch",
    "lagged_response",
    "event_perturbation",
]

TOTAL_WEEKS = 156
RATE_LO, RATE_HI = 2.5, 18.5
EVENT_WEEK = 67


def clamp(v: float, lo: float = RATE_LO, hi: float = RATE_HI) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def choose_mode(rng: random.Random, package: Dict[str, Any]) -> str:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or SCENARIO_MODES)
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


def region_type_for(cr: str) -> str:
    if cr.startswith("Metro"):
        return "metro"
    if cr.startswith("Rural"):
        return "rural"
    return "hybrid"


def phase_label_for_week(w: int) -> str:
    if w <= 40:
        return "early_adoption"
    if w <= 66:
        return "mid_rollout"
    if w <= 90:
        return "automation_expansion"
    return "stabilization"


def automation_status_for_week(w: int) -> str:
    return "post_automation" if w >= EVENT_WEEK else "pre_automation"


def _metro_curve(w: int, rng: random.Random, offset: float, slope_scale: float) -> float:
    t = (w - 1) / float(TOTAL_WEEKS - 1)
    start = 11.5 + offset
    end = 4.0 + offset * 0.3
    base = start * (1 - t) + end * t
    noise = rng.gauss(0, 0.12 * slope_scale)
    return clamp(base + noise)


def _rural_curve(
    w: int,
    rng: random.Random,
    peak_w: int,
    peak_h: float,
    event_boost: float,
    mode: str,
) -> float:
    t0 = (w - 1) / float(TOTAL_WEEKS - 1)
    if w <= 20:
        base = 10.5 + w * 0.12 + rng.gauss(0, 0.18)
    elif w <= 45:
        span = max(1, 45 - 20)
        u = (w - 20) / float(span)
        peak_u = max(0.0, min(1.0, (peak_w - 20) / float(span)))
        if u <= peak_u:
            base = 12.0 + (peak_h - 12.0) * (u / peak_u if peak_u > 1e-6 else 1.0)
        else:
            base = peak_h - (w - peak_w) * 0.08
        base += rng.gauss(0, 0.2)
    else:
        pre = peak_h - (45 - peak_w) * 0.06 if peak_w <= 45 else peak_h
        decline = 0.14 if w < EVENT_WEEK else 0.22 + event_boost
        if w >= EVENT_WEEK:
            decline *= 1.35
        base = pre - (w - 45) * decline * 0.03 + rng.gauss(0, 0.15)
    if mode == "event_perturbation" and EVENT_WEEK <= w <= EVENT_WEEK + 3:
        base -= rng.uniform(0.2, 0.6)
    base = base * (1 - 0.25 * t0) + 4.2 * t0
    return clamp(base + rng.gauss(0, 0.08))


def _hybrid_curve(w: int, rng: random.Random, mode: str) -> float:
    mid_bump = 1.8 if 30 <= w <= 50 else 0.0
    vol = 2.5 if mode == "local_global_mismatch" else 1.2
    t = (w - 1) / float(TOTAL_WEEKS - 1)
    base = 12.0 - 7.5 * t + mid_bump + rng.gauss(0, vol * 0.06)
    return clamp(base)


def build_records(
    rng: random.Random,
    mode: str,
    profile_jitter: float,
    peak_w: int,
    crossover_hint: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    per_week: Dict[int, Dict[str, Dict[str, Any]]] = {}

    peak_h_re = clamp(17.0 + rng.uniform(0, 1.2) + profile_jitter * 0.4)
    peak_rw = clamp(peak_h_re - rng.uniform(0.8, 1.8))
    peak_rc = clamp(peak_h_re - rng.uniform(1.0, 2.2))
    event_boost = 0.15 if mode == "event_perturbation" else 0.08
    slope_scale = 1.0 + profile_jitter * 0.2

    for w in range(1, TOTAL_WEEKS + 1):
        week_map: Dict[str, Dict[str, Any]] = {}
        for cr in REGIONS:
            if cr in METRO:
                off = {"Metro_North": 0.0, "Metro_Central": 0.35, "Metro_South": 0.55}[cr]
                m = _metro_curve(w, rng, off, slope_scale)
            elif cr == "Rural_East":
                m = _rural_curve(w, rng, peak_w, peak_h_re, event_boost, mode)
            elif cr == "Rural_West":
                m = _rural_curve(w, rng, peak_w + rng.randint(-2, 2), peak_rw, event_boost * 0.9, mode)
            elif cr == "Rural_Central":
                m = _rural_curve(w, rng, peak_w + rng.randint(-1, 3), peak_rc, event_boost * 0.85, mode)
            else:
                m = _hybrid_curve(w, rng, mode)

            row = {
                "week_index": w,
                "missed_visit_rate": round(m, 3),
                "clinic_region": cr,
                "staffing_model": STAFFING[cr],
                "region_type": region_type_for(cr),
                "automation_status": automation_status_for_week(w),
                "phase_label": phase_label_for_week(w),
            }
            week_map[cr] = row
        per_week[w] = week_map

    _enforce_rank_constraints(per_week, rng, profile_jitter, peak_w)
    _recompute_derived(per_week)

    records: List[Dict[str, Any]] = []
    for w in range(1, TOTAL_WEEKS + 1):
        for cr in REGIONS:
            records.append(per_week[w][cr])

    story = _build_story(per_week, peak_w, crossover_hint)
    return records, {"per_week": per_week, "story": story, "peak_week": peak_w}


def _get_rates(week_map: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
    return {cr: float(week_map[cr]["missed_visit_rate"]) for cr in REGIONS}


def _set_rate(week_map: Dict[str, Dict[str, Any]], cr: str, val: float) -> None:
    week_map[cr]["missed_visit_rate"] = round(clamp(val), 3)


def _rank_asc(rates: Dict[str, float], cr: str) -> int:
    sorted_names = sorted(REGIONS, key=lambda x: rates[x])
    return sorted_names.index(cr) + 1


def _enforce_rank_constraints(
    per_week: Dict[int, Dict[str, Dict[str, Any]]],
    rng: random.Random,
    profile_jitter: float,
    peak_w: int,
) -> None:
    for w in range(1, TOTAL_WEEKS + 1):
        wm = per_week[w]
        rates = _get_rates(wm)

        if 1 <= w <= 20:
            rmn = rates["Metro_North"]
            others = [rates[c] for c in REGIONS if c != "Metro_North"]
            others_sorted = sorted(others)
            second = others_sorted[1] if len(others_sorted) > 1 else others_sorted[0]
            if rmn > second - 0.02:
                _set_rate(wm, "Metro_North", second - 0.15 - rng.uniform(0, 0.1))

        if 21 <= w <= 45:
            re = rates["Rural_East"]
            others = [rates[c] for c in REGIONS if c != "Rural_East"]
            others_sorted = sorted(others)
            need = others_sorted[-2] if len(others_sorted) >= 2 else others_sorted[-1]
            if re < need + 0.05:
                _set_rate(wm, "Rural_East", need + rng.uniform(0.2, 0.8))

        if 46 <= w <= 90:
            rates = _get_rates(wm)
            re = rates["Rural_East"]
            sorted_names = sorted(REGIONS, key=lambda x: rates[x])
            pos = sorted_names.index("Rural_East")
            if pos >= 4:
                fourth = rates[sorted_names[3]]
                _set_rate(wm, "Rural_East", fourth - rng.uniform(0.05, 0.25))

        if 91 <= w <= TOTAL_WEEKS:
            rates = _get_rates(wm)
            lo, hi = min(rates.values()), max(rates.values())
            if hi - lo > 3.0:
                mid = (hi + lo) / 2.0
                half = 1.45
                for cr in REGIONS:
                    v = rates[cr]
                    nv = mid + (v - mid) * (half / max((hi - lo) / 2, 0.001))
                    _set_rate(wm, "Metro_North" if cr == "Metro_North" else cr, nv)
                rates2 = _get_rates(wm)
                lo2, hi2 = min(rates2.values()), max(rates2.values())
                if hi2 - lo2 > 3.0:
                    shrink = 3.0 / (hi2 - lo2)
                    mid2 = (hi2 + lo2) / 2.0
                    for cr in REGIONS:
                        v = rates2[cr]
                        _set_rate(wm, cr, mid2 + (v - mid2) * shrink)

        if abs(w - peak_w) <= 1:
            rates = _get_rates(wm)
            re = rates["Rural_East"]
            w1 = _get_rates(per_week[1])["Rural_East"]
            if re < w1 + 4.0:
                _set_rate(wm, "Rural_East", w1 + 4.2 + rng.uniform(0, 0.5))


def _recompute_derived(per_week: Dict[int, Dict[str, Dict[str, Any]]]) -> None:
    for w in range(1, TOTAL_WEEKS + 1):
        for cr in REGIONS:
            r = per_week[w][cr]
            r["automation_status"] = automation_status_for_week(w)
            r["phase_label"] = phase_label_for_week(w)


def _build_story(per_week: Dict[int, Dict[str, Dict[str, Any]]], peak_w: int, crossover_hint: int) -> Dict[str, Any]:
    re_rates = [float(per_week[w]["Rural_East"]["missed_visit_rate"]) for w in range(1, TOTAL_WEEKS + 1)]
    peak_val = max(re_rates)
    peak_at = re_rates.index(peak_val) + 1
    mn_w156 = float(per_week[TOTAL_WEEKS]["Metro_North"]["missed_visit_rate"])
    re_w156 = float(per_week[TOTAL_WEEKS]["Rural_East"]["missed_visit_rate"])
    return {
        "rural_peak_week_target": peak_w,
        "rural_peak_week_actual": peak_at,
        "rural_peak_value": round(peak_val, 3),
        "crossover_week_hint": crossover_hint,
        "week156_metro_north": round(mn_w156, 3),
        "week156_rural_east": round(re_w156, 3),
        "automation_event_week": EVENT_WEEK,
    }


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != TOTAL_WEEKS * len(REGIONS):
        errs.append(f"record_count={len(records)} expected={TOTAL_WEEKS * len(REGIONS)}")

    per_week = aux["per_week"]
    for w in range(1, TOTAL_WEEKS + 1):
        wm = per_week[w]
        rates = _get_rates(wm)
        for cr in REGIONS:
            v = rates[cr]
            if not (RATE_LO <= v <= RATE_HI):
                errs.append(f"missed_visit_rate out of range w={w} {cr}={v}")

        if 1 <= w <= 20:
            if _rank_asc(rates, "Metro_North") > 2:
                errs.append(f"Metro_North rank>2 in week 1-20 w={w} rank={_rank_asc(rates,'Metro_North')}")

        if 21 <= w <= 45:
            if _rank_asc(rates, "Rural_East") < 6:
                errs.append(f"Rural_East not top2 highest w={w} rank={_rank_asc(rates,'Rural_East')}")

        if 46 <= w <= 90:
            if _rank_asc(rates, "Rural_East") > 4:
                errs.append(f"Rural_East rank>4 w={w} rank={_rank_asc(rates,'Rural_East')}")

        if 91 <= w <= TOTAL_WEEKS:
            lo, hi = min(rates.values()), max(rates.values())
            if hi - lo > 3.001:
                errs.append(f"convergence fail w={w} span={hi-lo}")

    re1 = float(per_week[1]["Rural_East"]["missed_visit_rate"])
    peak_re = max(float(per_week[w]["Rural_East"]["missed_visit_rate"]) for w in range(40, 51))
    if peak_re < re1 + 3.9:
        errs.append(f"rural peak bump too small peak={peak_re} w1={re1}")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    ts = package.get("theme_spec") or {}
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "clinic_region"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["missed_visit_rate"]),
        "tooltip_contract": ts.get("tooltip_contract") or {},
    }


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or SCENARIO_MODES))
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
        "title": str(theme.get("title") or "Line chart"),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": profile.get("seed_id"),
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "profile_jitter": profile.get("profile_jitter", 0.0),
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 16) -> Dict[str, Any]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        jitter = float(profile.get("profile_jitter") or 0.0)
        peak_w = 40 + (derived_seed % 11)
        crossover_hint = 100 + (derived_seed % 41)
        records, aux = build_records(rng, mode, jitter, peak_w, crossover_hint)
        errs = validate_records(records, aux)
        if errs:
            continue
        profile2 = dict(profile)
        profile2["derived_seed"] = derived_seed
        return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_02 data generator")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / f"zzz_{THEME_SLUG}_package_re.json"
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
                        "scenario_mode": SCENARIO_MODES[i % len(SCENARIO_MODES)],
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
        print(f"[ok] {target.name}")


if __name__ == "__main__":
    main()
