#!/usr/bin/env python3
"""parallel_08 — package-driven agronomy parallel coordinates (stdlib only)."""

from __future__ import annotations

import argparse
import bisect
import json
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_JSON_COMPACT_SEP = (",", ":")

THEME_SLUG = "parallel_08"
CHART_TYPE = "parallel"

# Field plots × 3 water-cut stages → total records in [120, 150].
PLOT_COUNT_MIN = 40
PLOT_COUNT_MAX = 50

TREATMENTS: Tuple[str, ...] = ("alpha", "beta", "gamma", "delta", "epsilon")


def _min_records_per_treatment() -> int:
    """Lean bucket (residual epsilon / similar) at PLOT_COUNT_MIN, ×3 stages."""
    return 3 * max(1, (PLOT_COUNT_MIN * 14) // 100)


TREATMENT_PREFIX = {
    "alpha": "A",
    "beta": "B",
    "gamma": "G",
    "delta": "D",
    "epsilon": "E",
}

SOILS: Tuple[str, ...] = ("sandy_loam", "clay_loam", "silt_loam", "loamy_sand")

STAGES = ("before_water_cut", "during_water_cut", "after_water_cut")
STAGE_LABELS = {
    "before_water_cut": "Before Water Cut",
    "during_water_cut": "During Water Cut",
    "after_water_cut": "After Water Cut",
}

DIMENSION_KEYS: List[str] = [
    "yield_index",
    "water_use",
    "disease_pressure",
    "root_depth",
    "nutrient_uptake",
    "heat_tolerance",
    "harvest_variability",
    "irrigation_range",
    "drought_resistance_score",
    "lodging_resistance",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "yield_index", "label": "Yield Index", "higher_is_better": True, "range": [45.0, 98.0]},
    {"key": "water_use", "label": "Water Use", "higher_is_better": False, "range": [120.0, 450.0]},
    {"key": "disease_pressure", "label": "Disease Pressure", "higher_is_better": False, "range": [5.0, 85.0]},
    {"key": "root_depth", "label": "Root Depth", "higher_is_better": True, "range": [15.0, 120.0]},
    {"key": "nutrient_uptake", "label": "Nutrient Uptake", "higher_is_better": True, "range": [30.0, 95.0]},
    {"key": "heat_tolerance", "label": "Heat Tolerance", "higher_is_better": True, "range": [25.0, 92.0]},
    {"key": "harvest_variability", "label": "Harvest Variability", "higher_is_better": False, "range": [2.0, 45.0]},
    {"key": "irrigation_range", "label": "Irrigation Range (%)", "higher_is_better": True, "range": [0.0, 100.0]},
    {"key": "drought_resistance_score", "label": "Drought Resistance", "higher_is_better": True, "range": [20.0, 96.0]},
    {"key": "lodging_resistance", "label": "Lodging Resistance", "higher_is_better": True, "range": [10.0, 88.0]},
]

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)
NUMERIC_RANGES = {m["key"]: tuple(m["range"]) for m in AXIS_META}

METRIC_DIRECTIONS = {
    "yield_index": "Higher is better",
    "water_use": "Lower is better",
    "disease_pressure": "Lower is better",
    "root_depth": "Higher is better",
    "nutrient_uptake": "Higher is better",
    "heat_tolerance": "Higher is better",
    "harvest_variability": "Lower is better",
    "irrigation_range": "Higher is better",
    "drought_resistance_score": "Higher is better",
    "lodging_resistance": "Higher is better",
}


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def pick_soil(rng: random.Random, treatment: str) -> str:
    if treatment == "gamma":
        u = rng.random()
        if u < 0.58:
            return "clay_loam"
        return SOILS[rng.randrange(len(SOILS))]
    if treatment == "alpha":
        u = rng.random()
        if u < 0.52:
            return "sandy_loam"
        if u < 0.72:
            return "silt_loam"
        if u < 0.88:
            return "loamy_sand"
        return "clay_loam"
    return SOILS[rng.randrange(len(SOILS))]


