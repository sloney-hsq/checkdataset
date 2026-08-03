#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_06 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_06"
CHART_TYPE = "stacked_area"

SEGMENTS: Tuple[str, ...] = (
    "small_recurring",
    "major_gifts",
    "event_campaigns",
    "corporate_match",
    "emergency_appeals",
    "partner_channels",
    "affiliate_program",
    "planned_giving",
)

TIE_BREAK = {s: i for i, s in enumerate(SEGMENTS)}

BOTTOM_FOUR = frozenset(
    {"affiliate_program", "planned_giving", "partner_channels", "event_campaigns"}
)

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"sr_drop": 0.42, "em_surge": 2.9, "cm_drop": 0.38, "vol": 0.04},
    "hidden_component_decline": {"sr_drop": 0.55, "em_surge": 3.2, "cm_drop": 0.45, "vol": 0.03},
    "component_handoff": {"sr_drop": 0.48, "em_surge": 3.4, "cm_drop": 0.42, "vol": 0.04},
    "normalized_share_shift": {"sr_drop": 0.58, "em_surge": 3.0, "cm_drop": 0.48, "vol": 0.02},
    "optional_event_perturbation": {"sr_drop": 0.50, "em_surge": 3.3, "cm_drop": 0.40, "vol": 0.05},
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def choose_mode(rng: random.Random, package: Dict[str, Any]) -> str:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or MODE_DEFAULTS.keys())
    priors = sp.get("mode_priors") or {}
    if not priors:
        return modes[rng.randrange(0, len(modes))]
    valid = [m for m in modes if m in priors]
    if not valid:
        return modes[rng.randrange(0, len(modes))]
    weights = [float(priors.get(m, 0.1)) for m in valid]
    total = sum(weights) or 1.0
    pick = rng.random() * total
    acc = 0.0
    for m, w in zip(valid, weights):
        acc += w
        if pick <= acc:
            return m
    return valid[-1]


def is_event_month(m: int) -> bool:
    return 13 <= m <= 18 or 37 <= m <= 42


def campaign_phase_and_stage(m: int) -> Tuple[str, str]:
    if m <= 12:
        return "before_event_1", "Pre-Storm Baseline"
    if m <= 18:
        return "in_event_1", "Storm Response Active"
    if m <= 32:
        return "after_event_1", "Post-Storm Recovery"
    if m <= 36:
        return "before_event_2", "Quiet Period"
    if m <= 42:
        return "in_event_2", "Storm Response Active"
    return "after_event_2", "Quiet Period"


def segment_status_for(seg: str, m: int) -> str:
    if seg == "small_recurring":
        return "declining" if m > 80 else "stable"
    if seg == "emergency_appeals":
        return "surging" if is_event_month(m) else "stable"
    if seg == "corporate_match":
        return "declining" if m > 100 else "stable"
    if seg in BOTTOM_FOUR:
        return "stable"
    return "stable"


TOP_FOUR: Tuple[str, ...] = (
    "small_recurring",
    "major_gifts",
    "corporate_match",
    "emergency_appeals",
)

BOTTOM_ORDER: Tuple[str, ...] = (
    "event_campaigns",
    "partner_channels",
    "affiliate_program",
    "planned_giving",
)


def build_rank_order(month: int, rng: random.Random) -> List[str]:
    """Ranks 1-4 are always TOP_FOUR; ranks 5-8 are BOTTOM_ORDER permuted (shares < 8%)."""
    top = list(TOP_FOUR)
    bot = list(BOTTOM_ORDER)
    rng.shuffle(bot)

    if 1 <= month <= 12:
        rest = [x for x in top if x != "small_recurring"]
        rng.shuffle(rest)
        top_order = ["small_recurring"] + rest
    elif 13 <= month <= 18:
        rest = [x for x in top if x != "emergency_appeals"]
        rng.shuffle(rest)
        top_order = ["emergency_appeals"] + rest
    elif 19 <= month <= 36:
        pos = rng.choice([0, 1])
        others = [x for x in top if x != "small_recurring"]
        rng.shuffle(others)
        slot: List[str | None] = [None] * 4
        slot[pos] = "small_recurring"
        j = 0
        for i in range(4):
            if slot[i] is None:
                slot[i] = others[j]
                j += 1
        top_order = [x for x in slot if x is not None]
    elif 37 <= month <= 42:
        rest = [x for x in top if x != "emergency_appeals"]
        rng.shuffle(rest)
        top_order = ["emergency_appeals"] + rest
    elif 145 <= month <= 156:
        pos = rng.choice([0, 1])
        others = [x for x in top if x != "emergency_appeals"]
        rng.shuffle(others)
        slot = [None] * 4
        slot[pos] = "emergency_appeals"
        j = 0
        for i in range(4):
            if slot[i] is None:
                slot[i] = others[j]
                j += 1
        top_order = [x for x in slot if x is not None]
    else:
        top_order = top[:]
        rng.shuffle(top_order)

    return top_order + bot


