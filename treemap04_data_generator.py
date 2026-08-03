#!/usr/bin/env python3
"""Generate fictional dual-year treemap budget data for treemap_04."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload

    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_ID = "treemap_04"
CHART_TYPE = "treemap"
_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_PACKAGE = "zzz_treemap_04_package_re.json"
DEFAULT_OUTPUT_DIR = _THEME_DIR / "outputs" / "data_json"


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()
TARGET_TOTAL_2043 = 8_800_000_000_000.0
MIN_ALLOCATION_2043 = 9_000_000_000.0
MAX_ALLOCATION_2043 = 918_000_000_000.0
MIN_ALLOCATION_2042 = 7_000_000_000.0
MAX_ALLOCATION_2042 = 805_000_000_000.0
# Prior-year band was tuned when headline was 4.6T; scale with 8.8T so 2042/2043 stay proportionally consistent.
_HEADLINE_TRILLION = 8.8
_LEGACY_HEADLINE_TRILLION = 4.6
_HEADLINE_SCALE = _HEADLINE_TRILLION / _LEGACY_HEADLINE_TRILLION

DIVISIONS: List[Dict[str, Any]] = [
    {
        "name": "Aurora Transit Grid",
        "weight": 1.68,
        "programs": [
            {"name": "Magrail Flow", "cells": ["Span Relay", "Vector Gate", "Orbit Slip"]},
            {"name": "Terminal Reach", "cells": ["Dock Window", "Queue Mantle", "Pulse Berth"]},
            {"name": "Route Lattice", "cells": ["Lane Knot", "Swift Channel", "Arc Merge"]},
        ],
    },
    {
        "name": "Canopy Water Mesh",
        "weight": 1.18,
        "programs": [
            {"name": "Reservoir Bloom", "cells": ["Mist Vault", "Torrent Fold", "Clear Basin"]},
            {"name": "Pressure Weave", "cells": ["Valve Strand", "Drop Spine", "Stream Gate"]},
            {"name": "Purity Loop", "cells": ["Filter Bloom", "Crystal Rinse", "Aqua Trace"]},
        ],
    },
    {
        "name": "Helio Health Array",
        "weight": 1.06,
        "programs": [
            {"name": "Care Pulse", "cells": ["Ward Halo", "Triage Arc", "Signal Bed"]},
            {"name": "Recovery Bloom", "cells": ["Calm Wing", "Renew Coil", "Drift Suite"]},
            {"name": "Supply Vein", "cells": ["Medi Cache", "Dose Route", "Sterile Nest"]},
        ],
    },
    {
        "name": "Obsidian Shield Net",
        "weight": 1.14,
        "programs": [
            {"name": "Barrier Mantle", "cells": ["Front Shell", "Core Bulwark", "Aegis Sweep"]},
            {"name": "Sentinel Lattice", "cells": ["Watch Prism", "Scan Belt", "Echo Ward"]},
            {"name": "Response Drift", "cells": ["Rapid Spur", "Fallback Spur", "Signal Guard"]},
        ],
    },
    {
        "name": "Lattice Learning Loop",
        "weight": 0.84,
        "programs": [
            {"name": "Curriculum Orbit", "cells": ["Lesson Seed", "Tutor Mesh", "Civic Desk"]},
            {"name": "Scholar Relay", "cells": ["Grant Window", "Practice Hall", "Trial Loom"]},
            {"name": "Archive Ladder", "cells": ["Memory Stack", "Index Drift", "Catalog Spark"]},
        ],
    },
    {
        "name": "Verdant Habitat Ring",
        "weight": 1.02,
        "programs": [
            {"name": "Shelter Frame", "cells": ["Dwelling Beam", "Court Patch", "Warm Span"]},
            {"name": "Climate Skin", "cells": ["Shade Veil", "Breeze Mesh", "Thermal Reef"]},
            {"name": "Garden Orbit", "cells": ["Canopy Patch", "Root Canal", "Bloom Deck"]},
        ],
    },
    {
        "name": "Nimbus Energy Spine",
        "weight": 1.12,
        "programs": [
            {"name": "Grid Pulse", "cells": ["Charge Fold", "Peak Valve", "Reserve Drift"]},
            {"name": "Cell Forge", "cells": ["Nova Brick", "Flux Cell", "Spark Loom"]},
            {"name": "Backup Halo", "cells": ["Night Coil", "Buffer Ring", "Relay Ember"]},
        ],
    },
    {
        "name": "Cinder Logistics Chain",
        "weight": 0.9,
        "programs": [
            {"name": "Freight Ribbon", "cells": ["Cargo Spur", "Load Arch", "Pack Vault"]},
            {"name": "Depot Mesh", "cells": ["Store Halo", "Cache Lift", "Parcel Link"]},
            {"name": "Dispatch Loop", "cells": ["Route Stamp", "Order Wake", "Courier Cell"]},
        ],
    },
    {
        "name": "Prism Signal Bureau",
        "weight": 0.76,
        "programs": [
            {"name": "Beacon Thread", "cells": ["Light Spur", "Signal Loom", "Color Trace"]},
            {"name": "Channel Stack", "cells": ["Band Gate", "Relay Prism", "Frame Band"]},
            {"name": "Broadcast Vein", "cells": ["Wave Deck", "Echo Core", "Tone Arc"]},
        ],
    },
    {
        "name": "Tidal Recovery Forge",
        "weight": 0.72,
        "programs": [
            {"name": "Repair Surge", "cells": ["Mend Dock", "Patch Basin", "Renew Spur"]},
            {"name": "Resilience Coil", "cells": ["Storm Brace", "Lift Rail", "Shock Mesh"]},
            {"name": "Salvage Wake", "cells": ["Recover Loom", "Recast Span", "Anchor Fold"]},
        ],
    },
    {
        "name": "Atlas Civic Fabric",
        "weight": 0.88,
        "programs": [
            {"name": "Permit Path", "cells": ["Civic Desk", "Review Gate", "Paper Weave"]},
            {"name": "Commons Frame", "cells": ["Forum Deck", "Meeting Ring", "Access Ramp"]},
            {"name": "Service Thread", "cells": ["Queue Field", "Claim Port", "Case Line"]},
        ],
    },
    {
        "name": "Quill Archives Vault",
        "weight": 0.54,
        "programs": [
            {"name": "Record Pulse", "cells": ["Ledger Bloom", "Index Gate", "Seal Shelf"]},
            {"name": "Memory Loom", "cells": ["Trace Nest", "Scroll Vein", "Vault Spark"]},
            {"name": "Custody Strand", "cells": ["Store Bind", "Recover Note", "Archive Dock"]},
        ],
    },
]

STAGES = ["before_rebalance", "during_rebalance", "after_rebalance"]
MODE_LABELS = ["2043 Plan", "2042 Baseline", "Growth"]


def clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def normalize_label(value: str) -> str:
    return str(value).replace(" 路 ", " / ").replace(" · ", " / ").replace(" бд ", " / ")


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def parse_seed_plan(package: Dict[str, Any]) -> List[int]:
    proto = package.get("generator_enhancement_contract", {}).get("seed_protocol", {})
    seeds = proto.get("recommended_seed_list")
    req = int(proto.get("required_seed_count_per_theme", 10) or 10)
    if isinstance(seeds, list) and seeds:
        out: List[int] = []
        for seed in seeds:
            try:
                out.append(int(seed))
            except (TypeError, ValueError):
                continue
        if out:
            uniq: List[int] = []
            seen = set()
            for s in out:
                if s in seen:
                    continue
                seen.add(s)
                uniq.append(s)
            while len(uniq) < max(1, req):
                uniq.append(uniq[-1] + 97)
            return uniq[: max(1, req)]
    return [101 + 97 * i for i in range(max(1, req))]


def weighted_choice(rng: random.Random, weights: Dict[str, float]) -> str:
    items = list(weights.items())
    total = sum(max(0.0, float(v)) for _, v in items)
    if total <= 0:
        return str(items[0][0])
    pivot = rng.random() * total
    acc = 0.0
    for key, weight in items:
        acc += max(0.0, float(weight))
        if pivot <= acc:
            return str(key)
    return str(items[-1][0])


def ordered_scenario_modes(package: Dict[str, Any]) -> List[str]:
    modes = (package.get("theme_spec") or {}).get("sampling_policy", {}).get("scenario_modes", [])
    out = [str(mode).strip() for mode in modes if str(mode).strip()]
    return out or [
        "baseline_plan_balance",
        "capital_rebalance_push",
        "cell_acceleration_signal",
        "parent_child_reversal",
        "shock_response_revision",
    ]


def choose_scenario_mode(package: Dict[str, Any], seed: int, rng: random.Random) -> str:
    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    modes = ordered_scenario_modes(package)
    planned = parse_seed_plan(package)
    if int(seed) in planned:
        return modes[planned.index(int(seed)) % len(modes)]

    priors = policy.get("mode_priors")
    if isinstance(priors, dict) and priors:
        usable = {str(k): float(v) for k, v in priors.items() if str(k) in modes}
        if usable:
            return weighted_choice(rng, usable)
    return str(rng.choice(modes)) if modes else "baseline_plan_balance"


def choose_variation_profile(package: Dict[str, Any], rng: random.Random) -> Dict[str, str]:
    axes = package.get("generator_enhancement_contract", {}).get("variation_axes", [])
    profile: Dict[str, str] = {}
    if isinstance(axes, list):
        for axis in axes:
            axis_name = ""
            if isinstance(axis, str):
                axis_name = axis.strip()
            elif isinstance(axis, dict):
                axis_name = str(axis.get("axis_name") or "").strip()
            if axis_name:
                profile[axis_name] = str(rng.choice(["low", "mid", "high"]))
    return profile


def scenario_adjustment(mode: str, division_name: str) -> Tuple[float, float]:
    prior_mult = 1.0
    growth_bias = 0.0
    if mode == "capital_rebalance_push":
        if division_name in {"Nimbus Energy Spine", "Tidal Recovery Forge"}:
            growth_bias += 6.0
        if division_name in {"Aurora Transit Grid", "Obsidian Shield Net"}:
            growth_bias -= 2.4
    elif mode == "cell_acceleration_signal":
        if division_name in {"Prism Signal Bureau", "Tidal Recovery Forge", "Atlas Civic Fabric"}:
            growth_bias += 7.2
        if division_name == "Aurora Transit Grid":
            growth_bias -= 1.6
    elif mode == "parent_child_reversal":
        if division_name in {"Nimbus Energy Spine", "Helio Health Array"}:
            growth_bias += 4.2
        if division_name in {"Cinder Logistics Chain", "Quill Archives Vault"}:
            prior_mult *= 0.96
    elif mode == "shock_response_revision":
        if division_name in {"Tidal Recovery Forge", "Atlas Civic Fabric"}:
            growth_bias += 8.4
        if division_name in {"Aurora Transit Grid", "Canopy Water Mesh"}:
            growth_bias -= 4.5
    return prior_mult, growth_bias


def variation_scalar(level: str, low: float, mid: float, high: float) -> float:
    if level == "low":
        return low
    if level == "high":
        return high
    return mid


def scale_tree(node: Dict[str, Any], factor: float, resident_units: float) -> None:
    node["allocation_2043"] = round(float(node["allocation_2043"]) * factor, 2)
    node["allocation_2042"] = round(float(node["allocation_2042"]) * factor, 2)
    node["absolute_delta"] = round(node["allocation_2043"] - node["allocation_2042"], 2)
    node["credits_per_capita_2043"] = round(node["allocation_2043"] / resident_units, 6)
    node["value"] = [
        node["allocation_2043"],
        node["allocation_2042"],
        round(float(node["growth_pct"]), 4),
        node["credits_per_capita_2043"],
    ]
    for child in node.get("children", []):
        scale_tree(child, factor, resident_units)


def scale_current_allocation(node: Dict[str, Any], factor: float, resident_units: float) -> None:
    node["allocation_2043"] = round(float(node["allocation_2043"]) * factor, 2)
    allocation_2042 = float(node["allocation_2042"])
    growth_pct = ((float(node["allocation_2043"]) - allocation_2042) / allocation_2042 * 100.0) if allocation_2042 else 0.0
    node["growth_pct"] = round(growth_pct, 4)
    node["absolute_delta"] = round(float(node["allocation_2043"]) - allocation_2042, 2)
    node["credits_per_capita_2043"] = round(float(node["allocation_2043"]) / resident_units, 6)
    node["value"] = [
        float(node["allocation_2043"]),
        float(node["allocation_2042"]),
        round(float(node["growth_pct"]), 4),
        float(node["credits_per_capita_2043"]),
    ]
    for child in node.get("children", []):
        scale_current_allocation(child, factor, resident_units)


def normalize_tree_labels(node: Dict[str, Any]) -> None:
    node["name"] = normalize_label(str(node.get("name") or ""))
    for child in node.get("children", []):
        normalize_tree_labels(child)


def flatten_records(node: Dict[str, Any], out: List[Dict[str, Any]]) -> None:
    node_name = normalize_label(str(node["name"]))
    out.append(
        {
            "node_id": node["node_id"],
            "parent_id": node["parent_id"],
            "node_name": node_name,
            "hierarchy_level": node["hierarchy_level"],
            "level_depth": node["level_depth"],
            "division_name": node.get("division_name", ""),
            "program_name": node.get("program_name", ""),
            "cell_name": node.get("cell_name", ""),
            "allocation_2043": node["allocation_2043"],
            "allocation_2042": node["allocation_2042"],
            "growth_pct": node["growth_pct"],
            "absolute_delta": node["absolute_delta"],
            "credits_per_capita_2043": node["credits_per_capita_2043"],
            "event_stage": node.get("event_stage", ""),
        }
    )
    for child in node.get("children", []):
        flatten_records(child, out)


def aggregate_from_children(
    name: str,
    node_id: str,
    parent_id: str,
    hierarchy_level: str,
    depth: int,
    division_name: str,
    program_name: str,
    children: List[Dict[str, Any]],
    resident_units: float,
) -> Dict[str, Any]:
    alloc_2043 = sum(float(child["allocation_2043"]) for child in children)
    alloc_2042 = sum(float(child["allocation_2042"]) for child in children)
    growth_pct = ((alloc_2043 - alloc_2042) / alloc_2042 * 100.0) if alloc_2042 else 0.0
    stage_counts: Dict[str, int] = {}
    for child in children:
        stage = str(child.get("event_stage") or "")
        if stage in STAGES:
            stage_counts[stage] = stage_counts.get(stage, 0) + 1
    dominant_stage = max(stage_counts.items(), key=lambda kv: kv[1])[0] if stage_counts else STAGES[1]
    return {
        "name": name,
        "node_id": node_id,
        "parent_id": parent_id,
        "hierarchy_level": hierarchy_level,
        "level_depth": depth,
        "division_name": division_name,
        "program_name": program_name,
        "cell_name": name if hierarchy_level == "cell" else "",
        "allocation_2043": round(alloc_2043, 2),
        "allocation_2042": round(alloc_2042, 2),
        "growth_pct": round(growth_pct, 4),
        "absolute_delta": round(alloc_2043 - alloc_2042, 2),
        "credits_per_capita_2043": round(alloc_2043 / resident_units, 6),
        "event_stage": dominant_stage,
        "value": [
            round(alloc_2043, 2),
            round(alloc_2042, 2),
            round(growth_pct, 4),
            round(alloc_2043 / resident_units, 6),
        ],
        "children": children,
    }


def allocate_targets_with_caps(weights: List[float], total: float, caps: List[float]) -> List[float]:
    if len(weights) != len(caps):
        raise ValueError("weights and caps length mismatch")
    if not weights:
        return []
    if total <= 0:
        return [0.0 for _ in weights]
    if sum(caps) + 1e-6 < total:
        raise RuntimeError("division caps cannot satisfy target total")

    n = len(weights)
    targets = [0.0] * n
    active = set(range(n))
    safe_weights = [max(float(w), 1e-9) for w in weights]
    remaining_total = float(total)

    while active:
        w_sum = sum(safe_weights[i] for i in active)
        if w_sum <= 0:
            equal = remaining_total / float(len(active))
            for idx in list(active):
                proposed = min(equal, caps[idx])
                targets[idx] = proposed
                remaining_total -= proposed
                active.remove(idx)
            continue

        overflow: List[int] = []
        for idx in active:
            targets[idx] = remaining_total * safe_weights[idx] / w_sum
            if targets[idx] > caps[idx]:
                overflow.append(idx)

        if not overflow:
            break

        for idx in overflow:
            remaining_total -= caps[idx]
            targets[idx] = caps[idx]
            active.remove(idx)

    if active:
        w_sum = sum(safe_weights[i] for i in active)
        if w_sum > 0:
            for idx in active:
                targets[idx] = remaining_total * safe_weights[idx] / w_sum
        else:
            equal = remaining_total / float(len(active))
            for idx in active:
                targets[idx] = equal

    diff = total - sum(targets)
    if abs(diff) > 1e-4:
        slack = [i for i, t in enumerate(targets) if t + diff <= caps[i] + 1e-4]
        if slack:
            j = max(slack, key=lambda i: caps[i] - targets[i])
            targets[j] += diff

    return targets


def make_tree(
    seed: int,
    scenario_mode: str,
    variation_profile: Dict[str, str],
    resident_units: float,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rng = random.Random(seed)
    total_prior_target = rng.uniform(4.02e12 * _HEADLINE_SCALE, 4.34e12 * _HEADLINE_SCALE)
    concentration = str(variation_profile.get("top_level_concentration_profile", "mid"))
    spread = str(variation_profile.get("growth_spread_profile", "mid"))
    fragmentation = str(variation_profile.get("program_fragmentation_profile", "mid"))
    leaf_outlier = str(variation_profile.get("leaf_outlier_profile", "mid"))
    reallocation_pressure = str(variation_profile.get("reallocation_pressure_profile", "mid"))

    seq = [0]

    def next_id(prefix: str) -> str:
        seq[0] += 1
        return f"{prefix}-{seed % 10000:04d}-{seq[0]:03d}"

    division_weights: Dict[str, float] = {}
    for division in DIVISIONS:
        weight = float(division["weight"]) * rng.uniform(0.9, 1.12)
        if concentration == "high" and division["name"] == "Aurora Transit Grid":
            weight *= rng.uniform(1.18, 1.32)
        elif concentration == "low":
            weight *= rng.uniform(0.9, 1.03)
        prior_mult, _ = scenario_adjustment(scenario_mode, division["name"])
        weight *= prior_mult
        division_weights[str(division["name"])] = weight

    weight_total = sum(division_weights.values()) or 1.0
    root_children: List[Dict[str, Any]] = []

    for division in DIVISIONS:
        division_name = str(division["name"])
        division_prior = total_prior_target * (division_weights[division_name] / weight_total) * rng.uniform(0.96, 1.05)
        _, division_growth_bias = scenario_adjustment(scenario_mode, division_name)
        division_growth_bias += variation_scalar(reallocation_pressure, -1.2, 0.0, 1.4)
        division_id = next_id("DIV")

        program_weights = [rng.uniform(0.78, 1.24) for _ in division["programs"]]
        if division_name == "Aurora Transit Grid":
            program_weights[0] *= rng.uniform(1.25, 1.42)
        if scenario_mode == "parent_child_reversal" and division_name in {"Nimbus Energy Spine", "Helio Health Array"}:
            program_weights[-1] *= rng.uniform(1.25, 1.55)
        program_total = sum(program_weights) or 1.0
        program_nodes: List[Dict[str, Any]] = []

        for idx, program in enumerate(division["programs"]):
            program_name = str(program["name"])
            program_prior = division_prior * (program_weights[idx] / program_total) * rng.uniform(0.93, 1.07)
            program_id = next_id("PRG")
            cell_count = 2 if fragmentation == "low" else 3 if fragmentation == "high" else rng.randint(2, 3)
            cell_names = rng.sample(list(program["cells"]), k=cell_count)
            cell_weights = [rng.uniform(0.72, 1.36) for _ in cell_names]
            if leaf_outlier == "high":
                cell_weights[rng.randrange(len(cell_weights))] *= rng.uniform(1.5, 2.05)
            cell_total = sum(cell_weights) or 1.0
            cell_nodes: List[Dict[str, Any]] = []

            for cell_index, cell_name in enumerate(cell_names):
                cell_prior = program_prior * (cell_weights[cell_index] / cell_total) * rng.uniform(0.94, 1.06)
                base_growth = rng.uniform(-8.0, 14.0)
                if spread == "high":
                    base_growth += rng.uniform(-4.0, 8.0)
                elif spread == "low":
                    base_growth += rng.uniform(-2.0, 3.0)
                if reallocation_pressure == "high":
                    base_growth += rng.uniform(-2.5, 4.0)
                elif reallocation_pressure == "low":
                    base_growth += rng.uniform(-0.8, 1.2)
                base_growth += division_growth_bias
                if division_name in {"Nimbus Energy Spine", "Tidal Recovery Forge"}:
                    base_growth += rng.uniform(0.5, 4.8)
                if division_name in {"Aurora Transit Grid", "Obsidian Shield Net"} and program_name == division["programs"][0]["name"]:
                    base_growth += rng.uniform(-3.2, 1.8)
                if scenario_mode == "shock_response_revision" and division_name in {"Tidal Recovery Forge", "Atlas Civic Fabric"}:
                    base_growth += rng.uniform(2.4, 7.6)
                growth_pct = clamp(base_growth, -18.0, 32.0)
                allocation_2043 = cell_prior * (1.0 + growth_pct / 100.0)
                cell_nodes.append(
                    {
                        "name": f"{program_name} · {cell_name}",
                        "node_id": next_id("CEL"),
                        "parent_id": program_id,
                        "hierarchy_level": "cell",
                        "level_depth": 3,
                        "division_name": division_name,
                        "program_name": program_name,
                        "cell_name": cell_name,
                        "allocation_2043": round(allocation_2043, 2),
                        "allocation_2042": round(cell_prior, 2),
                        "growth_pct": round(growth_pct, 4),
                        "absolute_delta": round(allocation_2043 - cell_prior, 2),
                        "credits_per_capita_2043": round(allocation_2043 / resident_units, 6),
                        "event_stage": str(rng.choice(STAGES)),
                        "value": [
                            round(allocation_2043, 2),
                            round(cell_prior, 2),
                            round(growth_pct, 4),
                            round(allocation_2043 / resident_units, 6),
                        ],
                        "children": [],
                    }
                )

            program_nodes.append(
                aggregate_from_children(
                    name=program_name,
                    node_id=program_id,
                    parent_id=division_id,
                    hierarchy_level="program",
                    depth=2,
                    division_name=division_name,
                    program_name=program_name,
                    children=cell_nodes,
                    resident_units=resident_units,
                )
            )

        root_children.append(
            aggregate_from_children(
                name=division_name,
                node_id=division_id,
                parent_id="ROOT",
                hierarchy_level="division",
                depth=1,
                division_name=division_name,
                program_name="",
                children=program_nodes,
                resident_units=resident_units,
            )
        )

    min_division_growth = min(float(node.get("growth_pct") or 0.0) for node in root_children) if root_children else 0.0
    if root_children and min_division_growth >= 0.0:
        weakest = min(root_children, key=lambda node: float(node.get("growth_pct") or 0.0))
        weakest_2042 = max(float(weakest.get("allocation_2042") or 0.0), 1.0)
        target_growth = -0.8
        target_2043 = weakest_2042 * (1.0 + target_growth / 100.0)
        current_2043 = max(float(weakest.get("allocation_2043") or 0.0), 1.0)
        scale_current_allocation(weakest, target_2043 / current_2043, resident_units)

    raw_div_2043 = [max(float(node["allocation_2043"]), 1.0) for node in root_children]
    division_caps_2043: List[float] = [MAX_ALLOCATION_2043 for _ in raw_div_2043]
    target_div_2043 = allocate_targets_with_caps(raw_div_2043, TARGET_TOTAL_2043, division_caps_2043)
    for child, target in zip(root_children, target_div_2043):
        scale_factor = target / max(float(child["allocation_2043"]), 1.0)
        scale_tree(child, scale_factor, resident_units)

    ranked_divisions = sorted(root_children, key=lambda node: float(node.get("allocation_2043") or 0.0), reverse=True)
    aurora_index = next((i for i, node in enumerate(root_children) if str(node.get("name") or "") == "Aurora Transit Grid"), -1)
    if aurora_index >= 0:
        aurora_node = root_children[aurora_index]
        aurora_rank = next((i for i, node in enumerate(ranked_divisions) if node is aurora_node), len(ranked_divisions))
        if aurora_rank >= 2 and len(ranked_divisions) >= 2:
            aurora_current = max(float(aurora_node.get("allocation_2043") or 0.0), 1.0)
            second_value = float(ranked_divisions[1].get("allocation_2043") or 0.0)
            aurora_cap = float(division_caps_2043[aurora_index])
            aurora_target = min(aurora_cap, second_value * 1.01)
            if aurora_target > aurora_current:
                delta = aurora_target - aurora_current
                scale_tree(aurora_node, aurora_target / aurora_current, resident_units)
                others = [node for node in root_children if node is not aurora_node]
                others_total = sum(float(node.get("allocation_2043") or 0.0) for node in others)
                if others and others_total > delta:
                    down_factor = (others_total - delta) / others_total
                    for node in others:
                        scale_tree(node, down_factor, resident_units)

    root = aggregate_from_children(
        name="Asterion Ring Civic Ledger",
        node_id="ROOT",
        parent_id="",
        hierarchy_level="root",
        depth=0,
        division_name="",
        program_name="",
        children=root_children,
        resident_units=resident_units,
    )

    normalize_tree_labels(root)

    records: List[Dict[str, Any]] = []
    flatten_records(root, records)
    return records, root


def validate_records(records: List[Dict[str, Any]]) -> Tuple[bool, str]:
    leaves = [row for row in records if row.get("hierarchy_level") == "cell"]
    divisions = [row for row in records if row.get("hierarchy_level") == "division"]
    if len(leaves) < 72:
        return False, f"leaf count {len(leaves)}"
    if not divisions:
        return False, "missing divisions"
    for row in leaves:
        allocation_2043 = float(row.get("allocation_2043") or 0.0)
        allocation_2042 = float(row.get("allocation_2042") or 0.0)
        if not (MIN_ALLOCATION_2043 <= allocation_2043 <= MAX_ALLOCATION_2043):
            return False, f"allocation_2043 out of range for {row.get('node_id')}"
        if not (MIN_ALLOCATION_2042 <= allocation_2042 <= MAX_ALLOCATION_2042):
            return False, f"allocation_2042 out of range for {row.get('node_id')}"
    for row in records:
        if str(row.get("event_stage") or "") not in STAGES:
            return False, f"event_stage invalid for {row.get('node_id')}"

    ranked_2043 = sorted(divisions, key=lambda row: float(row.get("allocation_2043") or 0.0), reverse=True)
    if "Aurora Transit Grid" not in {ranked_2043[0]["node_name"], ranked_2043[min(1, len(ranked_2043) - 1)]["node_name"]}:
        return False, "Aurora Transit Grid fell below top 2"
    if max(float(row.get("growth_pct") or 0.0) for row in leaves) < 20.0:
        return False, "missing strong growth outlier"
    if min(float(row.get("growth_pct") or 0.0) for row in divisions) >= 0.0:
        return False, "missing negative top-level change"
    return True, "ok"


def generate_with_retries(
    package: Dict[str, Any],
    seed: int,
    scenario_mode: str,
    variation_profile: Dict[str, str],
    max_trials: int = 18,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    resident_units = float(
        ((package.get("theme_spec") or {}).get("series_configuration") or {}).get("resident_units") or 4_280_000
    )
    for trial in range(max_trials):
        effective_seed = seed + trial * 8111
        try:
            records, root = make_tree(effective_seed, scenario_mode, variation_profile, resident_units)
            ok, _ = validate_records(records)
            if ok:
                return records, root
        except Exception:
            continue
    # Hard seeds (e.g. --seed 1) can fail the single fallback; scan more offsets until validators pass.
    last_reason = "unknown"
    for extra in range(96):
        effective_seed = seed + 19391 + extra * 5237
        try:
            records, root = make_tree(effective_seed, scenario_mode, variation_profile, resident_units)
            ok, reason = validate_records(records)
            if ok:
                return records, root
            last_reason = reason
        except Exception:
            continue
    raise RuntimeError(f"validation failed: {last_reason}")


def build_story_metadata(records: List[Dict[str, Any]], scenario_mode: str, resident_units: float) -> Dict[str, Any]:
    divisions = [row for row in records if row.get("hierarchy_level") == "division"]
    leaves = [row for row in records if row.get("hierarchy_level") == "cell"]
    top_2043 = max(divisions, key=lambda row: float(row.get("allocation_2043") or 0.0)) if divisions else {}
    top_2042 = max(divisions, key=lambda row: float(row.get("allocation_2042") or 0.0)) if divisions else {}
    fastest_leaf = max(leaves, key=lambda row: float(row.get("growth_pct") or 0.0)) if leaves else {}
    weakest_division = min(divisions, key=lambda row: float(row.get("growth_pct") or 0.0)) if divisions else {}
    total_2043 = sum(float(row.get("allocation_2043") or 0.0) for row in divisions)
    total_2042 = sum(float(row.get("allocation_2042") or 0.0) for row in divisions)
    return {
        "largest_division_2043": str(top_2043.get("node_name") or ""),
        "largest_division_2042": str(top_2042.get("node_name") or ""),
        "fastest_cell_name": str(fastest_leaf.get("node_name") or ""),
        "deepest_cut_division": str(weakest_division.get("node_name") or ""),
        "leaf_count": len(leaves),
        "resident_units": int(resident_units),
        "total_2043": round(total_2043, 2),
        "total_2042": round(total_2042, 2),
        "mode_labels": MODE_LABELS,
        "scenario_note": scenario_mode,
    }


def applied_mechanisms_for_mode(mode: str) -> List[str]:
    mapping = {
        "baseline_plan_balance": ["dominant_division", "mixed_rebalance"],
        "capital_rebalance_push": ["dominant_division", "growth_outlier_cells"],
        "cell_acceleration_signal": ["growth_outlier_cells", "mixed_rebalance"],
        "parent_child_reversal": ["mixed_rebalance", "program_reversal"],
        "shock_response_revision": ["growth_outlier_cells", "shock_reallocation"],
    }
    return mapping.get(mode, ["dominant_division"])


def build_instance(package: Dict[str, Any], seed: int, seed_id: str, instance_index: int) -> Dict[str, Any]:
    rng = random.Random(seed)
    scenario_mode = choose_scenario_mode(package, seed, rng)
    variation_profile = choose_variation_profile(package, rng)
    records, hierarchy_root = generate_with_retries(package, seed, scenario_mode, variation_profile)
    title = str(package.get("theme", {}).get("title") or THEME_ID)
    series_conf = (package.get("theme_spec") or {}).get("series_configuration") or {}
    resident_units = float(series_conf.get("resident_units") or 4_280_000)
    story = build_story_metadata(records, scenario_mode, resident_units)

    output: Dict[str, Any] = {
        "instance_id": f"{THEME_ID}_i{instance_index:03d}",
        "theme_id": THEME_ID,
        "title": title,
        "chart_type": CHART_TYPE,
        "chart_slug": str(package.get("chart_type") or CHART_TYPE).lower(),
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": int(seed),
        "variation_profile": variation_profile,
        "applied_mechanisms": applied_mechanisms_for_mode(scenario_mode),
        "applied_events": [],
        "field_roles": {
            "id": "node_id",
            "parent": "parent_id",
            "value_current": "allocation_2043",
            "value_prior": "allocation_2042",
            "value_growth": "growth_pct",
        },
        "story_metadata": story,
        "page_subtitle": "Asterion Ring 2043 civic resource plan compared with the 2042 baseline.",
        "payload": {
            "kind": "treemap_hierarchy",
            "records": records,
            "hierarchy_root": hierarchy_root,
            "series_configuration": series_conf,
            "resident_units": int(resident_units),
            "title_totals": {
                "current_year": 2043,
                "prior_year": 2042,
                "total_2043": round(float(hierarchy_root["allocation_2043"]), 2),
                "total_2042": round(float(hierarchy_root["allocation_2042"]), 2),
            },
        },
        "chart_config": {
            "mode_labels": list(series_conf.get("mode_labels") or MODE_LABELS),
            "default_mode": "2043 Plan",
            "supports_vertical_brush": False,
            "animation": False,
        },
    }
    if _LAYOUT:
        try:
            output["layout"] = get_layout_payload("L01", CHART_TYPE)
        except Exception:
            pass
    return output


def ensure_writable(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists (use --overwrite): {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate local treemap_04 budget datasets from package_re.")
    parser.add_argument("--package", default=str(_THEME_DIR / DEFAULT_PACKAGE), help="path to zzz_treemap_04_package_re.json")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT_DIR), help="output directory or single .json file")
    parser.add_argument("--seed", type=int, default=101)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--instance-index", type=int, default=1)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--seed-plan", action="store_true")
    args = parser.parse_args()

    package = load_json(_theme_path(args.package))
    output_path = _theme_path(args.output)
    jobs: List[Tuple[int, str, Path, int]] = []

    if args.seed_plan:
        seeds = parse_seed_plan(package)
        out_dir = output_path if output_path.suffix.lower() != ".json" else output_path.parent
        for index, seed in enumerate(seeds, start=1):
            jobs.append(
                (
                    seed,
                    f"seed{index:02d}",
                    out_dir / f"{THEME_ID}_seed{index:02d}.json",
                    args.instance_index + index - 1,
                )
            )
    else:
        if output_path.suffix.lower() == ".json":
            jobs.append((args.seed, "seed01", output_path, args.instance_index))
        else:
            for index in range(args.count):
                jobs.append(
                    (
                        args.seed + index,
                        f"seed{args.instance_index + index:02d}",
                        output_path / f"{THEME_ID}_seed{args.instance_index + index:02d}.json",
                        args.instance_index + index,
                    )
                )

    written = 0
    for seed, seed_id, out_file, instance_index in jobs:
        ensure_writable(out_file, args.overwrite)
        save_json(out_file, build_instance(package, seed, seed_id, instance_index))
        written += 1
        print(f"[ok] {out_file}")

    print(json.dumps({"written": written, "seed_plan": bool(args.seed_plan)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