def sample_irrigation(rng: random.Random, treatment: str, soil: str) -> float:
    if treatment == "gamma" and soil == "clay_loam":
        return rng.uniform(40.0, 60.0)
    if treatment == "gamma":
        u = rng.random()
        if u < 0.45:
            return rng.uniform(40.0, 60.0)
        return rng.uniform(0.0, 100.0)
    return rng.uniform(0.0, 100.0)


def pick_plot_counts(rng: random.Random, total: int) -> Dict[str, int]:
    n_alpha = max(1, round(0.30 * total))
    n_gamma = max(1, round(0.20 * total))
    n_beta = max(1, round(0.18 * total))
    n_delta = max(1, round(0.16 * total))
    n_eps = total - n_alpha - n_gamma - n_beta - n_delta
    if n_eps < 1:
        n_eps = 1
        n_delta = max(1, n_delta - 1)
    return {
        "alpha": n_alpha,
        "beta": n_beta,
        "gamma": n_gamma,
        "delta": n_delta,
        "epsilon": n_eps,
    }


def parse_treatment_counts_override(counts_cfg: Dict[str, Any]) -> Optional[Dict[str, int]]:
    out: Dict[str, int] = {}
    for t in TREATMENTS:
        out[t] = int(counts_cfg.get(t, 0))
    s = sum(out.values())
    if PLOT_COUNT_MIN <= s <= PLOT_COUNT_MAX:
        return out
    return None


def build_latent_metrics(
    rng: random.Random,
    treatment: str,
    soil: str,
    irrigation: float,
) -> Dict[str, float]:
    mid_irr = 40.0 <= irrigation <= 60.0
    clay = soil == "clay_loam"

    if treatment == "alpha":
        yld = rng.uniform(84.0, 97.0)
        water = rng.uniform(200.0, 400.0)
        disease = rng.uniform(12.0, 55.0)
        root = rng.uniform(72.0, 118.0)
        nutrient = rng.uniform(78.0, 94.0)
        heat = rng.uniform(46.0, 62.0) if mid_irr else rng.uniform(50.0, 72.0)
        drought = rng.uniform(40.0, 58.0) if mid_irr else rng.uniform(48.0, 72.0)
        harvest_var = rng.uniform(22.0, 40.0)
        lodging = rng.uniform(28.0, 62.0)
    elif treatment == "gamma":
        yld = rng.uniform(66.0, 84.0)
        water = rng.uniform(140.0, 320.0)
        disease = rng.uniform(8.0, 45.0)
        root = rng.uniform(55.0, 98.0)
        nutrient = rng.uniform(55.0, 82.0)
        if mid_irr:
            heat = rng.uniform(80.0, 91.0)
            drought = rng.uniform(82.0, 95.0)
        else:
            heat = rng.uniform(58.0, 78.0)
            drought = rng.uniform(62.0, 88.0)
        if clay:
            harvest_var = rng.uniform(3.5, 12.0)
            lodging = rng.uniform(58.0, 86.0)
        else:
            harvest_var = rng.uniform(8.0, 28.0)
            lodging = rng.uniform(45.0, 78.0)
    elif treatment == "beta":
        yld = rng.uniform(62.0, 88.0)
        water = rng.uniform(160.0, 380.0)
        disease = rng.uniform(10.0, 62.0)
        root = rng.uniform(48.0, 105.0)
        nutrient = rng.uniform(52.0, 88.0)
        heat = rng.uniform(52.0, 78.0)
        drought = rng.uniform(50.0, 82.0)
        harvest_var = rng.uniform(10.0, 32.0)
        lodging = rng.uniform(38.0, 75.0)
    elif treatment == "delta":
        yld = rng.uniform(58.0, 86.0)
        water = rng.uniform(170.0, 420.0)
        disease = rng.uniform(15.0, 70.0)
        root = rng.uniform(42.0, 98.0)
        nutrient = rng.uniform(48.0, 85.0)
        heat = rng.uniform(48.0, 75.0)
        drought = rng.uniform(48.0, 80.0)
        harvest_var = rng.uniform(12.0, 35.0)
        lodging = rng.uniform(35.0, 72.0)
    else:
        yld = rng.uniform(55.0, 82.0)
        water = rng.uniform(180.0, 440.0)
        disease = rng.uniform(18.0, 75.0)
        root = rng.uniform(38.0, 92.0)
        nutrient = rng.uniform(45.0, 82.0)
        heat = rng.uniform(45.0, 72.0)
        drought = rng.uniform(45.0, 78.0)
        harvest_var = rng.uniform(14.0, 36.0)
        lodging = rng.uniform(32.0, 70.0)

    return {
        "yield_index": yld,
        "water_use": water,
        "disease_pressure": disease,
        "root_depth": root,
        "nutrient_uptake": nutrient,
        "heat_tolerance": heat,
        "harvest_variability": harvest_var,
        "irrigation_range": irrigation,
        "drought_resistance_score": drought,
        "lodging_resistance": lodging,
    }


