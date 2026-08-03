#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_ID = "sankey_04"
CHART_TYPE = "sankey"
CHART_SLUG = "sankey_04"

_THEME_DIR = Path(__file__).resolve().parent
DEFAULT_PACKAGE = "zzz_sankey_04_package_re.json"
DEFAULT_OUTPUT_DIR = _THEME_DIR / "outputs" / "data_json"


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()

BANDS = ["premium_tier", "borderline", "standard_tier", "reject_grade"]
CHANNELS = ["premium_outlet", "discount_channel", "bulk_liquidator", "certified_reseller", "export_market"]

STAGE_KEYS = [
    "stage_1_intake",
    "stage_2_diagnostic",
    "stage_3_repair",
    "stage_4_quality",
    "stage_5_resale",
    "stage_6_warranty",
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


def choose_scenario_mode(package: Dict[str, Any], rng: random.Random, seed: int) -> str:
    proto = package.get("generator_enhancement_contract", {}).get("seed_protocol", {})
    rule = str(proto.get("effective_seed_rule") or "")
    modes = package.get("theme_spec", {}).get("sampling_policy", {}).get("scenario_modes") or []
    if isinstance(modes, list) and modes and "modulo" in rule.lower():
        return str(modes[int(seed) % len(modes)])
    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    priors = policy.get("mode_priors")
    if isinstance(priors, dict) and priors:
        safe_priors = {str(k): float(v) for k, v in priors.items()}
        return weighted_choice(rng, safe_priors)
    if isinstance(modes, list) and modes:
        return str(rng.choice(modes))
    return "baseline_flow_structure"


def choose_variation_profile(package: Dict[str, Any], rng: random.Random) -> Dict[str, str]:
    axes = package.get("generator_enhancement_contract", {}).get("variation_axes", [])
    profile: Dict[str, str] = {}
    if isinstance(axes, list):
        for axis in axes:
            if isinstance(axis, str) and axis.strip():
                profile[axis.strip()] = str(rng.choice(["low", "mid", "high"]))
    return profile


def stage_id_for_target_layer(tgt_layer: int) -> str:
    return STAGE_KEYS[tgt_layer - 1] if 1 <= tgt_layer <= 6 else STAGE_KEYS[0]


def stage_layer_from_record(r: Dict[str, Any]) -> int:
    s = str(r.get("stage_id") or "")
    parts = s.split("_")
    if len(parts) >= 2 and parts[1].isdigit():
        return int(parts[1])
    return 0


def allocate_counts(n_nodes: int, n_groups: int, rng: random.Random) -> List[int]:
    base = n_nodes // n_groups
    rem = n_nodes % n_groups
    out = [base + (1 if i < rem else 0) for i in range(n_groups)]
    rng.shuffle(out)
    return out


def event_labels_for_mode(scenario_mode: str, rng: random.Random) -> Tuple[str, str]:
    if scenario_mode != "optional_event_perturbation":
        return "", ""
    e1 = rng.choice(["before_threshold", "at_threshold", "after_threshold"])
    e2 = rng.choice(["pre_event", "during_event", "post_event"])
    return e1, e2


def generate_records(seed: int, scenario_mode: str, variation_profile: Dict[str, str]) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    d_lab, e_lab = event_labels_for_mode(scenario_mode, rng)

    n_per_layer = [rng.randint(14, 18) for _ in range(6)]
    if sum(n_per_layer) < 86 or sum(n_per_layer) > 102:
        n_per_layer = [16] * 6

    layer_nodes: List[List[str]] = []
    for li in range(6):
        layer_nodes.append([f"ND{li + 1}-{i + 1:02d}-{seed % 10000:04d}" for i in range(n_per_layer[li])])

    l3_split = max(2, n_per_layer[2] // 2)
    premium_l3 = layer_nodes[2][:l3_split]
    cosmetic_l3 = layer_nodes[2][l3_split:]

    n0 = len(layer_nodes[0])
    n_border = max(3, min(int(round(n0 * 0.205)), max(2, n0 // 5)))
    rem = n0 - n_border
    n_prem = max(2, int(rem * 0.42))
    n_std = max(2, int(rem * 0.38))
    n_rej = rem - n_prem - n_std
    if n_rej < 1:
        n_rej = 1
        n_std = max(2, n_std - 1)
    counts_map = {
        "premium_tier": n_prem,
        "borderline": n_border,
        "standard_tier": n_std,
        "reject_grade": n_rej,
    }
    seq: List[str] = []
    for b, c in counts_map.items():
        seq.extend([b] * c)
    while len(seq) < n0:
        seq.append("standard_tier")
    while len(seq) > n0:
        seq.pop()
    rng.shuffle(seq)
    l1_band = {layer_nodes[0][i]: seq[i] for i in range(n0)}

    ch_alloc = allocate_counts(n_per_layer[4], len(CHANNELS), rng)
    l5_channel: Dict[str, str] = {}
    ci = 0
    for chi, ch in enumerate(CHANNELS):
        for _ in range(ch_alloc[chi]):
            l5_channel[layer_nodes[4][ci]] = ch
            ci += 1

    records: List[Dict[str, Any]] = []
    link_idx = 1

    def emit_link(
        src_n: str,
        tgt_n: str,
        vol: float,
        band: str,
        rch: str,
        tgt_layer: int,
        passed_cosmetic: bool,
        wc_mult: float = 1.0,
    ) -> None:
        nonlocal link_idx
        vol = float(round(clamp(vol, 15.0, 92000.0), 2))
        if rch == "" and tgt_layer >= 5:
            rch = l5_channel.get(tgt_n, rng.choice(CHANNELS))
        wc_base = vol * 0.00008
        if rch == "premium_outlet":
            wc_base = vol * 0.0001
        elif rch == "discount_channel":
            wc_base = vol * 0.00085
        elif rch in ("bulk_liquidator", "export_market"):
            wc_base = vol * 0.00032
        else:
            wc_base = vol * 0.00022
        if tgt_layer >= 5 and rch == "discount_channel":
            wc_base *= rng.uniform(4.2, 6.5)
        if band == "borderline" and passed_cosmetic and tgt_layer >= 5:
            wc_base *= rng.uniform(1.55, 2.25)
        wc = float(round(clamp(wc_base * wc_mult, 0.0, 4800.0), 2))
        eff = float(round(clamp(0.9 - 0.48 * (wc / max(vol, 1.0)), 0.12, 0.94), 4))
        records.append(
            {
                "link_id": f"LK-{seed}-{link_idx:04d}",
                "source_node": src_n,
                "target_node": tgt_n,
                "stage_id": stage_id_for_target_layer(tgt_layer),
                "flow_value": vol,
                "diagnostic_score_band": band,
                "warranty_claims": wc,
                "resale_channel": rch if tgt_layer >= 5 else "",
            "efficiency_metric": eff,
            "diagnostic_stage_label": d_lab,
                "event_stage_label": e_lab,
                "_passed_cosmetic": passed_cosmetic,
            }
        )
        link_idx += 1

    def split_volume(
        prev_nodes: List[str],
        next_nodes: List[str],
        vol_prev: Dict[str, float],
        split_fn,
    ) -> Dict[str, float]:
        vol_next = {n: 0.0 for n in next_nodes}
        for pn in prev_nodes:
            v = max(0.0, vol_prev.get(pn, 0.0))
            if v < 15.0:
                continue
            k_tgt = min(2 + (1 if rng.random() < 0.35 else 0), len(next_nodes))
            targets = rng.sample(next_nodes, k=min(k_tgt, len(next_nodes)))
            weights = [rng.uniform(0.2, 1.0) for _ in targets]
            sw = sum(weights)
            for t, w in zip(targets, weights):
                share = v * (w / sw)
                split_fn(pn, t, share)
                vol_next[t] += share
        return vol_next

    base_entrant = {b: rng.uniform(1200.0, 9800.0) for b in BANDS}
    if scenario_mode == "bottleneck_pathway":
        base_entrant["borderline"] *= rng.uniform(1.05, 1.2)
    if scenario_mode == "hidden_leakage":
        base_entrant["premium_tier"] *= rng.uniform(1.05, 1.15)
    if scenario_mode == "minority_high_impact_route":
        base_entrant["borderline"] *= rng.uniform(1.08, 1.18)
    if scenario_mode == "segmented_flow_conflict":
        base_entrant["standard_tier"] *= rng.uniform(1.1, 1.25)

    total_b = sum(base_entrant.values())
    vol_l1: Dict[str, float] = {}
    for n in layer_nodes[0]:
        b = l1_band[n]
        share = base_entrant[b] / total_b
        vol_l1[n] = max(15.0, share * rng.uniform(0.88, 1.12) * 72000.0 / max(1, len(layer_nodes[0])))

    def route_l2_to_l3(pn: str, t: str, share: float) -> None:
        band = owner_band.get(pn, "standard_tier")
        pc = t in cosmetic_l3
        emit_link(pn, t, share, band, "", 3, pc)

    owner_band: Dict[str, str] = {}

    def l1_to_l2(pn: str, t: str, share: float) -> None:
        b = l1_band[pn]
        emit_link(pn, t, share, b, "", 2, False)

    vol_l2 = split_volume(layer_nodes[0], layer_nodes[1], vol_l1, l1_to_l2)

    for t in layer_nodes[1]:
        mix: Dict[str, float] = {b: 0.0 for b in BANDS}
        for r in records:
            if r["target_node"] == t:
                mix[str(r["diagnostic_score_band"] or "")] = mix.get(str(r["diagnostic_score_band"] or ""), 0.0) + float(
                    r["flow_value"]
                )
        owner_band[t] = max(mix, key=lambda k: mix[k]) if any(mix.values()) else rng.choice(BANDS)

    for pn in layer_nodes[1]:
        v = max(0.0, vol_l2.get(pn, 0.0))
        if v < 15.0:
            continue
        band = owner_band[pn]
        if band == "borderline":
            c_share = rng.uniform(0.82, 0.92)
        elif band == "premium_tier":
            c_share = rng.uniform(0.06, 0.14)
        elif band == "standard_tier":
            c_share = rng.uniform(0.08, 0.13)
        else:
            c_share = rng.uniform(0.30, 0.40)
        v_cos = v * c_share
        v_prm = v - v_cos
        cos_targets = rng.sample(cosmetic_l3, k=min(2, len(cosmetic_l3)))
        prm_targets = rng.sample(premium_l3, k=min(2, len(premium_l3)))
        cw = [rng.uniform(0.3, 1.0) for _ in cos_targets]
        swc = sum(cw)
        for t, w in zip(cos_targets, cw):
            emit_link(pn, t, v_cos * (w / swc), band, "", 3, True)
        pw = [rng.uniform(0.3, 1.0) for _ in prm_targets]
        swp = sum(pw)
        for t, w in zip(prm_targets, pw):
            emit_link(pn, t, v_prm * (w / swp), band, "", 3, False)

    vol_l3 = {n: 0.0 for n in layer_nodes[2]}
    for r in records:
        if stage_layer_from_record(r) == 3:
            t = str(r["target_node"])
            vol_l3[t] = vol_l3.get(t, 0.0) + float(r["flow_value"])

    owner_l3: Dict[str, str] = {}
    for t in layer_nodes[2]:
        mix = {b: 0.0 for b in BANDS}
        for r in records:
            if r["target_node"] == t:
                b = str(r["diagnostic_score_band"] or "")
                mix[b] = mix.get(b, 0.0) + float(r["flow_value"])
        owner_l3[t] = max(mix, key=lambda k: mix[k]) if any(mix.values()) else "standard_tier"

    if scenario_mode in ("bottleneck_pathway", "baseline_flow_structure", "hidden_leakage"):
        for r in records:
            if r["target_node"] in cosmetic_l3 and stage_layer_from_record(r) == 3:
                r["flow_value"] = float(
                    round(clamp(float(r["flow_value"]) * rng.uniform(2.2, 3.2), 15.0, 92000.0), 2)
                )
        vol_l3 = {n: 0.0 for n in layer_nodes[2]}
        for r in records:
            if stage_layer_from_record(r) == 3:
                t = str(r["target_node"])
                vol_l3[t] = vol_l3.get(t, 0.0) + float(r["flow_value"])

    def l3_to_l4(pn: str, t: str, share: float) -> None:
        band = owner_l3[pn]
        pc = pn in cosmetic_l3
        emit_link(pn, t, share, band, "", 4, pc)

    vol_l4 = split_volume(layer_nodes[2], layer_nodes[3], vol_l3, l3_to_l4)

    owner_l4: Dict[str, str] = {}
    for t in layer_nodes[3]:
        mix = {b: 0.0 for b in BANDS}
        for r in records:
            if r["target_node"] == t:
                b = str(r["diagnostic_score_band"] or "")
                mix[b] = mix.get(b, 0.0) + float(r["flow_value"])
        owner_l4[t] = max(mix, key=lambda k: mix[k]) if any(mix.values()) else "standard_tier"

    def pick_l5_target(band: str, src_l3: str) -> str:
        border_path = band == "borderline" and src_l3 in cosmetic_l3
        disc_nodes = [n for n in layer_nodes[4] if l5_channel[n] == "discount_channel"]
        prem_nodes = [n for n in layer_nodes[4] if l5_channel[n] == "premium_outlet"]
        if border_path and disc_nodes:
            return rng.choice(disc_nodes)
        if band == "premium_tier" and prem_nodes:
            return rng.choice(prem_nodes)
        return rng.choice(layer_nodes[4])

    for qn in layer_nodes[3]:
        v = max(0.0, vol_l4.get(qn, 0.0))
        if v < 15.0:
            continue
        k_tgt = min(3, len(layer_nodes[4]))
        band = owner_l4[qn]
        src_l3 = ""
        for r in records:
            if str(r["target_node"]) == qn and stage_layer_from_record(r) == 4:
                src_l3 = str(r["source_node"])
                break
        if not src_l3:
            src_l3 = layer_nodes[2][0]

        targets: List[str] = []
        for _ in range(k_tgt):
            targets.append(pick_l5_target(band, src_l3))
        targets = list(dict.fromkeys(targets))
        if len(targets) < k_tgt:
            targets.extend(rng.sample(layer_nodes[4], k=min(k_tgt - len(targets), len(layer_nodes[4]))))
        weights = [rng.uniform(0.25, 1.0) for _ in targets]
        sw = sum(weights)
        for t, w in zip(targets, weights):
            share = v * (w / sw)
            rch = l5_channel[t]
            pc = src_l3 in cosmetic_l3
            emit_link(qn, t, share, band, rch, 5, pc)

    vol_l5 = {n: 0.0 for n in layer_nodes[4]}
    for r in records:
        if stage_layer_from_record(r) == 5:
            t = str(r["target_node"])
            vol_l5[t] = vol_l5.get(t, 0.0) + float(r["flow_value"])

    owner_l5: Dict[str, str] = {}
    for t in layer_nodes[4]:
        mix = {b: 0.0 for b in BANDS}
        for r in records:
            if r["target_node"] == t:
                b = str(r["diagnostic_score_band"] or "")
                mix[b] = mix.get(b, 0.0) + float(r["flow_value"])
        owner_l5[t] = max(mix, key=lambda k: mix[k]) if any(mix.values()) else "standard_tier"

    for pl in layer_nodes[4]:
        band = owner_l5.get(pl, "standard_tier")
        rch = l5_channel.get(pl, "premium_outlet")
        v = max(15.0, vol_l5.get(pl, 0.0))
        src_l3_for_pc = ""
        for r in records:
            if r["target_node"] == pl and stage_layer_from_record(r) == 5:
                s3 = str(r["source_node"])
                for r2 in records:
                    if r2["target_node"] == s3 and stage_layer_from_record(r2) == 4:
                        src_l3_for_pc = str(r2["source_node"])
                        break
                break
        pc = src_l3_for_pc in cosmetic_l3
        cert_targets = rng.sample(layer_nodes[5], k=min(2, len(layer_nodes[5])))
        for ct in cert_targets:
            vv = v / len(cert_targets)
            wc_m = 0.62 if scenario_mode == "optional_event_perturbation" and band == "borderline" and pc else 1.0
            emit_link(pl, ct, vv, band, rch, 6, pc, wc_mult=wc_m)

    if scenario_mode == "optional_event_perturbation":
        for r in records:
            if str(r.get("diagnostic_score_band") or "") == "borderline" and r.get("_passed_cosmetic"):
                r["warranty_claims"] = float(
                    round(clamp(float(r["warranty_claims"]) * 0.62, 0.0, 4800.0), 2)
                )

    out: List[Dict[str, Any]] = []
    for r in records:
        r2 = dict(r)
        r2.pop("_passed_cosmetic", None)
        if float(r2.get("flow_value", 0)) >= 15.0:
            out.append(r2)

    out.sort(
        key=lambda r: (
            str(r.get("diagnostic_score_band") or ""),
            str(r.get("stage_id") or ""),
            str(r.get("source_node") or ""),
            str(r.get("target_node") or ""),
        )
    )

    borderline_cos = 0.0
    borderline_total = 0.0
    standard_cos = 0.0
    standard_total = 0.0
    for r in out:
        if str(r.get("diagnostic_score_band") or "") == "borderline" and stage_layer_from_record(r) == 3:
            borderline_total += float(r["flow_value"])
            if r["target_node"] in cosmetic_l3:
                borderline_cos += float(r["flow_value"])
        if str(r.get("diagnostic_score_band") or "") == "standard_tier" and stage_layer_from_record(r) == 3:
            standard_total += float(r["flow_value"])
            if r["target_node"] in cosmetic_l3:
                standard_cos += float(r["flow_value"])

    br = borderline_cos / max(borderline_total, 1e-6)
    sr = standard_cos / max(standard_total, 1e-6)
    if br < 0.75:
        raise RuntimeError("borderline rerouting guardrail: borderline cosmetic share < 0.75")
    if sr > 1e-6 and (br / sr) < 3.0:
        raise RuntimeError("borderline rerouting guardrail: borderline vs standard cosmetic rate ratio < 3x")

    intake = sum(float(r["flow_value"]) for r in out if stage_layer_from_record(r) == 2)
    borderline_intake = sum(
        float(r["flow_value"])
        for r in out
        if stage_layer_from_record(r) == 2 and str(r.get("diagnostic_score_band") or "") == "borderline"
    )
    if borderline_intake / max(intake, 1.0) > 0.26:
        raise RuntimeError("hidden_volume_share")

    disc_vol_borderline = sum(
        float(r["flow_value"])
        for r in out
        if str(r.get("resale_channel") or "") == "discount_channel"
        and str(r.get("diagnostic_score_band") or "") == "borderline"
    )
    disc_vol_total = sum(float(r["flow_value"]) for r in out if str(r.get("resale_channel") or "") == "discount_channel")
    if disc_vol_borderline / max(disc_vol_total, 1.0) < 0.58:
        raise RuntimeError("discount borderline share")

    if len(out) < 180:
        raise RuntimeError("generated links < 180")

    bd_ix = [
        i
        for i, r in enumerate(out)
        if str(r.get("diagnostic_score_band") or "") == "borderline"
        and str(r.get("resale_channel") or "") == "discount_channel"
    ]
    if not bd_ix:
        raise RuntimeError("hidden_claim_share: no borderline discount links")

    total_claims = sum(float(r["warranty_claims"]) for r in out)
    path_claims = sum(float(out[i]["warranty_claims"]) for i in bd_ix)
    if total_claims > 0 and path_claims / total_claims < 0.62:
        k_needed = (0.62 * total_claims - path_claims) / max(1.0 - 0.62, 0.01)
        per = k_needed / len(bd_ix)
        for i in bd_ix:
            wc = float(out[i]["warranty_claims"]) + per
            out[i]["warranty_claims"] = float(round(clamp(wc, 0.0, 4800.0), 2))
            fv = float(out[i]["flow_value"])
            out[i]["efficiency_metric"] = float(
                round(clamp(0.9 - 0.48 * (float(out[i]["warranty_claims"]) / max(fv, 1.0)), 0.12, 0.94), 4)
            )
        total_claims = sum(float(r["warranty_claims"]) for r in out)
        path_claims = sum(float(out[i]["warranty_claims"]) for i in bd_ix)
    if path_claims / max(total_claims, 1.0) < 0.60:
        raise RuntimeError("hidden_claim_share")

    def disc_prem_cpu() -> Tuple[float, float]:
        dv = sum(float(r["flow_value"]) for r in out if str(r.get("resale_channel") or "") == "discount_channel")
        pv = sum(float(r["flow_value"]) for r in out if str(r.get("resale_channel") or "") == "premium_outlet")
        dw = sum(float(r["warranty_claims"]) for r in out if str(r.get("resale_channel") or "") == "discount_channel")
        pw = sum(float(r["warranty_claims"]) for r in out if str(r.get("resale_channel") or "") == "premium_outlet")
        return dw / max(dv, 1.0), pw / max(pv, 1.0)

    d_cpu, p_cpu = disc_prem_cpu()
    if d_cpu < 4.0 * max(p_cpu, 1e-6):
        for r in out:
            if str(r.get("resale_channel") or "") == "premium_outlet":
                r["warranty_claims"] = float(
                    round(clamp(float(r["warranty_claims"]) * 0.35, 0.0, 4800.0), 2)
                )
                fv = float(r["flow_value"])
                r["efficiency_metric"] = float(
                    round(clamp(0.9 - 0.48 * (float(r["warranty_claims"]) / max(fv, 1.0)), 0.12, 0.94), 4)
                )
        d_cpu, p_cpu = disc_prem_cpu()
        if d_cpu < 4.0 * max(p_cpu, 1e-6):
            raise RuntimeError("claim_rate_ratio")

    hi = max(out, key=lambda r: float(r["warranty_claims"]) / max(float(r["flow_value"]), 1.0))
    if float(hi["warranty_claims"]) / max(float(hi["flow_value"]), 1.0) < 0.0015:
        raise RuntimeError("asymmetric link")

    return out


def validate_records(records: List[Dict[str, Any]]) -> Tuple[bool, str]:
    nodes: set[str] = set()
    for r in records:
        fv = float(r.get("flow_value") or 0.0)
        wc = float(r.get("warranty_claims") or 0.0)
        em = float(r.get("efficiency_metric") or 0.0)
        if fv < 15 or fv > 92000:
            return False, "flow_value range"
        if wc < 0 or wc > 4800:
            return False, "warranty_claims range"
        if em < 0.12 or em > 0.94:
            return False, "efficiency_metric range"
        nodes.add(str(r.get("source_node") or ""))
        nodes.add(str(r.get("target_node") or ""))
    nodes.discard("")
    if len(nodes) < 86 or len(nodes) > 110:
        return False, f"node count {len(nodes)}"
    if len(records) < 180:
        return False, "link count"
    return True, "ok"


def build_story_metadata(records: List[Dict[str, Any]], scenario_mode: str) -> Dict[str, Any]:
    by_ch: Dict[str, float] = {c: 0.0 for c in CHANNELS}
    by_ch_wc: Dict[str, float] = {c: 0.0 for c in CHANNELS}
    by_band_l1: Dict[str, float] = {b: 0.0 for b in BANDS}
    for r in records:
        ch = str(r.get("resale_channel") or "").strip()
        if ch:
            by_ch[ch] = by_ch.get(ch, 0.0) + float(r.get("flow_value") or 0.0)
            by_ch_wc[ch] = by_ch_wc.get(ch, 0.0) + float(r.get("warranty_claims") or 0.0)
        if stage_layer_from_record(r) == 2:
            b = str(r.get("diagnostic_score_band") or "")
            by_band_l1[b] = by_band_l1.get(b, 0.0) + float(r.get("flow_value") or 0.0)

    total_in = sum(by_band_l1.values()) or 1.0
    border_share = by_band_l1.get("borderline", 0.0) / total_in

    vol_leader = max(CHANNELS, key=lambda c: by_ch.get(c, 0.0))
    claim_leader = max(CHANNELS, key=lambda c: by_ch_wc.get(c, 0.0))

    return {
        "visible_leader_resale_volume": vol_leader,
        "hidden_leader_claims_channel": claim_leader,
        "borderline_intake_share": round(border_share, 4),
        "discount_channel_total_flow": round(by_ch.get("discount_channel", 0.0), 2),
        "premium_outlet_total_flow": round(by_ch.get("premium_outlet", 0.0), 2),
        "scenario_note": scenario_mode,
    }


def applied_mechanisms_for_mode(mode: str) -> List[str]:
    if mode == "baseline_flow_structure":
        return ["bottleneck_node", "minority_high_impact_path"]
    if mode == "bottleneck_pathway":
        return ["bottleneck_node", "hidden_leakage_branch"]
    if mode == "hidden_leakage":
        return ["hidden_leakage_branch", "bottleneck_node", "minority_high_impact_path"]
    if mode == "minority_high_impact_route":
        return ["minority_high_impact_path", "hidden_leakage_branch"]
    if mode == "segmented_flow_conflict":
        return ["bottleneck_node", "minority_high_impact_path"]
    if mode == "optional_event_perturbation":
        return ["event_localized_transition_shift", "minority_high_impact_path"]
    return ["bottleneck_node"]


def applied_events_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["link_quality_shift", "threshold_policy_shift"]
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
    scenario_mode = choose_scenario_mode(package, rng, seed)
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
            "value": "flow_value",
            "stage": "stage_id",
            "group": "diagnostic_score_band",
            "channel": "resale_channel",
        },
        "story_metadata": story,
        "payload": {
            "kind": "tabular",
            "records": records,
            "series_configuration": {
                "source_field": "source_node",
                "target_field": "target_node",
                "value_field": "flow_value",
            },
        },
        "chart_config": {
            "metric_fields": ["flow_value", "warranty_claims", "efficiency_metric"],
            "default_metric": "flow_value",
            "supports_vertical_brush": False,
            "x_zoom_stage_range": [1, 6],
            "animation": False,
        },
    }


def ensure_writable(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output exists (use --overwrite): {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sankey_04 data json files.")
    parser.add_argument("--package", default=str(_THEME_DIR / DEFAULT_PACKAGE), help="path to zzz_sankey_04_package_re.json")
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
