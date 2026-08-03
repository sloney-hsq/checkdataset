#!/usr/bin/env python3
"""parallel_04 — package-driven parallel coordinates data (stdlib only).

Domain: Patient recovery profiles after orthopedic procedure.
Groups : standard_recovery | accelerated_discharge | extended_rehab
Stages : before_policy_change | during_policy_change | after_policy_change
"""

from __future__ import annotations

import argparse
import bisect
import json
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_JSON_COMPACT_SEP = (",", ":")

THEME_SLUG = "parallel_04"
CHART_TYPE = "parallel"

# Each unique patient produces one record per stage (×3).
# Patient count per seed: 60–70 (≈180–210 records).
CONFIG_COUNT_MIN = 60
CONFIG_COUNT_MAX = 70

PATHWAYS: Tuple[str, ...] = (
    "standard_recovery",
    "accelerated_discharge",
    "extended_rehab",
)
PATHWAY_PREFIX: Dict[str, str] = {
    "standard_recovery": "SR",
    "accelerated_discharge": "AD",
    "extended_rehab": "ER",
}

STAGES = ("before_policy_change", "during_policy_change", "after_policy_change")
STAGE_LABELS: Dict[str, str] = {
    "before_policy_change": "Before Policy",
    "during_policy_change": "During Policy",
    "after_policy_change": "After Policy",
}

# Matches theme_spec.series_configuration.dimensions
DIMENSION_KEYS: List[str] = [
    "mobility_gain",
    "pain_reduction",
    "medication_burden",
    "readmission_risk",
    "home_support_score",
    "therapy_adherence",
    "sleep_recovery",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "mobility_gain",      "label": "Mobility Gain",      "higher_is_better": True,  "range": [15.0, 95.0]},
    {"key": "pain_reduction",     "label": "Pain Reduction",     "higher_is_better": True,  "range": [10.0, 90.0]},
    {"key": "medication_burden",  "label": "Medication Burden",  "higher_is_better": False, "range": [1.0, 10.0]},
    {"key": "readmission_risk",   "label": "Readmission Risk",   "higher_is_better": False, "range": [0.02, 0.45]},
    {"key": "home_support_score", "label": "Home Support",       "higher_is_better": True,  "range": [20.0, 100.0]},
    {"key": "therapy_adherence",  "label": "Therapy Adherence",  "higher_is_better": True,  "range": [0.30, 0.98]},
    {"key": "sleep_recovery",     "label": "Sleep Recovery",     "higher_is_better": True,  "range": [25.0, 95.0]},
]

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)
NUMERIC_RANGES: Dict[str, Tuple[float, float]] = {m["key"]: tuple(m["range"]) for m in AXIS_META}  # type: ignore

METRIC_DIRECTIONS: Dict[str, str] = {
    "mobility_gain":      "Higher is better",
    "pain_reduction":     "Higher is better",
    "medication_burden":  "Lower is better",
    "readmission_risk":   "Lower is better",
    "home_support_score": "Higher is better",
    "therapy_adherence":  "Higher is better",
    "sleep_recovery":     "Higher is better",
}

AGE_BANDS = ("under_50", "age_50_64", "age_65_74", "age_75_plus")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


# ---------------------------------------------------------------------------
# Per-record generation
# ---------------------------------------------------------------------------

def sample_base_mobility(pathway: str, rng: random.Random) -> float:
    """Draw base mobility_gain; accelerated_discharge skews high."""
    if pathway == "accelerated_discharge":
        u = rng.random()
        if u < 0.55:
            return rng.uniform(70.0, 95.0)   # dominant high-gain cluster
        return rng.uniform(50.0, 75.0)
    if pathway == "standard_recovery":
        return rng.uniform(40.0, 88.0)
    # extended_rehab: slower improvers
    return rng.uniform(15.0, 58.0)


