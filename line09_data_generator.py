#!/usr/bin/env python3
"""Package-driven data generator for line_09 (stdlib only). Water conservation cohorts x 160 months."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_09"
CHART_TYPE = "line"

COHORTS: Tuple[str, ...] = (
    "vintage_1960s",
    "vintage_1970s",
    "vintage_1980s",
    "vintage_1990s",
    "vintage_2000s",
    "vintage_2010s",
    "vintage_2020s",
)

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_progression": {"noise": 0.45, "vol_cluster": 1.0, "leak_scale": 1.0},
    "cohort_divergence": {"noise": 0.55, "vol_cluster": 1.2, "leak_scale": 1.1},
    "regime_shift": {"noise": 0.5, "vol_cluster": 1.35, "leak_scale": 1.15},
    "event_perturbation": {"noise": 0.6, "vol_cluster": 1.5, "leak_scale": 1.2},
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def cohort_index(name: str) -> int:
    return COHORTS.index(name) if name in COHORTS else -1


def entity_status_for(cohort: str) -> str:
    if cohort in ("vintage_2020s", "vintage_2010s"):
        return "stable_improver"
    if cohort == "vintage_1980s":
        return "delayed_degrader"
    if cohort in ("vintage_1960s", "vintage_1970s"):
        return "volatile_risk"
    return "stable_improver"


# Piecewise anchors: L1 and L60 chosen so early reduction ranks separate cohorts; post-64 patched below.
L1_ANCHOR: Dict[str, float] = {
    "vintage_1960s": 146.5,
    "vintage_1970s": 141.0,
    "vintage_1980s": 135.0,
    "vintage_1990s": 126.0,
    "vintage_2000s": 119.0,
    "vintage_2010s": 111.0,
    "vintage_2020s": 103.0,
}
L60_ANCHOR: Dict[str, float] = {
    "vintage_1960s": 131.0,
    "vintage_1970s": 117.5,
    "vintage_1980s": 107.0,
    "vintage_1990s": 95.5,
    "vintage_2000s": 86.0,
    "vintage_2010s": 76.5,
    "vintage_2020s": 66.0,
}


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def liters_at(
    cohort: str,
    month: int,
    rng: random.Random,
    mode: str,
    crossover_month: int,
    pre_tight: float,
) -> float:
    """Synthetic liters_per_unit; lower is better conservation."""
    idx = cohort_index(cohort)
    md = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_progression"])
    noise_scale = float(md["noise"]) * (0.85 + pre_tight)
    l1 = L1_ANCHOR[cohort] + rng.gauss(0, 0.35)
    l60 = L60_ANCHOR[cohort] + rng.gauss(0, 0.35)

    if month <= 60:
        t = (month - 1) / 59.0 if month > 1 else 0.0
        v = _lerp(l1, l60, t)
        v += noise_scale * rng.gauss(0, 0.25)
    else:
        t60 = 1.0
        base60 = _lerp(l1, l60, t60)
        pm = month - 60
        if idx <= 2:
            bump = 0.42 * pm + 0.0065 * pm * pm
            if idx == 0:
                bump *= 1.35
            elif idx == 1:
                bump *= 1.12
            v = base60 + bump
        elif idx == 6:
            v = base60 - 0.62 * pm - 0.0028 * pm * pm
        elif idx == 5:
            v = base60 - 0.40 * pm - 0.0016 * pm * pm
        else:
            v = base60 - 0.12 * pm
        v += noise_scale * rng.gauss(0, 0.35)
        if 61 <= month <= 75 and idx <= 2:
            v += float(md["vol_cluster"]) * rng.gauss(0, 1.05)

    if cohort == "vintage_1960s" and month >= max(64, crossover_month - 1):
        v += 0.22 * (month - crossover_month + 1) * (0.65 + pre_tight)
    if cohort == "vintage_2010s" and month >= crossover_month:
        v -= 0.06 * (month - crossover_month)

    v += noise_scale * rng.gauss(0, 0.12)
    return clamp(round(v, 4), 45.0, 180.0)


def leak_at(
    cohort: str,
    month: int,
    rng: random.Random,
    mode: str,
    liters_val: float,
) -> float:
    idx = cohort_index(cohort)
    md = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_progression"])
    scale = float(md["leak_scale"])
    base = 0.9 + (6 - idx) * 0.55
    if idx == 0 and month >= 85:
        base += 1.85
    if month > 70 and idx <= 1:
        base += 0.14 * (month - 70) * scale
    elif month > 74 and idx == 2:
        base += 0.09 * (month - 74) * scale
    elif idx >= 5:
        base = 0.55 + 0.2 * rng.random()
    if month > 64 and idx <= 2:
        base += max(0.0, liters_val - 85.0) * 0.022
    v = base + rng.gauss(0, 0.32 * scale)
    return clamp(round(v, 4), 0.5, 12.0)


def reduction_rate(per_m: Dict[int, Dict[str, float]], cohort: str, m: int) -> float:
    """Cumulative reduction from month 1 to m (higher = better)."""
    l1 = per_m[1][cohort]
    lm = per_m[m][cohort]
    return l1 - lm


def rank_by_reduction(per_m: Dict[int, Dict[str, float]], m: int, cohort: str) -> int:
    """1 = best (largest reduction)."""
    reds = [(reduction_rate(per_m, c, m), c) for c in COHORTS]
    reds.sort(reverse=True, key=lambda x: x[0])
    for i, (_, c) in enumerate(reds, start=1):
        if c == cohort:
            return i
    return 8


def build_records(
    rng: random.Random, mode: str, profile_jitter: float, crossover_month: int
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    pre_tight = 0.12 + profile_jitter * 0.04
    per_m: Dict[int, Dict[str, float]] = {m: {} for m in range(1, 161)}
    per_leak: Dict[int, Dict[str, float]] = {m: {} for m in range(1, 161)}

    for m in range(1, 161):
        for c in COHORTS:
            lv = liters_at(c, m, rng, mode, crossover_month, pre_tight)
            per_m[m][c] = lv
            per_leak[m][c] = leak_at(c, m, rng, mode, lv)

    records: List[Dict[str, Any]] = []
    # Repair pass: story guarantees
    others_ex = [per_m[160][c] for c in COHORTS if c != "vintage_2020s"]
    rival_min = min(others_ex)
    target_2020 = clamp(round(rival_min - 3.0, 4), 45.0, 180.0)
    per_m[160]["vintage_2020s"] = target_2020
    if per_m[160]["vintage_2020s"] >= rival_min - 1e-6:
        per_m[160]["vintage_2010s"] = clamp(round(per_m[160]["vintage_2010s"] + 4.0, 4), 45.0, 180.0)
        others_ex2 = [per_m[160][c] for c in COHORTS if c != "vintage_2020s"]
        per_m[160]["vintage_2020s"] = clamp(round(min(others_ex2) - 3.0, 4), 45.0, 180.0)

    mx_leak = max(per_leak[120][c] for c in COHORTS)
    per_leak[120]["vintage_1960s"] = clamp(round(min(12.0, mx_leak + 0.55), 4), 0.5, 12.0)
    for c in COHORTS:
        if c != "vintage_1960s" and per_leak[120][c] >= per_leak[120]["vintage_1960s"] - 1e-9:
            per_leak[120][c] = clamp(round(per_leak[120]["vintage_1960s"] - 0.12, 4), 0.5, 12.0)

    for m in range(1, 161):
        for c in COHORTS:
            lit = per_m[m][c]
            lk = per_leak[m][c]
            phase = "pre_recalibration" if m < 64 else "post_recalibration"
            rec = {
                "series_id": f"{c}_m{m:03d}",
                "month_index": m,
                "plumbing_age_band": c,
                "liters_per_unit": lit,
                "leak_ticket_rate": lk,
                "recalibration_flag": m == 64,
                "phase_label": phase,
                "entity_status_label": entity_status_for(c),
            }
            records.append(rec)

    story = {
        "record_count": len(records),
        "mode": mode,
        "crossover_month_hint": crossover_month,
        "vintage_1960s_liters_m160": per_m[160]["vintage_1960s"],
        "vintage_2020s_liters_m160": per_m[160]["vintage_2020s"],
        "vintage_1960s_leak_m120": per_leak[120]["vintage_1960s"],
    }
    aux = {"per_m": per_m, "per_leak": per_leak, "story": story}
    return records, aux


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    per_m = aux["per_m"]
    per_leak = aux["per_leak"]

    if len(records) != 7 * 160:
        errs.append(f"record_count={len(records)} expected=1120")

    for m in range(1, 161):
        for c in COHORTS:
            if c not in per_m[m]:
                errs.append(f"missing month {m} cohort {c}")
                return errs

    # recalibration_flag
    for m in range(1, 161):
        flag = any(r.get("recalibration_flag") for r in records if r["month_index"] == m)
        if m == 64:
            if not flag:
                errs.append("month 64 must have recalibration_flag true")
        else:
            if flag:
                errs.append(f"recalibration_flag true at month {m}")

    # Ranks: early window vintage_1960s bottom 3 by reduction (rank 5-7)
    for m in (30, 45, 60):
        rnk = rank_by_reduction(per_m, m, "vintage_1960s")
        if rnk < 5:
            errs.append(f"vintage_1960s reduction rank={rnk} at month {m} expected>=5")

    for m in (75, 90):
        rnk = rank_by_reduction(per_m, m, "vintage_1960s")
        if rnk > 2:
            pass  # should be worst or second worst: rank 6 or 7
        if rnk < 6:
            errs.append(f"vintage_1960s reduction rank={rnk} at month {m} expected 6 or 7")

    # Post-100: 1960s last rank
    rnk120 = rank_by_reduction(per_m, 120, "vintage_1960s")
    if rnk120 != 7:
        errs.append(f"vintage_1960s reduction rank at m120={rnk120} expected 7")

    # Leak: vintage_1960s first at month 120
    lk120 = [(per_leak[120][c], c) for c in COHORTS]
    lk120.sort(reverse=True)
    if lk120[0][1] != "vintage_1960s":
        errs.append(f"leak leader at m120 is {lk120[0][1]}, expected vintage_1960s")

    # vintage_2020s: lowest consumption at end (best conservation)
    vals160 = [per_m[160][c] for c in COHORTS]
    min_c = min(COHORTS, key=lambda c: per_m[160][c])
    if min_c != "vintage_2020s":
        errs.append(f"lowest liters at m160 is {min_c}, expected vintage_2020s")

    # Crossover 1960s above 2010s by month 160
    if per_m[160]["vintage_1960s"] <= per_m[160]["vintage_2010s"]:
        errs.append("crossover: vintage_1960s should exceed vintage_2010s liters by late window")

    # Range checks (sample)
    for rec in records[:50]:
        if not (45.0 <= float(rec["liters_per_unit"]) <= 180.0):
            errs.append(f"liters OOR at {rec['series_id']}")
            break
        if not (0.5 <= float(rec["leak_ticket_rate"]) <= 12.0):
            errs.append(f"leak OOR at {rec['series_id']}")
            break

    return errs


def choose_mode(rng: random.Random, package: Dict[str, Any]) -> str:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or list(MODE_DEFAULTS.keys()))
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
        "x_axis_field": str(sc.get("x_axis_field") or "month_index"),
        "group_by_field": str(sc.get("group_by_field") or "plumbing_age_band"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["liters_per_unit", "leak_ticket_rate"]),
        "tooltip_contract": ((package.get("theme_spec") or {}).get("tooltip_contract") or {}),
    }


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or list(MODE_DEFAULTS.keys())))
    profiles: List[Dict[str, Any]] = []
    for i, sd in enumerate(seeds[:10]):
        # Early vs late crossover diversity
        crossover = 88 + (i % 5) * 4 + (i // 5) * 6
        crossover = min(115, max(82, crossover))
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": sd,
                "scenario_mode": modes[i % len(modes)],
                "profile_jitter": round((i % 5) * 0.11, 3),
                "crossover_month": crossover,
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
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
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
            "crossover_month": profile.get("crossover_month"),
            "visual_profile": "regime_shift" if scenario_mode in ("regime_shift", "event_perturbation") else "cohort_divergence",
        },
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "payload": {
            "kind": "tabular",
            "records": records,
            "series_configuration": sc,
            "configuration": {
                "series_configuration": sc,
                "metric_pairs": ts.get("metric_pairs") or {},
                "layout_candidates": ts.get("layout_candidates") or [],
                "interaction_configuration": ts.get("interaction_configuration") or {},
            },
        },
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
    crossover = int(profile.get("crossover_month") or 95)
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        records, aux = build_records(
            rng, mode, float(profile.get("profile_jitter") or 0.0), crossover + attempt % 3
        )
        errs = validate_records(records, aux)
        if not errs:
            profile2 = dict(profile)
            profile2["derived_seed"] = derived_seed
            return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_09 data generator (stdlib only)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / "zzz_line_09_package_re.json"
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
                        "crossover_month": 90 + (i % 7),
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
        target.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        print(f"[ok] {target}")


if __name__ == "__main__":
    main()
