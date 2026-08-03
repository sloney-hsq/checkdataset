#!/usr/bin/env python3
"""Package-driven data generator for line_03 (stdlib only).

Theme: Harbor logistics — dock clearance times across 52 storm-season days.
7 terminal clusters, 2 metrics (clearance_minutes, queue_overrun_rate).
3 storm windows: days 11-12, 27-28, 43-44.
Coastal-B is the hidden winner during pre-storm windows.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

THEME_SLUG = "line_03"
CHART_TYPE = "line"

SERIES_IDS: Tuple[str, ...] = (
    "Inland-A", "Inland-B", "Inland-C",
    "Coastal-B", "Coastal-C", "Coastal-D",
    "Hybrid-E",
)

ROUTE_TYPE_MAP: Dict[str, str] = {
    "Inland-A": "inland_primary",
    "Inland-B": "inland_secondary",
    "Inland-C": "inland_secondary",
    "Coastal-B": "coastal_emergency",
    "Coastal-C": "coastal_emergency",
    "Coastal-D": "coastal_emergency",
    "Hybrid-E": "hybrid_flex",
}

STORM_WINDOWS: Tuple[Tuple[int, int], ...] = ((11, 12), (27, 28), (43, 44))
STORM_DAYS = frozenset(d for w in STORM_WINDOWS for d in range(w[0], w[1] + 1))

CLEARANCE_RANGE = (15.0, 95.0)
QUEUE_RANGE = (0.05, 0.45)
TOTAL_DAYS = 52

SCENARIO_MODES = [
    "baseline_progression",
    "local_global_mismatch",
    "lagged_response",
    "event_perturbation",
    "crossing_series",
    "volatility_concentration",
]
MODE_PRIORS = {
    "baseline_progression": 0.15,
    "local_global_mismatch": 0.25,
    "lagged_response": 0.20,
    "event_perturbation": 0.20,
    "crossing_series": 0.10,
    "volatility_concentration": 0.10,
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
    modes = list(sp.get("scenario_modes") or SCENARIO_MODES)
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


def phase_label_for_day(day: int) -> str:
    if day in STORM_DAYS:
        return "pre_storm"
    for start, end in STORM_WINDOWS:
        if day > end:
            return "post_storm"
    return "normal"


def phase_label_deterministic(day: int) -> str:
    """Proper phase_label: pre_storm during storm days, post_storm right after, else normal."""
    if day in STORM_DAYS:
        return "pre_storm"
    # Check if within 5 days after any storm window
    for start, end in STORM_WINDOWS:
        if end < day <= end + 5:
            return "post_storm"
    return "normal"


def event_stage_label(day: int, window_idx: int) -> str:
    """Stage label for the given storm window (0=first, 1=second, 2=third)."""
    prefix_map = {0: "storm_1", 1: "storm_2", 2: "storm_3"}
    prefix = prefix_map[window_idx]
    start, end = STORM_WINDOWS[window_idx]
    if day < start:
        return f"before_{prefix}"
    if day <= end:
        return f"in_{prefix}"
    return f"after_{prefix}"


# ---- Baseline clearance_minutes profiles per series ----
# (baseline_min, baseline_max, storm_spike_factor, post_storm_factor)
SERIES_PROFILES: Dict[str, Dict[str, float]] = {
    "Inland-A":   {"base_lo": 18.0, "base_hi": 22.0, "storm_mult": 1.8,  "recovery_days": 3, "queue_base": 0.10},
    "Inland-B":   {"base_lo": 22.0, "base_hi": 28.0, "storm_mult": 1.5,  "recovery_days": 4, "queue_base": 0.12},
    "Inland-C":   {"base_lo": 24.0, "base_hi": 30.0, "storm_mult": 1.35, "recovery_days": 3, "queue_base": 0.13},
    "Coastal-B":  {"base_lo": 24.0, "base_hi": 28.0, "storm_mult": 0.62, "recovery_days": 1, "queue_base": 0.08},
    "Coastal-C":  {"base_lo": 26.0, "base_hi": 32.0, "storm_mult": 0.85, "recovery_days": 2, "queue_base": 0.09},
    "Coastal-D":  {"base_lo": 28.0, "base_hi": 34.0, "storm_mult": 0.90, "recovery_days": 2, "queue_base": 0.10},
    "Hybrid-E":   {"base_lo": 22.0, "base_hi": 30.0, "storm_mult": 1.10, "recovery_days": 2, "queue_base": 0.09},
}


def _days_since_storm_end(day: int) -> int:
    """How many days since the last storm window ended (0 if in or before first storm)."""
    last_end = 0
    for start, end in STORM_WINDOWS:
        if day > end:
            last_end = end
    return max(0, day - last_end) if last_end > 0 else 999


def _in_storm_window(day: int) -> bool:
    return day in STORM_DAYS


def _storm_window_of_day(day: int) -> Optional[Tuple[int, int]]:
    for w in STORM_WINDOWS:
        if w[0] <= day <= w[1]:
            return w
    return None


def build_records(
    rng: random.Random,
    mode: str,
    profile_jitter: float,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Generate 364 records (52 days × 7 series) satisfying all rank constraints."""
    records: List[Dict[str, Any]] = []
    per_day: Dict[int, List[Dict[str, Any]]] = {}

    # Noise amplitude per mode
    noise_amp = {
        "baseline_progression": 0.8,
        "local_global_mismatch": 1.0,
        "lagged_response": 0.9,
        "event_perturbation": 1.1,
        "crossing_series": 1.2,
        "volatility_concentration": 1.5,
    }.get(mode, 1.0)

    # Trend direction (slight upward or flat for different seeds)
    inland_drift = rng.uniform(-0.05, 0.12)  # slight season drift for inland

    # Pre-generate baseline series for each day
    for day in range(1, TOTAL_DAYS + 1):
        in_storm = _in_storm_window(day)
        phase = phase_label_deterministic(day)
        days_since = _days_since_storm_end(day)

        day_rows: List[Dict[str, Any]] = []
        for sid in SERIES_IDS:
            prof = SERIES_PROFILES[sid]
            base = rng.uniform(prof["base_lo"], prof["base_hi"])

            # Add trend
            if sid.startswith("Inland"):
                base += inland_drift * (day - 1)

            # Add noise
            noise = rng.gauss(0, noise_amp * (base * 0.04))
            base = clamp(base + noise, CLEARANCE_RANGE[0], CLEARANCE_RANGE[1])

            if in_storm:
                base = clamp(base * prof["storm_mult"], CLEARANCE_RANGE[0], CLEARANCE_RANGE[1])
            
            # Post-storm elevation for clearance (only inland gets delayed congestion)
            if phase == "post_storm" and sid.startswith("Inland") and days_since <= 5:
                base = clamp(base * (1.0 + 0.12 * (1.0 - days_since / 5.0)), CLEARANCE_RANGE[0], CLEARANCE_RANGE[1])

            clearance = round(base, 2)

            # queue_overrun_rate
            qbase = prof["queue_base"]
            # Post-storm lag for inland: elevated for 3-5 days
            if sid.startswith("Inland"):
                if phase == "post_storm" and days_since <= 5:
                    lag_factor = 1.0 + 0.40 * (1.0 - days_since / 5.5)
                    qbase = clamp(qbase * lag_factor, QUEUE_RANGE[0], QUEUE_RANGE[1])
                elif in_storm:
                    qbase = clamp(qbase * 1.15, QUEUE_RANGE[0], QUEUE_RANGE[1])
            elif sid.startswith("Coastal"):
                if in_storm or (phase == "post_storm" and days_since <= 2):
                    qbase = clamp(qbase * 0.85, QUEUE_RANGE[0], QUEUE_RANGE[1])
            queue_noise = rng.gauss(0, qbase * 0.08)
            queue = clamp(qbase + queue_noise, QUEUE_RANGE[0], QUEUE_RANGE[1])

            row: Dict[str, Any] = {
                "series_id": sid,
                "day_index": day,
                "clearance_minutes": clearance,
                "queue_overrun_rate": round(queue, 4),
                "storm_alert_flag": in_storm,
                "route_type": ROUTE_TYPE_MAP[sid],
                "phase_label": phase,
                "event_1_stage_label": event_stage_label(day, 0),
                "event_2_stage_label": event_stage_label(day, 1),
                "event_3_stage_label": event_stage_label(day, 2),
            }
            day_rows.append(row)

        per_day[day] = day_rows
        records.extend(day_rows)

    # Enforce rank constraints (post-generation correction)
    _enforce_rank_constraints(per_day, rng, profile_jitter)

    # Rebuild flat records list
    records = []
    for day in range(1, TOTAL_DAYS + 1):
        records.extend(per_day[day])

    story = _build_story(per_day)
    return records, {"per_day": per_day, "story": story}


