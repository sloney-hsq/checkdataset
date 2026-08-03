#!/usr/bin/env python3
"""scatter_06 — oncology dose/response vs toxicity pocket (stdlib only). Reads zzz_scatter_06_package_re.json."""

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
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_06_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_06"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_06"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "local_failure_pocket",
    "dense_overlap_masking",
    "optional_event_perturbation",
]

PANELS_MAIN = ["MP1", "MP2", "MP3"]
PANEL_RISK = "MP4"
PANELS_LOW = ["MP5", "MP6", "MP7"]
ALL_PANELS = PANELS_MAIN + [PANEL_RISK] + PANELS_LOW

STAGE_LABELS = {
    "before_toxicity_event": "Before toxicity event",
    "in_toxicity_event": "During toxicity event",
    "after_toxicity_event": "After toxicity event",
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def sample_uniform_rect(
    rng: random.Random, xmin: float, xmax: float, ymin: float, ymax: float
) -> Tuple[float, float]:
    """Axis-aligned rectangle; independent uniform on x and y (visual '矩形簇')."""
    return rng.uniform(xmin, xmax), rng.uniform(ymin, ymax)


def sample_uniform_triangle(
    rng: random.Random,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    cx: float,
    cy: float,
) -> Tuple[float, float]:
    """Uniform barycentric sample in triangle ABC (visual '三角毒点' pocket)."""
    u = rng.random()
    v = rng.random()
    if u + v > 1.0:
        u, v = 1.0 - u, 1.0 - v
    x = ax + u * (bx - ax) + v * (cx - ax)
    y = ay + u * (by - ay) + v * (cy - ay)
    return x, y


# MP1–3: three overlapping rectangles (northeast drift keeps aggregate dose–response r > 0).
RECT_MAIN: Dict[str, Tuple[float, float, float, float]] = {
    "MP1": (15.0, 23.5, 34.0, 48.0),
    "MP2": (20.0, 29.0, 38.0, 52.0),
    "MP3": (24.0, 35.0, 42.0, 56.0),
}

# MP4 toxicity pocket: triangle inside dose 22–31 × response ~38–52 (vertices on band edges).
TOX_TRIANGLE_A = (22.0, 38.0)
TOX_TRIANGLE_B = (31.0, 38.0)
TOX_TRIANGLE_C = (26.5, 51.5)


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


def pick_stage_mp4(rng: random.Random, tox_share: float) -> str:
    r = rng.random()
    if r < tox_share:
        return "in_toxicity_event"
    if r < tox_share + 0.38:
        return "before_toxicity_event"
    return "after_toxicity_event"


def pick_stage_other(rng: random.Random) -> str:
    r = rng.random()
    if r < 0.34:
        return "before_toxicity_event"
    if r < 0.72:
        return "after_toxicity_event"
    return "in_toxicity_event"


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
) -> List[Dict[str, Any]]:
    """Generate raw records; derived fields added later."""
    n_mp4 = max(90, min(int(n_target * rng.uniform(0.085, 0.115)), int(n_target * 0.12)))
    n_low = max(100, min(int(n_target * rng.uniform(0.105, 0.145)), int(n_target * 0.15)))
    n_main = n_target - n_mp4 - n_low
    if n_main < 700:
        n_main = n_target - n_mp4 - n_low
    if n_main < 700:
        n_low = max(100, n_low - 50)
        n_main = n_target - n_mp4 - n_low

    weights_main = [0.36, 0.33, 0.31]
    tw = sum(weights_main)
    counts_main = {PANELS_MAIN[i]: max(1, int(n_main * weights_main[i] / tw)) for i in range(3)}
    diff = n_main - sum(counts_main.values())
    order = [0, 1, 2]
    rng.shuffle(order)
    i = 0
    while diff != 0 and i < 1000:
        k = PANELS_MAIN[order[i % 3]]
        counts_main[k] += 1 if diff > 0 else -1
        diff += -1 if diff > 0 else 1
        i += 1

    counts_low = {PANELS_LOW[i]: max(1, int(n_low / 3)) for i in range(3)}
    diff2 = n_low - sum(counts_low.values())
    j = 0
    while diff2 != 0 and j < 500:
        counts_low[PANELS_LOW[j % 3]] += 1 if diff2 > 0 else -1
        diff2 += -1 if diff2 > 0 else 1
        j += 1

    tox_share = 0.34 + rng.uniform(-0.04, 0.05)
    if "event" in scenario_mode:
        tox_share = clamp(tox_share + 0.04, 0.30, 0.42)
    if scenario_mode == "local_failure_pocket":
        tox_share = clamp(tox_share + 0.02, 0.32, 0.42)

    records: List[Dict[str, Any]] = []
    seq = 0

    # MP1–3: three overlapping 矩形簇 (uniform in dose×response), light jitter; not a single linear streak.
    for fp in PANELS_MAIN:
        n_c = counts_main[fp]
        rx0, rx1, ry0, ry1 = RECT_MAIN[fp]
        for _ in range(n_c):
            seq += 1
            dose, resp = sample_uniform_rect(rng, rx0, rx1, ry0, ry1)
            if scenario_mode == "baseline_relationship":
                resp += 0.08 * (dose - 15.0)
            dose = clamp(dose + rng.gauss(0, 0.35), 15.0, 35.0)
            resp = clamp(resp + rng.gauss(0, 1.15), -15.0, 78.0)
            risk = clamp(rng.uniform(0.08, 0.22), 0.08, 0.22)
            stage = pick_stage_other(rng)
            prior = int(rng.randint(0, 7) if stage != "in_toxicity_event" else rng.randint(0, 6))
            if stage == "in_toxicity_event" and rng.random() < 0.12:
                prior = rng.randint(8, 21)
            burden = clamp(math.exp(rng.gauss(7.8, 0.55)), 120.0, 8500.0)
            liver = clamp(rng.gauss(1.35, 0.35), 0.3, 2.8)
            records.append(
                {
                    "cycle_id": f"CYC-{seq:05d}",
                    "dose_intensity": round(dose, 2),
                    "tumor_response_change": round(resp, 2),
                    "neutropenia_risk": round(risk, 4),
                    "biomarker_panel": fp,
                    "baseline_tumor_burden": round(burden, 1),
                    "liver_clearance_score": round(liver, 3),
                    "prior_cycle_delay_days": prior,
                    "stage_code": stage,
                    "stage_label": STAGE_LABELS[stage],
                }
            )

    # MP4: triangular toxicity pocket in dose×response + overlap with main clouds on response axis
    ax, ay = TOX_TRIANGLE_A
    bx, by = TOX_TRIANGLE_B
    cx, cy = TOX_TRIANGLE_C
    for _ in range(n_mp4):
        seq += 1
        in_band = rng.random() < 0.82
        if in_band:
            dose, resp = sample_uniform_triangle(rng, ax, ay, bx, by, cx, cy)
            dose = clamp(dose + rng.gauss(0, 0.22), 22.0, 31.0)
            resp = clamp(resp + rng.gauss(0, 0.85), -15.0, 78.0)
            risk = clamp(rng.uniform(0.45, 0.64), 0.45, 0.64)
        else:
            dose = clamp(rng.gauss(18.0, 8.0), 8.0, 42.0)
            if 22 <= dose <= 31:
                resp = clamp(rng.uniform(38.0, 52.0), -15.0, 78.0)
                risk = clamp(rng.uniform(0.45, 0.64), 0.45, 0.64)
            else:
                resp = clamp(rng.uniform(25.0, 58.0), -15.0, 78.0)
                risk = clamp(rng.uniform(0.12, 0.42), 0.02, 0.64)
        stage = pick_stage_mp4(rng, tox_share)
        if stage == "in_toxicity_event":
            prior = rng.randint(8, 21)
            risk = clamp(risk + rng.uniform(0, 0.06), 0.45, 0.64)
            if 22 <= dose <= 31:
                risk = clamp(rng.uniform(0.52, 0.64), 0.45, 0.64)
        else:
            prior = int(rng.randint(0, 7))
        burden = clamp(math.exp(rng.gauss(7.65, 0.5)), 120.0, 8500.0)
        liver = clamp(rng.gauss(1.1, 0.42), 0.3, 2.8)
        if stage == "in_toxicity_event":
            liver = clamp(liver - rng.uniform(0.05, 0.35), 0.3, 2.8)
        records.append(
            {
                "cycle_id": f"CYC-{seq:05d}",
                "dose_intensity": round(dose, 2),
                "tumor_response_change": round(resp, 2),
                "neutropenia_risk": round(risk, 4),
                "biomarker_panel": PANEL_RISK,
                "baseline_tumor_burden": round(burden, 1),
                "liver_clearance_score": round(liver, 3),
                "prior_cycle_delay_days": prior,
                "stage_code": stage,
                "stage_label": STAGE_LABELS[stage],
            }
        )

    # MP5–7: lower dose region
    for fp in PANELS_LOW:
        n_c = counts_low[fp]
        for _ in range(n_c):
            seq += 1
            dose = clamp(rng.gauss(14.0, 3.2), 8.0, 20.0)
            resp = clamp(28.0 + 0.55 * dose + rng.gauss(0, 6.0), -15.0, 78.0)
            risk = clamp(rng.uniform(0.05, 0.35), 0.02, 0.64)
            stage = pick_stage_other(rng)
            prior = int(rng.randint(0, 7) if stage != "in_toxicity_event" else rng.randint(0, 21))
            burden = clamp(math.exp(rng.gauss(7.5, 0.6)), 120.0, 8500.0)
            liver = clamp(rng.gauss(1.4, 0.4), 0.3, 2.8)
            records.append(
                {
                    "cycle_id": f"CYC-{seq:05d}",
                    "dose_intensity": round(dose, 2),
                    "tumor_response_change": round(resp, 2),
                    "neutropenia_risk": round(risk, 4),
                    "biomarker_panel": fp,
                    "baseline_tumor_burden": round(burden, 1),
                    "liver_clearance_score": round(liver, 3),
                    "prior_cycle_delay_days": prior,
                    "stage_code": stage,
                    "stage_label": STAGE_LABELS[stage],
                }
            )

    rng.shuffle(records)
    return records


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_p: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_p[r["biomarker_panel"]].append(r)

    for rows in by_p.values():
        ys = sorted(float(x["neutropenia_risk"]) for x in rows)
        rs = sorted(float(x["tumor_response_change"]) for x in rows)
        med_resp = statistics.median(rs)
        n = len(rows)
        for r in rows:
            yv = float(r["neutropenia_risk"])
            rank = sum(1 for v in ys if v < yv)
            tie = sum(1 for v in ys if v == yv)
            pct = (rank + 0.5 * tie) / max(1, n) * 100.0
            r["risk_percentile_in_panel"] = round(pct, 2)
            r["response_vs_panel_median"] = round(float(r["tumor_response_change"]) - med_resp, 3)

    max_r = max(float(r["neutropenia_risk"]) for r in records) if records else 1.0
    for r in records:
        rr = float(r["neutropenia_risk"])
        r["risk_ratio_to_cohort_max"] = round(rr / max_r if max_r > 1e-9 else 0.0, 4)

    dmin, dmax = 22.0, 31.0
    mp4_band = [
        r
        for r in records
        if r["biomarker_panel"] == PANEL_RISK and dmin <= float(r["dose_intensity"]) <= dmax
    ]
    main_band = [
        r
        for r in records
        if r["biomarker_panel"] in PANELS_MAIN and dmin <= float(r["dose_intensity"]) <= dmax
    ]
    for r in records:
        tr = float(r["tumor_response_change"])
        di = float(r["dose_intensity"])
        nr = float(r["neutropenia_risk"])
        r["outlier_flag"] = bool(nr > 0.50 and dmin <= di <= dmax)
        r["dense_cluster_flag"] = bool(r["biomarker_panel"] in PANELS_MAIN and 35.0 <= tr <= 55.0)
        r["boundary_case_flag"] = bool(round(di) in (21, 22, 31, 32))
        r["anomaly_quadrant_flag"] = bool(di > 25.0 and nr > 0.50)


