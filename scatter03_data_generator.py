#!/usr/bin/env python3
"""scatter_03 — kiln humidity vs cooling (stdlib only). Reads zzz_scatter_03_package_re.json."""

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
DEFAULT_PACKAGE = SCRIPT_DIR / "zzz_scatter_03_package_re.json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "data_json"

THEME_SLUG = "scatter_03"
CHART_TYPE = "scatter"
PACKAGE_THEME_ID = "scatter_03"

RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
SCENARIO_MODES = [
    "baseline_relationship",
    "subgroup_conflict",
    "local_failure_pocket",
    "optional_event_perturbation",
]

CLAY_BLENDS = [
    "silica_rich",
    "kaolin_base",
    "feldspar_mix",
    "grog_heavy",
    "ball_clay_std",
    "porcelain_lite",
]

GLAZE_LOTS = ["lot_A", "lot_B", "lot_C", "lot_D", "lot_E"]
KILN_LANES = ["lane_north", "lane_center", "lane_south"]

STAGE_LABELS = {
    "before_critical_band": "Before critical band",
    "in_critical_band": "In critical band",
    "after_critical_band": "After critical band",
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
    if sx < 1e-9 or sy < 1e-9:
        return 0.0
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / max(1, len(xs) - 1)
    return max(-1.0, min(1.0, cov / (sx * sy)))


def regression_slope(xs: List[float], ys: List[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    return 0.0 if den < 1e-9 else num / den


def critical_band_from_seed(seed: int, rng: random.Random) -> Tuple[float, float]:
    """Band width <= 12% of (52-8)=44, i.e. <= 5.28."""
    x0, x1 = 8.0, 52.0
    span = x1 - x0
    max_w = span * 0.118
    w = min(max_w, 4.6 + (seed % 7) * 0.08 + rng.uniform(0, 0.35))
    w = clamp(w, 4.2, max_w)
    center = 29.5 + (seed % 11) * 0.35 + rng.uniform(-0.8, 0.8)
    center = clamp(center, x0 + w / 2 + 1.5, x1 - w / 2 - 1.5)
    lo = center - w / 2
    hi = center + w / 2
    return round(lo, 2), round(hi, 2)


def humidity_stage(h: float, lo: float, hi: float) -> Tuple[str, str]:
    if h < lo:
        return "before_critical_band", STAGE_LABELS["before_critical_band"]
    if h < hi:
        return "in_critical_band", STAGE_LABELS["in_critical_band"]
    return "after_critical_band", STAGE_LABELS["after_critical_band"]


def blend_weights(rng: random.Random, scenario_mode: str) -> Dict[str, float]:
    raw = {
        "silica_rich": 0.175 + rng.uniform(-0.02, 0.02),
        "kaolin_base": 0.22 + rng.uniform(-0.015, 0.015),
        "feldspar_mix": 0.195 + rng.uniform(-0.01, 0.01),
        "grog_heavy": 0.175 + rng.uniform(-0.02, 0.02),
        "ball_clay_std": 0.125 + rng.uniform(-0.01, 0.01),
        "porcelain_lite": 0.11 + rng.uniform(-0.01, 0.01),
    }
    if scenario_mode == "local_failure_pocket":
        raw["silica_rich"] += 0.02
        raw["kaolin_base"] -= 0.01
    s = sum(raw.values())
    return {k: v / s for k, v in raw.items()}


def counts_from_weights(n_target: int, w: Dict[str, float]) -> Dict[str, int]:
    counts = {k: max(30, int(n_target * w[k])) for k in CLAY_BLENDS}
    diff = n_target - sum(counts.values())
    order = sorted(CLAY_BLENDS, key=lambda k: -w[k])
    i = 0
    while diff != 0 and i < 8000:
        k = order[i % len(order)]
        if diff > 0:
            counts[k] += 1
            diff -= 1
        elif counts[k] > 25:
            counts[k] -= 1
            diff += 1
        i += 1
    return counts


def sample_h_outside_band(rng: random.Random, lo: float, hi: float) -> float:
    a = lo - 8.0
    b = 52.0 - hi
    if a + b <= 1e-6:
        return rng.uniform(8.0, 52.0)
    if rng.random() < a / (a + b):
        return rng.uniform(8.0, lo)
    return rng.uniform(hi, 52.0)


def sample_h_in_band(rng: random.Random, lo: float, hi: float) -> float:
    return rng.uniform(lo, hi)


def sample_batch_size(rng: random.Random, blend: str) -> int:
    if blend == "silica_rich":
        return int(round(clamp(rng.lognormvariate(math.log(38), 0.35), 12.0, 85.0)))
    return int(round(clamp(rng.lognormvariate(math.log(44), 0.42), 12.0, 85.0)))


def build_records(
    rng: random.Random,
    scenario_mode: str,
    n_target: int,
    band_lo: float,
    band_hi: float,
) -> List[Dict[str, Any]]:
    w = blend_weights(rng, scenario_mode)
    counts = counts_from_weights(n_target, w)

    n_silica_band = int(n_target * rng.uniform(0.085, 0.115))
    n_silica_band = clamp(float(n_silica_band), 95.0, 155.0)
    n_silica_band = int(n_silica_band)

    silica_total = counts["silica_rich"]
    n_silica_band = min(n_silica_band, silica_total - 40)
    n_silica_out = max(0, silica_total - n_silica_band)

    records: List[Dict[str, Any]] = []
    seq = 0

    def add_record(
        blend: str,
        h: float,
        cooling: float,
        crack: float,
    ) -> None:
        nonlocal seq
        seq += 1
        st, st_lbl = humidity_stage(h, band_lo, band_hi)
        records.append(
            {
                "record_id": f"FIR-{seq:05d}",
                "observation_unit": "kiln_batch",
                "chamber_humidity": round(h, 2),
                "cooling_time_minutes": round(cooling, 2),
                "clay_blend": blend,
                "batch_size": sample_batch_size(rng, blend),
                "crack_rate": round(crack, 2),
                "glaze_lot": rng.choice(GLAZE_LOTS),
                "kiln_lane": rng.choice(KILN_LANES),
                "humidity_stage": st,
                "humidity_stage_label": st_lbl,
            }
        )

    # silica in critical band (countertrend + high crack)
    for _ in range(n_silica_band):
        h = sample_h_in_band(rng, band_lo, band_hi)
        mid = (band_lo + band_hi) / 2
        cooling = 92.0 + 2.85 * (h - mid) + rng.gauss(0, 3.8)
        if scenario_mode == "optional_event_perturbation" and rng.random() < 0.35:
            cooling += rng.uniform(6, 18)
        cooling = clamp(cooling, 52.0, 175.0)
        crack = rng.uniform(15.8, 24.5)
        if rng.random() < 0.12:
            crack = rng.uniform(22.0, 28.0)
        crack = clamp(crack, 15.5, 28.0)
        add_record("silica_rich", h, cooling, crack)

    # silica outside band
    for _ in range(n_silica_out):
        h = sample_h_outside_band(rng, band_lo, band_hi)
        cooling = 162.0 - 2.05 * h + rng.gauss(0, 4.2)
        cooling = clamp(cooling, 48.0, 178.0)
        crack = rng.uniform(0.6, 14.0)
        add_record("silica_rich", h, cooling, crack)

    # other blends
    for blend in CLAY_BLENDS:
        if blend == "silica_rich":
            continue
        n_b = counts[blend]
        for _ in range(n_b):
            h = rng.uniform(8.0, 52.0)
            base = 162.0 - 2.08 * h
            if blend in ("kaolin_base", "feldspar_mix"):
                base += rng.uniform(-1.5, 1.5)
            elif blend == "grog_heavy":
                base += rng.gauss(0, 0.8)
            else:
                base += rng.gauss(0, 1.9)

            cooling = base + rng.gauss(0, 4.0)
            cooling = clamp(cooling, 45.0, 180.0)

            crack = 3.0 + rng.gauss(0, 2.5)
            if band_lo <= h <= band_hi:
                crack = clamp(rng.uniform(0.5, 7.5), 0.5, 8.0)
            if blend == "grog_heavy" and h > 40.0:
                crack = clamp(rng.gauss(11.0, 7.0) * 2.0, 0.5, 28.0)
            if blend in ("kaolin_base", "feldspar_mix"):
                crack = clamp(crack, 0.5, 12.0)

            crack = clamp(crack, 0.5, 28.0)
            add_record(blend, h, cooling, crack)

    rng.shuffle(records)
    return records


def compute_derived(records: List[Dict[str, Any]]) -> None:
    by_b: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_b[r["clay_blend"]].append(r)

    med_crack: Dict[str, float] = {}
    for b, rows in by_b.items():
        med_crack[b] = statistics.median(float(x["crack_rate"]) for x in rows) if rows else 0.0

    hs_by_b: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        hs_by_b[r["clay_blend"]].append(float(r["chamber_humidity"]))

    for b, rows in by_b.items():
        hs = sorted(hs_by_b[b])
        n = len(rows)
        for r in rows:
            hv = float(r["chamber_humidity"])
            rank = sum(1 for v in hs if v < hv)
            tie = sum(1 for v in hs if v == hv)
            r["humidity_percentile_within_blend"] = round((rank + 0.5 * tie) / max(1, n) * 100.0, 2)
            r["crack_rate_vs_blend_median"] = round(float(r["crack_rate"]) - med_crack[r["clay_blend"]], 3)

    bin_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        k = f"{float(r['chamber_humidity']):.1f}"
        bin_map[k].append(r)

    for rows in bin_map.values():
        order = sorted(range(len(rows)), key=lambda i: float(rows[i]["cooling_time_minutes"]))
        for rank_pos, idx in enumerate(order):
            rows[idx]["cooling_efficiency_rank"] = rank_pos + 1


def validate(
    records: List[Dict[str, Any]],
    band_lo: float,
    band_hi: float,
) -> Tuple[bool, List[str]]:
    errs: List[str] = []
    n = len(records)
    if n < 1100 or n > 1400:
        errs.append(f"point_count {n} not in [1100,1400]")

    xs = [float(r["chamber_humidity"]) for r in records]
    ys = [float(r["cooling_time_minutes"]) for r in records]
    agg_r = pearson_r(xs, ys)
    if agg_r > -0.18:
        errs.append(f"aggregate humidity-cooling correlation {agg_r:.4f} not sufficiently negative")

    span = 52.0 - 8.0
    if (band_hi - band_lo) / span > 0.12 + 1e-6:
        errs.append(f"critical band width {(band_hi - band_lo) / span:.3f} exceeds 12% of domain")

    sil_band = [
        r
        for r in records
        if r["clay_blend"] == "silica_rich" and band_lo <= float(r["chamber_humidity"]) <= band_hi
    ]
    if len(sil_band) < 40:
        errs.append("too few silica_rich points in critical band")
    else:
        sx = [float(r["chamber_humidity"]) for r in sil_band]
        sy = [float(r["cooling_time_minutes"]) for r in sil_band]
        pr = pearson_r(sx, sy)
        if pr < 0.38:
            errs.append(f"silica_rich in-band correlation {pr:.4f} not positive enough")
        sl = regression_slope(sx, sy)
        if sl < 0.15:
            errs.append(f"silica_rich in-band slope {sl:.4f} not positive enough")

    others_band = [
        r
        for r in records
        if r["clay_blend"] != "silica_rich" and band_lo <= float(r["chamber_humidity"]) <= band_hi
    ]
    if others_band:
        oc = statistics.fmean(float(r["crack_rate"]) for r in others_band)
        if oc > 8.0:
            errs.append(f"non-silica mean crack_rate in band {oc:.2f} > 8%")

    if sil_band:
        mc = statistics.fmean(float(r["crack_rate"]) for r in sil_band)
        if mc < 15.5:
            errs.append(f"silica_rich in-band mean crack_rate {mc:.2f} < 15%")

    sil = [r for r in records if r["clay_blend"] == "silica_rich"]
    kao = [r for r in records if r["clay_blend"] == "kaolin_base"]
    if len(sil) > 30 and len(kao) > 30:
        sx = [float(r["chamber_humidity"]) for r in sil]
        sy = [float(r["cooling_time_minutes"]) for r in sil]
        kx = [float(r["chamber_humidity"]) for r in kao]
        ky = [float(r["cooling_time_minutes"]) for r in kao]
        if pearson_r(kx, ky) > -0.05:
            errs.append("kaolin_base should show negative humidity-cooling relationship")

    gh_hi = [r for r in records if r["clay_blend"] == "grog_heavy" and float(r["chamber_humidity"]) > 40.0]
    gh_lo = [r for r in records if r["clay_blend"] == "grog_heavy" and float(r["chamber_humidity"]) <= 40.0]
    if len(gh_hi) > 20 and len(gh_lo) > 20:
        std_hi = statistics.pstdev(float(r["crack_rate"]) for r in gh_hi)
        std_lo = statistics.pstdev(float(r["crack_rate"]) for r in gh_lo)
        if std_hi < std_lo * 1.35:
            errs.append("grog_heavy crack_rate variance not expanded enough above 40% humidity")

    ids = [r["record_id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("duplicate record_id")

    return len(errs) == 0, errs


def build_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    derived_seed: int,
    seed_id: str,
    instance_index: int,
    scenario_mode: str,
    profile: Dict[str, Any],
    band_lo: float,
    band_hi: float,
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    title = str(theme.get("title") or "Kiln humidity vs cooling (scatter)")
    scenario = str(theme.get("scenario") or "")

    xs = [float(r["chamber_humidity"]) for r in records]
    ys = [float(r["cooling_time_minutes"]) for r in records]

    sil_band = [
        r
        for r in records
        if r["clay_blend"] == "silica_rich" and band_lo <= float(r["chamber_humidity"]) <= band_hi
    ]
    sil_cr = statistics.fmean(float(r["crack_rate"]) for r in sil_band) if sil_band else 0.0

    story_metadata: Dict[str, Any] = {
        "scenario_mode": scenario_mode,
        "aggregate_humidity_cooling_r": round(pearson_r(xs, ys), 4),
        "critical_band_humidity": [band_lo, band_hi],
        "silica_rich_in_band_mean_crack_rate": round(sil_cr, 3),
        "visible_robust_blend": "kaolin_base",
        "fragile_blend": "silica_rich",
        **profile,
    }

    field_roles = {
        "x_field": "chamber_humidity",
        "y_field": "cooling_time_minutes",
        "group_by_field": "clay_blend",
        "size_field": "batch_size",
        "tooltip_contract": (package.get("theme_spec") or {}).get("tooltip_contract") or {},
    }

    configuration = {
        "series_configuration": {
            "x_axis_field": "chamber_humidity",
            "y_axis_fields": ["cooling_time_minutes", "crack_rate"],
            "group_by_field": "clay_blend",
            "id_field": "record_id",
            "size_field": "batch_size",
        },
        "metric_pairs": (package.get("theme_spec") or {}).get("metric_pairs") or {},
        "critical_band_humidity": [band_lo, band_hi],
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
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": derived_seed,
        "variation_profile": profile,
        "applied_mechanisms": [
            "threshold_effect",
            "local_window_deviation",
            "heteroskedastic_variance",
            "masking_effect",
        ],
        "applied_events": (
            ["thermal_sticking_regime"] if scenario_mode in ("local_failure_pocket", "optional_event_perturbation") else []
        ),
        "field_roles": field_roles,
        "story_metadata": story_metadata,
        "configuration": configuration,
        "default_metric": "cooling_time_minutes",
        "alternative_metrics": ["crack_rate"],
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
    ap = argparse.ArgumentParser(description="scatter_03 tabular data generator")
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
                band_lo, band_hi = critical_band_from_seed(ds + attempt * 31, rng)
                n_target = 1100 + (ds % 301)
                records = build_records(rng, scenario_mode, n_target, band_lo, band_hi)
                compute_derived(records)
                good, errs = validate(records, band_lo, band_hi)
                if good:
                    payload = build_payload(
                        package,
                        records,
                        ds,
                        seed_label,
                        args.instance_index,
                        scenario_mode,
                        profile,
                        band_lo,
                        band_hi,
                    )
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
            band_lo, band_hi = critical_band_from_seed(derived + attempt, rng)
            n_target = 1100 + (derived % 301)
            records = build_records(rng, scenario_mode, n_target, band_lo, band_hi)
            compute_derived(records)
            good, errs = validate(records, band_lo, band_hi)
            if good:
                payload = build_payload(
                    package,
                    records,
                    derived,
                    f"seed{k + 1:02d}",
                    args.instance_index + k,
                    scenario_mode,
                    profile,
                    band_lo,
                    band_hi,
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
