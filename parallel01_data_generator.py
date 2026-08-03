#!/usr/bin/env python3
"""parallel_01 — package-driven parallel coordinates data (stdlib only)."""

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

THEME_SLUG = "parallel_01"
CHART_TYPE = "parallel"

CONFIG_COUNT_MIN = 60
CONFIG_COUNT_MAX = 70

MODELS: Tuple[str, ...] = (
    "throughput_locked",
    "resilience_partner",
    "hybrid_buffer",
    "spot_market",
)
MODEL_PREFIX = {
    "throughput_locked": "TL",
    "resilience_partner": "RP",
    "hybrid_buffer": "HB",
    "spot_market": "SM",
}

STAGES = ("before_event_1", "in_event_1", "after_event_1")
STAGE_LABELS = {
    "before_event_1": "Before Event 1",
    "in_event_1": "During Event 1",
    "after_event_1": "After Event 1",
}

# Order matches theme_spec.series_configuration.dimensions
DIMENSION_KEYS: List[str] = [
    "on_time_rate",
    "fill_rate",
    "unit_cost",
    "spoilage_rate",
    "cold_chain_integrity",
    "claim_resolution_time",
    "emergency_restock_capacity",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "on_time_rate", "label": "On-Time Rate", "higher_is_better": True, "range": [70.0, 99.0]},
    {"key": "fill_rate", "label": "Fill Rate", "higher_is_better": True, "range": [72.0, 99.0]},
    {"key": "unit_cost", "label": "Unit Cost", "higher_is_better": False, "range": [0.45, 2.4]},
    {"key": "spoilage_rate", "label": "Spoilage Rate", "higher_is_better": False, "range": [0.5, 14.0]},
    {"key": "cold_chain_integrity", "label": "Cold-Chain Integrity", "higher_is_better": True, "range": [60.0, 99.5]},
    {"key": "claim_resolution_time", "label": "Claim Resolution Time", "higher_is_better": False, "range": [5.0, 100.0]},
    {"key": "emergency_restock_capacity", "label": "Emergency Restock Capacity", "higher_is_better": True, "range": [5.0, 100.0]},
]

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)

NUMERIC_RANGES = {m["key"]: tuple(m["range"]) for m in AXIS_META}

METRIC_DIRECTIONS = {
    "on_time_rate": "Higher is better",
    "fill_rate": "Higher is better",
    "unit_cost": "Lower is better",
    "spoilage_rate": "Lower is better",
    "cold_chain_integrity": "Higher is better",
    "claim_resolution_time": "Lower is better",
    "emergency_restock_capacity": "Higher is better",
}

MODEL_RATIO_WEIGHTS: Tuple[Tuple[str, int], ...] = (
    ("throughput_locked", 8),
    ("hybrid_buffer", 5),
    ("resilience_partner", 4),
    ("spot_market", 3),
)


def _min_records_per_contract_model() -> int:
    """Floor share for smallest weight (3) over sum 20, times one row per stage."""
    return len(STAGES) * max(1, (CONFIG_COUNT_MIN * 3) // 20)


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def pick_model_config_counts(rng: random.Random) -> Dict[str, int]:
    total = rng.randint(CONFIG_COUNT_MIN, CONFIG_COUNT_MAX)
    weight_sum = sum(weight for _, weight in MODEL_RATIO_WEIGHTS)
    counts: Dict[str, int] = {}
    remainders: List[Tuple[float, str]] = []
    assigned = 0
    for model, weight in MODEL_RATIO_WEIGHTS:
        exact = total * weight / weight_sum
        base = max(1, int(exact))
        counts[model] = base
        assigned += base
        remainders.append((exact - base, model))

    if assigned > total:
        for _, model in sorted(remainders):
            if assigned <= total:
                break
            if counts[model] > 1:
                counts[model] -= 1
                assigned -= 1
    elif assigned < total:
        for _, model in sorted(remainders, reverse=True):
            if assigned >= total:
                break
            counts[model] += 1
            assigned += 1

    counts.setdefault("throughput_locked", 1)
    counts.setdefault("resilience_partner", 1)
    counts.setdefault("hybrid_buffer", 1)
    counts.setdefault("spot_market", 1)
    return counts


def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for key in DIMENSION_KEYS:
        global_values = sorted(float(r[key]) for r in records)
        by_model: Dict[str, List[float]] = {}
        for r in records:
            by_model.setdefault(str(r["contract_model"]), []).append(float(r[key]))
        by_sorted = {m: sorted(v) for m, v in by_model.items()}
        n_g = len(global_values)
        for r in records:
            gv = global_values
            val = float(r[key])
            g_pct = bisect.bisect_right(gv, val) / n_g * 100 if n_g else 0.0
            mv = by_sorted[r["contract_model"]]
            m_pct = bisect.bisect_right(mv, val) / len(mv) * 100 if mv else 0.0
            r.setdefault("percentiles_within_model", {})[key] = round(m_pct, 1)
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)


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


