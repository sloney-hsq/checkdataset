#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_ID = "calendar_01"
CHART_TYPE = "calendar"
PACKAGE_NAME = "zzz_calendar_01_package_re.json"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
WEEKDAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MODE_PROFILES: Dict[str, Dict[str, Any]] = {
    "baseline_calendar_cycle": {
        "base_level": 87.8,
        "seasonal_amp": 2.3,
        "monthly_amp": 1.1,
        "promo_penalty": (7.5, 11.5),
        "after_penalty": (3.0, 6.0),
        "friday_penalty": (15.0, 20.0),
        "weekend_penalty": (0.3, 1.2),
        "noise": 1.4,
    },
    "recurring_weekday_stress": {
        "base_level": 86.8,
        "seasonal_amp": 2.0,
        "monthly_amp": 1.3,
        "promo_penalty": (6.5, 10.5),
        "after_penalty": (4.5, 7.5),
        "friday_penalty": (18.0, 23.5),
        "weekend_penalty": (0.2, 1.0),
        "noise": 1.2,
    },
    "promotion_displacement": {
        "base_level": 87.1,
        "seasonal_amp": 2.6,
        "monthly_amp": 1.4,
        "promo_penalty": (5.5, 9.0),
        "after_penalty": (5.0, 8.0),
        "friday_penalty": (20.0, 26.0),
        "weekend_penalty": (0.4, 1.3),
        "noise": 1.5,
    },
    "local_burst_cluster": {
        "base_level": 86.9,
        "seasonal_amp": 2.9,
        "monthly_amp": 1.7,
        "promo_penalty": (7.0, 11.0),
        "after_penalty": (4.0, 7.0),
        "friday_penalty": (17.5, 24.0),
        "weekend_penalty": (0.3, 1.1),
        "noise": 1.6,
    },
    "optional_event_perturbation": {
        "base_level": 86.7,
        "seasonal_amp": 2.5,
        "monthly_amp": 1.5,
        "promo_penalty": (7.0, 10.0),
        "after_penalty": (4.5, 8.0),
        "friday_penalty": (19.0, 25.5),
        "weekend_penalty": (0.3, 1.2),
        "noise": 1.6,
    },
}


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def parse_numeric_range(text: str, fallback_low: float, fallback_high: float) -> Tuple[float, float]:
    parts = text.replace("from", "").replace("to", ",").split(",")
    nums: List[float] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        try:
            nums.append(float(part))
        except ValueError:
            continue
    if len(nums) >= 2:
        return nums[0], nums[1]
    return fallback_low, fallback_high


def parse_date_range(text: str) -> Tuple[datetime, datetime]:
    text = text.strip().replace("from", "").replace("to", ",")
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) >= 2:
        return datetime.strptime(parts[0], "%Y-%m-%d"), datetime.strptime(parts[1], "%Y-%m-%d")
    return datetime(2023, 1, 1), datetime(2024, 12, 31)


def categories_from_constraint(text: str) -> List[str]:
    values: List[str] = []
    for piece in text.split("'"):
        if piece and piece not in {"one of: ", ", ", "true or false"} and "," not in piece and ":" not in piece:
            values.append(piece)
    if values:
        return values
    if "true or false" in text:
        return ["true", "false"]
    return []


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def pick_scenario_mode(package: Dict[str, Any], rng: random.Random) -> str:
    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    priors = policy.get("mode_priors", {})
    if priors:
        modes = list(priors.keys())
        weights = [float(priors[m]) for m in modes]
        return rng.choices(modes, weights=weights, k=1)[0]
    modes = policy.get("scenario_modes", [])
    return str(modes[0]) if modes else "baseline_calendar_cycle"