def build_one_record(
    rng: random.Random,
    pathway: str,
    patient_id: str,
    stage: str,
    base_mob: float,
    scenario_mode: str,
    policy_amp: float,
    age_band: str,
) -> Dict[str, Any]:
    """Build one patient × stage record with pathway-specific axis profiles."""

    mob = round(clamp(base_mob + rng.gauss(0, 2.5), *NUMERIC_RANGES["mobility_gain"]), 1)
    high_mob = mob > 80.0

    # ---- pathway-specific generation ----
    if pathway == "standard_recovery":
        pain = rng.uniform(50.0, 85.0)
        med  = rng.uniform(1.0, 5.0)
        risk = rng.uniform(0.02, 0.20)
        supp = rng.uniform(60.0, 100.0)
        adhr = rng.uniform(0.60, 0.95)
        slp  = rng.uniform(50.0, 90.0)
        # Rule: high-mob standard_recovery → robust profile (low risk, high support)
        if high_mob:
            risk = clamp(risk * 0.7, *NUMERIC_RANGES["readmission_risk"])
            supp = clamp(supp + rng.uniform(0.0, 10.0), *NUMERIC_RANGES["home_support_score"])

    elif pathway == "accelerated_discharge":
        pain = rng.uniform(40.0, 80.0)
        # Negative correlation: high mob → high burden, high risk, low support
        slope = (mob - 15.0) / 80.0           # 0..1 as mob grows
        med  = 5.0 + slope * 5.0 + rng.gauss(0, 0.6)
        risk = 0.18 + slope * 0.27 + rng.gauss(0, 0.03)
        supp = 55.0 - slope * 35.0 + rng.gauss(0, 5.0)
        adhr = rng.uniform(0.30, 0.75)
        slp  = rng.uniform(35.0, 70.0)
        # Guardrail: IF mob > 80 THEN readmission_risk > 0.25
        if high_mob:
            risk = max(risk, 0.25 + rng.uniform(0.0, 0.10))
        # 70% of high-risk (>0.30) cases in accelerated_discharge (enforced structurally)
        if rng.random() < 0.30 and risk < 0.30:
            risk += rng.uniform(0.05, 0.12)

    else:  # extended_rehab
        pain = rng.uniform(35.0, 75.0)
        med  = rng.uniform(1.0, 6.0)
        risk = rng.uniform(0.02, 0.15)        # lowest readmission_risk
        supp = rng.uniform(50.0, 90.0)
        adhr = rng.uniform(0.70, 0.98)        # highest therapy_adherence
        slp  = rng.uniform(55.0, 95.0)

    # ---- stage effects ----
    if stage == "during_policy_change" and pathway == "accelerated_discharge":
        # Amplify medication_burden and readmission_risk variance ×1.5
        med  = med  * (1.15 + 0.55 * policy_amp)
        risk = risk * (1.20 + 0.35 * policy_amp)
    elif stage == "after_policy_change":
        risk = risk * (1.03 + 0.08 * policy_amp)

    # ---- optional event perturbation ----
    if scenario_mode == "optional_event_perturbation" and stage == "during_policy_change":
        if pathway == "accelerated_discharge":
            risk = risk * rng.uniform(1.10, 1.40)
            med  = med  * rng.uniform(1.05, 1.25)

    # Clamp all to valid ranges
    rec: Dict[str, Any] = {
        "patient_id":        patient_id,
        "discharge_pathway": pathway,
        "age_band":          age_band,
        "stage_code":        stage,
        "stage_label":       STAGE_LABELS[stage],
        "mobility_gain":     round(clamp(mob,  *NUMERIC_RANGES["mobility_gain"]),      1),
        "pain_reduction":    round(clamp(pain, *NUMERIC_RANGES["pain_reduction"]),     1),
        "medication_burden": round(clamp(med,  *NUMERIC_RANGES["medication_burden"]),  2),
        "readmission_risk":  round(clamp(risk, *NUMERIC_RANGES["readmission_risk"]),   3),
        "home_support_score":round(clamp(supp, *NUMERIC_RANGES["home_support_score"]), 1),
        "therapy_adherence": round(clamp(adhr, *NUMERIC_RANGES["therapy_adherence"]),  3),
        "sleep_recovery":    round(clamp(slp,  *NUMERIC_RANGES["sleep_recovery"]),     1),
    }

    # Derived flag: fragile fast-improver (high mob + accelerated_discharge)
    rec["candidate_fragile_improver"] = bool(
        pathway == "accelerated_discharge" and rec["mobility_gain"] > 80.0
    )

    return rec


