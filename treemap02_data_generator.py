#!/usr/bin/env python3
"""
treemap_02 warehouse network hierarchy generator.
"""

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

THEME_ID = "treemap_02"
CHART_TYPE = "treemap"
_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_PACKAGE = "zzz_treemap_02_package_re.json"
DEFAULT_OUTPUT_DIR = _THEME_DIR / "outputs" / "data_json"


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()

ZONES = [
    "central_belt",
    "north_corridor",
    "south_coast",
    "east_valley",
    "west_ridge",
    "metro_hub",
    "rural_spoke",
    "port_gateway",
    "inland_terminal",
    "mountain_pass",
    "desert_outpost",
    "border_crossing",
]
WAREHOUSE_TYPES = ["ambient_storage", "refrigerated", "frozen_deep", "cross_dock"]
STAGE_LABELS = {
    "before_event_1": "Before Cold-Chain Disruption",
    "in_event_1": "During Cold-Chain Disruption",
    "after_event_1": "After Cold-Chain Disruption",
}
COLD_CHAIN_TYPES = {"refrigerated", "frozen_deep"}
SECONDARY_RISK_ZONES = [
    "north_corridor",
    "east_valley",
    "port_gateway",
    "border_crossing",
    "metro_hub",
]


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def parse_seed_plan(package: Dict[str, Any]) -> List[int]:
    proto = package.get("generator_enhancement_contract", {}).get("seed_protocol", {})
    seeds = proto.get("recommended_seed_list")
    req = int(proto.get("required_seed_count_per_theme", 10) or 10)
    if isinstance(seeds, list) and seeds:
        out: List[int] = []
        for s in seeds:
            try:
                out.append(int(s))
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
    target = rng.random() * total
    acc = 0.0
    for name, weight in items:
        acc += max(0.0, float(weight))
        if target <= acc:
            return str(name)
    return str(items[-1][0])


def choose_scenario_mode(package: Dict[str, Any], rng: random.Random, seed: int | None = None) -> str:
    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    modes = policy.get("scenario_modes")
    if isinstance(modes, list) and modes:
        ordered = [str(mode) for mode in modes]
        if seed is not None:
            planned = parse_seed_plan(package)
            seed_int = int(seed)
            if seed_int in planned:
                return ordered[planned.index(seed_int) % len(ordered)]
            return ordered[abs(seed_int) % len(ordered)]
        priors = policy.get("mode_priors")
        if isinstance(priors, dict) and priors:
            usable = {str(k): float(v) for k, v in priors.items() if str(k) in ordered}
            if usable:
                return weighted_choice(rng, usable)
        return str(rng.choice(ordered))
    priors = policy.get("mode_priors")
    if isinstance(priors, dict) and priors:
        return weighted_choice(rng, {str(k): float(v) for k, v in priors.items()})
    return "baseline_hierarchy_composition"


def label_zone(value: str) -> str:
    return str(value).replace("_", " ").title()


def label_type(value: str) -> str:
    return str(value).replace("_", " ").title()


def stage_label(stage_code: str) -> str:
    return STAGE_LABELS.get(stage_code, label_zone(stage_code))


def choose_profile(rng: random.Random, scenario_mode: str) -> Dict[str, Any]:
    profile: Dict[str, Any] = {
        "secondary_risk_zone": str(rng.choice(SECONDARY_RISK_ZONES)),
        "central_share": rng.uniform(0.31, 0.39),
        "central_ambient_share": rng.uniform(0.64, 0.76),
        "texture": "balanced",
        "event_boost": 1.0,
        "risk_multiplier": 1.0,
    }
    if scenario_mode == "branch_dominance":
        profile["central_share"] = rng.uniform(0.40, 0.48)
        profile["central_ambient_share"] = rng.uniform(0.70, 0.80)
        profile["texture"] = "dominant_leaf"
    elif scenario_mode == "hidden_leaf_signal":
        profile["central_share"] = rng.uniform(0.30, 0.36)
        profile["texture"] = "needle"
        profile["risk_multiplier"] = 1.12
    elif scenario_mode == "parent_leaf_reversal":
        profile["central_share"] = rng.uniform(0.33, 0.40)
        profile["central_ambient_share"] = rng.uniform(0.60, 0.70)
        profile["texture"] = "skewed"
        profile["risk_multiplier"] = 1.18
    elif scenario_mode == "optional_event_perturbation":
        profile["central_share"] = rng.uniform(0.34, 0.41)
        profile["central_ambient_share"] = rng.uniform(0.62, 0.73)
        profile["texture"] = "fragmented"
        profile["event_boost"] = rng.uniform(1.18, 1.34)
        profile["risk_multiplier"] = 1.14
    return profile


