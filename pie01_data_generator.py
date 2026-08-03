#!/usr/bin/env python3
"""pie_01 — referral composition pie (channel × customer_status), stdlib only.

Reads zzz_pie_01_package_re.json. Outputs 54 rows (18 channels × 3 statuses).
Soft-enforced: search_ads leads all_customers by order_count; referral_links leads
first_time on conditioned_share (~35–45%); search_ads not in top-3 for first_time;
influencer_codes second in first_time; email first_time share <=4%.
total_orders is capped at ~303k so aggregate search_ads can reach >=30% share under
per-row order_count max 85000 (package field constraint).
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any, Dict, List, Sequence

THEME_SLUG = "pie_01"
DEFAULT_SEED_COUNT = 10
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]

CHANNELS: List[str] = [
    "search_ads",
    "referral_links",
    "influencer_codes",
    "direct_app",
    "partner_bundles",
    "email_campaigns",
    "social_organic",
    "podcast_sponsorships",
    "affiliate_networks",
    "corporate_gifting",
    "university_programs",
    "fitness_club_partnerships",
    "cooking_class_referrals",
    "food_blogger_collabs",
    "subscription_box_cross_promo",
    "loyalty_member_invites",
    "seasonal_promo_codes",
    "retargeting_display",
]

STATUSES = ["all_customers", "first_time", "repeat"]
CH_IDX = {c: i for i, c in enumerate(CHANNELS)}
MIN_ORDER = 500
MAX_ORDER = 85000
MIN_TOTAL = 250_000
MAX_TOTAL = 450_000
# With per-row order_count capped at 85000, ~30% aggregate share needs total_orders*0.30 <= 85000 + ft_tail
MAX_TOTAL_FOR_AGG_SHARE = 303_000


def load_spec(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def _rank_by_shares(shares: Sequence[float]) -> List[int]:
    return sorted(range(len(shares)), key=lambda i: shares[i], reverse=True)


def _normalize(xs: List[float]) -> List[float]:
    s = sum(xs)
    if s <= 0:
        n = len(xs)
        return [1.0 / n] * n
    return [x / s for x in xs]


def _allocate_ints_from_shares(
    shares: Sequence[float], total: int, rng: random.Random, min_each: int = MIN_ORDER
) -> List[int]:
    """Largest-remainder style; then fix min/max and rebalance."""
    n = len(shares)
    if total < n * min_each:
        total = n * min_each
    raw = [total * float(shares[i]) for i in range(n)]
    base = [int(x) for x in raw]
    for i in range(n):
        base[i] = max(min_each, base[i])
        base[i] = min(MAX_ORDER, base[i])
    deficit = total - sum(base)
    order = list(range(n))
    rng.shuffle(order)
    step = 1 if deficit > 0 else -1
    guard = 0
    while deficit != 0 and guard < total * 3:
        guard += 1
        moved = False
        rng.shuffle(order)
        for i in order:
            if deficit > 0 and base[i] < MAX_ORDER:
                base[i] += 1
                deficit -= 1
                moved = True
                break
            if deficit < 0 and base[i] > min_each:
                base[i] -= 1
                deficit += 1
                moved = True
                break
        if not moved:
            break
    if deficit != 0:
        i = base.index(max(base)) if deficit < 0 else base.index(min(base))
        base[i] = max(min_each, min(MAX_ORDER, base[i] + deficit))
    return base


def _conditioned_pct(order_counts: Sequence[int], cohort_total: int) -> List[float]:
    if cohort_total <= 0:
        return [0.0] * len(order_counts)
    return [round(100.0 * float(c) / float(cohort_total), 2) for c in order_counts]


def generate_cohort_vectors(
    rng: random.Random,
) -> tuple[int, int, int, List[int], List[int], List[int]]:
    """Returns T, T_ft, T_rep, orders_all, orders_ft, orders_rep (per channel index)."""
    total_orders = rng.randint(MIN_TOTAL, min(MAX_TOTAL, MAX_TOTAL_FOR_AGG_SHARE))
    # Slightly repeat-heavy quarters so search_ads can reach ~30%+ aggregate via repeat skew
    ft_frac = rng.uniform(0.18, 0.30)
    t_ft = max(18 * MIN_ORDER, int(round(total_orders * ft_frac)))
    t_rep = max(18 * MIN_ORDER, total_orders - t_ft)
    if t_ft + t_rep != total_orders:
        total_orders = t_ft + t_rep

    # --- first_time shares: referral #1, influencer #2, third slot > search_ads, search_ads rank >= 4
    referral_tgt = rng.uniform(0.36, 0.44)
    infl_tgt = rng.uniform(0.22, 0.29)
    third_tgt = rng.uniform(0.11, 0.17)
    search_tgt = rng.uniform(0.08, 0.13)
    email_tgt = rng.uniform(0.015, 0.035)
    if referral_tgt + infl_tgt + third_tgt + search_tgt + email_tgt > 0.92:
        scale = 0.91 / (referral_tgt + infl_tgt + third_tgt + search_tgt + email_tgt)
        referral_tgt *= scale
        infl_tgt *= scale
        third_tgt *= scale
        search_tgt *= scale
        email_tgt *= scale

    remainder = 1.0 - referral_tgt - infl_tgt - third_tgt - search_tgt - email_tgt
    n_rest = 18 - 5
    rest_weights = [rng.uniform(0.04, 0.14) for _ in range(n_rest)]
    rest_weights = _normalize(rest_weights)
    rest_shares = [remainder * w for w in rest_weights]

    ft_raw = [0.0] * 18
    ft_raw[CH_IDX["referral_links"]] = referral_tgt
    ft_raw[CH_IDX["influencer_codes"]] = infl_tgt
    third_pool = [i for i in range(18) if CHANNELS[i] not in (
        "referral_links", "influencer_codes", "search_ads", "email_campaigns"
    )]
    third_ch = int(rng.choice(third_pool))
    ft_raw[third_ch] = third_tgt
    ft_raw[CH_IDX["search_ads"]] = search_tgt
    ft_raw[CH_IDX["email_campaigns"]] = email_tgt
    ri = 0
    for i in range(18):
        if ft_raw[i] == 0.0:
            ft_raw[i] = rest_shares[ri]
            ri += 1
    ft_raw = _normalize(ft_raw)
    # Pull email to a small tail share (first_time acquisition weakness)
    em_idx = CH_IDX["email_campaigns"]
    email_floor = rng.uniform(0.004, 0.012)
    rem = 1.0 - email_floor
    s_other = sum(ft_raw[i] for i in range(18) if i != em_idx)
    if s_other > 0:
        for i in range(18):
            if i != em_idx:
                ft_raw[i] = ft_raw[i] / s_other * rem
    ft_raw[em_idx] = email_floor
    ft_raw = _normalize(ft_raw)

    # --- repeat shares: skew toward search_ads
    rep_raw = [rng.uniform(0.2, 1.0) for _ in range(18)]
    rep_raw[CH_IDX["search_ads"]] *= rng.uniform(4.0, 6.8)
    rep_raw[CH_IDX["referral_links"]] *= rng.uniform(0.55, 0.9)
    rep_raw[CH_IDX["email_campaigns"]] *= rng.uniform(1.4, 2.2)
    rep_raw = _normalize(rep_raw)

    oc_ft = _allocate_ints_from_shares(ft_raw, t_ft, rng)
    oc_rep = _allocate_ints_from_shares(rep_raw, t_rep, rng)
    t_ft = sum(oc_ft)
    t_rep = sum(oc_rep)
    total_orders = t_ft + t_rep

    oc_all = [oc_ft[i] + oc_rep[i] for i in range(18)]

    return total_orders, t_ft, t_rep, oc_all, oc_ft, oc_rep


def enforce_narrative(
    total_orders: int,
    t_ft: int,
    t_rep: int,
    oc_all: List[int],
    oc_ft: List[int],
    oc_rep: List[int],
    rng: random.Random,
) -> tuple[int, int, int, List[int], List[int], List[int]]:
    """Iteratively nudge counts toward package invariants."""
    sa, rl, inf, em = (
        CH_IDX["search_ads"],
        CH_IDX["referral_links"],
        CH_IDX["influencer_codes"],
        CH_IDX["email_campaigns"],
    )

    def pct_ft() -> List[float]:
        return _conditioned_pct(oc_ft, t_ft)

    for _ in range(900):
        p_ft = pct_ft()
        p_all = _conditioned_pct(oc_all, total_orders)
        r_ft = _rank_by_shares(p_ft)
        r_all = _rank_by_shares([float(oc_all[i]) for i in range(18)])

        ok_agg_leader = r_all[0] == sa
        ok_agg_share_sa = p_all[sa] >= 30.0
        ok_agg_order = oc_all[sa] > oc_all[rl]
        ok_ref_share = p_ft[rl] >= 35.0
        ok_inf_second = r_ft[1] == inf
        # not top-3 for search_ads in first_time: index of sa in r_ft >= 3 (0-based rank)
        sa_pos = r_ft.index(sa)
        ok_sa_not_top3 = sa_pos >= 3
        # Weak first_time acquisition via email (narrative ~3%; rank ties at tail are noisy)
        ok_email_weak = p_ft[em] <= 4.0

        if (
            ok_agg_leader
            and ok_agg_share_sa
            and ok_agg_order
            and ok_ref_share
            and ok_inf_second
            and ok_sa_not_top3
            and ok_email_weak
        ):
            return total_orders, t_ft, t_rep, oc_all, oc_ft, oc_rep

        # Boost aggregate search_ads vs referral and toward >=30% share (repeat cohort skew)
        if not ok_agg_order or not ok_agg_leader or not ok_agg_share_sa:
            short = max(0.0, 30.0 - p_all[sa])
            base_step = max(
                1500,
                int(total_orders * (short / 100.0) * 0.45),
                int(rng.uniform(1000, 5500)),
            )
            for factor in (1.0, 0.5, 0.25, 0.125, 0.0625):
                step = min(int(base_step * factor), MAX_ORDER - oc_rep[sa])
                if step < 1:
                    continue
                donors = [i for i in range(18) if i != sa and oc_rep[i] > MIN_ORDER + step]
                if not donors:
                    continue
                donor = max(donors, key=lambda i: oc_rep[i])
                oc_rep[donor] -= step
                oc_rep[sa] += step
                oc_all = [oc_ft[i] + oc_rep[i] for i in range(18)]
                t_rep = sum(oc_rep)
                total_orders = t_ft + t_rep
                break
            continue

        if not ok_ref_share or not ok_inf_second:
            step = max(1, int(rng.uniform(400, 2000)))
            victim = r_ft[2] if r_ft[2] not in (rl, inf) else r_ft[3]
            if oc_ft[victim] > MIN_ORDER + step:
                oc_ft[victim] -= step
                oc_ft[rl] += step // 2 + 1
                oc_ft[inf] += step - (step // 2 + 1)
                oc_all = [oc_ft[i] + oc_rep[i] for i in range(18)]
                t_ft = sum(oc_ft)
                total_orders = t_ft + t_rep
            continue

        if not ok_sa_not_top3:
            step = max(1, int(rng.uniform(350, 1800)))
            donors = [i for i in r_ft[:3] if i != sa]
            if not donors:
                donors = [r_ft[0]]
            d = int(rng.choice(donors))
            if oc_ft[sa] > MIN_ORDER + step:
                oc_ft[sa] -= step
                oc_ft[d] += step
                oc_all = [oc_ft[i] + oc_rep[i] for i in range(18)]
                t_ft = sum(oc_ft)
                total_orders = t_ft + t_rep
            continue

        if not ok_email_weak:
            step = max(1, int(rng.uniform(150, 900)))
            gainer = r_ft[0] if r_ft[0] != em else r_ft[1]
            if oc_ft[em] > MIN_ORDER + step:
                oc_ft[em] -= step
                oc_ft[gainer] += step
                oc_all = [oc_ft[i] + oc_rep[i] for i in range(18)]
                t_ft = sum(oc_ft)
                total_orders = t_ft + t_rep

    return total_orders, t_ft, t_rep, oc_all, oc_ft, oc_rep


def build_records(
    rng: random.Random,
    total_orders: int,
    t_ft: int,
    t_rep: int,
    oc_all: List[int],
    oc_ft: List[int],
    oc_rep: List[int],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    p_all = _conditioned_pct(oc_all, total_orders)
    p_ft = _conditioned_pct(oc_ft, t_ft)
    p_rep = _conditioned_pct(oc_rep, t_rep)

    for ch in CHANNELS:
        i = CH_IDX[ch]
        for status, oc, pcoh in (
            ("all_customers", oc_all[i], p_all[i]),
            ("first_time", oc_ft[i], p_ft[i]),
            ("repeat", oc_rep[i], p_rep[i]),
        ):
            aov = round(rng.uniform(25.0, 120.0), 2)
            share = max(0.5, min(45.0, pcoh))
            rows.append(
                {
                    "channel": ch,
                    "order_count": int(oc),
                    "customer_status": status,
                    "conditioned_share": float(share),
                    "avg_order_value": float(aov),
                    "total_orders": int(total_orders),
                }
            )
    return rows


def scenario_mode_from_package(spec: Dict[str, Any], rng: random.Random) -> str:
    sp = (spec.get("theme_spec") or {}).get("sampling_policy") or {}
    pri = sp.get("mode_priors") or {}
    if pri:
        ms = list(pri.keys())
        ws = [float(pri[m]) for m in ms]
        return str(rng.choices(ms, weights=ws, k=1)[0])
    return str(rng.choice(sp.get("scenario_modes") or ["baseline_composition"]))


def _leader_idx(order_by_status: Dict[str, List[int]], status: str) -> str:
    arr = order_by_status[status]
    best_i = max(range(18), key=lambda i: arr[i])
    return CHANNELS[best_i]


def _rank_map(order_by_status: Dict[str, List[int]], status: str) -> List[str]:
    arr = order_by_status[status]
    order = sorted(range(18), key=lambda i: arr[i], reverse=True)
    return [CHANNELS[i] for i in order]


def build_payload(package: Dict[str, Any], seed_val: int, seed_idx: int) -> Dict[str, Any]:
    rng = random.Random(seed_val)
    total_orders, t_ft, t_rep, oc_all, oc_ft, oc_rep = generate_cohort_vectors(rng)
    total_orders, t_ft, t_rep, oc_all, oc_ft, oc_rep = enforce_narrative(
        total_orders, t_ft, t_rep, oc_all, oc_ft, oc_rep, rng
    )
    records = build_records(rng, total_orders, t_ft, t_rep, oc_all, oc_ft, oc_rep)
    mode = scenario_mode_from_package(package, rng)

    theme = package.get("theme") or {}
    sa, rl = CH_IDX["search_ads"], CH_IDX["referral_links"]

    p_all = _conditioned_pct(oc_all, total_orders)
    p_ft = _conditioned_pct(oc_ft, t_ft)

    order_by_status = {
        "all_customers": list(oc_all),
        "first_time": list(oc_ft),
        "repeat": list(oc_rep),
    }
    share_ft_by_ch = {CHANNELS[i]: p_ft[i] for i in range(18)}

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
        ][:4],
        "applied_events": [],
        "field_roles": {
            "category_field": "channel",
            "leaf_field": "channel",
            "group_field": "customer_status",
            "metrics": ["order_count", "conditioned_share", "avg_order_value"],
        },
        "chart_config": {
            "metric_fields": ["order_count", "conditioned_share", "avg_order_value"],
        },
        "story_metadata": {
            "aggregate_leader_channel": _leader_idx(order_by_status, "all_customers"),
            "first_time_leader_channel": _leader_idx(order_by_status, "first_time"),
            "search_ads_aggregate_share_pct": float(p_all[sa]),
            "search_ads_first_time_share_pct": float(p_ft[sa]),
            "referral_links_aggregate_share_pct": float(p_all[rl]),
            "referral_links_first_time_share_pct": float(p_ft[rl]),
            "visible_leader": CHANNELS[sa],
            "hidden_winner": CHANNELS[rl],
            "first_time_rank_by_conditioned_share": _rank_map(order_by_status, "first_time"),
            "conditioned_share_by_channel_first_time": share_ft_by_ch,
            "total_orders": int(total_orders),
            "first_time_orders": int(t_ft),
            "repeat_orders": int(t_rep),
        },
        "payload": {"kind": "tabular", "records": records},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="pie_01 tabular JSON (referral composition pie)")
    ap.add_argument("--package", type=str, default=None)
    ap.add_argument("--output", type=str, default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--instance-index", type=int, default=1)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed-plan", action="store_true")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    pkg_path = Path(args.package) if args.package else root / "zzz_pie_01_package_re.json"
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
            f"[ok] {fname}  agg_lead={sm.get('aggregate_leader_channel')}  "
            f"ft_lead={sm.get('first_time_leader_channel')}  "
            f"sa_ft_share={sm.get('search_ads_first_time_share_pct')}%"
        )
    print(json.dumps({"written": written, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
