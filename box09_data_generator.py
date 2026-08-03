#!/usr/bin/env python3
"""
box_09 — fabrication recipe yield loss (zzz_box_09_package_re.json).
Recipe_Alpha: tight aggregate box + catastrophic tail in humidity_crossover.
Recipe_Charlie: zero extremes, tail-safe.

Outputs: outputs/data_json/<theme_id>_seedNN.json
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

THEME_ID = "box_09"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

RECIPES = [
    "Recipe_Alpha", "Recipe_Beta", "Recipe_Charlie", "Recipe_Delta", "Recipe_Epsilon", "Recipe_Zeta",
    "Recipe_Eta", "Recipe_Theta", "Recipe_Iota", "Recipe_Kappa", "Recipe_Lambda", "Recipe_Mu", "Recipe_Nu",
    "Recipe_Xi", "Recipe_Omicron", "Recipe_Pi", "Recipe_Rho", "Recipe_Sigma", "Recipe_Tau", "Recipe_Upsilon",
    "Recipe_Phi", "Recipe_Chi", "Recipe_Psi", "Recipe_Omega", "Recipe_Aleph", "Recipe_Betel", "Recipe_Gimel", "Recipe_Dalet",
]
CHAMBERS = ["standard_dry", "standard_humid", "humidity_crossover", "maintenance_mode"]
PHASES = ["before_event_1", "in_event_1", "after_event_1"]
Y_LO, Y_HI = 0.5, 95.0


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


def _tukey_outliers(vals: Sequence[float]) -> List[float]:
    if len(vals) < 4:
        return []
    q1, q3 = _pct(vals, 25), _pct(vals, 75)
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return [v for v in vals if v < lo or v > hi]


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
        return ["outlier_burst", "distribution_shift"]
    return []


def sync_row_derivatives(row: Dict[str, Any]) -> None:
    y = float(row["yield_loss_pct"])
    row["humidity_cross_flag"] = row["chamber_condition"] == "humidity_crossover"
    row["extreme_flag"] = y > 85.0
    row["catastrophic_loss_flag"] = row["extreme_flag"] and row["chamber_condition"] == "humidity_crossover"


def apply_outlier_flags(records: List[Dict[str, Any]]) -> None:
    by_recipe: Dict[str, List[float]] = {}
    for r in records:
        by_recipe.setdefault(str(r["fabrication_recipe"]), []).append(float(r["yield_loss_pct"]))
    for r in records:
        rid = str(r["fabrication_recipe"])
        vals = by_recipe.get(rid, [])
        tu = _tukey_outliers(vals)
        y = float(r["yield_loss_pct"])
        r["outlier_flag"] = y in tu or (y in tu if len(tu) else False)
        # Tukey: membership in outlier set
        q1, q3 = _pct(vals, 25), _pct(vals, 75)
        iq = q3 - q1
        lo, hi = q1 - 1.5 * iq, q3 + 1.5 * iq
        r["outlier_flag"] = y < lo or y > hi


def build_alpha_chamber_order(rng: random.Random, n: int) -> List[str]:
    """At least 15 humidity_crossover; total n."""
    base = (
        ["standard_dry"] * max(14, n // 5)
        + ["standard_humid"] * max(14, n // 5)
        + ["maintenance_mode"] * max(14, n // 5)
        + ["humidity_crossover"] * max(22, n // 3)
    )
    while len(base) < n:
        base.append(rng.choice(CHAMBERS))
    rng.shuffle(base)
    return base[:n]


def sample_charlie(
    rng: random.Random,
    mode: str,
) -> float:
    """Tail-safe: max < 70; median slightly above Alpha aggregate (~4–5%)."""
    mu = 4.35 + rng.uniform(-0.25, 0.35)
    if mode == "tail_risk_stress" and rng.random() < 0.08:
        v = rng.uniform(28.0, 48.0)
    else:
        v = rng.gauss(mu, 1.95)
    return round(_clamp(v, Y_LO, 69.5), 2)


def sample_other_recipe(rng: random.Random, recipe: str, chamber: str, mode: str) -> float:
    """Non-Alpha/Charlie: moderate spread, no Alpha-level extremes."""
    base = 8.0 + (hash(recipe) % 7) * 0.4
    sig = 5.0 if mode == "spread_divergence" else 3.5
    v = rng.gauss(base + (0.4 if chamber == "humidity_crossover" else 0), sig)
    if rng.random() < 0.03 and chamber == "humidity_crossover":
        v = max(v, rng.uniform(40.0, 78.0))
    return round(_clamp(v, Y_LO, min(88.0, Y_HI)), 2)


def generate_records(
    spec: Dict[str, Any],
    seed: int,
    n_per_cat: int,
) -> Tuple[List[Dict[str, Any]], str, int]:
    rng = random.Random(seed)
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    mode = rng.choices(modes, weights=[pol[m] for m in modes], k=1)[0]
    if seed % 11 == 0 and "optional_event_perturbation" in modes:
        mode = "optional_event_perturbation"

    # Need enough body rows that Q3 (75th pct) stays in the tight body; else IQR explodes
    n = max(72, n_per_cat)
    cata_target = 12 + (seed % 7)  # 12–18 inclusive
    max_cata = max(12, n - int((n - 1) * 0.75) - 1)
    if cata_target > max_cata:
        cata_target = max_cata

    records: List[Dict[str, Any]] = []
    alpha_order = build_alpha_chamber_order(rng, n)

    for recipe in RECIPES:
        cata_left = cata_target if recipe == "Recipe_Alpha" else 0
        for i in range(n):
            if recipe == "Recipe_Alpha":
                ch = alpha_order[i]
            else:
                ch = rng.choice(CHAMBERS)

            ph = rng.choice(PHASES)
            if mode == "optional_event_perturbation" and rng.random() < 0.45:
                ph = "in_event_1"

            if recipe == "Recipe_Alpha":
                if ch == "humidity_crossover" and cata_left > 0:
                    y = round(_clamp(rng.uniform(86.0, Y_HI), Y_LO, Y_HI), 2)
                    cata_left -= 1
                else:
                    # Tight body so aggregate median stays lowest despite 12–18 tail points
                    if ch == "humidity_crossover":
                        y = round(_clamp(rng.triangular(Y_LO + 0.2, 8.0, 2.9), Y_LO, 84.0), 2)
                    else:
                        y = round(_clamp(rng.triangular(Y_LO + 0.2, 7.0, 2.85), Y_LO, 84.0), 2)
                if mode == "tail_risk_stress" and ch == "humidity_crossover" and rng.random() < 0.06:
                    y = round(_clamp(rng.uniform(86.0, Y_HI), Y_LO, Y_HI), 2)
            elif recipe == "Recipe_Charlie":
                y = sample_charlie(rng, mode)
            else:
                y = sample_other_recipe(rng, recipe, ch, mode)

            rec = {
                "record_id": f"{recipe}_{seed}_{i:04d}",
                "fabrication_recipe": recipe,
                "yield_loss_pct": y,
                "chamber_condition": ch,
                "humidity_cross_flag": ch == "humidity_crossover",
                "batch_phase": ph,
                "batch_phase_label": ph.replace("_", " ").title(),
            }
            sync_row_derivatives(rec)
            records.append(rec)

    apply_outlier_flags(records)
    return records, mode, seed


def validate(records: List[Dict[str, Any]]) -> None:
    for r in records:
        v = float(r["yield_loss_pct"])
        if not (Y_LO <= v <= Y_HI):
            raise ValueError(f"yield_loss_pct out of range: {v}")
        if r["humidity_cross_flag"] != (r["chamber_condition"] == "humidity_crossover"):
            raise ValueError("humidity_cross_flag mismatch")
        if r["catastrophic_loss_flag"] != (r["extreme_flag"] and r["chamber_condition"] == "humidity_crossover"):
            raise ValueError("catastrophic_loss_flag mismatch")

    def vals_for(recipe: str) -> List[float]:
        return [float(x["yield_loss_pct"]) for x in records if x["fabrication_recipe"] == recipe]

    by_recipe: Dict[str, List[float]] = {}
    for r in records:
        by_recipe.setdefault(str(r["fabrication_recipe"]), []).append(float(r["yield_loss_pct"]))

    a = vals_for("Recipe_Alpha")
    c = vals_for("Recipe_Charlie")
    if not a or not c:
        raise ValueError("missing Alpha / Charlie")

    med_a, med_c = _median(a), _median(c)
    if med_a >= med_c:
        raise ValueError(f"Alpha median must be < Charlie median: {med_a} >= {med_c}")

    iqr_a, iqr_c = _iqr(a), _iqr(c)
    if iqr_a >= iqr_c:
        raise ValueError(f"Alpha IQR must be < Charlie IQR: {iqr_a} >= {iqr_c}")

    if max(c) >= 70.0:
        raise ValueError("Charlie max must be < 70%")

    alpha_ext = [r for r in records if r["fabrication_recipe"] == "Recipe_Alpha" and float(r["yield_loss_pct"]) > 85.0]
    if len(alpha_ext) < 12:
        raise ValueError(f"Alpha catastrophic count (yield>85) must be >= 12, got {len(alpha_ext)}")

    alpha_cross = [r for r in alpha_ext if r["chamber_condition"] == "humidity_crossover"]
    if len(alpha_cross) / len(alpha_ext) < 0.80:
        raise ValueError(">=80% of Alpha yield>85 must be in humidity_crossover")

    alpha_dry = [r for r in records if r["fabrication_recipe"] == "Recipe_Alpha" and r["chamber_condition"] == "standard_dry"]
    if any(float(r["yield_loss_pct"]) > 85.0 for r in alpha_dry):
        raise ValueError("Alpha standard_dry must have zero yield>85")

    alpha_cross_n = sum(
        1 for r in records if r["fabrication_recipe"] == "Recipe_Alpha" and r["chamber_condition"] == "humidity_crossover"
    )
    if alpha_cross_n < 15:
        raise ValueError("Recipe_Alpha humidity_crossover samples must be >= 15")

    medians = [(rp, _median(vs)) for rp, vs in by_recipe.items()]
    medians.sort(key=lambda x: x[1])
    if medians[0][0] != "Recipe_Alpha":
        raise ValueError("Recipe_Alpha must rank #1 by median")

    # Alpha max > Charlie max (fragile leader)
    if max(a) <= max(c):
        raise ValueError("Alpha max must exceed Charlie max (tail risk)")


def story_metadata(
    records: List[Dict[str, Any]],
    scenario_mode: str,
    derived_seed: int,
    rng_seed_used: Optional[int],
) -> Dict[str, Any]:
    def vals(recipe: str) -> List[float]:
        return [float(r["yield_loss_pct"]) for r in records if r["fabrication_recipe"] == recipe]

    a, c = vals("Recipe_Alpha"), vals("Recipe_Charlie")
    alpha_ext = [r for r in records if r["fabrication_recipe"] == "Recipe_Alpha" and float(r["yield_loss_pct"]) > 85.0]
    cross_cata = [r for r in alpha_ext if r["chamber_condition"] == "humidity_crossover"]
    return {
        "scenario_mode": scenario_mode,
        "derived_seed": derived_seed,
        "rng_effective_seed": rng_seed_used if rng_seed_used is not None else derived_seed,
        "alpha_median": round(_median(a), 2),
        "charlie_median": round(_median(c), 2),
        "alpha_iqr": round(_iqr(a), 2),
        "charlie_iqr": round(_iqr(c), 2),
        "alpha_max": round(max(a), 2),
        "charlie_max": round(max(c), 2),
        "alpha_yield_over_85_count": len(alpha_ext),
        "alpha_yield_over_85_in_humidity_crossover": len(cross_cata),
        "hidden_pattern": "Alpha tight aggregate box but catastrophic tail in humidity_crossover; Charlie tail-safe",
    }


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
    rng_seed_used: Optional[int] = None,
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
        "variation_profile": {"seed_id": seed_label, "generator": "box_09"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": sc["group_by_field"],
            "condition": "batch_phase",
            "chamber_filter_field": "chamber_condition",
        },
        "story_metadata": story_metadata(records, scenario_mode, derived_seed, rng_seed_used),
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
    ap = argparse.ArgumentParser(description="box_09 data generator (fabrication recipe yield loss)")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_09_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="Number of seed files (uses recommended list when count<=10)")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="Emit all recommended seeds to outputs/data_json/<theme_id>_seedNN.json",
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

        last_err: Optional[Exception] = None
        for attempt in range(16):
            try:
                rng_seed = seed_val + attempt * 7919
                recs, mode, used_seed = generate_records(spec, rng_seed, args.samples_per_category)
                validate(recs)
                instance_id_str = f"{theme_id}_seed{ordinal:02d}"
                emit(
                    spec,
                    recs,
                    mode,
                    meta_idx,
                    out_path,
                    args.overwrite,
                    instance_id_override=instance_id_str,
                    seed_id_meta=seed_label,
                    derived_seed=seed_val,
                    rng_seed_used=used_seed,
                )
                print(f"[ok] wrote {len(recs)} records -> {out_path} (mode={mode}, attempt={attempt})")
                last_err = None
                break
            except Exception as e:
                last_err = e
        if last_err is not None:
            print(f"[error] seed={seed_val} failed after retries: {last_err}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