def sample_base_metrics(rng: random.Random, model: str) -> Dict[str, float]:
    if model == "throughput_locked":
        on_time = rng.uniform(91.0, 98.5)
        fill = rng.uniform(92.0, 99.0)
        unit_cost = rng.uniform(0.45, 0.98)
        spoil = rng.uniform(5.5, 13.5)
        cold = rng.uniform(60.0, 74.5)
        claim = rng.uniform(14.0, 55.0)
        emerg = rng.uniform(18.0, 52.0)
    elif model == "resilience_partner":
        on_time = rng.uniform(88.5, 95.5)
        fill = rng.uniform(90.0, 97.0)
        unit_cost = rng.uniform(1.05, 1.85)
        spoil = rng.uniform(0.5, 2.85)
        cold = rng.uniform(86.0, 97.5)
        claim = rng.uniform(8.0, 38.0)
        emerg = rng.uniform(72.0, 98.0)
    elif model == "hybrid_buffer":
        on_time = rng.uniform(89.0, 96.0)
        fill = rng.uniform(90.5, 96.5)
        unit_cost = rng.uniform(0.85, 1.45)
        spoil = rng.uniform(2.0, 8.0)
        cold = rng.uniform(75.0, 92.0)
        claim = rng.uniform(12.0, 48.0)
        emerg = rng.uniform(45.0, 88.0)
    else:  # spot_market
        on_time = rng.uniform(82.0, 96.0)
        fill = rng.uniform(84.0, 98.0)
        unit_cost = rng.uniform(0.55, 2.15)
        spoil = rng.uniform(1.0, 12.0)
        cold = rng.uniform(62.0, 95.0)
        claim = rng.uniform(10.0, 85.0)
        emerg = rng.uniform(22.0, 95.0)

    # Negative correlation TL: cheaper -> worse cold (guardrail)
    if model == "throughput_locked":
        bias = (0.98 - unit_cost) * 8.0
        cold = clamp(cold - bias + rng.gauss(0, 2.0), *NUMERIC_RANGES["cold_chain_integrity"])
        spoil = clamp(spoil + bias * 0.35 + rng.gauss(0, 0.8), *NUMERIC_RANGES["spoilage_rate"])
    return {
        "on_time_rate": on_time,
        "fill_rate": fill,
        "unit_cost": unit_cost,
        "spoilage_rate": spoil,
        "cold_chain_integrity": cold,
        "claim_resolution_time": claim,
        "emergency_restock_capacity": emerg,
    }


def apply_stage_transform(
    rng: random.Random,
    model: str,
    stage: str,
    base: Dict[str, float],
    scenario_mode: str,
    event_strength: float,
) -> Dict[str, float]:
    out = dict(base)
    if stage == "in_event_1":
        if model == "throughput_locked":
            out["cold_chain_integrity"] *= 0.80 - 0.08 * event_strength
            out["spoilage_rate"] *= 1.20 + 0.24 * event_strength
            out["on_time_rate"] *= 0.985 - 0.01 * event_strength
            out["fill_rate"] *= 0.992 - 0.008 * event_strength
            out["claim_resolution_time"] *= 1.04 + 0.06 * event_strength
            out["emergency_restock_capacity"] *= 0.78 - 0.10 * event_strength
        elif model == "resilience_partner":
            out["cold_chain_integrity"] *= 0.992 - 0.006 * event_strength
            out["spoilage_rate"] *= 1.02 + 0.04 * event_strength
            out["emergency_restock_capacity"] *= 1.02 + 0.04 * event_strength
        elif model == "hybrid_buffer":
            out["on_time_rate"] *= 0.992
            out["spoilage_rate"] *= 1.06 + 0.05 * event_strength
            out["emergency_restock_capacity"] *= 0.93 - 0.03 * event_strength
        else:
            out["on_time_rate"] *= 0.982 - 0.008 * event_strength
            out["fill_rate"] *= 0.988 - 0.006 * event_strength
            out["claim_resolution_time"] *= 1.03 + 0.04 * event_strength
    elif stage == "after_event_1":
        if model == "throughput_locked":
            out["cold_chain_integrity"] *= 0.92 - 0.03 * event_strength
            out["spoilage_rate"] *= 1.08 + 0.08 * event_strength
            out["emergency_restock_capacity"] *= 0.90 - 0.04 * event_strength
            out["claim_resolution_time"] *= 1.02 + 0.03 * event_strength
        elif model == "resilience_partner":
            out["spoilage_rate"] *= 1.01 + 0.02 * event_strength
        elif model == "hybrid_buffer":
            out["spoilage_rate"] *= 1.03 + 0.03 * event_strength
            out["emergency_restock_capacity"] *= 0.96
        else:
            out["claim_resolution_time"] *= 1.01 + 0.02 * event_strength

    if scenario_mode == "optional_event_perturbation" and stage == "in_event_1":
        if model == "throughput_locked":
            out["cold_chain_integrity"] *= rng.uniform(0.90, 0.96)
            out["spoilage_rate"] *= rng.uniform(1.06, 1.16)
        elif model == "spot_market":
            out["claim_resolution_time"] *= rng.uniform(1.03, 1.12)

    return out


