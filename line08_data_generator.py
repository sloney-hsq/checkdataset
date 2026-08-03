#!/usr/bin/env python3
"""Package-driven data generator for line_08 (stdlib only). Learning curves, 7 groups, 150 sessions."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

THEME_SLUG = "line_08"
CHART_TYPE = "line"

GROUPS: Tuple[str, ...] = (
    "Group_Alpha",
    "Group_Beta",
    "Group_Gamma",
    "Group_Delta",
    "Group_Epsilon",
    "Group_Zeta",
    "Group_Eta",
)
MODULE_FAMILIES: Tuple[str, ...] = ("assembly", "calibration", "testing", "maintenance")
MODULE_DIFFS: Tuple[str, ...] = ("easy", "medium", "hard")

SESSION_MIN, SESSION_MAX = 1, 150
ACC_RANGE = (0.45, 0.98)

SCENARIO_MODES = [
    "baseline_progression",
    "local_global_mismatch",
    "lagged_response",
    "regime_shift",
    "event_perturbation",
]


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def choose_mode(rng: random.Random, package: Dict[str, Any]) -> str:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or SCENARIO_MODES)
    priors = sp.get("mode_priors") or {}
    if not priors:
        return modes[rng.randrange(0, len(modes))]
    valid = [m for m in modes if m in priors]
    if not valid:
        return modes[rng.randrange(0, len(modes))]
    weights = [float(priors.get(m, 0.1)) for m in valid]
    total = sum(weights) or 1.0
    pick = rng.random() * total
    acc = 0.0
    for m, w in zip(valid, weights):
        acc += w
        if pick <= acc:
            return m
    return valid[-1]


def learning_phase_label(session: int) -> str:
    if session <= 50:
        return "early_learning"
    if session <= 100:
        return "mid_plateau"
    return "late_improvement"


def module_family_for_session(session: int) -> str:
    return MODULE_FAMILIES[(session - 1) % len(MODULE_FAMILIES)]


def module_difficulty_for(session: int, group: str, rng: random.Random) -> str:
    h = (session * 17 + hash(group) % 10007) % 3
    return MODULE_DIFFS[h]


def get_row(
    per_session: Dict[int, Dict[str, Dict[str, Any]]], session: int, group: str
) -> Optional[Dict[str, Any]]:
    d = per_session.get(session)
    if not d:
        return None
    return d.get(group)


def set_acc(
    per_session: Dict[int, Dict[str, Dict[str, Any]]], session: int, group: str, val: float
) -> None:
    r = get_row(per_session, session, group)
    if r is None:
        return
    r["accuracy_rate"] = round(clamp(val, *ACC_RANGE), 4)


def rank_map(session: int, per_session: Dict[int, Dict[str, Dict[str, Any]]]) -> Dict[str, int]:
    rows = [
        r
        for g in GROUPS
        for r in [get_row(per_session, session, g)]
        if r is not None and r.get("accuracy_rate") is not None
    ]
    rows.sort(key=lambda x: float(x["accuracy_rate"]), reverse=True)
    return {str(r["trainee_group"]): i + 1 for i, r in enumerate(rows)}


def build_records(
    rng: random.Random, mode: str, profile_jitter: float, crossover_session: int
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    per_session: Dict[int, Dict[str, Dict[str, Any]]] = {s: {} for s in range(SESSION_MIN, SESSION_MAX + 1)}

    noise_scale = {
        "baseline_progression": 0.012,
        "local_global_mismatch": 0.018,
        "lagged_response": 0.014,
        "regime_shift": 0.020,
        "event_perturbation": 0.022,
    }.get(mode, 0.015)
    noise_scale *= 1.0 + profile_jitter * 0.4

    for s in range(SESSION_MIN, SESSION_MAX + 1):
        fam = module_family_for_session(s)
        equip = "v1" if s <= 75 else "v2"
        phase = "pre_swap" if s <= 75 else "post_swap"
        lpl = learning_phase_label(s)

        for g in GROUPS:
            if g == "Group_Eta" and s < 90:
                per_session[s][g] = {
                    "trainee_group": g,
                    "session_index": s,
                    "accuracy_rate": None,
                    "module_difficulty": module_difficulty_for(s, g, rng),
                    "module_family": fam,
                    "equipment_version": equip,
                    "phase_label": phase,
                    "learning_phase_label": lpl,
                }
                continue

            # Base trajectories
            t = (s - 1) / 149.0
            if g == "Group_Alpha":
                base = 0.88 + 0.04 * (1.0 - t * 0.3) + rng.gauss(0, noise_scale)
            elif g == "Group_Epsilon":
                early = 0.58 + rng.gauss(0, noise_scale * 1.2)
                rise = 0.0
                if s > 55:
                    rise = 0.22 * min(1.0, (s - 55) / 70.0)
                if fam == "calibration":
                    rise += 0.12 * min(1.0, (s - 50) / 80.0)
                if s > crossover_session and fam == "calibration":
                    rise += 0.08
                base = early + rise + rng.gauss(0, noise_scale)
            elif g == "Group_Zeta":
                base = 0.72 + 0.12 * min(1.0, max(0, s - 70) / 80.0) + rng.gauss(0, noise_scale * 1.1)
            elif g == "Group_Eta":
                base = 0.50 + 0.35 * min(1.0, (s - 90) / 45.0) + rng.gauss(0, noise_scale * 1.5)
            else:
                base = 0.70 + 0.08 * rng.random() + rng.gauss(0, noise_scale)

            if s == 75:
                base -= rng.uniform(0.06, 0.11)
            elif s == 76:
                base -= rng.uniform(0.02, 0.05)

            if fam == "hard" or module_difficulty_for(s, g, rng) == "hard":
                base -= rng.uniform(0.01, 0.04)

            acc = clamp(base, *ACC_RANGE)
            per_session[s][g] = {
                "trainee_group": g,
                "session_index": s,
                "accuracy_rate": round(acc, 4),
                "module_difficulty": module_difficulty_for(s, g, rng),
                "module_family": fam,
                "equipment_version": equip,
                "phase_label": phase,
                "learning_phase_label": lpl,
            }

    _enforce_constraints(per_session, rng, crossover_session)

    records: List[Dict[str, Any]] = []
    for s in range(SESSION_MIN, SESSION_MAX + 1):
        for g in GROUPS:
            records.append(per_session[s][g])

    story = {
        "record_count": len(records),
        "crossover_session": crossover_session,
        "mode": mode,
        "swap_session": 75,
    }
    return records, {"per_session": per_session, "story": story}


def _enforce_constraints(
    per_session: Dict[int, Dict[str, Dict[str, Any]]],
    rng: random.Random,
    crossover_session: int,
) -> None:
    """Post-adjust ranks and crossover (same dict objects as in records)."""

    for s in range(1, 51):
        rm = rank_map(s, per_session)
        ra = rm.get("Group_Alpha", 99)
        if ra > 2:
            peers = [get_row(per_session, s, g) for g in GROUPS]
            vals = [float(r["accuracy_rate"]) for r in peers if r and r.get("accuracy_rate") is not None]
            if not vals:
                continue
            top2 = sorted(vals, reverse=True)[1]
            set_acc(per_session, s, "Group_Alpha", top2 + rng.uniform(0.008, 0.022))

    for s in range(51, 101):
        if s == 55:
            rm = rank_map(s, per_session)
            re = rm.get("Group_Epsilon", 1)
            if re < 5:
                set_acc(per_session, s, "Group_Epsilon", 0.48 + rng.uniform(0, 0.04))
        if s == 95:
            re = rank_map(s, per_session).get("Group_Epsilon", 99)
            if re > 3:
                mx = max(
                    float(get_row(per_session, s, g)["accuracy_rate"])
                    for g in GROUPS
                    if get_row(per_session, s, g) and get_row(per_session, s, g).get("accuracy_rate") is not None
                )
                set_acc(per_session, s, "Group_Epsilon", mx - rng.uniform(0.001, 0.008))

    for s in range(101, 151):
        if module_family_for_session(s) != "calibration":
            continue
        eps = get_row(per_session, s, "Group_Epsilon")
        alp = get_row(per_session, s, "Group_Alpha")
        if not eps or not alp:
            continue
        if float(eps["accuracy_rate"]) <= float(alp["accuracy_rate"]):
            set_acc(per_session, s, "Group_Epsilon", float(alp["accuracy_rate"]) + rng.uniform(0.012, 0.04))

    for s in range(SESSION_MIN, SESSION_MAX + 1):
        if s == 75:
            for g in GROUPS:
                r = get_row(per_session, s, g)
                prev = get_row(per_session, s - 1, g) if s > 1 else None
                if r and prev and r.get("accuracy_rate") is not None and prev.get("accuracy_rate") is not None:
                    if float(r["accuracy_rate"]) >= float(prev["accuracy_rate"]):
                        set_acc(per_session, s, g, float(prev["accuracy_rate"]) - rng.uniform(0.04, 0.10))


def validate_records(records: List[Dict[str, Any]], aux: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    per_session = aux["per_session"]

    if len(records) != 150 * 7:
        errs.append(f"record_count={len(records)} expected={150*7}")

    for s in range(1, 51):
        rm = rank_map(s, per_session)
        if rm.get("Group_Alpha", 99) > 2:
            errs.append(f"Alpha not top2 at session {s} rank={rm.get('Group_Alpha')}")

    r55 = rank_map(55, per_session)
    if r55.get("Group_Epsilon", 0) < 5:
        errs.append(f"Epsilon not in bottom3 at s=55 rank={r55.get('Group_Epsilon')} (need rank>=5)")

    r95 = rank_map(95, per_session)
    if r95.get("Group_Epsilon", 99) > 3:
        errs.append(f"Epsilon not top3 at s=95 rank={r95.get('Group_Epsilon')}")

    for s in range(101, 151):
        if module_family_for_session(s) != "calibration":
            continue
        e = get_row(per_session, s, "Group_Epsilon")
        a = get_row(per_session, s, "Group_Alpha")
        if e and a and e.get("accuracy_rate") is not None and a.get("accuracy_rate") is not None:
            if float(e["accuracy_rate"]) <= float(a["accuracy_rate"]):
                errs.append(f"Epsilon<=Alpha calibration s={s}")

    for s in range(SESSION_MIN, SESSION_MAX + 1):
        for g in GROUPS:
            r = get_row(per_session, s, g)
            if not r:
                continue
            ar = r.get("accuracy_rate")
            if ar is None:
                if g != "Group_Eta" or s >= 90:
                    errs.append(f"unexpected null accuracy s={s} g={g}")
                continue
            v = float(ar)
            if not (ACC_RANGE[0] <= v <= ACC_RANGE[1]):
                errs.append(f"accuracy out of range s={s} g={g} v={v}")

    for s in range(1, 90):
        r = get_row(per_session, s, "Group_Eta")
        if r and r.get("accuracy_rate") is not None:
            errs.append("Eta should be null before session 90")

    return errs[:20]


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = (package.get("theme_spec") or {}).get("series_configuration") or {}
    ts = package.get("theme_spec") or {}
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "session_index"),
        "group_by_field": str(sc.get("group_by_field") or "trainee_group"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["accuracy_rate"]),
        "tooltip_contract": ts.get("tooltip_contract") or {},
    }


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009])]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or SCENARIO_MODES))
    profiles: List[Dict[str, Any]] = []
    for i, sd in enumerate(seeds[:10]):
        profiles.append(
            {
                "seed_id": f"seed_{i+1:02d}",
                "derived_seed": sd,
                "scenario_mode": modes[i % len(modes)],
                "profile_jitter": round((i % 5) * 0.11, 3),
            }
        )
    return profiles


def build_instance_payload(
    package: Dict[str, Any],
    records: List[Dict[str, Any]],
    profile: Dict[str, Any],
    scenario_mode: str,
    story: Dict[str, Any],
    instance_index: int,
    crossover_session: int,
) -> Dict[str, Any]:
    theme = package.get("theme") or {}
    theme_id = str(theme.get("theme_id") or THEME_SLUG)
    slug = str(package.get("theme_package_id") or THEME_SLUG)
    instance_id = f"{slug}_{profile.get('seed_id')}_{instance_index:04d}"
    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or CHART_TYPE),
        "chart_slug": slug,
        "title": str(theme.get("title") or ""),
        "scenario": str(theme.get("scenario") or ""),
        "analysis_tensions": list(theme.get("analysis_tensions") or []),
        "scenario_mode": scenario_mode,
        "seed_id": str(profile.get("seed_id")),
        "derived_seed": int(profile.get("derived_seed")),
        "variation_profile": {
            "seed_id": profile.get("seed_id"),
            "derived_seed": profile.get("derived_seed"),
            "scenario_mode": scenario_mode,
            "profile_jitter": profile.get("profile_jitter", 0.0),
            "crossover_session": crossover_session,
        },
        "applied_mechanisms": [
            "crossing_trajectories",
            "regime_shift",
            "lagged_response",
            "secondary_metric_qualification",
        ],
        "applied_events": [{"type": "equipment_swap", "session": 75}],
        "field_roles": build_field_roles(package),
        "story_metadata": story,
        "payload": {"kind": "tabular", "records": records},
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def generate_one(
    package: Dict[str, Any], profile: Dict[str, Any], instance_index: int, max_attempts: int = 16
) -> Tuple[Dict[str, Any], int]:
    mode_hint = str(profile.get("scenario_mode") or "")
    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, package)
        jitter = float(profile.get("profile_jitter") or 0.0)
        crossover_session = 100 + (derived_seed % 21)
        records, aux = build_records(rng, mode, jitter, crossover_session)
        errs = validate_records(records, aux)
        if errs:
            continue
        profile2 = dict(profile)
        profile2["derived_seed"] = derived_seed
        payload = build_instance_payload(package, records, profile2, mode, aux["story"], instance_index, crossover_session)
        return payload, derived_seed
    raise RuntimeError(f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}")


def main() -> None:
    ap = argparse.ArgumentParser(description="line_08 data generator")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / f"zzz_{THEME_SLUG}_package_re.json"
    package = load_json(package_path)
    profiles = build_seed_profiles(package)
    base_seed = int(args.seed) if args.seed is not None else int(profiles[0]["derived_seed"])

    if args.seed_plan:
        run_profiles = [dict(p) for p in profiles]
        if args.seed is not None:
            for i, p in enumerate(run_profiles):
                p["derived_seed"] = base_seed + i * 17
    else:
        n = max(1, int(args.count))
        run_profiles = []
        for i in range(n):
            if i < len(profiles):
                p = dict(profiles[i])
                if args.seed is not None:
                    p["derived_seed"] = base_seed + i * 131
                run_profiles.append(p)
            else:
                run_profiles.append(
                    {
                        "seed_id": f"seed_{i+1:02d}",
                        "derived_seed": base_seed + i * 131,
                        "scenario_mode": SCENARIO_MODES[i % len(SCENARIO_MODES)],
                        "profile_jitter": round((i % 5) * 0.11, 3),
                    }
                )

    out_arg = Path(args.output) if args.output else None
    if out_arg and out_arg.suffix.lower() == ".json":
        out_dir = out_arg.parent
        force_single_name = out_arg.name if len(run_profiles) == 1 else None
    else:
        out_dir = out_arg if out_arg else root / "outputs" / "data_json"
        force_single_name = None
    out_dir.mkdir(parents=True, exist_ok=True)

    slug = str(package.get("theme_package_id") or THEME_SLUG)
    for i, prof in enumerate(run_profiles):
        payload, _ = generate_one(package, prof, int(args.instance_index) + i)
        fname = force_single_name or seed_filename(slug, str(prof.get("seed_id")), i + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing overwrite: {target}")
        target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"[ok] {target.name}")


if __name__ == "__main__":
    main()
