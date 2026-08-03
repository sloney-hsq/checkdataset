#!/usr/bin/env python3
"""donut_01 — two-layer donut data generator (stdlib only).
30 leaves: 6 subscription_plan (inner ring) × 5 client_cluster (outer ring).

Narrative: Enterprise dominates billed_revenue (35-45% share) but collapses to
rank 3+ on retained_revenue because high-risk clusters have very high service credit
rates (~75-85%), while Plus/Family maintain 90%+ retention.

Key rank constraints:
  RK01: Enterprise rank #1 on billed_revenue (>=35% share)
  RK02: Enterprise rank #3+ on retained_revenue
  RK03: Plus or Family rank #1 on retained_revenue
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_SLUG = "donut_01"
DEFAULT_SEED_COUNT = 10
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

PLANS = ["Enterprise", "Family", "Plus", "Basic", "Student", "Senior"]
CLUSTER_NAMES = ["Corporate_Bulk", "Multi_Location", "Regional_Hub", "SMB_Pack", "Micro_Clinic"]
STAGES = ["before_event_1", "in_event_1", "after_event_1"]

# Cross-seed: vary which two Enterprise clusters are the high-risk drivers
HIGH_RISK_SLOT_PAIRS = [(0, 1), (0, 2), (1, 2), (0, 3), (1, 3)]


def load_spec(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_dataset_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def plan_billed_shares(rng: random.Random) -> Dict[str, float]:
    """Enterprise dominant (36-44%), others distributed."""
    ent = rng.uniform(0.36, 0.44)
    rest = 1.0 - ent
    # Give Plus and Family a meaningful billed share for dramatic reversal
    plus_w = rng.uniform(0.22, 0.30)
    fam_w = rng.uniform(0.18, 0.26)
    basic_w = rng.uniform(0.08, 0.16)
    student_w = rng.uniform(0.06, 0.12)
    senior_w = rng.uniform(0.05, 0.10)
    others = [plus_w, fam_w, basic_w, student_w, senior_w]
    s = sum(others)
    normed = [x / s * rest for x in others]
    return {
        "Enterprise": ent,
        "Plus": normed[0],
        "Family": normed[1],
        "Basic": normed[2],
        "Student": normed[3],
        "Senior": normed[4],
    }


def generate_records(
    rng: random.Random,
    total_billed: float,
    high_risk_slots: Tuple[int, int],
) -> List[Dict[str, Any]]:
    """
    Two-stage generation:
    1. Distribute billed_revenue by plan and cluster.
    2. Assign service_credit_rate per cluster, then compute retained_revenue.

    Enterprise credit rates are designed to collapse retained rank:
      High-risk slots (2): 0.72-0.85 — dramatic service-credit leakage
      Normal slots (3): 0.40-0.58 — still elevated, creating high avg CR
    Plus/Family: 0.05-0.14 — healthy retention (90%+)
    Others: 0.15-0.32 — moderate
    """
    shares = plan_billed_shares(rng)

    # Cluster-level credit rate ranges
    def credit_rate(plan: str, slot: int) -> float:
        if plan == "Enterprise":
            if slot in high_risk_slots:
                # Very high: 72-85% credit rate (primary risk driver)
                return rng.uniform(0.72, 0.85)
            # Elevated normal: 40-58% (still high, keeps avg CR ~65%)
            return rng.uniform(0.40, 0.58)
        if plan == "Plus":
            return rng.uniform(0.05, 0.10)
        if plan == "Family":
            return rng.uniform(0.07, 0.14)
        if plan == "Basic":
            return rng.uniform(0.15, 0.28)
        if plan == "Student":
            return rng.uniform(0.12, 0.26)
        # Senior
        return rng.uniform(0.10, 0.24)

    records: List[Dict[str, Any]] = []
    for plan in PLANS:
        plan_total = total_billed * shares[plan]
        weights = [rng.uniform(0.14, 0.26) for _ in range(5)]
        ws = sum(weights)
        for slot in range(5):
            w = weights[slot] / ws
            billed = max(50_000.0, min(3_500_000.0, plan_total * w))
            rate = credit_rate(plan, slot)
            retained = round(billed * (1.0 - rate), 2)
            records.append({
                "subscription_plan": plan,
                "client_cluster": f"{plan}_{CLUSTER_NAMES[slot]}",
                "cluster_slot": slot,
                "billed_revenue": round(billed, 2),
                "retained_revenue": retained,
                "service_credit_rate": round(rate, 4),
                "center_metric": "billed_revenue",
                "stage_code": rng.choice(STAGES),
                "stage_label": rng.choice(STAGES).replace("_", " "),
            })
    return records


def plan_totals(records: List[Dict[str, Any]], field: str) -> Dict[str, float]:
    out: Dict[str, float] = {p: 0.0 for p in PLANS}
    for r in records:
        p = str(r["subscription_plan"])
        out[p] = out.get(p, 0.0) + float(r.get(field) or 0)
    return out


def enforce_rk01(records: List[Dict[str, Any]]) -> None:
    """RK01: Enterprise must be rank #1 on billed_revenue with >=35% share."""
    for _ in range(60):
        bt = plan_totals(records, "billed_revenue")
        total_b = sum(bt.values())
        billed_order = sorted(PLANS, key=lambda p: bt[p], reverse=True)
        if billed_order[0] == "Enterprise" and (total_b == 0 or bt["Enterprise"] / total_b >= 0.35):
            return
        for r in records:
            if r["subscription_plan"] == "Enterprise":
                r["billed_revenue"] = round(float(r["billed_revenue"]) * 1.06, 2)
            elif r["subscription_plan"] in ("Plus", "Family"):
                r["billed_revenue"] = round(float(r["billed_revenue"]) * 0.95, 2)
        # Recompute retained after billed change (keeping same CR)
        for r in records:
            cr = float(r["service_credit_rate"])
            r["retained_revenue"] = round(float(r["billed_revenue"]) * (1.0 - cr), 2)


