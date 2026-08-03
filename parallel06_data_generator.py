#!/usr/bin/env python3
"""parallel_06 — package-driven parallel coordinates (loan portfolios), stdlib only."""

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

THEME_SLUG = "parallel_06"
CHART_TYPE = "parallel"

# Branch-quarter × 3 rate-shock stages → total records in [120, 150].
PLOT_COUNT_MIN = 40
PLOT_COUNT_MAX = 50

REGIMES: Tuple[str, ...] = (
    "resilient_partner",
    "loosened_screening",
    "balanced_standard",
    "conservative_tight",
)

REGIME_PREFIX = {
    "resilient_partner": "RP",
    "loosened_screening": "LS",
    "balanced_standard": "BS",
    "conservative_tight": "CT",
}

STAGES = ("before_rate_shock", "in_rate_shock", "after_rate_shock")
STAGE_LABELS = {
    "before_rate_shock": "Before Rate Shock",
    "in_rate_shock": "During Rate Shock",
    "after_rate_shock": "After Rate Shock",
}

REGIONS = ("north_corridor", "south_valley", "eastMetro", "west_hills", "central_hub")

DIMENSION_KEYS: List[str] = [
    "approval_rate",
    "booked_volume",
    "average_margin",
    "delinquency_90d",
    "restructuring_rate",
    "collateral_quality",
    "repeat_customer_share",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "approval_rate", "label": "Approval Rate (%)", "higher_is_better": True, "range": [45.0, 92.0]},
    {"key": "booked_volume", "label": "Booked Volume ($)", "higher_is_better": True, "range": [1_200_000.0, 8_500_000.0]},
    {"key": "average_margin", "label": "Average Margin (%)", "higher_is_better": True, "range": [2.1, 6.8]},
    {"key": "delinquency_90d", "label": "90-Day Delinquency (%)", "higher_is_better": False, "range": [0.8, 12.5]},
    {"key": "restructuring_rate", "label": "Restructuring Rate (%)", "higher_is_better": False, "range": [1.2, 15.0]},
    {"key": "collateral_quality", "label": "Collateral Quality", "higher_is_better": True, "range": [52.0, 96.0]},
    {"key": "repeat_customer_share", "label": "Repeat Customer Share (%)", "higher_is_better": True, "range": [18.0, 78.0]},
]

NUMERIC_RANGES = {m["key"]: tuple(m["range"]) for m in AXIS_META}

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)

METRIC_DIRECTIONS = {
    "approval_rate": "Higher is better",
    "booked_volume": "Higher is better",
    "average_margin": "Higher is better",
    "delinquency_90d": "Lower is better",
    "restructuring_rate": "Lower is better",
    "collateral_quality": "Higher is better",
    "repeat_customer_share": "Higher is better",
}