# ---------------------------------------------------------------------------
# Count allocation
# ---------------------------------------------------------------------------

def pick_pathway_counts(rng: random.Random) -> Tuple[int, int, int]:
    """Split total patients: standard 50%, accelerated 30%, extended 20%."""
    total = rng.randint(CONFIG_COUNT_MIN, CONFIG_COUNT_MAX)
    n_accel  = round(0.30 * total)
    n_extend = round(0.20 * total)
    n_std    = total - n_accel - n_extend
    return n_std, n_accel, n_extend


def parse_pathway_counts_override(
    counts_cfg: Dict[str, Any],
) -> Optional[Tuple[int, int, int]]:
    n_std    = int(counts_cfg.get("standard_recovery",    0))
    n_accel  = int(counts_cfg.get("accelerated_discharge", 0))
    n_extend = int(counts_cfg.get("extended_rehab",       0))
    total = n_std + n_accel + n_extend
    if CONFIG_COUNT_MIN <= total <= CONFIG_COUNT_MAX:
        return n_std, n_accel, n_extend
    return None


# ---------------------------------------------------------------------------
# Percentiles
# ---------------------------------------------------------------------------

def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for key in DIMENSION_KEYS:
        global_vals = sorted(float(r[key]) for r in records)
        by_path: Dict[str, List[float]] = {}
        for r in records:
            by_path.setdefault(str(r["discharge_pathway"]), []).append(float(r[key]))
        by_sorted = {p: sorted(v) for p, v in by_path.items()}
        n_g = len(global_vals)
        for r in records:
            val = float(r[key])
            g_pct = bisect.bisect_right(global_vals, val) / n_g * 100 if n_g else 0.0
            pv = by_sorted[r["discharge_pathway"]]
            p_pct = bisect.bisect_right(pv, val) / len(pv) * 100 if pv else 0.0
            r.setdefault("percentiles_within_pathway", {})[key] = round(p_pct, 1)
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)


# ---------------------------------------------------------------------------
# build_records
# ---------------------------------------------------------------------------

def pick_scenario_mode(rng: random.Random, theme_spec: Dict[str, Any]) -> str:
    sp = theme_spec.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or ["baseline_profile_comparison"])
    priors = sp.get("mode_priors") or {}
    if priors:
        items = [m for m in modes if m in priors]
        ws = [float(priors.get(m, 0.1)) for m in items]
        t = sum(ws) or 1.0
        u = rng.random() * t
        acc = 0.0
        for m, w in zip(items, ws):
            acc += w
            if u <= acc:
                return m
        return items[-1]
    return modes[rng.randrange(0, len(modes))]


def build_records(
    rng: random.Random,
    theme_spec: Dict[str, Any],
    profile: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str]:
    scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))
    policy_amp = 0.35 + float(profile.get("event_strength_jitter") or 0.0)
    policy_amp = clamp(policy_amp, 0.25, 1.15)

    counts_cfg = profile.get("configs_per_pathway")
    if isinstance(counts_cfg, dict) and counts_cfg:
        parsed = parse_pathway_counts_override(counts_cfg)
        n_std, n_accel, n_extend = parsed if parsed else pick_pathway_counts(rng)
    else:
        n_std, n_accel, n_extend = pick_pathway_counts(rng)

    records: List[Dict[str, Any]] = []
    pathway_patient_counts = [
        (PATHWAYS[0], n_std),
        (PATHWAYS[1], n_accel),
        (PATHWAYS[2], n_extend),
    ]

    for pathway, n in pathway_patient_counts:
        pfx = PATHWAY_PREFIX[pathway]
        for i in range(1, n + 1):
            patient_id = f"{pfx}_{i:04d}"
            base_mob   = sample_base_mobility(pathway, rng)
            age_band   = AGE_BANDS[rng.randrange(len(AGE_BANDS))]
            for stage in STAGES:
                records.append(
                    build_one_record(
                        rng, pathway, patient_id, stage,
                        base_mob, scenario_mode, policy_amp, age_band,
                    )
                )

    enrich_percentiles(records)
    return records, scenario_mode


# ---------------------------------------------------------------------------
# Story metadata / validation
# ---------------------------------------------------------------------------

