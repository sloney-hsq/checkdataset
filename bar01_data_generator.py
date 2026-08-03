#!/usr/bin/env python3
# bar_01 — package-driven bar chart tabular data generator (stdlib only).

from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# 与 package（默认优先 zzz_bar_01_package_re.json）内 theme_spec.seed_strategy.default_seed_count 一致（整包批量默认条数）
BAR_01_DEFAULT_SEED_BUNDLE = 10


def resolve_default_package_json(root: Path) -> Path:
    """优先使用 *_package_re.json（规范修订版）；不存在时回退到 *_package.json。"""
    re_p = root / "zzz_bar_01_package_re.json"
    if re_p.is_file():
        return re_p
    return root / "zzz_bar_01_package.json"


def load_spec(package_path: Path) -> Dict[str, Any]:
    if not package_path.is_file():
        raise FileNotFoundError(f"package json not found: {package_path}")
    with package_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def parse_constraints(theme_spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list(theme_spec.get("data_constraints") or [])


def extract_numeric_range(constraint_text: str) -> Optional[Tuple[float, float]]:
    m = re.search(r"from\s+([\d.]+)\s+to\s+([\d.]+)", constraint_text, re.I)
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def extract_categorical_values(constraint_text: str) -> Optional[List[str]]:
    m = re.search(r"one\s+of:\s*(.+)", constraint_text, re.I)
    if not m:
        return None
    raw = m.group(1).strip().rstrip(".")
    parts = re.split(r"\s*,\s*", raw)
    out: List[str] = []
    for p in parts:
        p = p.strip().strip("'\"")
        if p:
            out.append(p)
    return out or None


def parse_supplier_range(constraint_text: str) -> Optional[Tuple[str, str]]:
    m = re.search(
        r"(\d+)\s+fictional\s+supplier\s+names:\s*'([^']+)'\s+through\s+'([^']+)'",
        constraint_text,
        re.I,
    )
    if not m:
        return None
    return m.group(2), m.group(3)


def expand_supplier_names(first: str, last: str, expected_count: int) -> List[str]:
    def parse_suffix(name: str) -> str:
        if not name.startswith("Supplier_"):
            raise ValueError(f"bad supplier name: {name}")
        return name[len("Supplier_") :]

    def inc_suffix(s: str) -> str:
        if not s:
            return "A"
        chars = list(s)
        i = len(chars) - 1
        while i >= 0:
            if chars[i] < "Z":
                chars[i] = chr(ord(chars[i]) + 1)
                return "".join(chars)
            chars[i] = "A"
            i -= 1
        return "A" + "".join(chars)

    def suffix_order(a: str, b: str) -> bool:
        return len(a) < len(b) or (len(a) == len(b) and a <= b)

    s0, s1 = parse_suffix(first), parse_suffix(last)
    if not suffix_order(s0, s1):
        raise ValueError(f"supplier range order invalid: {first}..{last}")

    names: List[str] = []
    cur = s0
    names.append(f"Supplier_{cur}")
    guard = 0
    while cur != s1:
        cur = inc_suffix(cur)
        names.append(f"Supplier_{cur}")
        guard += 1
        if guard > 10000:
            raise ValueError("supplier enumeration overflow")
    if len(names) != expected_count:
        # tolerate off-by-one in prose; trim/pad deterministically
        if len(names) > expected_count:
            names = names[:expected_count]
        else:
            k = len(names) - 1
            last_name = names[-1]
            while len(names) < expected_count:
                k += 1
                base = parse_suffix(last_name)
                nxt = inc_suffix(base)
                last_name = f"Supplier_{nxt}"
                names.append(last_name)
    return names


def build_field_maps(constraints: List[Dict[str, Any]], theme_spec: Dict[str, Any]) -> Dict[str, Any]:
    numeric: Dict[str, Tuple[float, float]] = {}
    categorical: Dict[str, List[str]] = {}
    rank_blocks: List[Dict[str, Any]] = []
    suppliers: Optional[List[str]] = None

    for c in constraints:
        fn = c.get("field_name")
        ft = c.get("field_type")
        ct = c.get("constraint") or ""
        if not fn:
            continue
        if ft == "numeric":
            r = extract_numeric_range(ct)
            if r:
                numeric[fn] = r
        elif ft == "categorical":
            sr = parse_supplier_range(ct)
            if sr:
                exp_match = re.search(r"(\d+)", ct)
                cnt = int(exp_match.group(1)) if exp_match else 64
                suppliers = expand_supplier_names(sr[0], sr[1], cnt)
                categorical[fn] = suppliers
            else:
                vals = extract_categorical_values(ct)
                if vals:
                    categorical[fn] = vals
        rcs = c.get("rank_constraints") or []
        if rcs:
            for rc in rcs:
                rank_blocks.append({"field_name": fn, **rc})

    series = theme_spec.get("series_configuration") or {}
    cat_f = series.get("category_field") or "supplier_name"
    val_f = series.get("value_field") or "accepted_units"
    grp_f = series.get("group_by_field") or "service_lane"

    if suppliers is None and cat_f in categorical:
        suppliers = categorical[cat_f]

    return {
        "numeric": numeric,
        "categorical": categorical,
        "rank_blocks": rank_blocks,
        "suppliers": suppliers or [],
        "category_field": cat_f,
        "value_field": val_f,
        "group_by_field": grp_f,
    }


def resolve_seed_profiles(theme_spec: Dict[str, Any]) -> Tuple[str, int, int, str, List[Dict[str, Any]]]:
    ss = theme_spec.get("seed_strategy") or {}
    plan_id = str(ss.get("default_seed_plan_id") or "default_10")
    base_default = int(ss.get("base_seed_default") or 20260320)
    count = int(ss.get("default_seed_count") or BAR_01_DEFAULT_SEED_BUNDLE)
    rule = str(ss.get("seed_derivation_rule") or "derived_seed = base_seed + seed_offset")
    profiles = list(ss.get("seed_profiles") or [])
    if not profiles and count > 0:
        profiles = [
            {
                "seed_id": f"seed_{i+1:02d}",
                "seed_offset": i * 13,
                "preferred_modes": ["baseline_ranking"],
                "dominant_standard_lanes": ["standard_contracted"],
                "failure_lane": "rush_expedited",
                "secondary_stress_lane": "rush_hotlist",
                "shock_style": "default",
                "event_strength": "off",
                "near_tie_band": "aggregate_top5",
                "html_layout_bias": "grouped" if i % 2 == 0 else "sorted",
            }
            for i in range(count)
        ]
    _ = rule  # explicit consumption
    return plan_id, base_default, count, rule, profiles


def weighted_choice(rng: random.Random, weights: Dict[str, float], pref: Sequence[str]) -> str:
    if pref:
        plist = [p for p in pref if p in weights]
        if plist:
            w = sum(weights.get(p, 0.05) for p in plist) or 1.0
            r = rng.random() * w
            acc = 0.0
            for p in plist:
                acc += weights.get(p, 0.05)
                if r <= acc:
                    return p
            return plist[-1]
    items = list(weights.keys())
    ws = [max(1e-6, weights[k]) for k in items]
    t = sum(ws)
    r = rng.random() * t
    acc = 0.0
    for k, w in zip(items, ws):
        acc += w
        if r <= acc:
            return k
    return items[-1]


def select_scenario_mode(
    rng: random.Random, sampling_policy: Dict[str, Any], profile: Dict[str, Any]
) -> str:
    modes = list(sampling_policy.get("scenario_modes") or [])
    priors = sampling_policy.get("mode_priors") or {}
    if isinstance(priors, dict) and priors:
        weights = {str(k): float(v) for k, v in priors.items()}
    else:
        weights = {m: 1.0 / max(1, len(modes)) for m in modes}
    pref = list(profile.get("preferred_modes") or [])
    return weighted_choice(rng, weights, pref)


def rush_lanes_from_categorical(lanes: List[str]) -> List[str]:
    return [ln for ln in lanes if str(ln).startswith("rush_")]


def build_entity_profiles(fm: Dict[str, Any], theme_spec: Dict[str, Any]) -> Dict[str, Any]:
    cat_f = fm["category_field"]
    suppliers = fm["suppliers"]
    idx = {s: i for i, s in enumerate(suppliers)}
    if "Supplier_K" not in idx or "Supplier_D" not in idx:
        raise ValueError("package expects Supplier_K and Supplier_D present")
    bp = theme_spec.get("data_pattern_blueprint") or {}
    roles = {}
    for ed in bp.get("entity_dynamics") or []:
        ent = ed.get("entity")
        if ent:
            roles[ent] = ed
    return {
        "visible_leader": "Supplier_K",
        "hidden_winner": "Supplier_D",
        "category_field": cat_f,
        "supplier_index": idx,
        "roles": roles,
    }


def recompute_derived_fields(
    records: List[Dict[str, Any]],
    fm: Dict[str, Any],
    rate_tol: float = 0.01,
) -> None:
    lo_r, hi_r = fm["numeric"].get("acceptance_rate", (0.55, 0.99))
    lo_s, hi_s = fm["numeric"].get("substitute_part_rate", (0.01, 0.35))
    lo_a, hi_a = fm["numeric"].get("accepted_units", (0.0, 1e9))
    lo_q, hi_q = fm["numeric"].get("requested_units", (0.0, 1e9))
    for row in records:
        q = int(max(1, row["requested_units"]))
        q = int(max(lo_q, min(hi_q, q)))
        acc = int(row["accepted_units"])
        acc = max(0, min(acc, q))
        ratio = acc / float(q)
        if ratio > hi_r:
            acc = int(math.floor(hi_r * q))
        if ratio < lo_r:
            acc = int(math.ceil(lo_r * q))
        acc = max(int(lo_a), min(int(hi_a), acc))
        acc = min(acc, q)
        row["requested_units"] = q
        row["accepted_units"] = acc
        row["acceptance_rate"] = round(acc / max(1.0, float(q)), 4)
        spr = float(row.get("substitute_part_rate", lo_s))
        row["substitute_part_rate"] = round(max(lo_s, min(hi_s, spr)), 4)
    _ = rate_tol


def generate_base_records(
    rng: random.Random,
    fm: Dict[str, Any],
    entity: Dict[str, Any],
    scenario_mode: str,
    profile: Dict[str, Any],
    lanes: List[str],
) -> List[Dict[str, Any]]:
    cat_f = fm["category_field"]
    grp_f = fm["group_by_field"]
    suppliers = fm["suppliers"]
    n_sup = len(suppliers)
    lo_a, hi_a = fm["numeric"]["accepted_units"]
    lo_q, hi_q = fm["numeric"]["requested_units"]
    rush = rush_lanes_from_categorical(lanes)
    leader = entity["visible_leader"]
    hidden = entity["hidden_winner"]
    dominant = list(profile.get("dominant_standard_lanes") or [])
    failure_lane = str(profile.get("failure_lane") or "rush_expedited")
    secondary = str(profile.get("secondary_stress_lane") or "rush_hotlist")

    records: List[Dict[str, Any]] = []

    def row_key(supp: str, lane: str) -> Tuple[str, str]:
        return (supp, lane)

    grid_index: Dict[Tuple[str, str], int] = {}

    for supp in suppliers:
        for lane in lanes:
            req = rng.randint(int(max(lo_q, 250)), int(hi_q))
            # base accepted
            acc = int(req * rng.uniform(0.65, 0.95))
            acc = max(int(lo_a), min(int(hi_a), acc))
            acc = min(acc, req)
            insp = rng.choices(
                fm["categorical"]["inspection_event_flag"],
                weights=[0.86, 0.09, 0.05],
                k=1,
            )[0]
            is_rush = lane in rush
            is_dom_std = lane in dominant and lane not in rush
            # structural biases
            if supp == leader:
                if is_dom_std:
                    acc = max(acc, int(req * rng.uniform(0.82, 0.96)))
                if is_rush and lane == failure_lane:
                    acc = min(acc, int(req * rng.uniform(0.58, 0.70)))
                if is_rush and lane == secondary:
                    acc = min(acc, int(req * rng.uniform(0.60, 0.72)))
                if is_rush and lane in rush and lane not in (failure_lane, secondary):
                    acc = min(acc, int(req * rng.uniform(0.62, 0.74)))
                sub = rng.uniform(0.18, 0.32) if is_rush else rng.uniform(0.04, 0.12)
            elif supp == hidden:
                if is_rush:
                    acc = max(acc, int(req * rng.uniform(0.88, 0.96)))
                    sub = rng.uniform(0.02, 0.075)
                else:
                    acc = min(acc, int(req * rng.uniform(0.68, 0.78)))
                    sub = rng.uniform(0.05, 0.14)
            else:
                # mid-tier competitor in aggregate
                tier_jitter = rng.uniform(0.72, 0.90)
                acc = int(req * tier_jitter)
                sub = rng.uniform(0.05, 0.22)

            acc = max(int(lo_a), min(int(hi_a), acc))
            acc = min(acc, req)

            rec = {
                cat_f: supp,
                grp_f: lane,
                "accepted_units": acc,
                "requested_units": req,
                "acceptance_rate": acc / max(1.0, float(req)),
                "substitute_part_rate": float(sub),
                "inspection_event_flag": insp,
            }
            records.append(rec)
            grid_index[row_key(supp, lane)] = len(records) - 1

    meta = {"grid_index": grid_index, "lanes": lanes, "rush_lanes": rush}
    for r in records:
        r["_grid"] = meta  # type: ignore

    _ = scenario_mode
    return records


def _find_row(records: List[Dict[str, Any]], fm: Dict[str, Any], supp: str, lane: str) -> Dict[str, Any]:
    cat_f = fm["category_field"]
    grp_f = fm["group_by_field"]
    for r in records:
        if r[cat_f] == supp and r[grp_f] == lane:
            return r
    raise KeyError((supp, lane))


def apply_mechanisms(
    rng: random.Random,
    records: List[Dict[str, Any]],
    fm: Dict[str, Any],
    entity: Dict[str, Any],
    scenario_mode: str,
    profile: Dict[str, Any],
) -> List[str]:
    applied: List[str] = []
    leader = entity["visible_leader"]
    hidden = entity["hidden_winner"]
    lanes = list(fm["categorical"].get(fm["group_by_field"], []))
    rush = rush_lanes_from_categorical(lanes)
    dominant = list(profile.get("dominant_standard_lanes") or [])
    failure_lane = str(profile.get("failure_lane") or "rush_expedited")
    shock = str(profile.get("shock_style") or "default")
    near = str(profile.get("near_tie_band") or "aggregate_top5")

    # dominant_category_masking / baseline story: inflate leader on dominant standard lanes
    if scenario_mode in ("baseline_ranking", "dominant_category_masking"):
        applied.append("dominant_category_masking")
        for lane in dominant:
            if lane in rush:
                continue
            row = _find_row(records, fm, leader, lane)
            q = int(row["requested_units"])
            row["requested_units"] = min(int(fm["numeric"]["requested_units"][1]), int(q * rng.uniform(1.0, 1.08)))
            row["accepted_units"] = min(
                int(fm["numeric"]["accepted_units"][1]),
                max(int(row["accepted_units"]), int(row["requested_units"] * rng.uniform(0.86, 0.94))),
            )
            row["accepted_units"] = min(row["accepted_units"], row["requested_units"])

    if scenario_mode in ("subgroup_reversal", "dominant_category_masking"):
        applied.append("subgroup_reversal")
        for ln in (failure_lane, profile.get("secondary_stress_lane")):
            if not ln:
                continue
            lr = _find_row(records, fm, leader, str(ln))
            q = int(lr["requested_units"])
            lr["accepted_units"] = int(q * rng.uniform(0.58, 0.66))
            hr = _find_row(records, fm, hidden, str(ln))
            hq = int(hr["requested_units"])
            hr["accepted_units"] = max(hr["accepted_units"], int(hq * rng.uniform(0.90, 0.96)))

    if scenario_mode == "normalization_shift":
        applied.append("rank_shift")
        for ln in rush:
            hr = _find_row(records, fm, hidden, ln)
            hq = int(hr["requested_units"])
            hr["accepted_units"] = max(int(hr["accepted_units"]), int(hq * rng.uniform(0.91, 0.97)))

    # near-tie manipulation on aggregate band
    suppliers = fm["suppliers"]
    cat_f = fm["category_field"]
    grp_f = fm["group_by_field"]

    def aggregate_map() -> Dict[str, int]:
        am: Dict[str, int] = {s: 0 for s in suppliers}
        for r in records:
            am[r[cat_f]] += int(r["accepted_units"])
        return am

    am0 = aggregate_map()
    ranked_suppliers = sorted(suppliers, key=lambda s: am0[s], reverse=True)

    def bump_near_tie(indices: List[int]) -> None:
        if len(indices) < 2:
            return
        base = rng.randint(int(fm["numeric"]["accepted_units"][0]), 8000)
        for j, si in enumerate(indices):
            s = ranked_suppliers[si]
            # add to a neutral standard lane
            lane = dominant[0] if dominant else "standard_contracted"
            row = _find_row(records, fm, s, lane)
            bump = int(base * (1.0 - j * 0.02))
            row["accepted_units"] = min(int(fm["numeric"]["accepted_units"][1]), int(row["accepted_units"]) + bump)
            row["accepted_units"] = min(row["accepted_units"], row["requested_units"])

    if near == "aggregate_top5":
        bump_near_tie([1, 2, 3, 4])
    elif near == "aggregate_top10":
        bump_near_tie(list(range(1, 10)))
    elif near == "aggregate_top8":
        bump_near_tie(list(range(1, 8)))
    elif near == "aggregate_top6":
        bump_near_tie(list(range(1, 6)))
    elif near == "aggregate_top3":
        bump_near_tie([1, 2])
    elif near == "mid_tier_cluster":
        bump_near_tie(list(range(10, 18)))
    elif near == "rush_top5" or near == "rush_bottom10":
        pass

    # shock style tweaks
    if "collapse" in shock:
        lr = _find_row(records, fm, leader, failure_lane)
        q = int(lr["requested_units"])
        lr["accepted_units"] = min(lr["accepted_units"], int(q * rng.uniform(0.55, 0.62)))
    if "substitute" in shock:
        lr = _find_row(records, fm, leader, failure_lane)
        lr["substitute_part_rate"] = rng.uniform(0.28, 0.34)
        hr = _find_row(records, fm, hidden, failure_lane)
        hr["substitute_part_rate"] = min(float(hr["substitute_part_rate"]), 0.08)

    recompute_derived_fields(records, fm)
    return list(dict.fromkeys(applied))


def apply_events(
    rng: random.Random,
    records: List[Dict[str, Any]],
    fm: Dict[str, Any],
    entity: Dict[str, Any],
    scenario_mode: str,
    profile: Dict[str, Any],
    theme_spec: Dict[str, Any],
) -> List[Dict[str, Any]]:
    applied_events: List[Dict[str, Any]] = []
    estrength = str(profile.get("event_strength") or "off").lower()
    if estrength == "off" and scenario_mode != "optional_event_perturbation":
        return applied_events
    if estrength == "off" and scenario_mode == "optional_event_perturbation":
        if rng.random() > 0.75:
            return applied_events

    patterns = list(theme_spec.get("event_patterns") or [])
    if not patterns:
        return applied_events
    pat = patterns[0]
    leader = entity["visible_leader"]
    cat_f = fm["category_field"]
    grp_f = fm["group_by_field"]
    rush = rush_lanes_from_categorical(list(fm["categorical"].get(grp_f, [])))

    # rank top 5 by aggregate accepted at pre-event snapshot
    agg: Dict[str, int] = defaultdict(int)
    for r in records:
        agg[r[cat_f]] += int(r["accepted_units"])
    top5 = sorted(agg.keys(), key=lambda s: agg[s], reverse=True)[:5]

    base_s = float(pat.get("strength") or 0.25)
    if estrength == "mild":
        strength = base_s * 0.45
    elif estrength == "strong":
        strength = base_s
    else:
        strength = base_s * 0.55
    spread = float(pat.get("spread") or 0.15)

    for r in records:
        if r[grp_f] not in rush:
            continue
        if r[cat_f] not in top5:
            if rng.random() < 0.15:
                r["inspection_event_flag"] = "normal"
            continue
        if r[cat_f] == leader:
            flag = "event_window"
        else:
            flag = rng.choice(["event_window", "post_event", "normal"])
        r["inspection_event_flag"] = flag
        if flag != "event_window":
            continue
        ar = float(r["acceptance_rate"])
        r["acceptance_rate"] = max(0.55, ar - strength - rng.random() * spread)
        r["accepted_units"] = int(round(r["acceptance_rate"] * float(r["requested_units"])))
        spr = float(r["substitute_part_rate"])
        r["substitute_part_rate"] = min(0.35, spr + 0.12 + rng.random() * 0.06)

    applied_events.append(
        {
            "event_type": pat.get("event_type", "segment_shift"),
            "strength": estrength,
            "rush_lanes_affected": rush[:],
            "top5_targets": top5[:],
        }
    )
    recompute_derived_fields(records, fm)
    return applied_events


def _lane_values(
    records: List[Dict[str, Any]], fm: Dict[str, Any], lane: str, field: str
) -> List[Tuple[str, float]]:
    cat_f = fm["category_field"]
    grp_f = fm["group_by_field"]
    out: List[Tuple[str, float]] = []
    for r in records:
        if r[grp_f] == lane:
            out.append((str(r[cat_f]), float(r[field])))
    return out


def rank_positions(values: List[Tuple[str, float]], descending: bool = True) -> Dict[str, int]:
    scores: Dict[str, float] = {}
    for s, v in values:
        scores[s] = float(v)
    order = sorted(scores.keys(), key=lambda s: scores[s], reverse=descending)
    return {s: i + 1 for i, s in enumerate(order)}


def enforce_rank_constraints(
    records: List[Dict[str, Any]],
    fm: Dict[str, Any],
    entity: Dict[str, Any],
    profile: Dict[str, Any],
    theme_spec: Dict[str, Any],
    rng: random.Random,
) -> None:
    leader = entity["visible_leader"]
    hidden = entity["hidden_winner"]
    cat_f = fm["category_field"]
    grp_f = fm["group_by_field"]
    suppliers = fm["suppliers"]
    lanes = list(fm["categorical"].get(grp_f, []))
    rush = rush_lanes_from_categorical(lanes)
    failure_lane = str(profile.get("failure_lane") or "rush_expedited")

    def agg_totals() -> Dict[str, int]:
        am: Dict[str, int] = {s: 0 for s in suppliers}
        for r in records:
            am[r[cat_f]] += int(r["accepted_units"])
        return am

    def enforce_aggregate_K_first() -> None:
        am = agg_totals()
        best_other = max(am[s] for s in suppliers if s != leader)
        if am[leader] <= best_other:
            gap = int(best_other - am[leader] + rng.randint(2000, 6000))
            boosts = [ln for ln in lanes if not str(ln).startswith("rush_")]
            rng.shuffle(boosts)
            for ln in boosts[:4]:
                row = _find_row(records, fm, leader, ln)
                room = int(row["requested_units"]) - int(row["accepted_units"])
                add = min(max(0, room), int(gap * 0.35))
                row["accepted_units"] += add
                gap -= add
                if gap <= 0:
                    break
            am = agg_totals()
            best_other = max(am[s] for s in suppliers if s != leader)
            if am[leader] <= best_other:
                gap = int(best_other - am[leader] + rng.randint(3000, 8000))
                row = _find_row(records, fm, leader, boosts[0])
                row["requested_units"] = min(int(fm["numeric"]["requested_units"][1]), int(row["requested_units"]) + gap)
                row["accepted_units"] = min(int(row["accepted_units"]) + gap, int(row["requested_units"]))

    def enforce_D_mid_tier() -> None:
        am = agg_totals()
        order = sorted(suppliers, key=lambda s: am[s], reverse=True)
        pos = order.index(hidden) + 1
        if 12 <= pos <= 18:
            return
        target_rank = 15
        cur = am[hidden]
        if pos < 12:
            for ln in lanes:
                if str(ln).startswith("rush_"):
                    continue
                row = _find_row(records, fm, hidden, ln)
                row["accepted_units"] = max(
                    int(fm["numeric"]["accepted_units"][0]), int(row["accepted_units"] * 0.92)
                )
            recompute_derived_fields(records, fm)
            return
        need_supp = order[max(0, min(len(order) - 1, target_rank - 1))]
        need_score = am[need_supp]
        if cur < need_score:
            gap = int(need_score - cur + rng.randint(400, 2000))
            for ln in ("standard_replenishment", "seasonal_buffer", "standard_contracted"):
                if ln in lanes and gap > 0:
                    row = _find_row(records, fm, hidden, ln)
                    room = int(row["requested_units"]) - int(row["accepted_units"])
                    add = min(max(0, room), max(200, gap // 2))
                    row["accepted_units"] += add
                    gap -= add

    def enforce_lane_rate_order(
        lane: str, top_supp: str, bottom_supp: str, top_k: int, bottom_k: int
    ) -> None:
        nloc = len(suppliers)
        hi_slot = rng.randint(0, max(0, top_k - 1))
        lo_slot = rng.randint(max(0, nloc - bottom_k), nloc - 1)
        if hi_slot == lo_slot:
            lo_slot = nloc - 1
        order_slots: List[Optional[str]] = [None] * nloc
        order_slots[hi_slot] = top_supp
        order_slots[lo_slot] = bottom_supp
        fill = [s for s in suppliers if s not in (top_supp, bottom_supp)]
        rng.shuffle(fill)
        fi = 0
        for i in range(nloc):
            if order_slots[i] is None:
                order_slots[i] = fill[fi]
                fi += 1
        hi, lo = 0.965, 0.58
        step = (hi - lo) / max(1, (nloc - 1))
        for rank_idx, supp in enumerate(order_slots):
            rate = max(0.55, min(0.99, hi - rank_idx * step))
            row = _find_row(records, fm, str(supp), lane)
            q = int(max(250, row["requested_units"]))
            row["requested_units"] = int(min(fm["numeric"]["requested_units"][1], q))
            q = int(row["requested_units"])
            acc = int(round(rate * q))
            acc = max(int(fm["numeric"]["accepted_units"][0]), min(int(fm["numeric"]["accepted_units"][1]), acc))
            acc = min(acc, q)
            row["accepted_units"] = acc
        recompute_derived_fields(records, fm)

    enforce_aggregate_K_first()
    enforce_D_mid_tier()
    recompute_derived_fields(records, fm)

    # rank constraints from package for rush_expedited
    enforce_lane_rate_order("rush_expedited", hidden, leader, top_k=3, bottom_k=5)
    # failure lane bottom 5 for leader
    if failure_lane != "rush_expedited":
        enforce_lane_rate_order(failure_lane, hidden, leader, top_k=3, bottom_k=5)

    # Hidden winner top 3 in at least two rush lanes (in addition to rush_expedited)
    for ln in rush:
        if ln == "rush_expedited":
            continue
        vals = _lane_values(records, fm, ln, "acceptance_rate")
        pos = rank_positions(vals, True)
        if pos.get(hidden, 99) <= 3:
            continue
        row_h = _find_row(records, fm, hidden, ln)
        q = int(row_h["requested_units"])
        row_h["accepted_units"] = int(min(q, max(row_h["accepted_units"], q * rng.uniform(0.90, 0.96))))

    recompute_derived_fields(records, fm)
    enforce_aggregate_K_first()
    enforce_D_mid_tier()
    recompute_derived_fields(records, fm)

    def finalize_aggregate_ranking() -> None:
        hi_q = int(fm["numeric"]["requested_units"][1])
        hi_a = int(fm["numeric"]["accepted_units"][1])
        lo_a = int(fm["numeric"]["accepted_units"][0])
        std_only = [ln for ln in lanes if not str(ln).startswith("rush_")]
        for _ in range(48):
            am = agg_totals()
            best_other = max(am[s] for s in suppliers if s != leader)
            order = sorted(suppliers, key=lambda s: (-am[s], s))
            pos_h = order.index(hidden) + 1
            fixed = True
            if am[leader] <= best_other:
                fixed = False
                delta = int(best_other - am[leader] + rng.randint(800, 2500))
                for ln in std_only:
                    if delta <= 0:
                        break
                    row = _find_row(records, fm, leader, ln)
                    extra_req = min(hi_q - int(row["requested_units"]), delta + 500)
                    if extra_req > 0:
                        row["requested_units"] = int(row["requested_units"]) + extra_req
                    room = int(row["requested_units"]) - int(row["accepted_units"])
                    add = min(room, delta, hi_a - int(row["accepted_units"]))
                    add = max(0, add)
                    row["accepted_units"] = int(row["accepted_units"]) + add
                    delta -= add
            if not (10 <= pos_h <= 22):
                fixed = False
                am = agg_totals()
                order = sorted(suppliers, key=lambda s: (-am[s], s))
                if pos_h < 10:
                    for ln in std_only:
                        row = _find_row(records, fm, hidden, ln)
                        row["accepted_units"] = max(lo_a, int(row["accepted_units"] * 0.94))
                elif pos_h > 22:
                    tgt_i = min(len(order) - 1, rng.randint(9, 14))
                    pivot = order[tgt_i]
                    if pivot == hidden:
                        pivot = order[min(len(order) - 1, tgt_i + 1)]
                    need = int(am[pivot] - am[hidden] + rng.randint(200, 900))
                    for ln in std_only:
                        if need <= 0:
                            break
                        row = _find_row(records, fm, hidden, ln)
                        room = int(row["requested_units"]) - int(row["accepted_units"])
                        bump_rq = min(hi_q - int(row["requested_units"]), max(0, need // 3))
                        if bump_rq > 0:
                            row["requested_units"] = int(row["requested_units"]) + bump_rq
                            room = int(row["requested_units"]) - int(row["accepted_units"])
                        add = min(room, need, hi_a - int(row["accepted_units"]))
                        add = max(0, add)
                        row["accepted_units"] = int(row["accepted_units"]) + add
                        need -= add
            recompute_derived_fields(records, fm)
            if fixed:
                am = agg_totals()
                bo = max(am[s] for s in suppliers if s != leader)
                oh = sorted(suppliers, key=lambda s: (-am[s], s))
                ph = oh.index(hidden) + 1
                if am[leader] > bo and 10 <= ph <= 22:
                    break

    finalize_aggregate_ranking()
    _ = theme_spec


def validate_single_dataset(
    records: List[Dict[str, Any]],
    fm: Dict[str, Any],
    entity: Dict[str, Any],
    profile: Dict[str, Any],
    story: Dict[str, Any],
) -> List[str]:
    errs: List[str] = []
    lo_r, hi_r = fm["numeric"]["acceptance_rate"]
    cat_f = fm["category_field"]
    grp_f = fm["group_by_field"]
    leader = entity["visible_leader"]
    hidden = entity["hidden_winner"]
    failure_lane = str(profile.get("failure_lane") or story.get("failure_lane"))

    for r in records:
        if int(r["accepted_units"]) > int(r["requested_units"]):
            errs.append("accepted_units > requested_units")
        ratio = float(r["accepted_units"]) / max(1.0, float(r["requested_units"]))
        if abs(float(r["acceptance_rate"]) - ratio) > 0.01:
            errs.append("acceptance_rate inconsistent with ratio")
        if not (lo_r <= float(r["acceptance_rate"]) <= hi_r):
            errs.append("acceptance_rate OOB")

    def agg() -> Dict[str, int]:
        am: Dict[str, int] = defaultdict(int)
        for r in records:
            am[r[cat_f]] += int(r["accepted_units"])
        return am

    am = agg()
    order = sorted(fm["suppliers"], key=lambda s: am[s], reverse=True)
    if order[0] != leader:
        errs.append("visible leader not rank1 aggregate accepted_units")

    pos_d = order.index(hidden) + 1
    if not (10 <= pos_d <= 22):
        errs.append(f"hidden winner aggregate rank {pos_d} not mid-tier band")

    n_sup = len(fm["suppliers"])

    def rank_in_lane_desc(lane: str, field: str, supp: str) -> int:
        vals = _lane_values(records, fm, lane, field)
        rp = rank_positions(vals, True)
        return int(rp.get(supp, n_sup + 99))

    if rank_in_lane_desc("rush_expedited", "acceptance_rate", leader) < n_sup - 4:
        errs.append("Supplier_K not in bottom5 rush_expedited by rate")

    if rank_in_lane_desc("rush_expedited", "acceptance_rate", hidden) > 3:
        errs.append("Supplier_D not top3 rush_expedited by rate")

    if rank_in_lane_desc(failure_lane, "acceptance_rate", leader) < n_sup - 4:
        errs.append(f"leader not bottom5 in failure_lane {failure_lane}")

    rush = rush_lanes_from_categorical(list(fm["categorical"].get(grp_f, [])))
    top3_cnt = 0
    for ln in rush:
        if rank_in_lane_desc(ln, "acceptance_rate", hidden) <= 3:
            top3_cnt += 1
    if top3_cnt < 2:
        errs.append("hidden winner not top3 in at least two rush lanes")

    return errs


def build_story_metadata(
    profile: Dict[str, Any],
    scenario_mode: str,
    records: List[Dict[str, Any]],
    fm: Dict[str, Any],
    entity: Dict[str, Any],
) -> Dict[str, Any]:
    cat_f = fm["category_field"]
    am: Dict[str, int] = defaultdict(int)
    for r in records:
        am[r[cat_f]] += int(r["accepted_units"])
    top3 = sorted(fm["suppliers"], key=lambda s: am[s], reverse=True)[:3]
    return {
        "visible_leader": entity["visible_leader"],
        "hidden_winner": entity["hidden_winner"],
        "failure_lane": str(profile.get("failure_lane")),
        "secondary_stress_lane": str(profile.get("secondary_stress_lane")),
        "dominant_standard_lanes": list(profile.get("dominant_standard_lanes") or []),
        "shock_style": str(profile.get("shock_style")),
        "near_tie_band": str(profile.get("near_tie_band")),
        "scenario_mode": scenario_mode,
        "aggregate_top3": top3,
    }


def build_output_payload(
    package: Dict[str, Any],
    fm: Dict[str, Any],
    records: List[Dict[str, Any]],
    scenario_mode: str,
    profile: Dict[str, Any],
    derived_seed: int,
    applied_mechanisms: List[str],
    applied_events: List[Dict[str, Any]],
    instance_id: str,
    entity: Dict[str, Any],
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    theme_id = str(theme.get("theme_id") or package.get("theme_package_id") or "bar_unknown")
    story = build_story_metadata(profile, scenario_mode, records, fm, entity)
    for r in records:
        r.pop("_grid", None)

    mp = (package.get("theme_spec") or {}).get("metric_pairs") or {}
    metric_list: List[str] = []
    if isinstance(mp.get("default"), dict):
        metric_list.extend(mp["default"].get("metrics") or [])
    for alt in mp.get("alternatives") or []:
        if isinstance(alt, dict):
            metric_list.extend(alt.get("metrics") or [])
    field_roles = {
        "category_field": fm["category_field"],
        "value_field": fm["value_field"],
        "group_by_field": fm["group_by_field"],
        "metrics": list(dict.fromkeys(metric_list)),
    }
    out: Dict[str, Any] = {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or "bar"),
        "chart_slug": str(package.get("theme_package_id") or theme_id),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(derived_seed),
        "variation_profile": {
            "preferred_modes": list(profile.get("preferred_modes") or []),
            "failure_lane": profile.get("failure_lane"),
            "secondary_stress_lane": profile.get("secondary_stress_lane"),
            "shock_style": profile.get("shock_style"),
            "near_tie_band": profile.get("near_tie_band"),
            "html_layout_bias": profile.get("html_layout_bias"),
            "event_strength": profile.get("event_strength"),
        },
        "applied_mechanisms": applied_mechanisms,
        "applied_events": applied_events,
        "field_roles": field_roles,
        "story_metadata": story,
        "payload": {"kind": "tabular", "records": records},
    }
    tt = theme.get("title")
    if tt:
        out["title"] = str(tt)
    return out


_JSON_COMPACT_SEP = (",", ":")


def write_bar_dataset_json(path: Path, payload: Dict[str, Any]) -> None:
    """顶层字段链紧凑；payload.records 内一条记录一行，便于浏览且仍为合法 JSON。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    pl = payload.get("payload") or {}
    records = pl.get("records")
    if not isinstance(records, list):
        with path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=_JSON_COMPACT_SEP)
        return
    meta = {k: v for k, v in payload.items() if k != "payload"}
    kind = pl.get("kind", "tabular")
    with path.open("w", encoding="utf-8") as f:
        f.write("{")
        first = True
        for key, val in meta.items():
            if not first:
                f.write(",")
            first = False
            f.write(json.dumps(key, ensure_ascii=False))
            f.write(":")
            f.write(json.dumps(val, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
        f.write(',"payload":{"kind":')
        f.write(json.dumps(kind, ensure_ascii=False))
        f.write(',"records":[\n')
        last = len(records) - 1
        for i, row in enumerate(records):
            f.write(json.dumps(row, ensure_ascii=False, separators=_JSON_COMPACT_SEP))
            if i != last:
                f.write(",")
            f.write("\n")
        f.write("]}}\n")
def build_seed_json_filename(theme_slug: str, seed_id: str, fallback_ordinal: int) -> str:
    sid = str(seed_id or "").strip()
    m = re.match(r"^seed_?(\d+)$", sid, re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    if sid:
        safe = re.sub(r"[^a-zA-Z0-9]+", "_", sid).strip("_")
        return f"{theme_slug}_{safe}.json"
    return f"{theme_slug}_seed{fallback_ordinal:02d}.json"


def generate_one_dataset(
    package: Dict[str, Any],
    base_seed: int,
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 12,
) -> Dict[str, Any]:
    theme_spec = package.get("theme_spec") or {}
    constraints = parse_constraints(theme_spec)
    fm = build_field_maps(constraints, theme_spec)
    if not fm["suppliers"]:
        raise RuntimeError("could not resolve supplier enumeration from package")
    entity = build_entity_profiles(fm, theme_spec)
    sampling = theme_spec.get("sampling_policy") or {}
    seed_offset = int(profile.get("seed_offset") or 0)
    derived_seed = int(base_seed) + seed_offset

    last_err: Optional[Exception] = None
    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 9973)
        scenario_mode = select_scenario_mode(rng, sampling, profile)
        lanes = list(fm["categorical"].get(fm["group_by_field"], []))
        records = generate_base_records(rng, fm, entity, scenario_mode, profile, lanes)
        mech = apply_mechanisms(rng, records, fm, entity, scenario_mode, profile)
        events = apply_events(rng, records, fm, entity, scenario_mode, profile, theme_spec)
        enforce_rank_constraints(records, fm, entity, profile, theme_spec, rng)
        recompute_derived_fields(records, fm)
        story = build_story_metadata(profile, scenario_mode, records, fm, entity)
        errs = validate_single_dataset(records, fm, entity, profile, story)
        if errs:
            last_err = RuntimeError("; ".join(errs))
            continue
        instance_id = f"{entity['visible_leader'][:11]}_{package.get('theme_package_id','bar')}_{int(instance_index):04d}"
        payload = build_output_payload(
            package,
            fm,
            records,
            scenario_mode,
            profile,
            derived_seed,
            mech,
            events,
            instance_id,
            entity,
        )
        return payload

    raise RuntimeError(
        f"failed after {max_attempts} attempts for profile {profile.get('seed_id')}: {last_err}"
    )


def default_profiles_if_needed(theme_spec: Dict[str, Any], count: int) -> List[Dict[str, Any]]:
    _, _, n, _, profs = resolve_seed_profiles(theme_spec)
    if profs:
        return profs
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument(
        "--count",
        type=int,
        default=None,
        help=f"生成条数（默认取 package 内 default_seed_count，即 {BAR_01_DEFAULT_SEED_BUNDLE}）；单条时可传 --count 1",
    )
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else resolve_default_package_json(root)
    package = load_spec(pkg_path)
    theme_spec = package.get("theme_spec") or {}
    _, base_default, plan_count, _, profiles = resolve_seed_profiles(theme_spec)
    gen_n = int(args.count) if args.count is not None else (int(plan_count) or BAR_01_DEFAULT_SEED_BUNDLE)
    gen_n = max(1, gen_n)
    base_seed = int(args.seed) if args.seed is not None else base_default

    out_arg = args.output
    data_dir = root / "outputs" / "data_json"
    theme_slug = str(package.get("theme_package_id") or "bar")
    out_arg_path = Path(out_arg) if out_arg else None

    if args.seed_plan:
        run_profiles = profiles or default_profiles_if_needed(theme_spec, plan_count)
        if not run_profiles:
            raise RuntimeError("seed-plan requested but no seed_profiles in package")
        n = min(len(run_profiles), int(plan_count)) if plan_count else len(run_profiles)
        run_profiles = run_profiles[: max(1, n)]
    else:
        if profiles:
            run_profiles = [profiles[int(args.instance_index) % len(profiles)]]
        else:
            run_profiles = [{}]

    multi = args.seed_plan or gen_n > 1
    if multi:
        if out_arg_path is not None:
            out_dir = out_arg_path.parent if out_arg_path.suffix.lower() == ".json" else out_arg_path
        else:
            out_dir = data_dir
        out_dir.mkdir(parents=True, exist_ok=True)

    gen_count = len(run_profiles) if args.seed_plan else gen_n

    for i in range(gen_count):
        prof = run_profiles[i] if args.seed_plan else (profiles[i % len(profiles)] if profiles else {})
        if not prof:
            prof = {
                "seed_id": f"seed_{i+1:02d}",
                "seed_offset": i * 17,
                "preferred_modes": list((theme_spec.get("sampling_policy") or {}).get("scenario_modes") or ["baseline_ranking"])[
                    :2
                ],
                "dominant_standard_lanes": ["standard_contracted", "standard_replenishment"],
                "failure_lane": ["rush_expedited", "rush_hotlist", "rush_shortfall"][i % 3],
                "secondary_stress_lane": "rush_hotlist",
                "shock_style": ["sharp_local_failure", "broad_rush_decline", "acceptance_rate_collapse"][i % 3],
                "event_strength": ["off", "mild", "strong"][i % 3],
                "near_tie_band": ["aggregate_top5", "mid_tier_cluster", "rush_top5"][i % 3],
                "html_layout_bias": ["grouped", "sorted"][i % 2],
            }
        idx = int(args.instance_index) + i
        payload = generate_one_dataset(package, base_seed, prof, idx)
        fname = build_seed_json_filename(theme_slug, str(prof.get("seed_id", "")), idx + 1)

        if multi:
            target = out_dir / fname
        else:
            if out_arg_path is not None:
                if out_arg_path.suffix.lower() == ".json":
                    target = out_arg_path
                else:
                    out_arg_path.mkdir(parents=True, exist_ok=True)
                    target = out_arg_path / fname
            else:
                data_dir.mkdir(parents=True, exist_ok=True)
                target = data_dir / fname

        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing to overwrite: {target}")
        write_bar_dataset_json(target, payload)


if __name__ == "__main__":
    main()