def validate_records(records: List[Dict[str, Any]]) -> List[str]:
    """Return list of constraint violations for RK01-RK03."""
    errors: List[str] = []
    bt = plan_totals(records, "billed_revenue")
    rt = plan_totals(records, "retained_revenue")
    total_b = sum(bt.values())

    billed_order = sorted(PLANS, key=lambda p: bt[p], reverse=True)
    ret_order = sorted(PLANS, key=lambda p: rt[p], reverse=True)

    if billed_order[0] != "Enterprise":
        errors.append(f"RK01: leader={billed_order[0]}")
    elif total_b > 0 and bt["Enterprise"] / total_b < 0.35:
        errors.append(f"RK01: ent_share={bt['Enterprise']/total_b:.2%}")

    ent_ret_rank = ret_order.index("Enterprise") + 1
    if ent_ret_rank < 3:
        errors.append(f"RK02: ent_retained_rank={ent_ret_rank}")

    if ret_order[0] not in ("Plus", "Family"):
        errors.append(f"RK03: top_retained={ret_order[0]}")

    return errors


def build_payload(package: Dict[str, Any], seed_val: int, seed_idx: int) -> Dict[str, Any]:
    rng = random.Random(seed_val)
    theme = package.get("theme") or {}

    total_billed = rng.uniform(8_000_000.0, 10_500_000.0)

    # Vary which Enterprise slots are the primary risk drivers (cross-seed diversity)
    pair_idx = seed_idx % len(HIGH_RISK_SLOT_PAIRS)
    high_risk_slots = HIGH_RISK_SLOT_PAIRS[pair_idx]

    # Generate + enforce, retry up to 10 times
    records: List[Dict[str, Any]] = []
    violations: List[str] = ["init"]
    for attempt in range(10):
        attempt_rng = random.Random(seed_val + attempt * 13)
        records = generate_records(attempt_rng, total_billed, high_risk_slots)
        enforce_rk01(records)
        violations = validate_records(records)
        if not violations:
            break

    if violations:
        # Soft accept: log but don't crash
        pass

    sp = (package.get("theme_spec") or {}).get("sampling_policy") or {}
    mode_choices = sp.get("scenario_modes") or ["baseline_composition"]
    mode_priors = sp.get("mode_priors") or {}
    if mode_priors:
        population = list(mode_priors.keys())
        weights = [mode_priors[m] for m in population]
        scenario_mode = rng.choices(population, weights=weights, k=1)[0]
    else:
        scenario_mode = rng.choice(mode_choices)

    bt = plan_totals(records, "billed_revenue")
    rt = plan_totals(records, "retained_revenue")
    total_b = sum(bt.values())
    total_r = sum(rt.values())

    billed_order = sorted(PLANS, key=lambda p: bt[p], reverse=True)
    ret_order = sorted(PLANS, key=lambda p: rt[p], reverse=True)

    visible_leader = billed_order[0]
    hidden_winner = ret_order[0]

    # Primary Enterprise risk cluster
    ent_recs = [r for r in records if r["subscription_plan"] == "Enterprise"]
    primary_risk_cluster = max(ent_recs, key=lambda r: float(r["service_credit_rate"]))["client_cluster"]

    field_roles = {
        "category_field": "subscription_plan",
        "group_by_field": "cluster_slot",
        "metrics": ["billed_revenue", "retained_revenue"],
    }

    instance_id = f"{THEME_SLUG}_seed{seed_idx:02d}_{seed_val}"

    return {
        "title": str(theme.get("title") or THEME_SLUG),
        "instance_id": instance_id,
        "theme_id": str(theme.get("theme_id") or THEME_SLUG),
        "chart_type": str(package.get("chart_type") or "donut"),
        "chart_slug": str(package.get("theme_package_id") or THEME_SLUG),
        "scenario_mode": scenario_mode,
        "seed_id": f"seed_{seed_idx:02d}",
        "derived_seed": int(seed_val),
        "field_roles": field_roles,
        "story_metadata": {
            "visible_leader": visible_leader,
            "hidden_winner": hidden_winner,
            "enterprise_billed_share": round(bt.get("Enterprise", 0) / total_b, 4) if total_b else 0,
            "enterprise_retained_rank": ret_order.index("Enterprise") + 1,
            "primary_risk_cluster": primary_risk_cluster,
            "high_risk_slots": list(high_risk_slots),
            "total_billed": round(total_b, 2),
            "total_retained": round(total_r, 2),
            "top_retained_plan": ret_order[0],
            "violations": violations,
        },
        "payload": {"kind": "tabular", "records": records},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate donut_01 tabular JSON (two-layer donut)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--instance-index", type=int, default=1)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true", help="Generate all recommended seeds")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_donut_01_package_re.json"
    package = load_spec(pkg_path)
    data_dir = root / "outputs" / "data_json"
    out_dir = Path(args.output) if args.output else data_dir

    seeds = RECOMMENDED_SEEDS[:DEFAULT_SEED_COUNT]
    if args.seed_plan:
        targets = [(i + 1, seeds[i]) for i in range(min(len(seeds), DEFAULT_SEED_COUNT))]
    else:
        n = int(args.count or 1)
        base = int(args.seed) if args.seed is not None else seeds[0]
        targets = [(args.instance_index + i, base + i * 97) for i in range(n)]

    out_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for idx, sv in targets:
        payload = build_payload(package, sv, idx)
        fname = f"{THEME_SLUG}_seed{idx:02d}.json"
        target = out_dir / fname
        if target.exists() and not args.overwrite:
            print(f"[skip] exists {fname}")
            continue
        write_dataset_json(target, payload)
        written += 1
        sm = payload.get("story_metadata", {})
        print(
            f"[ok] {target.name}  "
            f"leader={sm.get('visible_leader')}  "
            f"hidden={sm.get('hidden_winner')}  "
            f"ent_ret_rank={sm.get('enterprise_retained_rank')}  "
            f"risk_cluster={sm.get('primary_risk_cluster')}"
        )
    print(json.dumps({"written": written, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
