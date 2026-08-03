#!/usr/bin/env python3
"""
box_04 — session intraday price distributions (zzz_box_04_package_re.json).

Output: ``outputs/data_json/{theme_id}_seedNN.json``
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload

    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_ID = "box_04"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

SESSION_IDS = [f"session_{i:02d}" for i in range(1, 26)]
SESSION_QUARTERS = ["q1", "q2", "q3", "q4"]
P_LO, P_HI = -8.5, 12.3

MAX_ATTEMPTS = 36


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


def session_num(sid: str) -> int:
    return int(str(sid).split("_")[-1])


def phase_for_session(si: int) -> str:
    if si <= 8:
        return "early"
    if si <= 17:
        return "mid"
    return "late"


def quarter_for_session(si: int) -> str:
    if si <= 6:
        return "q1"
    if si <= 12:
        return "q2"
    if si <= 18:
        return "q3"
    return "q4"


def trading_days_calendar() -> List[date]:
    out: List[date] = []
    d = date(2024, 3, 4)
    while len(out) < 25:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def select_scenario_mode(rng: random.Random, spec: Dict[str, Any]) -> str:
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    weights = [float(pol.get(m, 1.0 / len(modes))) for m in modes]
    return rng.choices(modes, weights=weights, k=1)[0]


def sample_intraday(
    rng: random.Random,
    si: int,
    mode: str,
) -> float:
    t = (si - 1) / 24.0
    center = -0.6 + t * 4.8
    if si >= 15:
        center += 1.35
    if si >= 18:
        sigma = 0.95 + (si - 18) * 0.11 + rng.uniform(0.35, 1.15)
    elif si >= 9:
        sigma = 0.62 + rng.uniform(0.12, 0.42)
    else:
        sigma = 0.38 + rng.uniform(0.06, 0.22)

    if mode == "tail_risk_stress" and si >= 18 and rng.random() < 0.2:
        v = center + rng.uniform(3.2, 6.5)
    elif mode == "spread_divergence" and si >= 18:
        v = rng.gauss(center + 0.35, sigma * 1.15)
        if rng.random() < 0.16:
            v += rng.uniform(2.0, 5.5)
    elif si >= 18:
        v = max(
            rng.gauss(center - 0.25, sigma * 0.88),
            rng.gauss(center + 0.15, sigma * 0.55),
        )
        if rng.random() < 0.14:
            v += rng.uniform(1.8, 5.0)
    else:
        v = rng.gauss(center, sigma)

    if mode == "optional_event_perturbation" and si >= 20 and rng.random() < 0.1:
        v += rng.uniform(2.0, 4.5)

    return round(_clamp(v, P_LO, P_HI), 2)


def sample_timestamp_str(rng: random.Random, day: date) -> str:
    mins = rng.randint(0, 380)
    total = 9 * 60 + 30 + mins
    h, m = divmod(total, 60)
    dt = datetime.combine(day, time(hour=h, minute=m))
    return dt.isoformat(timespec="seconds")


def generate_records_attempt(
    spec: Dict[str, Any],
    seed: int,
    n_per_session: int,
) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    mode = select_scenario_mode(rng, spec)
    n = max(60, n_per_session)
    cal = trading_days_calendar()
    records: List[Dict[str, Any]] = []
    idx = 0
    for si, sid in enumerate(SESSION_IDS, start=1):
        phase = phase_for_session(si)
        quarter = quarter_for_session(si)
        day = cal[si - 1]
        for _ in range(n):
            chg = sample_intraday(rng, si, mode)
            rec = {
                "record_id": f"{sid}_{seed}_{idx:05d}",
                "session_id": sid,
                "trading_day": day.isoformat(),
                "intraday_price_change": chg,
                "rally_phase": phase,
                "session_quarter": quarter,
                "sample_timestamp": sample_timestamp_str(rng, day),
                "extreme_flag": chg > 10.0,
            }
            records.append(rec)
            idx += 1
    return records, mode


def validate(records: List[Dict[str, Any]]) -> None:
    by_sess: Dict[str, List[Dict[str, Any]]] = {}
    for r in records:
        sid = str(r["session_id"])
        by_sess.setdefault(sid, []).append(r)

    for sid in SESSION_IDS:
        if len(by_sess.get(sid, [])) < 60:
            raise ValueError(f"{sid}: fewer than 60 samples")

    for sid in SESSION_IDS:
        si = session_num(sid)
        want_phase = phase_for_session(si)
        want_quarter = quarter_for_session(si)
        for r in by_sess[sid]:
            if str(r["rally_phase"]) != want_phase:
                raise ValueError("rally_phase inconsistent with session")
            if str(r.get("session_quarter", "")) != want_quarter:
                raise ValueError("session_quarter inconsistent with session")

    for r in records:
        v = float(r["intraday_price_change"])
        if not (P_LO <= v <= P_HI):
            raise ValueError("intraday_price_change out of range")
        if bool(r["extreme_flag"]) != (v > 10.0):
            raise ValueError("extreme_flag mismatch")

    m1 = _median([float(r["intraday_price_change"]) for r in by_sess["session_01"]])
    m25 = _median([float(r["intraday_price_change"]) for r in by_sess["session_25"]])
    if m25 <= m1:
        raise ValueError("session_25 median must exceed session_01")

    early_vals: List[float] = []
    late_vals: List[float] = []
    for i in range(1, 9):
        early_vals.extend(float(r["intraday_price_change"]) for r in by_sess[f"session_{i:02d}"])
    for i in range(18, 26):
        late_vals.extend(float(r["intraday_price_change"]) for r in by_sess[f"session_{i:02d}"])

    if _iqr(early_vals) >= _iqr(late_vals):
        raise ValueError("pooled early IQR must be less than late IQR")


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
        return [n for n in names if "variance" in n or "outlier" in n] or names[-2:]
    return names[:3] or names


def applied_events_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["variance_shock", "outlier_burst"]
    if mode == "tail_risk_stress":
        return ["outlier_burst"]
    return []


def _configuration_from_spec(spec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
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
    series_order = _series_order_from_spec(sc, SESSION_QUARTERS)
    payload: Dict[str, Any] = {
        "instance_id": instance_id_override or f"{THEME_ID}_{instance_idx:03d}",
        "theme_id": spec["theme"]["theme_id"],
        "title": spec["theme"].get("title", ""),
        "chart_type": spec["chart_type"],
        "chart_slug": spec["theme"]["title"].lower().replace(" ", "_").replace(",", "")[:50],
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": int(derived_seed),
        "variation_profile": {"seed_id": seed_label, "generator": "box_04"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "series_order": series_order,
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": sc["group_by_field"],
            "condition": "rally_phase",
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
    ap = argparse.ArgumentParser(description="box_04 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_04_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Emit all recommended seeds to outputs/data_json/<theme>_seedNN.json",
    )
    ap.add_argument("--samples-per-session", type=int, default=65)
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
            recs, md = generate_records_attempt(spec, try_seed, args.samples_per_session)
            try:
                validate(recs)
                records, mode = recs, md
                break
            except ValueError as e:
                last_err = e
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