def validate(records: List[Dict[str, Any]]) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    xs = [float(r["dose_intensity"]) for r in records]
    ys = [float(r["tumor_response_change"]) for r in records]
    pr = pearson_r(xs, ys)
    if pr <= 0.02:
        errs.append("aggregate dose-response correlation too low")

    mp4 = [r for r in records if r["biomarker_panel"] == PANEL_RISK]
    mp4_share = len(mp4) / max(1, n)
    if mp4_share < 0.08 or mp4_share > 0.12:
        errs.append(f"MP4 share {mp4_share:.3f} not in [0.08,0.12]")

    for r in records:
        di = float(r["dose_intensity"])
        nr = float(r["neutropenia_risk"])
        bp = r["biomarker_panel"]
        if bp == PANEL_RISK and 22.0 <= di <= 31.0 and nr < 0.45:
            errs.append("MP4 in toxicity band must have neutropenia_risk >= 0.45")
            break
        if bp in PANELS_MAIN and 15.0 <= di <= 35.0 and (nr < 0.08 or nr > 0.22):
            errs.append("MP1-3 in mid-dose band must have neutropenia_risk in [0.08,0.22]")
            break

    mp4_band = [
        r
        for r in mp4
        if 22.0 <= float(r["dose_intensity"]) <= 31.0
    ]
    main_band = [
        r
        for r in records
        if r["biomarker_panel"] in PANELS_MAIN and 22.0 <= float(r["dose_intensity"]) <= 31.0
    ]
    if len(mp4_band) < 40 or len(main_band) < 40:
        errs.append("not enough points in shared toxicity band for comparison")
    else:
        m4 = statistics.fmean(float(x["neutropenia_risk"]) for x in mp4_band)
        m1 = statistics.fmean(float(x["neutropenia_risk"]) for x in main_band)
        if m4 <= m1 * 1.1:
            errs.append("MP4 mean risk in band should exceed main panels")

    r4 = statistics.fmean(float(x["tumor_response_change"]) for x in mp4_band)
    r1 = statistics.fmean(float(x["tumor_response_change"]) for x in main_band)
    if abs(r4 - r1) > 12.0:
        errs.append("MP4 vs main response means in band diverge too much (overlap story)")

    for r in records:
        if r["biomarker_panel"] == PANEL_RISK and r["stage_code"] == "in_toxicity_event":
            if int(r["prior_cycle_delay_days"]) <= 7:
                errs.append("MP4 in_toxicity_event requires prior_cycle_delay_days > 7")
                break

    ids = [r["cycle_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate cycle_id")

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
    title = str(theme.get("title") or "Oncology dose–response scatter")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["dose_intensity"]) for r in records]
    ys = [float(r["tumor_response_change"]) for r in records]
    pr = pearson_r(xs, ys)
    dmin, dmax = 22.0, 31.0
    mp4_band = [
        r
        for r in records
        if r["biomarker_panel"] == PANEL_RISK and dmin <= float(r["dose_intensity"]) <= dmax
    ]
    main_band = [
        r
        for r in records
        if r["biomarker_panel"] in PANELS_MAIN and dmin <= float(r["dose_intensity"]) <= dmax
    ]
    m4_risk = statistics.fmean(float(x["neutropenia_risk"]) for x in mp4_band) if mp4_band else 0.0
    m1_risk = statistics.fmean(float(x["neutropenia_risk"]) for x in main_band) if main_band else 0.0
    mp4_n = len([r for r in records if r["biomarker_panel"] == PANEL_RISK])
    tox_mp4 = sum(
        1 for r in records if r["biomarker_panel"] == PANEL_RISK and r["stage_code"] == "in_toxicity_event"
    )

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "visible_leader_panel": "MP1",
        "hidden_toxicity_panel": "MP4",
        "aggregate_correlation_r": round(pr, 4),
        "mean_neutropenia_risk_mp4_band_22_31": round(m4_risk, 4),
        "mean_neutropenia_risk_main_panels_band_22_31": round(m1_risk, 4),
        "risk_ratio_mp4_to_main_in_band": round(m4_risk / max(1e-9, m1_risk), 3) if m1_risk else 0.0,
        "mp4_count": mp4_n,
        "mp4_in_toxicity_event_count": tox_mp4,
        "sampling_geometry": "mp1_mp2_mp3_rectangular_clusters_mp4_triangle_pocket",
        "sampling_geometry_note": (
            "MP1–MP3: uniform in overlapping axis-aligned rectangles within dose 15–35; "
            "MP4 in-band: uniform in a triangle inside dose 22–31 × tumor_response_change ~38–52."
        ),
        **profile,
    }

    field_roles = {
        "x_field": "dose_intensity",
        "y_field": "tumor_response_change",
        "group_by_field": "biomarker_panel",
        "size_field": "baseline_tumor_burden",
        "tooltip_contract": (package.get("theme_spec") or {}).get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": {
            "x_axis_field": "dose_intensity",
            "y_axis_fields": ["tumor_response_change", "neutropenia_risk"],
            "group_by_field": "biomarker_panel",
            "id_field": "cycle_id",
            "size_field": "baseline_tumor_burden",
        },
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
            "masking_effect",
            "sparse_high_risk_minority",
            "threshold_effect",
            "heteroskedastic_variance",
        ],
        "applied_events": ["toxicity_event_onset"] if scenario_mode.endswith("perturbation") else [],
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "tumor_response_change",
        "alternative_metrics": ["neutropenia_risk"],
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
    ap = argparse.ArgumentParser(description="scatter_06 tabular data generator")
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
                records = build_records(rng, scenario_mode, n_target)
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
        for attempt in range(22):
            rng = random.Random(derived + attempt * 7919)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target)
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