def allocate_zone_weights(rng: random.Random, profile: Dict[str, Any]) -> Dict[str, float]:
    central_share = float(profile.get("central_share") or 0.35)
    raw = {
        "north_corridor": rng.uniform(0.90, 1.18),
        "south_coast": rng.uniform(0.76, 1.04),
        "east_valley": rng.uniform(0.72, 0.98),
        "west_ridge": rng.uniform(0.58, 0.86),
        "metro_hub": rng.uniform(0.78, 1.06),
        "rural_spoke": rng.uniform(0.34, 0.56),
        "port_gateway": rng.uniform(0.62, 0.92),
        "inland_terminal": rng.uniform(0.52, 0.82),
        "mountain_pass": rng.uniform(0.40, 0.68),
        "desert_outpost": rng.uniform(0.28, 0.50),
        "border_crossing": rng.uniform(0.56, 0.86),
    }
    secondary = str(profile.get("secondary_risk_zone") or "")
    if secondary in raw:
        raw[secondary] *= rng.uniform(1.08, 1.25)
    non_central_total = sum(raw.values()) or 1.0
    weights = {"central_belt": central_share}
    for zone in ZONES:
        if zone == "central_belt":
            continue
        weights[zone] = raw[zone] * (1.0 - central_share) / non_central_total
    return weights


def type_shares_for_zone(
    zone: str,
    scenario_mode: str,
    rng: random.Random,
    profile: Dict[str, Any],
) -> Dict[str, float]:
    if zone == "central_belt":
        ambient = float(profile.get("central_ambient_share") or 0.68)
        refrigerated = rng.uniform(0.08, 0.14)
        frozen = rng.uniform(0.07, 0.11)
    elif zone == "rural_spoke":
        ambient = rng.uniform(0.46, 0.58)
        refrigerated = rng.uniform(0.05, 0.09)
        frozen = rng.uniform(0.06, 0.10)
    else:
        ambient = rng.uniform(0.40, 0.54)
        refrigerated = rng.uniform(0.10, 0.18)
        frozen = rng.uniform(0.10, 0.18)
        if zone == str(profile.get("secondary_risk_zone") or ""):
            refrigerated = clamp(refrigerated + rng.uniform(0.02, 0.05), 0.12, 0.22)
            frozen = clamp(frozen + rng.uniform(0.01, 0.03), 0.10, 0.20)

    if scenario_mode == "parent_leaf_reversal" and zone == "central_belt":
        refrigerated = clamp(refrigerated + rng.uniform(0.02, 0.04), 0.10, 0.18)
        ambient = clamp(ambient - rng.uniform(0.02, 0.05), 0.58, 0.72)
    if scenario_mode == "branch_dominance" and zone == "central_belt":
        ambient = clamp(ambient + rng.uniform(0.03, 0.06), 0.70, 0.82)
    if scenario_mode == "hidden_leaf_signal" and zone == str(profile.get("secondary_risk_zone") or ""):
        refrigerated = clamp(refrigerated + rng.uniform(0.02, 0.04), 0.14, 0.24)

    cross_dock = max(0.08, 1.0 - ambient - refrigerated - frozen)
    total = ambient + refrigerated + frozen + cross_dock
    return {
        "ambient_storage": ambient / total,
        "refrigerated": refrigerated / total,
        "frozen_deep": frozen / total,
        "cross_dock": cross_dock / total,
    }