def compute_story_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_path: Dict[str, List[Dict[str, Any]]] = {p: [] for p in PATHWAYS}
    for r in records:
        by_path.setdefault(str(r["discharge_pathway"]), []).append(r)

    def mean_for(pathway: str, key: str) -> float:
        rows = by_path.get(pathway, [])
        if not rows:
            return 0.0
        return float(statistics.fmean(float(x[key]) for x in rows))

    # Fragile high-mobility patients
    fragile = [
        r for r in records
        if r["discharge_pathway"] == "accelerated_discharge"
        and float(r["mobility_gain"]) > 80.0
        and float(r["readmission_risk"]) > 0.25
    ]

    # High-risk count per pathway
    hi_risk_accel = sum(
        1 for r in records
        if r["discharge_pathway"] == "accelerated_discharge" and float(r["readmission_risk"]) > 0.30
    )
    hi_risk_total = sum(1 for r in records if float(r["readmission_risk"]) > 0.30)
    hi_risk_accel_pct = round(hi_risk_accel / max(hi_risk_total, 1) * 100, 1)

    # Robust high-mob standard_recovery
    robust = [
        r for r in records
        if r["discharge_pathway"] == "standard_recovery"
        and float(r["mobility_gain"]) > 80.0
        and float(r["readmission_risk"]) < 0.20
        and float(r["home_support_score"]) > 60.0
    ]

    n_patients = len(records) // 3 if len(records) % 3 == 0 else 0

    return {
        "record_count": len(records),
        "patient_count": n_patients,
        "visible_leader_pathway": "accelerated_discharge",
        "hidden_robust_pathway": "standard_recovery",
        "safest_pathway": "extended_rehab",
        "fragile_fast_improver_count": len(fragile),
        "robust_high_mob_standard_count": len(robust),
        "hi_risk_accel_pct_of_all_hi_risk": hi_risk_accel_pct,
        "mean_mobility_gain": {
            p: round(mean_for(p, "mobility_gain"), 2) for p in PATHWAYS
        },
        "mean_readmission_risk": {
            p: round(mean_for(p, "readmission_risk"), 4) for p in PATHWAYS
        },
        "mean_home_support_score": {
            p: round(mean_for(p, "home_support_score"), 2) for p in PATHWAYS
        },
        "mean_therapy_adherence": {
            p: round(mean_for(p, "therapy_adherence"), 4) for p in PATHWAYS
        },
        "mobility_gain_threshold": 80.0,
        "readmission_risk_hi_threshold": 0.30,
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n_rec = len(records)

    if n_rec % 3 != 0:
        errs.append(f"record_count {n_rec} not divisible by 3")
    n_patients = n_rec // 3
    if n_patients < CONFIG_COUNT_MIN or n_patients > CONFIG_COUNT_MAX:
        errs.append(f"patient_count {n_patients} not in [{CONFIG_COUNT_MIN}, {CONFIG_COUNT_MAX}]")

    # Pathway record counts
    for pth in PATHWAYS:
        c = sum(1 for r in records if r["discharge_pathway"] == pth)
        if c < 3:
            errs.append(f"{pth} has only {c} records")

    for r in records:
        path = str(r["discharge_pathway"])
        mob  = float(r["mobility_gain"])
        risk = float(r["readmission_risk"])

        # Rule: accel_discharge + high mob → risk > 0.25
        if path == "accelerated_discharge" and mob > 80.0 and risk < 0.20:
            errs.append(
                f"fragile rule violated: {r['patient_id']} mob={mob:.1f} risk={risk:.3f}"
            )

        # Range checks
        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo - 1e-6 or v > hi + 1e-6:
                errs.append(f"{r['patient_id']} {k}={v} out of range [{lo}, {hi}]")

    # Cross-pathway: accelerated_discharge should lead mobility_gain on average
    by_path_mob: Dict[str, List[float]] = {}
    for r in records:
        by_path_mob.setdefault(str(r["discharge_pathway"]), []).append(float(r["mobility_gain"]))
    if "accelerated_discharge" in by_path_mob and "standard_recovery" in by_path_mob:
        mean_accel = statistics.fmean(by_path_mob["accelerated_discharge"])
        mean_std   = statistics.fmean(by_path_mob["standard_recovery"])
        if mean_accel <= mean_std:
            errs.append(
                f"accelerated_discharge should lead mobility_gain vs standard_recovery "
                f"(accel={mean_accel:.2f}, std={mean_std:.2f})"
            )

    # Extended_rehab should have lowest mean readmission_risk
    if "extended_rehab" in by_path_mob:
        by_risk: Dict[str, List[float]] = {}
        for r in records:
            by_risk.setdefault(str(r["discharge_pathway"]), []).append(float(r["readmission_risk"]))
        mean_risks = {p: statistics.fmean(v) for p, v in by_risk.items() if v}
        if "extended_rehab" in mean_risks:
            if not all(
                mean_risks["extended_rehab"] <= mean_risks.get(p, 999)
                for p in ("standard_recovery", "accelerated_discharge")
            ):
                errs.append(
                    f"extended_rehab should have lowest readmission_risk "
                    f"(risks={mean_risks})"
                )

    return errs


# ---------------------------------------------------------------------------
# Output payload
# ---------------------------------------------------------------------------

def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field":    str(sc.get("group_by_field") or "discharge_pathway"),
        "id_field":          str(sc.get("id_field") or "patient_id"),
        "dimension_fields":  list(sc.get("dimensions") or DIMENSION_KEYS),
        "tooltip_contract":  ts.get("tooltip_contract"),
    }


