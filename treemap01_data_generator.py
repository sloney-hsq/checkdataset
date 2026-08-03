#!/usr/bin/env python3
"""
treemap01_data_generator.py

Public health network treemap dataset generator.

Domain: A fictional health network with 12 service regions, each containing
3-5 care programs (primary_care, emergency_services, specialty_clinic,
preventive_health, chronic_management), each managing 5-8 individual clinics.

Key narrative (cross-seed invariant):
  - North Reach is #1 by patient_volume (dominant region by area).
  - North Reach primary_care contains 7 fixed clinics:
      Urban (U-201, U-202, U-203): patient_volume > 60000, continuity_score > 0.80
      Rural (R-101, R-102, R-103, R-104): patient_volume < 2000, continuity_score < 0.35
  - North Reach ranks #12 (last) by mean (unweighted) continuity_score.
  - South Valley ranks #2 or #3 by volume and #1 or #2 by mean continuity_score.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload
    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_ID          = "treemap_01"
CHART_TYPE        = "treemap"
_THEME_DIR        = Path(__file__).resolve().parent
DEFAULT_PACKAGE   = "zzz_treemap_01_package_re.json"
DEFAULT_OUT_DIR   = _THEME_DIR / "outputs" / "data_json"


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()

# ── Domain constants (exact names from package) ────────────────────────────
REGIONS: List[str] = [
    "North Reach",     "South Valley",   "East Plains",    "West Hills",
    "Central Metro",   "Coastal District","Mountain Zone",  "Desert Corridor",
    "River Basin",     "Forest County",  "Urban Core",     "Rural Network",
]

PROGRAMS: List[str] = [
    "primary_care", "emergency_services", "specialty_clinic",
    "preventive_health", "chronic_management",
]

PROGRAM_CODES: Dict[str, str] = {
    "primary_care":       "PC",
    "emergency_services": "ES",
    "specialty_clinic":   "SC",
    "preventive_health":  "PH",
    "chronic_management": "CM",
}

PROGRAM_DISPLAY: Dict[str, str] = {
    "primary_care":       "Primary Care",
    "emergency_services": "Emergency Services",
    "specialty_clinic":   "Specialty Clinic",
    "preventive_health":  "Preventive Health",
    "chronic_management": "Chronic Management",
}

REGION_CODES: Dict[str, str] = {
    "North Reach":      "NR",
    "South Valley":     "SV",
    "East Plains":      "EP",
    "West Hills":       "WH",
    "Central Metro":    "CX",
    "Coastal District": "CD",
    "Mountain Zone":    "MZ",
    "Desert Corridor":  "DC",
    "River Basin":      "RB",
    "Forest County":    "FC",
    "Urban Core":       "UC",
    "Rural Network":    "RN",
}

# Fixed clinic IDs for North Reach primary_care (invariant across all seeds)
NR_URBAN: List[str] = ["U-201", "U-202", "U-203"]
NR_RURAL: List[str] = ["R-101", "R-102", "R-103", "R-104"]


# ── Utility ────────────────────────────────────────────────────────────────
def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def continuity_weighted_volume(patient_volume: float, continuity_score: float) -> float:
    return float(patient_volume) * float(continuity_score)


def missed_followup_burden(patient_volume: float, missed_followup_rate: float) -> float:
    return float(patient_volume) * float(missed_followup_rate)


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
        out = []
        for s in raw:
            try:
                out.append(int(s))
            except (TypeError, ValueError):
                pass
        if out:
            return out
    n = int(proto.get("required_seed_count_per_theme", 10) or 10)
    return [101 + 97 * i for i in range(max(1, n))]


def ordered_scenario_modes(package: Dict[str, Any]) -> List[str]:
    modes = package.get("theme_spec", {}).get("sampling_policy", {}).get("scenario_modes", [])
    out = [str(m).strip() for m in modes if str(m).strip()]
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
    t = rng.random() * total
    acc = 0.0
    for name, w in items:
        acc += max(0.0, float(w))
        if t <= acc:
            return str(name)
    return str(items[-1][0])


def choose_scenario_mode(package: Dict[str, Any], seed: int, rng: random.Random) -> str:
    modes = ordered_scenario_modes(package)
    recommended = parse_seed_plan(package)
    if seed in recommended:
        idx = recommended.index(seed)
        return modes[idx % len(modes)]

    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    priors = policy.get("mode_priors")
    if isinstance(priors, dict) and priors:
        usable = {
            str(k): float(v)
            for k, v in priors.items()
            if str(k) in modes
        }
        if usable:
            return weighted_choice(rng, usable)
    return str(rng.choice(modes)) if modes else "baseline_hierarchy_composition"


def scenario_profile(scenario_mode: str) -> Dict[str, Any]:
    profile: Dict[str, Any] = {
        "north_other_program_count": (2, 4),
        "north_other_volume": (5_000, 26_000),
        "north_other_cont": (0.42, 0.68),
        "north_other_mfr": (0.18, 0.42),
        "sv_rank2_prob": 0.55,
        "sv_rank2_frac": (0.67, 0.79),
        "sv_rank3_frac": (0.55, 0.65),
        "generic_frac": (0.28, 0.62),
        "challenger_pad": (0.03, 0.09),
        "generic_gap_prob": 0.06,
    }
    if scenario_mode == "branch_dominance":
        profile.update({
            "north_other_program_count": (3, 4),
            "north_other_volume": (8_000, 34_000),
            "north_other_cont": (0.46, 0.70),
            "north_other_mfr": (0.16, 0.38),
            "sv_rank2_prob": 0.82,
            "sv_rank2_frac": (0.69, 0.82),
            "sv_rank3_frac": (0.58, 0.68),
            "generic_frac": (0.24, 0.58),
            "generic_gap_prob": 0.05,
        })
    elif scenario_mode == "hidden_leaf_signal":
        profile.update({
            "north_other_program_count": (2, 3),
            "north_other_volume": (3_500, 20_000),
            "north_other_cont": (0.44, 0.66),
            "north_other_mfr": (0.18, 0.40),
            "sv_rank2_prob": 0.35,
            "sv_rank2_frac": (0.63, 0.74),
            "sv_rank3_frac": (0.50, 0.60),
            "generic_frac": (0.34, 0.70),
            "challenger_pad": (0.04, 0.11),
        })
    elif scenario_mode == "parent_leaf_reversal":
        profile.update({
            "north_other_program_count": (3, 4),
            "north_other_volume": (5_500, 24_000),
            "north_other_cont": (0.36, 0.58),
            "north_other_mfr": (0.24, 0.46),
            "sv_rank2_prob": 0.45,
            "sv_rank2_frac": (0.65, 0.76),
            "sv_rank3_frac": (0.52, 0.62),
            "generic_frac": (0.30, 0.67),
            "generic_gap_prob": 0.08,
        })
    elif scenario_mode == "optional_event_perturbation":
        profile.update({
            "north_other_program_count": (2, 3),
            "north_other_volume": (4_500, 22_000),
            "north_other_cont": (0.34, 0.56),
            "north_other_mfr": (0.26, 0.48),
            "sv_rank2_prob": 0.40,
            "sv_rank2_frac": (0.64, 0.75),
            "sv_rank3_frac": (0.52, 0.61),
            "generic_frac": (0.30, 0.66),
            "challenger_pad": (0.03, 0.10),
            "generic_gap_prob": 0.08,
        })
    return profile


def bounded_uniform(rng: random.Random, lo: float, hi: float) -> float:
    if hi <= lo:
        return lo
    return rng.uniform(lo, hi)


def n_from_range(rng: random.Random, bounds: Tuple[int, int]) -> int:
    lo, hi = int(bounds[0]), int(bounds[1])
    if hi <= lo:
        return lo
    return rng.randint(lo, hi)



# ── Clinic-level data structure ────────────────────────────────────────────
ClinicRow = Dict[str, Any]   # individual clinic record


def make_clinic(
    clinic_id: str,
    vol: float,
    cont: float,
    mfr: float,
    staffing: bool,
) -> ClinicRow:
    patient_volume = round(clamp(vol,  500.0,  85000.0), 0)
    continuity = round(clamp(cont, 0.15,   0.95),    4)
    missed = round(clamp(mfr,  0.05,   0.65),    4)
    return {
        "clinic_id":            clinic_id,
        "patient_volume":       patient_volume,
        "continuity_score":     continuity,
        "missed_followup_rate": missed,
        "continuity_weighted_volume": round(continuity_weighted_volume(patient_volume, continuity), 4),
        "missed_followup_burden": round(missed_followup_burden(patient_volume, missed), 4),
        "staffing_gap_flag":    bool(staffing),
    }


def enhance_challenger_region(clinics: List[ClinicRow], rng: random.Random) -> List[ClinicRow]:
    boosted: List[ClinicRow] = []
    for c in clinics:
        vol = float(c["patient_volume"]) * rng.uniform(1.12, 1.24)
        cont = float(c["continuity_score"]) * rng.uniform(0.98, 1.03)
        mfr = float(c["missed_followup_rate"]) * rng.uniform(0.95, 1.05)
        boosted.append(make_clinic(str(c["clinic_id"]), vol, cont, mfr, bool(c["staffing_gap_flag"])))
    return boosted


def attenuate_region(
    clinics: List[ClinicRow],
    rng: random.Random,
    volume_scale: Tuple[float, float],
) -> List[ClinicRow]:
    toned: List[ClinicRow] = []
    lo, hi = volume_scale
    for c in clinics:
        vol = float(c["patient_volume"]) * bounded_uniform(rng, lo, hi)
        toned.append(make_clinic(
            str(c["clinic_id"]),
            vol,
            float(c["continuity_score"]),
            float(c["missed_followup_rate"]),
            bool(c["staffing_gap_flag"]),
        ))
    return toned


# ── North Reach primary_care: FIXED 7-clinic structure ────────────────────
def gen_nr_primary_care(rng: random.Random, is_event: bool) -> List[ClinicRow]:
    clinics: List[ClinicRow] = []

    # Urban trio: high volume, high continuity
    for cid in NR_URBAN:
        vol  = rng.uniform(62_000, 78_000)
        cont = rng.uniform(0.83, 0.94)
        mfr  = rng.uniform(0.06, 0.13)
        clinics.append(make_clinic(cid, vol, cont, mfr, False))

    # Rural quartet: low volume, LOW continuity, always has staffing gap
    for cid in NR_RURAL:
        vol  = rng.uniform(500, 1_800)
        # In event mode rural crisis is worse
        cont_hi = 0.25 if not is_event else 0.18
        cont    = rng.uniform(0.15, cont_hi)
        mfr_lo  = 0.47 if not is_event else 0.56
        mfr     = rng.uniform(mfr_lo, 0.65)
        # In event mode R-103 gets a volume spike but continuity collapses further
        if is_event and cid == "R-103":
            vol  = rng.uniform(8_000, 14_000)
            cont = rng.uniform(0.12, 0.19)
            mfr  = rng.uniform(0.60, 0.65)
        clinics.append(make_clinic(cid, vol, cont, mfr, True))

    return clinics


ProgramSpec = Tuple[str, List[ClinicRow]]  # (program_name, clinics)


def gen_program_block(
    rng: random.Random,
    region_code: str,
    prog: str,
    n: int,
    vol_lo: float,
    vol_hi: float,
    cont_lo: float,
    cont_hi: float,
    mfr_lo: float,
    mfr_hi: float,
    gap_prob: float = 0.05,
) -> List[ClinicRow]:
    pc = PROGRAM_CODES[prog]
    clinics: List[ClinicRow] = []
    for i in range(n):
        cid  = f"{region_code}-{pc}-{i + 1:02d}"
        vol  = rng.uniform(vol_lo, vol_hi)
        cont = rng.uniform(cont_lo, cont_hi)
        mfr  = rng.uniform(mfr_lo, mfr_hi)
        gap  = rng.random() < gap_prob
        clinics.append(make_clinic(cid, vol, cont, mfr, gap))
    return clinics


# ── Region generators ──────────────────────────────────────────────────────
def gen_north_reach(rng: random.Random, scenario_mode: str) -> List[ProgramSpec]:
    is_event = scenario_mode == "optional_event_perturbation"
    profile = scenario_profile(scenario_mode)
    specs: List[ProgramSpec] = [("primary_care", gen_nr_primary_care(rng, is_event))]

    other = [p for p in PROGRAMS if p != "primary_care"]
    n_other = n_from_range(rng, profile["north_other_program_count"])
    for prog in rng.sample(other, n_other):
        n = rng.randint(6, 8)
        clinics = gen_program_block(
            rng, "NR", prog, n,
            vol_lo=profile["north_other_volume"][0], vol_hi=profile["north_other_volume"][1],
            cont_lo=profile["north_other_cont"][0], cont_hi=profile["north_other_cont"][1],
            mfr_lo=profile["north_other_mfr"][0],   mfr_hi=profile["north_other_mfr"][1],
            gap_prob=0.08,
        )
        specs.append((prog, clinics))
    return specs


def gen_south_valley(
    rng: random.Random,
    nr_total: float,
    rank2: bool,
    scenario_mode: str,
) -> List[ProgramSpec]:
    """
    South Valley: #2 or #3 by volume, #1 or #2 by mean continuity_score.
    All clinics have continuity_score >= 0.70.
    """
    profile = scenario_profile(scenario_mode)
    lo, hi = profile["sv_rank2_frac"] if rank2 else profile["sv_rank3_frac"]
    vol_frac = bounded_uniform(rng, lo, hi)
    target   = nr_total * vol_frac

    n_prog   = rng.randint(3, 5)
    progs    = rng.sample(PROGRAMS, n_prog)
    vpc      = target / n_prog
    specs: List[ProgramSpec] = []

    for prog in progs:
        n       = rng.randint(6, 8)
        vpc_cli = vpc / n
        clinics: List[ClinicRow] = []
        pc = PROGRAM_CODES[prog]
        for i in range(n):
            cid  = f"SV-{pc}-{i + 1:02d}"
            vol  = rng.uniform(vpc_cli * 0.65, vpc_cli * 1.35)
            cont = rng.uniform(0.72, 0.93)   # high continuity
            mfr  = rng.uniform(0.05, 0.21)
            gap  = rng.random() < 0.03
            clinics.append(make_clinic(cid, vol, cont, mfr, gap))
        specs.append((prog, clinics))

    return specs


_CONT_RANGES = {
    "high": (0.68, 0.92),
    "mid":  (0.60, 0.82),
    "low":  (0.60, 0.76),   # floor kept above NR mean to preserve invariant
}
_MFR_RANGES = {
    "high": (0.06, 0.22),
    "mid":  (0.12, 0.38),
    "low":  (0.24, 0.50),
}


def gen_generic_region(
    rng: random.Random,
    region: str,
    nr_total: float,
    rank_frac: float,
    cont_profile: str,
    scenario_mode: str,
) -> List[ProgramSpec]:
    rc      = REGION_CODES.get(region, region[:2].upper())
    target  = nr_total * rank_frac
    profile = scenario_profile(scenario_mode)
    n_prog  = rng.randint(3, 5)
    progs   = rng.sample(PROGRAMS, n_prog)
    vpc     = target / n_prog
    clo, chi = _CONT_RANGES.get(cont_profile, _CONT_RANGES["mid"])
    mlo, mhi = _MFR_RANGES.get(cont_profile, _MFR_RANGES["mid"])
    specs: List[ProgramSpec] = []

    for prog in progs:
        n       = rng.randint(6, 8)
        vpc_cli = vpc / n
        clinics: List[ClinicRow] = []
        pc = PROGRAM_CODES[prog]
        for i in range(n):
            cid  = f"{rc}-{pc}-{i + 1:02d}"
            vol  = rng.uniform(vpc_cli * 0.65, vpc_cli * 1.40)
            cont = rng.uniform(clo, chi)
            mfr  = rng.uniform(mlo, mhi)
            gap  = rng.random() < float(profile["generic_gap_prob"])
            clinics.append(make_clinic(cid, vol, cont, mfr, gap))
        specs.append((prog, clinics))

    return specs


# ── Aggregation helpers ────────────────────────────────────────────────────
def agg_vol(clinics: List[ClinicRow]) -> float:
    return sum(float(c["patient_volume"]) for c in clinics)


def weighted_cont_avg(clinics: List[ClinicRow]) -> float:
    tv = agg_vol(clinics)
    if tv <= 0:
        return 0.5
    return sum(float(c["continuity_score"]) * float(c["patient_volume"])
               for c in clinics) / tv


def weighted_mfr_avg(clinics: List[ClinicRow]) -> float:
    tv = agg_vol(clinics)
    if tv <= 0:
        return 0.3
    return sum(float(c["missed_followup_rate"]) * float(c["patient_volume"])
               for c in clinics) / tv


def mean_cont(clinics: List[ClinicRow]) -> float:
    if not clinics:
        return 0.5
    return sum(float(c["continuity_score"]) for c in clinics) / len(clinics)


# ── Build flat records + ECharts hierarchy tree ────────────────────────────
RegionSpec = Tuple[str, List[ProgramSpec]]


def build_tree_and_records(
    region_specs: List[RegionSpec],
    event_stage: str,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    flat: List[Dict[str, Any]] = []
    region_nodes: List[Dict[str, Any]] = []

    for region, prog_specs in region_specs:
        rc          = REGION_CODES.get(region, region[:2].upper())
        region_nid  = f"{rc}-REG"
        prog_nodes: List[Dict[str, Any]] = []
        all_reg_clinics: List[ClinicRow] = []

        for prog, clinics in prog_specs:
            pc       = PROGRAM_CODES[prog]
            prog_nid = f"{rc}-{pc}"
            clinic_nodes: List[Dict[str, Any]] = []

            for c in clinics:
                cid      = str(c["clinic_id"])
                clin_nid = f"{rc}-{pc}-{cid}"
                flat.append({
                    "node_id":              clin_nid,
                    "parent_id":            prog_nid,
                    "node_name":            cid,
                    "level_depth":          3,
                    "hierarchy_level":      "clinic",
                    "service_region":       region,
                    "care_program":         prog,
                    "clinic_id":            cid,
                    "patient_volume":       float(c["patient_volume"]),
                    "continuity_score":     float(c["continuity_score"]),
                    "missed_followup_rate": float(c["missed_followup_rate"]),
                    "continuity_weighted_volume": float(c["continuity_weighted_volume"]),
                    "missed_followup_burden": float(c["missed_followup_burden"]),
                    "staffing_gap_flag":    bool(c["staffing_gap_flag"]),
                    "event_stage":          event_stage,
                })
                clinic_nodes.append({
                    "name":                 cid,
                    "node_id":              clin_nid,
                    "service_region":       region,
                    "care_program":         prog,
                    "clinic_id":            cid,
                    "hierarchy_level":      "clinic",
                    "value":                [
                        float(c["patient_volume"]),
                        float(c["continuity_score"]),
                        float(c["missed_followup_rate"]),
                        float(c["continuity_weighted_volume"]),
                        float(c["missed_followup_burden"]),
                    ],
                    "missed_followup_rate": float(c["missed_followup_rate"]),
                    "continuity_weighted_volume": float(c["continuity_weighted_volume"]),
                    "missed_followup_burden": float(c["missed_followup_burden"]),
                    "staffing_gap_flag":    bool(c["staffing_gap_flag"]),
                })

            pv   = agg_vol(clinics)
            pc_  = weighted_cont_avg(clinics)
            pm_  = weighted_mfr_avg(clinics)
            pcw  = sum(float(x["continuity_weighted_volume"]) for x in clinics)
            pmb  = sum(float(x["missed_followup_burden"]) for x in clinics)
            disp = PROGRAM_DISPLAY.get(prog, prog.replace("_", " ").title())
            flat.append({
                "node_id":              prog_nid,
                "parent_id":            region_nid,
                "node_name":            disp,
                "level_depth":          2,
                "hierarchy_level":      "program",
                "service_region":       region,
                "care_program":         prog,
                "clinic_id":            None,
                "patient_volume":       round(pv, 0),
                "continuity_score":     round(pc_, 4),
                "missed_followup_rate": round(pm_, 4),
                "continuity_weighted_volume": round(pcw, 4),
                "missed_followup_burden": round(pmb, 4),
                "staffing_gap_flag":    False,
                "event_stage":          event_stage,
            })
            prog_nodes.append({
                "name":            disp,
                "node_id":         prog_nid,
                "service_region":  region,
                "care_program":    prog,
                "hierarchy_level": "program",
                "value":           [round(pv, 0), round(pc_, 4), round(pm_, 4), round(pcw, 4), round(pmb, 4)],
                "continuity_weighted_volume": round(pcw, 4),
                "missed_followup_burden": round(pmb, 4),
                "children":        clinic_nodes,
            })
            all_reg_clinics.extend(clinics)

        rv  = agg_vol(all_reg_clinics)
        rc_ = weighted_cont_avg(all_reg_clinics)
        rm_ = weighted_mfr_avg(all_reg_clinics)
        rcw = sum(float(x["continuity_weighted_volume"]) for x in all_reg_clinics)
        rmb = sum(float(x["missed_followup_burden"]) for x in all_reg_clinics)
        flat.append({
            "node_id":              region_nid,
            "parent_id":            "ROOT",
            "node_name":            region,
            "level_depth":          1,
            "hierarchy_level":      "region",
            "service_region":       region,
            "care_program":         None,
            "clinic_id":            None,
            "patient_volume":       round(rv, 0),
            "continuity_score":     round(rc_, 4),
            "missed_followup_rate": round(rm_, 4),
            "continuity_weighted_volume": round(rcw, 4),
            "missed_followup_burden": round(rmb, 4),
            "staffing_gap_flag":    False,
            "event_stage":          event_stage,
        })
        region_nodes.append({
            "name":            region,
            "node_id":         region_nid,
            "service_region":  region,
            "hierarchy_level": "region",
            "value":           [round(rv, 0), round(rc_, 4), round(rm_, 4), round(rcw, 4), round(rmb, 4)],
            "continuity_weighted_volume": round(rcw, 4),
            "missed_followup_burden": round(rmb, 4),
            "children":        prog_nodes,
        })

    # Root aggregate
    all_flat_clinics = [
        c
        for _, ps in region_specs
        for _, clinics in ps
        for c in clinics
    ]
    root_vol  = agg_vol(all_flat_clinics)
    root_cont = weighted_cont_avg(all_flat_clinics)
    root_mfr  = weighted_mfr_avg(all_flat_clinics)
    root_cwv  = sum(float(x["continuity_weighted_volume"]) for x in all_flat_clinics)
    root_mfb  = sum(float(x["missed_followup_burden"]) for x in all_flat_clinics)

    flat.append({
        "node_id":              "ROOT",
        "parent_id":            "",
        "node_name":            "Health Network",
        "level_depth":          0,
        "hierarchy_level":      "root",
        "service_region":       None,
        "care_program":         None,
        "clinic_id":            None,
        "patient_volume":       round(root_vol, 0),
        "continuity_score":     round(root_cont, 4),
        "missed_followup_rate": round(root_mfr, 4),
        "continuity_weighted_volume": round(root_cwv, 4),
        "missed_followup_burden": round(root_mfb, 4),
        "staffing_gap_flag":    False,
        "event_stage":          event_stage,
    })

    hierarchy_root = {
        "name":            "Health Network",
        "node_id":         "ROOT",
        "hierarchy_level": "root",
        "value":           [round(root_vol, 0), round(root_cont, 4), round(root_mfr, 4), round(root_cwv, 4), round(root_mfb, 4)],
        "continuity_weighted_volume": round(root_cwv, 4),
        "missed_followup_burden": round(root_mfb, 4),
        "children":        region_nodes,
    }

    flat.sort(key=lambda r: (int(r.get("level_depth") or 0), str(r.get("node_id") or "")))
    return flat, hierarchy_root


# ── Top-level make_hierarchy ───────────────────────────────────────────────
def make_hierarchy(
    seed: int,
    scenario_mode: str,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    rng      = random.Random(seed)
    profile  = scenario_profile(scenario_mode)
    is_event = scenario_mode == "optional_event_perturbation"
    ev_stage = "in_rural_crisis" if is_event else "before_rural_crisis"

    # 1. North Reach (fixed primary_care structure)
    nr_specs     = gen_north_reach(rng, scenario_mode)
    nr_clinics   = [c for _, cl in nr_specs for c in cl]
    nr_total     = agg_vol(nr_clinics)

    # 2. South Valley (#2 or #3 by volume, high continuity)
    rank2        = rng.random() < float(profile["sv_rank2_prob"])
    sv_specs     = gen_south_valley(rng, nr_total, rank2, scenario_mode)
    sv_clinics   = [c for _, cl in sv_specs for c in cl]
    sv_total     = agg_vol(sv_clinics)

    # 3. Remaining 10 regions
    remaining    = [r for r in REGIONS if r not in ("North Reach", "South Valley")]
    rng.shuffle(remaining)

    region_specs: List[RegionSpec] = [
        ("North Reach", nr_specs),
        ("South Valley", sv_specs),
    ]
    challenger_region = rng.choice(remaining) if (remaining and not rank2) else None

    for reg in remaining:
        sv_frac = sv_total / nr_total if nr_total > 0 else 0.60
        if reg == challenger_region:
            c_lo = min(0.88, sv_frac + profile["challenger_pad"][0])
            c_hi = min(0.94, sv_frac + profile["challenger_pad"][1])
            rank_frac = bounded_uniform(rng, c_lo, c_hi)
        else:
            max_frac = min(profile["generic_frac"][1], sv_frac - (0.02 if rank2 else 0.04))
            min_frac = min(profile["generic_frac"][0], max_frac - 0.02)
            rank_frac = bounded_uniform(rng, max(min_frac, 0.22), max(max_frac, 0.24))

        # Continuity profile: Urban Core and Central Metro tend to be healthier
        roll = rng.random()
        if reg in ("Urban Core", "Central Metro"):
            cp = "high" if roll > 0.25 else "mid"
        elif reg in ("Rural Network", "Mountain Zone", "Desert Corridor"):
            cp = "low" if roll > 0.35 else "mid"
        else:
            cp = "high" if roll > 0.55 else ("low" if roll < 0.20 else "mid")
        if reg == challenger_region and cp == "high":
            cp = "mid"

        specs = gen_generic_region(rng, reg, nr_total, rank_frac, cp, scenario_mode)
        if reg == challenger_region:
            specs = [(prog, enhance_challenger_region(clinics, rng)) for prog, clinics in specs]
        elif not rank2:
            specs = [(prog, attenuate_region(clinics, rng, (0.95, 0.99))) for prog, clinics in specs]
        region_specs.append((reg, specs))

    records, hierarchy_root = build_tree_and_records(region_specs, ev_stage)
    return records, hierarchy_root


# ── Validation ────────────────────────────────────────────────────────────
def validate(
    records: List[Dict[str, Any]],
    hierarchy_root: Dict[str, Any],
) -> Tuple[bool, str]:
    clinics = [r for r in records if r.get("hierarchy_level") == "clinic"]
    regions = [r for r in records if r.get("hierarchy_level") == "region"]

    # Clinic count
    if len(clinics) < 70:
        return False, f"clinic count {len(clinics)} < 70"

    # NR is #1 by patient_volume
    region_vol = {r["service_region"]: float(r["patient_volume"]) for r in regions}
    sorted_rv  = sorted(region_vol.items(), key=lambda x: x[1], reverse=True)
    if not sorted_rv or sorted_rv[0][0] != "North Reach":
        return False, f"NR not #1 by volume, got {sorted_rv[0][0] if sorted_rv else 'none'}"

    # NR urban clinics: volume > 60000, continuity > 0.80
    nr_urban = [c for c in clinics if c.get("clinic_id") in NR_URBAN]
    if len(nr_urban) != 3:
        return False, f"NR urban count {len(nr_urban)} != 3"
    for c in nr_urban:
        if float(c["patient_volume"]) <= 60_000:
            return False, f"NR urban {c['clinic_id']} volume {c['patient_volume']} <= 60000"
        if float(c["continuity_score"]) <= 0.80:
            return False, f"NR urban {c['clinic_id']} continuity {c['continuity_score']} <= 0.80"

    # NR rural clinics: continuity < 0.35
    nr_rural = [c for c in clinics if c.get("clinic_id") in NR_RURAL]
    if len(nr_rural) != 4:
        return False, f"NR rural count {len(nr_rural)} != 4"
    for c in nr_rural:
        if float(c["continuity_score"]) >= 0.35:
            return False, f"NR rural {c['clinic_id']} continuity {c['continuity_score']} >= 0.35"

    # NR must rank last (#12) by unweighted mean continuity_score
    region_mean_cont: Dict[str, float] = {}
    for region in REGIONS:
        rc = [c for c in clinics if c.get("service_region") == region]
        if rc:
            region_mean_cont[region] = mean_cont(rc)

    if region_mean_cont:
        sorted_rc = sorted(region_mean_cont.items(), key=lambda x: x[1])
        if sorted_rc[0][0] != "North Reach":
            return False, f"NR not last by mean continuity; got {sorted_rc[0][0]}"

    # Tree not empty
    if not hierarchy_root.get("children"):
        return False, "empty tree"

    # Unique node_ids
    seen: set = set()
    for r in records:
        nid = str(r.get("node_id") or "")
        if nid in seen:
            return False, f"duplicate node_id {nid}"
        seen.add(nid)

    return True, "ok"


def generate_with_retries(
    seed: int,
    scenario_mode: str,
    max_trials: int = 16,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    for t in range(max_trials):
        eff = seed + t * 9_973
        try:
            recs, root = make_hierarchy(eff, scenario_mode)
            ok, _ = validate(recs, root)
            if ok:
                return recs, root
        except Exception:
            continue
    # Final attempt — raise if still invalid
    recs, root = make_hierarchy(seed + 133_331, scenario_mode)
    ok, msg = validate(recs, root)
    if not ok:
        raise RuntimeError(f"validation failed after {max_trials} retries: {msg}")
    return recs, root


# ── Story metadata ─────────────────────────────────────────────────────────
def build_story_metadata(
    records: List[Dict[str, Any]],
    scenario_mode: str,
    hierarchy_root: Dict[str, Any],
) -> Dict[str, Any]:
    clinics = [r for r in records if r.get("hierarchy_level") == "clinic"]
    regions = [r for r in records if r.get("hierarchy_level") == "region"]

    # Volume rank
    region_vol   = {r["service_region"]: float(r["patient_volume"]) for r in regions}
    vol_ranking  = sorted(region_vol.items(), key=lambda x: x[1], reverse=True)
    nr_vol_rank  = next((i + 1 for i, (rg, _) in enumerate(vol_ranking)
                         if rg == "North Reach"), -1)

    # Mean continuity rank
    region_mc    = {}
    for reg in REGIONS:
        rc = [c for c in clinics if c.get("service_region") == reg]
        if rc:
            region_mc[reg] = mean_cont(rc)
    cont_ranking = sorted(region_mc.items(), key=lambda x: x[1])
    nr_cont_rank = next((i + 1 for i, (rg, _) in enumerate(cont_ranking)
                         if rg == "North Reach"), -1)

    # Rural clinic details
    rural        = [c for c in clinics if c.get("clinic_id") in NR_RURAL]
    worst_rural  = min(rural, key=lambda c: float(c["continuity_score"])) if rural else {}

    # Network totals
    root_vol = float(hierarchy_root.get("value", [0])[0])
    nr_vol   = region_vol.get("North Reach", 0.0)

    return {
        "dominant_region":            "North Reach",
        "north_reach_volume_rank":    nr_vol_rank,
        "north_reach_continuity_rank": nr_cont_rank,
        "north_reach_volume_pct":     round(nr_vol / root_vol, 4) if root_vol > 0 else 0.0,
        "worst_continuity_clinic":    str(worst_rural.get("clinic_id", "")),
        "worst_continuity_score":     float(worst_rural.get("continuity_score", 0)),
        "rural_crisis_active":        scenario_mode == "optional_event_perturbation",
        "second_largest_region":      vol_ranking[1][0] if len(vol_ranking) > 1 else "",
        "resilient_region":           cont_ranking[-1][0] if cont_ranking else "",
        "network_total_volume":       round(root_vol, 0),
        "scenario_note":              scenario_mode,
    }


def applied_mechanisms(mode: str) -> List[str]:
    base = ["branch_dominance", "parent_leaf_reversal", "hidden_small_leaf_signal"]
    if mode == "hidden_leaf_signal":
        return base + ["within_parent_imbalance"]
    if mode == "parent_leaf_reversal":
        return base + ["rank_inversion"]
    if mode == "optional_event_perturbation":
        return base + ["rural_crisis_event", "leaf_explosion"]
    if mode == "branch_dominance":
        return ["branch_dominance", "hidden_small_leaf_signal"]
    return base


# ── Instance builder ───────────────────────────────────────────────────────
def build_instance(
    package: Dict[str, Any],
    seed: int,
    seed_id: str,
    instance_index: int,
) -> Dict[str, Any]:
    rng            = random.Random(seed)
    scenario_mode  = choose_scenario_mode(package, seed, rng)
    records, hroot = generate_with_retries(seed, scenario_mode)

    title = (
        package.get("theme", {}).get("title")
        or package.get("theme_spec", {}).get("theme_id")
        or THEME_ID
    )
    story = build_story_metadata(records, scenario_mode, hroot)
    story["interaction_justification"] = package.get("theme", {}).get(
        "interaction_justification", []
    )

    out: Dict[str, Any] = {
        "instance_id":      f"{THEME_ID}_i{instance_index:03d}",
        "theme_id":         THEME_ID,
        "title":            str(title),
        "chart_type":       CHART_TYPE,
        "chart_slug":       CHART_TYPE,
        "scenario_mode":    scenario_mode,
        "seed_id":          seed_id,
        "derived_seed":     int(seed),
        "applied_mechanisms": applied_mechanisms(scenario_mode),
        "applied_events":   [],
        "field_roles": {
            "id":       "node_id",
            "parent":   "parent_id",
            "label":    "clinic_id",
            "value":    "patient_volume",
            "color":    "continuity_score",
            "risk":     "missed_followup_rate",
            "value_options": [
                "patient_volume",
                "continuity_weighted_volume",
                "missed_followup_burden",
            ],
            "group":    "service_region",
        },
        "story_metadata": story,
        "payload": {
            "kind":             "treemap_hierarchy",
            "records":          records,
            "hierarchy_root":   hroot,
            "series_configuration": {
                "label_field":          "clinic_id",
                "value_field":          "patient_volume",
                "secondary_value_field":"continuity_score",
            },
        },
        "chart_config": {
            "metric_fields":   [
                "patient_volume",
                "continuity_score",
                "missed_followup_rate",
                "continuity_weighted_volume",
                "missed_followup_burden",
            ],
            "default_metric":  "patient_volume",
            "color_metrics":   ["patient_volume", "continuity_score", "missed_followup_rate"],
            "metric_modes": {
                "patient_volume": {
                    "label": "Patient Volume",
                    "area_field": "patient_volume",
                    "color_field": "patient_volume",
                    "area_agg": "sum",
                    "color_agg": "sum",
                },
                "continuity_score": {
                    "label": "Continuity Score",
                    "area_field": "continuity_weighted_volume",
                    "color_field": "continuity_score",
                    "area_agg": "sum",
                    "color_agg": "volume_weighted_mean",
                },
                "missed_followup_rate": {
                    "label": "Missed Followup",
                    "area_field": "missed_followup_burden",
                    "color_field": "missed_followup_rate",
                    "area_agg": "sum",
                    "color_agg": "volume_weighted_mean",
                },
            },
            "visual_dimension": {
                "patient_volume":       0,
                "continuity_score":     1,
                "missed_followup_rate": 2,
                "continuity_weighted_volume": 3,
                "missed_followup_burden": 4,
            },
            "animation": False,
        },
    }

    if _LAYOUT:
        try:
            out["layout"] = get_layout_payload("L01", CHART_TYPE)
        except Exception:
            pass

    return out


# ── CLI ────────────────────────────────────────────────────────────────────
def ensure_writable(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"exists (use --overwrite): {path}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate treemap_01 data JSON files.")
    ap.add_argument("--package",       default=str(_THEME_DIR / DEFAULT_PACKAGE),
                    help="path to zzz_treemap_01_package_re.json")
    ap.add_argument("--output",        default=str(DEFAULT_OUT_DIR),
                    help="output directory or single JSON file")
    ap.add_argument("--seed",          type=int, default=101)
    ap.add_argument("--count",         type=int, default=1)
    ap.add_argument("--instance-index",type=int, default=1)
    ap.add_argument("--overwrite",     action="store_true")
    ap.add_argument("--seed-plan",     action="store_true",
                    help="generate all seeds from package seed_protocol")
    args = ap.parse_args()

    pkg_path = _theme_path(args.package)
    package  = load_json(pkg_path)
    out_path = _theme_path(args.output)

    jobs: List[Tuple[int, str, Path, int]] = []
    if args.seed_plan:
        seeds   = parse_seed_plan(package)
        out_dir = out_path if out_path.suffix.lower() != ".json" else out_path.parent
        for i, s in enumerate(seeds, start=1):
            sid      = f"seed{i:02d}"
            out_file = out_dir / f"{THEME_ID}_{sid}.json"
            jobs.append((s, sid, out_file, args.instance_index + i - 1))
    else:
        if out_path.suffix.lower() == ".json":
            jobs.append((args.seed, "seed01", out_path, args.instance_index))
        else:
            for i in range(args.count):
                s        = args.seed + i
                sid      = f"seed{args.instance_index + i:02d}"
                out_file = out_path / f"{THEME_ID}_{sid}.json"
                jobs.append((s, sid, out_file, args.instance_index + i))

    written = 0
    for s, sid, out_file, idx in jobs:
        ensure_writable(out_file, args.overwrite)
        payload = build_instance(package, s, sid, idx)
        save_json(out_file, payload)
        written += 1
        print(f"[ok] {out_file}")

    print(json.dumps({"written": written, "seed_plan": bool(args.seed_plan)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
