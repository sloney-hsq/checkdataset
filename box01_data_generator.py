#!/usr/bin/env python3
"""
box_01 — industrial stress: 31 trading days × 28 stocks (zzz_box_01_package_re.json).

输出：``outputs/data_json/{THEME_FOLDER}_seedNN.json``（与 box_06 一致，用目录 slug 命名文件）
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload

    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_FOLDER = "box_01"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

TRADING_DAYS = [f"D{i:02d}" for i in range(1, 32)]
STOCKS = [f"IND_{i:02d}" for i in range(1, 29)]
QUINTILES = ["Q1", "Q2", "Q3", "Q4", "Q5"]

RET_LO, RET_HI = -12.5, 8.3
MAX_ATTEMPTS = 48


def load_spec(p: Path) -> Dict[str, Any]:
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def day_market_phase(day: str) -> str:
    n = int(day[1:])
    if n <= 14:
        return "pre_stress"
    if n == 15:
        return "stress_event"
    if n <= 20:
        return "post_stress_early"
    return "post_stress_late"


def percentile_sorted(s: List[float], p: float) -> float:
    if not s:
        return 0.0
    n = len(s)
    if n == 1:
        return float(s[0])
    k = (n - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, n - 1)
    return float(s[f] + (k - f) * (s[c] - s[f]))


def five_number(vals: List[float]) -> Tuple[float, float, float, float, float]:
    if not vals:
        return (0.0, 0.0, 0.0, 0.0, 0.0)
    s = sorted(vals)
    return (
        s[0],
        percentile_sorted(s, 25),
        percentile_sorted(s, 50),
        percentile_sorted(s, 75),
        s[-1],
    )


def count_upper_outliers(vals: List[float], fn: Tuple[float, float, float, float, float]) -> int:
    _, q1, _, q3, _ = fn
    iqr = q3 - q1
    if iqr <= 1e-9:
        return 0
    fence = q3 + 1.5 * iqr
    return sum(1 for v in vals if v > fence)


def select_scenario_mode(rng: random.Random, spec: Dict[str, Any]) -> str:
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    weights = [float(pol.get(m, 1.0 / len(modes))) for m in modes]
    return rng.choices(modes, weights=weights, k=1)[0]


def _assign_quintiles_by_rank(rng: random.Random, stocks: List[str], returns: Dict[str, float]) -> Dict[str, str]:
    ranked = sorted(stocks, key=lambda s: returns[s])
    n = len(ranked)
    out: Dict[str, str] = {}
    for i, s in enumerate(ranked):
        bucket = min(4, (i * 5) // max(1, n))
        out[s] = QUINTILES[bucket]
    return out


def generate_day_returns(
    rng: random.Random,
    day: str,
    mode: str,
    d15_target_median: float,
) -> Dict[str, float]:
    """Per-stock daily_return for one day."""
    phase = day_market_phase(day)
    out: Dict[str, float] = {}
    if day != "D15":
        # Non-stress days: keep tails shallow so D15 retains max lower whisker (Q1-min) and lowest median.
        mu = rng.uniform(-0.75, 0.65)
        if day in ("D16", "D17", "D18"):
            mu = rng.uniform(-0.25, 0.35)
        if phase == "post_stress_late":
            mu += 0.1
        sig = rng.uniform(0.7, 2.0)
        floor_v = -3.65
        for s in STOCKS:
            v = rng.gauss(mu, sig)
            v = max(v, floor_v)
            out[s] = round(_clamp(v, RET_LO, RET_HI), 3)
        return out

    # D15 stress: lowest median, long lower tail, many positive outliers
    raw: List[float] = []
    raw.extend([round(rng.uniform(2.2, min(8.0, RET_HI)), 3) for _ in range(8)])
    raw.extend([round(rng.uniform(-12.0, -8.5), 3) for _ in range(7)])
    raw.extend([round(rng.triangular(-6.8, -3.2, d15_target_median), 3) for _ in range(13)])
    rng.shuffle(raw)
    for i, s in enumerate(STOCKS):
        out[s] = _clamp(raw[i], RET_LO, RET_HI)
    return out


def build_records_for_matrix(
    rng: random.Random,
    returns: Dict[str, Dict[str, float]],
) -> List[Dict[str, Any]]:
    recs: List[Dict[str, Any]] = []
    for day in TRADING_DAYS:
        phase = day_market_phase(day)
        rmap = returns[day]
        quint = _assign_quintiles_by_rank(rng, list(STOCKS), rmap)
        for si, stock in enumerate(STOCKS):
            recs.append(
                {
                    "record_id": f"{day}_{stock}_{si:04d}",
                    "trading_day": day,
                    "daily_return": rmap[stock],
                    "stock_id": stock,
                    "market_phase": phase,
                    "volume_quintile": quint[stock],
                }
            )
    return recs


def validate_records(records: List[Dict[str, Any]], spec: Dict[str, Any]) -> None:
    by_day: Dict[str, List[float]] = {d: [] for d in TRADING_DAYS}
    by_day_q: Dict[str, Dict[str, List[float]]] = {d: {q: [] for q in QUINTILES} for d in TRADING_DAYS}
    for r in records:
        day = str(r["trading_day"])
        v = float(r["daily_return"])
        if v < RET_LO or v > RET_HI:
            raise ValueError(f"daily_return out of range: {v}")
        if day not in by_day:
            raise ValueError(f"bad day {day}")
        by_day[day].append(v)
        q = str(r["volume_quintile"])
        by_day_q[day][q].append(v)

    n_stocks = len(STOCKS)
    for day in TRADING_DAYS:
        if len(by_day[day]) != n_stocks:
            raise ValueError(f"day {day} count != {n_stocks}")

    medians: Dict[str, float] = {}
    lower_spans: Dict[str, float] = {}
    iqrs: Dict[str, float] = {}
    for day, vals in by_day.items():
        fn = five_number(vals)
        medians[day] = fn[2]
        lower_spans[day] = fn[1] - fn[0]
        iqrs[day] = fn[3] - fn[1]

    m15 = medians["D15"]
    if m15 >= -4.0:
        raise ValueError("D15 median must be < -4.0")

    for day in TRADING_DAYS:
        if day == "D15":
            continue
        if medians[day] <= m15:
            raise ValueError(f"D15 median not strictly lowest vs {day}")

    for day in ("D16", "D17", "D18"):
        if medians[day] <= m15:
            raise ValueError(f"{day} median must exceed D15")

    mxs = lower_spans["D15"]
    for day, sp in lower_spans.items():
        if day != "D15" and sp > mxs + 1e-6:
            raise ValueError(f"D15 lower span not max: beaten by {day}")

    pre_iqrs = [iqrs[d] for d in TRADING_DAYS if day_market_phase(d) == "pre_stress"]
    if pre_iqrs:
        med_pre_iqr = sorted(pre_iqrs)[len(pre_iqrs) // 2]
        if iqrs["D15"] <= med_pre_iqr:
            raise ValueError("D15 IQR not wider than pre-stress median IQR")

    d15_vals = by_day["D15"]
    fn15 = five_number(d15_vals)
    ou = count_upper_outliers(d15_vals, fn15)
    pos_recovery = sum(1 for v in d15_vals if v >= 2.0)
    if ou < 5 and pos_recovery < 5:
        raise ValueError(f"D15 upper outliers {ou} and pos_recovery {pos_recovery} < 5")

    low_med = []
    hi_med = []
    for q in ("Q1", "Q2"):
        low_med.extend(by_day_q["D15"][q])
    for q in ("Q4", "Q5"):
        hi_med.extend(by_day_q["D15"][q])
    if not low_med or not hi_med:
        raise ValueError("D15 quintile buckets empty")
    if percentile_sorted(sorted(low_med), 50) >= percentile_sorted(sorted(hi_med), 50):
        raise ValueError("D15 Q4-Q5 median must exceed Q1-Q2 median")

    phases = {str(r["market_phase"]) for r in records}
    for p in ("pre_stress", "stress_event", "post_stress_early", "post_stress_late"):
        if p not in phases:
            raise ValueError(f"missing phase {p}")


def generate_records_attempt(spec: Dict[str, Any], seed: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    mode = select_scenario_mode(rng, spec)
    d15_med_target = round(rng.uniform(-5.4, -4.15), 3)
    returns: Dict[str, Dict[str, float]] = {}
    for day in TRADING_DAYS:
        returns[day] = generate_day_returns(rng, day, mode, d15_med_target)
    records = build_records_for_matrix(rng, returns)
    return records, mode


def mechanisms_for_mode(mode: str, spec: Dict[str, Any]) -> List[str]:
    names = [m.get("mechanism_name", "") for m in spec["theme_spec"].get("generation_mechanisms", [])]
    names = [n for n in names if n]
    if mode == "spread_divergence":
        return [n for n in names if "spread" in n] or names[:1]
    if mode == "tail_risk_stress":
        return [n for n in names if "tail" in n or "outlier" in n] or names[:2]
    if mode == "subgroup_variability_reversal":
        return [n for n in names if "median" in n] or names[:2]
    if mode == "optional_event_perturbation":
        return [n for n in names if "outlier" in n or "median" in n] or names[-2:]
    return names[:3] or names


def applied_events_for_mode(mode: str) -> List[str]:
    if mode in ("tail_risk_stress", "optional_event_perturbation"):
        return ["variance_shock", "outlier_burst"]
    return []


def emit(
    spec: Dict[str, Any],
    records: List[Dict[str, Any]],
    scenario_mode: str,
    instance_idx: int,
    out: Path,
    overwrite: bool,
    *,
    instance_id_override: Optional[str] = None,
    seed_id_meta: Optional[str] = None,
    derived_seed: int = 101,
) -> None:
    sc = spec["theme_spec"]["series_configuration"]
    seed_label = seed_id_meta or f"seed_{instance_idx:02d}"
    sm = spec["theme_spec"].get("semantic_summary", {})
    payload: Dict[str, Any] = {
        "instance_id": instance_id_override or f"{spec['theme']['theme_id']}_{instance_idx:03d}",
        "theme_id": spec["theme"]["theme_id"],
        "title": spec["theme"].get("title", ""),
        "chart_type": spec["chart_type"],
        "chart_slug": spec["theme"]["title"].lower().replace(" ", "_").replace(",", "")[:50],
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": int(derived_seed),
        "variation_profile": {"seed_id": seed_label, "generator": THEME_FOLDER},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": "volume_quintile",
            "condition": "market_phase",
        },
        "story_metadata": {
            "default_story": sm.get("default_impression", ""),
            "hidden_structure": sm.get("hidden_structure", ""),
            "analytical_challenge": sm.get("analytical_challenge", ""),
        },
        "payload": {"kind": "tabular", "records": records},
    }
    if _LAYOUT:
        try:
            ct = str(payload.get("chart_type") or "box").lower()
            payload["layout"] = get_layout_payload("L01", ct)
        except Exception:
            pass
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and not overwrite:
        raise FileExistsError(out)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def _build_seed_batches(seed_plan: bool, count: int, base_seed: int, instance_index: int) -> List[Tuple[int, int, str]]:
    if seed_plan:
        return [(i + 1, RECOMMENDED_SEEDS[i], f"seed_{i + 1:02d}") for i in range(len(RECOMMENDED_SEEDS))]
    n = max(1, int(count))
    out: List[Tuple[int, int, str]] = []
    for i in range(n):
        ord_i = i + 1
        if n == 1:
            sv = int(base_seed)
        elif n <= len(RECOMMENDED_SEEDS):
            sv = RECOMMENDED_SEEDS[i]
        else:
            sv = int(base_seed) + i * 97
        out.append((instance_index + ord_i, sv, f"seed_{ord_i:02d}"))
    return out


def main() -> None:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="box_01 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_01_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--seed-plan", action="store_true")
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    spec = load_spec(Path(args.package))

    batches = _build_seed_batches(args.seed_plan, args.count, args.seed, args.instance_index)
    multi = len(batches) > 1

    out_dir = here / "outputs" / "data_json"
    out_arg = Path(args.output) if args.output else None
    if multi:
        if out_arg is not None:
            out_dir = out_arg if out_arg.is_dir() or not out_arg.suffix else out_arg.parent
        out_dir.mkdir(parents=True, exist_ok=True)

    for bi, (meta_idx, seed_val, seed_label) in enumerate(batches):
        ordinal = bi + 1
        if multi:
            out_path = out_dir / f"{THEME_FOLDER}_seed{ordinal:02d}.json"
        elif out_arg is not None:
            out_path = out_arg if out_arg.suffix.lower() == ".json" else out_arg / f"{THEME_FOLDER}_seed{ordinal:02d}.json"
        else:
            out_path = out_dir / f"{THEME_FOLDER}_seed{ordinal:02d}.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        records: Optional[List[Dict[str, Any]]] = None
        mode = ""
        last_err: Optional[Exception] = None
        for attempt in range(MAX_ATTEMPTS):
            try_seed = seed_val + attempt * 37
            recs, md = generate_records_attempt(spec, try_seed)
            try:
                validate_records(recs, spec)
                records, mode = recs, md
                break
            except ValueError as e:
                last_err = e
        if records is None:
            raise RuntimeError(f"failed after {MAX_ATTEMPTS}: {last_err}")

        instance_id_str = f"{THEME_FOLDER}_seed{ordinal:02d}"
        emit(
            spec,
            records,
            mode,
            meta_idx,
            out_path,
            args.overwrite,
            instance_id_override=instance_id_str,
            seed_id_meta=seed_label,
            derived_seed=seed_val,
        )
        print(f"[ok] Wrote {len(records)} records -> {out_path} (mode={mode})")


if __name__ == "__main__":
    main()
