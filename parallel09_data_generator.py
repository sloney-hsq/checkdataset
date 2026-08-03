#!/usr/bin/env python3
"""parallel_09 — package-driven parallel coordinates data (stdlib only)."""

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

THEME_SLUG = "parallel_09"
CHART_TYPE = "parallel"

# Depots × 3 labor stages → total records in [120, 150].
DEPOT_COUNT_MIN = 40
DEPOT_COUNT_MAX = 50

REGIMES: Tuple[str, ...] = (
    "reserve_dependent",
    "genuinely_efficient",
    "strained",
    "underperforming",
)

SERVICE_ZONES: Tuple[str, ...] = (
    "north_corridor",
    "south_corridor",
    "east_corridor",
    "west_corridor",
    "central_hub",
)

FLEET_AGE_BANDS: Tuple[str, ...] = ("new_0_3yr", "mid_4_7yr", "old_8_plus")

STAGES = ("before_labor_shortage", "during_labor_shortage", "after_labor_shortage")
STAGE_LABELS = {
    "before_labor_shortage": "Before Shortage",
    "during_labor_shortage": "During Shortage",
    "after_labor_shortage": "After Shortage",
}

DIMENSION_KEYS: List[str] = [
    "on_time_departure",
    "fuel_efficiency",
    "overtime_hours",
    "breakdown_rate",
    "reserve_vehicle_ratio",
    "driver_absence",
    "peak_gap_coverage",
    "passenger_load_factor",
    "maintenance_compliance_score",
    "customer_satisfaction_index",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "on_time_departure", "label": "On-time departure", "higher_is_better": True, "range": [82.0, 98.0]},
    {"key": "fuel_efficiency", "label": "Fuel efficiency", "higher_is_better": True, "range": [6.5, 9.2]},
    {"key": "overtime_hours", "label": "Overtime hours", "higher_is_better": False, "range": [12.0, 85.0]},
    {"key": "breakdown_rate", "label": "Breakdown rate", "higher_is_better": False, "range": [0.8, 8.5]},
    {"key": "reserve_vehicle_ratio", "label": "Reserve vehicle ratio", "higher_is_better": False, "range": [8.0, 35.0]},
    {"key": "driver_absence", "label": "Driver absence", "higher_is_better": False, "range": [1.2, 9.5]},
    {"key": "peak_gap_coverage", "label": "Peak gap coverage", "higher_is_better": True, "range": [78.0, 97.0]},
    {"key": "passenger_load_factor", "label": "Passenger load factor", "higher_is_better": True, "range": [65.0, 95.0]},
    {"key": "maintenance_compliance_score", "label": "Maintenance compliance", "higher_is_better": True, "range": [70.0, 99.0]},
    {"key": "customer_satisfaction_index", "label": "Customer satisfaction", "higher_is_better": True, "range": [72.0, 96.0]},
]

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)
NUMERIC_RANGES = {m["key"]: tuple(m["range"]) for m in AXIS_META}

METRIC_DIRECTIONS = {
    "on_time_departure": "Higher is better",
    "fuel_efficiency": "Higher is better",
    "overtime_hours": "Lower is better",
    "breakdown_rate": "Lower is better",
    "reserve_vehicle_ratio": "Lower is better (fewer spares)",
    "driver_absence": "Lower is better",
    "peak_gap_coverage": "Higher is better",
    "passenger_load_factor": "Higher is better",
    "maintenance_compliance_score": "Higher is better",
    "customer_satisfaction_index": "Higher is better",
}


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def assign_regime_weights(rng: random.Random) -> str:
    u = rng.random()
    if u < 0.45:
        return "reserve_dependent"
    if u < 0.70:
        return "genuinely_efficient"
    if u < 0.85:
        return "strained"
    return "underperforming"


