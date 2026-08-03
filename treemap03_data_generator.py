#!/usr/bin/env python3
"""
treemap_03 synthetic storage-mesh generator.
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

THEME_ID = "treemap_03"
CHART_TYPE = "treemap"
_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_PACKAGE = "zzz_treemap_03_package_re.json"
DEFAULT_OUTPUT_DIR = _THEME_DIR / "outputs" / "data_json"


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()

SECTOR_CLUSTERS = [
    "Auralith_Span",
    "Brimcoil_Yard",
    "Cinderlace_Mesh",
    "Driftvault_Ring",
    "Emberfen_Array",
    "Frostmere_Grid",
    "Glimmerhollow_Bay",
    "Hexafern_Stack",
    "Ionweave_Block",
    "Jasperloom_Field",
    "Kiteglass_Nest",
    "Lunarch_Shelf",
]

STORAGE_BANDS = [
    "bulk_archive",
    "live_cache",
    "parity_mirror",
    "cold_stack",
    "relay_buffer",
    "quarantine_slice",
    "echo_index",
]

CYCLE_PHASES = ["phase_spark", "phase_drift", "phase_glow"]
LEVEL_CHOICES = ["low", "mid", "high"]


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def parse_seed_plan(package: Dict[str, Any]) -> List[int]:
    proto = package.get("generator_enhancement_contract", {}).get("seed_protocol", {})
    raw = proto.get("recommended_seed_list")
    if isinstance(raw, list) and raw:
        out: List[int] = []
        for seed in raw:
            try:
                out.append(int(seed))
            except (TypeError, ValueError):
                continue
        if out:
            return out
    count = int(proto.get("required_seed_count_per_theme", 10) or 10)
    return [101 + 97 * i for i in range(max(1, count))]


def ordered_scenario_modes(package: Dict[str, Any]) -> List[str]:
    modes = (package.get("theme_spec") or {}).get("sampling_policy", {}).get("scenario_modes", [])
    out = [str(mode).strip() for mode in modes if str(mode).strip()]
    return out or [
        "baseline_hierarchy_composition",
        "branch_dominance",
        "hidden_leaf_signal",
        "parent_leaf_reversal",
        "optional_event_perturbation",
    ]


def weighted_choice(rng: random.Random, weights: Dict[str, float]) -> str:
    items = list(weights.items())
    total = sum(max(0.0, float(v)) for _, v in items)
    if total <= 0:
        return str(items[0][0])
    pick = rng.random() * total
    acc = 0.0
    for name, weight in items:
        acc += max(0.0, float(weight))
        if pick <= acc:
            return str(name)
    return str(items[-1][0])


def choose_scenario_mode(package: Dict[str, Any], seed: int, rng: random.Random) -> str:
    modes = ordered_scenario_modes(package)
    planned = parse_seed_plan(package)
    if seed in planned:
        return modes[planned.index(seed) % len(modes)]
    priors = (package.get("theme_spec") or {}).get("sampling_policy", {}).get("mode_priors", {})
    if isinstance(priors, dict) and priors:
        usable = {str(k): float(v) for k, v in priors.items() if str(k) in modes}
        if usable:
            return weighted_choice(rng, usable)
    return str(rng.choice(modes))


def choose_variation_profile(package: Dict[str, Any], rng: random.Random) -> Dict[str, str]:
    axes = (package.get("generator_enhancement_contract") or {}).get("variation_axes", [])
    profile: Dict[str, str] = {}
    if not isinstance(axes, list):
        return profile
    for axis in axes:
        if isinstance(axis, dict):
            name = str(axis.get("axis_name") or "").strip()
        else:
            name = str(axis).strip()
        if name:
            profile[name] = str(rng.choice(LEVEL_CHOICES))
    return profile


def labelize(value: str) -> str:
    return str(value).replace("_", " ").title()


def band_access_range(band: str) -> Tuple[float, float]:
    if band == "bulk_archive":
        return (0.22, 0.48)
    if band == "live_cache":
        return (0.76, 0.95)
    if band == "parity_mirror":
        return (0.38, 0.62)
    if band == "cold_stack":
        return (0.58, 0.82)
    if band == "relay_buffer":
        return (0.46, 0.68)
    if band == "quarantine_slice":
        return (0.34, 0.56)
    return (0.68, 0.9)


def sector_band_list(sector: str, rng: random.Random, n_bands: int) -> List[str]:
    if sector == "Auralith_Span":
        base = ["bulk_archive", "parity_mirror", "relay_buffer"]
        pool = ["cold_stack", "quarantine_slice", "echo_index", "live_cache"]
    elif sector == "Frostmere_Grid":
        base = ["live_cache", "echo_index", "cold_stack"]
        pool = ["relay_buffer", "parity_mirror", "quarantine_slice"]
    else:
        base = [rng.choice(STORAGE_BANDS)]
        pool = [band for band in STORAGE_BANDS if band not in base]
    chosen = list(dict.fromkeys(base))
    while len(chosen) < n_bands:
        band = rng.choice(pool)
        if band not in chosen:
            chosen.append(band)
    return chosen[:n_bands]


def scenario_profile(mode: str) -> Dict[str, float]:
    profile: Dict[str, float] = {
        "auralith_boost": 6.0,
        "frostmere_boost": 1.7,
        "repair_drag": 1.0,
        "frostmere_recover_bonus": 1.34,
        "challenger_boost": 1.0,
    }
    if mode == "branch_dominance":
        profile.update({"auralith_boost": 7.0, "repair_drag": 1.08, "frostmere_recover_bonus": 1.38})
    elif mode == "hidden_leaf_signal":
        profile.update({"frostmere_boost": 2.0, "frostmere_recover_bonus": 1.5})
    elif mode == "parent_leaf_reversal":
        profile.update({"repair_drag": 1.14, "challenger_boost": 1.08, "frostmere_recover_bonus": 1.42})
    elif mode == "optional_event_perturbation":
        profile.update({"repair_drag": 1.24, "frostmere_recover_bonus": 1.46})
    return profile


def variation_scalar(level: str, low: float, mid: float, high: float) -> float:
    if level == "low":
        return low
    if level == "high":
        return high
    return mid


def build_leaf_record(
    *,
    node_id: str,
    parent_id: str,
    node_name: str,
    level_depth: int,
    sector_cluster: str,
    storage_band: str,
    used_capacity_tb: float,
    access_density: float,
    recoverable_index: float,
    repair_ticket_count: int,
    cycle_phase: str,
) -> Dict[str, Any]:
    return {
        "node_id": node_id,
        "parent_id": parent_id,
        "node_name": node_name,
        "level_depth": level_depth,
        "sector_cluster": sector_cluster,
        "storage_band": storage_band,
        "used_capacity_tb": round(float(used_capacity_tb), 2),
        "access_density": round(float(access_density), 4),
        "recoverable_index": round(float(recoverable_index), 2),
        "repair_ticket_count": int(repair_ticket_count),
        "cycle_phase": cycle_phase,
    }


def hierarchy_node_from_record(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": record["node_name"],
        "node_id": record["node_id"],
        "sector_cluster": record["sector_cluster"],
        "storage_band": record["storage_band"],
        "used_capacity_tb": record["used_capacity_tb"],
        "access_density": record["access_density"],
        "recoverable_index": record["recoverable_index"],
        "repair_ticket_count": record["repair_ticket_count"],
        "cycle_phase": record["cycle_phase"],
        "value": [
            record["used_capacity_tb"],
            record["access_density"],
            record["recoverable_index"],
        ],
        "children": [],
    }


def aggregate_record(
    *,
    node_id: str,
    parent_id: str,
    node_name: str,
    level_depth: int,
    sector_cluster: str,
    storage_band: str,
    children: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    total_used = sum(float(child["used_capacity_tb"]) for child in children)
    total_recoverable = sum(float(child["recoverable_index"]) for child in children)
    total_repairs = sum(int(child["repair_ticket_count"]) for child in children)
    weighted_access = (
        sum(float(child["used_capacity_tb"]) * float(child["access_density"]) for child in children) / total_used
        if total_used > 0
        else 0.0
    )
    record = build_leaf_record(
        node_id=node_id,
        parent_id=parent_id,
        node_name=node_name,
        level_depth=level_depth,
        sector_cluster=sector_cluster,
        storage_band=storage_band,
        used_capacity_tb=total_used,
        access_density=weighted_access,
        recoverable_index=total_recoverable,
        repair_ticket_count=total_repairs,
        cycle_phase="",
    )
    node = hierarchy_node_from_record(record)
    node["children"] = children
    return record, node


def sort_hierarchy(node: Dict[str, Any]) -> Dict[str, Any]:
    children = node.get("children")
    if not isinstance(children, list) or not children:
        return node
    normalized = [sort_hierarchy(dict(child)) for child in children]
    normalized.sort(
        key=lambda child: (
            float(child.get("used_capacity_tb") or 0.0),
            float(child.get("recoverable_index") or 0.0),
            str(child.get("name") or ""),
        ),
        reverse=True,
    )
    node["children"] = normalized
    return node


def make_tree(seed: int, scenario_mode: str, variation_profile: Dict[str, str]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rng = random.Random(seed)
    profile = scenario_profile(scenario_mode)

    top_level = variation_profile.get("top_level_concentration_profile", "mid")
    child_level = variation_profile.get("child_fragmentation_profile", "mid")
    imbalance_level = variation_profile.get("subtree_imbalance_profile", "mid")
    hidden_level = variation_profile.get("hidden_subtree_importance_profile", "mid")

    n_bands_lo = 3
    n_bands_hi = 4 if child_level != "high" else 5
    n_blocks_lo = 2 if child_level == "low" else 3
    n_blocks_hi = 4 if child_level == "mid" else 5

    seq = [0]

    def next_id(prefix: str) -> str:
        seq[0] += 1
        return f"{prefix}-{seed % 10000:04d}-{seq[0]:03d}"

    sector_weights = {sector: rng.uniform(0.62, 1.18) for sector in SECTOR_CLUSTERS}
    sector_weights["Auralith_Span"] *= profile["auralith_boost"] * variation_scalar(top_level, 0.9, 1.0, 1.14)
    sector_weights["Frostmere_Grid"] *= profile["frostmere_boost"] * variation_scalar(hidden_level, 1.0, 1.08, 1.18)
    sector_weights["Glimmerhollow_Bay"] *= variation_scalar(hidden_level, 0.92, 0.98, 1.04)
    if scenario_mode == "parent_leaf_reversal":
        sector_weights["Driftvault_Ring"] *= profile["challenger_boost"]
    if scenario_mode == "optional_event_perturbation":
        sector_weights["Emberfen_Array"] *= 1.08

    total_weight = sum(sector_weights.values())
    base_capacity = rng.uniform(9000.0, 11800.0)

    records: List[Dict[str, Any]] = []
    root_children: List[Dict[str, Any]] = []

    for sector in SECTOR_CLUSTERS:
        sector_total = base_capacity * sector_weights[sector] / total_weight * rng.uniform(0.92, 1.08)
        sector_id = next_id(f"SEC-{sector[:3].upper()}")
        band_count = rng.randint(n_bands_lo, n_bands_hi)
        bands = sector_band_list(sector, rng, band_count)

        band_nodes: List[Dict[str, Any]] = []
        band_records: List[Dict[str, Any]] = []

        band_weights = {band: rng.uniform(0.45, 1.15) for band in bands}
        if sector == "Auralith_Span" and "bulk_archive" in band_weights:
            band_weights["bulk_archive"] *= variation_scalar(imbalance_level, 2.0, 2.45, 2.9)
        if sector == "Frostmere_Grid":
            for band in ("live_cache", "echo_index"):
                if band in band_weights:
                    band_weights[band] *= variation_scalar(hidden_level, 1.2, 1.35, 1.55)

        band_weight_total = sum(band_weights.values()) or 1.0
        for band in bands:
            band_id = next_id(f"BND-{band[:3].upper()}")
            band_total = sector_total * band_weights[band] / band_weight_total * rng.uniform(0.92, 1.08)
            block_count = rng.randint(n_blocks_lo, n_blocks_hi)
            block_weights = [rng.uniform(0.28, 1.0) for _ in range(block_count)]
            if sector == "Auralith_Span" and band == "bulk_archive":
                block_weights[0] *= variation_scalar(imbalance_level, 1.5, 1.95, 2.4)
            block_weight_total = sum(block_weights) or 1.0

            access_lo, access_hi = band_access_range(band)
            if sector == "Auralith_Span" and band == "bulk_archive":
                access_hi = min(access_hi, 0.42)
            if sector == "Frostmere_Grid" and band in ("live_cache", "echo_index"):
                access_lo = max(access_lo, 0.82)
            if scenario_mode == "optional_event_perturbation" and sector == "Auralith_Span" and band in ("bulk_archive", "parity_mirror"):
                access_lo *= 0.88
                access_hi *= 0.92

            leaf_nodes: List[Dict[str, Any]] = []
            leaf_records: List[Dict[str, Any]] = []
            for idx, weight in enumerate(block_weights, start=1):
                block_id = next_id(f"BLK-{sector[:2].upper()}")
                used = band_total * weight / block_weight_total
                used = clamp(used, 18.0, 640.0)
                access = rng.uniform(access_lo, access_hi)
                repair_base = (1.0 - access) * rng.uniform(28.0, 66.0)
                if band in ("bulk_archive", "quarantine_slice"):
                    repair_base *= 1.12
                if sector == "Auralith_Span" and band == "bulk_archive":
                    repair_base *= profile["repair_drag"]
                if sector == "Frostmere_Grid" and band in ("live_cache", "echo_index"):
                    repair_base *= 0.76
                repair = int(clamp(round(repair_base), 0, 72))
                recover = used * access * rng.uniform(0.72, 0.98)
                if sector == "Auralith_Span" and band == "bulk_archive":
                    recover *= rng.uniform(0.6, 0.8)
                if sector == "Frostmere_Grid":
                    recover *= profile["frostmere_recover_bonus"] * rng.uniform(1.1, 1.22)
                phase = str(rng.choice(CYCLE_PHASES))
                leaf_record = build_leaf_record(
                    node_id=block_id,
                    parent_id=band_id,
                    node_name=f"{labelize(sector)} / {labelize(band)} / B{idx}",
                    level_depth=3,
                    sector_cluster=sector,
                    storage_band=band,
                    used_capacity_tb=used,
                    access_density=clamp(access, 0.18, 0.97),
                    recoverable_index=clamp(recover, 8.0, 520.0),
                    repair_ticket_count=repair,
                    cycle_phase=phase,
                )
                leaf_records.append(leaf_record)
                leaf_nodes.append(hierarchy_node_from_record(leaf_record))

            band_record, band_node = aggregate_record(
                node_id=band_id,
                parent_id=sector_id,
                node_name=f"{labelize(sector)} / {labelize(band)}",
                level_depth=2,
                sector_cluster=sector,
                storage_band=band,
                children=leaf_nodes,
            )
            band_records.append(band_record)
            band_nodes.append(band_node)
            records.extend(leaf_records)

        sector_record, sector_node = aggregate_record(
            node_id=sector_id,
            parent_id="ROOT",
            node_name=labelize(sector),
            level_depth=1,
            sector_cluster=sector,
            storage_band="",
            children=band_nodes,
        )
        root_children.append(sector_node)
        records.extend(band_records)
        records.append(sector_record)

    root_record, root_node = aggregate_record(
        node_id="ROOT",
        parent_id="",
        node_name="Vault Root",
        level_depth=0,
        sector_cluster="",
        storage_band="",
        children=root_children,
    )
    records.append(root_record)
    records.sort(key=lambda row: (int(row.get("level_depth") or 0), str(row.get("node_id") or "")))
    return records, root_node


def validate_records(records: List[Dict[str, Any]]) -> Tuple[bool, str]:
    leaves = [row for row in records if int(row.get("level_depth") or 0) >= 3]
    if len(leaves) < 80:
        return False, f"leaf count {len(leaves)}"

    sector_rows = [row for row in records if int(row.get("level_depth") or 0) == 1]
    by_capacity = {
        str(row.get("sector_cluster") or ""): float(row.get("used_capacity_tb") or 0.0)
        for row in sector_rows
    }
    by_recoverable = {
        str(row.get("sector_cluster") or ""): float(row.get("recoverable_index") or 0.0)
        for row in sector_rows
    }
    if max(by_capacity, key=by_capacity.get) != "Auralith_Span":
        return False, "Auralith_Span not top capacity"
    if max(by_recoverable, key=by_recoverable.get) != "Frostmere_Grid":
        return False, "Frostmere_Grid not top recoverable"

    auralith_bulk = [
        float(row.get("access_density") or 0.0)
        for row in leaves
        if row.get("sector_cluster") == "Auralith_Span" and row.get("storage_band") == "bulk_archive"
    ]
    frostmere_live = [
        float(row.get("access_density") or 0.0)
        for row in leaves
        if row.get("sector_cluster") == "Frostmere_Grid" and row.get("storage_band") == "live_cache"
    ]
    if not auralith_bulk or not frostmere_live:
        return False, "missing critical bands"
    if sum(auralith_bulk) / len(auralith_bulk) >= sum(frostmere_live) / len(frostmere_live):
        return False, "Auralith bulk too healthy"

    auralith_band_rows = [
        row for row in records if int(row.get("level_depth") or 0) == 2 and row.get("sector_cluster") == "Auralith_Span"
    ]
    if not auralith_band_rows:
        return False, "missing Auralith bands"
    largest_band = max(auralith_band_rows, key=lambda row: float(row.get("used_capacity_tb") or 0.0))
    if str(largest_band.get("storage_band") or "") != "bulk_archive":
        return False, "Auralith bulk_archive not dominant"
    return True, "ok"


def generate_with_retries(
    package: Dict[str, Any],
    seed: int,
    scenario_mode: str,
    variation_profile: Dict[str, str],
    max_trials: int = 18,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    for trial in range(max_trials):
        eff_seed = seed + trial * 9973
        records, root = make_tree(eff_seed, scenario_mode, variation_profile)
        ok, _ = validate_records(records)
        if ok:
            return records, root
    records, root = make_tree(seed + 19391, scenario_mode, variation_profile)
    ok, message = validate_records(records)
    if not ok:
        raise RuntimeError(f"validation failed: {message}")
    return records, root


def build_story_metadata(records: List[Dict[str, Any]], scenario_mode: str) -> Dict[str, Any]:
    leaves = [row for row in records if int(row.get("level_depth") or 0) >= 3]
    sector_rows = [row for row in records if int(row.get("level_depth") or 0) == 1]
    band_rows = [row for row in records if int(row.get("level_depth") or 0) == 2]
    largest_sector = max(sector_rows, key=lambda row: float(row.get("used_capacity_tb") or 0.0))
    hidden_sector = max(sector_rows, key=lambda row: float(row.get("recoverable_index") or 0.0))
    largest_leaf = max(leaves, key=lambda row: float(row.get("used_capacity_tb") or 0.0))
    lowest_access_leaf = min(leaves, key=lambda row: float(row.get("access_density") or 0.0))
    highest_repair_leaf = max(leaves, key=lambda row: int(row.get("repair_ticket_count") or 0))
    fragile_candidates = [
        row
        for row in band_rows
        if str(row.get("sector_cluster") or "") == "Auralith_Span"
        and str(row.get("storage_band") or "") == "bulk_archive"
    ]
    fragile_band = (
        max(fragile_candidates, key=lambda row: float(row.get("used_capacity_tb") or 0.0))
        if fragile_candidates
        else min(
            band_rows,
            key=lambda row: (
                float(row.get("access_density") or 0.0),
                -float(row.get("used_capacity_tb") or 0.0),
            ),
        )
    )
    return {
        "largest_sector": str(largest_sector.get("sector_cluster") or ""),
        "largest_sector_id": str(largest_sector.get("node_id") or ""),
        "hidden_sector": str(hidden_sector.get("sector_cluster") or ""),
        "hidden_sector_id": str(hidden_sector.get("node_id") or ""),
        "largest_leaf_name": str(largest_leaf.get("node_name") or ""),
        "largest_leaf_id": str(largest_leaf.get("node_id") or ""),
        "lowest_access_leaf_name": str(lowest_access_leaf.get("node_name") or ""),
        "lowest_access_leaf_id": str(lowest_access_leaf.get("node_id") or ""),
        "highest_repair_leaf_name": str(highest_repair_leaf.get("node_name") or ""),
        "highest_repair_leaf_id": str(highest_repair_leaf.get("node_id") or ""),
        "leaf_count": len(leaves),
        "scenario_note": scenario_mode,
        "fragile_band": "Auralith_Span / bulk_archive",
        "fragile_band_name": str(fragile_band.get("node_name") or ""),
        "fragile_band_id": str(fragile_band.get("node_id") or ""),
    }


def applied_mechanisms_for_mode(mode: str) -> List[str]:
    base = ["hierarchy_rollup", "dominant_branch", "recoverable_reversal"]
    if mode == "optional_event_perturbation":
        return base + ["access_drag_spike"]
    if mode == "parent_leaf_reversal":
        return base + ["parent_leaf_reversal"]
    return base


def build_instance(package: Dict[str, Any], seed: int, seed_id: str, instance_index: int) -> Dict[str, Any]:
    rng = random.Random(seed)
    scenario_mode = choose_scenario_mode(package, seed, rng)
    variation_profile = choose_variation_profile(package, rng)
    records, hierarchy_root = generate_with_retries(package, seed, scenario_mode, variation_profile)
    hierarchy_root = sort_hierarchy(hierarchy_root)
    story = build_story_metadata(records, scenario_mode)

    out: Dict[str, Any] = {
        "instance_id": f"{THEME_ID}_i{instance_index:03d}",
        "theme_id": THEME_ID,
        "title": str((package.get("theme") or {}).get("title") or THEME_ID),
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
            "value": "used_capacity_tb",
            "color": "access_density",
            "group": "sector_cluster",
        },
        "story_metadata": story,
        "payload": {
            "kind": "treemap_hierarchy",
            "records": records,
            "hierarchy_root": hierarchy_root,
            "series_configuration": (package.get("theme_spec") or {}).get("series_configuration", {}),
        },
        "chart_config": {
            "metric_fields": ["used_capacity_tb", "recoverable_index"],
            "default_metric": "used_capacity_tb",
            "metric_labels": {
                "used_capacity_tb": "Used Capacity",
                "recoverable_index": "Recoverable Index",
            },
            "color_field": "access_density",
            "color_label": "Access Density",
            "group_field": "sector_cluster",
            "supports_vertical_brush": False,
            "animation": False,
        },
    }
    if _LAYOUT:
        try:
            out["layout"] = get_layout_payload("L01", CHART_TYPE)
        except Exception:
            pass
    return out


def ensure_writable(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists (use --overwrite): {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="treemap_03 synthetic storage-mesh generator")
    parser.add_argument("--package", default=str(_THEME_DIR / DEFAULT_PACKAGE), help="path to zzz_treemap_03_package_re.json")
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
        for idx, seed in enumerate(seeds, start=1):
            jobs.append((seed, f"seed{idx:02d}", out_dir / f"{THEME_ID}_seed{idx:02d}.json", args.instance_index + idx - 1))
    elif output_path.suffix.lower() == ".json":
        jobs.append((args.seed, "seed01", output_path, args.instance_index))
    else:
        for i in range(args.count):
            job_index = args.instance_index + i
            jobs.append((args.seed + i, f"seed{job_index:02d}", output_path / f"{THEME_ID}_seed{job_index:02d}.json", job_index))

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
