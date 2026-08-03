#!/usr/bin/env python3
"""parallel_07 — package-driven parallel coordinates data (stdlib only)."""

from __future__ import annotations

import argparse
import bisect
import json
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_JSON_COMPACT_SEP = (",", ":")

THEME_SLUG = "parallel_07"
CHART_TYPE = "parallel"

# Campaign/config × 3 incident stages → total records in [120, 150].
CONFIG_COUNT_MIN = 40
CONFIG_COUNT_MAX = 50

STAGES = ("before_incident", "during_incident", "after_incident")
STAGE_LABELS = {
    "before_incident": "Before Incident",
    "during_incident": "During Incident",
    "after_incident": "After Incident",
}

STRATEGIES: Tuple[str, ...] = (
    "organic_push",
    "provocative_thumbnail",
    "influencer_collab",
    "cross_platform_boost",
    "email_blast",
    "homepage_feature",
)

GENRES: Tuple[str, ...] = (
    "gaming",
    "lifestyle",
    "tech_review",
    "comedy",
    "education",
    "music",
    "fitness",
    "cooking",
    "travel",
    "fashion",
)

DIMENSION_KEYS: List[str] = [
    "completion_rate",
    "subscription_lift",
    "ad_yield",
    "moderation_flags",
    "repeat_view_rate",
    "complaint_ratio",
    "creator_dependency",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "completion_rate", "label": "Completion Rate", "higher_is_better": True, "range": [45.0, 92.0]},
    {"key": "subscription_lift", "label": "Subscription Lift", "higher_is_better": True, "range": [2.1, 18.5]},
    {"key": "ad_yield", "label": "Ad Yield", "higher_is_better": True, "range": [0.8, 4.2]},
    {"key": "moderation_flags", "label": "Moderation Flags", "higher_is_better": False, "range": [0.0, 45.0]},
    {"key": "repeat_view_rate", "label": "Repeat View Rate", "higher_is_better": True, "range": [28.0, 78.0]},
    {"key": "complaint_ratio", "label": "Complaint Ratio", "higher_is_better": False, "range": [0.02, 3.8]},
    {"key": "creator_dependency", "label": "Creator Dependency", "higher_is_better": False, "range": [5.0, 85.0]},
]

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)
NUMERIC_RANGES = {m["key"]: tuple(m["range"]) for m in AXIS_META}

METRIC_DIRECTIONS = {
    "completion_rate": "Higher is better",
    "subscription_lift": "Higher is better",
    "ad_yield": "Higher is better",
    "moderation_flags": "Lower is better",
    "repeat_view_rate": "Higher is better",
    "complaint_ratio": "Lower is better",
    "creator_dependency": "Lower is better",
}


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def pick_strategy_counts(rng: random.Random) -> Dict[str, int]:
    total = rng.randint(CONFIG_COUNT_MIN, CONFIG_COUNT_MAX)
    n_pt = max(1, int(0.20 * total))
    n_op = max(1, int(0.30 * total))
    n_ic = max(1, int(0.25 * total))
    rest = total - n_pt - n_op - n_ic
    while rest < 3:
        if n_ic > 1:
            n_ic -= 1
            rest += 1
        elif n_op > 1:
            n_op -= 1
            rest += 1
        elif n_pt > 1:
            n_pt -= 1
            rest += 1
        else:
            break
    if rest < 3:
        rest = 3
    n_xb = rest // 3
    n_em = rest // 3
    n_hp = rest - n_xb - n_em
    s = n_pt + n_op + n_ic + n_xb + n_em + n_hp
    if s != total:
        n_op += total - s
    return {
        "provocative_thumbnail": n_pt,
        "organic_push": n_op,
        "influencer_collab": n_ic,
        "cross_platform_boost": n_xb,
        "email_blast": n_em,
        "homepage_feature": n_hp,
    }


def sample_genre(rng: random.Random) -> str:
    return rng.choice(GENRES)


