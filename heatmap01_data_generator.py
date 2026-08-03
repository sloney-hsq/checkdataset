#!/usr/bin/env python3
# heatmap_01 — package-driven heatmap tabular data (stdlib only; tutor weekend failure narrative).

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_JSON_COMPACT_SEP = (",", ":")

THEME_SLUG = "heatmap_01"
PACKAGE_NAME = "zzz_heatmap_01_package_re.json"

TEAMS: Tuple[str, ...] = (
    "juniper",
    "oak",
    "pine",
    "cedar",
    "birch",
    "willow",
    "ash",
    "maple",
    "elm",
    "spruce",
    "fir",
    "redwood",
    "sequoia",
    "cypress",
    "magnolia",
    "dogwood",
    "hawthorn",
    "sycamore",
    "poplar",
    "walnut",
    "chestnut",
    "hickory",
    "beech",
    "alder",
    "aspen",
    "cottonwood",
    "locust",
    "mulberry",
)


def load_spec(package_path: Path) -> Dict[str, Any]:
    if not package_path.is_file():
        raise FileNotFoundError(f"package json not found: {package_path}")
    with package_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def build_slot_names() -> List[str]:
    """32 slots: Fri 18:00–23:30 (12) + Sat 00:00–Sat 09:30 (20)."""
    out: List[str] = []
    for h in range(18, 24):
        for m in (0, 30):
            if h == 23 and m == 30:
                break
            out.append(f"slot_fri_{h:02d}_{m:02d}")
    t = 0
    while len(out) < 32:
        h, m = divmod(t, 60)
        out.append(f"slot_sat_{h:02d}_{m:02d}")
        t += 30
    return out[:32]


SLOT_NAMES = build_slot_names()
SLOT_INDEX: Dict[str, int] = {s: i + 1 for i, s in enumerate(SLOT_NAMES)}
WEEKEND_IDX = {i for i in range(1, 13)}


def weighted_row_mean(rows: List[Dict[str, Any]], team: str, field: str) -> float:
    num = 0.0
    den = 0.0
    for r in rows:
        if r.get("tutor_team") != team:
            continue
        w = float(r.get("session_volume") or 0)
        v = float(r.get(field) or 0)
        num += v * w
        den += w
    return num / den if den > 0 else 0.0


def unweighted_row_mean(rows: List[Dict[str, Any]], team: str, field: str) -> float:
    vals = [float(r.get(field) or 0) for r in rows if r.get("tutor_team") == team]
    return sum(vals) / len(vals) if vals else 0.0


def row_variance(rows: List[Dict[str, Any]], team: str, field: str) -> float:
    vals = [float(r.get(field) or 0) for r in rows if r.get("tutor_team") == team]
    if len(vals) < 2:
        return 0.0
    m = sum(vals) / len(vals)
    return sum((x - m) ** 2 for x in vals) / len(vals)


def weekend_weighted_mean(rows: List[Dict[str, Any]], team: str, field: str) -> float:
    num = 0.0
    den = 0.0
    for r in rows:
        if r.get("tutor_team") != team:
            continue
        si = int(r.get("slot_index") or 0)
        if si not in WEEKEND_IDX:
            continue
        w = float(r.get("session_volume") or 0)
        v = float(r.get(field) or 0)
        num += v * w
        den += w
    return num / den if den > 0 else 0.0


def weekend_volume_share(rows: List[Dict[str, Any]], team: str) -> float:
    tw = 0.0
    tot = 0.0
    for r in rows:
        if r.get("tutor_team") != team:
            continue
        v = float(r.get("session_volume") or 0)
        tot += v
        si = int(r.get("slot_index") or 0)
        if si in WEEKEND_IDX:
            tw += v
    return tw / tot if tot > 0 else 0.0


