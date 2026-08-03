#!/usr/bin/env python3
"""parallel_03 — package-driven parallel coordinates data (stdlib only)."""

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

THEME_SLUG = "parallel_03"
CHART_TYPE = "parallel"

# Total machine configs (each config produces one row per stage in STAGES → ×3 records; ~180–210 rows per seed, ~60–70 configs × 3).
CONFIG_COUNT_MIN = 60
CONFIG_COUNT_MAX = 70

FAMILIES: Tuple[str, ...] = ("alpha_actuator", "beta_actuator", "gamma_actuator")
FAMILY_PREFIX = {"alpha_actuator": "A", "beta_actuator": "B", "gamma_actuator": "G"}

STAGES = ("before_rush", "during_rush", "after_rush")
STAGE_LABELS = {
    "before_rush": "Before Rush",
    "during_rush": "During Rush",
    "after_rush": "After Rush",
}

# Order matches theme_spec.series_configuration.dimensions
DIMENSION_KEYS: List[str] = [
    "throughput",
    "film_usage",
    "seal_strength",
    "jam_rate",
    "energy_draw",
    "calibration_margin",
    "downtime_recovery",
    "changeover_time",
    "defect_rate",
]

AXIS_META: List[Dict[str, Any]] = [
    {"key": "throughput", "label": "Throughput", "higher_is_better": True, "range": [400.0, 1000.0]},
    {"key": "film_usage", "label": "Film Usage", "higher_is_better": False, "range": [0.8, 3.5]},
    {"key": "seal_strength", "label": "Seal Strength", "higher_is_better": True, "range": [65.0, 98.0]},
    {"key": "jam_rate", "label": "Jam Rate", "higher_is_better": False, "range": [0.1, 12.0]},
    {"key": "energy_draw", "label": "Energy Draw", "higher_is_better": False, "range": [15.0, 85.0]},
    {"key": "calibration_margin", "label": "Calibration Margin", "higher_is_better": True, "range": [2.0, 45.0]},
    {"key": "downtime_recovery", "label": "Downtime Recovery", "higher_is_better": True, "range": [5.0, 120.0]},
    {"key": "changeover_time", "label": "Changeover Time", "higher_is_better": False, "range": [8.0, 95.0]},
    {"key": "defect_rate", "label": "Defect Rate", "higher_is_better": False, "range": [0.05, 8.0]},
]

DEFAULT_AXIS_ORDER = list(DIMENSION_KEYS)
NUMERIC_RANGES = {m["key"]: tuple(m["range"]) for m in AXIS_META}

METRIC_DIRECTIONS = {
    "throughput": "Higher is better",
    "film_usage": "Lower is better",
    "seal_strength": "Higher is better",
    "jam_rate": "Lower is better",
    "energy_draw": "Lower is better",
    "calibration_margin": "Higher is better",
    "downtime_recovery": "Higher is better",
    "changeover_time": "Lower is better",
    "defect_rate": "Lower is better",
}


