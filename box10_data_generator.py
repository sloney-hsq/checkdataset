#!/usr/bin/env python3
"""
box_10 — tutoring_model × score_gain × readiness_band (zzz_box_10_package_re.json).

输出：``outputs/data_json/{theme_id}_seedNN.json``
HTML/QA：``box10_html_qa_generator.py`` → ``outputs/dataset/``

不变量（package / generator_enhancement_contract）：
- Model_Beta 全体 score_gain 中位数在 28 个模型中排名第 1
- underprepared 子群中 Model_Beta 的下四分位在「自下而上」排名的后 5 名内；
  Model_Delta 的下四分位在「自上而下」的前 3 名内
- Beta 的 underprepared Q1 比 Delta 低至少 25
- 每模型总样本 >= 60；underprepared 占比 >= 15%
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

THEME_ID = "box_10"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

MODELS = [
    "Model_Alpha",
    "Model_Beta",
    "Model_Gamma",
    "Model_Delta",
    "Model_Epsilon",
    "Model_Zeta",
    "Model_Eta",
    "Model_Theta",
    "Model_Iota",
    "Model_Kappa",
    "Model_Lambda",
    "Model_Mu",
    "Model_Nu",
    "Model_Xi",
    "Model_Omicron",
    "Model_Pi",
    "Model_Rho",
    "Model_Sigma",
    "Model_Tau",
    "Model_Upsilon",
    "Model_Phi",
    "Model_Chi",
    "Model_Psi",
    "Model_Omega",
    "Model_Ace",
    "Model_Bolt",
    "Model_Core",
    "Model_Drive",
]
READINESS = ["underprepared", "developing", "proficient", "advanced"]
SUBJECTS = ["mathematics", "literacy", "science", "integrated"]
G_LO, G_HI = -15.0, 95.0

MAX_ATTEMPTS = 24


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


def gains_for_model(records: List[Dict[str, Any]], model: str) -> List[float]:
    return [float(r["score_gain"]) for r in records if str(r.get("tutoring_model")) == model]


def gains_model_band(records: List[Dict[str, Any]], model: str, band: str) -> List[float]:
    return [
        float(r["score_gain"])
        for r in records
        if str(r.get("tutoring_model")) == model and str(r.get("readiness_band")) == band
    ]


def select_scenario_mode(rng: random.Random, spec: Dict[str, Any]) -> str:
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    weights = [float(pol.get(m, 1.0 / len(modes))) for m in modes]
    return rng.choices(modes, weights=weights, k=1)[0]


def _band_counts(rng: random.Random, total: int) -> Dict[str, int]:
    """At least 15% underprepared; sum == total."""
    min_u = max(1, int(total * 0.15 + 0.999))
    u = min_u + rng.randint(0, max(0, total // 5 - min_u))
    u = min(u, total - 3)
    rest = total - u
    a = rest // 3
    b = rest // 3
    c = rest - a - b
    dev, prof, adv = a, b, c
    if rng.random() < 0.5:
        dev, prof, adv = prof, dev, adv
    return {
        "underprepared": u,
        "developing": dev,
        "proficient": prof,
        "advanced": adv,
    }


def _sample_gain(
    rng: random.Random,
    model: str,
    band: str,
    mode: str,
    seed_noise: int,
) -> float:
    """Heuristic distributions: Beta high aggregate median + bad underprepared tail; Delta stable."""
    if model == "Model_Beta":
        if band == "underprepared":
            if mode == "tail_risk_stress" and rng.random() < 0.45:
                v = rng.uniform(G_LO, 12.0)
            else:
                v = rng.triangular(G_LO + 2, 38.0, 6.0)
            if mode == "subgroup_variability_reversal" and rng.random() < 0.12:
                v = min(v, rng.uniform(G_LO, 5.0))
        elif band == "developing":
            v = rng.triangular(18.0, 88.0, 52.0)
        else:
            v = rng.triangular(42.0, G_HI - 2, 68.0 + (seed_noise % 7))
        return round(_clamp(v, G_LO, G_HI), 1)

    if model == "Model_Delta":
        if band == "underprepared":
            v = rng.triangular(22.0, 62.0, 40.0 + (seed_noise % 5))
        else:
            v = rng.triangular(30.0, 85.0, 55.0)
        return round(_clamp(v, G_LO, G_HI), 1)

    if model == "Model_Gamma" and band == "underprepared" and mode in ("tail_risk_stress", "optional_event_perturbation"):
        if rng.random() < 0.18:
            return round(_clamp(rng.uniform(G_LO, 8.0), G_LO, G_HI), 1)

    base = 22.0 + (hash(model) % 40) * 0.35 + rng.gauss(0, 2.5)
    if band == "underprepared":
        v = rng.triangular(G_LO + 4, 55.0, base * 0.6)
    elif band == "developing":
        v = rng.triangular(12.0, 72.0, base)
    elif band == "proficient":
        v = rng.triangular(18.0, 80.0, base + 6)
    else:
        v = rng.triangular(20.0, G_HI - 4, base + 10)

    if model in MODELS[-5:]:
        v += rng.uniform(-30.0, 30.0)
        v += rng.gauss(0, 12.0)
        if mode == "spread_divergence":
            v += rng.uniform(-10.0, 10.0)
    return round(_clamp(v, G_LO, G_HI), 1)


def generate_records_attempt(spec: Dict[str, Any], seed: int, n_per_model: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    mode = select_scenario_mode(rng, spec)
    n = max(60, n_per_model)
    records: List[Dict[str, Any]] = []
    for mi, mdl in enumerate(MODELS):
        counts = _band_counts(rng, n)
        idx = 0
        for band in READINESS:
            for _ in range(counts[band]):
                g = _sample_gain(rng, mdl, band, mode, seed + mi * 17 + idx)
                if mode == "optional_event_perturbation" and band == "underprepared" and rng.random() < 0.08:
                    g = round(_clamp(g - rng.uniform(4.0, 18.0), G_LO, G_HI), 1)
                rec = {
                    "record_id": f"{mdl}_{seed}_{band}_{idx:04d}",
                    "tutoring_model": mdl,
                    "score_gain": g,
                    "readiness_band": band,
                    "subject_track": rng.choice(SUBJECTS),
                    "regression_flag": g < 0,
                    "readiness_stage": band,
                    "readiness_stage_label": band.replace("_", " ").title(),
                }
                records.append(rec)
                idx += 1
    return records, mode


def validate(records: List[Dict[str, Any]]) -> None:
    for r in records:
        v = float(r["score_gain"])
        if not (G_LO <= v <= G_HI):
            raise ValueError(f"score_gain out of range: {v}")
        if bool(r["regression_flag"]) != (v < 0):
            raise ValueError("regression_flag mismatch")

    by_model: Dict[str, List[float]] = {}
    for r in records:
        by_model.setdefault(str(r["tutoring_model"]), []).append(float(r["score_gain"]))

    for m in MODELS:
        if len(by_model.get(m, [])) < 60:
            raise ValueError(f"model {m} < 60 rows")
        present_bands = {str(r["readiness_band"]) for r in records if str(r["tutoring_model"]) == m}
        if len(present_bands.intersection(READINESS)) != 4:
            raise ValueError(f"model {m} must contain all 4 readiness bands")
        u = [float(r["score_gain"]) for r in records if r["tutoring_model"] == m and r["readiness_band"] == "underprepared"]
        if len(u) < int(60 * 0.15):
            raise ValueError("underprepared share too low")

    medians = {m: _median(by_model[m]) for m in MODELS}
    order_med = sorted(MODELS, key=lambda x: medians[x], reverse=True)
    if order_med[0] != "Model_Beta":
        raise ValueError("Model_Beta must rank 1 by aggregate median")

    q1_under: Dict[str, float] = {}
    for m in MODELS:
        vals = gains_model_band(records, m, "underprepared")
        q1_under[m] = _pct(vals, 25)

    asc = sorted(MODELS, key=lambda x: q1_under[x])
    if asc.index("Model_Beta") > 4:
        raise ValueError("Model_Beta Q1 not in bottom-5 underprepared")

    desc = sorted(MODELS, key=lambda x: q1_under[x], reverse=True)
    if desc.index("Model_Delta") > 2:
        raise ValueError("Model_Delta Q1 not in top-3 underprepared")

    if q1_under["Model_Delta"] - q1_under["Model_Beta"] < 25.0:
        raise ValueError("Beta vs Delta underprepared Q1 gap < 25")

    # Guardrail: last 5 models (spread_divergence cohort) vs median IQR of the other 23
    iqr_body = [_iqr(gains_for_model(records, m)) for m in MODELS[:-5]]
    med_body = _median(iqr_body)
    wide_tail = [m for m in MODELS[-5:] if _iqr(gains_for_model(records, m)) >= med_body * 1.25]
    if len(wide_tail) < 5:
        raise ValueError("need last 5 models IQR >= 125% of median IQR among first 23 models")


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
        return ["readiness_composition_shift", "distribution_shift"]
    if mode == "tail_risk_stress":
        return ["outlier_burst"]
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
        "variation_profile": {"seed_id": seed_label, "generator": "box_10"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": sc["group_by_field"],
            "condition": "readiness_band",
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
    ap = argparse.ArgumentParser(description="box_10 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_10_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Emit all recommended seeds to outputs/data_json/<theme>_seedNN.json",
    )
    ap.add_argument("--samples-per-category", type=int, default=68)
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