def apply_stage_effects(
    rng: random.Random,
    treatment: str,
    stage: str,
    scenario_mode: str,
    event_amp: float,
    m: Dict[str, float],
) -> Dict[str, float]:
    out = dict(m)
    if stage == "during_water_cut":
        out["harvest_variability"] *= 1.04 + 0.08 * event_amp
        out["heat_tolerance"] *= 0.98 - 0.03 * rng.random()
    elif stage == "after_water_cut":
        out["harvest_variability"] *= 1.01 + 0.04 * event_amp
        out["heat_tolerance"] *= 1.01

    if scenario_mode == "optional_event_perturbation" and stage == "during_water_cut":
        if treatment == "alpha":
            out["heat_tolerance"] *= rng.uniform(0.52, 0.62)
            out["harvest_variability"] *= rng.uniform(2.1, 2.75)
            out["lodging_resistance"] *= rng.uniform(0.68, 0.88)
        elif treatment in ("beta",):
            out["harvest_variability"] *= rng.uniform(1.15, 1.45)
            out["lodging_resistance"] *= rng.uniform(0.88, 0.96)
        elif treatment == "gamma":
            out["heat_tolerance"] *= rng.uniform(0.97, 1.02)
            out["harvest_variability"] *= rng.uniform(1.02, 1.12)

    for k in DIMENSION_KEYS:
        if k == "irrigation_range":
            continue
        lo, hi = NUMERIC_RANGES[k]
        out[k] = clamp(float(out[k]), lo, hi)
    return out


def round_record(m: Dict[str, float]) -> Dict[str, float]:
    return {
        "yield_index": round(m["yield_index"], 2),
        "water_use": round(m["water_use"], 1),
        "disease_pressure": round(m["disease_pressure"], 2),
        "root_depth": round(m["root_depth"], 2),
        "nutrient_uptake": round(m["nutrient_uptake"], 2),
        "heat_tolerance": round(m["heat_tolerance"], 2),
        "harvest_variability": round(m["harvest_variability"], 2),
        "irrigation_range": round(m["irrigation_range"], 2),
        "drought_resistance_score": round(m["drought_resistance_score"], 2),
        "lodging_resistance": round(m["lodging_resistance"], 2),
    }


def build_one_record(
    plot_id: str,
    treatment: str,
    soil: str,
    stage: str,
    latent: Dict[str, float],
    scenario_mode: str,
    event_amp: float,
    rng: random.Random,
) -> Dict[str, Any]:
    m = apply_stage_effects(rng, treatment, stage, scenario_mode, event_amp, latent)
    m = round_record(m)
    mid_irr = 40.0 <= float(m["irrigation_range"]) <= 60.0
    hidden = treatment == "gamma" and soil == "clay_loam" and mid_irr
    rec: Dict[str, Any] = {
        "plot_treatment_id": plot_id,
        "treatment_protocol": treatment,
        "soil_class": soil,
        "stage_code": stage,
        "stage_label": STAGE_LABELS[stage],
        "hidden_resilience_candidate": bool(hidden),
    }
    rec.update(m)
    return rec