def build_output_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    scenario_mode: str,
    profile: Dict[str, Any],
    derived_seed: int,
    instance_id: str,
    story: Dict[str, Any],
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    theme_id = str(theme.get("theme_id") or THEME_SLUG)
    title    = str(theme.get("title") or "Parallel coordinates")
    scenario = str(theme.get("scenario") or "")
    tensions = list(theme.get("analysis_tensions") or [])

    variation_profile = {
        "seed_id":      profile.get("seed_id"),
        "derived_seed": derived_seed,
        "scenario_mode": scenario_mode,
    }

    return {
        "instance_id":    instance_id,
        "theme_id":       theme_id,
        "chart_type":     str(package.get("chart_type") or CHART_TYPE),
        "chart_slug":     str(package.get("theme_package_id") or THEME_SLUG),
        "title":          title,
        "scenario":       scenario,
        "analysis_tensions": tensions,
        "scenario_mode":  scenario_mode,
        "seed_id":        str(profile.get("seed_id", "")),
        "derived_seed":   int(derived_seed),
        "variation_profile": variation_profile,
        "applied_mechanisms": [
            "subgroup_pathway_divergence",
            "cross_axis_tradeoff",
            "bottleneck_dimension",
            "minority_profile_signal",
        ],
        "applied_events": [
            {"type": "policy_length_of_stay_change", "stage": "during_policy_change",
             "targets": ["accelerated_discharge"]}
        ],
        "field_roles":        build_field_roles(package),
        "story_metadata":     story,
        "axis_meta":          AXIS_META,
        "default_axis_order": DEFAULT_AXIS_ORDER,
        "metric_directions":  METRIC_DIRECTIONS,
        "payload":            {"kind": "tabular", "records": records},
    }


# ---------------------------------------------------------------------------
# JSON writer (streaming for large payloads)
# ---------------------------------------------------------------------------

