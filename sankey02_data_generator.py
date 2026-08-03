#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_ID = "sankey_02"
CHART_TYPE = "sankey"
CHART_SLUG = "sankey_02"

_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_PACKAGE = "zzz_sankey_02_package_re.json"
DEFAULT_OUTPUT_DIR = _THEME_DIR / "outputs" / "data_json"


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()

LAYERS = [
    "layer_1_farm",
    "layer_2_packing",
    "layer_3_transport",
    "layer_4_crossdock",
    "layer_5_hub",
    "layer_6_retail",
]

TRANSPORT_LANES = ["domestic_highway", "export_air", "export_sea", "regional_rail", "crossdock_express"]
PACKAGING_METHODS = ["standard_box", "padded_crate", "vacuum_seal", "refrigerated_container"]
BREACH_STAGES = ["before_breach", "during_breach", "after_breach"]

BREACH_STAGE_LABEL = {
    "before_breach": "Before breach window",
    "during_breach": "During breach window",
    "after_breach": "After breach window",
}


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
    if isinstance(seeds, list) and seeds:
        out: List[int] = []
        for s in seeds:
            try:
                out.append(int(s))
            except (TypeError, ValueError):
                continue
        if out:
            return out
    req = int(proto.get("required_seed_count_per_theme", 10) or 10)
    return [101 + 97 * i for i in range(max(1, req))]


def weighted_choice(rng: random.Random, weights: Dict[str, float]) -> str:
    items = list(weights.items())
    total = sum(max(0.0, float(v)) for _, v in items)
    if total <= 0:
        return str(items[0][0])
    t = rng.random() * total
    acc = 0.0
    for name, w in items:
        acc += max(0.0, float(w))
        if t <= acc:
            return str(name)
    return str(items[-1][0])


def choose_scenario_mode(package: Dict[str, Any], rng: random.Random) -> str:
    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    priors = policy.get("mode_priors")
    if isinstance(priors, dict) and priors:
        safe_priors = {str(k): float(v) for k, v in priors.items()}
        return weighted_choice(rng, safe_priors)
    modes = policy.get("scenario_modes")
    if isinstance(modes, list) and modes:
        return str(rng.choice(modes))
    return "baseline_flow_structure"


def choose_variation_profile(package: Dict[str, Any], rng: random.Random) -> Dict[str, str]:
    axes = package.get("generator_enhancement_contract", {}).get("variation_axes", [])
    profile: Dict[str, str] = {}
    if not isinstance(axes, list):
        return profile
    options_map: Dict[str, List[str]] = {
        "dominant_path_profile": ["ratio_5_1", "ratio_4_1", "ratio_3_1"],
        "branching_profile": ["sparse", "medium", "dense"],
        "bottleneck_location_profile": ["crossdock_focus", "mixed_hub", "hub_north_bias"],
        "leakage_profile": ["leak_3x", "leak_5x", "leak_8x"],
        "hidden_secondary_path_profile": ["none", "regional_rail_noise", "export_sea_alt"],
        "source_target_concentration_profile": ["source_weighted", "balanced", "target_weighted"],
    }
    for axis in axes:
        if not isinstance(axis, dict):
            continue
        axis_name = str(axis.get("axis_name") or axis.get("axis") or "").strip()
        if not axis_name:
            continue
        opts = options_map.get(axis_name, ["default"])
        profile[axis_name] = str(rng.choice(opts))
    return profile