def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for key in DIMENSION_KEYS:
        global_values = sorted(float(r[key]) for r in records)
        by_tr: Dict[str, List[float]] = {}
        for r in records:
            by_tr.setdefault(str(r["treatment_protocol"]), []).append(float(r[key]))
        by_sorted = {t: sorted(v) for t, v in by_tr.items()}
        n_g = len(global_values)
        for r in records:
            val = float(r[key])
            g_pct = bisect.bisect_right(global_values, val) / n_g * 100 if n_g else 0.0
            tv = by_sorted[r["treatment_protocol"]]
            t_pct = bisect.bisect_right(tv, val) / len(tv) * 100 if tv else 0.0
            r.setdefault("percentiles_within_treatment", {})[key] = round(t_pct, 1)
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)


def enrich_tooltip_fields(records: List[Dict[str, Any]]) -> None:
    yields_sorted = sorted(float(r["yield_index"]) for r in records)
    n = len(yields_sorted)
    gamma_hv = sorted(
        float(r["harvest_variability"])
        for r in records
        if r["treatment_protocol"] == "gamma"
    )
    gamma_med = statistics.median(gamma_hv) if gamma_hv else 0.0
    max_drought = max((float(r["drought_resistance_score"]) for r in records), default=1.0)
    for r in records:
        yv = float(r["yield_index"])
        r["yield_rank"] = sum(1 for x in yields_sorted if x > yv) + 1 if n else 1
        r["heat_tolerance_percentile"] = r.get("percentiles_within_treatment", {}).get("heat_tolerance", 0.0)
        r["variability_gap_to_gamma"] = round(float(r["harvest_variability"]) - gamma_med, 2)
        r["resilience_score"] = round(100.0 * float(r["drought_resistance_score"]) / max_drought, 1)


def build_records(
    rng: random.Random,
    theme_spec: Dict[str, Any],
    profile: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str]:
    scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))
    event_amp = 0.35 + float(profile.get("event_strength_jitter") or 0.0)
    event_amp = clamp(event_amp, 0.25, 1.15)

    n_plots = rng.randint(PLOT_COUNT_MIN, PLOT_COUNT_MAX)
    counts_cfg = profile.get("plots_per_treatment")
    if isinstance(counts_cfg, dict) and counts_cfg:
        parsed = parse_treatment_counts_override(counts_cfg)
        counts = parsed if parsed else pick_plot_counts(rng, n_plots)
    else:
        counts = pick_plot_counts(rng, n_plots)

    records: List[Dict[str, Any]] = []
    for treatment in TREATMENTS:
        n = counts[treatment]
        pfx = TREATMENT_PREFIX[treatment]
        for i in range(1, n + 1):
            plot_id = f"PT_{pfx}_{i:04d}"
            soil = pick_soil(rng, treatment)
            irrigation = sample_irrigation(rng, treatment, soil)
            latent = build_latent_metrics(rng, treatment, soil, irrigation)
            for stage in STAGES:
                records.append(
                    build_one_record(
                        plot_id, treatment, soil, stage, latent, scenario_mode, event_amp, rng
                    )
                )

    enrich_percentiles(records)
    enrich_tooltip_fields(records)
    return records, scenario_mode


def pick_scenario_mode(rng: random.Random, theme_spec: Dict[str, Any]) -> str:
    sp = theme_spec.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or ["baseline_profile_comparison"])
    priors = sp.get("mode_priors") or {}
    if priors:
        items = [m for m in modes if m in priors]
        ws = [float(priors.get(m, 0.1)) for m in items]
        t = sum(ws) or 1.0
        u = rng.random() * t
        acc = 0.0
        for m, w in zip(items, ws):
            acc += w
            if u <= acc:
                return m
        return items[-1]
    return modes[rng.randrange(0, len(modes))]


