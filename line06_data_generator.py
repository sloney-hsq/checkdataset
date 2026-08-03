#!/usr/bin/env python3
"""Package-driven data generator for line_06 (stdlib only). Greenhouse regimes vs week_index."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_06"
CHART_TYPE = "line"

REGIMES_6 = [
    "heated_glasshouses",
    "passive_solar",
    "geothermal_stable",
    "hybrid_ventilated",
    "insulated_poly",
    "standard_tunnel",
]
REGIME_LED = "advanced_led"
ENTRY_WEEK = 79
WEEKS = 156
COLD_LO, COLD_HI = 24, 32

GREENHOUSE_MAP = {
    "heated_glasshouses": "active_heating",
    "passive_solar": "passive_design",
    "geothermal_stable": "hybrid_system",
    "hybrid_ventilated": "hybrid_system",
    "insulated_poly": "active_heating",
    "standard_tunnel": "hybrid_system",
    "advanced_led": "active_heating",
}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_progression": {"noise_kg": 1.0, "noise_eff": 0.04, "geo_vol": 1.0},
    "metric_reversal": {"noise_kg": 1.1, "noise_eff": 0.05, "geo_vol": 1.1},
    "cold_snap_perturbation": {"noise_kg": 1.3, "noise_eff": 0.06, "geo_vol": 0.9},
    "late_entrant_impact": {"noise_kg": 1.0, "noise_eff": 0.045, "geo_vol": 1.0},
    "volatility_concentration": {"noise_kg": 1.2, "noise_eff": 0.055, "geo_vol": 1.8},
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def stage_label(week: int) -> str:
    if week < COLD_LO:
        return "before_cold_snap"
    if week <= COLD_HI:
        return "in_cold_snap"
    return "after_cold_snap"


def temp_band(week: int, rng: random.Random) -> str:
    if COLD_LO <= week <= COLD_HI:
        return "cold"
    if week <= 60:
        return "moderate" if rng.random() < 0.7 else "warm"
    return "warm" if rng.random() < 0.55 else "moderate"


def active_regimes(week: int) -> List[str]:
    if week < ENTRY_WEEK:
        return list(REGIMES_6)
    return list(REGIMES_6) + [REGIME_LED]


def build_trajectories(
    rng: random.Random, mode: str, profile_jitter: float, crossover_week: int
) -> Tuple[Dict[str, List[float]], Dict[str, List[float]]]:
    params = dict(MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_progression"]))
    j = 1.0 + profile_jitter * rng.uniform(-0.2, 0.2)
    nk = params["noise_kg"] * j
    ne = params["noise_eff"] * j
    gv = params["geo_vol"] * j

    kg: Dict[str, List[float]] = {r: [0.0] * WEEKS for r in REGIMES_6 + [REGIME_LED]}
    eff: Dict[str, List[float]] = {r: [0.0] * WEEKS for r in REGIMES_6 + [REGIME_LED]}

    for w in range(1, WEEKS + 1):
        wi = w - 1
        fr = random.Random(rng.randint(1, 10_000_000) + wi * 131)

        # Base harvested_kg
        t = w / float(WEEKS)
        kg["heated_glasshouses"][wi] = 900 + 650 * t + fr.gauss(0, 35 * nk)
        if COLD_LO <= w <= COLD_HI:
            kg["heated_glasshouses"][wi] *= fr.uniform(1.42, 1.58)

        kg["passive_solar"][wi] = 520 + 380 * t + fr.gauss(0, 28 * nk)
        kg["geothermal_stable"][wi] = 480 + 360 * t + fr.gauss(0, 30 * nk)
        kg["hybrid_ventilated"][wi] = 500 + 400 * t + fr.gauss(0, 29 * nk)
        kg["insulated_poly"][wi] = 530 + 390 * t + fr.gauss(0, 27 * nk)
        kg["standard_tunnel"][wi] = 490 + 370 * t + fr.gauss(0, 31 * nk)

        if w >= ENTRY_WEEK:
            age = w - ENTRY_WEEK + 1
            kg["advanced_led"][wi] = 200 + min(age, 60) * 12 + fr.gauss(0, 25 * nk)
        else:
            kg["advanced_led"][wi] = 0.0

        # kg_per_kwh
        eheat = 5.8 - 0.022 * max(0, w - 20) + fr.gauss(0, ne)
        if COLD_LO <= w <= COLD_HI:
            eheat -= fr.uniform(0.35, 0.7)
        if w > COLD_HI:
            eheat -= 0.018 * (w - COLD_HI)

        eff["heated_glasshouses"][wi] = eheat

        ep = 4.9 + 0.012 * w + fr.gauss(0, ne * 0.5)
        if w >= crossover_week:
            ep = max(ep, eheat + fr.uniform(0.15, 0.55))
        eff["passive_solar"][wi] = ep

        eg = 4.0 + 0.01 * w + fr.gauss(0, ne * 1.2)
        if 62 <= w <= 70:
            eg -= fr.uniform(0.8, 2.2) * gv
        eff["geothermal_stable"][wi] = eg

        eff["hybrid_ventilated"][wi] = 3.8 + 0.009 * w + fr.gauss(0, ne)
        eff["insulated_poly"][wi] = 3.6 + 0.008 * w + fr.gauss(0, ne)
        eff["standard_tunnel"][wi] = 3.5 + 0.008 * w + fr.gauss(0, ne)

        if w >= ENTRY_WEEK:
            eff["advanced_led"][wi] = 5.2 + 0.01 * (w - ENTRY_WEEK) + fr.gauss(0, ne * 0.6)
        else:
            eff["advanced_led"][wi] = 0.0

    return kg, eff


def enforce_week_ranks(
    kg: Dict[str, List[float]],
    eff: Dict[str, List[float]],
    crossover_week: int,
    rng: random.Random,
) -> None:
    """Adjust in-place so rank constraints hold per week."""
    for w in range(1, WEEKS + 1):
        wi = w - 1
        acts = active_regimes(w)

        # --- harvested_kg: heated first when w <= 32
        if w <= 32:
            vals = {k: kg[k][wi] for k in acts if k != REGIME_LED or w >= ENTRY_WEEK}
            if REGIME_LED in acts and w < ENTRY_WEEK:
                vals = {k: kg[k][wi] for k in REGIMES_6}
            mx_other = max(vals[k] for k in vals if k != "heated_glasshouses")
            if kg["heated_glasshouses"][wi] <= mx_other:
                kg["heated_glasshouses"][wi] = mx_other + rng.uniform(55.0, 120.0)

        # --- kg_per_kwh: passive top-2, heated bottom-2 after week 33
        if w >= 33:
            eff_vals = {k: eff[k][wi] for k in acts}
            if REGIME_LED in acts and w >= ENTRY_WEEK:
                pass
            else:
                eff_vals.pop(REGIME_LED, None)

            keys = list(eff_vals.keys())
            sorted_k = sorted(keys, key=lambda x: eff_vals[x], reverse=True)

            # passive_solar in top 2
            pi = sorted_k.index("passive_solar")
            if pi > 1:
                eff["passive_solar"][wi] = eff_vals[sorted_k[0]] + rng.uniform(0.05, 0.25)
                eff_vals = {k: eff[k][wi] for k in keys}
                sorted_k = sorted(keys, key=lambda x: eff_vals[x], reverse=True)

            # heated in last or second last
            hi = sorted_k.index("heated_glasshouses")
            if hi < len(sorted_k) - 2:
                eff["heated_glasshouses"][wi] = min(eff_vals[k] for k in sorted_k[-2:]) - rng.uniform(0.12, 0.35)

            # crossover near crossover_week
            if w == crossover_week - 1:
                if eff["passive_solar"][wi] <= eff["heated_glasshouses"][wi]:
                    eff["passive_solar"][wi] = eff["heated_glasshouses"][wi] + rng.uniform(0.08, 0.2)
            if w == crossover_week:
                if eff["heated_glasshouses"][wi] >= eff["passive_solar"][wi]:
                    eff["heated_glasshouses"][wi] = eff["passive_solar"][wi] - rng.uniform(0.1, 0.3)

        # clamp
        for k in acts:
            kg[k][wi] = round(clamp(kg[k][wi], 50.0, 2500.0), 2)
            eff[k][wi] = round(clamp(eff[k][wi], 0.5, 8.0), 3)


def build_records(
    rng: random.Random, mode: str, profile_jitter: float, crossover_week: int
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    kg, eff = build_trajectories(rng, mode, profile_jitter, crossover_week)
    enforce_week_ranks(kg, eff, crossover_week, rng)

    records: List[Dict[str, Any]] = []
    per_week: Dict[int, Dict[str, Dict[str, Any]]] = {}

    for w in range(1, WEEKS + 1):
        wi = w - 1
        fr = random.Random(rng.randint(1, 10_000_000) + wi * 17)
        per_week[w] = {}
        for sid in active_regimes(w):
            if sid == REGIME_LED and w < ENTRY_WEEK:
                continue
            shock = COLD_LO <= w <= COLD_HI
            rec = {
                "series_id": sid,
                "week_index": w,
                "harvested_kg": kg[sid][wi],
                "kg_per_kwh": eff[sid][wi],
                "outside_temp_band": temp_band(w, fr),
                "shock_flag": shock,
                "greenhouse_type": GREENHOUSE_MAP[sid],
                "event_1_stage_label": stage_label(w),
                "event_1_stage": stage_label(w).replace("_", " "),
                "advanced_led_entry_week": ENTRY_WEEK,
            }
            per_week[w][sid] = rec
            records.append(rec)

    story = {
        "record_count": len(records),
        "mode": mode,
        "crossover_week": crossover_week,
        "cold_snap": [COLD_LO, COLD_HI],
        "advanced_led_entry_week": ENTRY_WEEK,
    }
    return records, {"per_week": per_week, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    per_week: Dict[int, Dict[str, Dict[str, Any]]] = aux["per_week"]

    for w in range(1, 33):
        if w not in per_week:
            continue
        d = per_week[w]
        vals = {k: float(r["harvested_kg"]) for k, r in d.items()}
        if "heated_glasshouses" not in vals:
            errs.append(f"missing heated at week {w}")
            break
        rank = sum(1 for k in vals if k != "heated_glasshouses" and vals[k] > vals["heated_glasshouses"]) + 1
        if rank != 1:
            errs.append(f"heated harvested_kg rank {rank} at week {w}")
            break

    for w in range(33, min(80, WEEKS + 1)):
        d = per_week[w]
        eff_vals = {k: float(r["kg_per_kwh"]) for k, r in d.items()}
        sorted_k = sorted(eff_vals.keys(), key=lambda x: eff_vals[x], reverse=True)
        pi = sorted_k.index("passive_solar")
        if pi > 1:
            errs.append(f"passive efficiency rank {pi+1} at week {w}")
            break
        hi = sorted_k.index("heated_glasshouses")
        if hi < len(sorted_k) - 2:
            errs.append(f"heated efficiency not bottom-2 at week {w}")
            break

    for rec in records:
        if not (50 <= float(rec["harvested_kg"]) <= 2500):
            errs.append(f"harvested_kg OOR {rec['harvested_kg']}")
            return errs
        if not (0.5 <= float(rec["kg_per_kwh"]) <= 8.0):
            errs.append(f"kg_per_kwh OOR {rec['kg_per_kwh']}")
            return errs
        if rec["shock_flag"] != (COLD_LO <= int(rec["week_index"]) <= COLD_HI):
            errs.append("shock_flag mismatch")
            return errs

    if any(r["series_id"] == REGIME_LED and int(r["week_index"]) < ENTRY_WEEK for r in records):
        errs.append("advanced_led before entry week")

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
        "group_by_field": str(sc.get("group_by_field") or "series_id"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["harvested_kg", "kg_per_kwh"]),
        "tooltip_contract": ((package.get("theme_spec") or {}).get("tooltip_contract") or {}),
    }


def build_configuration(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    return {
        "series_configuration": ts.get("series_configuration") or {},
        "metric_pairs": ts.get("metric_pairs") or {},
        "layout_candidates": ts.get("layout_candidates") or [],
        "interaction_configuration": ts.get("interaction_configuration") or {},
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
                "crossover_week": 34 + (i % 5),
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
            "visual_profile": "metric_reversal" if scenario_mode == "metric_reversal" else "greenhouse_trajectory",
            "crossover_week": story.get("crossover_week"),
        },
        "applied_mechanisms": [
            "crossing_trajectories",
            "regime_shift",
            "local_window_deviation",
            "secondary_metric_qualification",
        ],
        "applied_events": [{"type": "cold_snap", "window": [COLD_LO, COLD_HI], "targets": ["heated_glasshouses"]}],
        "field_roles": build_field_roles(package),
        "configuration": build_configuration(package),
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
    crossover = int(profile.get("crossover_week") or 36)
    crossover = clamp(float(crossover), 34.0, 38.0)
    crossover = int(crossover)

    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        records, aux = build_records(rng, mode, float(profile.get("profile_jitter") or 0.0), crossover)
        errs = validate_records(records, aux)
        if not errs:
            profile2 = dict(profile)
            profile2["derived_seed"] = derived_seed
            profile2["crossover_week"] = crossover
            return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_06 data generator (stdlib only)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / "zzz_line_06_package_re.json"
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
                        "crossover_week": 34 + (i % 5),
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
