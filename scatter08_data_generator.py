#!/usr/bin/env python3
"""scatter_08 — conveyor threshold / missort regime scatter (stdlib only). Reads zzz_scatter_08_package_re.json."""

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
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_08_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_08"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_08"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "threshold_regime_split",
    "optional_event_perturbation",
]

LANES = [
    "single_lane",
    "dual_lane",
    "quad_lane",
    "express_lane",
    "bulk_lane",
    "mixed_lane",
]

LOW_RISK_LANES = {"single_lane", "dual_lane"}
HIGH_RISK_LANES = {"bulk_lane", "mixed_lane"}
STEEP_LANES = {"quad_lane", "express_lane", "bulk_lane", "mixed_lane"}

STAGE_LABELS = {
    "pre_threshold": "Normal Operation",
    "at_threshold": "Transition Zone",
    "post_threshold": "Jam-Prone Regime",
}

THRESHOLD_PCT = 72.0


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def pearson_r(xs: List[float], ys: List[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs) / max(1, len(xs) - 1))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys) / max(1, len(ys) - 1))
    if sx < 1e-9 or sy < 1e-9:
        return 0.0
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(1, len(xs) - 1)
    return max(-1.0, min(1.0, cov / (sx * sy)))


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def pick_lane_for_regime(rng: random.Random, regime: str) -> str:
    if regime == "pre":
        r = rng.random()
        if r < 0.34:
            return "single_lane"
        if r < 0.68:
            return "dual_lane"
        return rng.choice(["quad_lane", "express_lane", "bulk_lane", "mixed_lane"])
    if regime == "post":
        r = rng.random()
        if r < 0.28:
            return "bulk_lane"
        if r < 0.56:
            return "mixed_lane"
        rest = ["single_lane", "dual_lane", "quad_lane", "express_lane"]
        return rng.choice(rest)
    return rng.choice(LANES)


def sample_load(rng: random.Random, regime: str, scenario_mode: str) -> float:
    if regime == "pre":
        u = rng.random()
        if u < 0.55:
            return clamp(4 + rng.random() * 48, 4.0, 69.5)
        return clamp(52 + rng.random() * 18, 4.0, 69.5)
    if regime == "at":
        return clamp(70.0 + rng.random() * 2.0 + rng.gauss(0, 0.25), 70.0, 72.0)
    post_boost = 1.15 if "threshold" in scenario_mode or "perturbation" in scenario_mode else 1.0
    u = rng.random()
    if u < 0.42 * post_boost:
        return clamp(72.05 + rng.random() * 8.0, 72.05, 94.0)
    if u < 0.78:
        return clamp(80 + rng.random() * 14.0, 72.05, 94.0)
    return clamp(88 + rng.random() * 6.0, 72.05, 94.0)


def base_missort_from_load(load: float, lane: str) -> float:
    t = (load - 4.0) / 90.0
    m = 2.5 + 22.0 * (t**1.15)
    if lane in LOW_RISK_LANES:
        m -= 2.8 + 0.02 * max(0.0, load - 50.0)
    elif lane in HIGH_RISK_LANES:
        m += 1.2 + 0.03 * max(0.0, load - 55.0)
    if lane in STEEP_LANES and load > 65:
        m += 0.12 * (load - 65.0) ** 1.08
    return m


def post_threshold_jump(load: float, lane: str, rng: random.Random, scenario_mode: str) -> float:
    excess = max(0.0, load - THRESHOLD_PCT)
    k = 0.35 + 0.01 * excess
    if lane in HIGH_RISK_LANES:
        base_jump = 12.0 + rng.uniform(0, 5.5)
        if "perturbation" in scenario_mode:
            base_jump += rng.uniform(0, 2.0)
        return base_jump + k * excess * (0.9 if lane == "bulk_lane" else 1.05)
    if lane in LOW_RISK_LANES:
        return 4.0 + 0.15 * excess + rng.uniform(0, 1.8)
    return 7.5 + 0.22 * excess + rng.uniform(0, 2.5)