def build_constraints(package: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for item in package.get("theme_spec", {}).get("data_constraints", []):
        name = item.get("field_name")
        if name:
            out[str(name)] = item
    return out


def classify_event_window(date_value: datetime, event_starts: List[datetime]) -> str:
    for idx, event_start in enumerate(event_starts, start=1):
        delta_days = (date_value - event_start).days
        if delta_days < 0:
            return f"before_event_{idx}"
        if 0 <= delta_days <= 2:
            return f"in_event_{idx}"
        if 3 <= delta_days <= 9:
            return f"after_event_{idx}"
    return "no_event"


def promotion_cycle_label(date_value: datetime, event_starts: List[datetime]) -> str:
    for event_start in event_starts:
        delta_days = (date_value - event_start).days
        if delta_days < 0:
            return "pre_promotion"
        if 0 <= delta_days <= 2:
            return "during_promotion"
        if 3 <= delta_days <= 9:
            return "post_promotion"
    return "pre_promotion"


def month_length(date_value: datetime) -> int:
    if date_value.month == 12:
        return 31
    next_month = datetime(date_value.year + (1 if date_value.month == 12 else 0), 1 if date_value.month == 12 else date_value.month + 1, 1)
    return (next_month - datetime(date_value.year, date_value.month, 1)).days


def scenario_profile(mode: str, rng: random.Random, event_starts: List[datetime]) -> Dict[str, Any]:
    profile = dict(MODE_PROFILES.get(mode, MODE_PROFILES["baseline_calendar_cycle"]))
    cluster_month = rng.choice([3, 4, 6, 7, 9, 10, 11])
    profile["cluster_month"] = cluster_month
    profile["cluster_year"] = rng.choice([2023, 2024])
    profile["cluster_intensity"] = rng.uniform(1.2, 3.8)
    profile["quarter_shift"] = rng.randint(0, 3)
    profile["season_phase"] = rng.uniform(-0.8, 0.8)
    profile["anomaly_event_index"] = rng.randrange(len(event_starts)) if mode == "optional_event_perturbation" else -1
    profile["weekday_bias"] = {
        "Monday": rng.uniform(0.8, 1.8),
        "Tuesday": rng.uniform(0.5, 1.4),
        "Wednesday": rng.uniform(0.2, 1.0),
        "Thursday": rng.uniform(-0.2, 0.6),
        "Friday": rng.uniform(-1.8, -0.9),
        "Saturday": rng.uniform(-0.4, 0.2),
        "Sunday": rng.uniform(-0.5, 0.1),
    }
    return profile


def generate_records(package: Dict[str, Any], rng: random.Random) -> Tuple[List[Dict[str, Any]], Dict[str, Any], str]:
    constraints = build_constraints(package)
    date_low, date_high = parse_date_range(constraints["date"]["constraint"])
    completion_low, completion_high = parse_numeric_range(constraints["dispatch_completion_rate"]["constraint"], 45.0, 98.0)
    volume_low, volume_high = parse_numeric_range(constraints["order_volume"]["constraint"], 800.0, 4500.0)
    gap_low, gap_high = parse_numeric_range(constraints["staffing_gap"]["constraint"], 0.0, 12.0)

    event_base = [
        datetime(2023, 3, 22),
        datetime(2023, 6, 12),
        datetime(2023, 9, 15),
        datetime(2024, 3, 18),
        datetime(2024, 6, 11),
        datetime(2024, 9, 13),
    ]
    event_starts: List[datetime] = []
    for base in event_base:
        jitter = rng.randint(-2, 2)
        event_starts.append(base + timedelta(days=jitter))
    mode = pick_scenario_mode(package, rng)
    profile = scenario_profile(mode, rng, event_starts)

    dates: List[datetime] = []
    cursor = date_low
    while cursor <= date_high:
        dates.append(cursor)
        cursor += timedelta(days=1)

    records: List[Dict[str, Any]] = []
    friday_count = 0
    post_promo_friday_count = 0
    for idx, date_value in enumerate(dates):
        weekday = date_value.strftime("%A")
        season = math.sin((idx * 2.0 * math.pi / max(len(dates), 1)) + float(profile["season_phase"]))
        month_cycle = math.cos(((date_value.month - 1 + (date_value.day / max(month_length(date_value), 1))) * 2.0 * math.pi / 12.0) + float(profile["season_phase"]) / 2.0)
        month_progress = date_value.day / max(month_length(date_value), 1)
        window = classify_event_window(date_value, event_starts)
        promo_flag = window.startswith("in_event_")
        after_flag = window.startswith("after_event_")
        base = float(profile["base_level"])
        base += float(profile["seasonal_amp"]) * season
        base += float(profile["monthly_amp"]) * month_cycle
        base += float(profile["weekday_bias"][weekday])
        if month_progress >= 0.72:
            base -= rng.uniform(0.5, 1.6)
        elif month_progress <= 0.18:
            base += rng.uniform(0.2, 0.9)
        if date_value.year == int(profile["cluster_year"]) and date_value.month == int(profile["cluster_month"]):
            base -= float(profile["cluster_intensity"]) * (0.6 + 0.4 * math.sin(month_progress * math.pi))
        if ((date_value.month - 1) // 3) == int(profile["quarter_shift"]):
            base += rng.uniform(-1.0, 0.8)
        if promo_flag:
            base -= rng.uniform(*profile["promo_penalty"])
        if after_flag and weekday == "Friday":
            base -= rng.uniform(*profile["friday_penalty"])
            post_promo_friday_count += 1
        elif after_flag:
            base -= rng.uniform(*profile["after_penalty"])
        if weekday in {"Saturday", "Sunday"}:
            base -= rng.uniform(*profile["weekend_penalty"])
        if profile["anomaly_event_index"] >= 0:
            anomaly_start = event_starts[int(profile["anomaly_event_index"])]
            anomaly_delta = (date_value - anomaly_start).days
            if 3 <= anomaly_delta <= 9 and weekday in {"Thursday", "Friday"}:
                base -= rng.uniform(4.0, 8.0)
        completion = round(clamp(base + rng.uniform(-float(profile["noise"]), float(profile["noise"])), completion_low, completion_high), 2)

        volume = volume_low + (volume_high - volume_low) * (0.42 + 0.22 * (season + 1.0))
        volume += 140.0 * (WEEKDAY_ORDER.index(weekday) % 5)
        if promo_flag:
            volume += rng.uniform(700.0, 1300.0)
        if after_flag:
            volume += rng.uniform(180.0, 520.0)
        if date_value.year == int(profile["cluster_year"]) and date_value.month == int(profile["cluster_month"]):
            volume += rng.uniform(220.0, 520.0)
        order_volume = round(clamp(volume + rng.uniform(-120.0, 120.0), volume_low, volume_high), 2)

        gap = gap_low + (gap_high - gap_low) * (0.08 + (100.0 - completion) / 100.0)
        if after_flag and weekday == "Friday":
            gap += rng.uniform(2.2, 4.0)
        elif after_flag:
            gap += rng.uniform(0.5, 1.2)
        staffing_gap = round(clamp(gap + rng.uniform(-0.5, 0.5), gap_low, gap_high), 2)

        if weekday == "Friday":
            friday_count += 1

        record: Dict[str, Any] = {
            "date": date_value.strftime("%Y-%m-%d"),
            "dispatch_completion_rate": completion,
            "weekday": weekday,
            "promotion_flag": promo_flag,
            "post_promotion_window": window,
            "order_volume": order_volume,
            "staffing_gap": staffing_gap,
            "event_stage_label": window.replace("_", " ").title(),
            "promotion_cycle": promotion_cycle_label(date_value, event_starts),
            "promotion_cycle_label": promotion_cycle_label(date_value, event_starts).replace("_", " ").title(),
            "spike_day_flag": promo_flag,
            "low_activity_day_flag": weekday in {"Saturday", "Sunday"},
            "anomaly_window_flag": after_flag and weekday == "Friday",
            "burst_cluster_flag": promo_flag or after_flag,
            "streak_flag": after_flag and weekday in {"Thursday", "Friday"},
        }
        records.append(record)

    story = {
        "focus_weekday": "Friday",
        "friday_total": friday_count,
        "post_promotion_friday_total": post_promo_friday_count,
        "event_count": len(event_starts),
        "cluster_month": f"{int(profile['cluster_year'])}-{int(profile['cluster_month']):02d}",
        "anomaly_event_index": int(profile["anomaly_event_index"]) + 1 if int(profile["anomaly_event_index"]) >= 0 else None,
        "default_viewport": package.get("theme_spec", {}).get("sampling_policy", {}).get("default_viewport"),
    }
    return records, story, mode


def build_payload(package: Dict[str, Any], records: List[Dict[str, Any]], seed_label: str, derived_seed: int, scenario_mode: str, instance_id: str, story: Dict[str, Any]) -> Dict[str, Any]:
    title = package.get("theme", {}).get("title") or THEME_ID
    return {
        "instance_id": instance_id,
        "theme_id": THEME_ID,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_ID,
        "title": title,
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": derived_seed,
        "variation_profile": {"seed_protocol": seed_label, "scenario_mode": scenario_mode},
        "applied_mechanisms": [m.get("mechanism_name") for m in package.get("theme_spec", {}).get("generation_mechanisms", []) if m.get("mechanism_name")],
        "applied_events": [s.get("shock") for s in package.get("theme_spec", {}).get("data_pattern_blueprint", {}).get("shock_dynamics", []) if s.get("shock")],
        "field_roles": {"date": "date", "value": "dispatch_completion_rate", "group": "weekday"},
        "chart_config": {"metric_fields": ["dispatch_completion_rate", "order_volume", "staffing_gap"]},
        "story_metadata": story,
        "payload": {"kind": "tabular", "records": records},
        "default_viewport": package.get("theme_spec", {}).get("sampling_policy", {}).get("default_viewport"),
        "theme_package_id": package.get("theme_package_id"),
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate calendar_01 data JSON.")
    parser.add_argument("--package", default=str(Path(__file__).resolve().parent / PACKAGE_NAME))
    parser.add_argument("--output", default="")
    parser.add_argument("--seed", type=int, default=RECOMMENDED_SEEDS[0])
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--instance-index", type=int, default=0)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--seed-plan", action="store_true")
    args = parser.parse_args()

    package_path = Path(args.package)
    package = load_json(package_path)
    theme_dir = Path(__file__).resolve().parent
    default_output = theme_dir / "outputs" / "data_json"
    base = int(args.seed) if args.seed is not None else int(RECOMMENDED_SEEDS[0])

    if args.seed_plan:
        n_runs = len(RECOMMENDED_SEEDS)
        seed_values = list(RECOMMENDED_SEEDS)
    else:
        n_runs = max(1, int(args.count))
        seed_values = [
            RECOMMENDED_SEEDS[k] if k < len(RECOMMENDED_SEEDS) else base + k * 131 for k in range(n_runs)
        ]

    raw_out = Path(args.output) if args.output else None
    if raw_out is None:
        out_dir = default_output
        force_single_name = None
    elif raw_out.suffix.lower() == ".json":
        out_dir = raw_out.parent
        force_single_name = raw_out.name if n_runs == 1 else None
    else:
        out_dir = raw_out
        force_single_name = None

    out_dir.mkdir(parents=True, exist_ok=True)
    wrote = 0
    for i in range(n_runs):
        seed_value = seed_values[i]
        seed_label = f"seed{i + 1:02d}"
        fname = force_single_name or seed_filename(THEME_ID, f"seed_{i + 1:02d}", i + 1)
        out_file = out_dir / fname
        if out_file.exists() and not args.overwrite:
            continue
        derived_seed = seed_value + int(args.instance_index) * 1009
        rng = random.Random(derived_seed)
        records, story, scenario_mode = generate_records(package, rng)
        payload = build_payload(package, records, seed_label, derived_seed, scenario_mode, out_file.stem, story)
        save_json(out_file, payload)
        wrote += 1

    print(f"[ok] wrote {wrote} data file(s) for {THEME_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
