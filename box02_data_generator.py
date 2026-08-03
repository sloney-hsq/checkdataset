#!/usr/bin/env python3
"""
box_02 — biotech announcement intraday returns (zzz_box_02_package_re.json).

输出：``outputs/data_json/{theme_id}_seedNN.json``（theme_id 来自 package，与 box_03/box_10 一致）
HTML/QA：``box02_html_qa_generator.py`` + ``box02_template.html`` → ``outputs/dataset/``
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload

    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_ID = "box_02"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

CANDIDATES: List[str] = [
    "alpha-7",
    "alpha-9",
    "alpha-12",
    "beta-3",
    "beta-5",
    "beta-8",
    "beta-11",
    "gamma-1",
    "gamma-4",
    "gamma-12",
    "gamma-15",
    "delta-2",
    "delta-6",
    "delta-9",
    "delta-14",
    "epsilon-1",
    "epsilon-5",
    "epsilon-8",
    "epsilon-13",
    "zeta-3",
    "zeta-7",
    "zeta-10",
    "zeta-16",
    "eta-2",
    "eta-9",
    "eta-14",
    "theta-1",
    "theta-6",
    "theta-11",
    "iota-4",
]

PHASES = ["pre_announcement", "announcement_day", "post_day_1", "post_day_2", "post_day_3"]

V_LO, V_HI = -45.0, 85.0
MAX_ATTEMPTS = 32


def load_spec(p: Path) -> Dict[str, Any]:
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _pct(vals: List[float], p: float) -> float:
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


def iqr(vals: List[float]) -> float:
    if len(vals) < 4:
        return 0.0
    return _pct(vals, 75) - _pct(vals, 25)


def select_scenario_mode(rng: random.Random, spec: Dict[str, Any]) -> str:
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    weights = [float(pol.get(m, 1.0 / len(modes))) for m in modes]
    return rng.choices(modes, weights=weights, k=1)[0]


def tier_for(rng: random.Random, cand: str) -> str:
    if cand == "beta-3":
        return "low"
    if cand in ("alpha-7", "gamma-12"):
        return rng.choices(["medium", "high"], weights=[0.35, 0.65], k=1)[0]
    return rng.choice(["low", "medium", "high"])


def gen_intraday(rng: random.Random, cand: str, phase: str, mode: str) -> float:
    if cand == "beta-3":
        base = rng.triangular(8.0, 30.0, 17.0)
        spread = rng.uniform(2.5, 9.0)
    elif cand in ("alpha-7", "gamma-12"):
        base = rng.triangular(24.0, 78.0, 52.0)
        spread = rng.uniform(12.0, 30.0)
        if rng.random() < 0.18:
            base -= rng.uniform(22.0, 48.0)
    else:
        base = rng.triangular(-5.0, 48.0, 19.0)
        spread = rng.uniform(5.0, 24.0)

    if mode == "tail_risk_stress" and cand in ("alpha-7", "gamma-12", "delta-9") and rng.random() < 0.12:
        base -= rng.uniform(18.0, 38.0)
    if mode == "spread_divergence" and cand == CANDIDATES[-1]:
        spread *= 1.55
    if phase == "announcement_day" and rng.random() < 0.07:
        base -= rng.uniform(8.0, 28.0)

    v = rng.gauss(base, spread * 0.42)
    return round(_clamp(v, V_LO, V_HI), 2)


def apply_outlier_flags(records: List[Dict[str, Any]], cat_f: str, val_f: str) -> None:
    by_cat: Dict[str, List[int]] = defaultdict(list)
    for i, r in enumerate(records):
        by_cat[str(r[cat_f])].append(i)
    for _cat, idxs in by_cat.items():
        vals = [float(records[i][val_f]) for i in idxs]
        if len(vals) < 4:
            for i in idxs:
                records[i]["outlier_flag"] = False
            continue
        q1, q3 = _pct(vals, 25), _pct(vals, 75)
        iqr_v = q3 - q1
        lo, hi = q1 - 1.5 * iqr_v, q3 + 1.5 * iqr_v
        for i in idxs:
            v = float(records[i][val_f])
            records[i]["outlier_flag"] = v < lo or v > hi


def validate_records(records: List[Dict[str, Any]]) -> None:
    phases = set(PHASES)
    tiers = {"low", "medium", "high"}
    cats = set(CANDIDATES)
    for r in records:
        v = float(r["intraday_return"])
        if not (V_LO <= v <= V_HI):
            raise ValueError(f"intraday_return out of range: {v}")
        if str(r["candidate_name"]) not in cats:
            raise ValueError("candidate_name")
        if str(r["announcement_phase"]) not in phases:
            raise ValueError("announcement_phase")
        if str(r["volatility_tier"]) not in tiers:
            raise ValueError("volatility_tier")


def validate_narrative(records: List[Dict[str, Any]]) -> None:
    cat_f, val_f = "candidate_name", "intraday_return"
    by_c: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        by_c[str(r[cat_f])].append(float(r[val_f]))
    iq = {c: iqr(v) for c, v in by_c.items()}
    b3 = iq.get("beta-3", 0.0)
    if iq.get("alpha-7", 0.0) <= b3 + 0.5:
        raise ValueError("narrative: alpha-7 IQR vs beta-3")
    if iq.get("gamma-12", 0.0) <= b3 + 0.5:
        raise ValueError("narrative: gamma-12 IQR vs beta-3")


def generate_records_attempt(spec: Dict[str, Any], seed: int, n_per_cat: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    mode = select_scenario_mode(rng, spec)
    n = max(50, n_per_cat)
    out: List[Dict[str, Any]] = []
    row = 0
    for cand in CANDIDATES:
        for _i in range(n):
            phase = rng.choice(PHASES)
            intraday = gen_intraday(rng, cand, phase, mode)
            tier = tier_for(rng, cand)
            rec = {
                "record_id": f"{cand.replace('-', '_')}_{seed}_{row:05d}",
                "candidate_id": cand.replace("-", "_"),
                "candidate_name": cand,
                "intraday_return": intraday,
                "announcement_phase": phase,
                "volatility_tier": tier,
                "outlier_flag": False,
                "extreme_flag": intraday < -30 or intraday > 70,
            }
            out.append(rec)
            row += 1
    apply_outlier_flags(out, "candidate_name", "intraday_return")
    return out, mode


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
        return [n for n in names if "median" in n or "event" in n] or names[-2:]
    return names[:3] or names


def applied_events_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["outlier_burst", "variance_shock"]
    if mode == "tail_risk_stress":
        return ["variance_shock"]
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
        "instance_id": instance_id_override or f"{THEME_ID}_{instance_idx:03d}",
        "theme_id": spec["theme"]["theme_id"],
        "title": spec["theme"].get("title", ""),
        "chart_type": spec["chart_type"],
        "chart_slug": spec["theme"]["title"].lower().replace(" ", "_").replace(",", "")[:50],
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": int(derived_seed),
        "variation_profile": {"seed_id": seed_label, "generator": "box_02"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": "announcement_phase",
            "condition": "announcement_phase",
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
    ap = argparse.ArgumentParser(description="box_02 data generator (box_biotech_announcement)")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_02_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Emit all recommended seeds to outputs/data_json/<theme_id>_seedNN.json",
    )
    ap.add_argument("--samples-per-category", type=int, default=55)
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
            recs, md = generate_records_attempt(spec, try_seed, args.samples_per_category)
            try:
                validate_records(recs)
                validate_narrative(recs)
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
