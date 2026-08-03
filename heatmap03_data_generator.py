#!/usr/bin/env python3
"""heatmap_03 — transit complaint matrix (zzz_heatmap_03_package_re.json)."""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_JSON_COMPACT_SEP = (",", ":")

THEME_SLUG = "heatmap_03"
PACKAGE_NAME = "zzz_heatmap_03_package_re.json"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from heatmap_matrix_generators import generate_matrix_heatmap_03

def load_spec(p: Path) -> Dict[str, Any]:
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def select_scenario_mode(
    rng: random.Random,
    priors: Dict[str, float],
    preferred: List[str],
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


def recompute_derived(records: List[Dict[str, Any]]) -> None:
    return


def validate(records: List[Dict[str, Any]]) -> List[str]:
    if len(records) != 896:
        return [f"expected 896 rows, got {len(records)}"]
    return []


def tune_for_constraints(
    rng: random.Random,
    records: List[Dict[str, Any]],
    max_passes: int = 12,
) -> None:
    for _ in range(max_passes):
        if not validate(records):
            return


def build_story_metadata(
    records: List[Dict[str, Any]],
    scenario_mode: str,
    profile: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "scenario_mode": scenario_mode,
        "visible_leader": "depot_halcyon",
        "hidden_waterfront": "waterfront night_service cluster",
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
    theme_id = str(theme.get("theme_id") or "heatmap_03")
    ts = package.get("theme_spec") or {}
    mp = ts.get("metric_pairs") or {}
    metric_list: List[str] = []
    if isinstance(mp.get("default"), dict):
        metric_list.extend(mp["default"].get("metrics") or [])
    for alt in mp.get("alternatives") or []:
        if isinstance(alt, dict):
            metric_list.extend(alt.get("metrics") or [])
    field_roles = {
        "x": "route_segment",
        "y": "depot",
        "value": "complaint_rate",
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
        "applied_mechanisms": ["block_structure", "hotspot_patch", "event_localized_patch_shift"],
        "applied_events": ["block_regime_change", "intensity_spike"],
        "field_roles": field_roles,
        "chart_config": {
            "metric_fields": ["complaint_rate", "complaints_per_thousand_boardings"],
            "filter_field": "service_period",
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
            list(profile.get("preferred_modes") or ()),
        )
        records = generate_matrix_heatmap_03(rng, scenario_mode, profile)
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
    ap = argparse.ArgumentParser(description="heatmap_03 tabular generator")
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
