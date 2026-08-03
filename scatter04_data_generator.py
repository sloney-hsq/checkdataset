#!/usr/bin/env python3
"""scatter_04 — practice vs mock score scatter (stdlib only). Reads zzz_scatter_04_package_re.json."""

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
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_04_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_04"
CHART_TYPE = "scatter"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "local_window_deviation",
    "threshold_regime_split",
    "optional_event_perturbation",
]

TUTORING_TRACKS = [
    "guided_track",
    "self_paced",
    "hybrid_basic",
    "hybrid_advanced",
    "intensive_cohort",
    "remedial_support",
]

STAGE_LABELS = {
    "before_event_1": "Before Event 1",
    "in_event_1": "During Event 1",
    "after_event_1": "After Event 1",
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def regression_slope(xs: List[float], ys: List[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx = statistics.fmean(xs)
    my = statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return 0.0 if den < 1e-12 else num / den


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


def parse_seed_plan_count(arg: Optional[str]) -> int:
    if not arg:
        return len(RECOMMENDED_SEEDS)
    m = re.match(r"^(\d+)$", arg.strip())
    return int(m.group(1)) if m else len(RECOMMENDED_SEEDS)


def is_cutoff_band(r: Dict[str, Any]) -> bool:
    h = float(r["weekly_practice_hours"])
    s = float(r["mock_exam_score"])
    return 28.0 <= h <= 38.0 and 85.0 <= s <= 92.0


def is_upper_right_guided(r: Dict[str, Any]) -> bool:
    return (
        str(r.get("tutoring_track")) == "guided_track"
        and 24.0 <= float(r["weekly_practice_hours"]) <= 42.0
        and float(r["mock_exam_score"]) >= 86.0
    )


def mock_score_from_hours(
    rng: random.Random,
    h: float,
    track: str,
    scenario_mode: str,
    event_shock: bool,
) -> float:
    """Core mapping: practice hours -> mock_exam_score (52-96)."""
    t = (h - 8.0) / 34.0
    noise = rng.gauss(0, 2.8)

    if track == "guided_track":
        base = 54.0 + 38.0 * t + 0.22 * (h - 20.0)
        base += rng.gauss(0, 1.2)
    elif track == "self_paced":
        if h <= 28.0:
            base = 53.0 + 32.0 * ((h - 8.0) / 20.0)
        else:
            flat = 53.0 + 32.0 * (20.0 / 20.0)
            base = flat + 0.12 * (h - 28.0)
        base += rng.gauss(0, 2.6)
        if h > 30.0 and scenario_mode == "optional_event_perturbation" and event_shock:
            base -= rng.uniform(1.5, 4.0)
    elif track == "hybrid_basic":
        base = 52.0 + 34.0 * t + rng.gauss(0, 3.0)
        if 28.0 <= h <= 38.0:
            base -= rng.uniform(0.0, 1.5)
    elif track == "hybrid_advanced":
        base = 55.0 + 36.0 * t + rng.gauss(0, 2.4)
    elif track == "intensive_cohort":
        base = 56.0 + 37.0 * t + rng.gauss(0, 2.2)
    else:
        base = 51.0 + 30.0 * t + rng.gauss(0, 3.2)

    base += noise
    return clamp(base, 52.0, 96.0)


def final_variance_from(
    rng: random.Random,
    h: float,
    track: str,
    mock: float,
    scenario_mode: str,
    event_shock: bool,
) -> float:
    v = 3.5 + 0.35 * max(0.0, h - 10.0) + rng.gauss(0, 1.8)
    if track in ("self_paced", "hybrid_basic") and h > 30.0:
        v += 7.0 + rng.uniform(0, 7.0)
    if track == "self_paced" and 28.0 <= h <= 38.0 and 85.0 <= mock <= 92.0:
        v += rng.uniform(2.0, 6.0)
    if track == "hybrid_basic" and 85.0 <= mock <= 92.0:
        v += rng.uniform(3.0, 8.0)
    if scenario_mode == "optional_event_perturbation" and event_shock and track in ("self_paced", "hybrid_basic"):
        v += rng.uniform(2.0, 6.0)
    return clamp(v, 2.0, 28.0)


def track_weights_for_seed(rng: random.Random, scenario_mode: str) -> Dict[str, float]:
    w = {
        "guided_track": 0.20,
        "self_paced": 0.20,
        "hybrid_basic": 0.18,
        "hybrid_advanced": 0.16,
        "intensive_cohort": 0.14,
        "remedial_support": 0.12,
    }
    if scenario_mode == "subgroup_conflict":
        w["guided_track"] += 0.05
        w["self_paced"] += 0.05
    elif scenario_mode == "local_window_deviation":
        w["self_paced"] += 0.06
        w["hybrid_basic"] += 0.04
    t = sum(w.values())
    return {k: v / t for k, v in w.items()}


def pick_track(rng: random.Random, weights: Dict[str, float], prefer: Optional[str] = None) -> str:
    if prefer and rng.random() < 0.55:
        return prefer
    r = rng.random()
    acc = 0.0
    for k in TUTORING_TRACKS:
        acc += weights.get(k, 0.0)
        if r <= acc:
            return k
    return TUTORING_TRACKS[-1]


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
    derived_seed: int,
) -> List[Dict[str, Any]]:
    weights = track_weights_for_seed(rng, scenario_mode)
    records: List[Dict[str, Any]] = []

    n_cut = max(190, int(n_target * 0.155))
    n_cut = min(n_cut, n_target - 700)

    cutoff_specs: List[Tuple[str, float, float]] = []
    # Ensure subgroup minimums inside cutoff band
    for _ in range(70):
        cutoff_specs.append(("self_paced", rng.uniform(28.0, 38.0), rng.uniform(85.0, 92.0)))
    for _ in range(45):
        cutoff_specs.append(("hybrid_basic", rng.uniform(28.0, 38.0), rng.uniform(85.0, 92.0)))
    for _ in range(85):
        cutoff_specs.append(("guided_track", rng.uniform(28.0, 38.0), rng.uniform(85.0, 92.0)))
    rest_cut = n_cut - len(cutoff_specs)
    for _ in range(max(0, rest_cut)):
        tr = pick_track(rng, weights, None)
        cutoff_specs.append((tr, rng.uniform(28.0, 38.0), rng.uniform(85.0, 92.0)))

    seq = 0
    for tr, h, _target_s in cutoff_specs:
        event_shock = scenario_mode == "optional_event_perturbation" and rng.random() < 0.4
        mock = mock_score_from_hours(rng, h, tr, scenario_mode, event_shock)
        if 85.0 <= mock <= 92.0:
            pass
        else:
            mock = clamp(rng.gauss(88.5, 1.8), 85.0, 92.0)
        fv = final_variance_from(rng, h, tr, mock, scenario_mode, event_shock)
        seq += 1
        records.append(_make_row(rng, seq, derived_seed, h, tr, mock, fv, scenario_mode, event_shock))

    remaining = n_target - len(records)
    for _ in range(remaining):
        tr = pick_track(rng, weights)
        if rng.random() < 0.12:
            h = rng.uniform(32.0, 42.0)
        elif rng.random() < 0.55:
            h = rng.uniform(8.0, 32.0)
        else:
            h = rng.uniform(8.0, 42.0)
        event_shock = scenario_mode == "optional_event_perturbation" and tr in ("self_paced", "hybrid_basic") and h > 30.0 and rng.random() < 0.35
        mock = mock_score_from_hours(rng, h, tr, scenario_mode, event_shock)
        fv = final_variance_from(rng, h, tr, mock, scenario_mode, event_shock)
        seq += 1
        records.append(_make_row(rng, seq, derived_seed, h, tr, mock, fv, scenario_mode, event_shock))

    rng.shuffle(records)
    return records


def _make_row(
    rng: random.Random,
    seq: int,
    derived_seed: int,
    h: float,
    track: str,
    mock: float,
    fv: float,
    scenario_mode: str,
    event_shock: bool,
) -> Dict[str, Any]:
    h = round(clamp(h, 8.0, 42.0), 2)
    mock = round(clamp(mock, 52.0, 96.0), 2)
    fv = round(clamp(fv, 2.0, 28.0), 2)

    att = clamp(rng.gauss(78.0, 10.0), 45.0, 98.0)
    if track == "guided_track":
        att += rng.uniform(0, 6)
    att = round(clamp(att, 45.0, 98.0), 2)

    fatigue = clamp(3.0 + 0.22 * max(0.0, h - 12.0) + rng.gauss(0, 2.0), 1.0, 15.0)
    if track == "self_paced" and h > 30.0:
        fatigue += rng.uniform(1.0, 4.0)
    fatigue = round(clamp(fatigue, 1.0, 15.0), 2)

    sleep = round(clamp(rng.gauss(4.5, 2.8), 0.0, 12.0), 2)
    backlog = round(clamp(rng.gauss(2.5, 1.8), 0.0, 8.0), 2)

    st = rng.random()
    if st < 0.38:
        stage = "before_event_1"
    elif st < 0.72:
        stage = "in_event_1"
    else:
        stage = "after_event_1"
    if scenario_mode == "optional_event_perturbation" and rng.random() < 0.25:
        stage = "in_event_1"

    rid = f"S04-{derived_seed:04d}-{seq:05d}"
    return {
        "record_id": rid,
        "weekly_practice_hours": h,
        "mock_exam_score": mock,
        "final_exam_variance": fv,
        "tutoring_track": track,
        "attendance_consistency": att,
        "fatigue_index": fatigue,
        "sleep_loss_hours": sleep,
        "assignment_backlog": backlog,
        "stage_code": stage,
        "stage_label": STAGE_LABELS[stage],
    }


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_t: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_t[r["tutoring_track"]].append(r)

    max_v = max(float(x["final_exam_variance"]) for x in records)

    for tr, rows in by_t.items():
        scores = sorted(float(x["mock_exam_score"]) for x in rows)
        fats = sorted(float(x["fatigue_index"]) for x in rows)
        med_s = statistics.median(scores)
        med_f = statistics.median(fats)
        n = len(rows)
        for r in rows:
            yv = float(r["mock_exam_score"])
            rank = sum(1 for v in scores if v < yv)
            tie = sum(1 for v in scores if v == yv)
            pct = (rank + 0.5 * tie) / max(1, n) * 100.0
            r["relative_to_track_median"] = round(yv - med_s, 3)
            r["score_percentile_in_track"] = round(pct, 2)
            r["fatigue_alert"] = round(float(r["fatigue_index"]) - med_f, 3)
            r["variance_ratio"] = round(100.0 * float(r["final_exam_variance"]) / max_v, 2)


def validate(records: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

    cutoff = [r for r in records if is_cutoff_band(r)]
    if len(cutoff) < 180:
        errs.append(f"cutoff band points {len(cutoff)} < 180")

    sp_cut = [r for r in cutoff if r["tutoring_track"] == "self_paced"]
    hb_cut = [r for r in cutoff if r["tutoring_track"] == "hybrid_basic"]
    if len(sp_cut) < 60:
        errs.append(f"self_paced in cutoff {len(sp_cut)} < 60")
    if len(hb_cut) < 40:
        errs.append(f"hybrid_basic in cutoff {len(hb_cut)} < 40")

    ur_g = [r for r in records if is_upper_right_guided(r)]
    if len(ur_g) < 80:
        errs.append(f"guided upper-right {len(ur_g)} < 80")

    g_rows = [r for r in records if r["tutoring_track"] == "guided_track"]
    if len(g_rows) >= 30:
        gx = [float(r["weekly_practice_hours"]) for r in g_rows]
        gy = [float(r["mock_exam_score"]) for r in g_rows]
        if pearson_r(gx, gy) < 0.35:
            errs.append("guided_track correlation too low")

    sp_co = [
        r
        for r in records
        if r["tutoring_track"] == "self_paced" and 28.0 <= float(r["weekly_practice_hours"]) <= 38.0 and 85.0 <= float(r["mock_exam_score"]) <= 92.0
    ]
    if len(sp_co) >= 25:
        sx = [float(r["weekly_practice_hours"]) for r in sp_co]
        sy = [float(r["mock_exam_score"]) for r in sp_co]
        if regression_slope(sx, sy) > 0.12:
            errs.append("self_paced cutoff slope not flat enough")

    all_x = [float(r["weekly_practice_hours"]) for r in records]
    all_y = [float(r["mock_exam_score"]) for r in records]
    if pearson_r(all_x, all_y) < 0.12:
        errs.append("global correlation too low")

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
    title = str(theme.get("title") or "Practice vs mock score (scatter)")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["weekly_practice_hours"]) for r in records]
    ys = [float(r["mock_exam_score"]) for r in records]
    cutoff = [r for r in records if is_cutoff_band(r)]

    by_t: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        by_t[r["tutoring_track"]].append(float(r["final_exam_variance"]))

    mean_var_cut = {}
    for tr in TUTORING_TRACKS:
        sub = [r for r in cutoff if r["tutoring_track"] == tr]
        if sub:
            mean_var_cut[tr] = round(statistics.fmean(float(x["final_exam_variance"]) for x in sub), 3)

    risky = max(mean_var_cut, key=mean_var_cut.get) if mean_var_cut else "hybrid_basic"

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "visible_leader_track": "guided_track",
        "hidden_instability_track": "self_paced",
        "fragile_high_variance_in_cutoff": risky,
        "aggregate_correlation_r": round(pearson_r(xs, ys), 4),
        "cutoff_band_point_count": len(cutoff),
        "mean_variance_by_track_in_cutoff": mean_var_cut,
        **profile,
    }

    field_roles = {
        "x_field": "weekly_practice_hours",
        "y_field": "mock_exam_score",
        "group_by_field": "tutoring_track",
        "size_field": "attendance_consistency",
        "tooltip_contract": (package.get("theme_spec") or {}).get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": (package.get("theme_spec") or {}).get("series_configuration") or {},
        "metric_pairs": (package.get("theme_spec") or {}).get("metric_pairs") or {},
    }

    instance_id = f"{THEME_SLUG}_{seed_id}_{instance_index:04d}_{derived_seed}"

    return {
        "instance_id": instance_id,
        "theme_id": THEME_SLUG,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_SLUG,
        "theme_package_id": package.get("theme_package_id") or THEME_SLUG,
        "title": title,
        "scenario": scenario,
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": derived_seed,
        "variation_profile": profile,
        "applied_mechanisms": [
            "threshold_effect",
            "local_window_deviation",
            "heteroskedastic_variance",
            "subgroup_slope_variation",
            "masking_effect",
        ],
        "applied_events": ["cutoff_saturation_event"] if scenario_mode == "optional_event_perturbation" else [],
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "mock_exam_score",
        "alternative_metrics": ["final_exam_variance", "fatigue_index"],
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


def main() -> int:
    ap = argparse.ArgumentParser(description="scatter_04 tabular data generator")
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
            for attempt in range(22):
                rng = random.Random(ds + attempt * 9973)
                n_target = 1100 + (ds % 301)
                records = build_records(rng, scenario_mode, n_target, ds)
                compute_derived(records)
                good, errs = validate(records)
                if good:
                    payload = build_payload(package, records, ds, seed_label, args.instance_index, scenario_mode, profile)
                    write_json(out_path, payload)
                    print(f"[ok] {out_path} ({len(records)} points)")
                    ok_n += 1
                    break
                if attempt == 21:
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
        done = False
        errs: List[str] = []
        for attempt in range(22):
            rng = random.Random(derived + attempt * 7919)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target, derived)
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