def sample_base_metrics(rng: random.Random, strategy: str) -> Dict[str, float]:
    completion = rng.uniform(62.0, 88.0)
    sub_lift = rng.uniform(4.0, 14.0)
    ad_y = rng.uniform(1.2, 3.8)
    mod_flags = rng.uniform(2.0, 28.0)
    repeat_v = rng.uniform(38.0, 72.0)
    complaint = rng.uniform(0.15, 2.2)
    creator_dep = rng.uniform(18.0, 65.0)

    if strategy == "organic_push":
        completion = rng.uniform(72.0, 91.0)
        sub_lift = rng.uniform(6.0, 15.0)
        ad_y = rng.uniform(1.5, 3.2)
        mod_flags = rng.uniform(0.0, 12.0)
        repeat_v = rng.uniform(48.0, 76.0)
        complaint = rng.uniform(0.05, 1.1)
        creator_dep = rng.uniform(12.0, 48.0)

    elif strategy == "provocative_thumbnail":
        completion = rng.uniform(58.0, 86.0)
        sub_lift = rng.uniform(5.5, 17.0)
        ad_y = rng.uniform(2.6, 4.15)
        mod_flags = rng.uniform(8.0, 42.0)
        repeat_v = rng.uniform(32.0, 70.0)
        complaint = rng.uniform(0.8, 3.5)
        creator_dep = rng.uniform(45.0, 84.0)
        if ad_y > 3.5:
            complaint = rng.uniform(2.55, 3.75)

    elif strategy == "influencer_collab":
        completion = rng.uniform(68.0, 90.0)
        sub_lift = rng.uniform(11.0, 18.2)
        ad_y = rng.uniform(1.8, 3.6)
        mod_flags = rng.uniform(4.0, 22.0)
        repeat_v = rng.uniform(44.0, 76.0)
        complaint = rng.uniform(0.2, 2.0)
        creator_dep = rng.uniform(35.0, 78.0)

    elif strategy == "cross_platform_boost":
        completion = rng.uniform(60.0, 87.0)
        sub_lift = rng.uniform(5.0, 14.0)
        ad_y = rng.uniform(1.4, 3.4)
        mod_flags = rng.uniform(3.0, 30.0)
        repeat_v = rng.uniform(40.0, 74.0)
        complaint = rng.uniform(0.1, 2.4)
        creator_dep = rng.uniform(22.0, 70.0)

    elif strategy == "email_blast":
        completion = rng.uniform(55.0, 82.0)
        sub_lift = rng.uniform(3.5, 12.0)
        ad_y = rng.uniform(1.0, 2.9)
        mod_flags = rng.uniform(2.0, 25.0)
        repeat_v = rng.uniform(35.0, 68.0)
        complaint = rng.uniform(0.12, 2.0)
        creator_dep = rng.uniform(15.0, 58.0)

    else:
        completion = rng.uniform(58.0, 85.0)
        sub_lift = rng.uniform(4.0, 13.0)
        ad_y = rng.uniform(1.2, 3.1)
        mod_flags = rng.uniform(3.0, 28.0)
        repeat_v = rng.uniform(36.0, 71.0)
        complaint = rng.uniform(0.1, 2.1)
        creator_dep = rng.uniform(20.0, 62.0)
    return {
        "completion_rate": completion,
        "subscription_lift": sub_lift,
        "ad_yield": ad_y,
        "moderation_flags": mod_flags,
        "repeat_view_rate": repeat_v,
        "complaint_ratio": complaint,
        "creator_dependency": creator_dep,
    }


