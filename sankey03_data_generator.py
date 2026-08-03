#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_ID = "sankey_03"
CHART_TYPE = "sankey"
CHART_SLUG = "sankey_03"

_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_PACKAGE = "zzz_sankey_03_package_re.json"
DEFAULT_OUTPUT_DIR = _THEME_DIR / "outputs" / "data_json"


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()

SOURCES = [
    "campus_fair",
    "employer_sponsored",
    "online_referral",
    "community_partner",
    "walk_in",
]

STAGES = [
    "recruitment",
    "prep_module",
    "specialization_lab",
    "apprenticeship_hub",
    "placement",
    "certification",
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
    if isinstance(axes, list):
        for axis in axes:
            if isinstance(axis, dict):
                axis_name = str(axis.get("axis") or "").strip()
                values = axis.get("values") or []
                if axis_name and isinstance(values, list) and values:
                    profile[axis_name] = str(rng.choice(values))
            elif isinstance(axis, str) and axis.strip():
                profile[axis.strip()] = rng.choice(["low", "mid", "high"])
    return profile


def path_efficiency_for_source(rng: random.Random, src: str) -> float:
    if src == "campus_fair":
        return round(rng.uniform(0.6601, 0.85), 4)
    if src == "employer_sponsored":
        return round(rng.uniform(0.1501, 0.3499), 4)
    return round(rng.uniform(0.35, 0.85), 4)


def stage_code_for_target_layer(layer: int) -> str:
    return STAGES[layer - 1] if 1 <= layer <= 6 else "recruitment"


def event_labels_for_mode(scenario_mode: str, rng: random.Random) -> Tuple[str, str]:
    if scenario_mode != "optional_event_perturbation":
        return "", ""
    e1 = rng.choice(["before_event_1", "in_event_1", "after_event_1"])
    e2 = rng.choice(["before_event_2", "in_event_2", "after_event_2"])
    return e1, e2


def allocate_counts(n_nodes: int, n_groups: int, rng: random.Random) -> List[int]:
    base = n_nodes // n_groups
    rem = n_nodes % n_groups
    out = [base + (1 if i < rem else 0) for i in range(n_groups)]
    rng.shuffle(out)
    return out


def generate_records(seed: int, scenario_mode: str, variation_profile: Dict[str, str]) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    e1_lab, e2_lab = event_labels_for_mode(scenario_mode, rng)

    n_per_layer = [rng.randint(14, 18) for _ in range(6)]
    if sum(n_per_layer) < 86 or sum(n_per_layer) > 102:
        n_per_layer = [16] * 6

    layer_nodes: List[List[str]] = []
    for li in range(6):
        layer_nodes.append([f"ND{li + 1}-{i + 1:02d}-{seed % 10000:04d}" for i in range(n_per_layer[li])])

    l1_counts = allocate_counts(len(layer_nodes[0]), len(SOURCES), rng)
    l1_owner: Dict[str, str] = {}
    idx = 0
    for si, src in enumerate(SOURCES):
        for _ in range(l1_counts[si]):
            l1_owner[layer_nodes[0][idx]] = src
            idx += 1

    records: List[Dict[str, Any]] = []
    link_idx = 1

    def emit_link(
        src_n: str,
        tgt_n: str,
        vol: float,
        rsrc: str,
        src_layer: int,
        tgt_layer: int,
    ) -> None:
        nonlocal link_idx
        vol = float(round(clamp(vol, 50.0, 12000.0), 2))
        pe = path_efficiency_for_source(rng, rsrc)
        rec = {
            "link_id": f"LK-{seed}-{link_idx:04d}",
            "source_node": src_n,
            "target_node": tgt_n,
            "stage_code": stage_code_for_target_layer(tgt_layer),
            "flow_volume": vol,
            "recruitment_source": rsrc,
            "path_efficiency": pe,
            "node_layer": tgt_layer,
            "stage_id": str(tgt_layer),
            "event_1_stage_label": e1_lab,
            "event_2_stage_label": e2_lab,
        }
        records.append(rec)
        link_idx += 1

    def split_to_next(
        prev_nodes: List[str],
        next_nodes: List[str],
        prev_layer: int,
        next_layer: int,
        vol_prev: Dict[str, float],
        owner_fn,
    ) -> Dict[str, float]:
        vol_next = {n: 0.0 for n in next_nodes}
        for pn in prev_nodes:
            rsrc = owner_fn(pn)
            v = max(0.0, vol_prev.get(pn, 0.0))
            if v < 1.0:
                continue
            k_tgt = min(2 + (1 if rng.random() < 0.35 else 0), len(next_nodes))
            targets = rng.sample(next_nodes, k=k_tgt)
            weights = [rng.uniform(0.2, 1.0) for _ in targets]
            s = sum(weights)
            for t, w in zip(targets, weights):
                share = v * (w / s)
                emit_link(pn, t, share, rsrc, prev_layer, next_layer)
                vol_next[t] += share
        return vol_next

    vol_l1: Dict[str, float] = {}
    base_entrant = {s: rng.uniform(1800.0, 9200.0) for s in SOURCES}
    if scenario_mode == "bottleneck_pathway":
        base_entrant["employer_sponsored"] *= rng.uniform(1.15, 1.45)
    if scenario_mode == "minority_high_impact_route":
        base_entrant["online_referral"] *= rng.uniform(1.05, 1.25)
    if scenario_mode == "hidden_leakage":
        base_entrant["employer_sponsored"] *= rng.uniform(1.1, 1.35)

    total_b = sum(base_entrant.values())
    for n in layer_nodes[0]:
        s = l1_owner[n]
        share = base_entrant[s] / total_b
        vol_l1[n] = max(50.0, share * rng.uniform(0.85, 1.15) * 60000.0 / max(1, len(layer_nodes[0])))

    def owner_l1(n: str) -> str:
        return l1_owner[n]

    vol_l2 = split_to_next(layer_nodes[0], layer_nodes[1], 1, 2, vol_l1, owner_l1)
    owner_l2: Dict[str, str] = {}
    for t in layer_nodes[1]:
        best = None
        best_v = -1.0
        for r in records:
            if r["target_node"] == t:
                if float(r["flow_volume"]) > best_v:
                    best_v = float(r["flow_volume"])
                    best = str(r["recruitment_source"])
        owner_l2[t] = best or rng.choice(SOURCES)

    vol_l3 = split_to_next(
        layer_nodes[1],
        layer_nodes[2],
        2,
        3,
        vol_l2,
        lambda n: owner_l2.get(n, "walk_in"),
    )
    owner_l3: Dict[str, str] = {}
    for t in layer_nodes[2]:
        best = None
        best_v = -1.0
        for r in records:
            if r["target_node"] == t:
                if float(r["flow_volume"]) > best_v:
                    best_v = float(r["flow_volume"])
                    best = str(r["recruitment_source"])
        owner_l3[t] = best or rng.choice(SOURCES)

    hub_nodes = layer_nodes[3]
    vol_hub = split_to_next(
        layer_nodes[2],
        hub_nodes,
        3,
        4,
        vol_l3,
        lambda n: owner_l3.get(n, "walk_in"),
    )
    owner_l4: Dict[str, str] = {}
    for h in hub_nodes:
        mix: Dict[str, float] = {}
        for r in records:
            if r["target_node"] == h:
                k = str(r["recruitment_source"])
                mix[k] = mix.get(k, 0.0) + float(r["flow_volume"])
        owner_l4[h] = max(mix, key=lambda k: mix[k]) if mix else "employer_sponsored"

    if scenario_mode in ("bottleneck_pathway", "baseline_flow_structure", "hidden_leakage"):
        for r in records:
            if r["target_node"] in hub_nodes and int(r.get("node_layer") or 0) == 4:
                r["flow_volume"] = float(
                    round(clamp(float(r["flow_volume"]) * rng.uniform(2.0, 3.0), 50.0, 12000.0), 2)
                )
        vol_hub = {h: 0.0 for h in hub_nodes}
        for r in records:
            if r["target_node"] in vol_hub:
                vol_hub[r["target_node"]] += float(r["flow_volume"])

    for h in hub_nodes:
        targets = rng.sample(layer_nodes[4], k=min(3, len(layer_nodes[4])))
        v = max(50.0, vol_hub.get(h, 0.0))
        rsrc = owner_l4.get(h, "employer_sponsored")
        weights = [rng.uniform(0.25, 1.0) for _ in targets]
        sw = sum(weights)
        for t, w in zip(targets, weights):
            vv = v * (w / sw)
            if scenario_mode == "optional_event_perturbation" and rsrc == "employer_sponsored":
                vv *= rng.uniform(0.55, 0.75)
            emit_link(h, t, vv, rsrc, 4, 5)

    owner_l5: Dict[str, str] = {}
    for t in layer_nodes[4]:
        acc_s: Dict[str, float] = {}
        for r in records:
            if r["target_node"] == t:
                k = str(r["recruitment_source"])
                acc_s[k] = acc_s.get(k, 0.0) + float(r["flow_volume"])
        owner_l5[t] = max(acc_s, key=lambda k: acc_s[k]) if acc_s else rng.choice(SOURCES)

    vol_l5 = {n: 0.0 for n in layer_nodes[4]}
    for r in records:
        if r["target_node"] in vol_l5:
            vol_l5[r["target_node"]] += float(r["flow_volume"])

    exit_node = f"EXIT-PLACEMENT-{seed % 10000:04d}"
    for pl in layer_nodes[4]:
        rsrc = owner_l5.get(pl, "employer_sponsored")
        v = max(50.0, vol_l5.get(pl, 0.0))
        cert_targets = rng.sample(layer_nodes[5], k=min(2, len(layer_nodes[5])))
        if scenario_mode == "hidden_leakage" and rsrc == "employer_sponsored":
            leak = v * rng.uniform(0.08, 0.18)
            emit_link(pl, exit_node, leak, rsrc, 5, 5)
            v = max(50.0, v - leak)
        for ct in cert_targets:
            vv = v / len(cert_targets)
            if scenario_mode == "optional_event_perturbation" and rsrc == "employer_sponsored" and ct == cert_targets[-1]:
                vv *= rng.uniform(0.40, 0.60)
            if rsrc == "campus_fair":
                vv *= rng.uniform(1.05, 1.35)
            emit_link(pl, ct, vv, rsrc, 5, 6)

    owner_l6: Dict[str, str] = {}
    for t in layer_nodes[5]:
        mix: Dict[str, float] = {}
        for r in records:
            if r["target_node"] == t:
                k = str(r["recruitment_source"])
                mix[k] = mix.get(k, 0.0) + float(r["flow_volume"])
        owner_l6[t] = max(mix, key=lambda k: mix[k]) if mix else rng.choice(SOURCES)

    if scenario_mode == "optional_event_perturbation":
        for r in records:
            if r["stage_code"] == "certification" and r["recruitment_source"] == "employer_sponsored":
                r["path_efficiency"] = round(float(r["path_efficiency"]) * rng.uniform(0.55, 0.75), 4)
                r["path_efficiency"] = clamp(float(r["path_efficiency"]), 0.1501, 0.3499)
            if r["stage_code"] == "certification" and r["recruitment_source"] == "campus_fair":
                r["path_efficiency"] = round(float(r["path_efficiency"]) * rng.uniform(0.90, 0.98), 4)
                r["path_efficiency"] = clamp(float(r["path_efficiency"]), 0.6601, 0.92)

    # q18 must be answerable from tooltips in every seed.  Ownership propagation
    # can otherwise leave employer_sponsored with no certification links at all.
    # Add direct placement-to-certification links until this named series has an
    # eight-point minimum, without introducing new nodes or changing the schema.
    employer_cert_count = sum(
        1
        for r in records
        if r.get("stage_code") == "certification"
        and r.get("recruitment_source") == "employer_sponsored"
    )
    for i in range(max(0, 8 - employer_cert_count)):
        emit_link(
            layer_nodes[4][i % len(layer_nodes[4])],
            layer_nodes[5][i % len(layer_nodes[5])],
            rng.uniform(120.0, 650.0),
            "employer_sponsored",
            5,
            6,
        )

    out = [r for r in records if float(r.get("flow_volume", 0)) >= 50.0]
    out.sort(
        key=lambda r: (
            str(r.get("recruitment_source") or ""),
            int(r.get("node_layer") or 0),
            str(r.get("source_node") or ""),
            str(r.get("target_node") or ""),
        )
    )
    if len(out) < 150:
        raise RuntimeError("generated links < 150; adjust generation settings")
    return out


def validate_records(records: List[Dict[str, Any]]) -> Tuple[bool, str]:
    for r in records:
        src = str(r.get("recruitment_source") or "")
        pe = float(r.get("path_efficiency") or 0.0)
        fv = float(r.get("flow_volume") or 0.0)
        if fv < 50 or fv > 12000:
            return False, "flow_volume range"
        if src == "campus_fair" and pe <= 0.65:
            return False, "campus_fair path_efficiency"
        if src == "employer_sponsored" and pe >= 0.35:
            return False, "employer_sponsored path_efficiency"
        if int(r.get("node_layer") or 0) < 1 or int(r.get("node_layer") or 0) > 6:
            return False, "node_layer"
    nodes: set[str] = set()
    for r in records:
        nodes.add(str(r.get("source_node") or ""))
        nodes.add(str(r.get("target_node") or ""))
    nodes.discard("")
    if len(nodes) < 86 or len(nodes) > 110:
        return False, f"node count {len(nodes)}"
    return True, "ok"


def build_story_metadata(records: List[Dict[str, Any]], scenario_mode: str) -> Dict[str, Any]:
    by_source_l1: Dict[str, float] = {s: 0.0 for s in SOURCES}
    by_source_cert_eff: Dict[str, List[float]] = {s: [] for s in SOURCES}
    hub_in: Dict[str, float] = {}
    for r in records:
        src = str(r.get("recruitment_source") or "")
        if str(r.get("stage_code") or "") == "prep_module":
            by_source_l1[src] = by_source_l1.get(src, 0.0) + float(r.get("flow_volume") or 0.0)
        if str(r.get("stage_code") or "") == "certification":
            by_source_cert_eff.setdefault(src, []).append(float(r.get("path_efficiency") or 0.0))
        if str(r.get("stage_code") or "") == "apprenticeship_hub":
            tn = str(r.get("target_node") or "")
            hub_in[tn] = hub_in.get(tn, 0.0) + float(r.get("flow_volume") or 0.0)

    def mean(xs: List[float]) -> float:
        return sum(xs) / len(xs) if xs else 0.0

    mean_eff = {s: mean(v) for s, v in by_source_cert_eff.items()}
    visible = max(SOURCES, key=lambda s: by_source_l1.get(s, 0.0))
    hidden = max(SOURCES, key=lambda s: mean_eff.get(s, 0.0))
    bottleneck_node = max(hub_in, key=lambda k: hub_in[k]) if hub_in else ""

    return {
        "visible_leader_source": visible,
        "hidden_winner_efficiency_source": hidden,
        "employer_layer1_volume": round(by_source_l1.get("employer_sponsored", 0.0), 2),
        "campus_layer1_volume": round(by_source_l1.get("campus_fair", 0.0), 2),
        "campus_mean_cert_efficiency": round(mean_eff.get("campus_fair", 0.0), 4),
        "employer_mean_cert_efficiency": round(mean_eff.get("employer_sponsored", 0.0), 4),
        "hub_bottleneck_node": bottleneck_node,
        "scenario_note": scenario_mode,
    }


def applied_mechanisms_for_mode(mode: str) -> List[str]:
    if mode == "baseline_flow_structure":
        return ["dominant_pathway", "bottleneck_node"]
    if mode == "bottleneck_pathway":
        return ["bottleneck_node", "dominant_pathway"]
    if mode == "hidden_leakage":
        return ["hidden_leakage_branch", "bottleneck_node", "dominant_pathway"]
    if mode == "minority_high_impact_route":
        return ["dominant_pathway", "hidden_leakage_branch"]
    if mode == "optional_event_perturbation":
        return ["event_localized_transition_shift", "hidden_leakage_branch", "dominant_pathway"]
    return ["dominant_pathway"]


def applied_events_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["certification_stage_disruption", "hub_capacity_event"]
    return []


def generate_with_retries(
    package: Dict[str, Any],
    seed: int,
    scenario_mode: str,
    variation_profile: Dict[str, str],
    max_trials: int = 16,
) -> List[Dict[str, Any]]:
    for t in range(max_trials):
        eff_seed = seed + t * 9973
        try:
            rec = generate_records(eff_seed, scenario_mode, variation_profile)
            ok, _msg = validate_records(rec)
            if ok:
                return rec
        except RuntimeError:
            continue
    rec = generate_records(seed + 13331, scenario_mode, variation_profile)
    ok, msg = validate_records(rec)
    if not ok:
        raise RuntimeError(f"validation failed after retries: {msg}")
    return rec


def build_instance(
    package: Dict[str, Any],
    seed: int,
    seed_id: str,
    instance_index: int,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    scenario_mode = choose_scenario_mode(package, rng)
    variation_profile = choose_variation_profile(package, rng)
    records = generate_with_retries(package, seed, scenario_mode, variation_profile)
    title = (
        package.get("theme", {}).get("title")
        or package.get("theme_spec", {}).get("theme_id")
        or THEME_ID
    )
    interactions = package.get("theme", {}).get("interaction_justification", [])
    story = build_story_metadata(records, scenario_mode)
    story["interaction_justification"] = interactions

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
        "applied_mechanisms": applied_mechanisms_for_mode(scenario_mode),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "source": "source_node",
            "target": "target_node",
            "value": "flow_volume",
            "stage": "stage_id",
            "group": "recruitment_source",
            "channel": "recruitment_source",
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
            "metric_fields": ["flow_volume", "path_efficiency"],
            "default_metric": "flow_volume",
            "supports_vertical_brush": False,
            "x_zoom_stage_range": [1, 6],
            "animation": False,
        },
    }


def ensure_writable(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists (use --overwrite): {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sankey_03 data json files.")
    parser.add_argument("--package", default=str(_THEME_DIR / DEFAULT_PACKAGE), help="path to zzz_sankey_03_package_re.json")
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
