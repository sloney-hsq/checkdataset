#!/usr/bin/env python3
"""parallel_10 — package-driven supplier parallel coordinates (stdlib only, single file like parallel_09).

From repo root (same as parallel_01..10 batch):
  python Parallel/parallel_10/parallel10_data_generator.py --count 2 --overwrite
Then:
  python Parallel/batch_render_parallel_html.py --overwrite
"""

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

THEME_SLUG = "parallel_10"
CHART_TYPE = "parallel"

_ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Supplier domain (formerly parallel_10_supplier_records.py)
# ---------------------------------------------------------------------------

MODELS = ["throughput_locked", "resilience_partner", "hybrid_buffer", "spot_market"]

# Total supplier configs across all contract models (sum of per-model supplier counts).
# Each config × 3 event stages → total tabular rows in [120, 150].
# Aligned with parallel_09: DEPOT_COUNT_MIN/MAX = 40/50.
CONFIG_COUNT_MIN = 40
CONFIG_COUNT_MAX = 50
MIN_SUPPLIERS_PER_MODEL = 5

AXIS_META: List[Dict[str, Any]] = [
    {"key": "on_time_rate", "label": "On-Time Rate", "higher_is_better": True, "range": [70, 99]},
    {"key": "fill_rate", "label": "Fill Rate", "higher_is_better": True, "range": [72, 99]},
    {"key": "unit_cost", "label": "Unit Cost", "higher_is_better": False, "range": [0.45, 2.4]},
    {"key": "cold_chain_integrity", "label": "Cold-Chain Integrity", "higher_is_better": True, "range": [60, 99.5]},
    {"key": "spoilage_rate", "label": "Spoilage Rate", "higher_is_better": False, "range": [0.5, 14]},
    {"key": "emergency_restock_capacity", "label": "Emergency Restock Capacity", "higher_is_better": True, "range": [5, 100]},
]
DEFAULT_AXIS_ORDER = [item["key"] for item in AXIS_META]
STAGE_LABELS = {"before_event_1": "Before Event 1", "in_event_1": "During Event 1", "after_event_1": "After Event 1"}
METRIC_DIRECTIONS = {
    "on_time_rate": "Higher is better",
    "fill_rate": "Higher is better",
    "unit_cost": "Lower is better",
    "cold_chain_integrity": "Higher is better",
    "spoilage_rate": "Lower is better",
    "emergency_restock_capacity": "Higher is better",
}

