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

THEME_ID = "calendar_04"
CHART_TYPE = "calendar"
PACKAGE_NAME = "zzz_calendar_04_package_re.json"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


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
    out: List[str] = []
    chunks = text.split("'")
    for idx, chunk in enumerate(chunks):
        if idx % 2 == 1 and chunk.strip():
            out.append(chunk.strip())
    if out:
        return out
    if "true or false" in text:
        return ["true", "false"]
    return []


def build_constraints(package: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for item in package.get("theme_spec", {}).get("data_constraints", []):
        name = item.get("field_name")
        if name:
            out[str(name)] = item
    return out


def pick_scenario_mode(package: Dict[str, Any], rng: random.Random) -> str:
    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    priors = policy.get("mode_priors", {})
    if priors:
        keys = list(priors.keys())
        weights = [float(priors[k]) for k in keys]
        return rng.choices(keys, weights=weights, k=1)[0]
    modes = policy.get("scenario_modes", [])
    return str(modes[0]) if modes else "baseline_calendar_cycle"


def event_window(date_value: datetime, starts: List[datetime]) -> str:
    for idx, start in enumerate(starts, start=1):
        if date_value < start:
            return f"before_event_{idx}"
        if start <= date_value <= start + timedelta(days=2):
            return f"in_event_{idx}"
        if start < date_value <= start + timedelta(days=7):
            return f"after_event_{idx}"
    return "no_event"


def stage_value_for_ratio(stages: List[str], ratio: float) -> str:
    if not stages:
        return ""
    pos = min(int(ratio * len(stages)), len(stages) - 1)
    return stages[pos]


def generate_records(package: Dict[str, Any], rng: random.Random) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    constraints = build_constraints(package)
    config = package.get("theme_spec", {}).get("series_configuration", {})
    date_field = config.get("date_field", "date")
    value_field = config.get("value_field", "value")
    group_field = config.get("group_by_field")
    date_low, date_high = parse_date_range(constraints[date_field]["constraint"])
    value_low, value_high = parse_numeric_range(constraints[value_field]["constraint"], 0.0, 100.0)
    groups = categories_from_constraint(constraints.get(str(group_field), {}).get("constraint", "")) if group_field else [""]
    if not groups:
        groups = [""]

    starts = [
        datetime(2023, 3, 20) + timedelta(days=rng.randint(-2, 2)),
        datetime(2023, 6, 11) + timedelta(days=rng.randint(-2, 2)),
        datetime(2023, 9, 13) + timedelta(days=rng.randint(-2, 2)),
        datetime(2024, 3, 18) + timedelta(days=rng.randint(-2, 2)),
        datetime(2024, 6, 10) + timedelta(days=rng.randint(-2, 2)),
        datetime(2024, 9, 12) + timedelta(days=rng.randint(-2, 2)),
    ]
    focus_weekday = "Monday"
    focus_group = groups[0]
    for g in groups:
        if "cortex" in g.lower():
            focus_group = g
            break

    dates: List[datetime] = []
    cursor = date_low
    while cursor <= date_high:
        dates.append(cursor)
        cursor += timedelta(days=1)

    stage_defs = package.get("theme_spec", {}).get("sampling_policy", {}).get("stage_fields", [])
    numeric_ranges: Dict[str, Tuple[float, float]] = {}
    for name, item in constraints.items():
        if name in {date_field, value_field, group_field}:
            continue
        if item.get("field_type") == "numeric":
            numeric_ranges[name] = parse_numeric_range(item.get("constraint", ""), 0.0, 100.0)

    records: List[Dict[str, Any]] = []
    for idx, date_value in enumerate(dates):
        ratio = idx / max(len(dates) - 1, 1)
        seasonal = math.sin(ratio * 2 * math.pi)
        window = event_window(date_value, starts)
        weekday = date_value.strftime("%A")
        after_flag = window.startswith("after_event_")
        in_flag = window.startswith("in_event_")
        for g_idx, group in enumerate(groups):
            bias = (g_idx - (len(groups) - 1) / 2.0) * 0.03
            if weekday == focus_weekday:
                bias -= 0.12
            if weekday == focus_weekday and after_flag:
                bias -= 0.16
            if group == focus_group:
                bias -= 0.05
            if group == focus_group and weekday == focus_weekday:
                bias -= 0.08
            if in_flag:
                bias += 0.04
            base = value_low + (value_high - value_low) * (0.68 + 0.16 * seasonal)
            value = clamp(base + bias * (value_high - value_low) + rng.uniform(-2.0, 2.0), value_low, value_high)

            row: Dict[str, Any] = {
                date_field: date_value.strftime("%Y-%m-%d"),
                value_field: round(value, 2),
            }
            for name, item in constraints.items():
                if name in row:
                    continue
                lname = name.lower()
                if name == group_field:
                    row[name] = group
                elif "weekday" in lname:
                    row[name] = weekday
                elif lname.endswith("_flag"):
                    if "holiday" in lname:
                        row[name] = date_value.month in {1, 7, 12} and date_value.day in {1, 2, 24, 25}
                    elif "weekend" in lname:
                        row[name] = weekday in {"Saturday", "Sunday"}
                    else:
                        row[name] = bool(in_flag or (after_flag and weekday == focus_weekday and group == focus_group))
                elif "window" in lname:
                    row[name] = window
                elif name in numeric_ranges:
                    low, high = numeric_ranges[name]
                    aux = low + (high - low) * (0.42 + 0.35 * seasonal)
                    if weekday == focus_weekday and after_flag:
                        aux += (high - low) * 0.2
                    row[name] = round(clamp(aux + rng.uniform(-0.08, 0.08) * (high - low), low, high), 2)
                else:
                    assigned = False
                    for stage_def in stage_defs:
                        stages = list(stage_def.get("stages", []))
                        if name == stage_def.get("field_name"):
                            row[name] = stage_value_for_ratio(stages, ratio)
                            assigned = True
                        elif name == stage_def.get("label_field"):
                            row[name] = stage_value_for_ratio(stages, ratio).replace("_", " ").title()
                            assigned = True
                    if assigned:
                        continue
                    cats = categories_from_constraint(item.get("constraint", ""))
                    row[name] = cats[(idx + g_idx) % len(cats)] if cats else ""
            records.append(row)

    story = {
        "focus_weekday": focus_weekday,
        "focus_group": focus_group,
        "event_count": len(starts),
        "default_viewport": package.get("theme_spec", {}).get("sampling_policy", {}).get("default_viewport"),
    }
    return records, story


def build_payload(package: Dict[str, Any], records: List[Dict[str, Any]], seed_id: str, derived_seed: int, scenario_mode: str, instance_id: str, story: Dict[str, Any]) -> Dict[str, Any]:
    config = package.get("theme_spec", {}).get("series_configuration", {})
    value_field = config.get("value_field", "value")
    group_field = config.get("group_by_field")
    return {
        "instance_id": instance_id,
        "theme_id": THEME_ID,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_ID,
        "title": package.get("theme", {}).get("title") or THEME_ID,
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": derived_seed,
        "variation_profile": {"seed_protocol": seed_id, "scenario_mode": scenario_mode},
        "applied_mechanisms": [m.get("mechanism_name") for m in package.get("theme_spec", {}).get("generation_mechanisms", []) if m.get("mechanism_name")],
        "applied_events": [s.get("shock") for s in package.get("theme_spec", {}).get("data_pattern_blueprint", {}).get("shock_dynamics", []) if s.get("shock")],
        "field_roles": {"date": config.get("date_field", "date"), "value": value_field, "group": group_field},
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
    parser = argparse.ArgumentParser(description="Generate calendar_04 data JSON.")
    parser.add_argument("--package", default=str(Path(__file__).resolve().parent / PACKAGE_NAME))
    parser.add_argument("--output", default="")
    parser.add_argument("--seed", type=int, default=RECOMMENDED_SEEDS[0])
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--instance-index", type=int, default=0)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--seed-plan", action="store_true")
    args = parser.parse_args()

    package = load_json(Path(args.package))
    script_dir = Path(__file__).resolve().parent
    default_output = script_dir / "outputs" / "data_json"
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
        seed_id = f"seed{i + 1:02d}"
        fname = force_single_name or seed_filename(THEME_ID, f"seed_{i + 1:02d}", i + 1)
        out_file = out_dir / fname
        if out_file.exists() and not args.overwrite:
            continue
        derived_seed = seed_value + int(args.instance_index) * 1009
        rng = random.Random(derived_seed)
        scenario_mode = pick_scenario_mode(package, rng)
        records, story = generate_records(package, rng)
        payload = build_payload(package, records, seed_id, derived_seed, scenario_mode, out_file.stem, story)
        save_json(out_file, payload)
        wrote += 1

    print(f"[ok] wrote {wrote} data file(s) for {THEME_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
