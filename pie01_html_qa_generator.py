#!/usr/bin/env python3
"""
Generate pie01 HTML (pie01_template.html) + QA JSON from tabular seed data.

Nested pie: inner ring = parent_group (6 channel groups), outer ring = 18 individual channels.
Output: outputs/dataset/<stem>_<layout_id>.html + .json  (+ _show variants)
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "pie01_template.html"
PACKAGE_RE = "zzz_pie_01_package_re.json"
PACKAGE_LEGACY = "zzz_pie_01_package.json"
CHART_TYPE = "pie"
THEME_SLUG = "pie01"
QA_SAMPLE_SIZE = 4

CHANNEL_ORDER_PIE01 = [
    "search_ads", "retargeting_display", "social_organic", "affiliate_networks",
    "referral_links", "influencer_codes", "food_blogger_collabs", "podcast_sponsorships",
    "direct_app", "partner_bundles", "corporate_gifting", "subscription_box_cross_promo",
    "email_campaigns", "loyalty_member_invites", "seasonal_promo_codes", "cooking_class_referrals",
    "university_programs", "fitness_club_partnerships",
]
# 与 pie01_template.html 中 PARENT_GROUPS[].label 一致（图例仅 5 项一级分组）
PARENT_GROUP_LABELS_PIE01 = [
    "Paid & Performance",
    "Referral & Influencer",
    "Direct & Partnerships",
    "Lifecycle & Engagement",
    "Programs & Community",
]
METRIC_OPTIONS_PIE01 = ["order_count", "conditioned_share"]
COHORT_OPTIONS_PIE01 = ["all_customers", "first_time", "repeat"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'pie01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed in the visualization? (A) Bar chart (B) Line chart (C) Pie chart (D) '
              'Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'pie')\n"
                   "if chart_type == 'pie':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'pie' in the package specification."},
 {'id': 'pie01_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'Which field is used to label each slice of the pie chart? (A) customer_status (B) order_count (C) '
              'channel (D) avg_order_value. Answer with the option letter only.',
  'solution_code': "label_field = ds['raw_field_roles']['category_field']\n"
                   "if label_field == 'channel':\n"
                   "    answer = 'C'\n"
                   "elif label_field == 'customer_status':\n"
                   "    answer = 'A'\n"
                   "elif label_field == 'order_count':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The category_field in raw_field_roles is 'channel', which labels each pie slice."},
 {'id': 'pie01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the conditioned_share percentage for referral_links among first_time customers? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   "total = sum(float(r.get('order_count') or 0) for r in rows)\n"
                   "referral = sum(float(r.get('order_count') or 0) for r in rows if str(r.get('channel')) == "
                   "'referral_links')\n"
                   'answer = round(referral / total, 4) if total else 0.0',
  'solution_note': 'Filter current records to first_time customers, sum order_count for referral_links, and divide by '
                   'the first_time total.'},
 {'id': 'pie01_q04',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any orders from first_time customers? (A) Yes (B) No. Answer with the option letter only.',
 'solution_code': "records = ds.get('_records', [])\n"
                  "answer = 'A' if any(str(r.get('customer_status') or '') == 'first_time' and "
                  "float(r.get('order_count') or 0) > 0 for r in records) else 'B'",
 'solution_note': 'Check the named pie-slice category for a positive visible order value.'},
 {'id': 'pie01_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum conditioned_share percentage among all channels for first_time customers? Answer as '
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   'denominator = sum(totals.values())\n'
                   'answer = round(max(totals.values()) / denominator, 4) if totals and denominator else 0.0',
  'solution_note': 'The maximum value is found in the conditioned_share_by_channel_first_time dictionary.'},
 {'id': 'pie01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the rank of search_ads among channels by conditioned_share for first_time customers? (Rank 1 is '
              'highest.) Answer as an integer.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   'ranked = sorted(totals, key=lambda channel: (-totals[channel], channel))\n'
                   "answer = ranked.index('search_ads') + 1 if 'search_ads' in ranked else 0",
  'solution_note': "The rank is determined by the position of 'search_ads' in the first_time_rank_by_conditioned_share "
                   'list.'},
 {'id': 'pie01_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the difference in conditioned_share percentage between referral_links and search_ads for '
              'first_time customers? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   'denominator = sum(totals.values())\n'
                   "answer = round((totals.get('referral_links', 0.0) - totals.get('search_ads', 0.0)) / denominator, "
                   '4) if denominator else 0.0',
  'solution_note': "Computed by subtracting search_ads' share from referral_links' share in the first_time cohort."},
 {'id': 'pie01_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the sum of conditioned_share percentages for the top 3 channels among first_time customers? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   'ranked = sorted(totals, key=lambda channel: (-totals[channel], channel))\n'
                   'denominator = sum(totals.values())\n'
                   'answer = round(sum(totals[channel] for channel in ranked[:3]) / denominator, 4) if denominator '
                   'else 0.0',
  'solution_note': 'Summed the conditioned_share values of the top 3 channels from the first_time ranking.'},
 {'id': 'pie01_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the conditioned_share percentage for email_campaigns among first_time customers? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   "total = sum(float(r.get('order_count') or 0) for r in rows)\n"
                   "email = sum(float(r.get('order_count') or 0) for r in rows if str(r.get('channel')) == "
                   "'email_campaigns')\n"
                   'answer = round(email / total, 4) if total else 0.0',
  'solution_note': 'Retrieved the conditioned_share value for email_campaigns in the first_time cohort.'},
 {'id': 'pie01_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'How many channels have a conditioned_share percentage below 1% for first_time customers? Answer as an '
              'integer.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   'denominator = sum(totals.values())\n'
                   'answer = sum(1 for value in totals.values() if denominator and value / denominator < 0.01)',
  'solution_note': 'Counted channels with conditioned_share less than 1% in the first_time cohort.'},
 {'id': 'pie01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which channel ranks second in conditioned_share among first_time customers? (A) influencer_codes (B) '
              'seasonal_promo_codes (C) loyalty_member_invites (D) partner_bundles. Answer with the option letter '
              'only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   'ranked = sorted(totals, key=lambda channel: (-totals[channel], channel))\n'
                   "second = ranked[1] if len(ranked) > 1 else ''\n"
                   "answer = {'influencer_codes': 'A', 'seasonal_promo_codes': 'B', 'loyalty_member_invites': 'C', "
                   "'partner_bundles': 'D'}.get(second, 'D')",
  'solution_note': 'The second-ranked channel in the first_time conditioned_share ranking is influencer_codes.'},
 {'id': 'pie01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Does referral_links have a higher conditioned_share than influencer_codes among first_time customers? '
              '(A) Yes (B) No (C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   "referral = totals.get('referral_links', 0.0)\n"
                   "influencer = totals.get('influencer_codes', 0.0)\n"
                   "answer = 'A' if referral > influencer else ('B' if referral < influencer else 'D')",
  'solution_note': 'Compared the conditioned_share values of referral_links and influencer_codes in the first_time '
                   'cohort.'},
 {'id': 'pie01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The default pie chart shows search_ads as the leader. Does this leadership hold when considering only '
              'first_time customers? (A) Yes (B) No (C) Cannot be determined (D) Only for some metrics. Answer with '
              'the option letter only.',
  'solution_code': 'all_totals = {}\n'
                   'first_totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    channel = str(r.get('channel') or '')\n"
                   "    value = float(r.get('order_count') or 0)\n"
                   '    if channel:\n'
                   '        all_totals[channel] = all_totals.get(channel, 0.0) + value\n'
                   "        if str(r.get('customer_status')) == 'first_time':\n"
                   '            first_totals[channel] = first_totals.get(channel, 0.0) + value\n'
                   "aggregate_leader = max(all_totals, key=all_totals.get) if all_totals else ''\n"
                   "first_time_leader = max(first_totals, key=first_totals.get) if first_totals else ''\n"
                   "answer = 'A' if aggregate_leader == first_time_leader == 'search_ads' else 'B'",
  'solution_note': 'Trap: search_ads leads in aggregate but not in first_time; the reversal is the core trap.'},
 {'id': 'pie01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Is referral_links the hidden winner that becomes the leader only after filtering to first_time '
              'customers? (A) Yes (B) No (C) It was already leading (D) Another channel leads. Answer with the option '
              'letter only.',
  'solution_code': 'all_totals = {}\n'
                   'first_totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    channel = str(r.get('channel') or '')\n"
                   "    value = float(r.get('order_count') or 0)\n"
                   '    if channel:\n'
                   '        all_totals[channel] = all_totals.get(channel, 0.0) + value\n'
                   "        if str(r.get('customer_status')) == 'first_time':\n"
                   '            first_totals[channel] = first_totals.get(channel, 0.0) + value\n'
                   "aggregate_leader = max(all_totals, key=all_totals.get) if all_totals else ''\n"
                   "first_time_leader = max(first_totals, key=first_totals.get) if first_totals else ''\n"
                   "answer = 'A' if first_time_leader == 'referral_links' and aggregate_leader != 'referral_links' "
                   "else ('C' if first_time_leader == aggregate_leader == 'referral_links' else ('D' if "
                   "first_time_leader and first_time_leader != 'referral_links' else 'B'))",
  'solution_note': "Trap: the aggregate view hides referral_links' true leadership in first_time acquisition."},
 {'id': 'pie01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest order_count value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'order_count'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed order_count values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'pie01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "What happens to search_ads' rank when switching from all_customers to first_time view? (A) Remains 1st "
              '(B) Drops to 2nd (C) Drops to 3rd or lower (D) Rises. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   'totals = {}\n'
                   'for r in rows:\n'
                   "    channel = str(r.get('channel') or '')\n"
                   '    if channel:\n'
                   "        totals[channel] = totals.get(channel, 0.0) + float(r.get('order_count') or 0)\n"
                   'ranked = sorted(totals, key=lambda channel: (-totals[channel], channel))\n'
                   "rank = ranked.index('search_ads') + 1 if 'search_ads' in ranked else 0\n"
                   "answer = 'A' if rank == 1 else ('B' if rank == 2 else ('C' if rank >= 3 else 'D'))",
  'solution_note': 'Trap: search_ads drops from 1st in aggregate to 3rd or worse in first_time, contradicting initial '
                   'impression.'},
 {'id': 'pie01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the conditioned_share percentage for influencer_codes among first_time customers? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   "total = sum(float(r.get('order_count') or 0) for r in rows)\n"
                   "value = sum(float(r.get('order_count') or 0) for r in rows if str(r.get('channel')) == "
                   "'influencer_codes')\n"
                   'answer = round(value / total, 4) if total else 0.0',
  'solution_note': 'Trap: while influencer_codes is strong in first_time, the aggregate view understates its '
                   'acquisition role.'},
 {'id': 'pie01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the conditioned_share percentage for seasonal_promo_codes among first_time customers? Answer as '
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('customer_status')) == 'first_time']\n"
                   "total = sum(float(r.get('order_count') or 0) for r in rows)\n"
                   "value = sum(float(r.get('order_count') or 0) for r in rows if str(r.get('channel')) == "
                   "'seasonal_promo_codes')\n"
                   'answer = round(value / total, 4) if total else 0.0',
  'solution_note': 'Trap: seasonal_promo_codes ranks third in first_time, which is not visible in the aggregate view.'},
 {'id': 'pie01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does email_campaigns perform better among first_time customers than its aggregate share suggests? (A) '
              'Yes (B) No (C) Cannot be determined (D) It performs equally. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "all_total = sum(float(r.get('order_count') or 0) for r in rows)\n"
                   "all_email = sum(float(r.get('order_count') or 0) for r in rows if str(r.get('channel')) == "
                   "'email_campaigns')\n"
                   "first_rows = [r for r in rows if str(r.get('customer_status')) == 'first_time']\n"
                   "first_total = sum(float(r.get('order_count') or 0) for r in first_rows)\n"
                   "first_email = sum(float(r.get('order_count') or 0) for r in first_rows if str(r.get('channel')) == "
                   "'email_campaigns')\n"
                   'aggregate_share = all_email / all_total if all_total else 0.0\n'
                   'first_share = first_email / first_total if first_total else 0.0\n'
                   "answer = 'A' if first_share > aggregate_share else ('D' if first_share == aggregate_share else "
                   "'B')",
  'solution_note': "Trap: email_campaigns' first_time share (0.69%) is much lower than its aggregate share (1.86%), "
                   'revealing dependence on repeat customers.'},
 {'id': 'pie01_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Which pair of channels exhibits the strongest rank reversal between aggregate and first_time views? (A) '
              'search_ads and referral_links (B) influencer_codes and email_campaigns (C) direct_app and '
              'retargeting_display (D) podcast_sponsorships and loyalty_member_invites. Answer with the option letter '
              'only.',
  'solution_code': 'all_totals = {}\n'
                   'first_totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    channel = str(r.get('channel') or '')\n"
                   "    value = float(r.get('order_count') or 0)\n"
                   '    if channel:\n'
                   '        all_totals[channel] = all_totals.get(channel, 0.0) + value\n'
                   "        if str(r.get('customer_status')) == 'first_time':\n"
                   '            first_totals[channel] = first_totals.get(channel, 0.0) + value\n'
                   'all_rank = {channel: rank for rank, channel in enumerate(sorted(all_totals, key=lambda c: '
                   '(-all_totals[c], c)), 1)}\n'
                   'first_rank = {channel: rank for rank, channel in enumerate(sorted(first_totals, key=lambda c: '
                   '(-first_totals[c], c)), 1)}\n'
                   "pairs = [('search_ads', 'referral_links'), ('influencer_codes', 'email_campaigns'), ('direct_app', "
                   "'retargeting_display'), ('podcast_sponsorships', 'loyalty_member_invites')]\n"
                   'scores = [sum(abs(all_rank.get(c, 0) - first_rank.get(c, 0)) for c in pair) for pair in pairs]\n'
                   'best = max(range(len(scores)), key=lambda i: scores[i]) if scores else 0\n'
                   "answer = 'ABCD'[best]",
  'solution_note': 'Trap: search_ads and referral_links show the most dramatic reversal—search_ads drops from 1st to '
                   '~4th, referral_links rises from 2nd to 1st.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_pie_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    leg = SCRIPT_DIR / PACKAGE_LEGACY
    if leg.is_file():
        return leg
    return re_p


def package_expected_seed_count() -> int:
    pkg_path = resolve_default_pie_package_path()
    if not pkg_path.is_file():
        return 10
    try:
        raw = load_json(pkg_path)
        ss = (raw.get("theme_spec") or {}).get("seed_strategy") or {}
        return max(1, int(ss.get("default_seed_count") or 10))
    except (TypeError, ValueError):
        return 10


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    pl = data.get("payload") or {}
    rec = pl.get("records")
    if isinstance(rec, list):
        return rec
    if isinstance(data.get("records"), list):
        return data["records"]
    return []


def pick_title(data: Dict[str, Any]) -> str:
    t = data.get("title")
    if t:
        return str(t)
    pkg_path = resolve_default_pie_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    return f"Pie chart ({THEME_SLUG})"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(
    data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str
) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    out: Dict[str, Any] = {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "story_metadata": data.get("story_metadata"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
    }
    cc = data.get("chart_config")
    if isinstance(cc, dict) and cc:
        out["chart_config"] = cc
    return out


def load_echarts_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "[]"
    raw = p.read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
        if isinstance(obj, list) or (isinstance(obj, dict) and "tools" in obj):
            return raw.strip()
    except json.JSONDecodeError:
        pass
    return "[]"


def render_html(
    template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文（饼图：按 channel 聚合 + chart_specific）。"""
    fr = data.get("field_roles") or {}
    cat = str(fr.get("category_field") or fr.get("leaf_field") or "channel")
    metrics = fr.get("metrics") if isinstance(fr.get("metrics"), list) else []
    y_field = str(metrics[0] if metrics else "order_count")

    by_ch: Dict[str, List[float]] = {}
    for r in records:
        ch = str(r.get(cat) or "")
        y = float(r.get(y_field) or r.get("order_count") or 0)
        if ch:
            by_ch.setdefault(ch, []).append(y)

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    group_mean_y = {k: sum(v) / len(v) for k, v in by_ch.items()}
    group_counts = {k: len(v) for k, v in by_ch.items()}
    group_median_y = {k: _median(v) for k, v in by_ch.items()}
    group_min_y = {k: min(v) for k, v in by_ch.items()}

    all_y = [float(r.get("order_count") or 0) for r in records]
    n_all = len(all_y)
    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": float(sum(all_y) / n_all) if n_all else 0.0,
        "median": _median(all_y) if all_y else 0.0,
    }

    agg_rows = [r for r in records if str(r.get("customer_status")) == "all_customers"]
    tot_oc = sum(float(r.get("order_count") or 0) for r in agg_rows)
    category_share: Dict[str, float] = {}
    for r in agg_rows:
        ch = str(r.get(cat) or r.get("channel") or "")
        if not ch:
            continue
        oc = float(r.get("order_count") or 0)
        category_share[ch] = oc / tot_oc if tot_oc else 0.0
    category_rank_desc = sorted(category_share.keys(), key=lambda c: category_share[c], reverse=True)

    return {
        "_records": records,
        "field_mapping": {"x_field": cat, "y_field": y_field},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "chart_specific": {
            "category_share": category_share,
            "category_rank_desc": category_rank_desc,
        },
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code，ds/pkg 单一命名空间，返回 answer。"""
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg}
    try:
        exec(solution_code, ns)
        return ns.get("answer", "")
    except Exception as exc:
        return f"ERROR: {exc}"


def build_qa_bundle_from_template(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    title: str,
    pkg: Dict[str, Any],
    stem: str,
    n_sample: int = QA_SAMPLE_SIZE,
) -> Dict[str, Any]:
    ds = build_ds_context(data, records)
    rng = random.Random(_deterministic_seed(stem))
    _pool_rank = {e["id"]: i for i, e in enumerate(QA_POOL)}
    sampled = sorted(
        rng.sample(QA_POOL, min(n_sample, len(QA_POOL))),
        key=lambda q: _pool_rank[q["id"]],
    )

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        qa_pairs.append(
            {
                "id": q["id"],
                "level": q.get("level", "L1"),
                "question_type": q.get("question_type", ""),
                "question": q["question"],
                "answer": str(answer) if answer is not None else "",
                "solution_note": q.get("solution_note", ""),
            }
        )

    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")
    n_ch = len({str(r.get("channel")) for r in records if r.get("channel")})

    desc = (
        f"Two-layer pie chart: {n_ch} channel slices; metric switch (order_count / conditioned_share) "
        f"and cohort filter (all_customers / first_time / repeat). "
        f"Story roles: visible_leader={vl}, hidden_winner={hw}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Pie",
        "theme_id": data.get("theme_id", THEME_SLUG),
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": [
            "hover",
            "click",
            "in_context_click",
            "getChartState",
        ],
        "qa_pairs": qa_pairs,
    }



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~4 legend items at random; all keys preserved (show-config-standardize rule 1)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    legend_sel = _random_legend_hide(PARENT_GROUP_LABELS_PIE01, rng)
    cfg["legend_selected"] = legend_sel
    cfg["visible_series"] = sorted([k for k, v in legend_sel.items() if v])
    cfg["hidden_series"] = sorted([k for k, v in legend_sel.items() if not v])
    active: Dict[str, str] = {
        "metric": rng.choice(METRIC_OPTIONS_PIE01),
        "cohort": rng.choice(COHORT_OPTIONS_PIE01),
    }
    cfg["active_controls"] = active
    cfg["metric_field"] = active["metric"]
    return cfg


def process_one(
    data_path: Path,
    out_dir: Path,
    layout_id: str,
    overwrite: bool,
    template: str,
    tools_embed: str,
) -> Tuple[bool, str]:
    data = load_json(data_path)
    records = extract_records(data)
    if not records:
        return False, f"no records in {data_path}"

    title = pick_title(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = resolve_default_pie_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        fp.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate pie01 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path)
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--layout", type=str, default="L01")
    ap.add_argument("--all-layouts", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 pie 可用布局后退出")
    args = ap.parse_args()

    if args.list_layouts:
        layouts = get_layouts_for_chart(CHART_TYPE)
        print(json.dumps([x["id"] for x in layouts], ensure_ascii=False, indent=2))
        return 0

    tmpl_path = SCRIPT_DIR / TEMPLATE_NAME
    if not tmpl_path.is_file():
        print(f"[error] template missing: {tmpl_path}", file=sys.stderr)
        return 1
    template = tmpl_path.read_text(encoding="utf-8")
    tools_embed = load_echarts_tools_embed()

    data_dir = args.data_dir or DEFAULT_DATA_DIR
    files: List[Path] = []
    if args.data_path:
        files = [args.data_path.resolve()]
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(data_dir.glob("*.json"))
        exp_seeds = package_expected_seed_count()
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed(\d+)\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != exp_seeds:
            print(
                f"[warn] {THEME_SLUG} seed 数据文件 {len(seed_files)} 个，与 package default_seed_count={exp_seeds} 不一致",
                file=sys.stderr,
            )

    if not files:
        print("[error] no data json files found", file=sys.stderr)
        return 1

    layout_ids = (
        [x["id"] for x in get_layouts_for_chart(CHART_TYPE)]
        if args.all_layouts
        else [args.layout]
    )

    ok = 0
    total_jobs = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p, args.output_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print(
        json.dumps(
            {
                "ok": ok,
                "total_jobs": total_jobs,
                "files": len(files),
                "layouts": layout_ids,
                "output_dir": str(args.output_dir),
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