def month_total_donation(month: int, rng: random.Random, mode_params: Dict[str, float]) -> float:
    base = 165000.0 + 640000.0 * ((month / 156.0) ** 1.08)
    seasonal = 12000.0 * math.sin(month / 11.0)
    noise = rng.uniform(-12000.0, 12000.0)
    v = (base + seasonal + noise) * (1.0 - mode_params["vol"] * (0.12 if is_event_month(month) else 0.0))
    return clamp(v, 120000.0, 920000.0)


def enforce_bottom_four_cap(amounts: Dict[str, float], month: int, rank_one: str) -> Dict[str, float]:
    total = sum(amounts[s] for s in SEGMENTS)
    if is_event_month(month) or total <= 0:
        return amounts
    cap = 0.074 * total
    bsum = sum(amounts[s] for s in BOTTOM_FOUR)
    if bsum <= cap:
        return amounts
    out = dict(amounts)
    scale = cap / bsum if bsum > 0 else 1.0
    freed = bsum - cap
    for s in BOTTOM_FOUR:
        out[s] = round(out[s] * scale, 2)
    recv = rank_one
    out[recv] = round(out.get(recv, 0.0) + freed, 2)
    return out


def build_amounts_for_month(
    month: int, rng: random.Random, mode_params: Dict[str, float]
) -> Tuple[Dict[str, float], float]:
    order = build_rank_order(month, rng)
    rank_one = order[0]
    total = month_total_donation(month, rng, mode_params)
    raw = sorted([rng.uniform(0.04, 0.32) for _ in range(8)], reverse=True)
    s = sum(raw) or 1.0
    weights = [w / s for w in raw]
    amounts_f = {order[i]: total * weights[i] for i in range(8)}
    mmin = min(amounts_f.values())
    if mmin < 5000.0:
        sf = (5000.0 / mmin) * 1.02
        amounts_f = {k: v * sf for k, v in amounts_f.items()}
    mmax = max(amounts_f.values())
    if mmax > 850000.0:
        sf = (850000.0 / mmax) * 0.998
        amounts_f = {k: v * sf for k, v in amounts_f.items()}
    amounts = {k: round(v, 2) for k, v in amounts_f.items()}
    amounts = enforce_bottom_four_cap(amounts, month, rank_one)
    mmin = min(amounts[s] for s in SEGMENTS)
    if mmin < 5000.0:
        sf = (5000.0 / mmin) * 1.001
        amounts = {k: round(v * sf, 2) for k, v in amounts.items()}
    mmax = max(amounts[s] for s in SEGMENTS)
    if mmax > 850000.0:
        sf = (850000.0 / mmax) * 0.999
        amounts = {k: round(v * sf, 2) for k, v in amounts.items()}
    actual_total = sum(amounts[s] for s in SEGMENTS)
    return amounts, actual_total


def build_records(
    rng: random.Random, mode: str, profile_jitter: float
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mode_params = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"])
    records: List[Dict[str, Any]] = []
    per_month: Dict[int, Dict[str, float]] = {}
    totals: List[float] = []

    for month in range(1, 157):
        amounts, actual_total = build_amounts_for_month(month, rng, mode_params)
        t = actual_total
        phase, stage_lbl = campaign_phase_and_stage(month)
        for seg in SEGMENTS:
            amt = amounts[seg]
            share_pct = (amt / t) * 100.0 if t > 0 else 0.0
            share_pct = clamp(share_pct, 0.5, 45.0)
            ret = clamp(0.55 + 0.28 * (share_pct / 45.0) + rng.uniform(-0.06, 0.06), 0.35, 0.92)
            row = {
                "month_index": month,
                "donor_segment": seg,
                "donation_amount": round(amt, 2),
                "share_value": round(share_pct, 4),
                "retention_score": round(ret, 4),
                "campaign_phase": phase,
                "event_stage_label": stage_lbl,
                "segment_status_label": segment_status_for(seg, month),
            }
            records.append(row)
        per_month[month] = {s: amounts[s] for s in SEGMENTS}
        totals.append(t)

    story = {
        "record_count": len(records),
        "event_windows": [[13, 18], [37, 42]],
        "mean_total_month_1_12": round(statistics.fmean(totals[:12]), 2),
        "mean_total_month_145_156": round(statistics.fmean(totals[144:156]), 2),
        "mode": mode,
        "profile_jitter": profile_jitter,
    }
    return records, {"per_month": per_month, "story": story}


def _rank_map_for_month(rows: List[Dict[str, Any]], value_key: str) -> Dict[str, int]:
    ordered = sorted(
        rows,
        key=lambda r: (-float(r[value_key]), TIE_BREAK.get(str(r["donor_segment"]), 99)),
    )
    return {str(r["donor_segment"]): i + 1 for i, r in enumerate(ordered)}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 156 * len(SEGMENTS):
        errs.append(f"record_count={len(records)} expected={156 * len(SEGMENTS)}")

    per_month: Dict[int, List[Dict[str, Any]]] = {}
    for r in records:
        m = int(r["month_index"])
        per_month.setdefault(m, []).append(r)

    for month in range(1, 157):
        rows = per_month.get(month, [])
        if len(rows) != len(SEGMENTS):
            errs.append(f"month {month} row count {len(rows)}")
            continue
        ranks = _rank_map_for_month(rows, "donation_amount")
        t = sum(float(x["donation_amount"]) for x in rows) or 1.0
        if not is_event_month(month):
            bsum = sum(float(r["donation_amount"]) for r in rows if r["donor_segment"] in BOTTOM_FOUR)
            if bsum / t > 0.085:
                errs.append(f"bottom4 share too high month={month} ratio={bsum/t:.4f}")

        if 1 <= month <= 12 and ranks.get("small_recurring", 99) != 1:
            errs.append(f"small_recurring not rank1 in 1-12 month={month}")
        if 13 <= month <= 18 and ranks.get("emergency_appeals", 99) != 1:
            errs.append(f"emergency_appeals not rank1 in 13-18 month={month}")
        if 19 <= month <= 36 and ranks.get("small_recurring", 99) > 2:
            errs.append(f"small_recurring rank>2 in 19-36 month={month}")
        if 37 <= month <= 42 and ranks.get("emergency_appeals", 99) != 1:
            errs.append(f"emergency_appeals not rank1 in 37-42 month={month}")
        if 145 <= month <= 156 and ranks.get("emergency_appeals", 99) > 2:
            errs.append(f"emergency_appeals rank>2 in 145-156 month={month}")

        for r in rows:
            amt = float(r["donation_amount"])
            if not (5000.0 <= amt <= 850000.0):
                errs.append(f"donation_amount range month={month} seg={r['donor_segment']}")
            sv = float(r["share_value"])
            if not (0.5 <= sv <= 45.0):
                errs.append(f"share_value range month={month}")
            rs = float(r["retention_score"])
            if not (0.35 <= rs <= 0.92):
                errs.append(f"retention_score range month={month}")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "month_index"),
        "group_by_field": str(sc.get("group_by_field") or "donor_segment"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["donation_amount", "share_value"]),
        "tooltip_contract": ((package.get("theme_spec") or {}).get("tooltip_contract") or {}),
    }


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or MODE_DEFAULTS.keys()))
    profiles: List[Dict[str, Any]] = []
    for i, sd in enumerate(seeds[:10]):
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": sd,
                "scenario_mode": modes[i % len(modes)],
                "profile_jitter": round((i % 5) * 0.11, 3),
            }
        )
    return profiles


