#!/usr/bin/env python3
"""pie_02 — two-layer pie (inner repair_family × outer repair_subcategory), stdlib only.

Reads zzz_pie_02_package_re.json. Outputs 54 rows (18 subcategories × 3 vehicle_age_band).
Constraints (soft-enforced): aggregate electrical > tire; midlife tire > electrical;
old cohort smaller vehicle_count but high electrical spend.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "pie_02"
DEFAULT_SEED_COUNT = 10
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

SUBCATEGORIES = [
    "battery_system",
    "alternator_charging",
    "wiring_harness",
    "sensor_module",
    "front_tire_replacement",
    "rear_tire_replacement",
    "tire_rotation_service",
    "tire_pressure_system",
    "brake_pad_service",
    "brake_rotor_service",
    "brake_fluid_service",
    "brake_calibration",
    "radiator_service",
    "coolant_flush",
    "water_pump_replacement",
    "dent_repair",
    "paint_refinishing",
    "glass_replacement",
]

SUB_TO_FAMILY: Dict[str, str] = {
    "battery_system": "electrical",
    "alternator_charging": "electrical",
    "wiring_harness": "electrical",
    "sensor_module": "electrical",
    "front_tire_replacement": "tire",
    "rear_tire_replacement": "tire",
    "tire_rotation_service": "tire",
    "tire_pressure_system": "tire",
    "brake_pad_service": "brake",
    "brake_rotor_service": "brake",
    "brake_fluid_service": "brake",
    "brake_calibration": "brake",
    "radiator_service": "cooling",
    "coolant_flush": "cooling",
    "water_pump_replacement": "cooling",
    "glass_replacement": "glass",
    "dent_repair": "cosmetic",
    "paint_refinishing": "cosmetic",
}

FAMILY_ORDER = ["electrical", "tire", "brake", "cooling", "glass", "cosmetic"]
BANDS = ["new", "midlife", "old"]
STAGES = ["before_filter", "midlife_filtered", "old_filtered"]


def load_spec(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def family_sum(rows: List[Dict[str, Any]], fam: str, field: str, band: str | None = None) -> float:
    s = 0.0
    for r in rows:
        if SUB_TO_FAMILY.get(str(r.get("repair_subcategory")), "") != fam:
            continue
        if band is not None and str(r.get("vehicle_age_band")) != band:
            continue
        s += float(r.get(field) or 0)
    return s


def sub_sum(rows: List[Dict[str, Any]], sub: str, field: str, band: str | None = None) -> float:
    s = 0.0
    for r in rows:
        if str(r.get("repair_subcategory")) != sub:
            continue
        if band is not None and str(r.get("vehicle_age_band")) != band:
            continue
        s += float(r.get(field) or 0)
    return s


def enforce_constraints(rows: List[Dict[str, Any]], rng: random.Random) -> None:
    """Aggregate electrical > tire; midlife tire > electrical."""
    for _ in range(100):
        el_agg = family_sum(rows, "electrical", "repair_cost", None)
        ti_agg = family_sum(rows, "tire", "repair_cost", None)
        el_mid = family_sum(rows, "electrical", "repair_cost", "midlife")
        ti_mid = family_sum(rows, "tire", "repair_cost", "midlife")
        ok_agg = el_agg > ti_agg * 1.02
        ok_mid = ti_mid > el_mid * 1.03
        if ok_agg and ok_mid:
            return
        for r in rows:
            sub = str(r.get("repair_subcategory"))
            fam = SUB_TO_FAMILY.get(sub, "")
            band = str(r.get("vehicle_age_band"))
            c = float(r.get("repair_cost") or 0)
            if not ok_agg and fam == "electrical":
                r["repair_cost"] = int(round(max(5000.0, min(850000.0, c * 1.06))))
            elif not ok_agg and fam == "tire":
                r["repair_cost"] = int(round(max(5000.0, min(850000.0, c * 0.96))))
            if not ok_mid and band == "midlife":
                if fam == "tire":
                    r["repair_cost"] = int(round(max(5000.0, min(850000.0, c * 1.05))))
                elif fam == "electrical":
                    r["repair_cost"] = int(round(max(5000.0, min(850000.0, c * 0.94))))
        # re-derive risk_score bounds
        for r in rows:
            r["risk_score"] = round(max(1.0, min(100.0, float(r.get("risk_score") or 50))), 2)


def generate_records(rng: random.Random) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    # Band total spend pools
    tot_new = rng.uniform(2_200_000.0, 3_800_000.0)
    tot_mid = rng.uniform(6_500_000.0, 9_200_000.0)
    tot_old = rng.uniform(1_200_000.0, 2_400_000.0)
    band_totals = {"new": tot_new, "midlife": tot_mid, "old": tot_old}

    for band in BANDS:
        pool = band_totals[band]
        # Base weights: old favors electrical; midlife favors tire; new mixed
        weights: Dict[str, float] = {}
        for sub in SUBCATEGORIES:
            fam = SUB_TO_FAMILY[sub]
            w = rng.uniform(0.35, 1.1)
            if band == "old" and fam == "electrical":
                w *= rng.uniform(2.2, 3.5)
            if band == "old" and fam == "tire":
                w *= rng.uniform(0.35, 0.65)
            if band == "midlife" and fam == "tire":
                w *= rng.uniform(2.0, 3.0)
            if band == "midlife" and fam == "electrical":
                w *= rng.uniform(0.45, 0.75)
            if band == "new":
                w *= rng.uniform(0.8, 1.2)
            weights[sub] = max(0.05, w)
        ws = sum(weights.values())
        for sub in SUBCATEGORIES:
            share = weights[sub] / ws
            cost = max(5000.0, min(850000.0, pool * share))
            cost = int(round(cost))
            fam = SUB_TO_FAMILY[sub]
            # vehicle_count: midlife largest, old smallest
            if band == "midlife":
                vc = int(rng.uniform(280, 420))
            elif band == "old":
                vc = int(rng.uniform(18, 55))
            else:
                vc = int(rng.uniform(90, 220))
            # risk_score higher for electrical in old
            base_r = rng.uniform(12, 88)
            if fam == "electrical" and band == "old":
                base_r = rng.uniform(55, 96)
            if fam == "tire" and band == "midlife":
                base_r = rng.uniform(35, 75)
            risk = round(max(1.0, min(100.0, base_r)), 2)
            stage = rng.choice(STAGES)
            rows.append(
                {
                    "repair_subcategory": sub,
                    "repair_family": fam,
                    "repair_cost": cost,
                    "vehicle_age_band": band,
                    "risk_score": risk,
                    "vehicle_count": vc,
                    "stage_code": stage,
                    "stage_label": stage.replace("_", " "),
                }
            )

    enforce_constraints(rows, rng)
    return rows


def scenario_mode_from_package(spec: Dict[str, Any], rng: random.Random) -> str:
    sp = (spec.get("theme_spec") or {}).get("sampling_policy") or {}
    pri = sp.get("mode_priors") or {}
    if pri:
        ms = list(pri.keys())
        ws = [float(pri[m]) for m in ms]
        return str(rng.choices(ms, weights=ws, k=1)[0])
    return str(rng.choice(sp.get("scenario_modes") or ["baseline_composition"]))


def build_payload(package: Dict[str, Any], seed_val: int, seed_idx: int) -> Dict[str, Any]:
    rng = random.Random(seed_val)
    theme = package.get("theme") or {}
    records = generate_records(rng)
    mode = scenario_mode_from_package(package, rng)

    el = family_sum(records, "electrical", "repair_cost", None)
    ti = family_sum(records, "tire", "repair_cost", None)

    # Leaders (subcategory) in aggregate vs midlife
    def top_sub(band: str | None) -> str:
        best = ""
        best_v = -1.0
        for sub in SUBCATEGORIES:
            v = sub_sum(records, sub, "repair_cost", band)
            if v > best_v:
                best_v = v
                best = sub
        return best

    vis = top_sub(None)
    hid = top_sub("midlife")

    instance_id = f"{THEME_SLUG}_seed{seed_idx:02d}_{seed_val}"
    theme_id = str(theme.get("theme_id") or THEME_SLUG)

    return {
        "instance_id": instance_id,
        "theme_id": theme_id,
        "title": str(theme.get("title") or THEME_SLUG),
        "chart_type": str(package.get("chart_type") or "pie"),
        "chart_slug": str(package.get("theme_package_id") or THEME_SLUG),
        "scenario_mode": mode,
        "seed_id": f"seed_{seed_idx:02d}",
        "derived_seed": int(seed_val),
        "variation_profile": {"seed_id": f"seed_{seed_idx:02d}", "generator": THEME_SLUG},
        "applied_mechanisms": [
            x.get("mechanism_name")
            for x in ((package.get("theme_spec") or {}).get("generation_mechanisms") or [])
            if x.get("mechanism_name")
        ][:3],
        "applied_events": [],
        "field_roles": {
            "category_field": "repair_family",
            "leaf_field": "repair_subcategory",
            "group_field": "vehicle_age_band",
            "metrics": ["repair_cost", "risk_score"],
        },
        "chart_config": {"metric_fields": ["repair_cost", "risk_score"]},
        "story_metadata": {
            "visible_leader": vis,
            "hidden_winner": hid,
            "aggregate_electrical_total": round(el, 2),
            "aggregate_tire_total": round(ti, 2),
            "baseline_group": "new",
            "filtered_group": "midlife",
        },
        "payload": {"kind": "tabular", "records": records},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="pie_02 tabular JSON (two-layer pie)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--instance-index", type=int, default=1)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_pie_02_package_re.json"
    package = load_spec(pkg_path)
    out_dir = Path(args.output) if args.output else root / "outputs" / "data_json"

    seeds = RECOMMENDED_SEEDS[:DEFAULT_SEED_COUNT]
    if args.seed_plan:
        targets = [(i + 1, seeds[i]) for i in range(min(len(seeds), DEFAULT_SEED_COUNT))]
    else:
        n = int(args.count or 1)
        base = int(args.seed) if args.seed is not None else seeds[0]
        targets = [(args.instance_index + i, base + i * 97) for i in range(n)]

    written = 0
    out_dir.mkdir(parents=True, exist_ok=True)
    for idx, sv in targets:
        payload = build_payload(package, sv, idx)
        fname = f"{THEME_SLUG}_seed{idx:02d}.json"
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            print(f"[skip] exists {fname}")
            continue
        write_json(target, payload)
        written += 1
        sm = payload.get("story_metadata") or {}
        print(
            f"[ok] {fname}  leader={sm.get('visible_leader')}  "
            f"midlife_top={sm.get('hidden_winner')}  el_agg={sm.get('aggregate_electrical_total'):.0f}"
        )
    print(json.dumps({"written": written, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