def write_dataset_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pl = payload.get("payload") or {}
    records = pl.get("records")
    if not isinstance(records, list):
        with path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=_JSON_COMPACT_SEP)
        return

    meta = {k: v for k, v in payload.items() if k != "payload"}
    kind = pl.get("kind", "tabular")
    with path.open("w", encoding="utf-8") as f:
        f.write("{")
        first = True
        for key, val in meta.items():
            if not first:
                f.write(",")
            first = False
            f.write(json.dumps(key, ensure_ascii=False))
            f.write(":")
            f.write(json.dumps(val, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
        f.write(',"payload":{"kind":')
        f.write(json.dumps(kind, ensure_ascii=False))
        f.write(',"records":[\n')
        last = len(records) - 1
        for i, row in enumerate(records):
            f.write(json.dumps(row, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
            if i != last:
                f.write(",")
            f.write("\n")
        f.write("]}}\n")


# ---------------------------------------------------------------------------
# Seed profiles
# ---------------------------------------------------------------------------

def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (
        sp.get("recommended_seed_list")
        or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
    )]
    sp0    = (package.get("theme_spec") or {}).get("sampling_policy") or {}
    modes  = list(sp0.get("scenario_modes") or ["baseline_profile_comparison"])
    profiles: List[Dict[str, Any]] = []
    for i, ds in enumerate(seeds[: max(10, len(seeds))]):
        profiles.append({
            "seed_id":              f"seed_{i + 1:02d}",
            "derived_seed":         ds,
            "scenario_mode":        modes[i % len(modes)],
            "event_strength_jitter": (i % 7) * 0.07,
        })
    return profiles[:10] if len(profiles) >= 10 else profiles


def build_seed_json_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    sid = str(seed_id or "").strip()
    m = re.match(r"^seed_?(\d+)$", sid, re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", sid).strip("_")
    if safe:
        return f"{theme_slug}_{safe}.json"
    return f"{theme_slug}_seed{ordinal:02d}.json"


# ---------------------------------------------------------------------------
# generate_one
# ---------------------------------------------------------------------------

def generate_one(
    package: Dict[str, Any],
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 24,
) -> Dict[str, Any]:
    derived_seed = int(profile.get("derived_seed") or 101)
    last_err: Optional[Exception] = None
    theme_spec = package.get("theme_spec") or {}

    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 9973)
        records, scenario_mode = build_records(rng, theme_spec, profile)
        story = compute_story_metadata(records)
        errs  = validate_records(records)
        if errs:
            last_err = RuntimeError("; ".join(errs[:6]))
            continue

        slug        = str(package.get("theme_package_id") or THEME_SLUG)
        instance_id = f"{slug}_{profile.get('seed_id', 's')}_{int(instance_index):04d}"
        return build_output_payload(
            package, records, scenario_mode, profile,
            derived_seed, instance_id, story,
        )

    raise RuntimeError(f"failed after {max_attempts} attempts: {last_err}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(
        description="parallel_04: package-driven data generator (patient recovery)",
    )
    ap.add_argument("--package",        type=str,  default=None)
    ap.add_argument("--output",         type=str,  default=None)
    ap.add_argument("--seed",           type=int,  default=None)
    ap.add_argument("--count",          type=int,  default=1)
    ap.add_argument("--instance-index", type=int,  default=0)
    ap.add_argument("--overwrite",      action="store_true")
    ap.add_argument("--seed-plan",      action="store_true",
                    help="Generate all 10 seed profiles from package")
    args = ap.parse_args()

    root     = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_04_package_re.json"
    package  = load_spec(pkg_path)
    profiles = build_seed_profiles(package)

    base_seed = int(args.seed) if args.seed is not None else int(profiles[0].get("derived_seed") or 101)

    if args.seed_plan:
        run_profiles = profiles
    else:
        n = max(1, int(args.count))
        if n <= len(profiles):
            run_profiles = profiles[:n]
        else:
            run_profiles = []
            for i in range(n):
                p = dict(profiles[i % len(profiles)])
                p["seed_id"]      = f"seed_{i + 1:02d}"
                p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)

    out_arg    = Path(args.output) if args.output else None
    theme_slug = str(package.get("theme_package_id") or THEME_SLUG)

    if args.seed_plan or int(args.count) > 1:
        out_dir = (
            out_arg
            if out_arg and out_arg.suffix.lower() != ".json"
            else root / "outputs" / "data_json"
        )
        if out_arg and out_arg.suffix.lower() == ".json":
            out_dir = out_arg.parent
    else:
        out_dir = root / "outputs" / "data_json"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i, prof in enumerate(run_profiles):
        if args.seed_plan:
            prof = dict(prof)
            if args.seed is not None:
                prof["derived_seed"] = base_seed + i * 17
        idx     = int(args.instance_index) + i
        payload = generate_one(package, prof, idx)
        fname   = build_seed_json_filename(theme_slug, str(prof.get("seed_id", "")), idx + 1)
        target  = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing to overwrite: {target}")
        write_dataset_json(target, payload)
        print(f"[ok] wrote {target}")


if __name__ == "__main__":
    try:
        main()
    except FileExistsError as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