def juniper_consecutive_high(rows: List[Dict[str, Any]], threshold: float) -> int:
    """Longest consecutive weekend slots (1-12) with juniper wait > threshold."""
    by_idx: Dict[int, float] = {}
    for r in rows:
        if r.get("tutor_team") != "juniper":
            continue
        si = int(r.get("slot_index") or 0)
        if si in WEEKEND_IDX:
            by_idx[si] = float(r.get("average_wait_minutes") or 0)
    best = 0
    cur = 0
    for si in range(1, 13):
        if by_idx.get(si, 0) > threshold:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def select_scenario_mode(
    rng: random.Random,
    priors: Dict[str, float],
    preferred: Sequence[str],
) -> str:
    keys = list(priors.keys())
    if not keys:
        return "baseline_matrix_structure"
    if preferred:
        for p in preferred:
            if p in priors:
                return p
    ws = [max(1e-9, float(priors.get(k, 0.1))) for k in keys]
    t = sum(ws)
    r = rng.random() * t
    acc = 0.0
    for k, w in zip(keys, ws):
        acc += w
        if r <= acc:
            return k
    return keys[-1]


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    enh = package.get("generator_enhancement_contract") or {}
    sp = enh.get("seed_protocol") or {}
    rec = [int(x) for x in (sp.get("recommended_seed_list") or [])]
    ts0 = package.get("theme_spec") or {}
    sp0 = ts0.get("sampling_policy") or {}
    modes = list(sp0.get("scenario_modes") or []) if isinstance(sp0, dict) else []
    profiles: List[Dict[str, Any]] = []
    for i, dv in enumerate(rec):
        prof = {
            "seed_id": f"seed{i + 1:02d}",
            "derived_seed_value": dv,
            "preferred_modes": [
                modes[i % len(modes)] if modes else "baseline_matrix_structure",
                modes[(i + 2) % len(modes)] if len(modes) > 1 else "block_pattern",
            ],
            "hotspot_profile": ["solid_block", "split_block", "scattered_high"][i % 3],
            "banding_profile": ["strong_column_bands", "strong_row_bands", "no_bands"][i % 3],
        }
        profiles.append(prof)
    if not profiles:
        for i in range(10):
            profiles.append(
                {
                    "seed_id": f"seed{i + 1:02d}",
                    "derived_seed_value": 101 + i * 97,
                    "preferred_modes": ["baseline_matrix_structure"],
                    "hotspot_profile": "solid_block",
                    "banding_profile": "no_bands",
                }
            )
    return profiles


def season_labels() -> Dict[str, str]:
    return {
        "pre_exam": "Pre-exam",
        "exam_peak": "Exam peak",
        "post_exam": "Post-exam",
    }


