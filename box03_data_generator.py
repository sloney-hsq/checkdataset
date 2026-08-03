#!/usr/bin/env python3
"""
box_03 — route_id × daily_rate × route_cluster (zzz_box_03_package_re.json).

输出：``outputs/data_json/{theme_id}_seedNN.json``
HTML/QA：``box03_html_qa_generator.py`` + ``box03_template.html`` → ``outputs/dataset/``
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload

    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_ID = "box_03"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

ROUTES = [f"R{i:02d}" for i in range(1, 29)]
CLUSTER_MAP = {
    "north_atlantic": ROUTES[0:7],
    "pacific_east": ROUTES[7:14],
    "mediterranean": ROUTES[14:21],
    "asian_corridor": ROUTES[21:28],
}
ROUTE_CLUSTER: Dict[str, str] = {}
for c, rs in CLUSTER_MAP.items():
    for r in rs:
        ROUTE_CLUSTER[r] = c

RATE_MIN, RATE_MAX = 380.0, 680.0
RR_MIN, RR_MAX = 5.0, 95.0
TOTAL_DAYS = 14
OBS_PER_ROUTE = 65

MAX_ATTEMPTS = 48


def load_spec(p: Path) -> Dict[str, Any]:
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _pct(vals: Sequence[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    if n == 1:
        return float(s[0])
    k = (n - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, n - 1)
    return float(s[f] + (k - f) * (s[c] - s[f]))


def _median(vals: Sequence[float]) -> float:
    return float(statistics.median(vals)) if vals else 0.0


def _iqr(vals: Sequence[float]) -> float:
    return _pct(vals, 75) - _pct(vals, 25)


def select_scenario_mode(rng: random.Random, spec: Dict[str, Any]) -> str:
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    weights = [float(pol.get(m, 1.0 / len(modes))) for m in modes]
    return rng.choices(modes, weights=weights, k=1)[0]


def _sample_route_rates(rng: random.Random, mode: str, route: str) -> List[float]:
    n = OBS_PER_ROUTE
    trio = 479.0

    if route in ("R03", "R07"):
        vals = [_clamp(rng.gauss(trio, 4.0), RATE_MIN, RATE_MAX) for _ in range(n)]
    elif route == "R05":
        vals = [_clamp(rng.gauss(546.0, 12.0), RATE_MIN, RATE_MAX) for _ in range(n)]
    elif route == "R14":
        vals = [_clamp(rng.gauss(trio, 7.0), RATE_MIN, RATE_MAX) for _ in range(n - 45)]
        vals += [_clamp(rng.gauss(trio, 60.0), RATE_MIN, RATE_MAX) for _ in range(45)]
        rng.shuffle(vals)
    elif route == "R19":
        vals = [_clamp(rng.gauss(trio, 7.5), RATE_MIN, RATE_MAX) for _ in range(n - 34)]
        vals += [_clamp(rng.gauss(trio, 52.0), RATE_MIN, RATE_MAX) for _ in range(34)]
        rng.shuffle(vals)
    elif route == "R23":
        vals = [_clamp(rng.gauss(trio, 7.5), RATE_MIN, RATE_MAX) for _ in range(n - 36)]
        vals += [_clamp(rng.gauss(trio, 54.0), RATE_MIN, RATE_MAX) for _ in range(36)]
        rng.shuffle(vals)
    else:
        vals = [_clamp(rng.gauss(491.0, 18.0), RATE_MIN, RATE_MAX) for _ in range(n)]

    if route == "R19":
        srt = sorted(vals)
        q1, q3 = _pct(srt, 25), _pct(srt, 75)
        iq = max(q3 - q1, 15.0)
        pairs = 22 if mode != "optional_event_perturbation" else 26
        for _ in range(pairs):
            vals.append(_clamp(q3 + rng.uniform(3.0 * iq, 5.2 * iq), RATE_MIN, RATE_MAX))
            vals.append(_clamp(q1 - rng.uniform(3.0 * iq, 5.2 * iq), RATE_MIN, RATE_MAX))
        rng.shuffle(vals)

    return [round(v, 2) for v in vals]


def _records_from_rates(
    rng: random.Random,
    route_rates: Dict[str, List[float]],
    mode: str,
) -> List[Dict[str, Any]]:
    dates = [(datetime(2023, 10, 1) + timedelta(days=d)).strftime("%Y-%m-%d") for d in range(TOTAL_DAYS)]
    records: List[Dict[str, Any]] = []
    ctr: Dict[str, int] = defaultdict(int)
    for rid in ROUTES:
        cl = ROUTE_CLUSTER[rid]
        for val in route_rates[rid]:
            d = dates[ctr[rid] % TOTAL_DAYS]
            ctr[rid] += 1
            hi = rid in ("R14", "R19", "R23", "R05")
            rr = rng.uniform(RR_MIN + (10 if hi else 0), RR_MAX - 1)
            rr = round(_clamp(rr, RR_MIN, RR_MAX), 2)
            records.append(
                {
                    "record_id": f"{rid}_{ctr[rid]:05d}",
                    "route_id": rid,
                    "daily_rate": val,
                    "route_cluster": cl,
                    "observation_date": d,
                    "rate_range": rr,
                    "outlier_flag": False,
                }
            )
    by_route: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        by_route[str(r["route_id"])].append(float(r["daily_rate"]))
    bounds: Dict[str, Tuple[float, float]] = {}
    for rid in ROUTES:
        vals = by_route[rid]
        q1, q3 = _pct(vals, 25), _pct(vals, 75)
        iq = max(q3 - q1, 1e-6)
        bounds[rid] = (q1 - 1.5 * iq, q3 + 1.5 * iq)
    for r in records:
        rid = str(r["route_id"])
        lo, hi = bounds[rid]
        v = float(r["daily_rate"])
        r["outlier_flag"] = bool(v < lo or v > hi)
    if mode == "optional_event_perturbation":
        for r in records:
            if r["route_id"] == "R19" and r["observation_date"] >= dates[TOTAL_DAYS - 3] and rng.random() < 0.32:
                vals = by_route["R19"]
                q1, q3 = _pct(vals, 25), _pct(vals, 75)
                iq = max(q3 - q1, 1e-6)
                r["daily_rate"] = round(_clamp(float(r["daily_rate"]) + rng.uniform(2.0 * iq, 3.5 * iq), RATE_MIN, RATE_MAX), 2)
        by_route = defaultdict(list)
        for r in records:
            by_route[str(r["route_id"])].append(float(r["daily_rate"]))
        for rid in ROUTES:
            vals = by_route[rid]
            q1, q3 = _pct(vals, 25), _pct(vals, 75)
            iq = max(q3 - q1, 1e-6)
            bounds[rid] = (q1 - 1.5 * iq, q3 + 1.5 * iq)
        for r in records:
            rid = str(r["route_id"])
            lo, hi = bounds[rid]
            v = float(r["daily_rate"])
            r["outlier_flag"] = bool(v < lo or v > hi)
    return records


def _flag_ok(records: List[Dict[str, Any]]) -> None:
    by_route: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        by_route[str(r["route_id"])].append(float(r["daily_rate"]))
    for rid in ROUTES:
        vals = by_route[rid]
        q1, q3 = _pct(vals, 25), _pct(vals, 75)
        iq = max(q3 - q1, 1e-6)
        lo, hi = q1 - 1.5 * iq, q3 + 1.5 * iq
        for r in records:
            if str(r["route_id"]) != rid:
                continue
            v = float(r["daily_rate"])
            if bool(r["outlier_flag"]) != (v < lo or v > hi):
                raise ValueError("outlier_flag")


def validate(records: List[Dict[str, Any]]) -> None:
    by_route: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        by_route[str(r["route_id"])].append(float(r["daily_rate"]))
    for rid in ROUTES:
        if len(by_route[rid]) < 60:
            raise ValueError("count/route")
    for r in records:
        dr = float(r["daily_rate"])
        if not (RATE_MIN <= dr <= RATE_MAX):
            raise ValueError("daily_rate")
        rr = float(r["rate_range"])
        if not (RR_MIN <= rr <= RR_MAX):
            raise ValueError("rate_range")
    _flag_ok(records)

    m03, m14, m19 = _median(by_route["R03"]), _median(by_route["R14"]), _median(by_route["R19"])
    if max(m03, m14, m19) - min(m03, m14, m19) > 10.0:
        raise ValueError("median_trio")

    stab = max(_iqr(by_route["R03"]), _iqr(by_route["R07"]))
    if stab < 1e-6:
        raise ValueError("stab_iqr")
    for rv in ("R14", "R19", "R23"):
        if _iqr(by_route[rv]) < 3.0 * stab - 0.25:
            raise ValueError(f"iqr_{rv}")

    ext_all = 0
    for rid in ROUTES:
        vals = by_route[rid]
        q1, q3 = _pct(vals, 25), _pct(vals, 75)
        iq = max(q3 - q1, 1e-6)
        lo_x, hi_x = q1 - 3.0 * iq, q3 + 3.0 * iq
        for v in vals:
            if v < lo_x or v > hi_x:
                ext_all += 1
    if ext_all == 0:
        raise ValueError("extremes")

    m5 = _median(by_route["R05"])
    others = [_median(by_route[r]) for r in ROUTES if r != "R05"]
    mo = float(statistics.median(others)) if others else m5
    if m5 < mo + 35.0:
        raise ValueError("r05_shift")


def generate_records_attempt(spec: Dict[str, Any], seed: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    mode = select_scenario_mode(rng, spec)
    rr: Dict[str, List[float]] = {rid: _sample_route_rates(rng, mode, rid) for rid in ROUTES}
    return _records_from_rates(rng, rr, mode), mode


def mechanisms_for_mode(mode: str, spec: Dict[str, Any]) -> List[str]:
    names = [m.get("mechanism_name", "") for m in spec["theme_spec"].get("generation_mechanisms", [])]
    names = [n for n in names if n]
    if mode == "spread_divergence":
        return [n for n in names if "spread" in n or "divergence" in n] or names[:1]
    if mode == "tail_risk_stress":
        return [n for n in names if "tail" in n or "outlier" in n] or names[:2]
    if mode == "subgroup_variability_reversal":
        return [n for n in names if "subgroup" in n] or names[:2]
    if mode == "optional_event_perturbation":
        return [n for n in names if "median" in n or "event" in n or "outlier" in n] or names[-2:]
    return names[:3] or names


def applied_events_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["outlier_burst", "variance_shock"]
    if mode == "tail_risk_stress":
        return ["variance_shock"]
    return []


def _configuration_from_spec(spec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """与 Bar/batch 的 build_show_config 对齐：写入 metric_pairs / series_configuration。"""
    ts = spec.get("theme_spec") or {}
    out: Dict[str, Any] = {}
    mp = ts.get("metric_pairs")
    if mp:
        out["metric_pairs"] = mp
    scfg = ts.get("series_configuration")
    if scfg:
        out["series_configuration"] = scfg
    return out if out else None


def _series_order_from_spec(sc: Dict[str, Any], fallback: Sequence[str]) -> List[str]:
    raw = sc.get("series_values_ordered")
    if isinstance(raw, list) and raw:
        out = [str(x) for x in raw]
    else:
        out = list(fallback)
    n = sc.get("series_count")
    if n is not None and int(n) != len(out):
        raise ValueError("series_configuration: series_count must match len(series_values_ordered)")
    return out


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
    series_order = _series_order_from_spec(sc, tuple(CLUSTER_MAP.keys()))
    payload: Dict[str, Any] = {
        "instance_id": instance_id_override or f"{THEME_ID}_{instance_idx:03d}",
        "theme_id": spec["theme"]["theme_id"],
        "title": spec["theme"].get("title", ""),
        "chart_type": spec["chart_type"],
        "chart_slug": spec["theme"]["title"].lower().replace(" ", "_").replace(",", "")[:50],
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": int(derived_seed),
        "variation_profile": {"seed_id": seed_label, "generator": "box_03"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "series_order": series_order,
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": sc["group_by_field"],
            "condition": "route_cluster",
        },
        "story_metadata": {
            "default_story": sm.get("default_impression", ""),
            "hidden_structure": sm.get("hidden_structure", ""),
            "analytical_challenge": sm.get("analytical_challenge", ""),
        },
        "payload": {"kind": "tabular", "records": records},
    }
    cfg = _configuration_from_spec(spec)
    if cfg:
        payload["configuration"] = cfg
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
    ap = argparse.ArgumentParser(description="box_03 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_03_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Emit all recommended seeds to outputs/data_json/<theme>_seedNN.json",
    )
    ap.add_argument("--samples-per-category", type=int, default=OBS_PER_ROUTE)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    spec = load_spec(Path(args.package))
    theme_id = spec["theme"]["theme_id"]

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
            out_path = out_dir / f"{theme_id}_seed{ordinal:02d}.json"
        elif out_arg is not None:
            out_path = out_arg if out_arg.suffix.lower() == ".json" else out_arg / f"{theme_id}_seed{ordinal:02d}.json"
        else:
            out_path = out_dir / f"{theme_id}_seed{ordinal:02d}.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        records: Optional[List[Dict[str, Any]]] = None
        mode = ""
        last_err: Optional[Exception] = None
        for attempt in range(MAX_ATTEMPTS):
            try_seed = seed_val + attempt * 31
            recs, md = generate_records_attempt(spec, try_seed)
            try:
                validate(recs)
                records, mode = recs, md
                break
            except ValueError as e:
                last_err = e
            continue
        if records is None:
            raise RuntimeError(f"failed after {MAX_ATTEMPTS}: {last_err}")

        instance_id_str = f"{theme_id}_seed{ordinal:02d}"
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
