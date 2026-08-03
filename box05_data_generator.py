#!/usr/bin/env python3
"""
box_05 — claims_team × settlement_days × case_complexity (zzz_box_05_package_re.json).

输出：``outputs/data_json/{theme_id}_seedNN.json``
HTML/QA：``box05_html_qa_generator.py`` + ``box05_template.html`` → ``outputs/dataset/``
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

THEME_ID = "box_05"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

TEAMS = [
    "Team_Alpha", "Team_Beta", "Team_Gamma", "Team_Delta", "Team_Epsilon", "Team_Zeta",
    "Team_Eta", "Team_Theta", "Team_Iota", "Team_Kappa", "Team_Lambda", "Team_Mu", "Team_Nu",
    "Team_Xi", "Team_Omicron", "Team_Pi", "Team_Rho", "Team_Sigma", "Team_Tau", "Team_Upsilon",
    "Team_Phi", "Team_Chi", "Team_Psi", "Team_Omega", "Team_Axiom", "Team_Nexus", "Team_Vortex", "Team_Prism",
]
COMPLEXITY = ["routine", "moderate", "complex"]
DOC_BAND = ["low", "medium", "high"]
REGIMES = ["stable_fast", "stable_slow", "bimodal_split", "high_variance"]
EVENT_STAGES = ["before_system_update", "during_system_update", "after_system_update"]
S_LO, S_HI = 3.0, 180.0

MAX_ATTEMPTS = 24


def load_spec(p: Path) -> Dict[str, Any]:
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def settlement_for(rng: random.Random, team: str, cx: str) -> float:
    if team == "Team_Beta" and cx == "complex":
        return round(_clamp(rng.triangular(25.0, 120.0, 72.0), S_LO, S_HI), 1)
    if team == "Team_Beta" and cx == "routine":
        return round(_clamp(rng.triangular(S_LO, 28.0, 10.0), S_LO, S_HI), 1)
    if team == "Team_Omega":
        return round(_clamp(rng.triangular(40.0, S_HI, 95.0), S_LO, S_HI), 1)
    return round(_clamp(rng.triangular(S_LO, 75.0, 28.0), S_LO, S_HI), 1)


def pick_regime(rng: random.Random, team: str, cx: str) -> str:
    if team == "Team_Beta" and cx == "complex":
        return rng.choice(["bimodal_split", "high_variance", "stable_slow"])
    return rng.choice(REGIMES)


def select_scenario_mode(rng: random.Random, spec: Dict[str, Any]) -> str:
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    weights = [float(pol.get(m, 1.0 / len(modes))) for m in modes]
    return rng.choices(modes, weights=weights, k=1)[0]


def generate_records_attempt(spec: Dict[str, Any], seed: int, n_per_cat: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    mode = select_scenario_mode(rng, spec)
    n = max(60, n_per_cat)
    out: List[Dict[str, Any]] = []
    for team in TEAMS:
        for i in range(n):
            cx = rng.choices(COMPLEXITY, weights=[0.5, 0.35, 0.15], k=1)[0]
            days = settlement_for(rng, team, cx)
            st = rng.choice(EVENT_STAGES)
            rf = pick_regime(rng, team, cx)
            volatile = rf in ("bimodal_split", "high_variance")
            rec = {
                "record_id": f"{team}_{seed}_{i:04d}",
                "claims_team": team,
                "settlement_days": days,
                "case_complexity": cx,
                "document_count_band": rng.choice(DOC_BAND),
                "regime_flag": rf,
                "volatile_regime": volatile,
                "event_stage": st,
                "event_stage_label": st.replace("_", " ").title(),
            }
            out.append(rec)
    return out, mode


def validate(records: List[Dict[str, Any]]) -> None:
    for r in records:
        v = float(r["settlement_days"])
        if not (S_LO <= v <= S_HI):
            raise ValueError(f"settlement_days out of range: {v}")
        rf = str(r["regime_flag"])
        volatile = rf in ("bimodal_split", "high_variance")
        if bool(r["volatile_regime"]) != volatile:
            raise ValueError("volatile_regime mismatch")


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


def applied_events_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["system_update_disruption", "distribution_shift"]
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
        "variation_profile": {"seed_id": seed_label, "generator": "box_05"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": sc["group_by_field"],
            "condition": "case_complexity",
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
    ap = argparse.ArgumentParser(description="box_05 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_05_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files")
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

        records, mode = None, ""
        last_err: Optional[Exception] = None
        for attempt in range(MAX_ATTEMPTS):
            try_seed = seed_val + attempt * 31
            recs, md = generate_records_attempt(spec, try_seed, args.samples_per_category)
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