def compute_story_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    def mean_for(pred) -> float:
        rows = [r for r in records if pred(r)]
        if not rows:
            return 0.0
        return float(statistics.fmean(float(x["yield_index"]) for x in rows))

    mid_irr = [r for r in records if 40.0 <= float(r["irrigation_range"]) <= 60.0]

    def mheat(rows: List[Dict[str, Any]], tr: str) -> float:
        xs = [float(x["heat_tolerance"]) for x in rows if x["treatment_protocol"] == tr]
        return statistics.fmean(xs) if xs else 0.0

    n_plot = len(records) // 3 if len(records) % 3 == 0 else 0
    hidden_n = sum(1 for r in records if r.get("hidden_resilience_candidate"))

    return {
        "record_count": len(records),
        "plot_count": n_plot,
        "visible_leader_treatment": "alpha",
        "hidden_winner_treatment": "gamma",
        "irrigation_brush_window": [40, 60],
        "mean_yield_alpha": round(mean_for(lambda r: r["treatment_protocol"] == "alpha"), 2),
        "mean_yield_gamma": round(mean_for(lambda r: r["treatment_protocol"] == "gamma"), 2),
        "mid_irr_mean_heat_gamma": round(mheat(mid_irr, "gamma"), 2),
        "mid_irr_mean_heat_alpha": round(mheat(mid_irr, "alpha"), 2),
        "hidden_resilience_row_count": hidden_n,
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n_rec = len(records)
    if n_rec % 3 != 0:
        errs.append(f"record_count {n_rec} not divisible by 3")
    n_plot = n_rec // 3
    if n_plot < PLOT_COUNT_MIN or n_plot > PLOT_COUNT_MAX:
        errs.append(f"plot_count {n_plot} not in [{PLOT_COUNT_MIN}, {PLOT_COUNT_MAX}]")

    min_per_tr = _min_records_per_treatment()
    for t in TREATMENTS:
        c = sum(1 for r in records if r["treatment_protocol"] == t)
        if c < min_per_tr:
            errs.append(f"{t} record count {c} < {min_per_tr}")

    for r in records:
        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo - 1e-6 or v > hi + 1e-6:
                errs.append(f"{r['plot_treatment_id']} {k}={v} out of range")

    def fmean(pred) -> Optional[float]:
        xs = [float(r["yield_index"]) for r in records if pred(r)]
        if not xs:
            return None
        return float(statistics.fmean(xs))

    a_y = fmean(lambda r: r["treatment_protocol"] == "alpha")
    g_y = fmean(lambda r: r["treatment_protocol"] == "gamma")
    b_y = fmean(lambda r: r["treatment_protocol"] == "beta")
    if a_y is not None and g_y is not None and a_y <= g_y:
        errs.append("alpha should lead mean yield_index vs gamma")
    if a_y is not None and b_y is not None and a_y <= b_y:
        errs.append("alpha should lead mean yield_index vs beta")

    def fm_key(pred, key: str) -> Optional[float]:
        xs = [float(r[key]) for r in records if pred(r)]
        if not xs:
            return None
        return float(statistics.fmean(xs))

    if fm_key(lambda r: r["treatment_protocol"] == "alpha", "nutrient_uptake") is not None:
        an = fm_key(lambda r: r["treatment_protocol"] == "alpha", "nutrient_uptake")
        gn = fm_key(lambda r: r["treatment_protocol"] == "gamma", "nutrient_uptake")
        if an is not None and gn is not None and an <= gn:
            errs.append("alpha should lead nutrient_uptake vs gamma")

    ard = fm_key(lambda r: r["treatment_protocol"] == "alpha", "root_depth")
    grd = fm_key(lambda r: r["treatment_protocol"] == "gamma", "root_depth")
    if ard is not None and grd is not None and ard <= grd:
        errs.append("alpha should lead root_depth vs gamma")

    mid = [r for r in records if 40.0 <= float(r["irrigation_range"]) <= 60.0]
    if mid:
        gh = fm_key(lambda r: r["treatment_protocol"] == "gamma", "heat_tolerance")
        ah = fm_key(lambda r: r["treatment_protocol"] == "alpha", "heat_tolerance")
        if gh is not None and ah is not None and gh <= ah + 0.5:
            errs.append("gamma should lead heat_tolerance in irrigation_range 40-60")
        gd = fm_key(lambda r: r["treatment_protocol"] == "gamma", "drought_resistance_score")
        ad = fm_key(lambda r: r["treatment_protocol"] == "alpha", "drought_resistance_score")
        if gd is not None and ad is not None and gd <= ad + 0.5:
            errs.append("gamma should lead drought_resistance_score in irrigation_range 40-60")

    clay = [r for r in records if r["soil_class"] == "clay_loam"]
    if clay:
        means = {}
        for t in TREATMENTS:
            xs = [float(r["harvest_variability"]) for r in clay if r["treatment_protocol"] == t]
            if xs:
                means[t] = statistics.fmean(xs)
        if "gamma" in means:
            gmean = means["gamma"]
            for t, mv in means.items():
                if t != "gamma" and mv < gmean - 0.05:
                    errs.append("gamma should have lowest mean harvest_variability on clay_loam")
                    break

    during = [r for r in records if r["stage_code"] == "during_water_cut"]
    if during:
        hv = {}
        lr = {}
        for t in TREATMENTS:
            xs = [float(r["harvest_variability"]) for r in during if r["treatment_protocol"] == t]
            ys = [float(r["lodging_resistance"]) for r in during if r["treatment_protocol"] == t]
            if xs:
                hv[t] = statistics.fmean(xs)
            if ys:
                lr[t] = statistics.fmean(ys)
        if "alpha" in hv and hv:
            if hv["alpha"] < max(hv.values()) - 0.01:
                errs.append("alpha should have highest mean harvest_variability during_water_cut")
        if "alpha" in lr and lr:
            if lr["alpha"] > min(lr.values()) + 0.01:
                errs.append("alpha should have lowest mean lodging_resistance during_water_cut")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "treatment_protocol"),
        "id_field": str(sc.get("id_field") or "plot_treatment_id"),
        "dimension_fields": list(sc.get("dimensions") or DIMENSION_KEYS),
        "tooltip_contract": ts.get("tooltip_contract"),
        "event_stage_field": str(sc.get("event_stage_field") or "stage_code"),
        "candidate_highlight_field": str(sc.get("candidate_highlight_field") or "hidden_resilience_candidate"),
    }