def build_instance_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    profile: Dict[str, Any],
    scenario_mode: str,
    story: Dict[str, Any],
    instance_index: int,
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    theme_id = str(theme.get("theme_id") or THEME_SLUG)
    slug = str(package.get("theme_package_id") or THEME_SLUG)
    instance_id = f"{slug}_{profile.get('seed_id')}_{instance_index:04d}"
    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": slug,
        "title": str(theme.get("title") or "Stacked area demo"),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": profile.get("seed_id"),
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "visual_profile": "storm_window_handoff" if scenario_mode in ("component_handoff", "optional_event_perturbation") else "gradual_share_shift",
        },
        "applied_mechanisms": [
            "total_growth_with_hidden_decline",
            "component_handoff",
            "normalized_share_reversal",
            "masked_lower_layer_signal",
        ],
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "payload": {"kind": "tabular", "records": records},
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 32) -> Dict[str, Any]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        records, aux = build_records(rng, mode, float(profile.get("profile_jitter") or 0.0))
        errs = validate_records(records, aux)
        if errs:
            continue
        profile2 = dict(profile)
        profile2["derived_seed"] = derived_seed
        return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_06_package_re.json"
    package = load_json(package_path)
    profiles = build_seed_profiles(package)
    base_seed = int(args.seed) if args.seed is not None else int(profiles[0]["derived_seed"])

    if args.seed_plan:
        run_profiles = [dict(p) for p in profiles]
        if args.seed is not None:
            for i, p in enumerate(run_profiles):
                p["derived_seed"] = base_seed + i * 17
    else:
        n = max(1, int(args.count))
        run_profiles = []
        for i in range(n):
            if i < len(profiles):
                p = dict(profiles[i])
                if args.seed is not None:
                    p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)
            else:
                run_profiles.append(
                    {
                        "seed_id": f"seed_{i+1:02d}",
                        "derived_seed": base_seed + i * 131,
                        "scenario_mode": list(MODE_DEFAULTS.keys())[i % len(MODE_DEFAULTS)],
                        "profile_jitter": round((i % 5) * 0.11, 3),
                    }
                )

    out_arg = Path(args.output) if args.output else None
    if out_arg and out_arg.suffix.lower() == ".json":
        out_dir = out_arg.parent
        force_single_name = out_arg.name if len(run_profiles) == 1 else None
    else:
        out_dir = out_arg if out_arg else root / "outputs" / "data_json"
        force_single_name = None
    out_dir.mkdir(parents=True, exist_ok=True)

    slug = str(package.get("theme_package_id") or THEME_SLUG)
    for i, prof in enumerate(run_profiles):
        payload = generate_one(package, prof, int(args.instance_index) + i)
        fname = force_single_name or seed_filename(slug, str(prof.get("seed_id")), i + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing overwrite: {target}")
        target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"[ok] wrote {target.resolve()}")


if __name__ == "__main__":
    main()
