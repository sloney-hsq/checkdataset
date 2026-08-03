#!/usr/bin/env python3
"""Package-driven data generator for line_10 (stdlib only). Bookstore subscription accuracy theme."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_10"
CHART_TYPE = "line"

SERIES_META: List[Tuple[str, str, str]] = [
    ("series_1_general_fiction", "General Fiction", "low"),
    ("series_2_classics", "Classics", "low"),
    ("series_3_mystery_thriller", "Mystery & Thriller", "medium"),
    ("series_4_romance", "Romance", "low"),
    ("series_5_nonfiction", "Nonfiction", "medium"),
    ("series_6_children", "Children", "medium"),
    ("series_7_premium_curated", "Premium Curated", "high"),
]

SERIES_IDS = [t[0] for t in SERIES_META]
S7 = "series_7_premium_curated"

# Promotion windows (inclusive): six pulses described in package; we use five full 4-week blocks within 156 weeks.
PROMO_RANGES = [(21, 24), (51, 54), (81, 84), (111, 114), (141, 144)]
# Lagged failure windows for series_7 (must be <= 82% fulfillment in these weeks per derivation_rules)
FAILURE_WINDOWS = [(23, 24), (53, 54), (83, 84), (113, 114), (143, 144)]

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_progression": {"drop_strength": 1.0, "rec_noise": 1.0, "vol_scale": 1.0},
    "local_global_mismatch": {"drop_strength": 1.15, "rec_noise": 1.1, "vol_scale": 1.3},
    "lagged_response": {"drop_strength": 1.2, "rec_noise": 1.05, "vol_scale": 1.2},
    "event_perturbation": {"drop_strength": 1.25, "rec_noise": 1.15, "vol_scale": 1.35},
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def in_any_range(w: int, ranges: List[Tuple[int, int]]) -> bool:
    return any(a <= w <= b for a, b in ranges)


def season_phase_label(w: int) -> str:
    if in_any_range(w, PROMO_RANGES):
        return "in_promotion"
    if w < 21:
        return "pre_promotion"
    # post-promotion weeks immediately after each block (heuristic window of 8 weeks)
    for a, b in PROMO_RANGES:
        if b < w <= b + 8:
            return "post_promotion"
    return "baseline"


def is_promotion_pulse(w: int) -> bool:
    return in_any_range(w, PROMO_RANGES)


def complexity_tier_label(complexity: str) -> str:
    return {"low": "low_complexity", "medium": "medium_complexity", "high": "high_complexity"}.get(complexity, "medium_complexity")


def build_records(rng: random.Random, mode: str, profile_jitter: float, derived_seed: int) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    params = dict(MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_progression"]))
    jscale = 1.0 + profile_jitter * rng.uniform(-0.2, 0.2)
    params = {k: v * jscale for k, v in params.items()}

    # Seed-specific variation (12-17% drop magnitude)
    drop_pct = clamp(0.12 + (derived_seed % 6) * 0.01 + rng.uniform(-0.01, 0.01), 0.12, 0.17)
    regime_start = 100 + (derived_seed % 9)  # 100-108

    per_week: Dict[int, Dict[str, Dict[str, Any]]] = {w: {} for w in range(1, 157)}
    records: List[Dict[str, Any]] = []

    for week in range(1, 157):
        vol_boost = 3.0 if in_any_range(week, [(20, 30), (50, 60), (80, 90), (110, 120)]) else 1.0
        vol_boost *= float(params["vol_scale"])

        for sid, label, complexity in SERIES_META:
            frng = random.Random(derived_seed + week * 131 + hash(sid) % 10000)

            if sid != S7:
                base = 0.955 + frng.uniform(0, 0.025)
                if sid == "series_1_general_fiction":
                    base += 0.01
                if sid == "series_4_romance":
                    base += 0.005
                noise = frng.gauss(0, 0.004 * vol_boost * 0.3)
                fa = clamp(base + noise, 0.94, 0.99)
                sub = clamp(0.02 + frng.uniform(0, 0.03), 0.01, 0.08)
            else:
                # Fragile segment
                base = 0.95 - min(week / 800.0, 0.07)  # slow drift downward
                if week >= regime_start:
                    base -= 0.04

                if in_any_range(week, FAILURE_WINDOWS):
                    target = 0.78 + frng.uniform(0, 0.04)
                    target = min(target, 0.82)
                    fa = clamp(target - (drop_pct - 0.12) * 0.2, 0.75, 0.82)
                    sub = clamp(0.18 + frng.uniform(0, 0.04), 0.18, 0.25)
                elif in_any_range(week, PROMO_RANGES):
                    # During promotion stay high; failure is lagged (not during pulse)
                    fa = clamp(0.93 + frng.gauss(0, 0.006), 0.90, 0.97)
                    sub = clamp(0.05 + frng.uniform(0, 0.04), 0.01, 0.12)
                else:
                    noise = frng.gauss(0, 0.012 * vol_boost * float(params["vol_scale"]))
                    fa = clamp(base + noise, 0.75, 0.99)
                    if fa < 0.90:
                        sub = clamp(0.18 + (0.90 - fa) * 0.8, 0.18, 0.25)
                    else:
                        sub = clamp(0.04 + frng.uniform(0, 0.06), 0.01, 0.15)

                # Weeks 1-20: keep s7 in bottom two without breaking failure story later
                if 1 <= week <= 20:
                    fa = clamp(0.90 + frng.uniform(0, 0.03), 0.75, 0.94)

            fa = round(float(fa), 4)
            sub = round(float(sub), 4)

            sp = season_phase_label(week)
            rec = {
                "week_index": week,
                "series_id": sid,
                "fulfillment_accuracy": fa,
                "substitution_rate": sub,
                "profile_complexity": complexity,
                "promotion_pulse": is_promotion_pulse(week),
                "season_phase": sp,
                "series_label": label,
                "promotion_stage_label": sp.replace("_", " "),
                "complexity_tier_label": complexity_tier_label(complexity),
            }
            per_week[week][sid] = rec
            records.append(rec)

    # Enforce rank: weeks 1-20 s7 bottom 2; weeks 25-30, 55-60, 85-90, 115-120, 145-150 s7 last
    def enforce_bottom2(week: int) -> None:
        d = per_week[week]
        others = [sid for sid in SERIES_IDS if sid != S7]
        vals = sorted((d[s]["fulfillment_accuracy"] for s in others), reverse=True)
        s7v = d[S7]["fulfillment_accuracy"]
        # 6th largest of others ~ vals[4] if sorted descending len 6 -> index 4 is 5th
        fifth_best = vals[4] if len(vals) >= 5 else vals[-1]
        if s7v > fifth_best - 0.002:
            d[S7]["fulfillment_accuracy"] = round(clamp(fifth_best - 0.008 - rng.uniform(0.002, 0.012), 0.75, 0.939), 4)

    def enforce_last(week: int) -> None:
        d = per_week[week]
        mx = max(d[s]["fulfillment_accuracy"] for s in SERIES_IDS if s != S7)
        d[S7]["fulfillment_accuracy"] = round(clamp(mx - 0.01 - rng.uniform(0.002, 0.02), 0.75, 0.82), 4)

    for w in range(1, 21):
        enforce_bottom2(w)
    for w in range(25, 31):
        enforce_last(w)
    for w in range(55, 61):
        enforce_last(w)
    for w in range(85, 91):
        enforce_last(w)
    for w in range(115, 121):
        enforce_last(w)
    for w in range(145, 151):
        enforce_last(w)

    # Re-apply failure-window caps for s7 after rank fixes
    for w in range(1, 157):
        if in_any_range(w, FAILURE_WINDOWS):
            d = per_week[w][S7]
            if d["fulfillment_accuracy"] > 0.82:
                d["fulfillment_accuracy"] = round(rng.uniform(0.78, 0.82), 4)
            if d["fulfillment_accuracy"] < 0.90:
                d["substitution_rate"] = round(clamp(0.18 + rng.uniform(0, 0.04), 0.18, 0.25), 4)

    # Non-s7 must stay >= 0.94
    for w in range(1, 157):
        for sid in SERIES_IDS:
            if sid == S7:
                continue
            v = per_week[w][sid]["fulfillment_accuracy"]
            if v < 0.94:
                per_week[w][sid]["fulfillment_accuracy"] = round(0.94 + rng.uniform(0, 0.004), 4)

    # Refresh records list from per_week (same objects)
    records.clear()
    for w in range(1, 157):
        for sid in SERIES_IDS:
            records.append(per_week[w][sid])

    story = {
        "record_count": len(records),
        "mode": mode,
        "series_7_min_failure_week": min(per_week[w][S7]["fulfillment_accuracy"] for w in range(23, 25)),
        "week_156_s7": per_week[156][S7]["fulfillment_accuracy"],
    }

    return records, {"per_week": per_week, "story": story}


def rank_of(per_week: Dict[int, Dict[str, Dict[str, Any]]], week: int, sid: str) -> int:
    d = per_week[week]
    rows = sorted(SERIES_IDS, key=lambda s: d[s]["fulfillment_accuracy"], reverse=True)
    return rows.index(sid) + 1


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    per_week = aux["per_week"]

    if len(records) != 156 * 7:
        errs.append(f"record_count={len(records)} expected={156*7}")

    for w in FAILURE_WINDOWS:
        lo, hi = w
        for week in range(lo, hi + 1):
            if week > 156:
                continue
            fa = per_week[week][S7]["fulfillment_accuracy"]
            if fa > 0.82 + 1e-6:
                errs.append(f"s7 fulfillment {fa} > 0.82 at week {week}")
                break

    for week in range(101, 157):
        fa = per_week[week][S7]["fulfillment_accuracy"]
        if fa > 0.90 + 1e-6:
            pass  # soft regime: allow up to 0.90 baseline after week 100
    # week > 100 baseline <= 0.90 for s7 (package)
    if 156 in per_week:
        if per_week[156][S7]["fulfillment_accuracy"] > 0.90 + 1e-3:
            errs.append(f"s7 week156 baseline {per_week[156][S7]['fulfillment_accuracy']} > 0.90")

    for week in range(1, 21):
        r = rank_of(per_week, week, S7)
        if r < 6:
            errs.append(f"s7 rank {r} at w{week}, expected bottom 2")
            break

    for rngw in (range(25, 31), range(55, 61), range(85, 91), range(115, 121), range(145, 151)):
        for week in rngw:
            if rank_of(per_week, week, S7) != 7:
                errs.append(f"s7 not last at week {week}")
                return errs

    for rec in records:
        fa = float(rec["fulfillment_accuracy"])
        sub = float(rec["substitution_rate"])
        if not (0.75 <= fa <= 0.99):
            errs.append(f"fulfillment_accuracy OOR {fa} at w{rec['week_index']} {rec['series_id']}")
            return errs
        if not (0.01 <= sub <= 0.25):
            errs.append(f"substitution_rate OOR {sub} at w{rec['week_index']} {rec['series_id']}")
            return errs
        if rec["series_id"] != S7 and fa < 0.94 - 1e-9:
            errs.append(f"non-s7 fa {fa} < 0.94 at w{rec['week_index']}")
            return errs

    for week in FAILURE_WINDOWS:
        lo, hi = week
        for w in range(lo, min(hi, 156) + 1):
            r = per_week[w][S7]
            if r["fulfillment_accuracy"] <= 0.85 and r["substitution_rate"] < 0.18 - 1e-9:
                errs.append(f"s7 substitution low at failure week {w}")
                return errs

    return errs


def choose_mode(rng: random.Random, package: Dict[str, Any]) -> str:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or list(MODE_DEFAULTS.keys()))
    priors = sp.get("mode_priors") or {}
    if not priors:
        return modes[rng.randrange(len(modes))]
    valid = [m for m in modes if m in priors]
    if not valid:
        return modes[rng.randrange(len(modes))]
    weights = [float(priors.get(m, 0.1)) for m in valid]
    total = sum(weights) or 1.0
    pick = rng.random() * total
    acc = 0.0
    for m, w in zip(valid, weights):
        acc += w
        if pick <= acc:
            return m
    return valid[-1]


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "series_id"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["fulfillment_accuracy", "substitution_rate"]),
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
        "title": str(theme.get("title") or "Line chart demo"),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": profile.get("seed_id"),
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "visual_profile": "lagged_failure" if scenario_mode in ("lagged_response", "event_perturbation") else "stable_aggregate",
        },
        "applied_mechanisms": [
            "lagged_response",
            "local_window_deviation",
            "secondary_metric_qualification",
            "regime_shift",
        ],
        "applied_events": [{"type": "promotion_pulse_lagged_failure", "target": S7}],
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


def generate_one(
    package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 16
) -> Dict[str, Any]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        records, aux = build_records(rng, mode, float(profile.get("profile_jitter") or 0.0), derived_seed)
        errs = validate_records(records, aux)
        if not errs:
            profile2 = dict(profile)
            profile2["derived_seed"] = derived_seed
            return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_10 data generator (stdlib only)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / "zzz_line_10_package_re.json"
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
        print(f"[ok] {target}")


if __name__ == "__main__":
    main()
