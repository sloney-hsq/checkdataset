#!/usr/bin/env python3
"""
box_08 — passenger wait minutes by dispatch policy (zzz_box_08_package_re.json).
Self-contained; optional layout_utils from repo root.

输出目录（与 Calendar/calendar_01、Bar/bar_01 一致）：
  - 数据 JSON → Box/box_08/outputs/data_json/
  - HTML + 实例 QA JSON 由 box08_html_qa_generator.py 写入 Box/box_08/outputs/dataset/

Guardrails (cross-seed invariants):
  - Policy_Bravo median ≈ Policy_Delta median (|Δ| < 0.5)
  - Bravo IQR − Delta IQR > 8
  - Bravo missed_window count (>30 min) > 3 × Delta
  - ≥60% of Bravo extremes from Zone_Urban
  - ≥3 distinct spread regimes across non-narrative policies; Bravo/Delta story preserved.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload

    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_ID = "box_08"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

POLICIES = [
    "Policy_Bravo",
    "Policy_Delta",
    "Policy_Beta",
    "Policy_Gamma",
    "Policy_Epsilon",
    "Policy_Zeta",
    "Policy_Eta",
    "Policy_Theta",
    "Policy_Iota",
    "Policy_Kappa",
    "Policy_Lambda",
    "Policy_Mu",
    "Policy_Nu",
    "Policy_Xi",
    "Policy_Omicron",
    "Policy_Pi",
    "Policy_Rho",
    "Policy_Sigma",
    "Policy_Tau",
    "Policy_Upsilon",
    "Policy_Phi",
    "Policy_Chi",
    "Policy_Psi",
    "Policy_Omega",
    "Policy_Alpha2",
    "Policy_Beta2",
    "Policy_Gamma2",
    "Policy_Delta2",
]
ZONES = ["Zone_Urban", "Zone_Suburb", "Zone_Airport", "Zone_Industrial"]
VEHICLE_TYPES = [
    "Shuttle_S",
    "Shuttle_M",
    "Articulated",
    "Minibus",
    "Express_Line",
    "Local_Loop",
]
LOAD_REGIMES = ["off_peak", "peak_load"]
WAIT_LO, WAIT_HI = 0.0, 65.0

PEAK_BURST_POLICIES = [
    "Policy_Bravo",
    "Policy_Beta",
    "Policy_Epsilon",
    "Policy_Kappa",
    "Policy_Rho",
    "Policy_Sigma",
    "Policy_Phi",
    "Policy_Omega",
]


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


def zone_weights(program: str, seed: int) -> List[float]:
    """Bravo: Zone_Urban-heavy; others mixed."""
    if program == "Policy_Bravo":
        return [0.14, 0.22, 0.48, 0.16]
    if program == "Policy_Delta":
        return [0.38, 0.32, 0.22, 0.08]
    if program == "Policy_Beta":
        return [0.25, 0.3, 0.25, 0.2]
    r = random.Random(seed + hash(program) % 997)
    return [r.uniform(0.15, 0.35), r.uniform(0.2, 0.35), r.uniform(0.15, 0.35), r.uniform(0.05, 0.2)]


def spread_regime(program: str, idx: int) -> str:
    """At least three regimes across non-fixed policies; Bravo/Delta fixed separately."""
    if program in ("Policy_Bravo", "Policy_Delta"):
        return "narrative"
    order = [p for p in POLICIES if p not in ("Policy_Bravo", "Policy_Delta")]
    i = order.index(program) if program in order else idx % 3
    return ["tight", "moderate", "wide"][i % 3]


def _sample_base_delay(
    rng: random.Random,
    program: str,
    zone: str,
    regime: str,
) -> float:
    """Core wait sampling before load-regime adjustments."""
    if program == "Policy_Delta":
        # Tight cluster ~ median 4, IQR ~2
        mu = 4.0 + rng.uniform(-0.15, 0.15)
        v = rng.gauss(mu, 1.35)
        return _clamp(v, WAIT_LO, min(22.0, WAIT_HI))

    if program == "Policy_Bravo":
        # Wide spread + heavy upper tail; Zone_Urban drives extremes
        if zone == "Zone_Urban":
            if rng.random() < 0.22:
                return _clamp(rng.uniform(30.5, 58.0), WAIT_LO, WAIT_HI)
            if rng.random() < 0.35:
                return _clamp(rng.gauss(11.0, 6.5), WAIT_LO, WAIT_HI)
            return _clamp(rng.gauss(6.5, 4.0), WAIT_LO, WAIT_HI)
        if zone == "Zone_Industrial":
            return _clamp(rng.gauss(9.0, 5.5), WAIT_LO, WAIT_HI)
        if zone == "Zone_Suburb":
            return _clamp(rng.gauss(4.5, 2.8), WAIT_LO, WAIT_HI)
        return _clamp(rng.gauss(3.2, 2.0), WAIT_LO, WAIT_HI)

    # Other policies: regime-specific sigmas
    base_med = {"tight": 5.0, "moderate": 6.5, "wide": 8.0}.get(regime, 6.5)
    sig = {"tight": 1.8, "moderate": 3.2, "wide": 5.5}.get(regime, 3.2)
    zone_shift = {
        "Zone_Airport": -0.8,
        "Zone_Suburb": 0.0,
        "Zone_Urban": 1.2,
        "Zone_Industrial": 2.0,
    }[zone]
    v = rng.gauss(base_med + zone_shift, sig)
    if regime == "wide" and rng.random() < 0.08:
        v = max(v, rng.uniform(28.0, 48.0))
    return _clamp(v, WAIT_LO, WAIT_HI)


def _apply_load_regime_event(
    rng: random.Random,
    program: str,
    zone: str,
    load_regime: str,
    mode: str,
    wait: float,
) -> float:
    """Peak-load corridor burst: extra wait under peak_load for selected policies."""
    d = wait
    in_peak_corridor = program in PEAK_BURST_POLICIES
    if mode in ("optional_event_perturbation", "tail_risk_stress") and load_regime == "peak_load" and in_peak_corridor:
        if zone in ("Zone_Urban", "Zone_Industrial"):
            if rng.random() < 0.42:
                d += rng.uniform(6.0, 22.0)
        elif rng.random() < 0.08:
            d += rng.uniform(2.0, 8.0)
    if mode == "optional_event_perturbation" and load_regime == "peak_load" and rng.random() < 0.15:
        d += rng.uniform(4.0, 18.0)
    if program == "Policy_Beta" and zone == "Zone_Industrial" and load_regime == "peak_load":
        if mode in ("optional_event_perturbation", "tail_risk_stress", "subgroup_variability_reversal"):
            if rng.random() < 0.35:
                d = max(d, rng.uniform(32.0, 52.0))
    return _clamp(d, WAIT_LO, WAIT_HI)


def _mode_tail_boost(rng: random.Random, program: str, mode: str, wait: float) -> float:
    d = wait
    if mode == "tail_risk_stress" and program == "Policy_Bravo" and rng.random() < 0.12:
        d = max(d, rng.uniform(38.0, 62.0))
    if mode == "spread_divergence" and program == "Policy_Bravo" and rng.random() < 0.08:
        d += rng.uniform(4.0, 14.0)
    return _clamp(d, WAIT_LO, WAIT_HI)


def _sync_row(row: Dict[str, Any]) -> None:
    d = float(row["wait_minutes"])
    row["missed_window_flag"] = d > 30.0


def _fine_tune_aurora_delta(
    rng: random.Random,
    by_prog: Dict[str, List[Dict[str, Any]]],
) -> None:
    """Widen Aurora IQR vs Delta; median matching is done after outlier pass (see _snap_aurora_median_to_delta)."""
    aur = [float(r["wait_minutes"]) for r in by_prog["Policy_Bravo"]]
    det = [float(r["wait_minutes"]) for r in by_prog["Policy_Delta"]]
    iqr_a, iqr_d = _iqr(aur), _iqr(det)
    if iqr_a - iqr_d < 8.2:
        need = 8.5 - (iqr_a - iqr_d)
        aur_rows = by_prog["Policy_Bravo"]
        tier3 = [r for r in aur_rows if r.get("pickup_zone_type") == "Zone_Urban"]
        others = [r for r in aur_rows if r.get("pickup_zone_type") != "Zone_Urban"]
        rng.shuffle(tier3)
        bump = min(need * 0.45, 10.0)
        for r in tier3[: max(12, len(tier3) // 3)]:
            r["wait_minutes"] = _clamp(float(r["wait_minutes"]) + bump + rng.uniform(0, 2.5), WAIT_LO, WAIT_HI)
            _sync_row(r)
        for r in others[:8]:
            r["wait_minutes"] = _clamp(float(r["wait_minutes"]) + bump * 0.25, WAIT_LO, WAIT_HI)
            _sync_row(r)

    aur = [float(r["wait_minutes"]) for r in by_prog["Policy_Bravo"]]
    det = [float(r["wait_minutes"]) for r in by_prog["Policy_Delta"]]
    iqr_a, iqr_d = _iqr(aur), _iqr(det)
    if iqr_a - iqr_d < 8.0:
        for r in by_prog["Policy_Bravo"]:
            if r.get("pickup_zone_type") == "Zone_Urban" and rng.random() < 0.4:
                r["wait_minutes"] = _clamp(float(r["wait_minutes"]) + 3.5, WAIT_LO, WAIT_HI)
                _sync_row(r)


def _median_after_shift(base: List[float], c: float) -> float:
    return _median([_clamp(x + c, WAIT_LO, WAIT_HI) for x in base])


def _affine_snap_aurora_median_to_delta(by_prog: Dict[str, List[Dict[str, Any]]]) -> None:
    """Apply one additive shift to all Aurora delays so median matches Delta (grid search on c)."""
    base = [float(r["wait_minutes"]) for r in by_prog["Policy_Bravo"]]
    md = _median([float(r["wait_minutes"]) for r in by_prog["Policy_Delta"]])
    best_c, best_err = 0.0, 1e9
    for i in range(-600, 601):
        c = i * 0.05
        m = _median_after_shift(base, c)
        e = abs(m - md)
        if e < best_err:
            best_err = e
            best_c = c
    for r, x in zip(by_prog["Policy_Bravo"], base):
        r["wait_minutes"] = round(_clamp(x + best_c, WAIT_LO, WAIT_HI), 2)
        _sync_row(r)


def _stretch_aurora_iqr_vs_delta(
    rng: random.Random,
    by_prog: Dict[str, List[Dict[str, Any]]],
) -> None:
    """Raise Bravo Q3–max spread (Zone_Urban/Industrial) until IQR − Delta IQR > 8."""
    for _ in range(80):
        aur = [float(r["wait_minutes"]) for r in by_prog["Policy_Bravo"]]
        det = [float(r["wait_minutes"]) for r in by_prog["Policy_Delta"]]
        if _iqr(aur) - _iqr(det) > 8.0:
            return
        pool = [
            r
            for r in by_prog["Policy_Bravo"]
            if r.get("pickup_zone_type") in ("Zone_Urban", "Zone_Industrial") and 8.0 <= float(r["wait_minutes"]) < 64.0
        ]
        if not pool:
            pool = list(by_prog["Policy_Bravo"])
        rng.shuffle(pool)
        for r in pool[: max(10, len(pool) // 4)]:
            r["wait_minutes"] = round(_clamp(float(r["wait_minutes"]) + rng.uniform(1.2, 4.5), WAIT_LO, WAIT_HI), 2)
            _sync_row(r)


def _constrain_narrative_programs(rng: random.Random, by_prog: Dict[str, List[Dict[str, Any]]]) -> None:
    """Iterate IQR stretch, outlier rules, and median snap until stable."""
    _fine_tune_aurora_delta(rng, by_prog)
    _ensure_outlier_ratio(rng, by_prog)
    for _ in range(12):
        _stretch_aurora_iqr_vs_delta(rng, by_prog)
        _ensure_outlier_ratio(rng, by_prog)
        _affine_snap_aurora_median_to_delta(by_prog)
        _ensure_outlier_ratio(rng, by_prog)
        ma = _median([float(r["wait_minutes"]) for r in by_prog["Policy_Bravo"]])
        md = _median([float(r["wait_minutes"]) for r in by_prog["Policy_Delta"]])
        aur = [float(r["wait_minutes"]) for r in by_prog["Policy_Bravo"]]
        det = [float(r["wait_minutes"]) for r in by_prog["Policy_Delta"]]
        if abs(ma - md) < 0.45 and _iqr(aur) - _iqr(det) > 8.0:
            break


def _ensure_outlier_ratio(
    rng: random.Random,
    by_prog: Dict[str, List[Dict[str, Any]]],
) -> None:
    """Bravo extremes > 3× Delta; ≥60% Bravo extremes from Zone_Urban."""
    def extremes(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [r for r in rows if float(r["wait_minutes"]) > 30.0]

    a_rows = by_prog["Policy_Bravo"]
    d_rows = by_prog["Policy_Delta"]
    ae, de = extremes(a_rows), extremes(d_rows)
    while len(ae) <= 3 * max(1, len(de)):
        pick = [r for r in a_rows if r.get("pickup_zone_type") == "Zone_Urban"]
        if not pick:
            pick = a_rows
        r = rng.choice(pick)
        r["wait_minutes"] = _clamp(rng.uniform(30.5, 55.0), WAIT_LO, WAIT_HI)
        _sync_row(r)
        ae = extremes(a_rows)
        de = extremes(d_rows)

    ae = extremes(a_rows)
    t3 = [r for r in ae if r.get("pickup_zone_type") == "Zone_Urban"]
    if ae and len(t3) / len(ae) < 0.6:
        need = int(0.61 * len(ae)) - len(t3) + 1
        non_t3_ext = [r for r in ae if r.get("pickup_zone_type") != "Zone_Urban"]
        rng.shuffle(non_t3_ext)
        for r in non_t3_ext[: max(need, 1)]:
            r["pickup_zone_type"] = "Zone_Urban"
        # Fill Zone_Urban with new extremes if still short
        ae = extremes(a_rows)
        t3 = [r for r in ae if r.get("pickup_zone_type") == "Zone_Urban"]
        while ae and len(t3) / len(ae) < 0.59:
            cand = [r for r in a_rows if r.get("pickup_zone_type") == "Zone_Urban" and float(r["wait_minutes"]) <= 30.0]
            if not cand:
                cand = [r for r in a_rows if r.get("pickup_zone_type") == "Zone_Urban"]
            r = rng.choice(cand)
            r["wait_minutes"] = _clamp(rng.uniform(31.0, 52.0), WAIT_LO, WAIT_HI)
            _sync_row(r)
            ae = extremes(a_rows)
            t3 = [r for r in ae if r.get("pickup_zone_type") == "Zone_Urban"]


def generate_records(spec: Dict[str, Any], seed: int, n_per_cat: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    w = [pol.get(m, 1.0 / len(modes)) for m in modes]
    mode = rng.choices(modes, weights=w, k=1)[0]
    if (seed % 10) < 2 and "optional_event_perturbation" in modes:
        mode = "optional_event_perturbation"

    n = max(60, n_per_cat)
    by_prog: Dict[str, List[Dict[str, Any]]] = {p: [] for p in POLICIES}

    for pi, prog in enumerate(POLICIES):
        tw = zone_weights(prog, seed)
        regime = spread_regime(prog, pi)
        for i in range(n):
            zone = rng.choices(ZONES, weights=tw, k=1)[0]
            load_regime = rng.choice(LOAD_REGIMES)
            wait = _sample_base_delay(rng, prog, zone, regime)
            wait = _apply_load_regime_event(rng, prog, zone, load_regime, mode, wait)
            wait = _mode_tail_boost(rng, prog, mode, wait)
            wait = round(wait, 2)
            lr_lbl = {"off_peak": "Off peak", "peak_load": "Peak load"}.get(load_regime, load_regime)
            rec = {
                "record_id": f"{prog}_{seed}_{i:04d}",
                "dispatch_policy": prog,
                "wait_minutes": wait,
                "pickup_zone_type": zone,
                "route_segment": rng.choice(VEHICLE_TYPES),
                "missed_window_flag": wait > 30.0,
                "load_regime": load_regime,
                "load_regime_label": lr_lbl,
            }
            by_prog[prog].append(rec)

    _constrain_narrative_programs(rng, by_prog)

    records: List[Dict[str, Any]] = []
    for prog in POLICIES:
        records.extend(by_prog[prog])

    # zone_urban_exposure_ratio for narrative / event metadata
    for prog in POLICIES:
        rows = by_prog[prog]
        t3 = sum(1 for r in rows if r.get("pickup_zone_type") == "Zone_Urban")
        for r in rows:
            r["zone_urban_exposure_ratio"] = round(t3 / len(rows), 4) if rows else 0.0

    return records, mode


def validate(records: List[Dict[str, Any]]) -> None:
    for r in records:
        d = float(r["wait_minutes"])
        if not (WAIT_LO <= d <= WAIT_HI):
            raise ValueError(f"wait_minutes out of range: {d}")
        if r["missed_window_flag"] != (d > 30.0):
            raise ValueError("missed_window_flag mismatch")

    by_p: Dict[str, List[float]] = {}
    for r in records:
        by_p.setdefault(str(r["dispatch_policy"]), []).append(float(r["wait_minutes"]))
    aur = by_p.get("Policy_Bravo", [])
    det = by_p.get("Policy_Delta", [])
    if not aur or not det:
        raise ValueError("missing Policy_Bravo/Policy_Delta")
    if abs(_median(aur) - _median(det)) >= 0.5:
        raise ValueError("Bravo/Delta median gap too large")
    if _iqr(aur) - _iqr(det) <= 8.0:
        raise ValueError("IQR divergence insufficient")
    ae = sum(1 for v in aur if v > 30.0)
    de = sum(1 for v in det if v > 30.0)
    if ae <= 3 * max(1, de):
        raise ValueError("Bravo extreme count not > 3× Delta")

    aur_rows = [r for r in records if r.get("dispatch_policy") == "Policy_Bravo" and float(r["wait_minutes"]) > 30.0]
    t3e = sum(1 for r in aur_rows if r.get("pickup_zone_type") == "Zone_Urban")
    if aur_rows and t3e / len(aur_rows) < 0.6:
        raise ValueError("Zone_Urban must carry ≥60% of Bravo extremes")

    regimes = set()
    for prog in POLICIES:
        if prog in ("Policy_Bravo", "Policy_Delta"):
            continue
        v = by_p.get(prog, [])
        if not v:
            continue
        iq = _iqr(v)
        if iq <= 3.5:
            regimes.add("tight")
        elif iq <= 8.0:
            regimes.add("moderate")
        else:
            regimes.add("wide")
    if len(regimes) < 3:
        raise ValueError("need ≥3 spread regimes across non-narrative programs")


def mechanisms_for_mode(mode: str, spec: Dict[str, Any]) -> List[str]:
    names = [m.get("mechanism_name", "") for m in spec["theme_spec"].get("generation_mechanisms", [])]
    names = [n for n in names if n]
    if mode == "spread_divergence":
        return [n for n in names if "spread" in n or "divergence" in n] or names[:1]
    if mode == "tail_risk_stress":
        return [n for n in names if "outlier" in n or "tail" in n] or names[:2]
    if mode == "subgroup_variability_reversal":
        return [n for n in names if "subgroup" in n] or names[:2]
    if mode == "optional_event_perturbation":
        return [n for n in names if "event" in n] or names[-1:]
    return names[:3] or names


def applied_events_for_mode(mode: str) -> List[str]:
    if mode in ("optional_event_perturbation", "tail_risk_stress"):
        return ["peak_corridor_surge", "dispatch_spacing_shift"]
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
    payload: Dict[str, Any] = {
        "instance_id": instance_id_override or f"{THEME_ID}_{instance_idx:03d}",
        "theme_id": spec["theme"]["theme_id"],
        "title": spec["theme"].get("title", ""),
        "chart_type": spec["chart_type"],
        "chart_slug": spec["theme"]["title"].lower().replace(" ", "_").replace(",", "")[:50],
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": int(derived_seed),
        "variation_profile": {"seed_id": seed_label, "generator": "box_08"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": sc["group_by_field"],
            "condition": "load_regime",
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
    """(instance meta index, rng seed, seed_id string)."""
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
    ap = argparse.ArgumentParser(description="box_08 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_08_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files (uses recommended list when count<=10)")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Emit all recommended seeds to outputs/data_json/<theme>_seedNN.json",
    )
    ap.add_argument("--samples-per-category", type=int, default=65)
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

        records, mode = generate_records(spec, seed_val, args.samples_per_category)
        validate(records)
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
        print(f"Wrote {len(records)} records -> {out_path} (mode={mode})")


if __name__ == "__main__":
    main()
