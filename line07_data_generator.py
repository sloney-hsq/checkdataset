#!/usr/bin/env python3
"""Package-driven data generator for line_07 (stdlib only). Home-appliance support hubs, 160 weeks."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_07"
CHART_TYPE = "line"

HUBS: Tuple[str, ...] = (
    "Hub_A",
    "Hub_B",
    "Hub_C",
    "Hub_D",
    "Hub_E",
    "Hub_F",
    "Hub_G",
    "Hub_H",
)
FAST_HUBS = frozenset({"Hub_D", "Hub_F"})
STABLE_QUALITY = frozenset({"Hub_A", "Hub_E"})

TOTAL_WEEKS = 160

RESOLUTION_RANGE = (8.0, 45.0)
COMPLAINT_RANGE = (0.02, 0.35)

SCENARIO_MODES = ["baseline_progression", "lagged_response", "regime_shift", "event_perturbation"]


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


def _interp(a: float, b: float, w: int, w0: int, w1: int) -> float:
    if w1 <= w0:
        return a
    t = (w - w0) / float(w1 - w0)
    t = clamp(t, 0.0, 1.0)
    return a + (b - a) * t


def resolution_value(hub: str, week: int, rng: random.Random, mode: str) -> float:
    """Primary trajectory; Hub_D/F fast decline after week 12."""
    noise = rng.gauss(0, 0.35)
    if hub in FAST_HUBS:
        if week <= 12:
            v = _interp(38.5, 33.0, week, 1, 12) + noise
        elif week <= 48:
            v = _interp(33.0, 12.5, week, 12, 48) + rng.gauss(0, 0.45)
        else:
            v = _interp(12.5, 10.0, week, 48, 160) + rng.gauss(0, 0.25)
    elif hub in STABLE_QUALITY:
        v = _interp(35.0, 19.0, week, 1, 160) + rng.gauss(0, 0.4)
    else:
        v = _interp(33.5, 16.5, week, 1, 140) + rng.gauss(0, 0.42)

    if mode == "event_perturbation" and 60 <= week <= 65:
        v += rng.uniform(2.0, 5.0)
    return clamp(v + noise * 0.1, *RESOLUTION_RANGE)


def complaint_value(
    hub: str,
    week: int,
    rng: random.Random,
    surge_start: int,
) -> float:
    """repeat_complaint_rate; surge for Hub_D/F after surge_start (week 12 + lag)."""
    if week < surge_start:
        base = 0.06 + rng.gauss(0, 0.008)
        return clamp(base, *COMPLAINT_RANGE)

    t = (week - surge_start) / 45.0
    t = clamp(t, 0.0, 2.5)

    if hub in FAST_HUBS:
        base = 0.09 + 0.20 * (1.0 - math.exp(-t * 1.4)) + rng.gauss(0, 0.02)
        if 24 <= week <= 40:
            base += 0.04
    elif hub in STABLE_QUALITY:
        base = 0.065 + rng.gauss(0, 0.012)
    else:
        base = 0.10 + 0.10 * (1.0 - math.exp(-t * 0.9)) + rng.gauss(0, 0.018)

    return clamp(base, *COMPLAINT_RANGE)


def build_per_hub_week(
    rng: random.Random,
    mode: str,
    profile_jitter: float,
) -> Tuple[Dict[str, Dict[int, Dict[str, Any]]], Dict[str, Any]]:
    lag_weeks = 6 + rng.randint(0, 4)
    surge_start = int(12 + lag_weeks)

    pj = 1.0 + profile_jitter * rng.uniform(-0.2, 0.2)

    per: Dict[str, Dict[int, Dict[str, Any]]] = {h: {} for h in HUBS}

    for w in range(1, TOTAL_WEEKS + 1):
        for hub in HUBS:
            res = resolution_value(hub, w, rng, mode) * pj
            res = clamp(res, *RESOLUTION_RANGE)
            comp = complaint_value(hub, w, rng, surge_start)

            triage = "v1_legacy" if w <= 11 else "v2_new_script"
            phase = "pre_launch" if w <= 11 else "post_launch"
            cmix = round(rng.uniform(0.7, 1.3), 3)

            per[hub][w] = {
                "service_hub": hub,
                "week_index": w,
                "resolution_minutes": round(res, 2),
                "repeat_complaint_rate": round(comp, 4),
                "triage_version": triage,
                "case_mix_index": cmix,
                "phase_label": phase,
            }

    _enforce_speed_window(per, rng)
    _enforce_quality_window(per, rng)

    records: List[Dict[str, Any]] = []
    for w in range(1, TOTAL_WEEKS + 1):
        for hub in HUBS:
            records.append(per[hub][w])

    story = {
        "record_count": len(records),
        "mode": mode,
        "lag_weeks_after_launch": lag_weeks,
        "complaint_surge_start_week": surge_start,
        "profile_jitter_applied": round(profile_jitter, 4),
        "mean_complaint_24_40": {
            h: round(
                statistics.fmean(per[h][wk]["repeat_complaint_rate"] for wk in range(24, 41)),
                4,
            )
            for h in HUBS
        },
        "speed_improvement_1_16": {
            h: round(
                (per[h][1]["resolution_minutes"] - per[h][16]["resolution_minutes"]) / 15.0,
                5,
            )
            for h in HUBS
        },
    }
    return per, story


def _enforce_speed_window(per: Dict[str, Dict[int, Dict[str, Any]]], rng: random.Random) -> None:
    """Hub_D and Hub_F must be top-2 on (r1 - r16) / 15 among all hubs."""
    for _ in range(80):
        rates = {
            h: (per[h][1]["resolution_minutes"] - per[h][16]["resolution_minutes"]) / 15.0
            for h in HUBS
        }
        sorted_h = sorted(HUBS, key=lambda x: rates[x], reverse=True)
        if sorted_h[0] in FAST_HUBS and sorted_h[1] in FAST_HUBS:
            return
        for h in FAST_HUBS:
            for w in range(2, 17):
                per[h][w]["resolution_minutes"] = round(
                    clamp(
                        per[h][w]["resolution_minutes"] - rng.uniform(0.15, 0.45),
                        *RESOLUTION_RANGE,
                    ),
                    2,
                )
        for h in HUBS:
            if h not in FAST_HUBS:
                for w in range(2, 17):
                    per[h][w]["resolution_minutes"] = round(
                        clamp(
                            per[h][w]["resolution_minutes"] + rng.uniform(0.05, 0.25),
                            *RESOLUTION_RANGE,
                        ),
                        2,
                    )


def _enforce_quality_window(per: Dict[str, Dict[int, Dict[str, Any]]], rng: random.Random) -> None:
    """Weeks 24-40: Hub_D, Hub_F in worst-3 mean complaint; Hub_A, Hub_E in best-3 mean complaint."""
    for _ in range(120):

        def mean_c(hub: str) -> float:
            return statistics.fmean(per[hub][wk]["repeat_complaint_rate"] for wk in range(24, 41))

        by_c = sorted(((mean_c(h), h) for h in HUBS), key=lambda x: x[0])
        lowest3 = {by_c[0][1], by_c[1][1], by_c[2][1]}
        highest3 = {by_c[-1][1], by_c[-2][1], by_c[-3][1]}

        ok_low = STABLE_QUALITY.issubset(lowest3)
        ok_high = FAST_HUBS.issubset(highest3)
        if ok_low and ok_high:
            return

        for wk in range(24, 41):
            for h in FAST_HUBS:
                per[h][wk]["repeat_complaint_rate"] = round(
                    clamp(
                        per[h][wk]["repeat_complaint_rate"] + rng.uniform(0.01, 0.04),
                        *COMPLAINT_RANGE,
                    ),
                    4,
                )
            for h in STABLE_QUALITY:
                per[h][wk]["repeat_complaint_rate"] = round(
                    clamp(
                        per[h][wk]["repeat_complaint_rate"] - rng.uniform(0.008, 0.03),
                        *COMPLAINT_RANGE,
                    ),
                    4,
                )


def flatten_records(per: Dict[str, Dict[int, Dict[str, Any]]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for w in range(1, TOTAL_WEEKS + 1):
        for hub in HUBS:
            out.append(per[hub][w])
    return out


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    if len(records) != TOTAL_WEEKS * len(HUBS):
        errs.append(f"record_count={len(records)} expected={TOTAL_WEEKS * len(HUBS)}")

    per: Dict[str, Dict[int, Dict[str, Any]]] = {h: {} for h in HUBS}
    for r in records:
        h = str(r.get("service_hub", ""))
        w = int(r.get("week_index", 0))
        if h in per and 1 <= w <= TOTAL_WEEKS:
            per[h][w] = r

    for r in records:
        rm = float(r["resolution_minutes"])
        cr = float(r["repeat_complaint_rate"])
        if not (RESOLUTION_RANGE[0] <= rm <= RESOLUTION_RANGE[1]):
            errs.append(f"resolution_minutes out of range hub={r.get('service_hub')} w={r.get('week_index')}")
        if not (COMPLAINT_RANGE[0] <= cr <= COMPLAINT_RANGE[1]):
            errs.append(f"repeat_complaint_rate out of range hub={r.get('service_hub')} w={r.get('week_index')}")

    rates = {
        h: (per[h][1]["resolution_minutes"] - per[h][16]["resolution_minutes"]) / 15.0 for h in HUBS
    }
    sorted_h = sorted(HUBS, key=lambda x: rates[x], reverse=True)
    if not (sorted_h[0] in FAST_HUBS and sorted_h[1] in FAST_HUBS):
        errs.append(f"speed rank weeks 1-16: top2={sorted_h[0]},{sorted_h[1]} expected Hub_D/F")

    def mean_c(hub: str) -> float:
        return statistics.fmean(per[hub][wk]["repeat_complaint_rate"] for wk in range(24, 41))

    by_c = sorted(((mean_c(h), h) for h in HUBS), key=lambda x: x[0])
    lowest3 = {by_c[0][1], by_c[1][1], by_c[2][1]}
    highest3 = {by_c[-1][1], by_c[-2][1], by_c[-3][1]}
    if not STABLE_QUALITY.issubset(lowest3):
        errs.append("Hub_A/Hub_E not in best-3 mean complaint weeks 24-40")
    if not FAST_HUBS.issubset(highest3):
        errs.append("Hub_D/Hub_F not in worst-3 mean complaint weeks 24-40")

    return errs


def build_records(
    rng: random.Random,
    mode: str,
    profile_jitter: float,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    per, story = build_per_hub_week(rng, mode, profile_jitter)
    records = flatten_records(per)
    return records, story


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    ts = package.get("theme_spec") or {}
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "week_index"),
        "group_by_field": str(sc.get("group_by_field") or "service_hub"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["resolution_minutes", "repeat_complaint_rate"]),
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
    ts = package.get("theme_spec") or {}
    instance_id = f"{slug}_{profile.get('seed_id')}_{instance_index:04d}"
    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": slug,
        "title": str(theme.get("title") or ""),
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
            "lagged_response",
            "regime_shift",
            "secondary_metric_qualification",
        ],
        "applied_events": [
            {"type": "triage_script_launch", "week": 12, "triage_version": "v2_new_script"},
            {"type": "complaint_surge_window", "weeks": [21, 40], "target_hubs": ["Hub_D", "Hub_F"]},
        ],
        "field_roles": build_field_roles(package),
        "configuration": {
            "title": str(theme.get("title") or ""),
            "series_configuration": ts.get("series_configuration") or {},
            "metric_pairs": ts.get("metric_pairs") or {},
            "layout_candidates": ts.get("layout_candidates") or [],
        },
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
        records, story = build_records(rng, mode, jitter)
        errs = validate_records(records)
        if errs:
            continue
        profile2 = dict(profile)
        profile2["derived_seed"] = derived_seed
        return build_instance_payload(package, records, profile2, mode, story, instance_index)
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_07 data generator")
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
