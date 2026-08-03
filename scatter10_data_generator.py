#!/usr/bin/env python3
"""scatter_10 — speech-model training runs scatter (stdlib only). Reads zzz_scatter_10_package_re.json."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_10_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_10"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_10"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "metric_frontier_mismatch",
    "optional_event_perturbation",
]

ARCH_FAMILIES = [
    "transformer_v2",
    "conformer",
    "wav2vec_variant",
    "hybrid_rnn",
    "transformer_v1",
    "neural_codec",
]

DEPLOYMENT_LABELS = {
    "pre_budget_review": "Pre budget review",
    "in_budget_review": "In budget review",
    "post_budget_review": "Post budget review",
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def pearson_r(xs: List[float], ys: List[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs) / max(1, len(xs) - 1))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys) / max(1, len(ys) - 1))
    if sx < 1e-12 or sy < 1e-12:
        return 0.0
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(1, len(xs) - 1)
    return max(-1.0, min(1.0, cov / (sx * sy)))


def cost_tier_for_gpu(gpu: float) -> str:
    if gpu < 400:
        return "low"
    if gpu < 900:
        return "medium"
    if gpu < 1800:
        return "high"
    return "extreme"


def pick_deployment_phase(rng: random.Random, scenario_mode: str) -> str:
    if scenario_mode == "optional_event_perturbation":
        r = rng.random()
        if r < 0.38:
            return "in_budget_review"
        if r < 0.72:
            return "post_budget_review"
        return "pre_budget_review"
    r = rng.random()
    if r < 0.33:
        return "pre_budget_review"
    if r < 0.66:
        return "in_budget_review"
    return "post_budget_review"


def allocate_family_counts(n_target: int, rng: random.Random) -> Dict[str, int]:
    w = {
        "transformer_v2": 0.30 + rng.uniform(-0.02, 0.02),
        "conformer": 0.27 + rng.uniform(-0.02, 0.02),
        "wav2vec_variant": 0.17 + rng.uniform(-0.015, 0.015),
        "hybrid_rnn": 0.07 + rng.uniform(-0.01, 0.01),
        "transformer_v1": 0.08 + rng.uniform(-0.01, 0.01),
        "neural_codec": 0.11 + rng.uniform(-0.01, 0.01),
    }
    s = sum(w.values())
    w = {k: v / s for k, v in w.items()}
    raw = {k: int(n_target * w[k]) for k in w}
    diff = n_target - sum(raw.values())
    order = sorted(w.keys(), key=lambda x: -w[x])
    i = 0
    while diff != 0:
        k = order[i % len(order)]
        raw[k] += 1 if diff > 0 else -1
        diff += -1 if diff > 0 else 1
        i += 1
    return raw


def synth_parameter_count(rng: random.Random, gpu: float, arch: str) -> int:
    base = 55_000_000 + int(gpu * 180_000) + rng.randint(-8_000_000, 25_000_000)
    if arch == "transformer_v2":
        base += rng.randint(40_000_000, 220_000_000)
    if arch == "conformer":
        base += rng.randint(10_000_000, 90_000_000)
    if arch == "wav2vec_variant":
        base += rng.randint(5_000_000, 45_000_000)
    return int(clamp(float(base), 50_000_000, 800_000_000))


def synth_inference_latency_ms(rng: random.Random, param: int, arch: str) -> float:
    lp = math.log(max(param, 50_000_000))
    base = 12 + (lp - math.log(50_000_000)) * 28
    if arch in ("transformer_v2", "neural_codec"):
        base += rng.uniform(15, 55)
    if arch == "wav2vec_variant":
        base -= rng.uniform(8, 22)
    return round(clamp(base + rng.gauss(0, 6), 8.0, 180.0), 1)


def build_one_record(
    rng: random.Random,
    seq: int,
    arch: str,
    scenario_mode: str,
    force_ur: bool,
) -> Dict[str, Any]:
    """force_ur: upper-right story region gpu>1500, acc>0.92 for transformer_v2."""
    dep = pick_deployment_phase(rng, scenario_mode)
    event_active = scenario_mode == "optional_event_perturbation" and dep != "pre_budget_review"

    if arch == "transformer_v2":
        if force_ur:
            gpu = rng.uniform(1505.0, 2480.0)
            acc = rng.uniform(0.922, 0.958) + rng.gauss(0, 0.006)
        else:
            if rng.random() < 0.42:
                gpu = rng.uniform(55.0, 980.0)
            else:
                gpu = rng.uniform(1050.0, 2480.0)
            acc = 0.74 + 0.000055 * (gpu - 50) + rng.gauss(0, 0.022)
            if gpu > 1500:
                acc += rng.uniform(0.06, 0.12)
        acc = clamp(acc, 0.72, 0.96)
        cal = 0.035 + max(0.0, (gpu - 900) / 9500.0) * 0.55 + rng.gauss(0, 0.035)
        if gpu > 1500:
            cal += rng.uniform(0.04, 0.14)
        if event_active and dep == "in_budget_review":
            cal += rng.uniform(0.03, 0.10)
        cal = clamp(cal, 0.02, 0.25)
        drift = clamp(0.35 + (gpu / 2500.0) * 0.35 + rng.gauss(0, 0.08), 0.1, 0.9)

    elif arch == "conformer":
        gpu = rng.uniform(380.0, 1650.0)
        acc = 0.84 + 0.00002 * (gpu - 400) + rng.gauss(0, 0.018)
        acc = clamp(acc, 0.72, 0.96)
        cal = rng.uniform(0.028, 0.075)
        if rng.random() < 0.15:
            cal = rng.uniform(0.075, 0.095)
        cal = clamp(cal, 0.02, 0.25)
        drift = clamp(rng.gauss(0.42, 0.12), 0.1, 0.9)

    elif arch == "wav2vec_variant":
        gpu = rng.uniform(120.0, 2100.0)
        acc = 0.82 + 0.00004 * gpu + rng.gauss(0, 0.02)
        acc = clamp(acc, 0.72, 0.96)
        cal = rng.uniform(0.025, 0.072)
        cal = clamp(cal, 0.02, 0.25)
        drift = clamp(rng.uniform(0.1, 0.24) + rng.gauss(0, 0.03), 0.1, 0.9)

    elif arch == "hybrid_rnn":
        gpu = rng.uniform(60.0, 1400.0)
        acc = 0.76 + rng.gauss(0, 0.035)
        acc = clamp(acc, 0.72, 0.93)
        cal = rng.uniform(0.08, 0.22)
        if rng.random() < 0.35:
            cal = rng.uniform(0.18, 0.25)
        cal = clamp(cal, 0.02, 0.25)
        drift = clamp(rng.gauss(0.55, 0.14), 0.1, 0.9)

    elif arch == "transformer_v1":
        gpu = rng.uniform(90.0, 1800.0)
        acc = 0.78 + 0.000045 * gpu + rng.gauss(0, 0.025)
        acc = clamp(acc, 0.72, 0.96)
        cal = 0.05 + rng.gauss(0, 0.04)
        cal = clamp(cal, 0.02, 0.25)
        drift = clamp(0.4 + rng.gauss(0, 0.12), 0.1, 0.9)

    else:  # neural_codec
        gpu = rng.uniform(200.0, 2200.0)
        acc = 0.8 + 0.00003 * gpu + rng.gauss(0, 0.03)
        acc = clamp(acc, 0.72, 0.96)
        cal = 0.055 + rng.gauss(0, 0.045)
        cal = clamp(cal, 0.02, 0.25)
        drift = clamp(0.48 + rng.gauss(0, 0.1), 0.1, 0.9)

    param = synth_parameter_count(rng, gpu, arch)
    lat_ms = synth_inference_latency_ms(rng, param, arch)

    # latency_adjusted_quality: deployment-oriented composite
    lat_q = (
        0.38
        + 0.52 * acc
        + 0.0012 * max(0.0, 95.0 - lat_ms)
        - 1.15 * cal
        - 0.22 * drift
        + rng.gauss(0, 0.015)
    )
    if arch == "conformer":
        lat_q += 0.045
    if arch == "transformer_v2" and gpu > 1500:
        lat_q -= rng.uniform(0.04, 0.12)
    lat_q = clamp(lat_q, 0.45, 0.88)

    rec = {
        "record_id": f"RUN-{seq:04d}",
        "gpu_hours": round(gpu, 2),
        "validation_accuracy": round(acc, 4),
        "latency_adjusted_quality": round(lat_q, 4),
        "calibration_error": round(cal, 4),
        "inference_latency_ms": lat_ms,
        "architecture_family": arch,
        "parameter_count": param,
        "drift_sensitivity_score": round(drift, 4),
        "deployment_phase": dep,
        "deployment_phase_label": DEPLOYMENT_LABELS[dep],
        "cost_tier": cost_tier_for_gpu(gpu),
    }
    return rec


def build_records(rng: random.Random, scenario_mode: str, n_target: int) -> List[Dict[str, Any]]:
    counts = allocate_family_counts(n_target, rng)
    records: List[Dict[str, Any]] = []
    seq = 1

    # Upper-right transformer_v2 cluster (>=150 guardrail points)
    ur_n = max(155, int(counts["transformer_v2"] * 0.45))
    for _ in range(ur_n):
        records.append(build_one_record(rng, seq, "transformer_v2", scenario_mode, True))
        seq += 1
    counts["transformer_v2"] -= ur_n
    if counts["transformer_v2"] < 0:
        counts["transformer_v2"] = 0

    for arch, cnt in counts.items():
        for _ in range(cnt):
            records.append(build_one_record(rng, seq, arch, scenario_mode, False))
            seq += 1

    rng.shuffle(records)
    return records


def compute_derived(records: List[Dict[str, Any]]) -> None:
    n = len(records)
    cals = sorted(float(r["calibration_error"]) for r in records)
    lats = sorted(float(r["latency_adjusted_quality"]) for r in records)
    lat_max = max(lats) if lats else 1.0

    by_arch: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_arch[str(r["architecture_family"])].append(r)

    arch_median_cal: Dict[str, float] = {}
    for a, rows in by_arch.items():
        xs = sorted(float(x["calibration_error"]) for x in rows)
        arch_median_cal[a] = statistics.median(xs) if xs else 0.0

    for r in records:
        ce = float(r["calibration_error"])
        rank = sum(1 for v in cals if v < ce) + 1
        r["calibration_error_rank"] = rank
        laq = float(r["latency_adjusted_quality"])
        r["latency_quality_ratio"] = round(laq / lat_max if lat_max > 0 else 0.0, 6)
        r["accuracy_vs_latency_gap"] = round(lat_max - laq, 6)
        fam = str(r["architecture_family"])
        med = arch_median_cal.get(fam, ce)
        r["calibration_vs_format_median"] = round(ce - med, 6)

    for a, rows in by_arch.items():
        drifts = sorted(float(x["drift_sensitivity_score"]) for x in rows)
        m = len(drifts)
        for r in rows:
            dv = float(r["drift_sensitivity_score"])
            below = sum(1 for v in drifts if v < dv)
            eq = sum(1 for v in drifts if v == dv)
            pct = (below + 0.5 * eq) / max(1, m) * 100.0
            r["drift_percentile_in_family"] = round(pct, 2)


def validate(records: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    xs = [float(r["gpu_hours"]) for r in records]
    ys = [float(r["validation_accuracy"]) for r in records]
    if pearson_r(xs, ys) <= 0.02:
        errs.append("aggregate correlation too low")

    tf2_ur = [
        r
        for r in records
        if r["architecture_family"] == "transformer_v2"
        and float(r["gpu_hours"]) > 1500
        and float(r["validation_accuracy"]) > 0.92
    ]
    if len(tf2_ur) < 150:
        errs.append(f"transformer_v2 upper-right count {len(tf2_ur)} < 150")

    conf = [r for r in records if r["architecture_family"] == "conformer"]
    if conf:
        ok_c = sum(1 for r in conf if float(r["calibration_error"]) < 0.08)
        if ok_c / len(conf) < 0.80:
            errs.append("conformer calibration_error < 0.08 share below 80%")

    wv = [r for r in records if r["architecture_family"] == "wav2vec_variant"]
    if wv:
        ok_w = sum(1 for r in wv if float(r["drift_sensitivity_score"]) < 0.25)
        if ok_w / len(wv) < 0.90:
            errs.append("wav2vec_variant drift < 0.25 share below 90%")

    hr = [r for r in records if r["architecture_family"] == "hybrid_rnn"]
    if not hr or max(float(r["calibration_error"]) for r in hr) < 0.20 - 1e-6:
        errs.append("hybrid_rnn needs calibration_error outlier >= 0.20")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

    # Frontier dominance: among gpu>1500, transformer_v2 median accuracy highest
    hi = [r for r in records if float(r["gpu_hours"]) > 1500]
    med_by_f: Dict[str, float] = {}
    for fam in ARCH_FAMILIES:
        sub = [float(r["validation_accuracy"]) for r in hi if r["architecture_family"] == fam]
        if len(sub) >= 8:
            med_by_f[fam] = statistics.median(sub)
    if med_by_f:
        leader = max(med_by_f, key=med_by_f.get)
        if leader != "transformer_v2":
            errs.append("transformer_v2 must lead median validation_accuracy when gpu_hours > 1500")

    m_lat: Dict[str, float] = {}
    for fam in ARCH_FAMILIES:
        sub = [float(r["latency_adjusted_quality"]) for r in records if r["architecture_family"] == fam]
        if sub:
            m_lat[fam] = statistics.median(sub)
    if m_lat.get("conformer", 0) <= m_lat.get("transformer_v2", 1):
        errs.append("conformer must exceed transformer_v2 on median latency_adjusted_quality")

    m_cal: Dict[str, float] = {}
    for fam in ARCH_FAMILIES:
        sub = [float(r["calibration_error"]) for r in records if r["architecture_family"] == fam]
        if sub:
            m_cal[fam] = statistics.median(sub)
    if m_cal:
        safest = min(m_cal, key=m_cal.get)
        if safest != "wav2vec_variant":
            errs.append("wav2vec_variant must have lowest median calibration_error")

    return len(errs) == 0, errs


def build_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    derived_seed: int,
    seed_id: str,
    instance_index: int,
    scenario_mode: str,
    profile: Dict[str, Any],
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    title = str(theme.get("title") or "scatter_10")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["gpu_hours"]) for r in records]
    ys = [float(r["validation_accuracy"]) for r in records]
    tf2 = [float(r["validation_accuracy"]) for r in records if r["architecture_family"] == "transformer_v2"]
    conf = [float(r["latency_adjusted_quality"]) for r in records if r["architecture_family"] == "conformer"]

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "visible_leader_architecture": "transformer_v2",
        "hidden_robust_architecture": "conformer",
        "safest_calibration_family": "wav2vec_variant",
        "aggregate_correlation_r": round(pearson_r(xs, ys), 4),
        "transformer_v2_mean_validation_accuracy": round(statistics.fmean(tf2), 6) if tf2 else 0.0,
        "conformer_mean_latency_adjusted_quality": round(statistics.fmean(conf), 6) if conf else 0.0,
        "deployment_safety_calibration_threshold": 0.10,
        **profile,
    }

    ts = package.get("theme_spec") or {}
    field_roles = {
        "x_field": "gpu_hours",
        "y_field": "validation_accuracy",
        "group_by_field": "architecture_family",
        "size_field": "parameter_count",
        "tooltip_contract": ts.get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": (ts.get("series_configuration") or {}),
        "metric_pairs": ts.get("metric_pairs") or {},
    }

    _ts = package.get("theme_spec") or {}
    _sc = configuration.get("series_configuration") or {}
    data_payload: Dict[str, Any] = {
        "kind": "tabular",
        "records": records,
        "series_configuration": _sc,
        "configuration": {
            "series_configuration": _sc,
            "metric_pairs": _ts.get("metric_pairs") or {},
            "layout_candidates": _ts.get("layout_candidates") or [],
            "interaction_configuration": _ts.get("interaction_configuration") or {},
        },
    }

    instance_id = f"{THEME_SLUG}_{seed_id}_{instance_index:04d}_{derived_seed}"

    return {
        "instance_id": instance_id,
        "theme_id": THEME_SLUG,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_SLUG,
        "theme_package_id": package.get("theme_package_id") or PACKAGE_THEME_ID,
        "title": title,
        "scenario": scenario,
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": derived_seed,
        "variation_profile": profile,
        "applied_mechanisms": [
            "masking_effect",
            "subgroup_slope_variation",
            "heteroskedastic_variance",
            "threshold_effect",
            "sparse_high_risk_minority",
        ],
        "applied_events": (["budget_review_event"] if scenario_mode == "optional_event_perturbation" else []),
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "validation_accuracy",
        "alternative_metrics": ["latency_adjusted_quality", "calibration_error"],
        "payload": {"kind": "tabular", "records": records},
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def parse_seed_plan_count(arg: Optional[str]) -> int:
    if not arg:
        return len(RECOMMENDED_SEEDS)
    m = re.match(r"^(\d+)$", arg.strip())
    return int(m.group(1)) if m else len(RECOMMENDED_SEEDS)


def main() -> int:
    ap = argparse.ArgumentParser(description="scatter_10 tabular data generator")
    ap.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    ap.add_argument("--output", type=Path, default=None, help="Output file or directory")
    ap.add_argument("--seed", type=int, default=None, help="Override base seed for single run")
    ap.add_argument("--count", type=int, default=1, help="Number of instances (single mode)")
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", nargs="?", const="10", help="Emit all recommended seeds (10)")
    args = ap.parse_args()

    package_path = args.package
    if not package_path.is_file():
        print(f"[error] package not found: {package_path}", file=sys.stderr)
        return 1

    package = load_json(package_path)
    out_base = args.output or DEFAULT_OUT_DIR

    if args.seed_plan is not None:
        n_seeds = parse_seed_plan_count(args.seed_plan)
        seeds = RECOMMENDED_SEEDS[:n_seeds]
        ok_n = 0
        for i, ds in enumerate(seeds):
            seed_label = f"seed{i + 1:02d}"
            out_path = out_base if out_base.suffix.lower() == ".json" else out_base / f"{THEME_SLUG}_{seed_label}.json"
            if out_path.is_file() and not args.overwrite:
                print(f"[skip] {out_path.name} (use --overwrite)")
                continue
            scenario_mode = SCENARIO_MODES[i % len(SCENARIO_MODES)]
            profile = {
                "seed_index": i + 1,
                "recommended_seed": ds,
                "primary_mode": scenario_mode,
            }
            last_errs: List[str] = []
            for attempt in range(24):
                rng = random.Random(ds + attempt * 9973)
                n_target = 1100 + (ds % 301)
                records = build_records(rng, scenario_mode, n_target)
                compute_derived(records)
                good, errs = validate(records)
                last_errs = errs
                if good:
                    payload = build_payload(package, records, ds, seed_label, args.instance_index, scenario_mode, profile)
                    write_json(out_path, payload)
                    print(f"[ok] {out_path} ({len(records)} points)")
                    ok_n += 1
                    break
            else:
                print(f"[error] {seed_label} failed: {last_errs}", file=sys.stderr)
        print(json.dumps({"ok": ok_n, "total": len(seeds)}, ensure_ascii=False))
        return 0 if ok_n == len(seeds) else 1

    base = args.seed if args.seed is not None else RECOMMENDED_SEEDS[0]
    count = max(1, args.count)
    out_arg = args.output
    if out_arg and out_arg.suffix.lower() == ".json":
        out_dir = out_arg.parent
        force_single_name = out_arg.name if count == 1 else None
    else:
        out_dir = out_arg or DEFAULT_OUT_DIR
        force_single_name = None
    out_dir.mkdir(parents=True, exist_ok=True)

    for k in range(count):
        derived = base + k * 131
        scenario_mode = SCENARIO_MODES[k % len(SCENARIO_MODES)]
        profile = {"seed_index": k + 1, "recommended_seed": derived, "primary_mode": scenario_mode}
        fname = force_single_name or seed_filename(THEME_SLUG, f"seed_{k+1:02d}", k + 1)
        out_path = out_dir / fname
        if out_path.is_file() and not args.overwrite:
            print(f"[skip] {out_path}")
            continue
        last_errs: List[str] = []
        done = False
        for attempt in range(24):
            rng = random.Random(derived + attempt * 7919)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target)
            compute_derived(records)
            good, errs = validate(records)
            last_errs = errs
            if good:
                payload = build_payload(
                    package,
                    records,
                    derived,
                    f"seed{k + 1:02d}",
                    args.instance_index + k,
                    scenario_mode,
                    profile,
                )
                write_json(out_path, payload)
                print(f"[ok] {out_path}")
                done = True
                break
        if not done:
            print(f"[error] failed validation: {last_errs}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