def policy_labels() -> Dict[str, str]:
    return {"standard": "Standard staffing", "senior_weekday_priority": "Senior weekday priority"}


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def generate_matrix(
    rng: random.Random,
    scenario_mode: str,
    profile: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """896 rows; rankings use volume-weighted means."""
    hotspot_style = str(profile.get("hotspot_profile") or "solid_block")
    records: List[Dict[str, Any]] = []

    # Weekend block indices for juniper (always within 1-12), length >= 9
    block_start = rng.randint(1, 4)
    block_len = rng.randint(9, 12)
    hot_indices = list(range(block_start, min(13, block_start + block_len)))

    if hotspot_style == "split_block":
        a = list(range(block_start, min(13, block_start + max(5, block_len // 2))))
        b = list(range(min(8, 12), 13))
        hot_indices = sorted(set(a + b))
        hot_indices = [i for i in hot_indices if 1 <= i <= 12]
        while len(hot_indices) < 9:
            hot_indices.append(rng.randint(1, 12))
        hot_indices = sorted(set(hot_indices))
    elif hotspot_style == "scattered_high":
        hot_indices = [i for i in range(1, 13) if i % 2 == (rng.randint(0, 1))]
        while len(hot_indices) < 9:
            hot_indices.append(rng.randint(1, 12))
        hot_indices = sorted(set(hot_indices))

    peak_slot = rng.choice(hot_indices)

    for team in TEAMS:
        for slot in SLOT_NAMES:
            si = SLOT_INDEX[slot]
            is_weekend = si in WEEKEND_IDX
            is_hot = team == "juniper" and si in hot_indices

            if team == "oak":
                aw = rng.uniform(4.5, 10.5)
                vol = rng.uniform(55, 130)
                lws = clamp(rng.uniform(0.05, 0.22), 0.01, 0.85)
            elif team == "juniper":
                if is_hot:
                    aw = rng.uniform(27.0, 41.0)
                    if scenario_mode in ("optional_event_perturbation", "block_pattern") and rng.random() < 0.75:
                        pol = "senior_weekday_priority"
                    else:
                        pol = "standard"
                    vol = rng.uniform(6, 22)
                    lws = clamp(rng.uniform(0.58, 0.82), 0.01, 0.85)
                else:
                    aw = rng.uniform(0.8, 3.8)
                    pol = "standard"
                    vol = rng.uniform(140, 280)
                    lws = clamp(rng.uniform(0.02, 0.12), 0.01, 0.85)
            else:
                base = rng.uniform(6.0, 16.0)
                if is_weekend:
                    aw = base + rng.uniform(0, 8)
                else:
                    aw = base * rng.uniform(0.7, 1.1)
                vol = rng.uniform(25, 180)
                lws = clamp(rng.uniform(0.12, 0.45), 0.01, 0.85)
                pol = "standard"

            if scenario_mode == "local_hotspot" and team not in ("juniper", "oak") and rng.random() < 0.08:
                aw += rng.uniform(5, 12)

            aw = clamp(aw, 0.5, 45.0)

            if rng.random() < 0.55 and si in WEEKEND_IDX:
                phase = "exam_peak"
            elif rng.random() < 0.35:
                phase = "pre_exam"
            else:
                phase = "post_exam"

            if team == "juniper" and is_hot and phase == "exam_peak":
                aw *= rng.uniform(1.08, 1.18)
                aw = clamp(aw, 0.5, 45.0)

            sl = season_labels()
            pl = policy_labels()
            pol_use = pol if team == "juniper" and is_hot else "standard"
            row = {
                "tutor_team": team,
                "session_slot": slot,
                "slot_index": si,
                "average_wait_minutes": round(aw, 3),
                "long_wait_share": round(lws, 4),
                "session_volume": int(round(vol)),
                "season_phase": phase,
                "staffing_policy": pol_use,
                "season_phase_label": sl.get(phase, phase),
                "staffing_policy_label": pl.get(pol_use, "Standard staffing"),
            }
            records.append(row)

    # Align narrative: high weekend waits for juniper use senior_weekday_priority when above threshold
    plab = policy_labels()
    for r in records:
        if r.get("tutor_team") != "juniper":
            continue
        si = int(r.get("slot_index") or 0)
        if si in WEEKEND_IDX and float(r.get("average_wait_minutes") or 0) > 26.0:
            r["staffing_policy"] = "senior_weekday_priority"
            r["staffing_policy_label"] = plab["senior_weekday_priority"]

    # Force oak hard cap
    for r in records:
        if r.get("tutor_team") == "oak":
            r["average_wait_minutes"] = min(float(r["average_wait_minutes"]), 12.0)

    # Ensure juniper weekend share volume < 40%
    for r in records:
        if r.get("tutor_team") != "juniper":
            continue
        si = int(r.get("slot_index") or 0)
        if si in WEEKEND_IDX:
            r["session_volume"] = int(max(5, min(320, r["session_volume"] // 2 + rng.randint(4, 18))))
        else:
            r["session_volume"] = int(max(5, min(320, r["session_volume"] + rng.randint(40, 120))))

    # Stronger weekday pull for juniper
    for r in records:
        if r.get("tutor_team") != "juniper":
            continue
        si = int(r.get("slot_index") or 0)
        if si not in WEEKEND_IDX:
            r["average_wait_minutes"] = round(clamp(float(r["average_wait_minutes"]) * rng.uniform(0.85, 0.98), 0.5, 45.0), 3)

    return records


def recompute_derived(records: List[Dict[str, Any]]) -> None:
    oak_by_slot: Dict[str, float] = {}
    for r in records:
        if r.get("tutor_team") == "oak":
            oak_by_slot[str(r.get("session_slot"))] = float(r.get("average_wait_minutes") or 0)

    slot_max: Dict[str, float] = {}
    for r in records:
        s = str(r.get("session_slot"))
        slot_max[s] = max(slot_max.get(s, 0.0), float(r.get("average_wait_minutes") or 0))

    team_mean: Dict[str, float] = {}
    for t in TEAMS:
        team_mean[t] = unweighted_row_mean(records, t, "average_wait_minutes")

    for r in records:
        team = str(r.get("tutor_team"))
        slot = str(r.get("session_slot"))
        aw = float(r.get("average_wait_minutes") or 0)
        same_slot = [x for x in records if str(x.get("session_slot")) == slot]
        same_slot.sort(key=lambda x: float(x.get("average_wait_minutes") or 0), reverse=True)
        rank = 1 + next((i for i, x in enumerate(same_slot) if x.get("tutor_team") == team), 0)
        mx = slot_max.get(slot, 1.0) or 1.0
        pct = (aw / mx * 100.0) if mx > 0 else 0.0
        gap = aw - oak_by_slot.get(slot, aw)
        si = int(r.get("slot_index") or 0)
        pol = str(r.get("staffing_policy") or "")
        r["rank_in_slot"] = rank
        r["vs_team_avg"] = round(aw - team_mean.get(team, aw), 4)
        r["pct_of_slot_max"] = round(pct, 3)
        r["gap_to_oak"] = round(gap, 4)
        r["hotspot_flag"] = bool(
            team == "juniper" and si <= 12 and pol == "senior_weekday_priority" and aw > 25.0
        )
        r["coldspot_flag"] = bool(team == "oak" and aw < 8.0)
        r["transition_band_flag"] = si in (12, 13)


def validate(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    teams = list(TEAMS)
    gw = {t: weighted_row_mean(records, t, "average_wait_minutes") for t in teams}
    ww = {t: weekend_weighted_mean(records, t, "average_wait_minutes") for t in teams}

    leader = min(gw, key=lambda k: gw[k])
    if leader != "juniper":
        errs.append(f"global weighted leader expected juniper, got {leader} {gw}")

    worst_wk = max(ww, key=lambda k: ww[k])
    if worst_wk != "juniper":
        errs.append(f"weekend weighted worst expected juniper, got {worst_wk} {ww}")

    variances = {t: row_variance(records, t, "average_wait_minutes") for t in teams}
    best_var = min(variances, key=lambda k: variances[k])
    if best_var != "oak":
        errs.append(f"lowest variance expected oak, got {best_var} {variances}")

    for r in records:
        if r.get("tutor_team") == "oak" and float(r.get("average_wait_minutes") or 0) > 12.0:
            errs.append("oak exceeds 12 minutes in a cell")
            break

    if weekend_volume_share(records, "juniper") >= 0.40 + 1e-6:
        errs.append("juniper weekend volume share must stay below 40%")

    if juniper_consecutive_high(records, 25.0) < 9:
        errs.append("juniper needs >=9 consecutive weekend slots above 25 minutes")

    for f in ("average_wait_minutes", "long_wait_share", "session_volume"):
        for r in records:
            v = r.get(f)
            if v is None:
                errs.append(f"missing {f}")
                return errs
    return errs


def tune_for_constraints(
    rng: random.Random,
    records: List[Dict[str, Any]],
    max_passes: int = 12,
) -> None:
    """Light nudges so validation passes without destroying narrative."""
    for _ in range(max_passes):
        errs = validate(records)
        if not errs:
            return
        gw = {t: weighted_row_mean(records, t, "average_wait_minutes") for t in TEAMS}
        if min(gw, key=lambda k: gw[k]) != "juniper":
            for r in records:
                if r.get("tutor_team") == "juniper":
                    si = int(r.get("slot_index") or 0)
                    if si not in WEEKEND_IDX:
                        r["average_wait_minutes"] = round(
                            clamp(float(r["average_wait_minutes"]) * 0.92, 0.5, 45.0), 3
                        )
                        r["session_volume"] = int(min(320, int(r["session_volume"]) + rng.randint(10, 40)))
        ww = {t: weekend_weighted_mean(records, t, "average_wait_minutes") for t in TEAMS}
        if max(ww, key=lambda k: ww[k]) != "juniper":
            for r in records:
                if r.get("tutor_team") == "juniper":
                    si = int(r.get("slot_index") or 0)
                    if si in WEEKEND_IDX:
                        r["average_wait_minutes"] = round(
                            clamp(float(r["average_wait_minutes"]) + rng.uniform(1.5, 4.0), 0.5, 45.0), 3
                        )
                        r["long_wait_share"] = round(
                            clamp(float(r["long_wait_share"]) + 0.04, 0.01, 0.85), 4
                        )
        if row_variance(records, "oak", "average_wait_minutes") > row_variance(
            records, "pine", "average_wait_minutes"
        ):
            for r in records:
                if r.get("tutor_team") == "oak":
                    r["average_wait_minutes"] = round(
                        float(r["average_wait_minutes"]) * rng.uniform(0.97, 1.03), 3
                    )
        if weekend_volume_share(records, "juniper") >= 0.40:
            for r in records:
                if r.get("tutor_team") == "juniper":
                    si = int(r.get("slot_index") or 0)
                    if si in WEEKEND_IDX:
                        r["session_volume"] = max(5, int(r["session_volume"]) - rng.randint(2, 8))
                    else:
                        r["session_volume"] = min(320, int(r["session_volume"]) + rng.randint(15, 45))
        if juniper_consecutive_high(records, 25.0) < 9:
            for r in records:
                if r.get("tutor_team") == "juniper":
                    si = int(r.get("slot_index") or 0)
                    if 2 <= si <= 10:
                        r["average_wait_minutes"] = round(
                            clamp(float(r["average_wait_minutes"]) + 3.0, 26.0, 42.0), 3
                        )
    recompute_derived(records)


def build_story_metadata(
    records: List[Dict[str, Any]],
    scenario_mode: str,
    profile: Dict[str, Any],
) -> Dict[str, Any]:
    j_peak = max(
        (r for r in records if r.get("tutor_team") == "juniper" and int(r.get("slot_index") or 0) in WEEKEND_IDX),
        key=lambda r: float(r.get("average_wait_minutes") or 0),
        default={},
    )
    j_wk_lws = weekend_weighted_mean(records, "juniper", "long_wait_share")
    o_wk_lws = weekend_weighted_mean(records, "oak", "long_wait_share")
    return {
        "scenario_mode": scenario_mode,
        "visible_leader_team": "juniper",
        "hidden_consistent_team": "oak",
        "global_weighted_mean_juniper": round(weighted_row_mean(records, "juniper", "average_wait_minutes"), 4),
        "weekend_weighted_mean_juniper": round(weekend_weighted_mean(records, "juniper", "average_wait_minutes"), 4),
        "weekend_weighted_mean_oak": round(weekend_weighted_mean(records, "oak", "average_wait_minutes"), 4),
        "weekend_long_wait_share_juniper": round(j_wk_lws, 4),
        "weekend_long_wait_share_oak": round(o_wk_lws, 4),
        "juniper_peak_slot": str(j_peak.get("session_slot") or ""),
        "juniper_peak_wait": round(float(j_peak.get("average_wait_minutes") or 0), 2),
        "ranking_note": "Global leader uses volume-weighted row means; weekend view uses slots 1-12 only.",
        "hotspot_profile": profile.get("hotspot_profile"),
        "banding_profile": profile.get("banding_profile"),
    }


def build_output_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    scenario_mode: str,
    profile: Dict[str, Any],
    derived_seed: int,
    instance_id: str,
    story: Dict[str, Any],
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    # 与目录名 / LLM_question_v5 的 compact 输出一致：heatmap_01 → heatmap01_qa.json
    theme_id = str(package.get("theme_package_id") or THEME_SLUG)
    ts = package.get("theme_spec") or {}
    mp = ts.get("metric_pairs") or {}
    metric_list: List[str] = []
    if isinstance(mp.get("default"), dict):
        metric_list.extend(mp["default"].get("metrics") or [])
    for alt in mp.get("alternatives") or []:
        if isinstance(alt, dict):
            metric_list.extend(alt.get("metrics") or [])
    field_roles = {
        "x": "session_slot",
        "y": "tutor_team",
        "value": "average_wait_minutes",
        "metrics": list(dict.fromkeys(metric_list)),
        "tooltip_contract": ts.get("tooltip_contract"),
    }
    title = str(theme.get("title") or "")
    return {
        "title": title,
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or "heatmap"),
        "chart_slug": THEME_SLUG,
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id", "")),
        "derived_seed": int(derived_seed),
        "variation_profile": {
            "preferred_modes": list(profile.get("preferred_modes") or []),
            "hotspot_profile": profile.get("hotspot_profile"),
            "banding_profile": profile.get("banding_profile"),
        },
        "applied_mechanisms": ["hotspot_patch", "block_structure", "local_global_reversal"],
        "applied_events": [{"name": "senior_weekday_priority_policy", "phase": "exam_peak"}],
        "field_roles": field_roles,
        "chart_config": {
            "metric_fields": ["average_wait_minutes", "long_wait_share"],
            "filter_field": "season_phase",
        },
        "story_metadata": story,
        "payload": {"kind": "tabular", "records": records},
    }


def write_dataset_json(path: Path, payload: Dict[str, Any]) -> None:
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


def build_seed_filename(seed_id: str, ordinal: int) -> str:
    sid = str(seed_id or "").strip()
    m = re.match(r"^seed_?(\d+)$", sid, re.I)
    if m:
        return f"{THEME_SLUG}_seed{int(m.group(1)):02d}.json"
    return f"{THEME_SLUG}_seed{ordinal:02d}.json"


def generate_one(
    package: Dict[str, Any],
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 16,
) -> Dict[str, Any]:
    theme_spec = package.get("theme_spec") or {}
    sampling = theme_spec.get("sampling_policy") or {}
    priors = dict((sampling.get("mode_priors") or {}))
    derived_seed = int(profile.get("derived_seed_value") or (101 + instance_index * 17))
    last_err: Optional[str] = None

    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 7919)
        scenario_mode = select_scenario_mode(
            rng,
            priors,
            tuple(profile.get("preferred_modes") or ()),
        )
        records = generate_matrix(rng, scenario_mode, profile)
        tune_for_constraints(rng, records)
        recompute_derived(records)
        errs = validate(records)
        if errs:
            last_err = "; ".join(errs)
            continue
        story = build_story_metadata(records, scenario_mode, profile)
        instance_id = f"{THEME_SLUG}_{profile.get('seed_id', 's')}_{instance_index:04d}"
        payload = build_output_payload(
            package,
            records,
            scenario_mode,
            profile,
            derived_seed,
            instance_id,
            story,
        )
        return payload

    raise RuntimeError(f"failed after {max_attempts} attempts: {last_err}")


def main() -> None:
    ap = argparse.ArgumentParser(description="heatmap_01 tabular generator")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / PACKAGE_NAME
    package = load_spec(pkg_path)
    profiles = build_seed_profiles(package)

    base_seed = int(args.seed) if args.seed is not None else int(
        (package.get("generator_enhancement_contract") or {})
        .get("seed_protocol", {})
        .get("recommended_seed_list", [101])[0]
    )

    if args.seed_plan:
        run_profiles = profiles
    else:
        n = max(1, int(args.count))
        run_profiles = profiles[:n] if len(profiles) >= n else profiles
        if len(run_profiles) < n:
            for i in range(len(run_profiles), n):
                run_profiles.append(profiles[i % len(profiles)])

    out_arg = Path(args.output) if args.output else None
    out_dir = root / "outputs" / "data_json"
    if out_arg is not None:
        out_dir = out_arg if out_arg.suffix.lower() != ".json" else out_arg.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    gen_count = len(run_profiles) if args.seed_plan else max(1, int(args.count))

    for i in range(gen_count):
        prof = run_profiles[i] if i < len(run_profiles) else run_profiles[-1]
        if args.seed is not None:
            prof = dict(prof)
            prof["derived_seed_value"] = base_seed + i * 31
        idx = int(args.instance_index) + i
        payload = generate_one(package, prof, idx)
        fname = build_seed_filename(str(prof.get("seed_id", "")), idx + 1)
        target = out_dir / fname
        if out_arg and not args.seed_plan and gen_count == 1 and out_arg.suffix.lower() == ".json":
            target = out_arg
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing to overwrite: {target}")
        write_dataset_json(target, payload)
        print(f"[ok] wrote {target.resolve()}")


if __name__ == "__main__":
    main()