def force_narrative_regimes(depot_index: int, n_depots: int) -> Optional[str]:
    """Align depot indices 7,12,19,24 with package narrative when possible."""
    if n_depots < 24:
        return None
    if depot_index == 7:
        return "reserve_dependent"
    if depot_index == 12:
        return "reserve_dependent"
    if depot_index == 19:
        return "genuinely_efficient"
    if depot_index == 24:
        return "genuinely_efficient"
    return None


def sample_base_metrics(rng: random.Random, regime: str) -> Dict[str, float]:
    """Stage-agnostic base; stage multipliers applied in build_one_record."""
    if regime == "reserve_dependent":
        return {
            "on_time_departure": rng.uniform(88.0, 95.5),
            "fuel_efficiency": rng.uniform(7.4, 8.85),
            "overtime_hours": rng.uniform(28.0, 72.0),
            # Keep pre-shortage breakdown moderate so ×~1.4 fits under axis max and passes ratio checks.
            "breakdown_rate": rng.uniform(5.15, 6.48),
            "reserve_vehicle_ratio": rng.uniform(25.0, 35.0),
            "driver_absence": rng.uniform(2.4, 6.8),
            "peak_gap_coverage": rng.uniform(85.0, 95.0),
            "passenger_load_factor": rng.uniform(72.0, 90.0),
            "maintenance_compliance_score": rng.uniform(76.0, 93.0),
            "customer_satisfaction_index": rng.uniform(76.0, 93.0),
        }
    if regime == "genuinely_efficient":
        return {
            "on_time_departure": rng.uniform(91.0, 97.5),
            "fuel_efficiency": rng.uniform(8.1, 9.15),
            "overtime_hours": rng.uniform(14.0, 48.0),
            "breakdown_rate": rng.uniform(0.85, 3.45),
            "reserve_vehicle_ratio": rng.uniform(8.0, 15.5),
            "driver_absence": rng.uniform(1.35, 4.2),
            "peak_gap_coverage": rng.uniform(86.0, 95.5),
            "passenger_load_factor": rng.uniform(74.0, 92.0),
            "maintenance_compliance_score": rng.uniform(84.0, 98.0),
            "customer_satisfaction_index": rng.uniform(82.0, 95.5),
        }
    if regime == "strained":
        return {
            "on_time_departure": rng.uniform(84.0, 92.0),
            "fuel_efficiency": rng.uniform(6.8, 8.4),
            "overtime_hours": rng.uniform(48.0, 82.0),
            "breakdown_rate": rng.uniform(3.2, 6.2),
            "reserve_vehicle_ratio": rng.uniform(18.0, 28.0),
            "driver_absence": rng.uniform(3.5, 8.5),
            "peak_gap_coverage": rng.uniform(80.0, 91.0),
            "passenger_load_factor": rng.uniform(70.0, 88.0),
            "maintenance_compliance_score": rng.uniform(72.0, 90.0),
            "customer_satisfaction_index": rng.uniform(73.0, 89.0),
        }
    return {
        "on_time_departure": rng.uniform(82.0, 89.0),
        "fuel_efficiency": rng.uniform(6.5, 7.9),
        "overtime_hours": rng.uniform(55.0, 85.0),
        "breakdown_rate": rng.uniform(4.5, 8.2),
        "reserve_vehicle_ratio": rng.uniform(15.0, 32.0),
        "driver_absence": rng.uniform(4.2, 9.2),
        "peak_gap_coverage": rng.uniform(78.0, 88.0),
        "passenger_load_factor": rng.uniform(66.0, 82.0),
        "maintenance_compliance_score": rng.uniform(70.0, 84.0),
        "customer_satisfaction_index": rng.uniform(72.0, 84.0),
    }


