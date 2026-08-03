#!/usr/bin/env python3
"""funnel_03 — SaaS trial funnel by cohort_group; 17 stages (stdlib only)."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List

THEME_SLUG = "funnel_03"
CHART_TYPE = "funnel"
DEFAULT_SEED_COUNT = 10
PACKAGE_NAME = "zzz_funnel_03_package_re.json"

COHORTS: List[str] = [
    "fast_converters",
    "activation_focused",
    "skipped_activation",
    "organic_slow",
    "paid_urgent",
    "referral_balanced",
    "direct_cautious",
]

PIPELINE_STAGES: List[str] = [
    "trial_signup",
    "email_verified",
    "profile_created",
    "onboarding_tour",
    "feature_activation",
    "integration_connected",
    "trial_week_2_checkin",
    "usage_milestone_a",
    "subscription_started",
    "billing_connected",
    "active_use_week_1",
    "active_use_week_2",
    "active_use_week_4",
    "active_use_week_8",
    "active_use_week_10",
    "active_use_week_11",
    "active_use_week_12",
]

SCENARIO_MODES = [
    "baseline_stage_retention",
    "bottleneck_stage",
    "cohort_specific_dropoff",
    "rate_vs_count_reinterpretation",
    "optional_event_perturbation",
]


def stage_code_triple(so: int) -> tuple[str, str]:
    if so <= 6:
        return "before_event_1", "Before Event 1"
    if so <= 11:
        return "in_event_1", "In Event 1"
    return "after_event_1", "After Event 1"


def load_package(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def generate_counts_for_cohort(rng: random.Random, cohort: str, seed_idx: int) -> List[float]:
    base = rng.uniform(45_000, 105_000)
    if cohort == "fast_converters":
        base *= rng.uniform(1.08, 1.22)
    elif cohort == "activation_focused":
        base *= rng.uniform(0.88, 1.02)
    elif cohort == "skipped_activation":
        base *= rng.uniform(0.92, 1.08)

    counts: List[float] = []
    current = base
    for s in range(1, 18):  # 17 stages: append then advance
        counts.append(current)
        mult = rng.uniform(0.84, 0.97)
        if cohort == "fast_converters" and s <= 5:
            mult = rng.uniform(0.90, 0.99)
        if cohort == "skipped_activation" and s >= 14:
            mult = rng.uniform(0.45, 0.62)
        if cohort == "activation_focused" and s >= 14:
            mult = rng.uniform(0.78, 0.92)
        current = max(50.0, current * mult)
    return counts


def build_records_stable(rng: random.Random, seed_idx: int) -> List[Dict[str, Any]]:
    matrix = {c: generate_counts_for_cohort(rng, c, seed_idx) for c in COHORTS}
    records: List[Dict[str, Any]] = []
    for i, stage in enumerate(PIPELINE_STAGES):
        so = i + 1
        code, lbl = stage_code_triple(so)
        for cohort in COHORTS:
            c = matrix[cohort][i]
            if cohort == "skipped_activation" and so >= 14:
                churn = rng.uniform(0.38, 0.62)
            elif cohort == "activation_focused" and so >= 14:
                churn = rng.uniform(0.06, 0.22)
            elif cohort == "fast_converters" and so >= 12:
                churn = rng.uniform(0.22, 0.42)
            else:
                churn = rng.uniform(0.08, 0.28)
            churn = max(0.05, min(0.65, churn))

            records.append(
                {
                    "pipeline_stage": stage,
                    "stage_order": so,
                    "conversion_count": round(c, 2),
                    "cohort_group": cohort,
                    "churn_rate": round(churn, 4),
                    "stage_code": code,
                    "stage_code_label": lbl,
                }
            )
    return records


def story_metadata(seed_idx: int, rng: random.Random) -> Dict[str, Any]:
    return {
        "late_stage_leader": "activation_focused",
        "high_churn_risk": "skipped_activation",
        "seed_profile": f"profile_{seed_idx + 1:02d}",
    }


def build_payload(package: Dict[str, Any], seed_label: str, seed_idx: int, derived_seed: int) -> Dict[str, Any]:
    rng = random.Random(derived_seed)
    scenario_mode = SCENARIO_MODES[seed_idx % len(SCENARIO_MODES)]
    records = build_records_stable(rng, seed_idx)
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
            "group": "cohort_group",
            "stage": "pipeline_stage",
            "value": "conversion_count",
            "metrics": ["conversion_count", "churn_rate"],
        },
        "chart_config": {
            "metric_fields": ["conversion_count", "churn_rate"],
        },
        "story_metadata": sm,
        "payload": {"kind": "tabular", "records": records},
        "records": records,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate funnel_03 tabular JSON seeds")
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