def apply_stage_transform(
    rng: random.Random,
    strategy: str,
    stage: str,
    scenario_mode: str,
    incident_amp: float,
    base: Dict[str, float],
) -> Dict[str, float]:
    out = dict(base)
    if stage == "during_incident":
        if strategy == "provocative_thumbnail":
            out["complaint_ratio"] *= 1.18 + 0.30 * incident_amp
            out["moderation_flags"] *= 1.10 + 0.24 * incident_amp
            out["completion_rate"] *= 0.96 - 0.02 * incident_amp
            out["repeat_view_rate"] *= 0.98 - 0.01 * incident_amp
        elif strategy == "organic_push":
            out["complaint_ratio"] *= 1.01 + 0.03 * incident_amp
            out["moderation_flags"] *= 1.01 + 0.02 * incident_amp
        elif strategy == "influencer_collab":
            out["creator_dependency"] *= 1.03 + 0.06 * incident_amp
        elif strategy == "cross_platform_boost":
            out["completion_rate"] *= 0.99
            out["subscription_lift"] *= 1.01 + 0.04 * incident_amp
        elif strategy == "email_blast":
            out["repeat_view_rate"] *= 0.97
        else:
            out["subscription_lift"] *= 1.01 + 0.03 * incident_amp
    elif stage == "after_incident":
        if strategy == "provocative_thumbnail":
            out["complaint_ratio"] *= 1.04 + 0.08 * incident_amp
            out["moderation_flags"] *= 1.03 + 0.06 * incident_amp
        elif strategy == "influencer_collab":
            out["creator_dependency"] *= 1.01 + 0.03 * incident_amp

    if scenario_mode == "optional_event_perturbation" and stage == "during_incident" and strategy == "provocative_thumbnail":
        out["complaint_ratio"] *= rng.uniform(1.04, 1.10 + 0.03 * incident_amp)
        out["moderation_flags"] *= rng.uniform(1.03, 1.08 + 0.02 * incident_amp)

    return out


def build_one_record(
    rng: random.Random,
    strategy: str,
    campaign_id: str,
    stage: str,
    scenario_mode: str,
    genre: str,
    incident_amp: float,
    base: Dict[str, float],
) -> Dict[str, Any]:
    raw = apply_stage_transform(rng, strategy, stage, scenario_mode, incident_amp, base)
    rec: Dict[str, Any] = {
        "campaign_id": campaign_id,
        "promotion_strategy": strategy,
        "content_genre": genre,
        "stage_code": stage,
        "stage_label": STAGE_LABELS[stage],
    }

    rec["completion_rate"] = round(clamp(raw["completion_rate"], *NUMERIC_RANGES["completion_rate"]), 2)
    rec["subscription_lift"] = round(clamp(raw["subscription_lift"], *NUMERIC_RANGES["subscription_lift"]), 2)
    rec["ad_yield"] = round(clamp(raw["ad_yield"], *NUMERIC_RANGES["ad_yield"]), 2)
    rec["moderation_flags"] = round(clamp(raw["moderation_flags"], *NUMERIC_RANGES["moderation_flags"]), 2)
    rec["repeat_view_rate"] = round(clamp(raw["repeat_view_rate"], *NUMERIC_RANGES["repeat_view_rate"]), 2)
    rec["complaint_ratio"] = round(clamp(raw["complaint_ratio"], *NUMERIC_RANGES["complaint_ratio"]), 2)
    rec["creator_dependency"] = round(clamp(raw["creator_dependency"], *NUMERIC_RANGES["creator_dependency"]), 2)

    rec["sparse_failure_mode"] = bool(
        strategy == "provocative_thumbnail"
        and rec["ad_yield"] > 3.2
        and rec["complaint_ratio"] > 2.0
        and rec["moderation_flags"] > 18.0
    )
    return rec


def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for key in DIMENSION_KEYS:
        global_values = sorted(float(r[key]) for r in records)
        n_g = len(global_values)
        for r in records:
            val = float(r[key])
            g_pct = bisect.bisect_right(global_values, val) / n_g * 100 if n_g else 0.0
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)


def build_records(
    rng: random.Random,
    theme_spec: Dict[str, Any],
    profile: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str]:
    scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))
    incident_amp = 0.35 + float(profile.get("event_strength_jitter", 0.0) or 0.0)
    incident_amp = clamp(incident_amp, 0.25, 1.15)

    counts = pick_strategy_counts(rng)
    records: List[Dict[str, Any]] = []
    idx = 0
    for strategy in STRATEGIES:
        n = counts.get(strategy, 0)
        for _ in range(n):
            idx += 1
            campaign_id = f"C_{idx:04d}"
            genre = sample_genre(rng)
            base = sample_base_metrics(rng, strategy)
            for stage in STAGES:
                records.append(
                    build_one_record(rng, strategy, campaign_id, stage, scenario_mode, genre, incident_amp, base)
                )

    enrich_percentiles(records)
    return records, scenario_mode


