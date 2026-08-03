#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_10 (stdlib only). Newsroom content layers, 180 days."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_10"
CHART_TYPE = "stacked_area"

CONTENT_TYPES: Tuple[str, ...] = (
    "investigations",
    "beat_reports",
    "explainers",
    "live_updates",
    "sponsored_briefs",
    "quick_takes",
    "photo_galleries",
)

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"growth": 0.38, "surge_live": 2.55, "surge_spon": 2.65},
    "hidden_component_decline": {"growth": 0.40, "surge_live": 2.70, "surge_spon": 2.80},
    "component_handoff": {"growth": 0.36, "surge_live": 2.60, "surge_spon": 2.75},
    "normalized_share_shift": {"growth": 0.42, "surge_live": 2.58, "surge_spon": 2.68},
    "optional_event_perturbation": {"growth": 0.41, "surge_live": 2.85, "surge_spon": 2.90},
}

# editorial_value = clamp(round(item_count * mult * noise), 1, 500)
EV_MULT: Dict[str, float] = {
    "investigations": 3.8,
    "beat_reports": 2.0,
    "explainers": 1.45,
    "live_updates": 0.38,
    "sponsored_briefs": 0.32,
    "quick_takes": 0.9,
    "photo_galleries": 1.05,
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


def news_cycle_phase(day: int) -> str:
    if day < 90:
        return "pre_freeze"
    if day < 130:
        return "post_freeze"
    if day <= 160:
        return "election_surge"
    return "post_election"


def phase_label_for(day: int) -> str:
    m = {
        "pre_freeze": "Before Staffing Freeze",
        "post_freeze": "After Staffing Freeze",
        "election_surge": "Election Surge Period",
        "post_election": "Post-Election Normal",
    }
    return m[news_cycle_phase(day)]


def layer_weights(day: int, rng: random.Random, mp: Dict[str, float]) -> Dict[str, float]:
    u = (day - 1) / 179.0
    w1 = {
        "beat_reports": 0.295,
        "investigations": 0.195,
        "live_updates": 0.125,
        "explainers": 0.11,
        "sponsored_briefs": 0.055,
        "quick_takes": 0.115,
        "photo_galleries": 0.105,
    }
    w180 = {
        "beat_reports": 0.095,
        "investigations": 0.072,
        "live_updates": 0.335,
        "explainers": 0.088,
        "sponsored_briefs": 0.155,
        "quick_takes": 0.135,
        "photo_galleries": 0.12,
    }
    w = {k: w1[k] * (1 - u) + w180[k] * u for k in CONTENT_TYPES}
    if 130 <= day <= 160:
        w["live_updates"] *= mp["surge_live"] + rng.uniform(-0.08, 0.12)
        w["sponsored_briefs"] *= mp["surge_spon"] + rng.uniform(-0.08, 0.12)
        w["investigations"] *= 1.02 + rng.uniform(0, 0.06)
        w["quick_takes"] *= 1.15 + rng.uniform(0, 0.08)
    for k in w:
        w[k] *= rng.uniform(0.965, 1.035)
    s = sum(w.values()) or 1.0
    return {k: w[k] / s for k in w}


def daily_total_items(day: int, base: float, growth: float) -> int:
    return int(round(base * (1.0 + growth * (day - 1) / 179.0)))


def int_partition_sum(total: int, weights: Dict[str, float]) -> Dict[str, int]:
    """Largest-remainder apportionment; sum equals total."""
    keys = list(weights.keys())
    s = sum(weights[k] for k in keys) or 1.0
    raw = {k: total * weights[k] / s for k in keys}
    flo = {k: int(math.floor(raw[k])) for k in keys}
    rem = total - sum(flo.values())
    frac_order = sorted(keys, key=lambda k: raw[k] - flo[k], reverse=True)
    for i in range(rem):
        flo[frac_order[i]] += 1
    return flo


def enforce_item_bounds(ic_vals: Dict[str, int], target_sum: int) -> Dict[str, int]:
    """Keep 5..850 per layer and nudge toward target_sum."""
    out = {k: int(clamp(ic_vals[k], 5, 850)) for k in ic_vals}
    diff = target_sum - sum(out.values())
    order = sorted(out.keys(), key=lambda k: out[k], reverse=True)
    idx = 0
    while diff != 0 and idx < 10000:
        k = order[idx % len(order)]
        if diff > 0 and out[k] < 850:
            out[k] += 1
            diff -= 1
        elif diff < 0 and out[k] > 5:
            out[k] -= 1
            diff += 1
        idx += 1
    return out


def rescale_editorial_by_day(records: List[Dict[str, Any]], drop_ratio: float = 0.265) -> None:
    """Force total editorial_value to decline ~26% from day 1 to day 180 (package guardrail)."""
    by_day: Dict[int, List[Dict[str, Any]]] = {}
    for r in records:
        by_day.setdefault(int(r["day_index"]), []).append(r)
    ev1 = float(sum(r["editorial_value"] for r in by_day[1]))
    if ev1 <= 0:
        return
    for day in range(1, 181):
        u = (day - 1) / 179.0
        tgt = ev1 * (1.0 - drop_ratio * u)
        rows = by_day[day]
        cur = float(sum(r["editorial_value"] for r in rows))
        if cur <= 0:
            continue
        sc = tgt / cur
        for r in rows:
            r["editorial_value"] = int(clamp(round(float(r["editorial_value"]) * sc), 1, 500))


def rank_by_field(rows: List[Dict[str, Any]], field: str) -> Dict[str, int]:
    ordered = sorted(rows, key=lambda r: float(r.get(field) or 0.0), reverse=True)
    return {str(r["content_type"]): i + 1 for i, r in enumerate(ordered)}


def build_records(rng: random.Random, mode: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mp = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"])
    growth = float(mp["growth"]) + rng.uniform(-0.02, 0.02)
    base_total = 2280.0 + rng.uniform(-80.0, 80.0)

    records: List[Dict[str, Any]] = []
    per_day: Dict[int, List[Dict[str, Any]]] = {}
    totals_ic: List[float] = []
    totals_ev: List[float] = []

    for day in range(1, 181):
        weights = layer_weights(day, rng, mp)
        target_total = daily_total_items(day, base_total, growth)
        if target_total < 7 * 5:
            target_total = 7 * 5
        ic_vals = int_partition_sum(target_total, weights)
        ic_vals = enforce_item_bounds(ic_vals, target_total)

        phase = news_cycle_phase(day)
        eflag = 130 <= day <= 160
        plab = phase_label_for(day)
        day_rows: List[Dict[str, Any]] = []
        for ct in CONTENT_TYPES:
            ic = ic_vals[ct]
            ev_raw = ic * EV_MULT[ct] * rng.uniform(0.92, 1.08)
            ev = int(clamp(round(ev_raw), 1, 500))
            row = {
                "day_index": day,
                "content_type": ct,
                "item_count": ic,
                "editorial_value": ev,
                "news_cycle_phase": phase,
                "election_event_flag": eflag,
                "phase_label": plab,
            }
            day_rows.append(row)
            records.append(row)
        per_day[day] = day_rows
        totals_ic.append(float(sum(ic_vals[c] for c in CONTENT_TYPES)))
        totals_ev.append(float(sum(r["editorial_value"] for r in day_rows)))

    rescale_editorial_by_day(records)

    for day in range(1, 181):
        rows = per_day[day]
        for r in rows:
            r["editorial_value"] = int(r["editorial_value"])
        totals_ev[day - 1] = float(sum(r["editorial_value"] for r in rows))

    t1 = totals_ic[0]
    t180 = totals_ic[-1]
    ev1 = totals_ev[0]
    ev180 = totals_ev[-1]
    story = {
        "record_count": len(records),
        "total_item_growth_ratio": round(t180 / t1, 4) if t1 else 0.0,
        "total_editorial_ratio": round(ev180 / ev1, 4) if ev1 else 0.0,
        "mode": mode,
    }
    return records, {"per_day": per_day, "story": story}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 180 * len(CONTENT_TYPES):
        errs.append(f"record_count={len(records)} expected={180 * len(CONTENT_TYPES)}")

    per_day: Dict[int, List[Dict[str, Any]]] = aux["per_day"]

    totals_ic_d1: List[float] = []
    totals_ic_d180: List[float] = []
    totals_ev_d1: List[float] = []
    totals_ev_d180: List[float] = []

    for day in range(1, 181):
        rows = per_day[day]
        for r in rows:
            if str(r.get("content_type")) not in CONTENT_TYPES:
                errs.append(f"bad content_type {r.get('content_type')}")
            ic = int(r.get("item_count") or 0)
            ev = int(r.get("editorial_value") or 0)
            if not (5 <= ic <= 850):
                errs.append(f"item_count range day={day} ct={r.get('content_type')}")
            if not (1 <= ev <= 500):
                errs.append(f"editorial_value range day={day}")

        rk_ic = rank_by_field(rows, "item_count")
        rk_ev = rank_by_field(rows, "editorial_value")

        if day == 45:
            if rk_ic.get("beat_reports", 99) != 1:
                errs.append("early window beat_reports should rank 1 by item_count")
        if day == 115:
            if rk_ic.get("live_updates", 99) != 1:
                errs.append("post-freeze live_updates should rank 1 by item_count")
        if day == 115:
            if rk_ev.get("investigations", 99) > 2:
                errs.append("investigations should stay top-2 editorial_value mid timeline")

        tot_ic = sum(float(r["item_count"]) for r in rows)
        tot_ev = sum(float(r["editorial_value"]) for r in rows)
        if day == 1:
            totals_ic_d1.append(tot_ic)
            totals_ev_d1.append(tot_ev)
        if day == 180:
            totals_ic_d180.append(tot_ic)
            totals_ev_d180.append(tot_ev)

    if totals_ic_d1 and totals_ic_d180:
        gr = totals_ic_d180[0] / totals_ic_d1[0]
        if not (1.34 <= gr <= 1.48):
            errs.append(f"total item growth ratio out of band: {gr:.4f}")
    if totals_ev_d1 and totals_ev_d180:
        er = totals_ev_d180[0] / totals_ev_d1[0]
        if not (0.68 <= er <= 0.82):
            errs.append(f"total editorial drop ratio out of band: {er:.4f}")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "day_index"),
        "group_by_field": str(sc.get("group_by_field") or "content_type"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["item_count", "editorial_value"]),
        "tooltip_contract": ((package.get("theme_spec") or {}).get("tooltip_contract") or {}),
    }


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or list(MODE_DEFAULTS.keys())))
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
            "visual_profile": "event_driven_sudden_change"
            if scenario_mode in ("component_handoff", "optional_event_perturbation")
            else "gradual_takeover",
        },
        "applied_mechanisms": [
            "total_growth_with_hidden_decline",
            "component_handoff",
            "normalized_share_reversal",
            "event_driven_mix_change",
        ],
        "applied_events": [
            {"type": "staffing_freeze", "day": 90, "targets": ["investigations", "beat_reports", "live_updates"]},
            {"type": "election_surge", "window": [130, 160], "targets": ["live_updates", "sponsored_briefs"]},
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 48) -> Dict[str, Any]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        records, aux = build_records(rng, mode)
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_10_package_re.json"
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