def warehouse_count_for_type(zone: str, wt: str, scenario_mode: str, rng: random.Random) -> int:
    if zone == "central_belt" and wt == "ambient_storage":
        return rng.randint(6, 8)
    if wt == "refrigerated":
        return rng.randint(3, 5)
    if wt == "ambient_storage":
        return rng.randint(3, 5)
    if scenario_mode == "hidden_leaf_signal" and wt == "cross_dock":
        return rng.randint(2, 3)
    return rng.randint(2, 4)


def partition_weights(
    rng: random.Random,
    n_items: int,
    zone: str,
    wt: str,
    texture: str,
) -> List[float]:
    weights = [rng.uniform(0.55, 1.35) for _ in range(n_items)]
    if texture == "dominant_leaf" and zone == "central_belt" and wt == "ambient_storage":
        weights[rng.randrange(n_items)] *= rng.uniform(2.8, 4.4)
    elif texture == "skewed" and wt in ("ambient_storage", "cross_dock"):
        weights[rng.randrange(n_items)] *= rng.uniform(1.8, 2.8)
    elif texture == "fragmented":
        weights = [rng.uniform(0.80, 1.20) for _ in range(n_items)]
    elif texture == "needle" and wt == "refrigerated" and zone != "central_belt":
        spike = rng.randrange(n_items)
        weights[spike] *= rng.uniform(1.3, 1.8)
        weights[(spike + 1) % n_items] *= rng.uniform(0.45, 0.70)
    return weights


def pick_stage_code(rng: random.Random, wt: str, scenario_mode: str, elevated_risk: bool) -> str:
    if wt in COLD_CHAIN_TYPES:
        weights = {"before_event_1": 0.18, "in_event_1": 0.52, "after_event_1": 0.30}
        if scenario_mode == "optional_event_perturbation":
            weights["in_event_1"] += 0.15
        if elevated_risk:
            weights["in_event_1"] += 0.08
            weights["after_event_1"] += 0.04
        return weighted_choice(rng, weights)
    return weighted_choice(rng, {"before_event_1": 0.56, "in_event_1": 0.16, "after_event_1": 0.28})


def loss_rate_for_leaf(
    rng: random.Random,
    zone: str,
    wt: str,
    scenario_mode: str,
    profile: Dict[str, Any],
    stage_code: str,
    emphasize_leaf: bool,
) -> float:
    base_ranges = {
        "ambient_storage": (0.018, 0.060),
        "refrigerated": (0.150, 0.235),
        "frozen_deep": (0.080, 0.165),
        "cross_dock": (0.035, 0.095),
    }
    lo, hi = base_ranges.get(wt, (0.05, 0.12))
    loss_rate = rng.uniform(lo, hi)
    if wt == "refrigerated" and zone == "central_belt":
        loss_rate *= rng.uniform(1.28, 1.58) * float(profile.get("risk_multiplier") or 1.0)
    elif wt in COLD_CHAIN_TYPES and zone == str(profile.get("secondary_risk_zone") or ""):
        loss_rate *= rng.uniform(1.10, 1.28)
    if zone == "rural_spoke":
        loss_rate *= rng.uniform(0.58, 0.76)
    if stage_code == "in_event_1" and wt in COLD_CHAIN_TYPES:
        loss_rate *= float(profile.get("event_boost") or 1.0)
    if scenario_mode == "parent_leaf_reversal" and zone == "central_belt" and wt == "refrigerated":
        loss_rate *= rng.uniform(1.06, 1.18)
    if emphasize_leaf:
        loss_rate *= rng.uniform(1.12, 1.26)
    return clamp(loss_rate, 0.018, 0.35)


def recovered_margin_loss_for_leaf(
    rng: random.Random,
    shipped_units: float,
    loss_rate: float,
    zone: str,
    wt: str,
    scenario_mode: str,
    profile: Dict[str, Any],
    emphasize_leaf: bool,
) -> float:
    severity_ranges = {
        "ambient_storage": (0.18, 0.32),
        "refrigerated": (1.18, 1.62),
        "frozen_deep": (0.58, 0.90),
        "cross_dock": (0.26, 0.46),
    }
    lo, hi = severity_ranges.get(wt, (0.20, 0.40))
    severity = rng.uniform(lo, hi)
    if wt == "refrigerated" and zone == "central_belt":
        severity *= rng.uniform(1.12, 1.36)
    elif wt in COLD_CHAIN_TYPES and zone == str(profile.get("secondary_risk_zone") or ""):
        severity *= rng.uniform(1.04, 1.18)
    if scenario_mode == "parent_leaf_reversal" and zone == "central_belt" and wt == "refrigerated":
        severity *= rng.uniform(1.08, 1.24)
    if emphasize_leaf:
        severity *= rng.uniform(1.12, 1.30)
    return clamp(shipped_units * loss_rate * severity, 1000.0, 450_000.0)