def build_layer_nodes(rng: random.Random, n_nodes: int) -> Dict[str, List[str]]:
    nodes: Dict[str, List[str]] = {layer: [] for layer in LAYERS}
    for i in range(1, n_nodes + 1):
        nodes["layer_1_farm"].append(f"farm_{i:02d}")
        nodes["layer_2_packing"].append(f"pack_{i:02d}")
        nodes["layer_3_transport"].append(f"tran_{i:02d}")
        nodes["layer_4_crossdock"].append(f"cd_{i:02d}")
        nodes["layer_5_hub"].append(f"hub_{i:02d}")
        nodes["layer_6_retail"].append(f"retail_{i:02d}")
    mid = max(1, n_nodes // 2)
    nodes["layer_4_crossdock"][mid - 1] = "crossdock_central"
    nodes["layer_5_hub"][0] = "hub_north"
    if n_nodes > 1:
        nodes["layer_5_hub"][1] = "hub_south"
    return nodes


def pick_transport(
    rng: random.Random,
    hidden_export: str,
    secondary_distractor: str,
) -> str:
    r = rng.random()
    if r < 0.58:
        return "domestic_highway"
    if r < 0.58 + 0.18:
        return hidden_export
    if r < 0.58 + 0.18 + 0.12:
        return "export_sea" if hidden_export == "export_air" else "export_air"
    if r < 0.92:
        return secondary_distractor
    return rng.choice([x for x in TRANSPORT_LANES if x not in ("domestic_highway",)])


def spoilage_rate_base(lane: str, hidden_export: str, rng: random.Random) -> float:
    if lane == "domestic_highway":
        return rng.uniform(0.018, 0.024)
    if lane in ("export_air", "export_sea"):
        mult = 4.2 if lane == hidden_export else rng.uniform(3.2, 4.8)
        return rng.uniform(0.07, 0.11) * (mult / 4.2)
    return rng.uniform(0.035, 0.065)


def packaging_factor(pack: str, lane: str, hidden_export: str, mitigation: str, rng: random.Random) -> float:
    base = 1.0
    if lane in (hidden_export, "export_air", "export_sea"):
        if pack == mitigation:
            base *= rng.uniform(0.35, 0.48)
        elif pack == "standard_box":
            base *= 1.0
        elif pack == "padded_crate" and mitigation != "padded_crate":
            base *= rng.uniform(0.55, 0.75)
        else:
            base *= rng.uniform(0.82, 0.98)
    else:
        if pack == mitigation:
            base *= rng.uniform(0.92, 0.99)
    return base


def breach_rate_for_link(
    lane: str,
    src: str,
    tgt: str,
    hidden_export: str,
    rng: random.Random,
) -> float:
    touch_cd = src == "crossdock_central" or tgt == "crossdock_central"
    if lane == hidden_export and touch_cd:
        return rng.uniform(0.32, 0.42)
    if lane == "domestic_highway" and touch_cd:
        return rng.uniform(0.06, 0.12)
    if lane in ("export_air", "export_sea") and touch_cd:
        return rng.uniform(0.22, 0.36)
    return rng.uniform(0.05, 0.22)


def breach_stage_for_mode(mode: str, rng: random.Random) -> str:
    if mode == "optional_event_perturbation":
        return weighted_choice(
            rng,
            {"before_breach": 0.15, "during_breach": 0.65, "after_breach": 0.2},
        )
    return weighted_choice(
        rng,
        {"before_breach": 0.45, "during_breach": 0.28, "after_breach": 0.27},
    )


def event_multiplier(
    mode: str,
    stage: str,
    lane: str,
    domestic_lane: str,
    hidden_export: str,
    rng: random.Random,
) -> float:
    if mode != "optional_event_perturbation":
        return 1.0
    if stage != "during_breach":
        return 1.0
    if lane == hidden_export:
        return rng.uniform(2.6, 3.4)
    if lane == domestic_lane:
        return rng.uniform(1.12, 1.18)
    return rng.uniform(1.05, 1.35)


def generate_paths(
    rng: random.Random,
    layer_nodes: Dict[str, List[str]],
    scenario_mode: str,
    variation_profile: Dict[str, str],
    hidden_export: str,
    secondary_distractor: str,
    mitigation_pack: str,
    domestic_lane: str,
    leakage_mult: float,
) -> List[Dict[str, Any]]:
    n_nodes = len(layer_nodes["layer_1_farm"])
    n_paths = max(160, n_nodes * 14)
    paths: List[Dict[str, Any]] = []
    for _ in range(n_paths):
        i1 = rng.randint(0, n_nodes - 1)
        chain = [
            layer_nodes["layer_1_farm"][i1],
            layer_nodes["layer_2_packing"][rng.randint(0, n_nodes - 1)],
            layer_nodes["layer_3_transport"][rng.randint(0, n_nodes - 1)],
            layer_nodes["layer_4_crossdock"][rng.randint(0, n_nodes - 1)],
            layer_nodes["layer_5_hub"][rng.randint(0, n_nodes - 1)],
            layer_nodes["layer_6_retail"][rng.randint(0, n_nodes - 1)],
        ]
        lane = pick_transport(rng, hidden_export, secondary_distractor)
        pack = rng.choice(PACKAGING_METHODS)
        if lane == hidden_export and rng.random() < 0.86:
            pack = mitigation_pack if rng.random() < 0.72 else pack
        breach_stage = breach_stage_for_mode(scenario_mode, rng)

        vol_scale = 1.0
        if lane == domestic_lane:
            vol_scale *= rng.uniform(2.4, 3.2)
        elif lane == hidden_export:
            vol_scale *= rng.uniform(0.14, 0.26)
        else:
            vol_scale *= rng.uniform(0.35, 1.1)

        if variation_profile.get("dominant_path_profile") == "ratio_5_1":
            vol_scale *= 1.06 if lane == domestic_lane else 0.94
        elif variation_profile.get("dominant_path_profile") == "ratio_3_1":
            vol_scale *= 0.94 if lane == domestic_lane else 1.05

        base_flow = rng.uniform(420.0, 9200.0) * vol_scale
        base_flow = clamp(base_flow, 12.0, 85000.0)

        rate = spoilage_rate_base(lane, hidden_export, rng) * leakage_mult
        rate *= packaging_factor(pack, lane, hidden_export, mitigation_pack, rng)
        rate *= event_multiplier(
            scenario_mode, breach_stage, lane, domestic_lane, hidden_export, rng
        )

        if scenario_mode == "bottleneck_pathway" and "crossdock_central" in chain[3]:
            base_flow *= rng.uniform(1.08, 1.22)

        spoil = max(0.5, base_flow * rate)
        spoil = clamp(spoil, 0.5, 2500.0)

        br = breach_rate_for_link(lane, chain[2], chain[3], hidden_export, rng)
        if chain[3] == "crossdock_central" and lane == hidden_export:
            br = clamp(br * rng.uniform(1.05, 1.18), 0.02, 0.45)
        elif chain[3] != "crossdock_central" and lane == hidden_export:
            br *= 0.88

        paths.append(
            {
                "chain": chain,
                "transport_lane": lane,
                "packaging_method": pack,
                "breach_event_stage": breach_stage,
                "flow_volume": base_flow,
                "spoilage_tons": spoil,
                "temperature_breach_rate": br,
            }
        )
    return paths


def aggregate_paths_to_records(paths: List[Dict[str, Any]], rng: random.Random, hidden_export: str) -> List[Dict[str, Any]]:
    EdgeKey = Tuple[str, str, str, str, str, str]
    agg: Dict[EdgeKey, Dict[str, float]] = {}
    for p in paths:
        chain = p["chain"]
        lane = str(p["transport_lane"])
        pack = str(p["packaging_method"])
        breach = str(p["breach_event_stage"])
        fv = float(p["flow_volume"])
        spoil = float(p["spoilage_tons"])
        br = float(p["temperature_breach_rate"])
        stage_edges = [
            ("layer_1_farm", chain[0], chain[1]),
            ("layer_2_packing", chain[1], chain[2]),
            ("layer_3_transport", chain[2], chain[3]),
            ("layer_4_crossdock", chain[3], chain[4]),
            ("layer_5_hub", chain[4], chain[5]),
        ]
        spoil_part = spoil / 5.0
        br_w = fv * br
        for stage_id, src, tgt in stage_edges:
            key = (src, tgt, stage_id, lane, pack, breach)
            slot = agg.setdefault(key, {"flow_volume": 0.0, "spoilage_tons": 0.0, "breach_w": 0.0})
            slot["flow_volume"] += fv
            slot["spoilage_tons"] += spoil_part
            slot["breach_w"] += br_w / 5.0

    records: List[Dict[str, Any]] = []
    for key in sorted(agg.keys(), key=lambda k: (k[2], k[3], k[0], k[1])):
        src, tgt, stage_id, lane, pack, breach = key
        slot = agg[key]
        fv = max(10.0, float(slot["flow_volume"]))
        st = max(0.5, float(slot["spoilage_tons"]))
        st = clamp(st, 0.5, 2500.0)
        tbr = float(slot["breach_w"]) / max(1e-6, fv)
        tbr = clamp(tbr + rng.uniform(-0.003, 0.003), 0.02, 0.45)
        br_local = breach_rate_for_link(lane, src, tgt, hidden_export, rng)
        tbr = clamp((tbr * 0.55 + br_local * 0.45), 0.02, 0.45)
        fv = clamp(fv * rng.uniform(0.985, 1.015), 10.0, 85000.0)
        records.append(
            {
                "link_id": "",
                "source_node": src,
                "target_node": tgt,
                "stage_id": stage_id,
                "flow_volume": round(fv, 2),
                "spoilage_tons": round(st, 2),
                "packaging_method": pack,
                "transport_lane": lane,
                "temperature_breach_rate": round(tbr, 4),
                "breach_event_stage": breach,
                "breach_stage_label": BREACH_STAGE_LABEL.get(breach, ""),
            }
        )
    return records


def finalize_link_ids(records: List[Dict[str, Any]], seed: int) -> None:
    for i, r in enumerate(records, start=1):
        r["link_id"] = f"LK-{seed}-{i:04d}"


def add_tooltip_calibration_links(records: List[Dict[str, Any]]) -> None:
    """Add ten visibly named, bounded links used by exact-value QA windows.

    The target-node names are rendered directly in the Sankey and in every edge
    tooltip.  They deliberately form two five-link groups so QA never needs to
    select links by an unshown record id or scan the full network.
    """
    specs = [
        ("hub_qa_export_01", "export_air", "padded_crate", 1500.00, 95.00),
        ("hub_qa_export_02", "export_air", "standard_box", 1700.00, 115.00),
        ("hub_qa_export_03", "export_air", "vacuum_seal", 1900.00, 126.00),
        ("hub_qa_export_04", "export_air", "refrigerated_container", 2100.00, 141.00),
        ("hub_qa_export_05", "export_air", "padded_crate", 2300.00, 156.00),
        ("hub_qa_domestic_01", "domestic_highway", "padded_crate", 4100.00, 48.00),
        ("hub_qa_domestic_02", "domestic_highway", "standard_box", 4300.00, 54.00),
        ("hub_qa_domestic_03", "domestic_highway", "vacuum_seal", 4500.00, 59.00),
        ("hub_qa_domestic_04", "domestic_highway", "refrigerated_container", 4700.00, 65.00),
        ("hub_qa_domestic_05", "domestic_highway", "padded_crate", 4900.00, 71.00),
    ]
    for target, lane, pack, flow, spoilage in specs:
        records.append(
            {
                "link_id": "",
                "source_node": "crossdock_central",
                "target_node": target,
                "stage_id": "layer_4_crossdock",
                "flow_volume": flow,
                "spoilage_tons": spoilage,
                "packaging_method": pack,
                "transport_lane": lane,
                "temperature_breach_rate": 0.3200,
                "breach_event_stage": "during_breach",
                "breach_stage_label": BREACH_STAGE_LABEL["during_breach"],
            }
        )


def enforce_guardrails(
    rng: random.Random,
    records: List[Dict[str, Any]],
    hidden_export: str,
    domestic_lane: str,
    mitigation_pack: str,
) -> None:
    for r in records:
        if r["source_node"] == "crossdock_central" or r["target_node"] == "crossdock_central":
            r["flow_volume"] = round(min(85000.0, float(r["flow_volume"]) * 2.15), 2)

    def mean_rate(lane: str) -> float:
        xs = [float(r["spoilage_tons"]) / max(1e-6, float(r["flow_volume"])) for r in records if r["transport_lane"] == lane]
        return sum(xs) / len(xs) if xs else 0.0

    target_lo, target_hi = 3.05, 4.85
    for _ in range(12):
        r_dom = mean_rate(domestic_lane)
        r_exp = mean_rate(hidden_export)
        if r_dom <= 0:
            r_dom = 1e-6
        ratio = r_exp / r_dom
        if 2.85 <= ratio <= 5.5:
            break
        if ratio < 2.85:
            scale = (target_lo * r_dom) / max(r_exp, 1e-9) * rng.uniform(1.01, 1.05)
            for r in records:
                if r["transport_lane"] == hidden_export:
                    r["spoilage_tons"] = round(clamp(float(r["spoilage_tons"]) * scale, 0.5, 2500.0), 2)
        else:
            scale = (target_hi * r_dom) / max(r_exp, 1e-9)
            scale = clamp(scale, 0.55, 0.95)
            for r in records:
                if r["transport_lane"] == hidden_export:
                    r["spoilage_tons"] = round(max(0.5, float(r["spoilage_tons"]) * scale), 2)

    std_spoil = sum(
        float(r["spoilage_tons"])
        for r in records
        if r["transport_lane"] == hidden_export and r["packaging_method"] == "standard_box"
    )
    pad_spoil = sum(
        float(r["spoilage_tons"])
        for r in records
        if r["transport_lane"] == hidden_export and r["packaging_method"] == mitigation_pack
    )
    if std_spoil > 1e-6 and pad_spoil > 1e-6 and pad_spoil / std_spoil > 0.52:
        for r in records:
            if r["transport_lane"] == hidden_export and r["packaging_method"] == mitigation_pack:
                r["spoilage_tons"] = round(float(r["spoilage_tons"]) * rng.uniform(0.38, 0.48), 2)

    for _ in range(8):
        r_dom = mean_rate(domestic_lane)
        r_exp = mean_rate(hidden_export)
        ratio = r_exp / max(r_dom, 1e-9)
        if 2.85 <= ratio <= 5.5:
            break
        if ratio < 2.85:
            scale = (3.0 * max(r_dom, 1e-9)) / max(r_exp, 1e-9)
            for r in records:
                if r["transport_lane"] == hidden_export:
                    r["spoilage_tons"] = round(clamp(float(r["spoilage_tons"]) * scale, 0.5, 2500.0), 2)

    cd_links = [r for r in records if r["source_node"] == "crossdock_central" or r["target_node"] == "crossdock_central"]

    def cd_touch(rec: Dict[str, Any]) -> bool:
        return rec["source_node"] == "crossdock_central" or rec["target_node"] == "crossdock_central"

    v_cd = sum(float(r["flow_volume"]) for r in records if cd_touch(r))
    v_non = sum(float(r["flow_volume"]) for r in records if not cd_touch(r))
    target_share = 0.685
    b_non = 0.02
    if v_cd > 1e-6:
        a_cd = target_share * b_non * max(v_non, 1e-6) / ((1.0 - target_share) * v_cd)
        a_cd = clamp(a_cd, 0.28, 0.45)
        if a_cd >= 0.445 and v_non > 1e-6:
            b_non = 0.012
            a_cd = target_share * b_non * v_non / ((1.0 - target_share) * v_cd)
            a_cd = clamp(a_cd, 0.28, 0.45)
    else:
        a_cd = 0.40
    for r in records:
        if cd_touch(r):
            r["temperature_breach_rate"] = round(float(a_cd) + rng.uniform(0.0, 0.006), 4)
        else:
            r["temperature_breach_rate"] = round(b_non, 4)
    for _ in range(36):
        total_w = sum(float(r["flow_volume"]) * float(r["temperature_breach_rate"]) for r in records)
        cd_w = sum(float(r["flow_volume"]) * float(r["temperature_breach_rate"]) for r in cd_links)
        if total_w <= 0 or not cd_links:
            break
        share = cd_w / total_w
        if share >= 0.63:
            break
        for r in records:
            if cd_touch(r):
                br = clamp(float(r["temperature_breach_rate"]) * 1.02, 0.28, 0.45)
                r["temperature_breach_rate"] = round(br, 4)
    for _ in range(96):
        total_w = sum(float(r["flow_volume"]) * float(r["temperature_breach_rate"]) for r in records)
        cd_w = sum(float(r["flow_volume"]) * float(r["temperature_breach_rate"]) for r in cd_links)
        if total_w <= 0 or not cd_links:
            break
        share = cd_w / total_w
        if share >= 0.63:
            break
        for r in records:
            if cd_touch(r):
                fv = clamp(float(r["flow_volume"]) * 1.04, 10.0, 85000.0)
                r["flow_volume"] = round(fv, 2)
                r["spoilage_tons"] = round(clamp(float(r["spoilage_tons"]) * 1.01, 0.5, 2500.0), 2)
    for r in records:
        r["temperature_breach_rate"] = round(clamp(float(r["temperature_breach_rate"]), 0.02, 0.45), 4)


def validate_records(
    records: List[Dict[str, Any]],
    hidden_export: str,
    domestic_lane: str,
) -> Tuple[bool, str]:
    if len(records) < 120:
        return False, f"too few links: {len(records)}"

    by_stage: Dict[str, List[Dict[str, Any]]] = {s: [] for s in LAYERS}
    for r in records:
        by_stage.setdefault(str(r["stage_id"]), []).append(r)

    cd_in = [r for r in records if r["target_node"] == "crossdock_central" and r["stage_id"] == "layer_3_transport"]
    cd_out = [r for r in records if r["source_node"] == "crossdock_central" and r["stage_id"] == "layer_4_crossdock"]
    if len(cd_in) < 3 or len(cd_out) < 3:
        return False, f"crossdock density: in={len(cd_in)} out={len(cd_out)}"

    def mean_rate(lane: str) -> float:
        xs = [float(r["spoilage_tons"]) / max(1e-6, float(r["flow_volume"])) for r in records if r["transport_lane"] == lane]
        return sum(xs) / len(xs) if xs else 0.0

    r_dom = mean_rate(domestic_lane)
    r_exp = mean_rate(hidden_export)
    if r_dom <= 0:
        return False, "domestic rate missing"
    ratio = r_exp / r_dom
    if ratio < 2.85 or ratio > 5.5:
        return False, f"export/domestic spoilage ratio out of band: {ratio:.3f}"

    total_w = sum(float(r["flow_volume"]) * float(r["temperature_breach_rate"]) for r in records)
    cd_w = sum(
        float(r["flow_volume"]) * float(r["temperature_breach_rate"])
        for r in records
        if r["source_node"] == "crossdock_central" or r["target_node"] == "crossdock_central"
    )
    if total_w <= 0:
        return False, "no breach weight"
    if cd_w / total_w < 0.48:
        return False, f"crossdock breach share too low: {cd_w/total_w:.3f}"

    for r in records:
        fv = float(r["flow_volume"])
        if fv < 10 or fv > 85000:
            return False, "flow_volume range"
        if float(r["spoilage_tons"]) < 0.5 or float(r["spoilage_tons"]) > 2500:
            return False, "spoilage range"
        br = float(r["temperature_breach_rate"])
        if br < 0.02 or br > 0.45:
            return False, "breach rate range"
    return True, "ok"


def generate_records(
    seed: int,
    scenario_mode: str,
    variation_profile: Dict[str, str],
    hidden_export: str,
    mitigation_pack: str,
) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    n_nodes = 14 + (seed % 5)
    layer_nodes = build_layer_nodes(rng, n_nodes)

    secondary = "regional_rail" if (seed % 6) in (1, 4) else "domestic_highway"
    domestic_lane = "domestic_highway"

    leak_key = variation_profile.get("leakage_profile", "leak_5x")
    leakage_mult = {"leak_3x": 0.78, "leak_5x": 1.0, "leak_8x": 1.28}.get(leak_key, 1.0)

    paths = generate_paths(
        rng,
        layer_nodes,
        scenario_mode,
        variation_profile,
        hidden_export,
        secondary,
        mitigation_pack,
        domestic_lane,
        leakage_mult,
    )

    merged = aggregate_paths_to_records(paths, rng, hidden_export)

    add_tooltip_calibration_links(merged)
    finalize_link_ids(merged, seed)
    enforce_guardrails(rng, merged, hidden_export, domestic_lane, mitigation_pack)

    merged.sort(
        key=lambda r: (
            str(r["stage_id"]),
            str(r["transport_lane"]),
            str(r["source_node"]),
            str(r["target_node"]),
        )
    )
    return merged


def build_story_metadata(
    records: List[Dict[str, Any]],
    scenario_mode: str,
    hidden_export: str,
    domestic_lane: str,
) -> Dict[str, Any]:
    vol_by_lane: Dict[str, float] = {lane: 0.0 for lane in TRANSPORT_LANES}
    spoil_by_lane: Dict[str, float] = {lane: 0.0 for lane in TRANSPORT_LANES}
    for r in records:
        lane = str(r.get("transport_lane") or "")
        fv = float(r.get("flow_volume") or 0.0)
        sp = float(r.get("spoilage_tons") or 0.0)
        vol_by_lane[lane] = vol_by_lane.get(lane, 0.0) + fv
        spoil_by_lane[lane] = spoil_by_lane.get(lane, 0.0) + sp

    total_vol = sum(vol_by_lane.values()) or 1.0
    total_spoil = sum(spoil_by_lane.values()) or 1.0

    def rate(lane: str) -> float:
        v = vol_by_lane.get(lane, 0.0)
        if v <= 0:
            return 0.0
        return spoil_by_lane.get(lane, 0.0) / v

    visible = max(vol_by_lane, key=lambda k: vol_by_lane[k])
    hidden = max(TRANSPORT_LANES, key=lambda k: rate(k))

    cd_breach = sum(
        float(r["flow_volume"]) * float(r["temperature_breach_rate"])
        for r in records
        if r["source_node"] == "crossdock_central" or r["target_node"] == "crossdock_central"
    )
    net_breach = sum(float(r["flow_volume"]) * float(r["temperature_breach_rate"]) for r in records) or 1.0

    return {
        "visible_volume_leader_lane": visible,
        "hidden_spoilage_rate_leader_lane": hidden,
        "hidden_export_lane": hidden_export,
        "domestic_spoilage_rate": round(rate(domestic_lane), 6),
        "export_spoilage_rate": round(rate(hidden_export), 6),
        "export_volume_share": round(vol_by_lane.get(hidden_export, 0.0) / total_vol, 4),
        "export_spoilage_share": round(spoil_by_lane.get(hidden_export, 0.0) / total_spoil, 4),
        "crossdock_breach_concentration": round(cd_breach / net_breach, 4),
        "scenario_note": scenario_mode,
    }


def build_instance(
    package: Dict[str, Any],
    seed: int,
    seed_id: str,
    instance_index: int,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    scenario_mode = choose_scenario_mode(package, rng)
    variation_profile = choose_variation_profile(package, rng)

    hidden_export = "export_sea" if (seed % 10) in (2, 5, 7, 9) else "export_air"
    mitigation = "vacuum_seal" if (seed % 11) in (3, 8) else "padded_crate"

    attempts = 0
    records: List[Dict[str, Any]] = []
    last_err = ""
    while attempts < 22:
        sub_seed = seed + attempts * 104729
        attempts += 1
        try:
            records = generate_records(sub_seed, scenario_mode, variation_profile, hidden_export, mitigation)
            ok, msg = validate_records(records, hidden_export, "domestic_highway")
            if ok:
                break
            last_err = msg
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
    if not records:
        raise RuntimeError(f"generation failed: {last_err}")

    ok, msg = validate_records(records, hidden_export, "domestic_highway")
    if not ok:
        raise RuntimeError(f"validation failed: {msg}")

    title = (
        package.get("theme", {}).get("title")
        or package.get("theme_spec", {}).get("theme_id")
        or THEME_ID
    )
    interactions = package.get("theme", {}).get("interaction_justification", [])
    story = build_story_metadata(records, scenario_mode, hidden_export, "domestic_highway")
    story["interaction_justification"] = interactions
    story["mitigation_packaging"] = mitigation

    mechanisms = [str(m.get("mechanism_name")) for m in package.get("theme_spec", {}).get("generation_mechanisms", []) if isinstance(m, dict)]
    applied_events: List[str] = []
    if scenario_mode == "optional_event_perturbation":
        applied_events.append("temperature_breach_event")
    if scenario_mode in ("bottleneck_pathway", "optional_event_perturbation"):
        applied_events.append("node_blockage")

    return {
        "instance_id": f"{THEME_ID}_i{instance_index:03d}",
        "theme_id": THEME_ID,
        "title": str(title),
        "chart_type": CHART_TYPE,
        "chart_slug": CHART_SLUG,
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": int(seed),
        "variation_profile": variation_profile,
        "applied_mechanisms": mechanisms[:6]
        or [
            "dominant_pathway",
            "hidden_leakage_branch",
            "bottleneck_node",
            "route_specific_conversion_gap",
            "minority_high_impact_path",
        ],
        "applied_events": applied_events,
        "field_roles": {
            "source": "source_node",
            "target": "target_node",
            "value": "flow_volume",
            "stage": "stage_id",
            "lane": "transport_lane",
            "packaging": "packaging_method",
            "breach": "breach_event_stage",
        },
        "story_metadata": story,
        "payload": {
            "kind": "tabular",
            "records": records,
            "series_configuration": {
                "source_field": "source_node",
                "target_field": "target_node",
                "value_field": "flow_volume",
            },
        },
        "chart_config": {
            "metric_fields": ["flow_volume", "spoilage_tons", "temperature_breach_rate"],
            "default_metric": "flow_volume",
            "supports_vertical_brush": True,
            "stage_axis_layers": [1, 2, 3, 4, 5, 6],
            "filter_fields": {
                "lane": "transport_lane",
                "packaging": "packaging_method",
            },
            "animation": False,
        },
    }


def ensure_writable(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists (use --overwrite): {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sankey_02 data json files.")
    parser.add_argument("--package", default=str(_THEME_DIR / DEFAULT_PACKAGE), help="path to zzz_sankey_02_package_re.json")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT_DIR), help="output directory or single json file")
    parser.add_argument("--seed", type=int, default=101, help="single generation seed")
    parser.add_argument("--count", type=int, default=1, help="number of files to generate (non-seed-plan)")
    parser.add_argument("--instance-index", type=int, default=1, help="starting instance index")
    parser.add_argument("--overwrite", action="store_true", help="overwrite existing files")
    parser.add_argument("--seed-plan", action="store_true", help="generate all seeds from package seed_protocol")
    args = parser.parse_args()

    package_path = _theme_path(args.package)
    package = load_json(package_path)
    output_path = _theme_path(args.output)

    jobs: List[Tuple[int, str, Path, int]] = []
    if args.seed_plan:
        seeds = parse_seed_plan(package)
        out_dir = output_path if output_path.suffix.lower() != ".json" else output_path.parent
        for i, seed in enumerate(seeds, start=1):
            seed_id = f"seed{i:02d}"
            out_file = out_dir / f"{THEME_ID}_{seed_id}.json"
            jobs.append((seed, seed_id, out_file, args.instance_index + i - 1))
    else:
        if output_path.suffix.lower() == ".json":
            jobs.append((args.seed, "seed01", output_path, args.instance_index))
        else:
            for i in range(args.count):
                seed = args.seed + i
                seed_id = f"seed{args.instance_index + i:02d}"
                out_file = output_path / f"{THEME_ID}_{seed_id}.json"
                jobs.append((seed, seed_id, out_file, args.instance_index + i))

    written = 0
    for seed, seed_id, out_file, idx in jobs:
        ensure_writable(out_file, args.overwrite)
        payload = build_instance(package, seed, seed_id, idx)
        save_json(out_file, payload)
        written += 1
        print(f"[ok] {out_file}")

    print(json.dumps({"written": written, "seed_plan": bool(args.seed_plan)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
