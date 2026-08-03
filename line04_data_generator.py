#!/usr/bin/env python3
"""Package-driven data generator for line_04 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "line_04"
CHART_TYPE = "line"

TRACKS: Tuple[str, ...] = (
    "alpha_track",
    "beta_track",
    "gamma_track",
    "delta_track",
    "epsilon_track",
    "zeta_track",
    "eta_track",
)

SCENARIO_MODES = [
    "baseline_progression",
    "threshold_burnout",
    "lagged_response",
    "event_perturbation",
]

SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

# Track baseline parameters (boot_start, boot_peak, cert_end for attendance_rate)
TRACK_PARAMS: Dict[str, Dict[str, float]] = {
    "alpha_track":   {"boot_start": 55.0, "boot_peak": 92.0, "cert_end": 70.0, "overdue_boot": 6.0,  "overdue_cert": 38.0, "cohort_size": 380},
    "beta_track":    {"boot_start": 58.0, "boot_peak": 88.0, "cert_end": 73.0, "overdue_boot": 7.0,  "overdue_cert": 35.0, "cohort_size": 350},
    "gamma_track":   {"boot_start": 52.0, "boot_peak": 78.0, "cert_end": 82.0, "overdue_boot": 9.0,  "overdue_cert": 13.0, "cohort_size": 200},
    "delta_track":   {"boot_start": 50.0, "boot_peak": 75.0, "cert_end": 78.0, "overdue_boot": 8.0,  "overdue_cert": 11.0, "cohort_size": 180},
    "epsilon_track": {"boot_start": 53.0, "boot_peak": 80.0, "cert_end": 76.0, "overdue_boot": 10.0, "overdue_cert": 18.0, "cohort_size": 150},
    "zeta_track":    {"boot_start": 49.0, "boot_peak": 72.0, "cert_end": 74.0, "overdue_boot": 11.0, "overdue_cert": 20.0, "cohort_size": 120},
    "eta_track":     {"boot_start": 51.0, "boot_peak": 74.0, "cert_end": 71.0, "overdue_boot": 10.0, "overdue_cert": 22.0, "cohort_size": 100},
}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"package not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def choose_mode(rng: random.Random, modes: List[str], priors: Dict[str, float]) -> str:
    if not priors:
        return rng.choice(modes)
    valid = [m for m in modes if m in priors]
    if not valid:
        return rng.choice(modes)
    weights = [float(priors.get(m, 0.1)) for m in valid]
    total = sum(weights) or 1.0
    pick = rng.random() * total
    acc = 0.0
    for m, w in zip(valid, weights):
        acc += w
        if pick <= acc:
            return m
    return valid[-1]


def phase_label_for_month(month: int, transition: int) -> str:
    return "boot_camp" if month < transition else "certification"


def boot_camp_stage_label(month: int) -> str:
    if month <= 4:
        return "early_boot_camp"
    if month <= 8:
        return "late_boot_camp"
    return "transition"


def certification_stage_label(month: int) -> str:
    if month <= 16:
        return "early_certification"
    if month <= 20:
        return "mid_certification"
    return "late_certification"


def _gen_attendance(
    month: int,
    track: str,
    transition: int,
    rng: random.Random,
    mode: str,
    jitter: float,
    seed_offset: float,
) -> float:
    p = TRACK_PARAMS[track]
    if month < transition:
        # Boot camp: gradual rise
        t = (month - 1) / max(1, transition - 2)
        base = p["boot_start"] + (p["boot_peak"] - p["boot_start"]) * t
        # local bump months 10-11
        if month in (10, 11):
            base += 2.5
        if mode == "event_perturbation":
            base += seed_offset * 1.8 * math.sin(month * 0.4)
        else:
            base += seed_offset * 1.2
        noise = rng.uniform(-2.5, 2.5) * (1 + jitter * 0.5)
        return clamp(base + noise, 45.0, 98.0)
    else:
        # Certification phase
        cert_month = month - transition
        cert_total = max(1, 24 - transition)
        t_cert = cert_month / cert_total
        if track in ("alpha_track", "beta_track"):
            peak = p["boot_peak"]
            end_val = p["cert_end"]
            if mode == "lagged_response" and track == "beta_track":
                delay_t = max(0.0, cert_month - 1) / cert_total
                base = peak + (end_val - peak) * min(1.0, delay_t * 1.5)
            else:
                base = peak + (end_val - peak) * min(1.0, t_cert * 1.5)
        elif track in ("gamma_track", "delta_track"):
            # Slight dip then stable/rising
            peak = p["boot_peak"]
            end_val = p["cert_end"]
            dip = 4.0 if cert_month <= 2 else 0.0
            base = peak - dip + t_cert * (end_val - peak + dip)
        else:
            peak = p["boot_peak"]
            end_val = p["cert_end"]
            base = peak + (end_val - peak) * t_cert
        noise = rng.uniform(-2.5, 2.5) * (1 + jitter * 0.5)
        return clamp(base + noise, 45.0, 98.0)


def _gen_overdue(
    month: int,
    track: str,
    transition: int,
    rng: random.Random,
    mode: str,
    jitter: float,
) -> float:
    p = TRACK_PARAMS[track]
    if month < transition:
        base = p["overdue_boot"] + rng.uniform(-1.5, 1.5)
        return clamp(base, 2.0, 20.0)
    else:
        cert_month = month - transition
        cert_total = max(1, 24 - transition)
        t_cert = cert_month / cert_total
        if track in ("alpha_track", "beta_track"):
            lo = p["overdue_boot"]
            hi = p["overdue_cert"]
            if mode == "lagged_response" and track == "beta_track":
                delay_t = max(0.0, cert_month - 1) / cert_total
                base = lo + (hi - lo) * min(1.0, delay_t * 1.4)
            else:
                base = lo + (hi - lo) * min(1.0, t_cert * 1.4)
            if mode == "threshold_burnout":
                base = min(base * 1.15, hi)
        else:
            base = p["overdue_boot"] + rng.uniform(-1.5, 2.0) * (1 + jitter)
            base = max(p["overdue_boot"] - 1.0, base)
        noise = rng.uniform(-1.5, 1.5)
        return clamp(base + noise, 2.0, 48.0)


def _get_att(month_data: Dict[str, Dict[str, float]], track: str) -> float:
    return month_data[track]["attendance_rate"]


def _sorted_by_att(month_data: Dict[str, Dict[str, float]]) -> List[str]:
    return sorted(TRACKS, key=lambda t: month_data[t]["attendance_rate"], reverse=True)


def _enforce_top2(
    month_data: Dict[str, Dict[str, float]], t1: str, t2: str, rng: random.Random
) -> None:
    """Both t1 and t2 must occupy ranks 1-2 (indices 0-1 in descending sort)."""
    for _ in range(16):
        st = _sorted_by_att(month_data)
        if st.index(t1) < 2 and st.index(t2) < 2:
            return
        max_other = max(month_data[x]["attendance_rate"] for x in TRACKS if x not in (t1, t2))
        b2 = rng.uniform(3.0, 9.0)
        b1 = rng.uniform(4.0, 11.0)
        if b1 <= b2:
            b1 = b2 + rng.uniform(0.3, 2.0)
        v2 = clamp(max_other + b2, 45.0, 98.0)
        v1 = clamp(max(max_other + b1, v2 + 0.15), 45.0, 98.0)
        month_data[t2]["attendance_rate"] = v2
        month_data[t1]["attendance_rate"] = v1


def _enforce_rank1(
    month_data: Dict[str, Dict[str, float]], t: str, rng: random.Random
) -> None:
    st = _sorted_by_att(month_data)
    if st[0] == t:
        return
    max_other = max(month_data[tr]["attendance_rate"] for tr in TRACKS if tr != t)
    month_data[t]["attendance_rate"] = clamp(max_other + rng.uniform(1.5, 4.0), 45.0, 98.0)


def _enforce_top3(
    month_data: Dict[str, Dict[str, float]], t: str, rng: random.Random
) -> None:
    st = _sorted_by_att(month_data)
    if st.index(t) < 3:
        return
    fourth_val = month_data[st[3]]["attendance_rate"]
    month_data[t]["attendance_rate"] = clamp(fourth_val + rng.uniform(1.5, 4.0), 45.0, 98.0)


def _enforce_bottom3(
    month_data: Dict[str, Dict[str, float]], t: str, rng: random.Random
) -> None:
    """Rank 5-7 in 1-based = index >= 4 in descending sort (bottom 3 of 7)."""
    for _ in range(16):
        st = _sorted_by_att(month_data)
        idx = st.index(t)
        if idx >= 4:
            return
        ref = month_data[st[4]]["attendance_rate"]
        month_data[t]["attendance_rate"] = clamp(ref - rng.uniform(0.8, 6.0), 45.0, 98.0)


def _enforce_pair_bottom3(
    month_data: Dict[str, Dict[str, float]], t1: str, t2: str, rng: random.Random
) -> None:
    """Both t1 and t2 must be in the bottom 3 (rank >= 5)."""
    for _ in range(24):
        st = _sorted_by_att(month_data)
        if st.index(t1) >= 4 and st.index(t2) >= 4:
            return
        rest = [x for x in TRACKS if x not in (t1, t2)]
        floor_boost = rng.uniform(6.0, 14.0)
        for x in rest:
            month_data[x]["attendance_rate"] = clamp(
                max(month_data[x]["attendance_rate"], 52.0 + floor_boost + rng.uniform(0, 8)),
                45.0,
                98.0,
            )
        month_data[t1]["attendance_rate"] = clamp(45.0 + rng.uniform(0, 0.35), 45.0, 98.0)
        month_data[t2]["attendance_rate"] = clamp(45.0 + rng.uniform(0.4, 1.1), 45.0, 98.0)


def build_records(
    rng: random.Random, mode: str, jitter: float, transition: int
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    track_seed_offsets = {t: rng.uniform(-2.0, 2.0) for t in TRACKS}
    cohort_sizes = {
        t: int(clamp(TRACK_PARAMS[t]["cohort_size"] + rng.randint(-30, 30), 80, 450))
        for t in TRACKS
    }

    # First pass: generate raw values for all months
    month_data_all: Dict[int, Dict[str, Dict[str, float]]] = {}
    for month in range(1, 25):
        md: Dict[str, Dict[str, float]] = {}
        for track in TRACKS:
            att = _gen_attendance(month, track, transition, rng, mode, jitter, track_seed_offsets[track])
            ov = _gen_overdue(month, track, transition, rng, mode, jitter)
            md[track] = {"attendance_rate": att, "overdue_rate": ov}
        month_data_all[month] = md

    # Second pass: enforce rank constraints
    for month in range(1, 25):
        md = month_data_all[month]
        if 1 <= month <= 6:
            _enforce_top2(md, "alpha_track", "beta_track", rng)
        elif 7 <= month <= 12:
            _enforce_rank1(md, "alpha_track", rng)
            _enforce_top3(md, "beta_track", rng)
        elif 13 <= month <= 18:
            _enforce_pair_bottom3(md, "alpha_track", "beta_track", rng)
        elif 19 <= month <= 24:
            _enforce_top2(md, "gamma_track", "delta_track", rng)

    # Build flat records
    all_records: List[Dict[str, Any]] = []
    for month in range(1, 25):
        md = month_data_all[month]
        phase = phase_label_for_month(month, transition)
        bc_stage = boot_camp_stage_label(month) if month < transition else ""
        cert_stage = certification_stage_label(month) if month >= transition else ""
        for track in TRACKS:
            att = round(clamp(md[track]["attendance_rate"], 45.0, 98.0), 2)
            ov = round(clamp(md[track]["overdue_rate"], 2.0, 48.0), 2)
            all_records.append({
                "month_index": month,
                "entry_track": track,
                "attendance_rate": att,
                "assignment_overdue_rate": ov,
                "phase_label": phase,
                "cohort_size": cohort_sizes[track],
                "boot_camp_stage": bc_stage,
                "boot_camp_stage_label": bc_stage,
                "certification_stage": cert_stage,
                "certification_stage_label": cert_stage,
                "phase_transition_month": transition,
            })

    # Story metadata
    crossover_month = None
    for month in range(13, 25):
        if month_data_all[month]["gamma_track"]["attendance_rate"] > month_data_all[month]["alpha_track"]["attendance_rate"]:
            crossover_month = month
            break

    st24 = sorted(TRACKS, key=lambda t: month_data_all[24][t]["attendance_rate"], reverse=True)
    story: Dict[str, Any] = {
        "record_count": len(all_records),
        "phase_transition_month": transition,
        "mode": mode,
        "crossover_month": crossover_month,
        "final_rank_order": st24,
        "alpha_attendance_month12": round(month_data_all[12]["alpha_track"]["attendance_rate"], 2),
        "alpha_attendance_month18": round(month_data_all[18]["alpha_track"]["attendance_rate"], 2),
        "gamma_attendance_month12": round(month_data_all[12]["gamma_track"]["attendance_rate"], 2),
        "gamma_attendance_month24": round(month_data_all[24]["gamma_track"]["attendance_rate"], 2),
        "delta_attendance_month24": round(month_data_all[24]["delta_track"]["attendance_rate"], 2),
    }
    return all_records, story


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    errs: List[str] = []
    expected = len(TRACKS) * 24
    if len(records) != expected:
        errs.append(f"record_count={len(records)} expected={expected}")
        return errs

    # Group by month
    month_groups: Dict[int, List[Dict[str, Any]]] = {}
    for r in records:
        m = int(r["month_index"])
        month_groups.setdefault(m, []).append(r)

    # Field ranges
    for r in records:
        track = r["entry_track"]
        if track not in TRACKS:
            errs.append(f"invalid entry_track={track}")
        att = float(r["attendance_rate"])
        if not (45.0 <= att <= 98.0):
            errs.append(f"attendance_rate={att:.2f} out of range month={r['month_index']} track={track}")
        ov = float(r["assignment_overdue_rate"])
        if not (2.0 <= ov <= 48.0):
            errs.append(f"assignment_overdue_rate={ov:.2f} out of range month={r['month_index']} track={track}")
    if errs:
        return errs[:5]

    def get_rank(month: int, track: str) -> int:
        rows = month_groups.get(month, [])
        vals = {r["entry_track"]: float(r["attendance_rate"]) for r in rows}
        st = sorted(vals, key=vals.get, reverse=True)
        return st.index(track) + 1 if track in st else 99

    # months 1-6: alpha and beta must both be in top 2 (ranks 1-2)
    for m in range(1, 7):
        ra = get_rank(m, "alpha_track")
        rb = get_rank(m, "beta_track")
        if ra > 2 or rb > 2:
            errs.append(f"month 1-6: alpha rank={ra}, beta rank={rb} (both must be <=2) at month={m}")

    # months 7-12: alpha rank 1, beta top 3
    for m in range(7, 13):
        ra = get_rank(m, "alpha_track")
        rb = get_rank(m, "beta_track")
        if ra != 1:
            errs.append(f"month 7-12: alpha rank={ra} (must be 1) at month={m}")
        if rb > 3:
            errs.append(f"month 7-12: beta rank={rb} (must be <=3) at month={m}")

    # months 13-18: alpha and beta must be in bottom 3 (rank >= 5)
    for m in range(13, 19):
        ra = get_rank(m, "alpha_track")
        rb = get_rank(m, "beta_track")
        if ra < 5:
            errs.append(f"month 13-18: alpha rank={ra} (must be >=5) at month={m}")
        if rb < 5:
            errs.append(f"month 13-18: beta rank={rb} (must be >=5) at month={m}")

    # months 19-24: gamma and delta must both be in top 2 (ranks 1-2)
    for m in range(19, 25):
        rg = get_rank(m, "gamma_track")
        rd = get_rank(m, "delta_track")
        if rg > 2 or rd > 2:
            errs.append(f"month 19-24: gamma rank={rg}, delta rank={rd} (both must be <=2) at month={m}")

    return errs[:5]


def build_seed_profiles(package: Dict[str, Any]) -> List[Dict[str, Any]]:
    ge = package.get("generator_enhancement_contract") or {}
    sp = ge.get("seed_protocol") or {}
    seeds = [int(x) for x in (sp.get("recommended_seed_list") or SEEDS)]
    ts = package.get("theme_spec") or {}
    modes = list(((ts.get("sampling_policy") or {}).get("scenario_modes") or SCENARIO_MODES))
    profiles: List[Dict[str, Any]] = []
    for i, sd in enumerate(seeds[:10]):
        profiles.append({
            "seed_id": f"seed_{i+1:02d}",
            "derived_seed": sd,
            "scenario_mode": modes[i % len(modes)],
            "profile_jitter": round((i % 5) * 0.11, 3),
        })
    return profiles


def build_field_roles(package: Dict[str, Any]) -> Dict[str, Any]:
    sc = ((package.get("theme_spec") or {}).get("series_configuration") or {})
    return {
        "x_axis_field": str(sc.get("x_axis_field") or "month_index"),
        "group_by_field": str(sc.get("group_by_field") or "entry_track"),
        "y_axis_fields": list(sc.get("y_axis_fields") or ["attendance_rate", "assignment_overdue_rate"]),
        "tooltip_contract": ((package.get("theme_spec") or {}).get("tooltip_contract") or {}),
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def generate_one(
    package: Dict[str, Any],
    profile: Dict[str, Any],
    instance_index: int,
    max_attempts: int = 16,
) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or SCENARIO_MODES)
    priors = sp.get("mode_priors") or {}
    mode_hint = str(profile.get("scenario_mode") or "")

    for attempt in range(max_attempts):
        derived_seed = int(profile.get("derived_seed")) + attempt * 997
        rng = random.Random(derived_seed)
        mode = mode_hint or choose_mode(rng, modes, priors)
        transition = rng.randint(12, 14)
        jitter = float(profile.get("profile_jitter") or 0.0)
        records, story = build_records(rng, mode, jitter, transition)
        errs = validate_records(records)
        if errs:
            continue

        theme = package.get("theme") or {}
        theme_id = str(theme.get("theme_id") or THEME_SLUG)
        slug = str(package.get("theme_package_id") or THEME_SLUG)
        instance_id = f"{slug}_{profile.get('seed_id')}_{instance_index:04d}"
        profile2 = dict(profile)
        profile2["derived_seed"] = derived_seed

        visual_profile = (
            "event_driven_regime_break"
            if mode in ("threshold_burnout", "event_perturbation")
            else "gradual_crossover"
        )

        return {
            "instance_id": instance_id,
            "theme_id": theme_id,
            "chart_type": str(package.get("chart_type") or CHART_TYPE),
            "chart_slug": slug,
            "title": str(theme.get("title") or "Line chart"),
            "scenario": str(theme.get("scenario") or ""),
            "analysis_tensions": list(theme.get("analysis_tensions") or []),
            "scenario_mode": mode,
            "seed_id": str(profile.get("seed_id")),
            "derived_seed": derived_seed,
            "variation_profile": {
                "seed_id": profile.get("seed_id"),
                "derived_seed": derived_seed,
                "scenario_mode": mode,
                "visual_profile": visual_profile,
            },
            "applied_mechanisms": [
                "regime_shift",
                "crossing_trajectories",
                "lagged_response",
                "secondary_metric_qualification",
            ],
            "applied_events": [
                {
                    "type": "certification_threshold_onset",
                    "timing": f"month_{transition}",
                    "targets": ["alpha_track", "beta_track"],
                }
            ],
            "field_roles": build_field_roles(package),
            "story_metadata": story,
            "payload": {"kind": "tabular", "records": records},
        }

    raise RuntimeError(
        f"generation failed after {max_attempts} attempts for {profile.get('seed_id')}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="line_04 data generator (stdlib only)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    package_path = Path(args.package) if args.package else root / "zzz_line_04_package_re.json"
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
                run_profiles.append({
                    "seed_id": f"seed_{i+1:02d}",
                    "derived_seed": base_seed + i * 131,
                    "scenario_mode": SCENARIO_MODES[i % len(SCENARIO_MODES)],
                    "profile_jitter": round((i % 5) * 0.11, 3),
                })

    out_arg = Path(args.output) if args.output else None
    if out_arg and out_arg.suffix.lower() == ".json":
        out_dir = out_arg.parent
        force_single_name: Any = out_arg.name if len(run_profiles) == 1 else None
    else:
        out_dir = out_arg if out_arg else root / "outputs" / "data_json"
        force_single_name = None
    out_dir.mkdir(parents=True, exist_ok=True)

    slug = str(package.get("theme_package_id") or THEME_SLUG)
    for i, prof in enumerate(run_profiles):
        payload = generate_one(package, prof, int(args.instance_index) + i)
        fname = force_single_name or seed_filename(slug, str(prof.get("seed_id")), i + 1)
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            raise FileExistsError(f"refusing overwrite: {target}")
        target.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        print(f"[ok] {target.name}")


if __name__ == "__main__":
    main()