MODEL_PARAMS_BASE: Dict[str, Any] = {
    "throughput_locked": {
        "prefix": "TL",
        "base": {
            "on_time_rate": 96.5,
            "fill_rate": 97.2,
            "unit_cost": 0.66,
            "cold_chain_integrity": 79.0,
            "spoilage_rate": 8.5,
            "emergency_restock_capacity": 29.0,
            "claim_resolution_hours": 24.0,
            "route_recovery_hours": 26.0,
        },
        "event_shift": {
            "before_event_1": {
                "on_time_rate": 0.0,
                "fill_rate": 0.0,
                "unit_cost": 0.0,
                "cold_chain_integrity": 0.0,
                "spoilage_rate": 0.0,
                "emergency_restock_capacity": 0.0,
                "claim_resolution_hours": 0.0,
                "route_recovery_hours": 0.0,
            },
            "in_event_1": {
                "on_time_rate": -1.2,
                "fill_rate": -1.8,
                "unit_cost": 0.08,
                "cold_chain_integrity": -11.0,
                "spoilage_rate": 3.5,
                "emergency_restock_capacity": -14.0,
                "claim_resolution_hours": 8.0,
                "route_recovery_hours": 10.0,
            },
            "after_event_1": {
                "on_time_rate": -0.4,
                "fill_rate": -0.8,
                "unit_cost": 0.03,
                "cold_chain_integrity": -4.5,
                "spoilage_rate": 1.5,
                "emergency_restock_capacity": -6.0,
                "claim_resolution_hours": 4.0,
                "route_recovery_hours": 5.0,
            },
        },
    },
    "resilience_partner": {
        "prefix": "RP",
        "base": {
            "on_time_rate": 91.5,
            "fill_rate": 92.5,
            "unit_cost": 1.34,
            "cold_chain_integrity": 95.0,
            "spoilage_rate": 2.8,
            "emergency_restock_capacity": 88.0,
            "claim_resolution_hours": 10.0,
            "route_recovery_hours": 11.0,
        },
        "event_shift": {
            "before_event_1": {
                "on_time_rate": 0.0,
                "fill_rate": 0.0,
                "unit_cost": 0.0,
                "cold_chain_integrity": 0.0,
                "spoilage_rate": 0.0,
                "emergency_restock_capacity": 0.0,
                "claim_resolution_hours": 0.0,
                "route_recovery_hours": 0.0,
            },
            "in_event_1": {
                "on_time_rate": -0.4,
                "fill_rate": -0.7,
                "unit_cost": 0.04,
                "cold_chain_integrity": -2.5,
                "spoilage_rate": 0.9,
                "emergency_restock_capacity": -5.0,
                "claim_resolution_hours": 2.0,
                "route_recovery_hours": 3.0,
            },
            "after_event_1": {
                "on_time_rate": 0.0,
                "fill_rate": -0.2,
                "unit_cost": 0.02,
                "cold_chain_integrity": -0.8,
                "spoilage_rate": 0.3,
                "emergency_restock_capacity": -2.0,
                "claim_resolution_hours": 1.0,
                "route_recovery_hours": 1.0,
            },
        },
    },
    "hybrid_buffer": {
        "prefix": "HB",
        "base": {
            "on_time_rate": 93.8,
            "fill_rate": 94.4,
            "unit_cost": 1.02,
            "cold_chain_integrity": 90.0,
            "spoilage_rate": 4.8,
            "emergency_restock_capacity": 72.0,
            "claim_resolution_hours": 14.0,
            "route_recovery_hours": 15.0,
        },
        "event_shift": {
            "before_event_1": {
                "on_time_rate": 0.0,
                "fill_rate": 0.0,
                "unit_cost": 0.0,
                "cold_chain_integrity": 0.0,
                "spoilage_rate": 0.0,
                "emergency_restock_capacity": 0.0,
                "claim_resolution_hours": 0.0,
                "route_recovery_hours": 0.0,
            },
            "in_event_1": {
                "on_time_rate": -0.7,
                "fill_rate": -1.0,
                "unit_cost": 0.05,
                "cold_chain_integrity": -4.0,
                "spoilage_rate": 1.4,
                "emergency_restock_capacity": -7.0,
                "claim_resolution_hours": 3.0,
                "route_recovery_hours": 4.0,
            },
            "after_event_1": {
                "on_time_rate": -0.2,
                "fill_rate": -0.4,
                "unit_cost": 0.02,
                "cold_chain_integrity": -1.8,
                "spoilage_rate": 0.6,
                "emergency_restock_capacity": -3.0,
                "claim_resolution_hours": 1.5,
                "route_recovery_hours": 2.0,
            },
        },
    },
    "spot_market": {
        "prefix": "SM",
        "base": {
            "on_time_rate": 85.5,
            "fill_rate": 87.2,
            "unit_cost": 0.92,
            "cold_chain_integrity": 82.0,
            "spoilage_rate": 7.1,
            "emergency_restock_capacity": 45.0,
            "claim_resolution_hours": 20.0,
            "route_recovery_hours": 22.0,
        },
        "event_shift": {
            "before_event_1": {
                "on_time_rate": 0.0,
                "fill_rate": 0.0,
                "unit_cost": 0.0,
                "cold_chain_integrity": 0.0,
                "spoilage_rate": 0.0,
                "emergency_restock_capacity": 0.0,
                "claim_resolution_hours": 0.0,
                "route_recovery_hours": 0.0,
            },
            "in_event_1": {
                "on_time_rate": -1.0,
                "fill_rate": -1.5,
                "unit_cost": 0.06,
                "cold_chain_integrity": -6.0,
                "spoilage_rate": 2.3,
                "emergency_restock_capacity": -9.0,
                "claim_resolution_hours": 5.0,
                "route_recovery_hours": 6.0,
            },
            "after_event_1": {
                "on_time_rate": -0.5,
                "fill_rate": -0.7,
                "unit_cost": 0.03,
                "cold_chain_integrity": -2.5,
                "spoilage_rate": 1.1,
                "emergency_restock_capacity": -4.0,
                "claim_resolution_hours": 2.5,
                "route_recovery_hours": 3.0,
            },
        },
    },
}


