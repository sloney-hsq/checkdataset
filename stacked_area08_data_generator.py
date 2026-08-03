#!/usr/bin/env python3
"""Package-driven data generator for stacked_area_08 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "stacked_area_08"
CHART_TYPE = "stacked_area"

STREAMS: Tuple[str, ...] = (
    "standard_run",
    "rework_loop",
    "manual_override",
    "calibration_batches",
    "rush_orders",
    "quality_hold",
    "maintenance_window",
)

STREAM_ORDER = {s: i for i, s in enumerate(STREAMS)}

MODE_DEFAULTS: Dict[str, Dict[str, float]] = {
    "baseline_compositional_progression": {"std_decline": 0.42, "work_gain": 0.55, "night_amp": 1.22, "total_vol": 0.04},
    "hidden_component_decline": {"std_decline": 0.58, "work_gain": 0.72, "night_amp": 1.35, "total_vol": 0.03},
    "component_handoff": {"std_decline": 0.52, "work_gain": 0.88, "night_amp": 1.40, "total_vol": 0.04},
    "normalized_share_shift": {"std_decline": 0.60, "work_gain": 0.68, "night_amp": 1.28, "total_vol": 0.02},
    "optional_event_perturbation": {"std_decline": 0.55, "work_gain": 0.80, "night_amp": 1.45, "total_vol": 0.05},
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def smoothstep(t0: float, t1: float, x: float) -> float:
    if x <= t0:
        return 0.0
    if x >= t1:
        return 1.0
    u = (x - t0) / (t1 - t0)
    return u * u * (3 - 2 * u)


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


def shift_regime_for_hour(h: int) -> str:
    return "night_shift" if 90 <= h <= 120 else "day_shift"


def phase_label_for_hour(h: int) -> str:
    if h <= 56:
        return "pre_patch"
    if h <= 112:
        return "stabilization"
    return "post_patch"


def _raw_shares(
    hour: int,
    rng: random.Random,
    mp: Dict[str, float],
    event_active: bool,
) -> Dict[str, float]:
    t = hour / 168.0
    decline = smoothstep(80.0, 165.0, float(hour))
    std = 0.44 * (1.0 - mp["std_decline"] * decline) + 0.02 * math.sin(hour / 11.0)
    rework = 0.11 + 0.20 * decline * mp["work_gain"] + 0.01 * math.sin((hour + 3) / 9.0)
    manual = 0.09 + 0.16 * decline * mp["work_gain"] + 0.008 * math.cos(hour / 13.0)
    calib = 0.09 + 0.03 * t
    rush = 0.08 + 0.02 * math.sin(hour / 17.0)
    qual = 0.07 + 0.015 * t
    maint = 0.12 - 0.02 * t

    if 90 <= hour <= 120:
        amp = mp["night_amp"]
        rework *= amp
        manual *= amp
        std *= 0.78

    if event_active and 95 <= hour <= 115:
        std *= 0.80
        rework *= 1.28
        manual *= 1.22

    base = {
        "standard_run": max(0.04, std),
        "rework_loop": max(0.04, rework),
        "manual_override": max(0.04, manual),
        "calibration_batches": max(0.03, calib),
        "rush_orders": max(0.03, rush),
        "quality_hold": max(0.03, qual),
        "maintenance_window": max(0.03, maint),
    }
    for k in list(base.keys()):
        base[k] *= 1.0 + rng.uniform(-0.05, 0.05)

    if 1 <= hour <= 50:
        others = [k for k in STREAMS if k != "standard_run"]
        second = max(base[k] for k in others)
        if base["standard_run"] <= second + 0.03:
            base["standard_run"] = second + 0.05 + rng.uniform(0.0, 0.02)

    if 140 <= hour <= 168:
        others = [k for k in STREAMS if k != "standard_run"]
        second = max(base[k] for k in others)
        if base["standard_run"] <= second + 0.01:
            base["standard_run"] = second + 0.03 + rng.uniform(0.0, 0.03)

    s = sum(base.values()) or 1.0
    out = {k: base[k] / s for k in STREAMS}

    if 90 <= hour <= 120:
        for _ in range(80):
            rows = [{"production_stream": k, "processed_units": float(out[k])} for k in STREAMS]
            rk = _rank_hour(rows, "processed_units")
            top_two = {k for k, r in rk.items() if r <= 2}
            if "rework_loop" in top_two or "manual_override" in top_two:
                break
            out["rework_loop"] *= 1.22
            out["manual_override"] *= 1.22
            out["standard_run"] *= 0.94
            for k in ("maintenance_window", "calibration_batches", "rush_orders", "quality_hold"):
                out[k] *= 0.88
            ss = sum(out.values()) or 1.0
            out = {k: out[k] / ss for k in STREAMS}

    if 98 <= hour <= 108:
        out["rework_loop"] = max(out["rework_loop"], out["standard_run"] * 1.12)
        out["manual_override"] = max(out["manual_override"], out["standard_run"] * 1.04)
        out["standard_run"] *= 0.82
        ss = sum(out.values()) or 1.0
        out = {k: out[k] / ss for k in STREAMS}

    if 90 <= hour <= 120:
        for k in STREAMS:
            if k not in ("standard_run", "rework_loop", "manual_override"):
                out[k] = min(float(out[k]), 0.085)
        ss = sum(out.values()) or 1.0
        out = {k: out[k] / ss for k in STREAMS}
        out["rework_loop"] = max(out["rework_loop"], out["standard_run"] * 1.01)
        out["manual_override"] = max(out["manual_override"], out["standard_run"] * 0.94)
        ss = sum(out.values()) or 1.0
        out = {k: out[k] / ss for k in STREAMS}

    if 140 <= hour <= 168:
        second = max(out[k] for k in STREAMS if k != "standard_run")
        if out["standard_run"] <= second + 0.001:
            out["standard_run"] = second + 0.025
            ss = sum(out.values()) or 1.0
            out = {k: out[k] / ss for k in STREAMS}

    return out


def _enforce_volume_ranks(hour: int, hour_rows: List[Dict[str, Any]], rng: random.Random) -> None:
    by_s = {str(r["production_stream"]): r for r in hour_rows}

    def pu(s: str) -> float:
        return float(by_s[s]["processed_units"])

    if 1 <= hour <= 50:
        mx = max(pu(s) for s in STREAMS if s != "standard_run")
        if pu("standard_run") <= mx:
            by_s["standard_run"]["processed_units"] = round(mx + rng.uniform(40.0, 140.0), 2)

    if 140 <= hour <= 168:
        mx = max(pu(s) for s in STREAMS if s != "standard_run")
        if pu("standard_run") <= mx:
            by_s["standard_run"]["processed_units"] = round(mx + rng.uniform(30.0, 120.0), 2)

    if 90 <= hour <= 120:
        for _ in range(12):
            rk = _rank_hour(hour_rows, "processed_units")
            if min(rk.get("rework_loop", 99), rk.get("manual_override", 99)) <= 2:
                break
            by_s["rework_loop"]["processed_units"] = round(
                max(pu("rework_loop"), pu("standard_run") * 1.05) + rng.uniform(25.0, 110.0), 2
            )
            by_s["manual_override"]["processed_units"] = round(
                max(pu("manual_override"), pu("standard_run") * 0.98) + rng.uniform(15.0, 90.0), 2
            )
            for k in ("calibration_batches", "maintenance_window", "rush_orders", "quality_hold"):
                if pu(k) > pu("standard_run") * 0.72:
                    by_s[k]["processed_units"] = round(pu("standard_run") * 0.48 + rng.uniform(0.0, 35.0), 2)

    if 98 <= hour <= 108:
        if pu("rework_loop") <= pu("standard_run"):
            by_s["rework_loop"]["processed_units"] = round(pu("standard_run") * 1.08 + rng.uniform(10.0, 90.0), 2)
        if pu("manual_override") <= pu("standard_run") * 0.98:
            by_s["manual_override"]["processed_units"] = round(pu("standard_run") * 1.02 + rng.uniform(5.0, 70.0), 2)

    for r in hour_rows:
        pu_v = float(r["processed_units"])
        yfac = (
            rng.uniform(0.88, 0.96)
            if r["production_stream"] == "standard_run"
            else (
                rng.uniform(0.50, 0.72)
                if r["production_stream"] in ("rework_loop", "manual_override")
                else rng.uniform(0.62, 0.88)
            )
        )
        r["yield_adjusted_units"] = round(clamp(pu_v * yfac + rng.uniform(-25.0, 25.0), 30.0, 7200.0), 2)


def _hour_total(hour: int, rng: random.Random, mp: Dict[str, float], baseline: float) -> float:
    wave = 420.0 * math.sin(hour / 24.0) + 180.0 * math.sin((hour + 5) / 7.0)
    noise = rng.uniform(-220.0, 220.0)
    mask = 1.0 - mp["total_vol"] * (0.35 if hour > 80 else 0.0)
    total = (baseline + wave + noise) * mask
    return clamp(total, 5200.0, 7800.0)


def build_records(
    rng: random.Random,
    mode: str,
    profile_jitter: float,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    mp = MODE_DEFAULTS.get(mode, MODE_DEFAULTS["baseline_compositional_progression"])
    event_active = mode == "optional_event_perturbation"
    baseline_total = 6480.0 + 140.0 * profile_jitter
    records: List[Dict[str, Any]] = []
    per_hour: Dict[int, List[Dict[str, Any]]] = {}
    totals_track: List[float] = []

    for hour in range(1, 169):
        shares = _raw_shares(hour, rng, mp, event_active)
        total = _hour_total(hour, rng, mp, baseline_total)
        totals_track.append(total)
        hour_rows: List[Dict[str, Any]] = []
        for stream in STREAMS:
            share = clamp(shares[stream], 0.02, 0.55)
            pu = clamp(total * share + rng.uniform(-95.0, 95.0), 50.0, 8500.0)
            row = {
                "time_index": hour,
                "production_stream": stream,
                "processed_units": round(pu, 2),
                "yield_adjusted_units": 0.0,
                "shift_regime": shift_regime_for_hour(hour),
                "phase_label": phase_label_for_hour(hour),
            }
            hour_rows.append(row)
        _enforce_volume_ranks(hour, hour_rows, rng)
        per_hour[hour] = hour_rows
        records.extend(hour_rows)

    story = {
        "record_count": len(records),
        "mode": mode,
        "hour_total_mean_early": round(statistics.fmean(totals_track[:49]), 2),
        "hour_total_mean_late": round(statistics.fmean(totals_track[99:]), 2),
    }
    return records, {"per_hour": per_hour, "story": story}


def _rank_hour(rows: List[Dict[str, Any]], field: str) -> Dict[str, int]:
    ordered = sorted(
        rows,
        key=lambda r: (float(r.get(field) or 0), -STREAM_ORDER.get(str(r.get("production_stream")), 99)),
        reverse=True,
    )
    return {str(r["production_stream"]): i + 1 for i, r in enumerate(ordered)}


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    if len(records) != 168 * len(STREAMS):
        errs.append(f"record_count={len(records)} expected={168 * len(STREAMS)}")

    per_hour: Dict[int, List[Dict[str, Any]]] = aux["per_hour"]
    baseline_totals = [
        sum(float(r["processed_units"]) for r in per_hour[h])
        for h in range(1, 51)
    ]
    base_ref = statistics.fmean(baseline_totals) if baseline_totals else 1.0

    for h in range(1, 169):
        rows = per_hour[h]
        ranks = _rank_hour(rows, "processed_units")
        if 1 <= h <= 50:
            if ranks.get("standard_run", 99) != 1:
                errs.append(f"standard_run not rank1 in hour {h}")
                break
        if 90 <= h <= 120:
            r1, r2 = ranks.get("rework_loop", 99), ranks.get("manual_override", 99)
            if min(r1, r2) > 2:
                errs.append(f"workaround not top2 at hour {h} ranks={ranks}")
                break
        if 140 <= h <= 168:
            if ranks.get("standard_run", 99) != 1:
                errs.append(f"standard_run not rank1 late window hour {h}")
                break

    late_totals = [sum(float(r["processed_units"]) for r in per_hour[h]) for h in range(80, 169)]
    if late_totals and base_ref > 0:
        lm = statistics.fmean(late_totals)
        if abs(lm - base_ref) / base_ref > 0.11:
            errs.append(f"total drift vs early baseline too high ratio={(abs(lm-base_ref)/base_ref):.4f}")

    night_hours = [h for h in range(90, 121) if _rank_hour(per_hour[h], "processed_units").get("standard_run", 1) > 1]
    if not night_hours:
        errs.append("need at least one hour in 90-120 where standard_run is not rank1 for reversal story")
    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "time_index"),
        "group_by_field": str(sc.get("group_by_field") or "production_stream"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["processed_units", "yield_adjusted_units"]),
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
            "visual_profile": "event_driven_sudden_change" if scenario_mode in ("component_handoff", "optional_event_perturbation") else "gradual_takeover",
        },
        "applied_mechanisms": [
            "total_growth_with_hidden_decline",
            "component_handoff",
            "phase_sensitive_component_importance",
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


def generate_one(package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 48) -> Dict[str, Any]:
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
    package_path = Path(args.package) if args.package else root / "zzz_stacked_area_08_package_re.json"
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
