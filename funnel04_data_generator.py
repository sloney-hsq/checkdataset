#!/usr/bin/env python3
"""funnel_04 — hospital patient funnel by channel; patient_count + survival_rate (stdlib only)."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List

THEME_SLUG = "funnel_04"
CHART_TYPE = "funnel"
DEFAULT_SEED_COUNT = 10
PACKAGE_NAME = "zzz_funnel_04_package_re.json"

CHANNELS: List[str] = [
    "emergency",
    "referral",
    "self_present",
    "transfer",
    "screening_program",
]

PIPELINE_STAGES: List[str] = [
    "intake",
    "triage",
    "screening",
    "registration_complete",
    "preliminary_diagnosis",
    "detailed_diagnosis",
    "treatment_planning",
    "procedure_prep",
    "procedure_day",
    "post_procedure_monitoring",
    "stepdown_care",
    "ward_recovery",
    "rehabilitation_phase_1",
    "rehabilitation_phase_2",
    "discharge_planning",
    "outpatient_followup",
    "recovery_review",
    "recovery_complete",
]

SCENARIO_MODES = [
    "baseline_stage_retention",
    "bottleneck_stage",
    "rate_vs_count_reinterpretation",
    "downstream_value_qualification",
    "optional_event_perturbation",
]


def stage_code_triple(so: int) -> tuple[str, str]:
    if so <= 6:
        return "before_event_1", "Before Event 1"
    if so <= 12:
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


def generate_counts_for_channel(rng: random.Random, channel: str, seed_idx: int) -> List[float]:
    base = rng.uniform(48_000, 118_000)
    if channel == "emergency":
        base *= rng.uniform(1.12, 1.28)
    elif channel == "referral":
        base *= rng.uniform(0.82, 0.95)
    elif channel == "screening_program":
        base *= rng.uniform(0.88, 1.02)

    counts: List[float] = []
    current = base
    for s in range(1, 19):
        counts.append(current)
        mult = rng.uniform(0.82, 0.97)
        if s == 3:
            mult = rng.uniform(0.58, 0.72)
        if channel == "emergency" and s >= 5:
            mult *= rng.uniform(0.92, 0.99)
        current = max(50.0, current * mult)
    return counts


def survival_for_row(
    rng: random.Random,
    channel: str,
    so: int,
    stage_idx: int,
) -> float:
    base = 0.92 - stage_idx * 0.018
    if channel == "emergency":
        base -= 0.06
    if channel == "referral":
        base += 0.04
    if 4 <= so <= 7:
        base -= 0.04
    noise = rng.uniform(-0.04, 0.04)
    return max(0.45, min(0.98, base + noise))


def build_records_stable(rng: random.Random, seed_idx: int) -> List[Dict[str, Any]]:
    matrix = {ch: generate_counts_for_channel(rng, ch, seed_idx) for ch in CHANNELS}
    records: List[Dict[str, Any]] = []
    for i, stage in enumerate(PIPELINE_STAGES):
        so = i + 1
        code, lbl = stage_code_triple(so)
        for channel in CHANNELS:
            pc = matrix[channel][i]
            surv = survival_for_row(rng, channel, so, i)
            pid = f"synthetic_{channel}_{THEME_SLUG}_s{seed_idx + 1:02d}"
            records.append(
                {
                    "pipeline_stage": stage,
                    "stage_order": so,
                    "patient_count": round(pc, 2),
                    "survival_rate": round(surv, 4),
                    "channel": channel,
                    "stage_code": code,
                    "stage_code_label": lbl,
                    "patient_id": pid,
                }
            )
    return records


def story_metadata(seed_idx: int, rng: random.Random) -> Dict[str, Any]:
    return {
        "screening_stage_index": 3,
        "emergency_volume_lead": True,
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
            "group": "channel",
            "stage": "pipeline_stage",
            "value": "patient_count",
            "metrics": ["patient_count", "survival_rate"],
        },
        "chart_config": {
            "metric_fields": ["patient_count", "survival_rate"],
        },
        "story_metadata": sm,
        "payload": {"kind": "tabular", "records": records},
        "records": records,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate funnel_04 tabular JSON seeds")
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