def _min_records_per_regime() -> int:
    """Floor from smallest regime share (~0.15) at PLOT_COUNT_MIN, ×3 stages."""
    return 3 * max(1, (PLOT_COUNT_MIN * 15) // 100)


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def pick_regime_counts(rng: random.Random, n_total: int) -> Dict[str, int]:
    """Target shares: loosened ~0.35, resilient ~0.25, balanced ~0.25, conservative ~0.15."""
    n_ls = max(1, int(round(0.35 * n_total)))
    n_rp = max(1, int(round(0.25 * n_total)))
    n_bs = max(1, int(round(0.25 * n_total)))
    n_ct = n_total - n_ls - n_rp - n_bs
    if n_ct < 1:
        n_ct = 1
        n_bs = max(1, n_bs - 1)
    s = n_ls + n_rp + n_bs + n_ct
    if s != n_total:
        n_ls += n_total - s
    return {
        "loosened_screening": n_ls,
        "resilient_partner": n_rp,
        "balanced_standard": n_bs,
        "conservative_tight": n_ct,
    }


def sample_base_metrics(rng: random.Random, regime: str) -> Dict[str, float]:
    """Sample 'before_rate_shock' core metrics for a branch."""
    if regime == "loosened_screening":
        ar = rng.uniform(84.0, 91.5)
        vol = rng.uniform(5_200_000.0, 8_200_000.0)
        margin = rng.uniform(2.8, 6.4)
        col = rng.uniform(54.0, 68.5)
        rstruct = rng.uniform(8.6, 14.2)
        # Keep pre-shock delinquency moderate so in_rate_shock can >=2× without only hitting the axis cap.
        delinq = rng.uniform(2.4, 5.85)
        repeat = rng.uniform(32.0, 72.0)
    elif regime == "resilient_partner":
        ar = rng.uniform(56.0, 79.0)
        vol = rng.uniform(1_800_000.0, 5_800_000.0)
        margin = rng.uniform(2.4, 6.5)
        col = rng.uniform(87.0, 95.5)
        rstruct = rng.uniform(1.25, 3.45)
        delinq = rng.uniform(0.9, 2.6)
        repeat = rng.uniform(38.0, 76.0)
    elif regime == "balanced_standard":
        ar = rng.uniform(62.0, 84.0)
        vol = rng.uniform(2_200_000.0, 6_200_000.0)
        margin = rng.uniform(2.3, 6.2)
        col = rng.uniform(68.0, 84.0)
        rstruct = rng.uniform(3.0, 9.0)
        delinq = rng.uniform(1.5, 6.5)
        repeat = rng.uniform(28.0, 68.0)
    else:  # conservative_tight
        ar = rng.uniform(45.0, 72.0)
        vol = rng.uniform(1_200_000.0, 3_800_000.0)
        margin = rng.uniform(2.1, 5.2)
        col = rng.uniform(78.0, 92.0)
        rstruct = rng.uniform(1.2, 5.5)
        delinq = rng.uniform(0.8, 4.0)
        repeat = rng.uniform(22.0, 55.0)

    return {
        "approval_rate": ar,
        "booked_volume": vol,
        "average_margin": margin,
        "delinquency_90d": delinq,
        "restructuring_rate": rstruct,
        "collateral_quality": col,
        "repeat_customer_share": repeat,
    }


def apply_stage(
    rng: random.Random,
    regime: str,
    stage: str,
    base: Dict[str, float],
    scenario_mode: str,
    delinq_before: float,
) -> Dict[str, float]:
    out = dict(base)
    shock_strong = scenario_mode == "optional_event_perturbation"

    if stage == "before_rate_shock":
        return out

    if stage == "in_rate_shock":
        if regime == "loosened_screening":
            factor = 2.15 + rng.uniform(0.0, 0.65) + (0.25 if shock_strong else 0.0)
            out["delinquency_90d"] = clamp(delinq_before * factor, *NUMERIC_RANGES["delinquency_90d"])
            out["restructuring_rate"] = clamp(
                base["restructuring_rate"] * (1.45 + 0.35 * rng.random() + (0.12 if shock_strong else 0.0)),
                *NUMERIC_RANGES["restructuring_rate"],
            )
            out["collateral_quality"] = clamp(
                base["collateral_quality"] * rng.uniform(0.90, 0.96),
                *NUMERIC_RANGES["collateral_quality"],
            )
            out["average_margin"] = clamp(base["average_margin"] * rng.uniform(0.94, 0.99), *NUMERIC_RANGES["average_margin"])
        elif regime == "resilient_partner":
            out["delinquency_90d"] = clamp(delinq_before * rng.uniform(1.05, 1.35), *NUMERIC_RANGES["delinquency_90d"])
            out["collateral_quality"] = clamp(base["collateral_quality"] - rng.uniform(0.0, 2.0), 85.1, NUMERIC_RANGES["collateral_quality"][1])
        else:
            out["delinquency_90d"] = clamp(delinq_before * rng.uniform(1.08, 1.55), *NUMERIC_RANGES["delinquency_90d"])
            out["restructuring_rate"] = clamp(base["restructuring_rate"] * rng.uniform(1.05, 1.35), *NUMERIC_RANGES["restructuring_rate"])
        return out

    # after_rate_shock
    if regime == "loosened_screening":
        out["delinquency_90d"] = clamp(
            float(base["delinquency_90d"]) * rng.uniform(0.88, 0.96) + rng.uniform(0.0, 0.4),
            *NUMERIC_RANGES["delinquency_90d"],
        )
        out["restructuring_rate"] = clamp(base["restructuring_rate"] * rng.uniform(0.92, 0.98), *NUMERIC_RANGES["restructuring_rate"])
    elif regime == "resilient_partner":
        out["delinquency_90d"] = clamp(delinq_before * rng.uniform(0.95, 1.12), *NUMERIC_RANGES["delinquency_90d"])
    return out


def finalize_record(
    rng: random.Random,
    regime: str,
    rec: Dict[str, Any],
) -> Dict[str, Any]:
    """Enforce DR01/DR02 rounding and flags."""
    ar = float(rec["approval_rate"])
    col = float(rec["collateral_quality"])
    rstr = float(rec["restructuring_rate"])
    delq = float(rec["delinquency_90d"])

    if regime == "loosened_screening" and ar > 80.0:
        col = min(col, 69.5)
        rstr = max(rstr, 8.2)
        rec["cross_axis_conflict_flag"] = True
    else:
        rec["cross_axis_conflict_flag"] = False

    if regime == "resilient_partner":
        col = max(col, 85.2)
        rstr = min(rstr, 3.85)
        rec["hidden_optimal_profile_flag"] = True
    else:
        rec["hidden_optimal_profile_flag"] = False

    rec["approval_rate"] = round(clamp(ar, *NUMERIC_RANGES["approval_rate"]), 2)
    rec["booked_volume"] = round(clamp(float(rec["booked_volume"]), *NUMERIC_RANGES["booked_volume"]), 0)
    rec["average_margin"] = round(clamp(float(rec["average_margin"]), *NUMERIC_RANGES["average_margin"]), 2)
    rec["delinquency_90d"] = round(clamp(delq, *NUMERIC_RANGES["delinquency_90d"]), 2)
    rec["restructuring_rate"] = round(clamp(rstr, *NUMERIC_RANGES["restructuring_rate"]), 2)
    rec["collateral_quality"] = round(clamp(col, *NUMERIC_RANGES["collateral_quality"]), 2)
    rec["repeat_customer_share"] = round(
        clamp(float(rec["repeat_customer_share"]), *NUMERIC_RANGES["repeat_customer_share"]),
        2,
    )

    rec["fragile_growth_flag"] = bool(
        rec["underwriting_regime"] == "loosened_screening"
        and float(rec["approval_rate"]) > 80.0
        and float(rec["collateral_quality"]) < 70.0
    )
    return rec


def build_one_branch_records(
    rng: random.Random,
    idx: int,
    regime: str,
    region: str,
    scenario_mode: str,
) -> List[Dict[str, Any]]:
    pfx = REGIME_PREFIX.get(regime, "BP")
    branch_period_id = f"{pfx}_{idx:05d}"
    base = sample_base_metrics(rng, regime)
    del_before = float(base["delinquency_90d"])
    rows: List[Dict[str, Any]] = []

    for stage in STAGES:
        vals = apply_stage(rng, regime, stage, base, scenario_mode, del_before)
        rec: Dict[str, Any] = {
            "branch_period_id": branch_period_id,
            "underwriting_regime": regime,
            "region_cluster": region,
            "stage_code": stage,
            "stage_label": STAGE_LABELS[stage],
        }
        for k in DIMENSION_KEYS:
            rec[k] = vals[k]
        rec = finalize_record(rng, regime, rec)
        if stage == "in_rate_shock" and regime == "loosened_screening":
            prev = del_before
            cur = float(rec["delinquency_90d"])
            rec["instability_flag"] = cur >= prev * 2.0 - 1e-6
        else:
            rec["instability_flag"] = False
        rows.append(rec)

    return rows


def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for key in DIMENSION_KEYS:
        global_values = sorted(float(r[key]) for r in records)
        by_reg: Dict[str, List[float]] = {}
        for r in records:
            by_reg.setdefault(str(r["underwriting_regime"]), []).append(float(r[key]))
        by_sorted = {m: sorted(v) for m, v in by_reg.items()}
        n_g = len(global_values)
        for r in records:
            val = float(r[key])
            g_pct = bisect.bisect_right(global_values, val) / n_g * 100 if n_g else 0.0
            mv = by_sorted[r["underwriting_regime"]]
            m_pct = bisect.bisect_right(mv, val) / len(mv) * 100 if mv else 0.0
            r.setdefault("percentiles_within_model", {})[key] = round(m_pct, 1)
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)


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
    n_total = rng.randint(PLOT_COUNT_MIN, PLOT_COUNT_MAX)
    counts = pick_regime_counts(rng, n_total)

    records: List[Dict[str, Any]] = []
    idx = 0
    for regime in REGIMES:
        n = counts.get(regime, 0)
        for _ in range(n):
            idx += 1
            region = rng.choice(REGIONS)
            records.extend(build_one_branch_records(rng, idx, regime, region, scenario_mode))

    enrich_percentiles(records)
    return records, scenario_mode