def build_output_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    scenario_mode: str,
    profile: Dict[str, Any],
    derived_seed: int,
    instance_id: str,
    story: Dict[str, Any],
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    theme_id = str(theme.get("theme_id") or THEME_SLUG)
    title = str(theme.get("title") or "Parallel coordinates")
    scenario = str(theme.get("scenario") or "")
    tensions = list(theme.get("analysis_tensions") or [])

    variation_profile = {
        "seed_id": profile.get("seed_id"),
        "derived_seed": derived_seed,
        "scenario_mode": scenario_mode,
    }

    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": str(package.get("theme_package_id") or THEME_SLUG),
        "title": title,
        "scenario": scenario,
        "analysis_tensions": tensions,
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id", "")),
        "derived_seed": int(derived_seed),
        "variation_profile": variation_profile,
        "applied_mechanisms": [
            "profile_bundle_structure",
            "subgroup_pathway_divergence",
            "cross_axis_tradeoff",
            "bottleneck_dimension",
            "minority_profile_signal",
            "event_localized_profile_shift",
        ],
        "applied_events": [{"type": "water_allocation_cut", "stage": "during_water_cut", "targets": ["alpha"]}],
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "axis_meta": AXIS_META,
        "default_axis_order": DEFAULT_AXIS_ORDER,
        "metric_directions": METRIC_DIRECTIONS,
        "anchors": story,
        "payload": {"kind": "tabular", "records": records},
    }