def build_one_record(
    rng: random.Random,
    model: str,
    supplier_id: str,
    stage: str,
    base: Dict[str, float],
    scenario_mode: str,
    event_strength: float,
) -> Dict[str, Any]:
    raw = apply_stage_transform(rng, model, stage, base, scenario_mode, event_strength)
    rec: Dict[str, Any] = {
        "supplier_id": supplier_id,
        "contract_model": model,
        "stage_code": stage,
        "stage_label": STAGE_LABELS[stage],
    }
    rec["on_time_rate"] = round(clamp(raw["on_time_rate"], *NUMERIC_RANGES["on_time_rate"]), 2)
    rec["fill_rate"] = round(clamp(raw["fill_rate"], *NUMERIC_RANGES["fill_rate"]), 2)
    rec["unit_cost"] = round(clamp(raw["unit_cost"], *NUMERIC_RANGES["unit_cost"]), 2)
    rec["spoilage_rate"] = round(clamp(raw["spoilage_rate"], *NUMERIC_RANGES["spoilage_rate"]), 2)
    rec["cold_chain_integrity"] = round(clamp(raw["cold_chain_integrity"], *NUMERIC_RANGES["cold_chain_integrity"]), 2)
    rec["claim_resolution_time"] = round(clamp(raw["claim_resolution_time"], *NUMERIC_RANGES["claim_resolution_time"]), 1)
    rec["emergency_restock_capacity"] = round(clamp(raw["emergency_restock_capacity"], *NUMERIC_RANGES["emergency_restock_capacity"]), 1)
    rec["candidate_low_cost_high_fill"] = bool(rec["unit_cost"] < 1.0 and rec["fill_rate"] >= 95.0)
    if rec["cold_chain_integrity"] >= 88.0 and rec["spoilage_rate"] <= 2.5:
        rec["risk_exposure_band"] = "low"
    elif rec["cold_chain_integrity"] >= 75.0 and rec["spoilage_rate"] <= 7.0:
        rec["risk_exposure_band"] = "medium"
    else:
        rec["risk_exposure_band"] = "high"
    return rec


def build_records(rng: random.Random, theme_spec: Dict[str, Any], profile: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], str]:
    scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))
    event_strength = 0.35 + float(profile.get("event_strength_jitter", 0.0) or 0.0)
    event_strength = clamp(event_strength, 0.25, 1.15)

    counts = pick_model_config_counts(rng)
    records: List[Dict[str, Any]] = []
    for model in MODELS:
        pfx = MODEL_PREFIX[model]
        for i in range(1, counts.get(model, 0) + 1):
            sid = f"{pfx}_{i:03d}"
            base = sample_base_metrics(rng, model)
            for st in STAGES:
                records.append(build_one_record(rng, model, sid, st, base, scenario_mode, event_strength))

    enrich_percentiles(records)
    return records, scenario_mode