def pick_scenario_mode(rng: random.Random, theme_spec: Dict[str, Any]) -> str:
    sp = theme_spec.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or ["baseline_profile_comparison"])
    priors = sp.get("mode_priors") or {}
    if priors:
        items = [m for m in modes if m in priors]
        ws = [float(priors.get(m, 0.1)) for m in items]
        t = sum(ws) or 1.0
        u = rng.random() * t
        acc = 0.0
        for m, w in zip(items, ws):
            acc += w
            if u <= acc:
                return m
        return items[-1]
    return modes[rng.randrange(0, len(modes))]


def compute_story_metadata(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    sparse = [r for r in records if r.get("sparse_failure_mode")]
    pt = [r for r in records if r.get("promotion_strategy") == "provocative_thumbnail"]
    op = [r for r in records if r.get("promotion_strategy") == "organic_push"]

    def mean_key(rows: List[Dict[str, Any]], k: str) -> float:
        if not rows:
            return 0.0
        return float(statistics.fmean(float(x[k]) for x in rows))

    ad_by_strat = {s: mean_key([r for r in records if r.get("promotion_strategy") == s], "ad_yield") for s in STRATEGIES}
    visible_leader = max(ad_by_strat, key=lambda k: ad_by_strat[k]) if ad_by_strat else "provocative_thumbnail"

    comp_safety = {
        s: mean_key([r for r in records if r.get("promotion_strategy") == s], "complaint_ratio")
        + 0.02 * mean_key([r for r in records if r.get("promotion_strategy") == s], "moderation_flags")
        for s in STRATEGIES
    }
    hidden_safe = min(comp_safety, key=lambda k: comp_safety[k]) if comp_safety else "organic_push"

    return {
        "record_count": len(records),
        "config_count": len(records) // 3 if len(records) % 3 == 0 else 0,
        "sparse_failure_mode_count": len(sparse),
        "visible_leader_strategy": visible_leader,
        "hidden_safe_strategy": hidden_safe,
        "provocative_thumbnail_record_count": len(pt),
        "organic_push_record_count": len(op),
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n_rec = len(records)
    if n_rec % 3 != 0:
        errs.append(f"record_count {n_rec} not divisible by 3")
    n_cfg = n_rec // 3
    if n_cfg < CONFIG_COUNT_MIN or n_cfg > CONFIG_COUNT_MAX:
        errs.append(f"campaign/config count {n_cfg} not in [{CONFIG_COUNT_MIN}, {CONFIG_COUNT_MAX}]")

    ids = {}
    for r in records:
        cid = str(r.get("campaign_id", ""))
        ids[cid] = ids.get(cid, 0) + 1
    for cid, c in ids.items():
        if c != 3:
            errs.append(f"campaign_id {cid} appears {c} times (expected 3)")

    sparse = sum(1 for r in records if r.get("sparse_failure_mode"))
    if sparse < max(6, n_cfg // 18):
        errs.append(f"sparse_failure_mode records {sparse} too few for config_count {n_cfg}")

    for r in records:
        strat = str(r.get("promotion_strategy", ""))
        if strat == "organic_push" and float(r.get("moderation_flags", 0)) >= 15.0:
            errs.append(f"organic_push moderation_flags must be < 15: {r.get('campaign_id')}")
        if strat == "provocative_thumbnail" and float(r["ad_yield"]) > 3.5 and float(r["complaint_ratio"]) <= 2.5 + 1e-6:
            errs.append(f"derivation: provocative ad_yield>3.5 needs complaint>2.5: {r.get('campaign_id')}")

        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo or v > hi:
                errs.append(f"{r.get('campaign_id')} {k}={v} out of range")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "promotion_strategy"),
        "id_field": str(sc.get("id_field") or "campaign_id"),
        "dimension_fields": list(sc.get("dimensions") or DIMENSION_KEYS),
        "tooltip_contract": ts.get("tooltip_contract"),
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
    theme_id = str(theme.get("theme_id") or THEME_SLUG)
    title = str(theme.get("title") or "Parallel coordinates")
    scenario = str(theme.get("scenario") or "")
    tensions = list(theme.get("analysis_tensions") or [])

    variation_profile = {
        "seed_id": profile.get("seed_id"),
        "derived_seed": derived_seed,
        "scenario_mode": scenario_mode,
    }

    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": str(package.get("theme_package_id") or THEME_SLUG),
        "title": title,
        "scenario": scenario,
        "analysis_tensions": tensions,
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id", "")),
        "derived_seed": int(derived_seed),
        "variation_profile": variation_profile,
        "applied_mechanisms": [
            "cross_axis_tradeoff",
            "bottleneck_dimension",
            "subgroup_pathway_divergence",
            "minority_profile_signal",
        ],
        "applied_events": [
            {
                "type": "reputational_incident",
                "stage": "during_incident",
                "targets": ["provocative_thumbnail"],
            }
        ],
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "axis_meta": AXIS_META,
        "default_axis_order": DEFAULT_AXIS_ORDER,
        "metric_directions": METRIC_DIRECTIONS,
        "anchors": story,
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


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    sp0 = (package.get("theme_spec") or {}).get("sampling_policy") or {}
    modes = list(sp0.get("scenario_modes") or ["baseline_profile_comparison"])
    profiles: List[Dict[str, Any]] = []
    for i, ds in enumerate(seeds[: max(10, len(seeds))]):
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": ds,
                "scenario_mode": modes[i % len(modes)],
                "event_strength_jitter": (i % 7) * 0.07,
            }
        )
    return profiles[:10] if len(profiles) >= 10 else profiles