def _clamp_supplier(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


_MODEL_PREFIXES = {"throughput_locked": "TL", "resilience_partner": "RP", "hybrid_buffer": "HB", "spot_market": "SM"}
_ARCHETYPES = [MODEL_PARAMS_BASE[m] for m in MODELS]


def _get_model_params(seed: int | None) -> dict:
    """Return model params with role rotation and larger perturbation."""
    if seed is None:
        return dict(MODEL_PARAMS_BASE)
    rng = random.Random(seed)
    shuffled = list(_ARCHETYPES)
    rng.shuffle(shuffled)
    params = {}
    for i, model_name in enumerate(MODELS):
        arch = shuffled[i]
        base = {}
        for k2, v2 in arch["base"].items():
            if isinstance(v2, (int, float)):
                if k2 == "unit_cost":
                    base[k2] = round(v2 + rng.uniform(-0.15, 0.15), 2)
                elif k2 in ("claim_resolution_hours", "route_recovery_hours"):
                    base[k2] = round(v2 + rng.uniform(-3.0, 3.0), 1)
                elif k2 == "emergency_restock_capacity":
                    base[k2] = round(v2 + rng.uniform(-10.0, 10.0), 1)
                elif k2 in ("on_time_rate", "fill_rate"):
                    base[k2] = round(v2 + rng.uniform(-2.0, 2.0), 2)
                elif k2 == "cold_chain_integrity":
                    base[k2] = round(v2 + rng.uniform(-5.0, 5.0), 2)
                elif k2 == "spoilage_rate":
                    base[k2] = round(v2 + rng.uniform(-1.5, 1.5), 2)
                else:
                    base[k2] = round(v2 + rng.uniform(-1.0, 1.0), 2)
            else:
                base[k2] = v2
        params[model_name] = {"prefix": _MODEL_PREFIXES[model_name], "base": base, "event_shift": dict(arch["event_shift"])}
    return params


def pick_model_supplier_counts(rng: random.Random) -> Dict[str, int]:
    """Total supplier configs in [CONFIG_COUNT_MIN, CONFIG_COUNT_MAX], split across MODELS (rows = 3 × total)."""
    n_models = len(MODELS)
    total = rng.randint(CONFIG_COUNT_MIN, CONFIG_COUNT_MAX)
    floor_needed = n_models * MIN_SUPPLIERS_PER_MODEL
    if total < floor_needed:
        total = floor_needed
    remaining = total - floor_needed
    counts_list = [MIN_SUPPLIERS_PER_MODEL] * n_models
    for _ in range(remaining):
        counts_list[rng.randrange(n_models)] += 1
    rng.shuffle(counts_list)
    return dict(zip(MODELS, counts_list))


def _build_records_inner(seed: int | None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rng = random.Random(seed if seed is not None else 20260317)
    params = _get_model_params(seed)
    model_counts = pick_model_supplier_counts(rng)
    records: List[Dict[str, Any]] = []
    stages = ["before_event_1", "in_event_1", "after_event_1"]
    for contract_model, config in params.items():
        n_suppliers = model_counts[contract_model]
        for supplier_index in range(1, n_suppliers + 1):
            supplier_id = f"{config['prefix']}_{supplier_index:03d}"
            biases = {
                "on_time_rate": rng.gauss(0, 1.0),
                "fill_rate": rng.gauss(0, 1.1),
                "unit_cost": rng.gauss(0, 0.05),
                "cold_chain_integrity": rng.gauss(0, 2.0),
                "spoilage_rate": rng.gauss(0, 0.7),
                "emergency_restock_capacity": rng.gauss(0, 5.5),
                "claim_resolution_hours": rng.gauss(0, 2.5),
                "route_recovery_hours": rng.gauss(0, 2.7),
            }
            for stage_code in stages:
                record: Dict[str, Any] = {
                    "supplier_id": supplier_id,
                    "contract_model": contract_model,
                    "stage_code": stage_code,
                    "stage_label": STAGE_LABELS[stage_code],
                }
                for axis in AXIS_META:
                    key = axis["key"]
                    base = config["base"][key]
                    shift = config["event_shift"][stage_code][key]
                    noise = rng.gauss(0, 0.75 if key != "unit_cost" else 0.03)
                    value = base + shift + biases[key] + noise
                    record[key] = round(_clamp_supplier(value, axis["range"][0], axis["range"][1]), 2)
                claim = (
                    config["base"]["claim_resolution_hours"]
                    + config["event_shift"][stage_code]["claim_resolution_hours"]
                    + biases["claim_resolution_hours"]
                    + rng.gauss(0, 1.2)
                )
                route = (
                    config["base"]["route_recovery_hours"]
                    + config["event_shift"][stage_code]["route_recovery_hours"]
                    + biases["route_recovery_hours"]
                    + rng.gauss(0, 1.4)
                )
                record["claim_resolution_hours"] = round(_clamp_supplier(claim, 2, 72), 1)
                record["route_recovery_hours"] = round(_clamp_supplier(route, 3, 60), 1)
                record["candidate_low_cost_high_fill"] = record["unit_cost"] <= 0.85 and record["fill_rate"] >= 95.0
                records.append(record)
    enrich_percentiles(records)
    metadata = compute_metadata(records)
    sanity_check_soft(records, metadata)
    return records, metadata


def build_records(seed: int | None = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if seed is None:
        return _build_records_inner(None)
    for attempt in range(20):
        records, metadata = _build_records_inner(seed + attempt * 1000)
        if validate_story(metadata):
            return records, metadata
    print(f"  [warn] no valid story after 20 attempts for seed={seed}, using last", file=sys.stderr)
    return records, metadata


def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for axis in AXIS_META:
        key = axis["key"]
        global_values = sorted(record[key] for record in records)
        by_model: Dict[str, List[float]] = {}
        for record in records:
            by_model.setdefault(record["contract_model"], []).append(record[key])
        by_sorted = {model: sorted(values) for model, values in by_model.items()}
        for record in records:
            global_pct = bisect.bisect_right(global_values, record[key]) / len(global_values) * 100
            model_values = by_sorted[record["contract_model"]]
            model_pct = bisect.bisect_right(model_values, record[key]) / len(model_values) * 100
            record.setdefault("percentiles_within_model", {})[key] = round(model_pct, 1)
            record.setdefault("percentiles_global", {})[key] = round(global_pct, 1)


def compute_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    candidate_records = [r for r in records if r["candidate_low_cost_high_fill"]]
    by_model: Dict[str, int] = {}
    for r in candidate_records:
        by_model[r["contract_model"]] = by_model.get(r["contract_model"], 0) + 1
    dominant_candidate_model = max(by_model, key=by_model.get) if by_model else MODELS[0]

    model_means: Dict[str, Dict[str, float]] = {}
    for model in MODELS:
        model_records = [r for r in records if r["contract_model"] == model]
        model_means[model] = {
            axis["key"]: statistics.fmean(r[axis["key"]] for r in model_records) for axis in AXIS_META
        }

    best_resilience_model = max(MODELS, key=lambda m: model_means[m]["cold_chain_integrity"])
    candidate_means = (
        {axis["key"]: statistics.fmean(r[axis["key"]] for r in candidate_records) for axis in AXIS_META}
        if candidate_records
        else model_means[dominant_candidate_model]
    )
    resilience_means = model_means[best_resilience_model]
    weaknesses: Dict[str, float] = {}
    for axis in AXIS_META[3:]:
        key = axis["key"]
        weaknesses[key] = (
            resilience_means[key] - candidate_means[key]
            if axis["higher_is_better"]
            else candidate_means[key] - resilience_means[key]
        )
    dominant_back_axis_problem = max(weaknesses, key=weaknesses.get) if weaknesses else "emergency_restock_capacity"

    cold_chain_drop_by_model: Dict[str, float] = {}
    for model in MODELS:
        before_items = [r for r in records if r["contract_model"] == model and r["stage_code"] == "before_event_1"]
        during_items = [r for r in records if r["contract_model"] == model and r["stage_code"] == "in_event_1"]
        if before_items and during_items:
            before = statistics.fmean(r["cold_chain_integrity"] for r in before_items)
            during = statistics.fmean(r["cold_chain_integrity"] for r in during_items)
            cold_chain_drop_by_model[model] = round(before - during, 2)
        else:
            cold_chain_drop_by_model[model] = 0.0

    selected_hover_record = next(
        r for r in records if r["contract_model"] == dominant_candidate_model and r["stage_code"] == "in_event_1"
    )
    supplier_config_total = len({r["supplier_id"] for r in records})
    return {
        "record_count": len(records),
        "supplier_config_total": supplier_config_total,
        "dominant_candidate_model": dominant_candidate_model,
        "dominant_back_axis_problem": dominant_back_axis_problem,
        "cold_chain_drop_by_model": cold_chain_drop_by_model,
        "selected_hover_supplier_id": selected_hover_record["supplier_id"],
        "selected_hover_stage": selected_hover_record["stage_label"],
    }


def validate_story(metadata: Dict[str, Any]) -> bool:
    if not metadata.get("dominant_candidate_model"):
        return False
    drops = metadata.get("cold_chain_drop_by_model", {})
    if not any(v > 2.0 for v in drops.values()):
        return False
    return True


def sanity_check_soft(records: List[Dict[str, Any]], metadata: Dict[str, Any]) -> None:
    n = len(records)
    n_cfg = int(metadata.get("supplier_config_total") or len({r["supplier_id"] for r in records}))
    expected = 3 * n_cfg
    if n != expected or n % 3 != 0:
        print(
            f"  [warn] record count={n}, expected {expected} (3 × {n_cfg} supplier configs)",
            file=sys.stderr,
        )


# ---------------------------------------------------------------------------
# Package IO + CLI
# ---------------------------------------------------------------------------


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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


def build_story_from_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """Map compute_metadata() output to top-level story_metadata / anchors (QA + template)."""
    return {
        "dominant_candidate_model": str(metadata.get("dominant_candidate_model") or ""),
        "dominant_back_axis_problem": str(metadata.get("dominant_back_axis_problem") or ""),
        "cold_chain_drop_by_model": dict(metadata.get("cold_chain_drop_by_model") or {}),
        "selected_hover_supplier_id": str(metadata.get("selected_hover_supplier_id") or ""),
        "selected_hover_stage": str(metadata.get("selected_hover_stage") or ""),
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n = len(records)
    if n % 3 != 0:
        errs.append(f"record_count {n} not divisible by 3")
        return errs
    cfg = n // 3
    if cfg < CONFIG_COUNT_MIN or cfg > CONFIG_COUNT_MAX:
        errs.append(
            f"supplier config count {cfg} (record_count//3) not in [{CONFIG_COUNT_MIN}, {CONFIG_COUNT_MAX}]"
        )
    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "contract_model"),
        "id_field": str(sc.get("id_field") or "supplier_id"),
        "dimension_fields": list(sc.get("dimensions") or [a["key"] for a in AXIS_META]),
        "tooltip_contract": ts.get("tooltip_contract"),
        "event_stage_field": str(sc.get("event_stage_field") or "stage_code"),
        "group_label": str(sc.get("group_label") or "Contract model"),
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
    title = str(theme.get("title") or "Supplier Efficiency vs Resilience")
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
            "minority_profile_signal",
        ],
        "applied_events": [{"type": "supply_disruption_event", "stage": "in_event_1", "targets": ["throughput_locked"]}],
        "field_roles": build_field_roles(package),
        "series_models": list(MODELS),
        "story_metadata": story,
        "axis_meta": list(AXIS_META),
        "default_axis_order": list(DEFAULT_AXIS_ORDER),
        "selected_axis_default": "cold_chain_integrity",
        "metric_directions": dict(METRIC_DIRECTIONS),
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
        seed_try = derived_seed + attempt * 9973
        try:
            records, metadata = build_records(seed_try)
        except Exception as e:  # noqa: BLE001
            last_err = e
            continue
        errs = validate_records(records)
        if errs:
            last_err = RuntimeError("; ".join(errs[:8]))
            continue
        if not validate_story(metadata):
            last_err = RuntimeError("validate_story failed")
            continue
        story = build_story_from_metadata(metadata)
        scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))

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

    root = _ROOT
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_10_package_re.json"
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
