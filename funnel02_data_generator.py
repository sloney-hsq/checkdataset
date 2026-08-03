#!/usr/bin/env python3
"""funnel_02 — hiring funnel by department; package-aligned fields (stdlib only)."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List

THEME_SLUG = "funnel_02"
CHART_TYPE = "funnel"
DEFAULT_SEED_COUNT = 10
PACKAGE_NAME = "zzz_funnel_02_package_re.json"

DEPARTMENTS: List[str] = [
    "engineering",
    "sales",
    "marketing",
    "operations",
    "finance",
    "support",
    "product",
    "hr",
]

PIPELINE_STAGES: List[str] = [
    "application_received",
    "resume_screen",
    "recruiter_phone_screen",
    "online_assessment",
    "hiring_manager_screen",
    "schedule_onsite",
    "onsite_round_one",
    "onsite_round_two",
    "technical_interview",
    "cross_functional_interview",
    "executive_review",
    "reference_verification",
    "background_check",
    "compensation_alignment",
    "offer_negotiation",
    "offer_approval",
    "offer_extended",
    "offer_accepted",
]

SCENARIO_MODES = [
    "baseline_stage_retention",
    "bottleneck_stage",
    "diffuse_leakage",
    "cohort_specific_dropoff",
    "optional_event_perturbation",
]


def stage_code_for_order(so: int) -> str:
    if so <= 4:
        return "pre_interview"
    if so <= 11:
        return "interview_phase"
    if so <= 13:
        return "post_interview"
    if so <= 16:
        return "offer_phase"
    return "final_phase"


def event_stage_for_order(so: int) -> tuple[str, str]:
    if so <= 6:
        return "before_criteria_change", "Before Criteria Change"
    if so <= 10:
        return "during_criteria_change", "During Criteria Change"
    return "after_criteria_change", "After Criteria Change"


def load_package(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"missing {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def generate_counts_for_dept(
    rng: random.Random,
    dept: str,
    seed_idx: int,
) -> List[float]:
    base = rng.uniform(55_000, 115_000)
    if dept == "engineering":
        base *= rng.uniform(1.05, 1.2)
    elif dept == "sales":
        base *= rng.uniform(0.92, 1.08)
    elif dept == "marketing":
        base *= rng.uniform(0.85, 1.0)

    counts: List[float] = []
    current = base
    for s in range(1, 19):
        if dept == "engineering" and s == 9:
            mult = rng.uniform(0.38, 0.52)
        elif dept == "sales" and 14 <= s <= 16:
            mult = rng.uniform(0.55, 0.72)
        elif dept == "marketing":
            mult = rng.uniform(0.72, 0.88)
        else:
            mult = rng.uniform(0.82, 0.96)
        current = max(50.0, current * mult)
        counts.append(current)
    return counts


def _stable_counts_matrix(rng: random.Random, seed_idx: int) -> Dict[str, List[float]]:
    """One draw per (dept) curve so rows for same dept/stage align."""
    out: Dict[str, List[float]] = {}
    for dept in DEPARTMENTS:
        out[dept] = generate_counts_for_dept(rng, dept, seed_idx)
    return out


def build_records_stable(rng: random.Random, seed_idx: int) -> List[Dict[str, Any]]:
    matrix = _stable_counts_matrix(rng, seed_idx)
    records: List[Dict[str, Any]] = []
    for i, stage in enumerate(PIPELINE_STAGES):
        so = i + 1
        sc = stage_code_for_order(so)
        ev, ev_lbl = event_stage_for_order(so)
        for dept in DEPARTMENTS:
            counts = matrix[dept]
            c = counts[i]
            prev = counts[i - 1] if i > 0 else c * rng.uniform(1.06, 1.22)
            rate = (c / prev) if prev > 0 else 0.85
            rate = max(0.35, min(0.95, rate))
            hire_outcome = so == 18 and rng.random() < 0.15

            records.append(
                {
                    "pipeline_stage": stage,
                    "stage_order": so,
                    "candidate_count": round(c, 2),
                    "department": dept,
                    "stage_conversion_rate": round(rate, 4),
                    "hire_outcome": hire_outcome,
                    "stage_code": sc,
                    "event_1_stage": ev,
                    "event_1_stage_label": ev_lbl,
                }
            )
    return records


def story_metadata(seed_idx: int, rng: random.Random) -> Dict[str, Any]:
    return {
        "bottleneck_engineering_stage": 9,
        "bottleneck_sales_stage": 14,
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
            "group": "department",
            "stage": "pipeline_stage",
            "value": "candidate_count",
            "metrics": ["candidate_count", "stage_conversion_rate"],
        },
        "chart_config": {
            "metric_fields": ["candidate_count", "stage_conversion_rate"],
        },
        "story_metadata": sm,
        "payload": {"kind": "tabular", "records": records},
        "records": records,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate funnel_02 tabular JSON seeds")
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