def build_seed_json_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    sid = str(seed_id or "").strip()
    m = re.match(r"^seed_?(\d+)$", sid, re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", sid).strip("_")
    if safe:
        return f"{theme_slug}_{safe}.json"
    return f"{theme_slug}_seed{ordinal:02d}.json"


def generate_one(
    package: Dict[str, Any],
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 32,
) -> Dict[str, Any]:
    derived_seed = int(profile.get("derived_seed") or 101)
    last_err: Optional[Exception] = None
    theme_spec = package.get("theme_spec") or {}

    for attempt in range(max_attempts):
        rng = random.Random(derived_seed + attempt * 9973)
        records, scenario_mode = build_records(rng, theme_spec, profile)
        story = compute_story_metadata(records)
        errs = validate_records(records)
        if errs:
            last_err = RuntimeError("; ".join(errs[:8]))
            continue

        slug = str(package.get("theme_package_id") or THEME_SLUG)
        instance_id = f"{slug}_{profile.get('seed_id', 's')}_{int(instance_index):04d}"
        return build_output_payload(
            package,
            records,
            scenario_mode,
            profile,
            derived_seed,
            instance_id,
            story,
        )

    raise RuntimeError(f"failed after {max_attempts} attempts: {last_err}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_07_package_re.json"
    package = load_spec(pkg_path)
    profiles = build_seed_profiles(package)

    base_seed = int(args.seed) if args.seed is not None else int(profiles[0].get("derived_seed") or 101)

    if args.seed_plan:
        run_profiles = profiles
    else:
        n = max(1, int(args.count))
        if n <= len(profiles):
            run_profiles = profiles[:n]
        else:
            run_profiles = []
            for i in range(n):
                p = dict(profiles[i % len(profiles)])
                p["seed_id"] = f"seed_{i+1:02d}"
                p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)

    out_arg = Path(args.output) if args.output else None
    theme_slug = str(package.get("theme_package_id") or THEME_SLUG)

    if args.seed_plan or int(args.count) > 1:
        out_dir = out_arg if out_arg and (out_arg.suffix.lower() != ".json") else root / "outputs" / "data_json"
        if out_arg and out_arg.suffix.lower() == ".json":
            out_dir = out_arg.parent
    else:
        out_dir = root / "outputs" / "data_json"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i, prof in enumerate(run_profiles):
        if args.seed_plan:
            prof = dict(prof)
            if args.seed is not None:
                prof["derived_seed"] = base_seed + i * 17
        idx = int(args.instance_index) + i
        payload = generate_one(package, prof, idx)
        fname = build_seed_json_filename(theme_slug, str(prof.get("seed_id", "")), idx + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing to overwrite: {target}")
        write_dataset_json(target, payload)
        print(f"[ok] wrote {target}")


if __name__ == "__main__":
    try:
        main()
    except FileExistsError as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