def breach_count_for_leaf(rng: random.Random, wt: str, loss_rate: float, stage_code: str) -> int:
    if wt == "ambient_storage":
        return int(clamp(round(rng.uniform(0, 4) + loss_rate * 20), 0, 6))
    if wt == "cross_dock":
        return int(clamp(round(rng.uniform(1, 8) + loss_rate * 25), 0, 12))
    base = loss_rate * (105 if wt == "refrigerated" else 72)
    if stage_code == "in_event_1":
        base *= 1.28
    return int(clamp(round(base + rng.uniform(0, 6)), 0, 45))


def node_record(
    node_id: str,
    parent_id: str,
    node_name: str,
    level_depth: int,
    logistics_zone: str,
    warehouse_type: str,
    shipped_units: float,
    loss_rate: float,
    recovered_margin_loss: float,
    temperature_breach_count: int,
    stage_code: str,
    warehouse_id: str = "",
) -> Dict[str, Any]:
    return {
        "node_id": node_id,
        "parent_id": parent_id,
        "node_name": node_name,
        "level_depth": level_depth,
        "logistics_zone": logistics_zone,
        "warehouse_type": warehouse_type,
        "warehouse_id": warehouse_id,
        "shipped_units": round(float(shipped_units), 2),
        "loss_rate": round(float(loss_rate), 4),
        "recovered_margin_loss": round(float(recovered_margin_loss), 2),
        "temperature_breach_count": int(temperature_breach_count),
        "stage_code": stage_code,
        "stage_label": stage_label(stage_code) if stage_code else "",
    }