def compute_story_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_model: Dict[str, List[Dict[str, Any]]] = {m: [] for m in MODELS}
    for r in records:
        by_model.setdefault(str(r["contract_model"]), []).append(r)

    def mean_for(model: str, key: str) -> float:
        rows = by_model.get(model, [])
        if not rows:
            return 0.0
        return float(statistics.fmean(float(x[key]) for x in rows))

    cold_best = max(MODELS, key=lambda m: mean_for(m, "cold_chain_integrity"))
    spoil_worst = max(MODELS, key=lambda m: mean_for(m, "spoilage_rate"))

    cold_drop: Dict[str, float] = {}
    for m in MODELS:
        bef = [r for r in by_model[m] if r["stage_code"] == "before_event_1"]
        dur = [r for r in by_model[m] if r["stage_code"] == "in_event_1"]
        if bef and dur:
            cold_drop[m] = round(
                statistics.fmean([float(x["cold_chain_integrity"]) for x in bef])
                - statistics.fmean([float(x["cold_chain_integrity"]) for x in dur]),
                2,
            )
        else:
            cold_drop[m] = 0.0

    tl = [r for r in records if r["contract_model"] == "throughput_locked" and r["candidate_low_cost_high_fill"]]
    dominant_fragile = "throughput_locked"
    return {
        "record_count": len(records),
        "config_count": len(records) // len(STAGES) if len(records) % len(STAGES) == 0 else 0,
        "visible_leader_class": "throughput_locked",
        "hidden_resilience_leader": cold_best,
        "highest_mean_spoilage_model": spoil_worst,
        "cold_chain_drop_by_model": cold_drop,
        "throughput_locked_low_cost_high_fill_count": len(tl),
        "dominant_fragile_regime": dominant_fragile,
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n_rec = len(records)
    if n_rec % len(STAGES) != 0:
        errs.append(f"record_count {n_rec} not divisible by {len(STAGES)}")
    n_cfg = n_rec // len(STAGES)
    if n_cfg < CONFIG_COUNT_MIN or n_cfg > CONFIG_COUNT_MAX:
        errs.append(f"config_count {n_cfg} not in [{CONFIG_COUNT_MIN}, {CONFIG_COUNT_MAX}]")

    seen: Dict[str, int] = {}
    for r in records:
        sid = str(r["supplier_id"])
        seen[sid] = seen.get(sid, 0) + 1
    for sid, count in seen.items():
        if count != len(STAGES):
            errs.append(f"{sid} appears {count} times (expected {len(STAGES)})")

    min_needed = _min_records_per_contract_model()
    for m in MODELS:
        c = sum(1 for r in records if r["contract_model"] == m)
        if c < min_needed:
            errs.append(
                f"{m} record count {c} < {min_needed} "
                f"(expected at least CONFIG_COUNT_MIN * min_weight/weight_sum configs * {len(STAGES)} stages)"
            )

    tl = [r for r in records if r["contract_model"] == "throughput_locked"]
    if not any(float(r["cold_chain_integrity"]) < 75.0 for r in tl):
        errs.append("throughput_locked needs some cold_chain_integrity < 75")

    rp = [r for r in records if r["contract_model"] == "resilience_partner"]
    if rp:
        mean_cold = statistics.fmean(float(r["cold_chain_integrity"]) for r in rp)
        if mean_cold < 82.0:
            errs.append("resilience_partner mean cold_chain_integrity too low")

    before_tl = [r for r in records if r["contract_model"] == "throughput_locked" and r["stage_code"] == "before_event_1"]
    before_rp = [r for r in records if r["contract_model"] == "resilience_partner" and r["stage_code"] == "before_event_1"]
    if before_tl and before_rp:
        if statistics.fmean(float(r["unit_cost"]) for r in before_tl) >= statistics.fmean(float(r["unit_cost"]) for r in before_rp):
            errs.append("throughput_locked should remain cheaper than resilience_partner on average")

    for r in records:
        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo or v > hi:
                errs.append(f"{r['supplier_id']} {k}={v} out of range")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "contract_model"),
        "id_field": str(sc.get("id_field") or "supplier_id"),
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
        "suppliers_per_model": profile.get("suppliers_per_model"),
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
        "applied_mechanisms": ["cross_axis_tradeoff", "bottleneck_dimension", "subgroup_pathway_divergence"],
        "applied_events": [{"type": "heat_wave_event", "stage": "in_event_1", "targets": ["throughput_locked"]}],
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
    max_attempts: int = 20,
) -> Dict[str, Any]:
    theme_spec = package.get("theme_spec") or {}
    derived_seed = int(profile.get("derived_seed") or 101)
    last_err: Optional[Exception] = None

    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 9973)
        records, scenario_mode = build_records(rng, theme_spec, profile)
        story = compute_story_metadata(records)
        errs = validate_records(records)
        if errs:
            last_err = RuntimeError("; ".join(errs))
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
    ap = argparse.ArgumentParser(
        description="parallel_01: package-driven data generator (cold-chain logistics)",
    )
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Generate all 10 seed profiles from package",
    )
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_01_package_re.json"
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
