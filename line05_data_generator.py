#!/usr/bin/env python3
"""Package-driven data generator for line_05 (stdlib only).

Eight subplans x 180 weeks; claims_rate + denied_followup_rate; rank constraints per zzz_line_05_package_re.json.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_05"
CHART_TYPE = "line"

SUBPLANS: Tuple[str, ...] = (
    "Subplan_HD1",
    "Subplan_HD2",
    "Subplan_Std1",
    "Subplan_Std2",
    "Subplan_Std3",
    "Subplan_Plus1",
    "Subplan_Plus2",
    "Subplan_Premium",
)

RISK_TIER: Dict[str, str] = {
    "Subplan_HD1": "high_deductible",
    "Subplan_HD2": "high_deductible",
    "Subplan_Std1": "standard",
    "Subplan_Std2": "standard",
    "Subplan_Std3": "standard",
    "Subplan_Plus1": "plus",
    "Subplan_Plus2": "plus",
    "Subplan_Premium": "premium",
}

CLAIMS_RANGE = (15.0, 95.0)
DENIED_RANGE = (0.05, 0.45)

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_progression": {"osc_amp": 4.0, "post_shock_amp": 1.35, "denial_rise": 0.22, "jitter": 1.2},
    "volatility_concentration": {"osc_amp": 5.5, "post_shock_amp": 1.55, "denial_rise": 0.28, "jitter": 1.4},
    "lagged_response": {"osc_amp": 4.2, "post_shock_amp": 1.4, "denial_rise": 0.26, "jitter": 1.25},
    "regime_shift": {"osc_amp": 4.8, "post_shock_amp": 1.65, "denial_rise": 0.24, "jitter": 1.35},
    "event_perturbation": {"osc_amp": 5.0, "post_shock_amp": 1.5, "denial_rise": 0.3, "jitter": 1.45},
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def phase_label_for_week(w: int) -> str:
    return "pre_notice" if w <= 72 else "post_notice"


def pay_cycle_flag_for_week(w: int) -> bool:
    return w % 4 == 0


def volatility_regime_for(subplan: str, w: int) -> str:
    if subplan == "Subplan_HD1":
        if w <= 40:
            return "stable"
        if w <= 120:
            return "oscillating"
        return "deteriorating"
    return "stable"


def _claims_baseline(subplan: str, w: int, frng: random.Random) -> float:
    if subplan == "Subplan_HD1":
        return 30.0 + frng.uniform(-2, 2)
    if subplan == "Subplan_HD2":
        return 44.0 + frng.uniform(-2, 3) + min(w, 120) * 0.02
    if subplan.startswith("Subplan_Std"):
        return 48.0 + frng.uniform(0, 4) + w * 0.03
    if subplan.startswith("Subplan_Plus"):
        return 52.0 + frng.uniform(0, 4) + w * 0.025
    if subplan == "Subplan_Premium":
        return 62.0 + frng.uniform(-1, 2) + math.sin(w / 25.0) * 0.8
    return 50.0


def _denial_baseline(subplan: str, w: int, frng: random.Random, params: Dict[str, float]) -> float:
    rise = params["denial_rise"]
    if subplan == "Subplan_HD1":
        base = 0.10 + frng.uniform(0, 0.02)
        if w > 100:
            lag = (w - 100) / 80.0
            base += rise * lag * lag
        if w > 120:
            base += (w - 120) / 120.0 * 0.18
        return base
    if subplan == "Subplan_Premium":
        return clamp(0.08 + frng.uniform(0, 0.03), *DENIED_RANGE)
    if subplan == "Subplan_Std2":
        base = 0.14 + frng.uniform(0, 0.02)
        if w > 110:
            base -= (w - 110) / 400.0
        return base
    return clamp(0.12 + frng.uniform(0, 0.08) + w / 2000.0, *DENIED_RANGE)


def build_records(
    rng: random.Random, mode: str, profile_jitter: float
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    params = dict(MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_progression"]))
    jscale = 1.0 + profile_jitter * rng.uniform(-0.2, 0.2)
    params = {k: float(v) * (jscale if k != "jitter" else v * jscale) for k, v in params.items()}

    per_week: Dict[int, Dict[str, Dict[str, Any]]] = {w: {} for w in range(1, 181)}

    for w in range(1, 181):
        phase = phase_label_for_week(w)
        pcf = pay_cycle_flag_for_week(w)
        for sp in SUBPLANS:
            sp_idx = SUBPLANS.index(sp)
            frng = random.Random(rng.randint(1, 10_000_000) + w * 131 + sp_idx * 104729)
            base_c = _claims_baseline(sp, w, frng)
            osc = 0.0
            if sp == "Subplan_HD1":
                amp = params["osc_amp"] * (1.15 if w > 72 else 1.0)
                if w > 72:
                    amp *= params["post_shock_amp"]
                osc = amp * math.sin(math.pi * w / 2.0)
            noise = frng.gauss(0, params["jitter"])
            cr = clamp(base_c + osc + noise, *CLAIMS_RANGE)
            dr = _denial_baseline(sp, w, frng, params)
            dr = clamp(dr + frng.gauss(0, 0.008), *DENIED_RANGE)
            per_week[w][sp] = {
                "subplan_id": sp,
                "week_index": w,
                "claims_rate": round(cr, 4),
                "denied_followup_rate": round(dr, 4),
                "risk_tier": RISK_TIER[sp],
                "pay_cycle_flag": pcf,
                "phase_label": phase,
                "volatility_regime_label": volatility_regime_for(sp, w),
            }

    # Rank enforcement: weeks 1-120 HD1 in bottom 3 by claims_rate (three smallest values)
    for w in range(1, 121):
        day = per_week[w]
        ranked = sorted(((sp, day[sp]["claims_rate"]) for sp in SUBPLANS), key=lambda x: x[1])
        smallest3 = {sp for sp, _ in ranked[:3]}
        if "Subplan_HD1" not in smallest3:
            third = ranked[2][1]
            day["Subplan_HD1"]["claims_rate"] = round(clamp(third - 0.8 - random.Random(w * 17 + 3).uniform(0.1, 0.6), *CLAIMS_RANGE), 4)

    # Weeks 121-180: HD1 highest denied_followup_rate; Premium among 3 smallest
    for w in range(121, 181):
        day = per_week[w]
        dvals = [(sp, day[sp]["denied_followup_rate"]) for sp in SUBPLANS]
        dvals.sort(key=lambda x: x[1])
        # HD1 max
        mx = dvals[-1][1]
        if day["Subplan_HD1"]["denied_followup_rate"] < mx:
            day["Subplan_HD1"]["denied_followup_rate"] = round(clamp(mx + 0.02, *DENIED_RANGE), 4)
        # Re-sort
        dvals = [(sp, day[sp]["denied_followup_rate"]) for sp in SUBPLANS]
        dvals.sort(key=lambda x: x[1])
        smallest3 = {sp for sp, _ in dvals[:3]}
        if "Subplan_Premium" not in smallest3:
            pr = day["Subplan_Premium"]["denied_followup_rate"]
            third = dvals[2][1]
            if pr > third:
                day["Subplan_Premium"]["denied_followup_rate"] = round(clamp(third - 0.02 - random.Random(w * 19 + 5).uniform(0, 0.02), *DENIED_RANGE), 4)
        # Re-assert HD1 max after premium adjust
        mx2 = max(day[sp]["denied_followup_rate"] for sp in SUBPLANS if sp != "Subplan_HD1")
        if day["Subplan_HD1"]["denied_followup_rate"] <= mx2:
            day["Subplan_HD1"]["denied_followup_rate"] = round(clamp(mx2 + 0.03, *DENIED_RANGE), 4)

    # Week 140: Subplan_Std2 denied_followup_rate < Subplan_HD1
    w140 = per_week[140]
    if w140["Subplan_Std2"]["denied_followup_rate"] >= w140["Subplan_HD1"]["denied_followup_rate"]:
        mid = w140["Subplan_HD1"]["denied_followup_rate"] - 0.04
        w140["Subplan_Std2"]["denied_followup_rate"] = round(clamp(mid, *DENIED_RANGE), 4)
    # Still need HD1 max at 140
    mx140 = max(w140[sp]["denied_followup_rate"] for sp in SUBPLANS if sp != "Subplan_HD1")
    if w140["Subplan_HD1"]["denied_followup_rate"] <= mx140:
        w140["Subplan_HD1"]["denied_followup_rate"] = round(clamp(mx140 + 0.04, *DENIED_RANGE), 4)

    records: List[Dict[str, Any]] = []
    for w in range(1, 181):
        for sp in SUBPLANS:
            records.append(per_week[w][sp])

    story = {
        "record_count": len(records),
        "mode": mode,
        "hd1_claims_week72": per_week[72]["Subplan_HD1"]["claims_rate"],
        "hd1_denial_week180": per_week[180]["Subplan_HD1"]["denied_followup_rate"],
        "premium_denial_week180": per_week[180]["Subplan_Premium"]["denied_followup_rate"],
        "std2_denial_week140": per_week[140]["Subplan_Std2"]["denied_followup_rate"],
        "policy_notice_week": 72,
    }

    return records, {"per_week": per_week, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    per_week = aux["per_week"]
    if len(records) != 8 * 180:
        errs.append(f"record_count={len(records)} expected={8*180}")

    # Bottom 3 = three smallest claims_rate values each week (weeks 1-120)
    for w in range(1, 121):
        day = per_week[w]
        asc = sorted((day[s]["claims_rate"] for s in SUBPLANS))
        hd = day["Subplan_HD1"]["claims_rate"]
        if hd > asc[2] + 1e-6:
            errs.append(f"Subplan_HD1 not in 3 smallest claims at week {w}")
            break

    for w in (130, 160, 180):
        day = per_week[w]
        dlist = sorted((day[s]["denied_followup_rate"] for s in SUBPLANS), reverse=True)
        if day["Subplan_HD1"]["denied_followup_rate"] < dlist[0] - 1e-9:
            errs.append(f"Subplan_HD1 not max denial at week {w}")
        asc_d = sorted((day[s]["denied_followup_rate"] for s in SUBPLANS))
        pr = day["Subplan_Premium"]["denied_followup_rate"]
        if pr > asc_d[2] + 1e-6:
            errs.append(f"Subplan_Premium not in 3 smallest denial at week {w}")

    d140 = per_week[140]
    if d140["Subplan_Std2"]["denied_followup_rate"] >= d140["Subplan_HD1"]["denied_followup_rate"]:
        errs.append("week 140: Subplan_Std2 denial should be < Subplan_HD1")

    for rec in records:
        cr = float(rec["claims_rate"])
        dr = float(rec["denied_followup_rate"])
        if not (CLAIMS_RANGE[0] <= cr <= CLAIMS_RANGE[1]):
            errs.append(f"claims_rate OOR at w{rec['week_index']} {rec['subplan_id']}")
            break
        if not (DENIED_RANGE[0] <= dr <= DENIED_RANGE[1]):
            errs.append(f"denied_followup_rate OOR at w{rec['week_index']}")
            break
        if rec.get("pay_cycle_flag") != pay_cycle_flag_for_week(int(rec["week_index"])):
            errs.append("pay_cycle_flag mismatch")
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
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "subplan_id"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["claims_rate", "denied_followup_rate"]),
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
                "event_driven_regime_break"
                if scenario_mode in ("regime_shift", "event_perturbation")
                else "continuous_oscillation_wave"
            ),
        },
        "applied_mechanisms": [
            "volatility_cluster",
            "lagged_response",
            "crossing_trajectories",
            "secondary_metric_qualification",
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
    ap = argparse.ArgumentParser(description="line_05 data generator (stdlib only)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / "zzz_line_05_package_re.json"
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
        print(f"[ok] {target}")


if __name__ == "__main__":
    main()