def summarize_leaves(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    leaves = [r for r in records if int(r.get("level_depth") or 0) >= 3]
    zone_sh: Dict[str, float] = {}
    zone_rml: Dict[str, float] = {}
    zone_losses: Dict[str, List[float]] = {}
    type_sh: Dict[str, float] = {}
    type_rml: Dict[str, float] = {}
    central_type_sh: Dict[str, float] = {}
    central_type_rml: Dict[str, float] = {}
    for row in leaves:
        zone = str(row.get("logistics_zone") or "")
        wt = str(row.get("warehouse_type") or "")
        shipped = float(row.get("shipped_units") or 0.0)
        rml = float(row.get("recovered_margin_loss") or 0.0)
        loss_rate = float(row.get("loss_rate") or 0.0)
        zone_sh[zone] = zone_sh.get(zone, 0.0) + shipped
        zone_rml[zone] = zone_rml.get(zone, 0.0) + rml
        zone_losses.setdefault(zone, []).append(loss_rate)
        type_sh[wt] = type_sh.get(wt, 0.0) + shipped
        type_rml[wt] = type_rml.get(wt, 0.0) + rml
        if zone == "central_belt":
            central_type_sh[wt] = central_type_sh.get(wt, 0.0) + shipped
            central_type_rml[wt] = central_type_rml.get(wt, 0.0) + rml
    zone_mean_loss = {
        zone: (sum(values) / len(values))
        for zone, values in zone_losses.items()
        if values
    }
    return {
        "leaves": leaves,
        "zone_sh": zone_sh,
        "zone_rml": zone_rml,
        "zone_mean_loss": zone_mean_loss,
        "type_sh": type_sh,
        "type_rml": type_rml,
        "central_type_sh": central_type_sh,
        "central_type_rml": central_type_rml,
    }


def make_tree(seed: int, scenario_mode: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rng = random.Random(seed)
    profile = choose_profile(rng, scenario_mode)
    zone_weights = allocate_zone_weights(rng, profile)
    network_total = rng.uniform(8_800_000.0, 11_600_000.0)

    seq = [0]

    def next_id(prefix: str) -> str:
        seq[0] += 1
        return f"{prefix}-{seed % 10000:04d}-{seq[0]:03d}"

    leaves: List[Dict[str, Any]] = []
    internal: List[Dict[str, Any]] = []
    root_children: List[Dict[str, Any]] = []

    for zone in ZONES:
        zone_budget = network_total * float(zone_weights.get(zone) or 0.0)
        zone_id = next_id(f"ZON-{zone[:3].upper()}")
        type_nodes: List[Dict[str, Any]] = []
        type_shares = type_shares_for_zone(zone, scenario_mode, rng, profile)

        for wt in WAREHOUSE_TYPES:
            type_id = next_id(f"TYP-{wt[:3].upper()}")
            type_budget = zone_budget * float(type_shares.get(wt) or 0.0)
            warehouse_count = warehouse_count_for_type(zone, wt, scenario_mode, rng)
            weights = partition_weights(rng, warehouse_count, zone, wt, str(profile.get("texture") or "balanced"))
            weight_sum = sum(weights) or 1.0
            emphasized_leaf = rng.randrange(warehouse_count)
            leaf_nodes: List[Dict[str, Any]] = []

            for index in range(warehouse_count):
                warehouse_id = next_id(f"WH-{zone[:2].upper()}")
                shipped_units = clamp(
                    max(5000.0, type_budget * (weights[index] / weight_sum) * rng.uniform(0.94, 1.07)),
                    5000.0,
                    2_500_000.0,
                )
                emphasize_leaf = (
                    wt == "refrigerated"
                    and zone in {"central_belt", str(profile.get("secondary_risk_zone") or "")}
                    and index == emphasized_leaf
                )
                stage_code = pick_stage_code(rng, wt, scenario_mode, emphasize_leaf)
                loss_rate = loss_rate_for_leaf(rng, zone, wt, scenario_mode, profile, stage_code, emphasize_leaf)
                recovered_margin_loss = recovered_margin_loss_for_leaf(
                    rng,
                    shipped_units,
                    loss_rate,
                    zone,
                    wt,
                    scenario_mode,
                    profile,
                    emphasize_leaf,
                )
                breach_count = breach_count_for_leaf(rng, wt, loss_rate, stage_code)
                leaf_record = node_record(
                    node_id=warehouse_id,
                    parent_id=type_id,
                    node_name=f"{label_zone(zone)} / {label_type(wt)} / WH-{index + 1}",
                    level_depth=3,
                    logistics_zone=zone,
                    warehouse_type=wt,
                    warehouse_id=warehouse_id,
                    shipped_units=shipped_units,
                    loss_rate=loss_rate,
                    recovered_margin_loss=recovered_margin_loss,
                    temperature_breach_count=breach_count,
                    stage_code=stage_code,
                )
                leaves.append(leaf_record)
                leaf_nodes.append(
                    {
                        "name": leaf_record["node_name"],
                        "node_id": warehouse_id,
                        "warehouse_id": warehouse_id,
                        "logistics_zone": zone,
                        "warehouse_type": wt,
                        "value": [
                            leaf_record["shipped_units"],
                            leaf_record["loss_rate"],
                            leaf_record["recovered_margin_loss"],
                        ],
                        "recovered_margin_loss": leaf_record["recovered_margin_loss"],
                        "loss_rate": leaf_record["loss_rate"],
                        "temperature_breach_count": leaf_record["temperature_breach_count"],
                        "stage_code": stage_code,
                        "stage_label": leaf_record["stage_label"],
                        "children": [],
                    }
                )

            type_shipped = sum(child["value"][0] for child in leaf_nodes)
            type_loss = (
                sum(child["value"][0] * child["loss_rate"] for child in leaf_nodes) / type_shipped
                if type_shipped > 0
                else 0.1
            )
            type_rml = sum(float(child["recovered_margin_loss"]) for child in leaf_nodes)
            type_breaches = sum(int(child.get("temperature_breach_count") or 0) for child in leaf_nodes)
            type_record = node_record(
                node_id=type_id,
                parent_id=zone_id,
                node_name=f"{label_zone(zone)} / {label_type(wt)}",
                level_depth=2,
                logistics_zone=zone,
                warehouse_type=wt,
                warehouse_id="",
                shipped_units=type_shipped,
                loss_rate=type_loss,
                recovered_margin_loss=type_rml,
                temperature_breach_count=type_breaches,
                stage_code="",
            )
            internal.append(type_record)
            type_nodes.append(
                {
                    "name": type_record["node_name"],
                    "node_id": type_id,
                    "logistics_zone": zone,
                    "warehouse_type": wt,
                    "value": [type_shipped, type_loss, type_rml],
                    "recovered_margin_loss": type_rml,
                    "loss_rate": type_loss,
                    "temperature_breach_count": type_breaches,
                    "children": leaf_nodes,
                }
            )

        zone_shipped = sum(child["value"][0] for child in type_nodes)
        zone_loss = (
            sum(child["value"][0] * child["loss_rate"] for child in type_nodes) / zone_shipped
            if zone_shipped > 0
            else 0.1
        )
        zone_rml = sum(float(child["recovered_margin_loss"]) for child in type_nodes)
        zone_breaches = sum(int(child.get("temperature_breach_count") or 0) for child in type_nodes)
        zone_record = node_record(
            node_id=zone_id,
            parent_id="ROOT",
            node_name=label_zone(zone),
            level_depth=1,
            logistics_zone=zone,
            warehouse_type="",
            warehouse_id="",
            shipped_units=zone_shipped,
            loss_rate=zone_loss,
            recovered_margin_loss=zone_rml,
            temperature_breach_count=zone_breaches,
            stage_code="",
        )
        internal.append(zone_record)
        root_children.append(
            {
                "name": zone_record["node_name"],
                "node_id": zone_id,
                "logistics_zone": zone,
                "warehouse_type": "",
                "value": [zone_shipped, zone_loss, zone_rml],
                "recovered_margin_loss": zone_rml,
                "loss_rate": zone_loss,
                "temperature_breach_count": zone_breaches,
                "children": type_nodes,
            }
        )

    total_shipped = sum(child["value"][0] for child in root_children)
    total_loss = (
        sum(child["value"][0] * child["loss_rate"] for child in root_children) / total_shipped
        if total_shipped > 0
        else 0.1
    )
    total_rml = sum(float(child["recovered_margin_loss"]) for child in root_children)
    total_breaches = sum(int(child.get("temperature_breach_count") or 0) for child in root_children)
    root_record = node_record(
        node_id="ROOT",
        parent_id="",
        node_name="Warehouse Network",
        level_depth=0,
        logistics_zone="",
        warehouse_type="",
        warehouse_id="",
        shipped_units=total_shipped,
        loss_rate=total_loss,
        recovered_margin_loss=total_rml,
        temperature_breach_count=total_breaches,
        stage_code="",
    )

    hierarchy_root = {
        "name": root_record["node_name"],
        "node_id": "ROOT",
        "logistics_zone": "",
        "warehouse_type": "",
        "value": [total_shipped, total_loss, total_rml],
        "recovered_margin_loss": total_rml,
        "loss_rate": total_loss,
        "temperature_breach_count": total_breaches,
        "children": root_children,
    }

    records = [root_record] + internal + leaves
    records.sort(key=lambda row: (int(row.get("level_depth") or 0), str(row.get("node_id") or "")))
    return records, hierarchy_root


def validate_records(records: List[Dict[str, Any]]) -> Tuple[bool, str]:
    summary = summarize_leaves(records)
    leaves = summary["leaves"]
    if len(leaves) < 90:
        return False, f"leaf count {len(leaves)}"

    zone_sh = summary["zone_sh"]
    type_sh = summary["type_sh"]
    type_rml = summary["type_rml"]
    central_type_sh = summary["central_type_sh"]
    central_type_rml = summary["central_type_rml"]
    zone_mean_loss = summary["zone_mean_loss"]

    if zone_sh.get("central_belt", 0.0) < max(zone_sh.values(), default=0.0) - 1e-6:
        return False, "central_belt not leader"

    central_total = sum(central_type_sh.values()) or 1.0
    if central_type_sh.get("ambient_storage", 0.0) / central_total < 0.60:
        return False, "central ambient share"

    network_total_sh = sum(type_sh.values()) or 1.0
    if type_sh.get("ambient_storage", 0.0) < max(type_sh.values(), default=0.0) - 1e-6:
        return False, "ambient not shipped leader"
    if type_sh.get("refrigerated", 0.0) / network_total_sh >= 0.24:
        return False, "refrigerated shipped share too high"

    network_total_rml = sum(type_rml.values()) or 1.0
    if type_rml.get("refrigerated", 0.0) / network_total_rml <= 0.40:
        return False, "refrigerated rml share too low"
    if type_rml.get("refrigerated", 0.0) < max(type_rml.values(), default=0.0) - 1e-6:
        return False, "refrigerated not rml leader"

    if central_type_rml.get("refrigerated", 0.0) <= central_type_rml.get("ambient_storage", 0.0):
        return False, "central refrigerated risk not leading"

    ambient_losses = [float(r.get("loss_rate") or 0.0) for r in leaves if str(r.get("warehouse_type") or "") == "ambient_storage"]
    refrigerated_losses = [float(r.get("loss_rate") or 0.0) for r in leaves if str(r.get("warehouse_type") or "") == "refrigerated"]
    if ambient_losses and refrigerated_losses:
        ambient_mean = sum(ambient_losses) / len(ambient_losses)
        refrigerated_mean = sum(refrigerated_losses) / len(refrigerated_losses)
        if refrigerated_mean <= ambient_mean * 2.2:
            return False, "refrigerated vs ambient loss gap"

    best_zone = min(zone_mean_loss, key=lambda zone: zone_mean_loss[zone]) if zone_mean_loss else ""
    if best_zone != "rural_spoke":
        return False, "rural_spoke not efficiency leader"
    return True, "ok"


def generate_with_retries(
    package: Dict[str, Any],
    seed: int,
    scenario_mode: str,
    max_trials: int = 24,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    del package
    for trial in range(max_trials):
        effective_seed = seed + trial * 9973
        try:
            records, root = make_tree(effective_seed, scenario_mode)
            ok, _ = validate_records(records)
            if ok:
                return records, root
        except (RuntimeError, ZeroDivisionError):
            continue
    records, root = make_tree(seed + 19391, scenario_mode)
    ok, msg = validate_records(records)
    if not ok:
        raise RuntimeError(f"validation failed: {msg}")
    return records, root


def build_story_metadata(records: List[Dict[str, Any]], scenario_mode: str) -> Dict[str, Any]:
    summary = summarize_leaves(records)
    leaves = summary["leaves"]
    zone_sh = summary["zone_sh"]
    zone_rml = summary["zone_rml"]
    zone_mean_loss = summary["zone_mean_loss"]
    type_sh = summary["type_sh"]
    type_rml = summary["type_rml"]
    central_type_rml = summary["central_type_rml"]

    largest_leaf = max(leaves, key=lambda row: float(row.get("shipped_units") or 0.0)) if leaves else {}
    riskiest_leaf = max(leaves, key=lambda row: float(row.get("recovered_margin_loss") or 0.0)) if leaves else {}
    return {
        "largest_zone": max(zone_sh, key=lambda zone: zone_sh[zone]) if zone_sh else "",
        "riskiest_zone": max(zone_rml, key=lambda zone: zone_rml[zone]) if zone_rml else "",
        "efficiency_leader": min(zone_mean_loss, key=lambda zone: zone_mean_loss[zone]) if zone_mean_loss else "",
        "dominant_area_type": max(type_sh, key=lambda wt: type_sh[wt]) if type_sh else "",
        "dominant_risk_type": max(type_rml, key=lambda wt: type_rml[wt]) if type_rml else "",
        "central_risk_type": max(central_type_rml, key=lambda wt: central_type_rml[wt]) if central_type_rml else "",
        "largest_leaf_name": str(largest_leaf.get("node_name") or ""),
        "riskiest_leaf_name": str(riskiest_leaf.get("node_name") or ""),
        "scenario_note": scenario_mode,
        "leaf_count": len(leaves),
    }


def applied_mechanisms_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["event_spike", "cold_chain_stress"]
    if mode == "parent_leaf_reversal":
        return ["rollup_inversion", "risk_leaf"]
    if mode == "hidden_leaf_signal":
        return ["needle_risk_leaf", "subtree_masking"]
    return ["hierarchy_rollup", "risk_leaf"]


def build_instance(package: Dict[str, Any], seed: int, seed_id: str, instance_index: int) -> Dict[str, Any]:
    rng = random.Random(seed)
    scenario_mode = choose_scenario_mode(package, rng, seed=seed)
    records, hierarchy_root = generate_with_retries(package, seed, scenario_mode)
    if not isinstance(hierarchy_root, dict) or not hierarchy_root.get("children"):
        raise RuntimeError("treemap_02: internal error — empty hierarchy_root after generation")
    title = package.get("theme", {}).get("title") or THEME_ID
    story = build_story_metadata(records, scenario_mode)

    out: Dict[str, Any] = {
        "instance_id": f"{THEME_ID}_i{instance_index:03d}",
        "theme_id": THEME_ID,
        "title": str(title),
        "chart_type": CHART_TYPE,
        "chart_slug": str(package.get("chart_type") or CHART_TYPE).lower(),
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": int(seed),
        "applied_mechanisms": applied_mechanisms_for_mode(scenario_mode),
        "applied_events": ["cold_chain_disruption"] if scenario_mode == "optional_event_perturbation" else [],
        "field_roles": {
            "id": "node_id",
            "parent": "parent_id",
            "value": "shipped_units",
            "color": "loss_rate",
            "group": "logistics_zone",
        },
        "story_metadata": story,
        "payload": {
            "kind": "treemap_hierarchy",
            "records": records,
            "hierarchy_root": hierarchy_root,
            "series_configuration": (package.get("theme_spec") or {}).get("series_configuration", {}),
        },
        "chart_config": {
            "metric_fields": ["shipped_units", "recovered_margin_loss"],
            "default_metric": "shipped_units",
            "color_field": "loss_rate",
            "visual_dimension": {"shipped_units": 0, "loss_rate": 1, "recovered_margin_loss": 2},
            "group_field": "logistics_zone",
            "supports_vertical_brush": False,
            "animation": False,
        },
    }
    if _LAYOUT:
        try:
            out["layout"] = get_layout_payload("L01", str(out.get("chart_type") or CHART_TYPE).lower())
        except Exception:
            pass
    return out


def ensure_writable(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists (use --overwrite): {path}")


def main() -> int:
    ap = argparse.ArgumentParser(description="treemap_02 data generator (package_re)")
    ap.add_argument("--package", default=str(_THEME_DIR / DEFAULT_PACKAGE), help="path to zzz_treemap_02_package_re.json")
    ap.add_argument("--output", default=str(DEFAULT_OUTPUT_DIR), help="output directory or single .json file")
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=1)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    package = load_json(_theme_path(args.package))
    output_path = _theme_path(args.output)
    jobs: List[Tuple[int, str, Path, int]] = []
    if args.seed_plan:
        seeds = parse_seed_plan(package)
        out_dir = output_path if output_path.suffix.lower() != ".json" else output_path.parent
        for i, seed in enumerate(seeds, start=1):
            jobs.append((seed, f"seed{i:02d}", out_dir / f"{THEME_ID}_seed{i:02d}.json", args.instance_index + i - 1))
    else:
        if output_path.suffix.lower() == ".json":
            jobs.append((args.seed, "seed01", output_path, args.instance_index))
        else:
            for i in range(args.count):
                jobs.append(
                    (
                        args.seed + i,
                        f"seed{args.instance_index + i:02d}",
                        output_path / f"{THEME_ID}_seed{args.instance_index + i:02d}.json",
                        args.instance_index + i,
                    )
                )

    written = 0
    for seed, seed_id, out_file, idx in jobs:
        ensure_writable(out_file, args.overwrite)
        save_json(out_file, build_instance(package, seed, seed_id, idx))
        written += 1
        print(f"[ok] {out_file}")

    print(json.dumps({"written": written, "seed_plan": bool(args.seed_plan)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