def _storm_min_inland_rank(day: int) -> int:
    """Inland-A must be at this rank or worse (higher rank number) on storm days."""
    if day in (11, 12) or day in (43, 44):
        return 4
    if day in (27, 28):
        return 3
    return 4


def _enforce_rank_constraints(
    per_day: Dict[int, List[Dict[str, Any]]],
    rng: random.Random,
    profile_jitter: float,
) -> None:
    """Post-hoc enforcement of rank constraints for clearance_minutes."""

    def set_clearance(rows: List[Dict[str, Any]], sid: str, val: float) -> None:
        for r in rows:
            if r["series_id"] == sid:
                r["clearance_minutes"] = round(clamp(val, CLEARANCE_RANGE[0], CLEARANCE_RANGE[1]), 2)
                return

    def rank_of(rows: List[Dict[str, Any]], sid: str) -> int:
        sorted_rows = sorted(rows, key=lambda r: float(r["clearance_minutes"]))
        for i, r in enumerate(sorted_rows):
            if r["series_id"] == sid:
                return i + 1
        return 99

    jitter = 1.0 + profile_jitter * 0.05

    for day in range(1, TOTAL_DAYS + 1):
        rows = per_day[day]
        in_storm = day in STORM_DAYS

        if in_storm:
            min_r = _storm_min_inland_rank(day)
            cb = rng.uniform(16.0, 18.0) * jitter
            set_clearance(rows, "Coastal-B", cb)
            if min_r >= 4:
                set_clearance(rows, "Inland-B", rng.uniform(19.5, 23.0) * jitter)
                set_clearance(rows, "Coastal-C", rng.uniform(24.0, 27.5) * jitter)
                ia = rng.uniform(36.0, 42.0) * jitter
                set_clearance(rows, "Inland-A", ia)
                set_clearance(rows, "Inland-C", rng.uniform(27.5, 30.5) * jitter)
                set_clearance(rows, "Coastal-D", rng.uniform(30.5, 33.5) * jitter)
                set_clearance(rows, "Hybrid-E", rng.uniform(33.5, 35.8) * jitter)
            else:
                set_clearance(rows, "Inland-B", rng.uniform(19.0, 22.5) * jitter)
                ia = rng.uniform(34.0, 40.0) * jitter
                set_clearance(rows, "Inland-A", ia)
                set_clearance(rows, "Inland-C", ia + rng.uniform(2.0, 6.0))
                set_clearance(rows, "Coastal-C", ia + rng.uniform(6.5, 10.0))
                set_clearance(rows, "Coastal-D", ia + rng.uniform(10.5, 14.0))
                set_clearance(rows, "Hybrid-E", ia + rng.uniform(1.0, 4.0))
        else:
            sorted_rows = sorted(rows, key=lambda r: float(r["clearance_minutes"]))
            inland_a_rank = rank_of(rows, "Inland-A")
            if inland_a_rank > 2:
                best_clear = float(sorted_rows[0]["clearance_minutes"])
                new_val = best_clear - rng.uniform(0.4, 2.0)
                set_clearance(rows, "Inland-A", clamp(new_val, CLEARANCE_RANGE[0], 26.0))