def assign_stage(load: float) -> str:
    if load <= 70.0:
        return "pre_threshold"
    if load <= THRESHOLD_PCT:
        return "at_threshold"
    return "post_threshold"


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
) -> List[Dict[str, Any]]:
    n_pre = int(n_target * 0.46)
    n_at = max(35, int(n_target * 0.065))
    n_post = n_target - n_pre - n_at

    seq = 0
    records: List[Dict[str, Any]] = []

    def one_point(load: float, lane: str) -> None:
        nonlocal seq
        stage = assign_stage(load)
        m = base_missort_from_load(load, lane)
        if stage == "post_threshold":
            m += post_threshold_jump(load, lane, rng, scenario_mode)
        noise = rng.gauss(0, 1.25 + 0.035 * max(0.0, load - 60.0))
        if lane in HIGH_RISK_LANES and stage == "post_threshold":
            noise += rng.gauss(0, 1.6)
        m += noise
        if stage == "post_threshold" and lane in HIGH_RISK_LANES and rng.random() < 0.11:
            m += rng.uniform(6, 14)
        m = clamp(m, 2.0, 38.0)

        complexity = int(clamp(int(round(rng.gauss(5.5, 2.2))), 1, 10))
        if lane in HIGH_RISK_LANES and stage == "post_threshold":
            complexity = int(clamp(round(complexity + rng.uniform(0.5, 2.5)), 1, 10))

        div = int(clamp(rng.gauss(4.0 + 0.08 * load, 6.5), 0, 45))
        if stage == "post_threshold" and m > 24:
            div = int(clamp(div + rng.randint(3, 15), 0, 45))
        div = int(clamp(float(div), 0, 45))

        o_share = clamp(rng.gauss(0.12, 0.07), 0.02, 0.38)
        if lane == "mixed_lane" and stage == "post_threshold":
            o_share = clamp(o_share + rng.uniform(0.04, 0.14), 0.02, 0.38)
        if lane == "bulk_lane" and stage == "post_threshold" and load > 78:
            o_share = clamp(o_share + rng.uniform(0.02, 0.1), 0.02, 0.38)

        seq += 1
        records.append(
            {
                "record_id": f"WAVE-{seq:04d}",
                "observation_unit": "sorting_wave",
                "conveyor_load_pct": round(load, 3),
                "missort_rate": round(m, 3),
                "lane_configuration": lane,
                "parcel_mix_complexity": int(complexity),
                "diverter_reset_count": div,
                "oversized_parcel_share": round(o_share, 4),
                "stage_code": stage,
                "stage_label": STAGE_LABELS[stage],
            }
        )

    for _ in range(n_pre):
        lane = pick_lane_for_regime(rng, "pre")
        load = sample_load(rng, "pre", scenario_mode)
        one_point(load, lane)

    for _ in range(n_at):
        lane = pick_lane_for_regime(rng, "at")
        load = sample_load(rng, "at", scenario_mode)
        one_point(load, lane)

    for _ in range(n_post):
        lane = pick_lane_for_regime(rng, "post")
        load = sample_load(rng, "post", scenario_mode)
        one_point(load, lane)

    rng.shuffle(records)
    return records


def repair_post_rank_constraints(records: List[Dict[str, Any]]) -> None:
    """Adjust only post_threshold missort_rate to satisfy package rank_constraints."""
    for _ in range(120):
        post = [ r for r in records if r["stage_code"] == "post_threshold"]
        by_lane: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for r in post:
            by_lane[str(r["lane_configuration"])].append(r)

        means = {
            lane: statistics.fmean(float(x["missort_rate"]) for x in rows)
            for lane, rows in by_lane.items()
            if len(rows) >= 4
        }
        if len(means) < 3:
            break

        max_m = max(means.values())
        min_m = min(means.values())
        leader = max(means, key=means.get)
        trailer = min(means, key=means.get)

        pvars: Dict[str, float] = {}
        for lane, rows in by_lane.items():
            if len(rows) >= 8:
                pvars[lane] = statistics.pvariance([float(x["missort_rate"]) for x in rows])

        mixed_ok = True
        if "mixed_lane" in pvars:
            mv = pvars["mixed_lane"]
            mo = max((pvars[l] for l in pvars if l != "mixed_lane"), default=0.0)
            if mv <= mo + 0.015:
                mixed_ok = False
                mu = statistics.fmean(float(x["missort_rate"]) for x in by_lane["mixed_lane"])
                for r in by_lane["mixed_lane"]:
                    d = float(r["missort_rate"]) - mu
                    r["missort_rate"] = round(clamp(mu + d * 1.09, 2.0, 38.0), 3)

        rank_ok = (
            leader == "bulk_lane"
            and trailer == "single_lane"
            and means["bulk_lane"] >= means.get("dual_lane", 0.0) + 0.35
            and mixed_ok
        )
        if rank_ok:
            break

        if leader != "bulk_lane" and "bulk_lane" in by_lane:
            for r in by_lane["bulk_lane"]:
                r["missort_rate"] = round(clamp(float(r["missort_rate"]) + 0.22, 2.0, 38.0), 3)

        if trailer != "single_lane" and "single_lane" in by_lane:
            for r in by_lane["single_lane"]:
                r["missort_rate"] = round(clamp(float(r["missort_rate"]) - 0.22, 2.0, 38.0), 3)

        if "dual_lane" in means and "bulk_lane" in means and means["bulk_lane"] <= means["dual_lane"]:
            for r in by_lane["bulk_lane"]:
                r["missort_rate"] = round(clamp(float(r["missort_rate"]) + 0.12, 2.0, 38.0), 3)


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_lane: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_stage: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_lane[str(r["lane_configuration"])].append(r)
        by_stage[str(r["stage_code"])].append(r)

    for lane, rows in by_lane.items():
        ys = sorted(float(x["missort_rate"]) for x in rows)
        n = len(rows)
        meds = statistics.median(ys)
        for r in rows:
            yv = float(r["missort_rate"])
            r["relative_to_lane_median"] = round(yv - meds, 4)
            rank = sum(1 for v in ys if v < yv)
            tie = sum(1 for v in ys if v == yv)
            r["missort_percentile_in_lane"] = round((rank + 0.5 * tie) / max(1, n) * 100.0, 2)

    for stage, rows in by_stage.items():
        xs = sorted(float(x["conveyor_load_pct"]) for x in rows)
        n = len(rows)
        for r in rows:
            xv = float(r["conveyor_load_pct"])
            rank = sum(1 for v in xs if v < xv)
            tie = sum(1 for v in xs if v == xv)
            r["load_percentile"] = round((rank + 0.5 * tie) / max(1, n) * 100.0, 2)


