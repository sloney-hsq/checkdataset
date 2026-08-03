#!/usr/bin/env python3
"""parallel_02 package-driven data generation (stdlib only)."""

from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_parallel_02_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "parallel_02"
CHART_TYPE = "parallel"

# Portfolio suppliers × 3 event stages (~60–70 entities × 3).
CONFIG_COUNT_MIN = 60
CONFIG_COUNT_MAX = 70

MODELS = ["base_load_gas", "renewable_hybrid", "storage_first", "demand_response"]
MODEL_PREFIX = {
    "base_load_gas": "BG",
    "renewable_hybrid": "RH",
    "storage_first": "SF",
    "demand_response": "DR",
}
STAGES = [
    ("before_event_1", "Baseline Window"),
    ("in_event_1", "Contingency Window"),
    ("after_event_1", "Recovery Window"),
]

MODEL_RATIO_WEIGHTS: Tuple[Tuple[str, float], ...] = tuple((m, 1.0) for m in MODELS)


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def parse_axis_meta(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    axes = (package.get("theme_spec") or {}).get("parallel_axes") or []
    out: List[Dict[str, Any]] = []
    for axis in axes:
        if not isinstance(axis, dict):
            continue
        rng = axis.get("range") or [0, 100]
        out.append(
            {
                "key": str(axis.get("key")),
                "label": str(axis.get("label") or axis.get("key")),
                "higher_is_better": bool(axis.get("higher_is_better", True)),
                "range": [float(rng[0]), float(rng[1])],
            }
        )
    return out


def build_metric_directions(axis_meta: List[Dict[str, Any]]) -> Dict[str, str]:
    return {
        axis["key"]: ("Higher is better" if axis.get("higher_is_better", True) else "Lower is better")
        for axis in axis_meta
    }


def make_base_vector(model: str) -> Dict[str, float]:
    if model == "base_load_gas":
        return {
            "stability_score": 95.0,
            "renewable_share": 26.0,
            "marginal_cost_mwh": 44.0,
            "storage_utilization": 28.0,
            "congestion_index": 30.0,
            "outage_minutes": 18.0,
        }
    if model == "renewable_hybrid":
        return {
            "stability_score": 88.0,
            "renewable_share": 81.0,
            "marginal_cost_mwh": 58.0,
            "storage_utilization": 66.0,
            "congestion_index": 22.0,
            "outage_minutes": 12.0,
        }
    if model == "storage_first":
        return {
            "stability_score": 92.0,
            "renewable_share": 60.0,
            "marginal_cost_mwh": 52.0,
            "storage_utilization": 88.0,
            "congestion_index": 18.0,
            "outage_minutes": 10.0,
        }
    return {
        "stability_score": 84.0,
        "renewable_share": 48.0,
        "marginal_cost_mwh": 36.0,
        "storage_utilization": 42.0,
        "congestion_index": 42.0,
        "outage_minutes": 26.0,
    }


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

    for m in MODELS:
        counts.setdefault(m, 1)
    return counts


def build_records(rng: random.Random, axis_meta: List[Dict[str, Any]], candidate_field: str) -> List[Dict[str, Any]]:
    ranges = {axis["key"]: (float(axis["range"][0]), float(axis["range"][1])) for axis in axis_meta}
    records: List[Dict[str, Any]] = []
    counts = pick_model_config_counts(rng)
    for model in MODELS:
        base = make_base_vector(model)
        for idx in range(1, counts.get(model, 0) + 1):
            supplier_id = f"{MODEL_PREFIX[model]}_{idx:04d}"
            supplier_noise = {key: rng.uniform(-2.2, 2.2) for key in base}
            for stage_code, stage_label in STAGES:
                stage_shift = {
                    "before_event_1": {"stability_score": 0.0, "renewable_share": 0.0, "marginal_cost_mwh": 0.0, "storage_utilization": 0.0, "congestion_index": 0.0, "outage_minutes": 0.0},
                    "in_event_1": {"stability_score": -4.5 if model == "base_load_gas" else -2.2, "renewable_share": -0.8, "marginal_cost_mwh": 10.0 if model == "base_load_gas" else 6.0, "storage_utilization": -3.5, "congestion_index": 12.0, "outage_minutes": 18.0 if model == "base_load_gas" else 9.0},
                    "after_event_1": {"stability_score": -1.5, "renewable_share": -0.3, "marginal_cost_mwh": 3.0, "storage_utilization": -1.0, "congestion_index": 4.0, "outage_minutes": 6.0},
                }[stage_code]
                rec: Dict[str, Any] = {
                    "supplier_id": supplier_id,
                    "portfolio_model": model,
                    "contract_model": model,
                    "stage_code": stage_code,
                    "stage_label": stage_label,
                }
                for key, base_value in base.items():
                    low, high = ranges[key]
                    value = base_value + supplier_noise[key] + stage_shift[key] + rng.uniform(-1.8, 1.8)
                    rec[key] = round(clamp(value, low, high), 2)
                rec[candidate_field] = bool(rec["renewable_share"] >= 68.0 and rec["marginal_cost_mwh"] <= 52.0)
                records.append(rec)
    return records


def compute_story_metadata(records: List[Dict[str, Any]], candidate_field: str) -> Dict[str, Any]:
    candidate_rows = [r for r in records if r.get(candidate_field)]
    counts: Dict[str, int] = {}
    for row in candidate_rows:
        counts[row["portfolio_model"]] = counts.get(row["portfolio_model"], 0) + 1
    dominant_candidate_model = max(counts, key=counts.get) if counts else "renewable_hybrid"

    means_by_model: Dict[str, Dict[str, float]] = {}
    axis_keys = ["stability_score", "renewable_share", "marginal_cost_mwh", "storage_utilization", "congestion_index", "outage_minutes"]
    for model in MODELS:
        rows = [r for r in records if r["portfolio_model"] == model]
        means_by_model[model] = {key: statistics.fmean(float(r[key]) for r in rows) for key in axis_keys}

    weaknesses = {
        "storage_utilization": means_by_model["storage_first"]["storage_utilization"] - means_by_model[dominant_candidate_model]["storage_utilization"],
        "congestion_index": means_by_model[dominant_candidate_model]["congestion_index"] - means_by_model["storage_first"]["congestion_index"],
        "outage_minutes": means_by_model[dominant_candidate_model]["outage_minutes"] - means_by_model["storage_first"]["outage_minutes"],
    }
    dominant_back_axis_problem = max(weaknesses, key=weaknesses.get)

    stability_drop_by_model: Dict[str, float] = {}
    for model in MODELS:
        before = [r for r in records if r["portfolio_model"] == model and r["stage_code"] == "before_event_1"]
        during = [r for r in records if r["portfolio_model"] == model and r["stage_code"] == "in_event_1"]
        if before and during:
            stability_drop_by_model[model] = round(
                statistics.fmean(float(r["stability_score"]) for r in before)
                - statistics.fmean(float(r["stability_score"]) for r in during),
                2,
            )
        else:
            stability_drop_by_model[model] = 0.0

    selected_hover = next(
        (r for r in records if r["portfolio_model"] == dominant_candidate_model and r["stage_code"] == "in_event_1"),
        records[0],
    )
    return {
        "record_count": len(records),
        "dominant_candidate_model": dominant_candidate_model,
        "dominant_back_axis_problem": dominant_back_axis_problem,
        "stability_drop_by_model": stability_drop_by_model,
        "selected_hover_supplier_id": selected_hover["supplier_id"],
        "selected_hover_stage": selected_hover["stage_label"],
        "candidate_flag_field": candidate_field,
    }


def build_payload(package: Dict[str, Any], records: List[Dict[str, Any]], axis_meta: List[Dict[str, Any]], seed_id: str, derived_seed: int) -> Dict[str, Any]:
    candidate_field = str(((package.get("theme_spec") or {}).get("parallel_configuration") or {}).get("candidate_flag_field") or "candidate_green_cheap")
    story_metadata = compute_story_metadata(records, candidate_field)
    return {
        "instance_id": f"{THEME_SLUG}_{seed_id}",
        "theme_package_id": package.get("theme_package_id", THEME_SLUG),
        "theme_id": THEME_SLUG,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_SLUG,
        "title": ((package.get("theme") or {}).get("title") or "Grid Mix Portfolios: Efficiency vs Outage Exposure"),
        "scenario": (((package.get("theme_spec") or {}).get("semantic_summary") or {}).get("analytical_challenge") or ""),
        "analysis_tensions": ((package.get("theme") or {}).get("analysis_tensions") or []),
        "scenario_mode": (((package.get("theme_spec") or {}).get("sampling_policy") or {}).get("scenario_modes") or ["baseline_ranking"])[0],
        "seed_id": seed_id,
        "derived_seed": derived_seed,
        "axis_meta": axis_meta,
        "default_axis_order": [axis["key"] for axis in axis_meta],
        "metric_directions": build_metric_directions(axis_meta),
        "series_models": list(MODELS),
        "series_dimension": "portfolio_model",
        "candidate_field": candidate_field,
        "story_metadata": story_metadata,
        "anchors": story_metadata,
        "payload": {"kind": "tabular", "records": records},
    }


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="parallel_02 package-driven data generator")
    ap.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    ap.add_argument("--output", type=Path, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    return ap.parse_args(list(argv))


def write_payload(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    package = load_json(args.package)
    axis_meta = parse_axis_meta(package)
    candidate_field = str(((package.get("theme_spec") or {}).get("parallel_configuration") or {}).get("candidate_flag_field") or "candidate_green_cheap")
    seed_profiles = list((((package.get("theme_spec") or {}).get("seed_strategy") or {}).get("seed_profiles") or []))
    base_seed = int(args.seed if args.seed is not None else (((package.get("theme_spec") or {}).get("seed_strategy") or {}).get("base_seed_default") or 20260321))

    out_arg = args.output
    count = max(1, int(args.count))

    if args.seed_plan:
        profiles = seed_profiles or [{"seed_id": f"seed_{i+1:02d}", "seed_offset": i * 113} for i in range(3)]
        n_out = len(profiles)
    else:
        n_out = count

    if out_arg and out_arg.suffix.lower() == ".json":
        out_dir = out_arg.parent
        force_single_name = out_arg.name if n_out == 1 and not args.seed_plan else None
    else:
        out_dir = out_arg or DEFAULT_OUT_DIR
        force_single_name = None
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.seed_plan:
        for idx, profile in enumerate(profiles):
            seed_id = str(profile.get("seed_id") or f"seed_{idx+1:02d}")
            derived_seed = base_seed + int(profile.get("seed_offset") or 0)
            label = seed_id.replace("_", "")
            fname = seed_filename(THEME_SLUG, seed_id, idx + 1)
            target = out_dir / fname
            if target.exists() and not args.overwrite:
                print(f"[skip] exists {target}", file=sys.stderr)
                continue
            rng = random.Random(derived_seed)
            records = build_records(rng, axis_meta, candidate_field)
            payload = build_payload(package, records, axis_meta, label, derived_seed)
            payload["seed_id"] = label
            write_payload(target, payload)
            print(f"[ok] wrote {target}")
        return 0

    for idx in range(count):
        derived_seed = base_seed + (args.instance_index + idx) * 31
        seed_id = f"seed_{idx+1:02d}"
        fname = force_single_name or seed_filename(THEME_SLUG, f"seed_{idx+1:02d}", idx + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            print(f"[skip] exists {target}", file=sys.stderr)
            continue
        rng = random.Random(derived_seed)
        records = build_records(rng, axis_meta, candidate_field)
        payload = build_payload(package, records, axis_meta, seed_id, derived_seed)
        payload["seed_id"] = seed_id
        write_payload(target, payload)
        print(f"[ok] wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