def build_one_record(
    rng: random.Random,
    depot_id: str,
    regime: str,
    service_zone: str,
    fleet_age_band: str,
    stage: str,
    scenario_mode: str,
    labor_amp: float,
    base: Dict[str, float],
) -> Dict[str, Any]:
    b = dict(base)
    if stage == "during_labor_shortage":
        if regime == "reserve_dependent":
            b["breakdown_rate"] = b["breakdown_rate"] * (1.40 + 0.08 * labor_amp)
            b["driver_absence"] = b["driver_absence"] * (1.25 + 0.06 * labor_amp)
            b["peak_gap_coverage"] = clamp(b["peak_gap_coverage"] - rng.uniform(0.0, 2.8), 78.0, 97.0)
        elif regime == "genuinely_efficient":
            b["breakdown_rate"] = b["breakdown_rate"] * rng.uniform(1.0, 1.04)
            b["driver_absence"] = b["driver_absence"] * rng.uniform(1.0, 1.08)
        elif regime == "strained":
            b["breakdown_rate"] = b["breakdown_rate"] * rng.uniform(1.08, 1.22)
            b["overtime_hours"] = b["overtime_hours"] * rng.uniform(1.05, 1.15)
        else:
            b["breakdown_rate"] = b["breakdown_rate"] * rng.uniform(1.05, 1.18)
    elif stage == "after_labor_shortage":
        if regime == "reserve_dependent":
            b["breakdown_rate"] = b["breakdown_rate"] * rng.uniform(1.06, 1.14)
            b["driver_absence"] = b["driver_absence"] * rng.uniform(1.04, 1.12)
        elif regime == "genuinely_efficient":
            b["breakdown_rate"] = b["breakdown_rate"] * rng.uniform(1.0, 1.03)

    if scenario_mode == "optional_event_perturbation" and stage == "during_labor_shortage":
        if regime == "reserve_dependent":
            b["breakdown_rate"] = b["breakdown_rate"] * rng.uniform(1.04, 1.12)
            b["driver_absence"] = b["driver_absence"] * rng.uniform(1.03, 1.10)

    rec: Dict[str, Any] = {
        "depot_id": depot_id,
        "operational_regime": regime,
        "service_zone": service_zone,
        "fleet_age_band": fleet_age_band,
        "labor_event_stage": stage,
        "labor_event_stage_label": STAGE_LABELS[stage],
    }
    for k in DIMENSION_KEYS:
        rec[k] = round(clamp(float(b[k]), *NUMERIC_RANGES[k]), 2)

    rec["reserve_masking_candidate"] = bool(
        regime == "reserve_dependent"
        and float(rec["peak_gap_coverage"]) >= 87.0
        and float(rec["customer_satisfaction_index"]) >= 84.0
    )
    return rec


def enrich_percentiles_and_tooltips(records: List[Dict[str, Any]], max_fuel: float, max_peak: float) -> None:
    for key in ("reserve_vehicle_ratio", "breakdown_rate"):
        global_values = sorted(float(r[key]) for r in records)
        by_reg: Dict[str, List[float]] = {}
        for r in records:
            by_reg.setdefault(str(r["operational_regime"]), []).append(float(r[key]))
        by_sorted = {m: sorted(v) for m, v in by_reg.items()}
        n_g = len(global_values)
        for r in records:
            val = float(r[key])
            g_pct = bisect.bisect_right(global_values, val) / n_g * 100 if n_g else 0.0
            mv = by_sorted[r["operational_regime"]]
            m_pct = bisect.bisect_right(mv, val) / len(mv) * 100 if mv else 0.0
            r.setdefault("percentiles_within_regime", {})[key] = round(m_pct, 1)
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)

    for r in records:
        fuel = float(r["fuel_efficiency"])
        peak = float(r["peak_gap_coverage"])
        r["efficiency_score"] = round((fuel / max_fuel) * 100.0, 2) if max_fuel > 0 else 0.0
        r["coverage_gap"] = round(max(0.0, max_peak - peak), 2)