def mean_for(regime: str, key: str, records: List[Dict[str, Any]]) -> float:
    rows = [r for r in records if r.get("underwriting_regime") == regime]
    if not rows:
        return 0.0
    return float(statistics.fmean(float(x[key]) for x in rows))


def compute_story_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    ls_hi = [
        r
        for r in records
        if r["underwriting_regime"] == "loosened_screening"
        and float(r["approval_rate"]) > 80.0
        and float(r["collateral_quality"]) < 70.0
    ]
    rp_stable = [r for r in records if r["underwriting_regime"] == "resilient_partner" and float(r["collateral_quality"]) > 85.0]

    best_col = max(REGIMES, key=lambda g: mean_for(g, "collateral_quality", records))

    return {
        "record_count": len(records),
        "branch_period_count": len(records) // 3 if len(records) % 3 == 0 else 0,
        "visible_leader_regime": "loosened_screening",
        "hidden_safe_leader": "resilient_partner",
        "highest_mean_collateral_regime": best_col,
        "fragile_growth_line_count": len(ls_hi),
        "resilient_strong_collateral_count": len(rp_stable),
        "approval_threshold": 80.0,
        "collateral_split_threshold": 70.0,
    }


def _group_by_branch(records: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    g: Dict[str, List[Dict[str, Any]]] = {}
    for r in records:
        g.setdefault(str(r["branch_period_id"]), []).append(r)
    for bid in g:
        g[bid].sort(key=lambda x: STAGES.index(str(x["stage_code"])))
    return g


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n = len(records)
    if n % 3 != 0:
        errs.append(f"record_count {n} not divisible by 3")
    n_branch = n // 3
    if n_branch < PLOT_COUNT_MIN or n_branch > PLOT_COUNT_MAX:
        errs.append(f"branch_period count {n_branch} not in [{PLOT_COUNT_MIN}, {PLOT_COUNT_MAX}]")

    min_per_regime = _min_records_per_regime()
    for regime in REGIMES:
        c = sum(1 for r in records if r["underwriting_regime"] == regime)
        if c < min_per_regime:
            errs.append(f"{regime} record count {c} < {min_per_regime}")

    for r in records:
        regime = str(r["underwriting_regime"])
        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo or v > hi:
                errs.append(f"{r['branch_period_id']} {k}={v} out of range")

        if regime == "resilient_partner" and float(r["collateral_quality"]) <= 85.0:
            errs.append(f"resilient collateral: {r['branch_period_id']}")
        if regime == "resilient_partner" and float(r["restructuring_rate"]) >= 4.0:
            errs.append(f"resilient restruct: {r['branch_period_id']}")

        ar = float(r["approval_rate"])
        col = float(r["collateral_quality"])
        rstr = float(r["restructuring_rate"])
        if regime == "loosened_screening" and ar > 80.0:
            if col >= 70.0 - 1e-6 or rstr <= 8.0 + 1e-6:
                errs.append(f"DR01 fail {r['branch_period_id']}")

    gr = _group_by_branch(records)
    for bid, triple in gr.items():
        if len(triple) != 3:
            errs.append(f"branch {bid} not 3 rows")
            continue
        before, during, after = triple
        if str(before["underwriting_regime"]) != str(during["underwriting_regime"]):
            errs.append(f"regime mismatch {bid}")
        reg = str(before["underwriting_regime"])
        db = float(before["delinquency_90d"])
        dd = float(during["delinquency_90d"])
        if reg == "loosened_screening" and dd < 2.0 * db - 1e-2:
            errs.append(f"DR03 fail {bid} {db} -> {dd}")

    m_ls_ar = mean_for("loosened_screening", "approval_rate", records)
    m_rp_ar = mean_for("resilient_partner", "approval_rate", records)
    m_ls_vol = mean_for("loosened_screening", "booked_volume", records)
    m_rp_vol = mean_for("resilient_partner", "booked_volume", records)
    if m_ls_ar <= m_rp_ar:
        errs.append("RK01 approval: loosened should lead resilient")
    if m_ls_vol <= m_rp_vol:
        errs.append("RK01 volume: loosened should lead resilient")

    m_ls_col = mean_for("loosened_screening", "collateral_quality", records)
    m_rp_col = mean_for("resilient_partner", "collateral_quality", records)
    if m_rp_col <= m_ls_col:
        errs.append("RK02 collateral: resilient should beat loosened")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "underwriting_regime"),
        "id_field": str(sc.get("id_field") or "branch_period_id"),
        "dimension_fields": list(sc.get("dimensions") or DIMENSION_KEYS),
        "tooltip_contract": ts.get("tooltip_contract"),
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
    title = str(theme.get("title") or "Parallel coordinates")
    scenario = str(theme.get("scenario") or "")
    tensions = list(theme.get("analysis_tensions") or [])

    variation_profile = {
        "seed_id": profile.get("seed_id"),
        "derived_seed": derived_seed,
        "scenario_mode": scenario_mode,
    }

    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": str(package.get("theme_package_id") or THEME_SLUG),
        "title": title,
        "scenario": scenario,
        "analysis_tensions": tensions,
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id", "")),
        "derived_seed": int(derived_seed),
        "variation_profile": variation_profile,
        "applied_mechanisms": [
            "cross_axis_tradeoff",
            "bottleneck_dimension",
            "subgroup_pathway_divergence",
            "profile_bundle_structure",
        ],
        "applied_events": [{"type": "rate_shock_event", "stage": "in_rate_shock", "targets": ["loosened_screening"]}],
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "axis_meta": AXIS_META,
        "default_axis_order": DEFAULT_AXIS_ORDER,
        "metric_directions": METRIC_DIRECTIONS,
        "anchors": story,
        "payload": {"kind": "tabular", "records": records},
    }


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


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    sp0 = (package.get("theme_spec") or {}).get("sampling_policy") or {}
    modes = list(sp0.get("scenario_modes") or ["baseline_profile_comparison"])
    profiles: List[Dict[str, Any]] = []
    for i, ds in enumerate(seeds[: max(10, len(seeds))]):
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": ds,
                "scenario_mode": modes[i % len(modes)],
                "event_strength_jitter": (i % 7) * 0.07,
            }
        )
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


