#!/usr/bin/env python3
"""donut_02 — two-layer donut data generator (stdlib only).

Inner ring: supplier_region (6). Outer ring: sub_category leaves (5 per region, 30 per condition).
Each record: one region × one sub × one product_condition (ambient | cold_chain_required).

Narrative: North Belt leads aggregate (ambient) volume; Delta Farms leads cold_chain_required;
center total (cold sum) is at least ~30% below ambient sum for shipment_volume.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "donut_02"
DEFAULT_SEED_COUNT = 10
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

REGIONS = [
    "North Belt",
    "Delta Farms",
    "Coastal Ring",
    "Highland Co-op",
    "Valley Fresh",
    "Summit Growers",
]
CONDITIONS = ("ambient", "cold_chain_required")
SUBS_PER_REGION = 5


def load_spec(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_dataset_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def region_slug(region: str) -> str:
    return region.lower().replace(" ", "_").replace("-", "_")


def sub_name(region: str, idx: int) -> str:
    return f"{region_slug(region)}_sub_category_{idx + 1}"


def sum_metric(
    rows: List[Dict[str, Any]],
    cond: str,
    field: str,
) -> Dict[str, float]:
    out: Dict[str, float] = {r: 0.0 for r in REGIONS}
    for row in rows:
        if str(row.get("product_condition")) != cond:
            continue
        reg = str(row.get("supplier_region") or "")
        out[reg] = out.get(reg, 0.0) + float(row.get(field) or 0)
    return out


def total_for_condition(rows: List[Dict[str, Any]], cond: str, field: str) -> float:
    return float(
        sum(float(r.get(field) or 0) for r in rows if str(r.get("product_condition")) == cond)
    )


def enforce_rank_reversal(
    rows: List[Dict[str, Any]],
    rng: random.Random,
    field: str,
    max_passes: int = 96,
) -> None:
    """Ensure North Belt leads ambient and Delta Farms leads cold_chain on `field`."""
    for _ in range(max_passes):
        amb = sum_metric(rows, "ambient", field)
        cold = sum_metric(rows, "cold_chain_required", field)
        amb_rank = sorted(REGIONS, key=lambda r: amb[r], reverse=True)
        cold_rank = sorted(REGIONS, key=lambda r: cold[r], reverse=True)
        ok_nb = amb_rank[0] == "North Belt"
        ok_df = cold_rank[0] == "Delta Farms"
        ta = total_for_condition(rows, "ambient", field)
        tc = total_for_condition(rows, "cold_chain_required", field)
        drop = (ta - tc) / ta if ta > 1e-6 else 0.0
        ok_drop = drop >= 0.30
        if ok_nb and ok_df and ok_drop:
            return
        # Boost North Belt ambient
        for r in rows:
            if str(r.get("supplier_region")) == "North Belt" and str(r.get("product_condition")) == "ambient":
                r[field] = float(r[field]) * (1.035 if not ok_nb else 1.0)
        # Boost Delta Farms cold
        for r in rows:
            if str(r.get("supplier_region")) == "Delta Farms" and str(r.get("product_condition")) == "cold_chain_required":
                r[field] = float(r[field]) * (1.04 if not ok_df else 1.0)
        # Force >=30% drop: scale all cold_chain rows down until tc/ta <= 0.70
        if not ok_drop and ta > 1e-6:
            target_ratio = 0.68 + rng.uniform(0, 0.02)  # ~30-32% drop
            factor = max(0.5, min(1.0, (ta * target_ratio) / max(tc, 1.0)))
            for r in rows:
                if str(r.get("product_condition")) == "cold_chain_required":
                    r[field] = float(r[field]) * factor
        # Re-clamp
        for r in rows:
            v = float(r[field])
            r[field] = max(5000.0, min(350000.0, round(v, 2)))


def recompute_effective(rows: List[Dict[str, Any]]) -> None:
    for r in rows:
        vol = float(r.get("shipment_volume") or 0)
        spoil = float(r.get("spoilage_rate") or 0)
        spoil = max(0.02, min(0.35, spoil))
        r["spoilage_rate"] = round(spoil, 4)
        r["effective_fresh_volume"] = round(max(4000.0, min(320000.0, vol * (1.0 - spoil))), 2)


def generate_records(rng: random.Random) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    stages = ["before_disruption", "in_disruption", "after_disruption"]

    for cond in CONDITIONS:
        # Region-level bias for this condition
        if cond == "ambient":
            bias = {
                "North Belt": 4.2,
                "Delta Farms": 1.4,
                "Coastal Ring": 1.2,
                "Highland Co-op": 0.9,
                "Valley Fresh": 0.85,
                "Summit Growers": 0.8,
            }
        else:
            bias = {
                "North Belt": 0.75,
                "Delta Farms": 4.5,
                "Coastal Ring": 1.35,
                "Highland Co-op": 1.0,
                "Valley Fresh": 0.95,
                "Summit Growers": 0.9,
            }

        for region in REGIONS:
            weights = [rng.uniform(0.15, 0.28) for _ in range(SUBS_PER_REGION)]
            ws = sum(weights)
            base = rng.uniform(120_000.0, 260_000.0) * bias.get(region, 1.0)
            for i in range(SUBS_PER_REGION):
                w = weights[i] / ws
                vol = max(5000.0, min(350000.0, base * w * rng.uniform(0.85, 1.15)))
                spoil = rng.uniform(0.06, 0.32)
                if region == "North Belt" and cond == "cold_chain_required":
                    spoil = rng.uniform(0.22, 0.35)
                if region == "Delta Farms" and cond == "cold_chain_required":
                    spoil = rng.uniform(0.04, 0.10)
                row = {
                    "supplier_region": region,
                    "sub_category": sub_name(region, i),
                    "shipment_volume": round(vol, 2),
                    "spoilage_rate": round(spoil, 4),
                    "product_condition": cond,
                    "stage_label": rng.choice(stages),
                }
                rows.append(row)

    recompute_effective(rows)
    enforce_rank_reversal(rows, rng, "shipment_volume")
    recompute_effective(rows)
    return rows


def build_payload(package: Dict[str, Any], seed_val: int, seed_idx: int) -> Dict[str, Any]:
    rng = random.Random(seed_val)
    theme = package.get("theme") or {}
    records = generate_records(rng)

    sp = (package.get("theme_spec") or {}).get("sampling_policy") or {}
    mode_choices = sp.get("scenario_modes") or ["baseline_composition"]
    mode_priors = sp.get("mode_priors") or {}
    if mode_priors:
        population = list(mode_priors.keys())
        weights = [mode_priors[m] for m in population]
        scenario_mode = rng.choices(population, weights=weights, k=1)[0]
    else:
        scenario_mode = rng.choice(mode_choices)

    ta = total_for_condition(records, "ambient", "shipment_volume")
    tc = total_for_condition(records, "cold_chain_required", "shipment_volume")
    drop_pct = round((1.0 - tc / ta) * 100, 2) if ta > 1e-6 else 0.0

    amb_rank = sorted(REGIONS, key=lambda r: sum_metric(records, "ambient", "shipment_volume")[r], reverse=True)
    cold_rank = sorted(REGIONS, key=lambda r: sum_metric(records, "cold_chain_required", "shipment_volume")[r], reverse=True)

    field_roles = {
        "category_field": "supplier_region",
        "group_by_field": "sub_category",
        "metrics": ["shipment_volume", "effective_fresh_volume"],
    }

    instance_id = f"{THEME_SLUG}_seed{seed_idx:02d}"

    return {
        "instance_id": instance_id,
        "theme_id": str(theme.get("theme_id") or THEME_SLUG),
        "title": str(theme.get("title") or THEME_SLUG),
        "chart_type": "donut",
        "chart_slug": str(package.get("theme_package_id") or THEME_SLUG),
        "scenario_mode": scenario_mode,
        "seed_id": f"seed{seed_idx:02d}",
        "derived_seed": int(seed_val),
        "variation_profile": {"seed_id": f"seed{seed_idx:02d}", "generator": THEME_SLUG},
        "applied_mechanisms": [
            x.get("mechanism_name")
            for x in ((package.get("theme_spec") or {}).get("generation_mechanisms") or [])
            if x.get("mechanism_name")
        ][:3],
        "applied_events": [],
        "field_roles": field_roles,
        "chart_config": {
            "series_configuration": {
                "category_field": "supplier_region",
                "value_field": "shipment_volume",
                "group_by_field": "product_condition",
            },
            "metric_pairs": (package.get("theme_spec") or {}).get("metric_pairs") or {},
            "metric_fields": ["shipment_volume", "effective_fresh_volume"],
        },
        "story_metadata": {
            "apparent_leader": amb_rank[0],
            "hidden_winner": cold_rank[0],
            "focus_group": "cold_chain_required",
            "metric_field": "shipment_volume",
            "metric_fields": ["shipment_volume", "effective_fresh_volume"],
            "chart_type": "donut",
            "ambient_total_shipment": round(ta, 2),
            "cold_chain_total_shipment": round(tc, 2),
            "center_total_drop_pct": drop_pct,
            "ambient_rank_leader": amb_rank[0],
            "cold_chain_rank_leader": cold_rank[0],
        },
        "payload": {"kind": "tabular", "records": records},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate donut_02 tabular JSON (two-layer donut)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--instance-index", type=int, default=1)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true", help="Generate all recommended seeds")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_donut_02_package_re.json"
    package = load_spec(pkg_path)
    data_dir = root / "outputs" / "data_json"
    out_dir = Path(args.output) if args.output else data_dir

    seeds = RECOMMENDED_SEEDS[:DEFAULT_SEED_COUNT]
    if args.seed_plan:
        targets = [(i + 1, seeds[i]) for i in range(min(len(seeds), DEFAULT_SEED_COUNT))]
    else:
        n = int(args.count or 1)
        base = int(args.seed) if args.seed is not None else seeds[0]
        targets = [(args.instance_index + i, base + i * 97) for i in range(n)]

    out_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for idx, sv in targets:
        payload = build_payload(package, sv, idx)
        fname = f"{THEME_SLUG}_seed{idx:02d}.json"
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            print(f"[skip] exists {fname}")
            continue
        write_dataset_json(target, payload)
        written += 1
        sm = payload.get("story_metadata") or {}
        print(
            f"[ok] {target.name}  "
            f"ambient_leader={sm.get('ambient_rank_leader')}  "
            f"cold_leader={sm.get('cold_chain_rank_leader')}  "
            f"drop_pct={sm.get('center_total_drop_pct')}"
        )
    print(json.dumps({"written": written, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