def _build_story(per_day: Dict[int, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Compute story metadata from generated data."""
    # Average clearance_minutes per series
    series_totals: Dict[str, List[float]] = {sid: [] for sid in SERIES_IDS}
    storm_ranks: Dict[str, List[int]] = {sid: [] for sid in SERIES_IDS}
    normal_ranks: Dict[str, List[int]] = {sid: [] for sid in SERIES_IDS}

    for day, rows in per_day.items():
        in_storm = day in STORM_DAYS
        sorted_rows = sorted(rows, key=lambda r: float(r["clearance_minutes"]))
        rank_map = {r["series_id"]: i + 1 for i, r in enumerate(sorted_rows)}
        for r in rows:
            sid = r["series_id"]
            series_totals[sid].append(float(r["clearance_minutes"]))
            if in_storm:
                storm_ranks[sid].append(rank_map[sid])
            else:
                normal_ranks[sid].append(rank_map[sid])

    avg_clearance = {sid: round(sum(v) / len(v), 2) for sid, v in series_totals.items() if v}
    avg_storm_rank = {sid: round(sum(v) / len(v), 2) for sid, v in storm_ranks.items() if v}
    avg_normal_rank = {sid: round(sum(v) / len(v), 2) for sid, v in normal_ranks.items() if v}

    return {
        "record_count": TOTAL_DAYS * len(SERIES_IDS),
        "storm_windows": [list(w) for w in STORM_WINDOWS],
        "avg_clearance_minutes": avg_clearance,
        "avg_storm_rank_clearance": avg_storm_rank,
        "avg_normal_rank_clearance": avg_normal_rank,
        "coastal_b_storm_leader": all(r <= 2 for r in storm_ranks.get("Coastal-B", [1])),
        "inland_a_normal_leader": all(r <= 2 for r in normal_ranks.get("Inland-A", [1])),
    }


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []

    expected_count = TOTAL_DAYS * len(SERIES_IDS)
    if len(records) != expected_count:
        errs.append(f"record_count={len(records)} expected={expected_count}")

    per_day = aux["per_day"]

    for day in range(1, TOTAL_DAYS + 1):
        rows = per_day[day]
        in_storm = day in STORM_DAYS

        # Check clearance range
        for r in rows:
            c = float(r["clearance_minutes"])
            q = float(r["queue_overrun_rate"])
            if not (CLEARANCE_RANGE[0] <= c <= CLEARANCE_RANGE[1]):
                errs.append(f"clearance_minutes={c} out of range day={day} sid={r['series_id']}")
            if not (QUEUE_RANGE[0] <= q <= QUEUE_RANGE[1]):
                errs.append(f"queue_overrun_rate={q} out of range day={day} sid={r['series_id']}")

        sorted_rows = sorted(rows, key=lambda r: float(r["clearance_minutes"]))
        rank_map = {r["series_id"]: i + 1 for i, r in enumerate(sorted_rows)}

        if in_storm:
            coastal_b_rank = rank_map.get("Coastal-B", 99)
            inland_a_rank = rank_map.get("Inland-A", 99)
            min_inland_r = _storm_min_inland_rank(day)
            if coastal_b_rank != 1:
                errs.append(f"Coastal-B rank={coastal_b_rank} during storm day={day} (expected 1)")
            if inland_a_rank < min_inland_r:
                errs.append(
                    f"Inland-A rank={inland_a_rank} during storm day={day} (expected >={min_inland_r})"
                )
            if any(not bool(r.get("storm_alert_flag")) for r in rows):
                errs.append(f"storm_alert_flag must be true for all rows day={day}")
            if any(str(r.get("phase_label")) != "pre_storm" for r in rows):
                errs.append(f"phase_label must be pre_storm for all rows day={day}")
        else:
            inland_a_rank = rank_map.get("Inland-A", 99)
            if inland_a_rank > 2:
                errs.append(f"Inland-A rank={inland_a_rank} on non-storm day={day} (expected <=2)")
            if any(r.get("storm_alert_flag") for r in rows):
                errs.append(f"storm_alert_flag must be false for all rows day={day}")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    ts = package.get("theme_spec") or {}
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "day_index"),
        "group_by_field": str(sc.get("group_by_field") or "series_id"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["clearance_minutes", "queue_overrun_rate"]),
        "tooltip_contract": ts.get("tooltip_contract") or {},
    }


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or SCENARIO_MODES))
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
        "title": str(theme.get("title") or "Crossover Visible Only in the Pre-Storm Dispatch Window"),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": profile.get("seed_id"),
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "profile_jitter": profile.get("profile_jitter", 0.0),
        },
        "applied_mechanisms": [
            "crossing_trajectories",
            "local_window_deviation",
            "lagged_response",
            "secondary_metric_qualification",
        ],
        "applied_events": [
            {"type": "storm_dispatch_surge", "windows": [[11, 12], [27, 28], [43, 44]],
             "affected": ["Inland-A", "Inland-B", "Inland-C"]},
            {"type": "coastal_emergency_routing", "windows": [[11, 12], [27, 28], [43, 44]],
             "affected": ["Coastal-B"]},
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 16) -> Dict[str, Any]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        jitter = float(profile.get("profile_jitter") or 0.0)
        records, aux = build_records(rng, mode, jitter)
        errs = validate_records(records, aux)
        if errs:
            continue
        profile2 = dict(profile)
        profile2["derived_seed"] = derived_seed
        return build_instance_payload(package, records, profile2, mode, aux["story"], instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_03 data generator")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / f"zzz_{THEME_SLUG}_package_re.json"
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
                        "scenario_mode": SCENARIO_MODES[i % len(SCENARIO_MODES)],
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
        print(f"[ok] {target.name}")


if __name__ == "__main__":
    main()
