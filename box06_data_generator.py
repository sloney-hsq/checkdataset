#!/usr/bin/env python3
"""
box_06 — inspection_team × facility_class correction_days (zzz_box_06_package_re.json).

Cross-seed invariants (generator_enhancement_contract):
  - Team_Alpha aggregate median < Team_Delta aggregate median
  - Team_Delta cold_storage IQR < Team_Alpha cold_storage IQR
  - Team_Alpha cold_storage extreme_case count > Team_Delta total extreme_case count
  - extreme_case_flag iff correction_days > 90

输出: Box/box_06/outputs/data_json/box_06_seedNN.json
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

THEME_ID = "box_06"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

TEAMS = [
    "Team_Alpha", "Team_Beta", "Team_Gamma", "Team_Delta", "Team_Epsilon", "Team_Zeta",
    "Team_Eta", "Team_Theta", "Team_Iota", "Team_Kappa", "Team_Lambda", "Team_Mu", "Team_Nu",
    "Team_Xi", "Team_Omicron", "Team_Pi", "Team_Rho", "Team_Sigma", "Team_Tau", "Team_Upsilon",
    "Team_Phi", "Team_Chi", "Team_Psi", "Team_Omega", "Team_Alpha2", "Team_Beta2", "Team_Gamma2", "Team_Delta2",
]
FACILITIES = ["cold_storage", "dry_warehouse", "processing_plant", "retail_distribution"]
SEVERITY = ["minor", "moderate", "critical"]
QUARTERS = ["Q1_2024", "Q2_2024", "Q3_2024", "Q4_2024"]
D_LO, D_HI = 3.0, 180.0
EXTREME_THRESHOLD = 90.0
DEFAULT_SAMPLES_PER_CELL = 17  # 28 * 4 * 17 = 1904 rows; >= 15 per team×facility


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


def _sync_row(row: Dict[str, Any]) -> None:
    d = float(row["correction_days"])
    row["extreme_case_flag"] = d > EXTREME_THRESHOLD


def _sample_base(
    rng: random.Random,
    team: str,
    fac: str,
    mode: str,
) -> float:
    """Core draw before cross-seed repair."""
    if team == "Team_Delta":
        if fac == "cold_storage":
            v = rng.gauss(30.0, 5.5)
            return _clamp(v, 20.0, 52.0)
        v = rng.gauss(28.0, 7.0)
        return _clamp(v, 12.0, 58.0)

    if team == "Team_Alpha":
        if fac == "cold_storage":
            if rng.random() < 0.2:
                return round(_clamp(rng.uniform(92.0, D_HI), D_LO, D_HI), 2)
            if rng.random() < 0.12:
                return round(_clamp(rng.uniform(EXTREME_THRESHOLD + 2.0, D_HI), D_LO, D_HI), 2)
            v = rng.gauss(42.0, 22.0)
            return round(_clamp(v, D_LO, min(95.0, D_HI)), 2)
        v = rng.triangular(D_LO, 48.0, 16.0)
        return round(_clamp(v, D_LO, D_HI), 2)

    # Other teams: three spread regimes
    h = hash(team) % 997
    regime = (h + rng.randint(0, 2)) % 3
    base = {0: 26.0, 1: 34.0, 2: 40.0}[regime]
    sig = {0: 9.0, 1: 14.0, 2: 18.0}[regime]
    if fac == "cold_storage":
        sig *= 1.15
    v = rng.gauss(base, sig)
    return round(_clamp(v, D_LO, D_HI), 2)


def _apply_quarter_event(
    rng: random.Random,
    team: str,
    fac: str,
    quarter: str,
    mode: str,
    days: float,
) -> float:
    d = days
    if mode in ("optional_event_perturbation", "tail_risk_stress") and quarter == "Q3_2024":
        if team == "Team_Alpha" and fac == "cold_storage":
            if rng.random() < 0.55:
                d += rng.uniform(12.0, 48.0)
        elif team == "Team_Delta" and fac == "cold_storage" and rng.random() < 0.08:
            d += rng.uniform(2.0, 8.0)
    if mode == "tail_risk_stress" and team == "Team_Alpha" and fac == "cold_storage" and rng.random() < 0.14:
        d = max(d, rng.uniform(100.0, 165.0))
    return _clamp(d, D_LO, D_HI)


def _rows_for_team_fac(
    rng: random.Random,
    team: str,
    fac: str,
    mode: str,
    seed: int,
    n_per_cell: int,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for i in range(n_per_cell):
        q = QUARTERS[(i + seed) % len(QUARTERS)]
        sev = rng.choice(SEVERITY)
        d = _sample_base(rng, team, fac, mode)
        d = _apply_quarter_event(rng, team, fac, q, mode, d)
        d = round(float(d), 2)
        rec = {
            "record_id": f"{team}_{fac}_{seed}_{i:04d}",
            "inspection_team": team,
            "correction_days": d,
            "facility_class": fac,
            "issue_severity": sev,
            "inspection_quarter": q,
            "quarter_label": q.replace("_", " "),
        }
        _sync_row(rec)
        rows.append(rec)
    return rows


def _constrain_narrative(rng: random.Random, by_team: Dict[str, List[Dict[str, Any]]]) -> None:
    """Iterative repairs until validation predicates hold."""

    def alpha_vals() -> List[float]:
        return [float(r["correction_days"]) for r in by_team["Team_Alpha"]]

    def delta_vals() -> List[float]:
        return [float(r["correction_days"]) for r in by_team["Team_Delta"]]

    def cold(team: str) -> List[float]:
        return [float(r["correction_days"]) for r in by_team[team] if r.get("facility_class") == "cold_storage"]

    # 1) Alpha aggregate median below Delta
    for _ in range(120):
        ma, md = _median(alpha_vals()), _median(delta_vals())
        if ma < md - 0.35:
            break
        for r in by_team["Team_Alpha"]:
            r["correction_days"] = round(_clamp(float(r["correction_days"]) - rng.uniform(0.4, 2.2), D_LO, D_HI), 2)
            _sync_row(r)
        for r in by_team["Team_Delta"]:
            r["correction_days"] = round(_clamp(float(r["correction_days"]) + rng.uniform(0.2, 1.4), D_LO, D_HI), 2)
            _sync_row(r)

    # 2) Delta cold IQR < Alpha cold IQR (margin >= 12)
    for _ in range(140):
        ac, dc = cold("Team_Alpha"), cold("Team_Delta")
        if not ac or not dc:
            break
        gap = _iqr(ac) - _iqr(dc)
        if gap > 12.0:
            break
        for r in by_team["Team_Alpha"]:
            if r.get("facility_class") == "cold_storage" and rng.random() < 0.45:
                r["correction_days"] = round(_clamp(float(r["correction_days"]) + rng.uniform(2.0, 9.0), D_LO, D_HI), 2)
                _sync_row(r)
        for r in by_team["Team_Delta"]:
            if r.get("facility_class") == "cold_storage" and rng.random() < 0.5:
                r["correction_days"] = round(_clamp(float(r["correction_days"]) - rng.uniform(0.5, 3.0), D_LO, D_HI), 2)
                _sync_row(r)

    # 3) Alpha cold extremes > Delta total extremes
    def extremes(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [r for r in rows if bool(r.get("extreme_case_flag"))]

    a_cold = [r for r in by_team["Team_Alpha"] if r.get("facility_class") == "cold_storage"]
    d_all = by_team["Team_Delta"]
    ae = [r for r in a_cold if r.get("extreme_case_flag")]
    de = extremes(d_all)
    while len(ae) <= len(de):
        r = rng.choice(a_cold)
        r["correction_days"] = round(_clamp(rng.uniform(EXTREME_THRESHOLD + 1.0, D_HI), D_LO, D_HI), 2)
        _sync_row(r)
        ae = [r for r in a_cold if r.get("extreme_case_flag")]
        de = extremes(d_all)

    # 4) At least one facility class where Delta median < Alpha (dry_warehouse target)
    for fac in FACILITIES:
        a = [float(r["correction_days"]) for r in by_team["Team_Alpha"] if r.get("facility_class") == fac]
        d = [float(r["correction_days"]) for r in by_team["Team_Delta"] if r.get("facility_class") == fac]
        if a and d and _median(d) < _median(a):
            return
    # Push dry_warehouse Delta down, Alpha up slightly
    for r in by_team["Team_Delta"]:
        if r.get("facility_class") == "dry_warehouse":
            r["correction_days"] = round(_clamp(float(r["correction_days"]) - rng.uniform(1.0, 4.0), D_LO, D_HI), 2)
            _sync_row(r)
    for r in by_team["Team_Alpha"]:
        if r.get("facility_class") == "dry_warehouse" and rng.random() < 0.35:
            r["correction_days"] = round(_clamp(float(r["correction_days"]) + rng.uniform(0.5, 2.5), D_LO, D_HI), 2)
            _sync_row(r)


def generate_records(spec: Dict[str, Any], seed: int, n_per_cell: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    w = [pol.get(m, 1.0 / len(modes)) for m in modes]
    mode = rng.choices(modes, weights=w, k=1)[0]
    if (seed % 10) < 2 and "optional_event_perturbation" in modes:
        mode = "optional_event_perturbation"

    n_cell = max(15, n_per_cell)

    by_team: Dict[str, List[Dict[str, Any]]] = {t: [] for t in TEAMS}
    for team in TEAMS:
        for fac in FACILITIES:
            by_team[team].extend(_rows_for_team_fac(rng, team, fac, mode, seed, n_cell))

    _constrain_narrative(rng, by_team)

    records: List[Dict[str, Any]] = []
    for t in TEAMS:
        records.extend(by_team[t])

    return records, mode


def validate(records: List[Dict[str, Any]]) -> None:
    for r in records:
        d = float(r["correction_days"])
        if not (D_LO <= d <= D_HI):
            raise ValueError(f"correction_days out of range: {d}")
        if bool(r["extreme_case_flag"]) != (d > EXTREME_THRESHOLD):
            raise ValueError("extreme_case_flag mismatch")

    by_t: Dict[str, List[float]] = {}
    by_tf: Dict[Tuple[str, str], List[float]] = {}
    for r in records:
        t = str(r["inspection_team"])
        fac = str(r["facility_class"])
        v = float(r["correction_days"])
        by_t.setdefault(t, []).append(v)
        by_tf.setdefault((t, fac), []).append(v)

    a = by_t.get("Team_Alpha", [])
    dlt = by_t.get("Team_Delta", [])
    if not a or not dlt:
        raise ValueError("missing Team_Alpha / Team_Delta")
    if not (_median(a) < _median(dlt)):
        raise ValueError("Team_Alpha must have lower aggregate median than Team_Delta")

    ac = by_tf.get(("Team_Alpha", "cold_storage"), [])
    dc = by_tf.get(("Team_Delta", "cold_storage"), [])
    if not ac or not dc:
        raise ValueError("missing cold_storage strata")
    if not (_iqr(dc) < _iqr(ac)):
        raise ValueError("Team_Delta cold_storage IQR must be narrower than Team_Alpha")

    a_ext_cold = sum(1 for r in records if r.get("inspection_team") == "Team_Alpha" and r.get("facility_class") == "cold_storage" and r.get("extreme_case_flag"))
    d_ext_all = sum(1 for r in records if r.get("inspection_team") == "Team_Delta" and r.get("extreme_case_flag"))
    if a_ext_cold <= d_ext_all:
        raise ValueError("Alpha cold_storage extreme count must exceed Delta total extremes")

    # At least one facility where Delta median < Alpha
    ok_rev = False
    for fac in FACILITIES:
        av = by_tf.get(("Team_Alpha", fac), [])
        dv = by_tf.get(("Team_Delta", fac), [])
        if av and dv and _median(dv) < _median(av):
            ok_rev = True
            break
    if not ok_rev:
        raise ValueError("need one facility_class where Team_Delta median < Team_Alpha")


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
        return [n for n in names if "median" in n or "shift" in n] or names[:2]
    return names[:3] or names


def applied_events_for_mode(mode: str) -> List[str]:
    if mode in ("optional_event_perturbation", "tail_risk_stress"):
        return ["regulatory_policy_change", "distribution_shift"]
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
        "variation_profile": {"seed_id": seed_label, "generator": "box_06"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": sc["group_by_field"],
            "condition": "inspection_quarter",
        },
        "series_configuration": sc,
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
    ap = argparse.ArgumentParser(description="box_06 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_06_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files (uses recommended list when count<=10)")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Emit all recommended seeds to outputs/data_json/<theme>_seedNN.json",
    )
    ap.add_argument(
        "--samples-per-category",
        type=int,
        default=DEFAULT_SAMPLES_PER_CELL,
        help="Samples per inspection_team × facility_class cell",
    )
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