def write_dataset_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pl = payload.get("payload") or {}
    records = pl.get("records")
    if not isinstance(records, list):
        with path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=_JSON_COMPACT_SEP)
        return

    meta = {k: v for k, v in payload.items() if k != "payload"}
    kind = pl.get("kind", "tabular")
    with path.open("w", encoding="utf-8") as f:
        f.write("{")
        first = True
        for key, val in meta.items():
            if not first:
                f.write(",")
            first = False
            f.write(json.dumps(key, ensure_ascii=False))
            f.write(":")
            f.write(json.dumps(val, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
        f.write(',"payload":{"kind":')
        f.write(json.dumps(kind, ensure_ascii=False))
        f.write(',"records":[\n')
        last = len(records) - 1
        for i, row in enumerate(records):
            f.write(json.dumps(row, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
            if i != last:
                f.write(",")
            f.write("\n")
        f.write("]}}\n")


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    sp0 = (package.get("theme_spec") or {}).get("sampling_policy") or {}
    modes = list(sp0.get("scenario_modes") or ["baseline_profile_comparison"])
    profiles: List[Dict[str, Any]] = []
    for i, ds in enumerate(seeds[: max(10, len(seeds))]):
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": ds,
                "scenario_mode": modes[i % len(modes)],
                "event_strength_jitter": (i % 7) * 0.07,
            }
        )
    return profiles[:10] if len(profiles) >= 10 else profiles


def build_seed_json_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    sid = str(seed_id or "").strip()
    m = re.match(r"^seed_?(\d+)$", sid, re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", sid).strip("_")
    if safe:
        return f"{theme_slug}_{safe}.json"
    return f"{theme_slug}_seed{ordinal:02d}.json"


def generate_one(
    package: Dict[str, Any],
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 32,
) -> Dict[str, Any]:
    derived_seed = int(profile.get("derived_seed") or 101)
    last_err: Optional[Exception] = None
    theme_spec = package.get("theme_spec") or {}

    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 9973)
        records, scenario_mode = build_records(rng, theme_spec, profile)
        story = compute_story_metadata(records)
        errs = validate_records(records)
        if errs:
            last_err = RuntimeError("; ".join(errs[:8]))
            continue

        slug = str(package.get("theme_package_id") or THEME_SLUG)
        instance_id = f"{slug}_{profile.get('seed_id', 's')}_{int(instance_index):04d}"
        return build_output_payload(
            package,
            records,
            scenario_mode,
            profile,
            derived_seed,
            instance_id,
            story,
        )

    raise RuntimeError(f"failed after {max_attempts} attempts: {last_err}")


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
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_08_package_re.json"
    package = load_spec(pkg_path)
    profiles = build_seed_profiles(package)

    base_seed = int(args.seed) if args.seed is not None else int(profiles[0].get("derived_seed") or 101)

    if args.seed_plan:
        run_profiles = profiles
    else:
        n = max(1, int(args.count))
        if n <= len(profiles):
            run_profiles = profiles[:n]
        else:
            run_profiles = []
            for i in range(n):
                p = dict(profiles[i % len(profiles)])
                p["seed_id"] = f"seed_{i+1:02d}"
                p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)

    out_arg = Path(args.output) if args.output else None
    theme_slug = str(package.get("theme_package_id") or THEME_SLUG)

    if args.seed_plan or int(args.count) > 1:
        out_dir = out_arg if out_arg and (out_arg.suffix.lower() != ".json") else root / "outputs" / "data_json"
        if out_arg and out_arg.suffix.lower() == ".json":
            out_dir = out_arg.parent
    else:
        out_dir = root / "outputs" / "data_json"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i, prof in enumerate(run_profiles):
        if args.seed_plan:
            prof = dict(prof)
            if args.seed is not None:
                prof["derived_seed"] = base_seed + i * 17
        idx = int(args.instance_index) + i
        payload = generate_one(package, prof, idx)
        fname = build_seed_json_filename(theme_slug, str(prof.get("seed_id", "")), idx + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing to overwrite: {target}")
        write_dataset_json(target, payload)
        print(f"[ok] wrote {target}")


if __name__ == "__main__":
    try:
        main()
    except FileExistsError as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
