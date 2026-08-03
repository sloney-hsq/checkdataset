#!/usr/bin/env python3
"""funnel_01 — package-driven funnel tabular data (stdlib only). 18 stages × payment_method cohorts.

_show 变体的随机初显（data_zoom、legend_selected、cohort_series_selected、metric 等）由
``funnel_01_html_qa_generator.build_show_config`` 写入 demo/QA JSON，与 Box/box_10 一样不由本数据脚本下发。
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

THEME_SLUG = "funnel_01"
CHART_TYPE = "funnel"
DEFAULT_SEED_COUNT = 10
PACKAGE_NAME = "zzz_funnel_01_package_re.json"

# Exact cohort labels from zzz_funnel_01_package_re.json data_constraints
PAYMENT_METHODS: List[str] = [
    "express_checkout",
    "standard_checkout",
    "installment_plan",
    "pay_on_delivery",
    "wallet_payment",
    "bank_transfer",
    "crypto_payment",
    "gift_card",
    "voucher_code",
    "loyalty_points",
]

STAGE_CODES = ("before_event_1", "in_event_1", "after_event_1")

# 18 ordered funnel stages (synthetic but stable naming)
PIPELINE_STAGES: List[str] = [
    "product_view",
    "search_refine",
    "cart_add",
    "cart_review",
    "checkout_start",
    "shipping_info",
    "payment_method_select",
    "payment_details",
    "payment_authorization",
    "payment_completed",
    "order_processing",
    "payment_verification",
    "warehouse_pick",
    "shipment_label",
    "shipment_tracking",
    "out_for_delivery",
    "delivery_confirmed",
    "shipment_confirmed",
]

SCENARIO_MODES = [
    "baseline_stage_retention",
    "bottleneck_stage",
    "cohort_specific_dropoff",
    "rate_vs_count_reinterpretation",
    "optional_event_perturbation",
]


def load_package(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def stage_code_for_order(stage_order: int) -> str:
    if stage_order <= 6:
        return STAGE_CODES[0]
    if stage_order <= 14:
        return STAGE_CODES[1]
    return STAGE_CODES[2]


def generate_cohort_curve(
    rng: random.Random,
    cohort: str,
    seed_idx: int,
) -> Tuple[List[float], List[float]]:
    """Returns (conversion_count per stage, return_rate per stage) length 18, monotonic counts."""
    # Base top-of-funnel volume by cohort
    base = rng.uniform(55_000, 125_000)
    if cohort == "express_checkout":
        base *= rng.uniform(1.05, 1.18)
    elif cohort == "standard_checkout":
        base *= rng.uniform(0.82, 0.98)

    counts: List[float] = []
    current = base
    # Retention multipliers per step (mostly 0.85-0.99), with one optional sharp drop for installment_plan
    bottleneck_at = 10 + (seed_idx % 6)  # 10-15
    for s in range(1, 19):
        if cohort == "installment_plan" and s == bottleneck_at:
            mult = rng.uniform(0.42, 0.52)
        elif cohort == "pay_on_delivery" and s == bottleneck_at + 1:
            mult = rng.uniform(0.55, 0.68)
        else:
            mult = rng.uniform(0.88, 0.995)
        current = max(50.0, current * mult)
        counts.append(current)

    # return_rate: standard lowest; express higher late
    rates: List[float] = []
    for s in range(1, 19):
        if cohort == "standard_checkout":
            r = rng.uniform(0.06, 0.15)
        elif cohort == "express_checkout":
            if s >= 15:
                r = rng.uniform(0.22, 0.32)
            elif s >= 10:
                r = rng.uniform(0.12, 0.22)
            else:
                r = rng.uniform(0.07, 0.16)
        else:
            r = rng.uniform(0.08, 0.26)
        rates.append(round(r, 4))

    # Enforce express > standard at stage 18
    if cohort == "express_checkout":
        rates[-1] = max(rates[-1], 0.26)
    if cohort == "standard_checkout":
        rates[-1] = min(rates[-1], 0.14)

    return counts, rates


def align_express_vs_standard(records: List[Dict[str, Any]]) -> None:
    """Ensure express_checkout return_rate at last stage > standard_checkout (package invariant)."""
    last_stage = PIPELINE_STAGES[-1]
    re: Optional[float] = None
    rs: Optional[float] = None
    for r in records:
        if r.get("pipeline_stage") != last_stage:
            continue
        if r.get("payment_method") == "express_checkout":
            re = float(r.get("return_rate") or 0)
        if r.get("payment_method") == "standard_checkout":
            rs = float(r.get("return_rate") or 0)
    if re is None or rs is None:
        return
    if re <= rs:
        bump = (rs - re) + 0.04
        for r in records:
            if r.get("payment_method") == "express_checkout" and r.get("pipeline_stage") == last_stage:
                r["return_rate"] = round(float(r.get("return_rate") or 0) + bump, 4)


def build_records(
    rng: random.Random,
    seed_idx: int,
    scenario_mode: str,
) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for cohort in PAYMENT_METHODS:
        counts, rates = generate_cohort_curve(rng, cohort, seed_idx)
        for i, stage in enumerate(PIPELINE_STAGES):
            so = i + 1
            records.append(
                {
                    "pipeline_stage": stage,
                    "stage_order": so,
                    "payment_method": cohort,
                    "conversion_count": round(counts[i], 2),
                    "return_rate": rates[i],
                    "stage_code": stage_code_for_order(so),
                    "stage_code_label": stage_code_for_order(so).replace("_", " "),
                }
            )
    return records


def story_metadata(seed_idx: int, rng: random.Random) -> Dict[str, Any]:
    vl = "express_checkout"
    hw = "standard_checkout"
    fl = "rush_expedited"  # narrative-only; data uses payment_method
    top3 = ["express_checkout", "standard_checkout", "installment_plan"]
    return {
        "visible_leader": vl,
        "hidden_winner": hw,
        "failure_lane": fl,
        "aggregate_top3": top3,
        "bottleneck_stage_hint": PIPELINE_STAGES[9 + (seed_idx % 5)],
        "seed_profile": f"profile_{seed_idx + 1:02d}",
    }


def build_payload(
    package: Dict[str, Any],
    seed_label: str,
    seed_idx: int,
    derived_seed: int,
) -> Dict[str, Any]:
    rng = random.Random(derived_seed)
    scenario_mode = SCENARIO_MODES[seed_idx % len(SCENARIO_MODES)]
    records = build_records(rng, seed_idx, scenario_mode)
    align_express_vs_standard(records)
    theme = package.get("theme") or {}
    title = str(theme.get("title") or "Funnel theme")
    sm = story_metadata(seed_idx, rng)
    instance_id = f"{THEME_SLUG}_{seed_label}"
    return {
        "instance_id": instance_id,
        "theme_id": THEME_SLUG,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_SLUG,
        "title": title,
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": derived_seed,
        "variation_profile": f"vf_{seed_idx + 1:02d}",
        "field_roles": {
            "group": "payment_method",
            "stage": "pipeline_stage",
            "value": "conversion_count",
            "metrics": ["conversion_count", "return_rate"],
        },
        "chart_config": {
            "metric_fields": ["conversion_count", "return_rate"],
        },
        "story_metadata": sm,
        "payload": {"kind": "tabular", "records": records},
        "records": records,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate funnel_01 tabular JSON seeds")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / PACKAGE_NAME
    package = load_package(pkg_path)

    gen_n = int(args.count) if args.count is not None else DEFAULT_SEED_COUNT
    gen_n = max(1, gen_n)
    base_seed = int(args.seed) if args.seed is not None else 101

    data_dir = root / "outputs" / "data_json"
    out_arg = Path(args.output) if args.output else None

    seeds = [base_seed + i * 17 for i in range(gen_n)]

    if args.seed_plan:
        out_dir = out_arg if out_arg and out_arg.is_dir() else (out_arg.parent if out_arg and out_arg.suffix else data_dir)
        if out_arg and out_arg.suffix.lower() == ".json":
            out_dir = out_arg.parent
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for i in range(gen_n):
            seed_label = f"seed{i + 1:02d}"
            derived = seeds[i]
            payload = build_payload(package, seed_label, i, derived)
            target = out_dir / f"{THEME_SLUG}_{seed_label}.json"
            if target.exists() and not args.overwrite:
                raise FileExistsError(f"refusing to overwrite: {target}")
            write_json(target, payload)
        print(json.dumps({"ok": gen_n, "dir": str(out_dir)}, ensure_ascii=False))
        return

    idx = int(args.instance_index)
    seed_label = f"seed{idx + 1:02d}"
    derived = seeds[idx % len(seeds)]
    payload = build_payload(package, seed_label, idx, derived)
    if out_arg:
        target = out_arg if out_arg.suffix.lower() == ".json" else out_arg / f"{THEME_SLUG}_{seed_label}.json"
    else:
        data_dir.mkdir(parents=True, exist_ok=True)
        target = data_dir / f"{THEME_SLUG}_{seed_label}.json"
    if target.exists() and not args.overwrite:
        raise FileExistsError(f"refusing to overwrite: {target}")
    write_json(target, payload)
    print(str(target))


if __name__ == "__main__":
    main()