def generate_one(
    package: Dict[str, Any],
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 32,
) -> Dict[str, Any]:
    derived_seed = int(profile.get("derived_seed") or 101)
    last_err: Optional[Exception] = None
    theme_spec = package.get("theme_spec") or {}

    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 9973)
        records, scenario_mode = build_records(rng, theme_spec, profile)
        story = compute_story_metadata(records)
        errs = validate_records(records)
        if errs:
            last_err = RuntimeError("; ".join(errs[:8]))
            continue

        slug = str(package.get("theme_package_id") or THEME_SLUG)
        instance_id = f"{slug}_{profile.get('seed_id', 's')}_{int(instance_index):04d}"
        return build_output_payload(
            package,
            records,
            scenario_mode,
            profile,
            derived_seed,
            instance_id,
            story,
        )

    raise RuntimeError(f"failed after {max_attempts} attempts: {last_err}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_06_package_re.json"
    package = load_spec(pkg_path)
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
                p["seed_id"] = f"seed_{i+1:02d}"
                p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)

    out_arg = Path(args.output) if args.output else None
    theme_slug = str(package.get("theme_package_id") or THEME_SLUG)

    if args.seed_plan or int(args.count) > 1:
        out_dir = out_arg if out_arg and (out_arg.suffix.lower() != ".json") else root / "outputs" / "data_json"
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
        idx = int(args.instance_index) + i
        payload = generate_one(package, prof, idx)
        fname = build_seed_json_filename(theme_slug, str(prof.get("seed_id", "")), idx + 1)
        target = out_dir / fname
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