def build_records(
    rng: random.Random,
    theme_spec: Dict[str, Any],
    profile: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str]:
    scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))
    labor_amp = 0.35 + float(profile.get("event_strength_jitter", 0.0) or 0.0)
    labor_amp = clamp(labor_amp, 0.2, 1.05)

    n_depots = rng.randint(DEPOT_COUNT_MIN, DEPOT_COUNT_MAX)
    records: List[Dict[str, Any]] = []

    for i in range(1, n_depots + 1):
        depot_id = f"D{i:04d}"
        forced = force_narrative_regimes(i, n_depots)
        regime = forced if forced else assign_regime_weights(rng)
        zone = SERVICE_ZONES[rng.randrange(0, len(SERVICE_ZONES))]
        fleet = FLEET_AGE_BANDS[rng.randrange(0, len(FLEET_AGE_BANDS))]
        base = sample_base_metrics(rng, regime)
        for stage in STAGES:
            records.append(
                build_one_record(
                    rng,
                    depot_id,
                    regime,
                    zone,
                    fleet,
                    stage,
                    scenario_mode,
                    labor_amp,
                    base,
                )
            )

    max_fuel = max(float(r["fuel_efficiency"]) for r in records) if records else 1.0
    max_peak = max(float(r["peak_gap_coverage"]) for r in records) if records else 1.0
    enrich_percentiles_and_tooltips(records, max_fuel, max_peak)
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
    depots = len(records) // 3 if len(records) % 3 == 0 else 0
    by_reg: Dict[str, int] = {r: 0 for r in REGIMES}
    for r in records:
        if r["labor_event_stage"] == "before_labor_shortage":
            by_reg[str(r["operational_regime"])] = by_reg.get(str(r["operational_regime"]), 0) + 1

    rd = by_reg.get("reserve_dependent", 0)
    ge = by_reg.get("genuinely_efficient", 0)

    def mean_break_during(reg: str) -> float:
        rows = [
            float(x["breakdown_rate"])
            for x in records
            if x["operational_regime"] == reg and x["labor_event_stage"] == "during_labor_shortage"
        ]
        return float(statistics.fmean(rows)) if rows else 0.0

    def mean_break_before(reg: str) -> float:
        rows = [
            float(x["breakdown_rate"])
            for x in records
            if x["operational_regime"] == reg and x["labor_event_stage"] == "before_labor_shortage"
        ]
        return float(statistics.fmean(rows)) if rows else 0.0

    rb_rd = mean_break_before("reserve_dependent")
    rd_rd = mean_break_during("reserve_dependent")
    rb_ge = mean_break_before("genuinely_efficient")
    rd_ge = mean_break_during("genuinely_efficient")
    ratio_rd = (rd_rd / rb_rd) if rb_rd > 1e-6 else 0.0
    ratio_ge = (rd_ge / rb_ge) if rb_ge > 1e-6 else 0.0

    return {
        "record_count": len(records),
        "depot_count": depots,
        "reserve_dependent_depots": rd,
        "genuinely_efficient_depots": ge,
        "labor_shortage_breakdown_ratio_reserve_dependent": round(ratio_rd, 4),
        "labor_shortage_breakdown_ratio_genuinely_efficient": round(ratio_ge, 4),
        "anchor_depots_reserve_dependent": ["D0007", "D0012"],
        "anchor_depots_genuinely_efficient": ["D0019", "D0024"],
        "low_reserve_brush_threshold": 18.0,
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n = len(records)
    if n % 3 != 0:
        errs.append(f"record_count {n} not divisible by 3")
    depots = n // 3
    if depots < DEPOT_COUNT_MIN or depots > DEPOT_COUNT_MAX:
        errs.append(f"depot_count {depots} not in [{DEPOT_COUNT_MIN}, {DEPOT_COUNT_MAX}]")
    before_rd = [r for r in records if r["operational_regime"] == "reserve_dependent" and r["labor_event_stage"] == "before_labor_shortage"]
    before_ge = [r for r in records if r["operational_regime"] == "genuinely_efficient" and r["labor_event_stage"] == "before_labor_shortage"]
    if depots > 0:
        share_rd = len(before_rd) / depots
        share_ge = len(before_ge) / depots
        if share_rd < 0.38 or share_rd > 0.52:
            errs.append(f"reserve_dependent share {share_rd:.3f} out of band [0.38,0.52]")
        if share_ge < 0.18 or share_ge > 0.32:
            errs.append(f"genuinely_efficient share {share_ge:.3f} out of band [0.18,0.32]")

    by_depot: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for r in records:
        did = str(r["depot_id"])
        st = str(r["labor_event_stage"])
        by_depot.setdefault(did, {})[st] = r

    for did, m in by_depot.items():
        if len(m) != 3:
            errs.append(f"depot {did} missing stages")
            continue
        reg = str(m["before_labor_shortage"]["operational_regime"])
        for st in STAGES:
            if str(m[st]["operational_regime"]) != reg:
                errs.append(f"depot {did} regime mismatch across stages")

        if reg == "reserve_dependent":
            b0 = float(m["before_labor_shortage"]["breakdown_rate"])
            b1 = float(m["during_labor_shortage"]["breakdown_rate"])
            if b1 < b0 * 1.30:
                errs.append(f"reserve_dependent {did} breakdown during not amplified vs before")
        if reg == "genuinely_efficient":
            b0 = float(m["before_labor_shortage"]["breakdown_rate"])
            b1 = float(m["during_labor_shortage"]["breakdown_rate"])
            if b1 > b0 * 1.08:
                errs.append(f"genuinely_efficient {did} breakdown unstable during shortage")

    for r in records:
        reg = str(r["operational_regime"])
        st = str(r["labor_event_stage"])
        res = float(r["reserve_vehicle_ratio"])
        br = float(r["breakdown_rate"])
        if st == "before_labor_shortage":
            if reg == "reserve_dependent":
                if res < 24.5 or res > 35.5:
                    errs.append(f"{r['depot_id']} reserve_dependent reserve out of band")
                if br < 4.7 or br > 8.6:
                    errs.append(f"{r['depot_id']} reserve_dependent breakdown out of band")
            if reg == "genuinely_efficient":
                if res > 16.5 or res < 7.5:
                    errs.append(f"{r['depot_id']} genuinely_efficient reserve out of band")
                if br > 3.6 or br < 0.75:
                    errs.append(f"{r['depot_id']} genuinely_efficient breakdown out of band")
                if float(r["peak_gap_coverage"]) < 84.0:
                    errs.append(f"{r['depot_id']} genuinely_efficient peak_gap too low")
            if reg in ("reserve_dependent", "genuinely_efficient"):
                pg = float(r["peak_gap_coverage"])
                if pg < 84.5 or pg > 96.0:
                    errs.append(f"{r['depot_id']} peak_gap_coverage not in similar band for regimes")

        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo - 1e-6 or v > hi + 1e-6:
                errs.append(f"{r['depot_id']} {k}={v} out of range")

    if depots >= 24:
        d7 = next((r for r in records if r["depot_id"] == "D0007" and r["labor_event_stage"] == "before_labor_shortage"), None)
        d19 = next((r for r in records if r["depot_id"] == "D0019" and r["labor_event_stage"] == "before_labor_shortage"), None)
        if d7 and str(d7["operational_regime"]) != "reserve_dependent":
            errs.append("narrative D0007 should be reserve_dependent")
        if d19 and str(d19["operational_regime"]) != "genuinely_efficient":
            errs.append("narrative D0019 should be genuinely_efficient")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "operational_regime"),
        "id_field": str(sc.get("id_field") or "depot_id"),
        "dimension_fields": list(sc.get("dimensions") or DIMENSION_KEYS),
        "tooltip_contract": ts.get("tooltip_contract"),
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
            "cross_axis_tradeoff",
            "bottleneck_dimension",
            "subgroup_pathway_divergence",
            "profile_bundle_structure",
        ],
        "applied_events": [{"type": "labor_shortage", "stage": "during_labor_shortage", "targets": ["reserve_dependent"]}],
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
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_09_package_re.json"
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