def load_spec(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package json not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def line_speed_band(tp: float) -> str:
    if tp < 550:
        return "low_speed"
    if tp < 820:
        return "mid_speed"
    return "high_speed"


def sample_base_throughput(family: str, rng: random.Random) -> float:
    if family == "alpha_actuator":
        u = rng.random()
        if u < 0.44:
            return rng.uniform(901.0, 998.0)
        if u < 0.78:
            return rng.uniform(680.0, 899.0)
        return rng.uniform(400.0, 720.0)
    if family == "beta_actuator":
        return rng.uniform(520.0, 980.0)
    return rng.uniform(450.0, 960.0)


def build_one_record(
    rng: random.Random,
    family: str,
    config_id: str,
    stage: str,
    base_tp: float,
    scenario_mode: str,
    rush_amp: float,
) -> Dict[str, Any]:
    tp = round(base_tp, 2)
    rec: Dict[str, Any] = {
        "config_id": config_id,
        "machine_family": family,
        "stage_code": stage,
        "stage_label": STAGE_LABELS[stage],
        "throughput": tp,
    }

    high_tp = tp > 900.0

    if family == "alpha_actuator":
        if high_tp:
            cal = rng.uniform(2.0, 13.5)
            jam = rng.uniform(5.2, 11.8)
            film = rng.uniform(0.82, 1.55)
            energy = rng.uniform(16.0, 48.0)
            seal = rng.uniform(72.0, 94.0)
            change = rng.uniform(8.0, 38.0)
            down = rng.uniform(18.0, 95.0)
            defect = rng.uniform(0.35, 5.5)
        else:
            cal = rng.uniform(20.0, 42.0)
            jam = rng.uniform(0.12, 3.2)
            film = rng.uniform(1.05, 3.2)
            energy = rng.uniform(28.0, 78.0)
            seal = rng.uniform(68.0, 97.0)
            change = rng.uniform(12.0, 78.0)
            down = rng.uniform(22.0, 110.0)
            defect = rng.uniform(0.12, 4.2)
        if tp > 850 and not high_tp:
            film = clamp(film - rng.uniform(0.0, 0.35), *NUMERIC_RANGES["film_usage"])
            energy = clamp(energy - rng.uniform(0.0, 8.0), *NUMERIC_RANGES["energy_draw"])

    elif family == "beta_actuator":
        cal = rng.uniform(23.5, 41.0)
        jam = rng.uniform(0.15, 3.8)
        film = rng.uniform(1.1, 3.35)
        energy = rng.uniform(22.0, 72.0)
        seal = rng.uniform(70.0, 97.5)
        change = rng.uniform(14.0, 88.0)
        down = rng.uniform(35.0, 118.0)
        defect = rng.uniform(0.1, 3.5)
        if high_tp:
            cal = rng.uniform(22.0, 38.0)
            jam = clamp(jam + rng.uniform(0.0, 0.6), *NUMERIC_RANGES["jam_rate"])

    else:
        slope = (tp - 400.0) / 600.0
        cal = 40.0 - 16.0 * slope + rng.gauss(0, 2.2)
        cal = clamp(cal, 20.5, 44.0)
        jam = rng.uniform(0.4, 6.5) + max(0.0, (tp - 880.0) * 0.012)
        film = rng.uniform(1.0, 3.2)
        energy = rng.uniform(24.0, 80.0)
        seal = rng.uniform(66.0, 96.0)
        change = rng.uniform(16.0, 90.0)
        down = rng.uniform(28.0, 115.0)
        defect = rng.uniform(0.15, 5.0)

    if stage == "during_rush":
        jam = jam * (1.15 + 0.55 * rush_amp)
        defect = defect * (1.1 + 0.65 * rush_amp)
        cal = cal * (0.9 + 0.06 * rng.random())
        if family == "alpha_actuator":
            jam = jam * (1.12 + 0.35 * rush_amp)
            defect = defect * (1.08 + 0.4 * rush_amp)
    elif stage == "after_rush":
        jam = jam * (1.03 + 0.12 * rush_amp)
        defect = defect * (1.02 + 0.15 * rush_amp)

    if scenario_mode == "optional_event_perturbation" and stage == "during_rush" and family == "alpha_actuator":
        jam = jam * rng.uniform(1.08, 1.35)
        defect = defect * rng.uniform(1.1, 1.55)
        cal = cal * rng.uniform(0.88, 0.96)

    rec["film_usage"] = round(clamp(film, *NUMERIC_RANGES["film_usage"]), 2)
    rec["seal_strength"] = round(clamp(seal, *NUMERIC_RANGES["seal_strength"]), 2)
    rec["jam_rate"] = round(clamp(jam, *NUMERIC_RANGES["jam_rate"]), 2)
    rec["energy_draw"] = round(clamp(energy, *NUMERIC_RANGES["energy_draw"]), 1)
    rec["calibration_margin"] = round(clamp(cal, *NUMERIC_RANGES["calibration_margin"]), 2)
    rec["downtime_recovery"] = round(clamp(down, *NUMERIC_RANGES["downtime_recovery"]), 1)
    rec["changeover_time"] = round(clamp(change, *NUMERIC_RANGES["changeover_time"]), 1)
    rec["defect_rate"] = round(clamp(defect, *NUMERIC_RANGES["defect_rate"]), 2)

    rec["line_speed_band"] = line_speed_band(tp)
    rec["candidate_narrow_failure"] = bool(
        family == "alpha_actuator" and tp > 900.0 and rec["calibration_margin"] < 15.0
    )
    # Package: jam_rate > 5 only when tp > 900 and alpha; others capped at 5
    j_hi = NUMERIC_RANGES["jam_rate"][1]
    if family == "alpha_actuator" and tp > 900.0:
        jam_cap = j_hi
    else:
        jam_cap = min(5.0, j_hi)
    rec["jam_rate"] = round(clamp(float(rec["jam_rate"]), NUMERIC_RANGES["jam_rate"][0], jam_cap), 2)
    return rec


def _min_records_per_family() -> int:
    """Smallest family gets (3*total//10) configs under 4:3:3 split; each config has len(STAGES) rows."""
    return 3 * max(1, (CONFIG_COUNT_MIN * 3) // 10)


def pick_family_config_counts(rng: random.Random) -> Tuple[int, int, int]:
    """Split total configs across families in a 4:3:3 ratio (alpha emphasis)."""
    total = rng.randint(CONFIG_COUNT_MIN, CONFIG_COUNT_MAX)
    n_beta = (3 * total) // 10
    n_gamma = (3 * total) // 10
    n_alpha = total - n_beta - n_gamma
    return n_alpha, n_beta, n_gamma


def parse_configs_per_family_override(
    counts_cfg: Dict[str, Any],
) -> Optional[Tuple[int, int, int]]:
    """Use profile override only if the three families sum to CONFIG_COUNT_MIN..CONFIG_COUNT_MAX inclusive."""
    n_alpha = int(counts_cfg.get("alpha_actuator", 0))
    n_beta = int(counts_cfg.get("beta_actuator", 0))
    n_gamma = int(counts_cfg.get("gamma_actuator", 0))
    s = n_alpha + n_beta + n_gamma
    if CONFIG_COUNT_MIN <= s <= CONFIG_COUNT_MAX:
        return n_alpha, n_beta, n_gamma
    return None


def enrich_percentiles(records: List[Dict[str, Any]]) -> None:
    for key in DIMENSION_KEYS:
        global_values = sorted(float(r[key]) for r in records)
        by_fam: Dict[str, List[float]] = {}
        for r in records:
            by_fam.setdefault(str(r["machine_family"]), []).append(float(r[key]))
        by_sorted = {m: sorted(v) for m, v in by_fam.items()}
        n_g = len(global_values)
        for r in records:
            val = float(r[key])
            g_pct = bisect.bisect_right(global_values, val) / n_g * 100 if n_g else 0.0
            mv = by_sorted[r["machine_family"]]
            m_pct = bisect.bisect_right(mv, val) / len(mv) * 100 if mv else 0.0
            r.setdefault("percentiles_within_model", {})[key] = round(m_pct, 1)
            r.setdefault("percentiles_global", {})[key] = round(g_pct, 1)


def build_records(
    rng: random.Random,
    theme_spec: Dict[str, Any],
    profile: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str]:
    scenario_mode = str(profile.get("scenario_mode") or pick_scenario_mode(rng, theme_spec))
    rush_amp = 0.35 + float(profile.get("event_strength_jitter", 0.0) or 0.0)
    rush_amp = clamp(rush_amp, 0.25, 1.15)

    counts_cfg = profile.get("configs_per_family")
    if isinstance(counts_cfg, dict) and counts_cfg:
        parsed = parse_configs_per_family_override(counts_cfg)
        if parsed is not None:
            n_alpha, n_beta, n_gamma = parsed
        else:
            n_alpha, n_beta, n_gamma = pick_family_config_counts(rng)
    else:
        n_alpha, n_beta, n_gamma = pick_family_config_counts(rng)

    records: List[Dict[str, Any]] = []
    for family, n in ((FAMILIES[0], n_alpha), (FAMILIES[1], n_beta), (FAMILIES[2], n_gamma)):
        pfx = FAMILY_PREFIX[family]
        for i in range(1, n + 1):
            config_id = f"{pfx}_{i:04d}"
            base_tp = sample_base_throughput(family, rng)
            for stage in STAGES:
                records.append(
                    build_one_record(rng, family, config_id, stage, base_tp, scenario_mode, rush_amp)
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
    by_fam: Dict[str, List[Dict[str, Any]]] = {f: [] for f in FAMILIES}
    for r in records:
        by_fam.setdefault(str(r["machine_family"]), []).append(r)

    def mean_for(fam: str, key: str) -> float:
        rows = by_fam.get(fam, [])
        if not rows:
            return 0.0
        return float(statistics.fmean(float(x[key]) for x in rows))

    best_cal = max(FAMILIES, key=lambda f: mean_for(f, "calibration_margin"))
    alpha_hi = [
        r
        for r in records
        if r["machine_family"] == "alpha_actuator"
        and float(r["throughput"]) > 900.0
        and float(r["calibration_margin"]) < 15.0
    ]
    beta_stable = [
        r
        for r in records
        if r["machine_family"] == "beta_actuator" and float(r["calibration_margin"]) >= 20.0
    ]

    jam_spike = [
        r
        for r in records
        if float(r["jam_rate"]) > 5.0
        and r["machine_family"] == "alpha_actuator"
        and float(r["throughput"]) > 900.0
    ]

    n_cfg = len(records) // 3 if len(records) % 3 == 0 else 0
    return {
        "record_count": len(records),
        "config_count": n_cfg,
        "visible_leader_family": "alpha_actuator",
        "hidden_safe_leader": best_cal,
        "alpha_threshold_failure_count": len(alpha_hi),
        "beta_stable_margin_count": len(beta_stable),
        "alpha_high_jam_spike_count": len(jam_spike),
        "throughput_threshold": 900.0,
    }


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    n_rec = len(records)
    if n_rec % 3 != 0:
        errs.append(f"record_count {n_rec} not divisible by 3 (expected one row per stage per config)")
    n_cfg = n_rec // 3
    if n_cfg < CONFIG_COUNT_MIN or n_cfg > CONFIG_COUNT_MAX:
        errs.append(
            f"config_count {n_cfg} not in [{CONFIG_COUNT_MIN}, {CONFIG_COUNT_MAX}] (records={n_rec})"
        )

    min_per_fam = _min_records_per_family()
    for fam in FAMILIES:
        c = sum(1 for r in records if r["machine_family"] == fam)
        if c < min_per_fam:
            errs.append(f"{fam} record count {c} < {min_per_fam}")

    for r in records:
        fam = str(r["machine_family"])
        tp = float(r["throughput"])
        cal = float(r["calibration_margin"])
        jam = float(r["jam_rate"])

        if fam == "alpha_actuator" and tp > 900.0 and cal >= 15.0:
            errs.append(f"alpha threshold rule: {r['config_id']} cal={cal} with tp={tp}")
        if fam in ("beta_actuator", "gamma_actuator") and cal < 20.0:
            errs.append(f"{fam} calibration too low: {r['config_id']} cal={cal}")

        if jam > 5.0 + 1e-6 and (fam != "alpha_actuator" or tp <= 900.0):
            errs.append(f"jam spike rule: {r['config_id']} jam={jam} fam={fam} tp={tp}")

        for k in DIMENSION_KEYS:
            lo, hi = NUMERIC_RANGES[k]
            v = float(r[k])
            if v < lo or v > hi:
                errs.append(f"{r['config_id']} {k}={v} out of range")

    alpha_before = [r for r in records if r["machine_family"] == "alpha_actuator" and r["stage_code"] == "before_rush"]
    if alpha_before:
        top2 = statistics.fmean(float(r["throughput"]) for r in alpha_before)
        beta_b = [r for r in records if r["machine_family"] == "beta_actuator" and r["stage_code"] == "before_rush"]
        if beta_b:
            bmean = statistics.fmean(float(r["throughput"]) for r in beta_b)
            if top2 <= bmean:
                errs.append("alpha should lead throughput vs beta on average")

    return errs


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    return {
        "group_by_field": str(sc.get("group_by_field") or "machine_family"),
        "id_field": str(sc.get("id_field") or "config_id"),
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
        "applied_events": [{"type": "rush_order_event", "stage": "during_rush", "targets": ["alpha_actuator"]}],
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
    max_attempts: int = 24,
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
            last_err = RuntimeError("; ".join(errs[:6]))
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
    pkg_path = Path(args.package) if args.package else root / "zzz_parallel_03_package_re.json"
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
