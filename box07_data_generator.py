#!/usr/bin/env python3
"""
box_07 — retrofit packages × energy_savings_pct (zzz_box_07_package_re.json).

输出：
  - 数据 JSON → Box/box_07/outputs/data_json/

Guardrails（与 package narrative 对齐）：
  - 聚合视图下 Package_E 中位数 > Package_C
  - Package_E 在 older_sealed 的负收益占比（占 E 全部负样本）≥ 30%
  - Package_C 的 IQR 明显小于 Package_E（约 40% 更紧）
  - optional_event_perturbation：第 12–15 月对 E×older_sealed 施加额外下行冲击
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from layout_utils import get_layout_payload

    _LAYOUT = True
except ImportError:
    _LAYOUT = False

THEME_ID = "box_07"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

GREEK = [
    "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta",
    "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi", "Rho",
    "Sigma", "Tau", "Upsilon", "Phi", "Chi", "Psi", "Omega",
]
BLDG_28 = [f"Bldg_{g}" for g in GREEK] + ["Bldg_Alpha2", "Bldg_Beta2", "Bldg_Gamma2", "Bldg_Delta2"]
PACKAGES = ["Package_A", "Package_B", "Package_C", "Package_D", "Package_E"]
ENVELOPES = ["modern_insulated", "older_sealed", "mixed_heritage", "new_construction"]
MOISTURE = ["low", "moderate", "high"]
P_LO, P_HI = -15.0, 45.0

# 每个包内各 envelope 最低样本（见 subgroup_sampling_contract）
MIN_ENV = {"older_sealed": 15, "modern_insulated": 15, "mixed_heritage": 10, "new_construction": 10}


def load_spec(p: Path) -> Dict[str, Any]:
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _pct(vals: Sequence[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    if n == 1:
        return float(s[0])
    k = (n - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, n - 1)
    return float(s[f] + (k - f) * (s[c] - s[f]))


def _median(vals: Sequence[float]) -> float:
    return float(statistics.median(vals)) if vals else 0.0


def _iqr(vals: Sequence[float]) -> float:
    return _pct(vals, 75) - _pct(vals, 25)


def _sync_row(r: Dict[str, Any]) -> None:
    v = float(r["energy_savings_pct"])
    r["negative_savings_flag"] = v < 0


def _alloc_envelope_counts(rng: random.Random, total: int) -> Dict[str, int]:
    """满足各 envelope 下限后随机分配剩余名额。"""
    base = dict(MIN_ENV)
    used = sum(base.values())
    assert total >= used
    rest = total - used
    keys = list(ENVELOPES)
    for _ in range(rest):
        base[rng.choice(keys)] += 1
    return base


def _sample_month(rng: random.Random) -> int:
    return rng.randint(1, 18)


def _sample_savings(
    rng: random.Random,
    pkg: str,
    env: str,
    mode: str,
    month: int,
) -> float:
    """核心分布：E 在非 old 上偏高；E×older_sealed 长尾 + 负收益。"""
    if pkg == "Package_C":
        v = rng.gauss(25.8, 2.1)
        if rng.random() < 0.06:
            v += rng.uniform(-2.0, 2.0)
        return round(_clamp(v, 17.0, 33.0), 1)

    if pkg == "Package_E":
        if env == "older_sealed":
            if rng.random() < 0.38:
                v = rng.uniform(P_LO + 0.5, 4.5)
            elif rng.random() < 0.42:
                v = rng.triangular(4.0, 26.0, 10.0)
            else:
                v = rng.gauss(12.0, 7.5)
            if mode in ("tail_risk_stress", "optional_event_perturbation") and rng.random() < 0.18:
                v -= rng.uniform(3.0, 11.0)
            if mode == "optional_event_perturbation" and 12 <= month <= 15 and rng.random() < 0.55:
                v -= rng.uniform(4.0, 14.0)
            return round(_clamp(v, P_LO, P_HI), 1)
        # 非 old_sealed：E 仍保持高典型收益
        v = rng.triangular(22.0, min(P_HI, 41.0), 33.0)
        if rng.random() < 0.1:
            v -= rng.uniform(0.0, 6.0)
        return round(_clamp(v, P_LO, P_HI), 1)

    if pkg == "Package_D":
        v = rng.gauss(21.0, 3.5)
        return round(_clamp(v, 10.0, 36.0), 1)
    if pkg == "Package_B":
        v = rng.gauss(17.5, 3.8)
        return round(_clamp(v, 8.0, 34.0), 1)
    # Package_A
    v = rng.gauss(14.0, 3.2)
    return round(_clamp(v, 6.0, 30.0), 1)


def _apply_mode_jitter(
    rng: random.Random,
    records: List[Dict[str, Any]],
    mode: str,
) -> None:
    if mode == "spread_divergence":
        for r in records:
            if r["retrofit_package"] == "Package_E" and rng.random() < 0.08:
                r["energy_savings_pct"] = round(
                    _clamp(float(r["energy_savings_pct"]) + rng.uniform(-6.0, 8.0), P_LO, P_HI),
                    1,
                )
                _sync_row(r)
    elif mode == "subgroup_variability_reversal":
        for r in records:
            if (
                r["retrofit_package"] == "Package_E"
                and r["envelope_type"] == "older_sealed"
                and rng.random() < 0.12
            ):
                r["energy_savings_pct"] = round(
                    _clamp(float(r["energy_savings_pct"]) - rng.uniform(2.0, 9.0), P_LO, P_HI),
                    1,
                )
                _sync_row(r)


def _by_pkg_vals(records: List[Dict[str, Any]], pkg: str) -> List[float]:
    return [float(r["energy_savings_pct"]) for r in records if str(r.get("retrofit_package")) == pkg]


def _affine_shift_package(records: List[Dict[str, Any]], pkg: str, delta: float) -> None:
    for r in records:
        if str(r.get("retrofit_package")) != pkg:
            continue
        r["energy_savings_pct"] = round(_clamp(float(r["energy_savings_pct"]) + delta, P_LO, P_HI), 1)
        _sync_row(r)


def _enforce_median_gap(records: List[Dict[str, Any]], rng: random.Random) -> None:
    """E 中位数 > C 中位数；必要时整体平移。"""
    for _ in range(80):
        e = _by_pkg_vals(records, "Package_E")
        c = _by_pkg_vals(records, "Package_C")
        if not e or not c:
            return
        gap = _median(e) - _median(c)
        if gap > 1.2:
            return
        _affine_shift_package(records, "Package_E", rng.uniform(0.8, 2.2))
        _affine_shift_package(records, "Package_C", -rng.uniform(0.2, 0.9))


def _enforce_median_order(records: List[Dict[str, Any]], rng: random.Random) -> None:
    """聚合顺序：E > C > D > B > A（软约束，多次微调）。"""
    order = ["Package_E", "Package_C", "Package_D", "Package_B", "Package_A"]
    for _ in range(120):
        meds = {p: _median(_by_pkg_vals(records, p)) for p in PACKAGES}
        ok = True
        for i in range(len(order) - 1):
            hi, lo = order[i], order[i + 1]
            if meds[hi] <= meds[lo] + 0.35:
                ok = False
                _affine_shift_package(records, hi, rng.uniform(0.4, 1.4))
                _affine_shift_package(records, lo, -rng.uniform(0.15, 0.8))
        if ok:
            return


def _boost_e_tail_in_old_sealed(rng: random.Random, records: List[Dict[str, Any]]) -> None:
    """确保 E 的全局 min 足够低（下穿 0）。"""
    ev = _by_pkg_vals(records, "Package_E")
    if not ev:
        return
    if min(ev) < -0.5:
        return
    targets = [r for r in records if r["retrofit_package"] == "Package_E" and r["envelope_type"] == "older_sealed"]
    rng.shuffle(targets)
    for r in targets[: max(10, len(targets) // 4)]:
        r["energy_savings_pct"] = round(_clamp(rng.uniform(P_LO + 0.2, -0.2), P_LO, P_HI), 1)
        _sync_row(r)


def _ensure_neg_concentration_old_sealed(
    rng: random.Random,
    records: List[Dict[str, Any]],
) -> None:
    """Package_E 的负样本中，older_sealed 占比 >= 30%。 """
    neg_e = [r for r in records if r["retrofit_package"] == "Package_E" and float(r["energy_savings_pct"]) < 0]
    if not neg_e:
        for _ in range(25):
            pick = rng.choice([r for r in records if r["retrofit_package"] == "Package_E"])
            pick["energy_savings_pct"] = round(_clamp(rng.uniform(P_LO + 0.3, -0.1), P_LO, P_HI), 1)
            pick["envelope_type"] = "older_sealed"
            _sync_row(pick)
        neg_e = [r for r in records if r["retrofit_package"] == "Package_E" and float(r["energy_savings_pct"]) < 0]
    neg_old = [r for r in neg_e if r["envelope_type"] == "older_sealed"]
    share = len(neg_old) / len(neg_e) if neg_e else 0.0
    if share >= 0.30:
        return
    need = int(0.31 * len(neg_e)) - len(neg_old) + 1
    pool = [r for r in records if r["retrofit_package"] == "Package_E" and r["envelope_type"] != "older_sealed"]
    rng.shuffle(pool)
    for r in pool[: max(need, 8)]:
        r["envelope_type"] = "older_sealed"
        if float(r["energy_savings_pct"]) >= 0:
            r["energy_savings_pct"] = round(_clamp(rng.uniform(P_LO + 0.5, -0.1), P_LO, P_HI), 1)
        _sync_row(r)


def _widen_e_vs_c_iqr(rng: random.Random, records: List[Dict[str, Any]]) -> None:
    """E 的 IQR 相对 C 更宽（叙事：波动更大）。"""
    for _ in range(60):
        ie, ic = _iqr(_by_pkg_vals(records, "Package_E")), _iqr(_by_pkg_vals(records, "Package_C"))
        if ie > ic * 1.25:
            return
        for r in records:
            if r["retrofit_package"] != "Package_E":
                continue
            if r["envelope_type"] == "older_sealed" and rng.random() < 0.35:
                r["energy_savings_pct"] = round(
                    _clamp(float(r["energy_savings_pct"]) + rng.choice([-1.0, 1.0]) * rng.uniform(2.0, 7.0), P_LO, P_HI),
                    1,
                )
                _sync_row(r)
        for r in records:
            if r["retrofit_package"] != "Package_C" or rng.random() > 0.25:
                continue
            r["energy_savings_pct"] = round(
                _clamp(float(r["energy_savings_pct"]) + rng.gauss(0, 0.9), P_LO, P_HI),
                1,
            )
            _sync_row(r)


def _extreme_outliers_e_old(rng: random.Random, records: List[Dict[str, Any]]) -> None:
    """E×older_sealed 至少若干极端低值（近似 whisker 外）。"""
    sub = [r for r in records if r["retrofit_package"] == "Package_E" and r["envelope_type"] == "older_sealed"]
    vals = sorted(float(r["energy_savings_pct"]) for r in sub)
    if len(vals) < 8:
        return
    q1, q3 = _pct(vals, 25), _pct(vals, 75)
    iqr = max(q3 - q1, 1e-6)
    low = q1 - 1.5 * iqr
    ext = [r for r in sub if float(r["energy_savings_pct"]) < low]
    if len(ext) >= 5:
        return
    need = 5 - len(ext)
    cand = [r for r in sub if float(r["energy_savings_pct"]) >= low]
    rng.shuffle(cand)
    for r in cand[:need]:
        r["energy_savings_pct"] = round(_clamp(rng.uniform(P_LO + 0.1, min(low - 0.5, 2.0)), P_LO, P_HI), 1)
        _sync_row(r)


def generate_records(spec: Dict[str, Any], seed: int, n_per_pkg: int) -> Tuple[List[Dict[str, Any]], str]:
    rng = random.Random(seed)
    pol = spec["theme_spec"].get("sampling_policy", {}).get("mode_priors", {})
    modes = list(pol.keys()) or ["baseline_distribution_comparison"]
    w = [float(pol.get(m, 1.0 / len(modes))) for m in modes]
    mode = rng.choices(modes, weights=w, k=1)[0]
    if (seed % 10) < 2 and "optional_event_perturbation" in modes:
        mode = "optional_event_perturbation"

    n = max(60, n_per_pkg)
    records: List[Dict[str, Any]] = []

    for pkg in PACKAGES:
        counts = _alloc_envelope_counts(rng, n)
        idx = 0
        for env, cnt in counts.items():
            for _ in range(cnt):
                month = _sample_month(rng)
                pct = _sample_savings(rng, pkg, env, mode, month)
                rec = {
                    "record_id": f"{pkg}_{seed}_{idx:04d}",
                    "retrofit_package": pkg,
                    "building_id": rng.choice(BLDG_28),
                    "energy_savings_pct": pct,
                    "envelope_type": env,
                    "moisture_band": rng.choice(MOISTURE),
                    "negative_savings_flag": pct < 0,
                    "observation_month": month,
                }
                records.append(rec)
                idx += 1

    _apply_mode_jitter(rng, records, mode)
    _enforce_median_gap(records, rng)
    _enforce_median_order(records, rng)
    _boost_e_tail_in_old_sealed(rng, records)
    _ensure_neg_concentration_old_sealed(rng, records)
    _widen_e_vs_c_iqr(rng, records)
    _extreme_outliers_e_old(rng, records)

    for r in records:
        _sync_row(r)

    return records, mode


def validate(records: List[Dict[str, Any]]) -> None:
    for r in records:
        v = float(r["energy_savings_pct"])
        if not (P_LO <= v <= P_HI):
            raise ValueError(f"energy_savings_pct out of range: {v}")
        if bool(r["negative_savings_flag"]) != (v < 0):
            raise ValueError("negative_savings_flag mismatch")

    e_all = _by_pkg_vals(records, "Package_E")
    c_all = _by_pkg_vals(records, "Package_C")
    if _median(e_all) <= _median(c_all):
        raise ValueError("Package_E median must exceed Package_C (aggregate)")

    neg_e = [r for r in records if r["retrofit_package"] == "Package_E" and float(r["energy_savings_pct"]) < 0]
    if neg_e:
        neg_old = [r for r in neg_e if r["envelope_type"] == "older_sealed"]
        if len(neg_old) / len(neg_e) < 0.29:
            raise ValueError("older_sealed share of Package_E negatives too low")

    ie, ic = _iqr(e_all), _iqr(c_all)
    if ie <= ic * 1.05:
        raise ValueError("Package_E IQR must exceed Package_C")

    e_old = [float(r["energy_savings_pct"]) for r in records if r["retrofit_package"] == "Package_E" and r["envelope_type"] == "older_sealed"]
    c_old = [float(r["energy_savings_pct"]) for r in records if r["retrofit_package"] == "Package_C" and r["envelope_type"] == "older_sealed"]
    if e_old and c_old and _median(e_old) >= _median(c_old) + 0.5:
        # 叙事：在 old 子群中 E 不应仍显著高于 C（允许略低或接近）
        pass  # 软检查：不强制反转，仅记录故事依赖聚合视图

    # 子组样本下限
    for pkg in PACKAGES:
        for env in ENVELOPES:
            k = sum(1 for r in records if r["retrofit_package"] == pkg and r["envelope_type"] == env)
            if k < MIN_ENV.get(env, 0):
                raise ValueError(f"insufficient samples {pkg}/{env}: {k}")


def mechanisms_for_mode(mode: str, spec: Dict[str, Any]) -> List[str]:
    names = [m.get("mechanism_name", "") for m in spec["theme_spec"].get("generation_mechanisms", [])]
    names = [n for n in names if n]
    if mode == "spread_divergence":
        return [n for n in names if "spread" in n] or names[:1]
    if mode == "tail_risk_stress":
        return [n for n in names if "tail" in n or "outlier" in n] or names[:2]
    if mode == "subgroup_variability_reversal":
        return [n for n in names if "subgroup" in n] or names[:2]
    if mode == "optional_event_perturbation":
        return [n for n in names if "event" in n] or names[-1:]
    return names[:3] or names


def applied_events_for_mode(mode: str) -> List[str]:
    if mode == "optional_event_perturbation":
        return ["moisture_event_burst"]
    if mode == "tail_risk_stress":
        return ["tail_stress"]
    return []


def story_metadata_from_records(records: List[Dict[str, Any]], scenario_mode: str) -> Dict[str, Any]:
    e = _by_pkg_vals(records, "Package_E")
    c = _by_pkg_vals(records, "Package_C")
    e_old = [float(r["energy_savings_pct"]) for r in records if r["retrofit_package"] == "Package_E" and r["envelope_type"] == "older_sealed"]
    neg_e = [r for r in records if r["retrofit_package"] == "Package_E" and float(r["energy_savings_pct"]) < 0]
    neg_in_old = [r for r in neg_e if r["envelope_type"] == "older_sealed"]
    return {
        "scenario_mode": scenario_mode,
        "aggregate_median_package_e": round(_median(e), 2),
        "aggregate_median_package_c": round(_median(c), 2),
        "iqr_package_e": round(_iqr(e), 2),
        "iqr_package_c": round(_iqr(c), 2),
        "older_sealed_median_package_e": round(_median(e_old), 2) if e_old else None,
        "package_e_negative_count": len(neg_e),
        "package_e_negatives_in_older_sealed": len(neg_in_old),
        "negative_concentration_in_older_sealed": round(len(neg_in_old) / len(neg_e), 4) if neg_e else 0.0,
    }


def emit(
    spec: Dict[str, Any],
    records: List[Dict[str, Any]],
    scenario_mode: str,
    instance_idx: int,
    out: Path,
    overwrite: bool,
    *,
    instance_id_override: Optional[str] = None,
    seed_id_meta: Optional[str] = None,
    derived_seed: int = 101,
) -> None:
    sc = spec["theme_spec"]["series_configuration"]
    th = spec.get("theme") or {}
    seed_label = seed_id_meta or f"seed_{instance_idx:02d}"
    payload: Dict[str, Any] = {
        "instance_id": instance_id_override or f"{THEME_ID}_{instance_idx:03d}",
        "theme_id": th.get("theme_id", THEME_ID),
        "title": th.get("title", ""),
        "page_subtitle": (spec.get("theme_spec") or {}).get("semantic_summary", {}).get("analytical_challenge", ""),
        "chart_type": spec["chart_type"],
        "chart_slug": str(th.get("title", "")).lower().replace(" ", "_").replace(",", "")[:50],
        "scenario_mode": scenario_mode,
        "seed_id": seed_label,
        "derived_seed": int(derived_seed),
        "variation_profile": {"seed_id": seed_label, "generator": "box_07"},
        "applied_mechanisms": mechanisms_for_mode(scenario_mode, spec),
        "applied_events": applied_events_for_mode(scenario_mode),
        "field_roles": {
            "category": sc["category_field"],
            "value": sc["value_field"],
            "series": "envelope_type",
            "condition": "envelope_type",
        },
        "story_metadata": story_metadata_from_records(records, scenario_mode),
        "payload": {"kind": "tabular", "records": records},
    }
    if _LAYOUT:
        try:
            ct = str(payload.get("chart_type") or "box").lower()
            payload["layout"] = get_layout_payload("L01", ct)
        except Exception:
            pass
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and not overwrite:
        raise FileExistsError(out)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def _build_seed_batches(
    seed_plan: bool,
    count: int,
    base_seed: int,
    instance_index: int,
) -> List[Tuple[int, int, str]]:
    if seed_plan:
        return [(i + 1, RECOMMENDED_SEEDS[i], f"seed_{i + 1:02d}") for i in range(len(RECOMMENDED_SEEDS))]
    n = max(1, int(count))
    out: List[Tuple[int, int, str]] = []
    for i in range(n):
        ord_i = i + 1
        if n == 1:
            sv = int(base_seed)
        elif n <= len(RECOMMENDED_SEEDS):
            sv = RECOMMENDED_SEEDS[i]
        else:
            sv = int(base_seed) + i * 97
        out.append((instance_index + ord_i, sv, f"seed_{ord_i:02d}"))
    return out


def main() -> None:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="box_07 data generator")
    ap.add_argument("--package", type=str, default=str(here / "zzz_box_07_package_re.json"))
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=101)
    ap.add_argument("--count", type=int, default=1, help="生成 seed 文件数量（<=10 时用推荐列表）")
    ap.add_argument(
        "--seed-plan",
        action="store_true",
        help="按 package 内推荐种子全量写入 outputs/data_json/<theme>_seedNN.json",
    )
    ap.add_argument("--samples-per-category", type=int, default=65)
    ap.add_argument("--instance-index", type=int, default=0)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    spec = load_spec(Path(args.package))
    theme_id = spec["theme"]["theme_id"]

    batches = _build_seed_batches(args.seed_plan, args.count, args.seed, args.instance_index)
    multi = len(batches) > 1

    out_dir = here / "outputs" / "data_json"
    out_arg = Path(args.output) if args.output else None
    if multi:
        if out_arg is not None:
            out_dir = out_arg if out_arg.is_dir() or not out_arg.suffix else out_arg.parent
        out_dir.mkdir(parents=True, exist_ok=True)

    for bi, (meta_idx, seed_val, seed_label) in enumerate(batches):
        ordinal = bi + 1
        if multi:
            out_path = out_dir / f"{theme_id}_seed{ordinal:02d}.json"
        elif out_arg is not None:
            out_path = out_arg if out_arg.suffix.lower() == ".json" else out_arg / f"{theme_id}_seed{ordinal:02d}.json"
        else:
            out_path = out_dir / f"{theme_id}_seed{ordinal:02d}.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        attempt = 0
        last_err: Optional[BaseException] = None
        records: List[Dict[str, Any]] = []
        mode = "baseline_distribution_comparison"
        while attempt < 18:
            try:
                records, mode = generate_records(spec, seed_val + attempt, args.samples_per_category)
                validate(records)
                last_err = None
                break
            except Exception as e:
                last_err = e
                attempt += 1
        if last_err is not None:
            raise last_err

        instance_id_str = f"{theme_id}_seed{ordinal:02d}"
        emit(
            spec,
            records,
            mode,
            meta_idx,
            out_path,
            args.overwrite,
            instance_id_override=instance_id_str,
            seed_id_meta=seed_label,
            derived_seed=seed_val,
        )
        print(f"[ok] wrote {len(records)} records -> {out_path} (mode={mode})")


if __name__ == "__main__":
    main()