def _post_stdev(rows: List[Dict[str, Any]]) -> float:
    if len(rows) < 2:
        return 0.0
    return statistics.pstdev(float(r["missort_rate"]) for r in rows)


def validate(records: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    pre = [r for r in records if r["stage_code"] == "pre_threshold"]
    post = [r for r in records if r["stage_code"] == "post_threshold"]
    if not pre or not post:
        errs.append("missing pre or post stage points")

    pre_y = [float(r["missort_rate"]) for r in pre]
    post_y = [float(r["missort_rate"]) for r in post]
    pre_med = statistics.median(pre_y)
    post_med = statistics.median(post_y)
    if pre_med >= 14.0:
        errs.append(f"pre_threshold median missort {pre_med:.2f} must be < 14")
    if post_med <= 24.0:
        errs.append(f"post_threshold median missort {post_med:.2f} must be > 24")
    if post_med < pre_med * 1.15:
        errs.append(
            f"post median {post_med:.2f} not >= 15% above pre median {pre_med:.2f}"
        )

    hi_post = sum(1 for r in post if float(r["missort_rate"]) > 28.0)
    if hi_post / max(1, len(post)) < 0.08:
        errs.append("need >=8% post_threshold with missort_rate > 28")

    post_bm = sum(1 for r in post if r["lane_configuration"] in ("bulk_lane", "mixed_lane"))
    if post_bm / max(1, len(post)) < 0.50:
        errs.append("post_threshold bulk+mixed share < 50%")

    pre_sd = sum(1 for r in pre if r["lane_configuration"] in ("single_lane", "dual_lane"))
    if pre_sd / max(1, len(pre)) < 0.60:
        errs.append("pre_threshold single+dual share < 60%")

    post_means: Dict[str, float] = {}
    post_vars: Dict[str, float] = {}
    for lane in LANES:
        sub = [r for r in post if r["lane_configuration"] == lane]
        if len(sub) >= 8:
            post_means[lane] = statistics.fmean(float(x["missort_rate"]) for x in sub)
            post_vars[lane] = _post_stdev(sub) ** 2

    if post_means:
        leader = max(post_means, key=post_means.get)
        if leader != "bulk_lane":
            errs.append("bulk_lane must have highest mean missort in post_threshold")
        lowest = min(post_means, key=post_means.get)
        if lowest != "single_lane":
            errs.append("single_lane must have lowest mean missort in post_threshold")

    if "mixed_lane" in post_vars and post_vars:
        mv = post_vars["mixed_lane"]
        mo = max(
            (post_vars[l] for l in post_vars if l != "mixed_lane"),
            default=0.0,
        )
        if mv <= mo + 0.01:
            errs.append("mixed_lane should have highest missort variance in post_threshold")

    bm = [r for r in post if r["lane_configuration"] == "bulk_lane"]
    du = [r for r in post if r["lane_configuration"] == "dual_lane"]
    if len(bm) >= 8 and len(du) >= 8:
        if statistics.fmean(float(x["missort_rate"]) for x in bm) <= statistics.fmean(
            float(x["missort_rate"]) for x in du
        ):
            errs.append("bulk_lane post mean must exceed dual_lane post mean")

    sl = [r for r in post if r["lane_configuration"] == "single_lane"]
    bk = [r for r in post if r["lane_configuration"] == "bulk_lane"]
    if len(sl) >= 10 and len(bk) >= 10:
        sl_hi = [r for r in sl if float(r["conveyor_load_pct"]) >= 85.0]
        bk_hi = [r for r in bk if float(r["conveyor_load_pct"]) >= 85.0]
        if sl_hi and bk_hi:
            if statistics.fmean(float(x["missort_rate"]) for x in sl_hi) >= statistics.fmean(
                float(x["missort_rate"]) for x in bk_hi
            ):
                errs.append("single_lane should stay lower missort than bulk_lane at high load in post")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

    xs = [float(r["conveyor_load_pct"]) for r in records]
    ys = [float(r["missort_rate"]) for r in records]
    if pearson_r(xs, ys) < 0.35:
        errs.append("aggregate correlation too weak for visible trend")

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
    title = str(theme.get("title") or "Conveyor threshold scatter")
    scenario = str(theme.get("scenario") or "")

    pre = [r for r in records if r["stage_code"] == "pre_threshold"]
    post = [r for r in records if r["stage_code"] == "post_threshold"]
    pre_med = statistics.median(float(x["missort_rate"]) for x in pre) if pre else 0.0
    post_med = statistics.median(float(x["missort_rate"]) for x in post) if post else 0.0
    xs = [float(r["conveyor_load_pct"]) for r in records]
    ys = [float(r["missort_rate"]) for r in records]

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "threshold_breakpoint_pct": THRESHOLD_PCT,
        "pre_threshold_median_missort": round(pre_med, 3),
        "post_threshold_median_missort": round(post_med, 3),
        "visible_leader_lane": "bulk_lane",
        "hidden_robust_lane": "single_lane",
        "high_variance_lane": "mixed_lane",
        "aggregate_correlation_r": round(pearson_r(xs, ys), 4),
        **profile,
    }

    field_roles = {
        "x_field": "conveyor_load_pct",
        "y_field": "missort_rate",
        "group_by_field": "lane_configuration",
        "size_field": "parcel_mix_complexity",
        "shape_field": None,
        "tooltip_contract": (package.get("theme_spec") or {}).get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": (package.get("theme_spec") or {}).get("series_configuration") or {},
        "metric_pairs": (package.get("theme_spec") or {}).get("metric_pairs") or {},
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
            "threshold_effect",
            "heteroskedastic_variance",
            "outlier_injection",
            "subgroup_slope_variation",
        ],
        "applied_events": ["recirculation_jam_cluster"] if scenario_mode.endswith("perturbation") else [],
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "missort_rate",
        "alternative_metrics": ["diverter_reset_count"],
        "payload": data_payload,
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def parse_seed_plan_count(arg: Optional[str]) -> int:
    if not arg:
        return len(RECOMMENDED_SEEDS)
    m = re.match(r"^(\d+)$", arg.strip())
    return int(m.group(1)) if m else len(RECOMMENDED_SEEDS)


def main() -> int:
    ap = argparse.ArgumentParser(description="scatter_08 tabular data generator")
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
            for attempt in range(18):
                rng = random.Random(ds + attempt * 9973)
                n_target = 1100 + (ds % 301)
                records = build_records(rng, scenario_mode, n_target)
                repair_post_rank_constraints(records)
                compute_derived(records)
                good, errs = validate(records)
                if good:
                    payload = build_payload(package, records, ds, seed_label, args.instance_index, scenario_mode, profile)
                    write_json(out_path, payload)
                    print(f"[ok] {out_path} ({len(records)} points)")
                    ok_n += 1
                    break
                if attempt == 17:
                    print(f"[error] {seed_label} failed: {errs}", file=sys.stderr)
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
        errs: List[str] = []
        done = False
        for attempt in range(18):
            rng = random.Random(derived + attempt * 7919)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target)
            repair_post_rank_constraints(records)
            compute_derived(records)
            good, errs = validate(records)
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
            print(f"[error] failed validation: {errs}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())