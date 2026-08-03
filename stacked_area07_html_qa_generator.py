#!/usr/bin/env python3
"""stacked_area07: data_json -> stackedarea07_template.html inject -> outputs/dataset (HTML + QA, four files)."""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "stackedarea07_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area07"
THEME_JSON_NAME = "zzz_stacked_area_07_theme.json"
PACKAGE_RE = "zzz_stacked_area_07_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_07_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "acquisition_channel"
METRIC_OPTIONS = ["audience_reach", "engaged_watch_time"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "isolated_component"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, str]] = [{'id': 'stacked_area07_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart  (B) Stacked area chart  (C) Scatter plot  (D) Bar '
              'chart. Answer with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'stacked_area':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification."},
 {'id': 'stacked_area07_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) acquisition_channel  (B) audience_reach  (C) week_index  (D) '
              'engaged_watch_time. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'week_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'acquisition_channel':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'audience_reach':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'week_index' in the raw_field_roles from the seed data."},
 {'id': 'stacked_area07_q03',
 'level': 'L1',
 'question_type': 'value_retrieval',
 'question': 'What is the maximum visible primary plotted value in this stacked-area chart? Answer as a decimal '
             'rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'stacked_area07_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum audience_reach value recorded for the 'paid_video_ads' channel? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_paid = ds['group_max_y']['paid_video_ads']\nanswer = round(max_paid, 4)",
  'solution_note': 'The group_max_y dictionary provides the maximum audience_reach per channel, including for '
                   'paid_video_ads.'},
 {'id': 'stacked_area07_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For organic_following over week_index 67 through 72 inclusive, what is the mean audience_reach? Answer '
              'to two decimal places.',
  'solution_code': "values = [float(r.get('audience_reach') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('acquisition_channel')) == 'organic_following' and 67 <= int(float(r.get('week_index') "
                   'or 0)) <= 72]\n'
                   'answer = round(sum(values) / len(values), 2) if values else 0.0',
  'solution_note': 'The mean uses six organic_following audience_reach values from the explicitly named week_index '
                   'window.'},
 {'id': 'stacked_area07_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the rank of 'organic_following' when channels are ordered by mean audience_reach in descending "
              'order? (Rank 1 is highest.) Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\n"
                   "rank = rank_list.index('organic_following') + 1\n"
                   'answer = round(rank, 4)',
  'solution_note': 'The group_rank_by_mean_y_desc list orders channels by descending mean audience_reach; indexing '
                   'gives the rank.'},
 {'id': 'stacked_area07_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Over week_index 73 through 76 inclusive, what is the mean audience_reach for 'paid_video_ads' minus the "
              "mean audience_reach for 'organic_following'? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "records = ds.get('_records', [])\n"
                   "paid = [float(r.get('audience_reach') or 0) for r in records if str(r.get('acquisition_channel') "
                   "or '') == 'paid_video_ads' and 73 <= int(float(r.get('week_index') or 0)) <= 76]\n"
                   "organic = [float(r.get('audience_reach') or 0) for r in records if "
                   "str(r.get('acquisition_channel') or '') == 'organic_following' and 73 <= "
                   "int(float(r.get('week_index') or 0)) <= 76]\n"
                   'mean_paid = sum(paid) / len(paid) if paid else 0.0\n'
                   'mean_organic = sum(organic) / len(organic) if organic else 0.0\n'
                   'answer = round(mean_paid - mean_organic, 4)',
  'solution_note': 'Average audience_reach for each named channel over weeks 73-76, then subtract organic_following '
                   'from paid_video_ads.'},
 {'id': 'stacked_area07_q08',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'For the  series at week_index values 1 through 5 inclusive, what is the Pearson correlation coefficient '
             'between week_index and audience_reach? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == '') and 1 <= "
                  "int(float(r.get('week_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('week_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('audience_reach') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named week_index points 1?5 in the  series.'},
 {'id': 'stacked_area07_q09',
 'level': 'L2',
 'question_type': 'window_analysis',
 'question': 'What is the maximum visible primary plotted value in this stacked-area chart? Answer as a decimal '
             'rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'stacked_area07_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'For the channel with the lowest mean audience_reach only, among weeks 42 through 49 inclusive, how many '
              "rows have audience_reach strictly greater than that channel's audience_reach at week_index 42?",
  'solution_code': "gm = (ds.get('multi_y_stats') or {}).get('audience_reach', {}).get('group_mean') or {}\n"
                   "records = ds.get('_records', [])\n"
                   "gf = str((ds.get('raw_field_roles') or {}).get('group_by_field') or 'acquisition_channel')\n"
                   'if not gm:\n'
                   '    answer = 0\n'
                   'else:\n'
                   '    bot_ch = sorted(gm.keys(), key=lambda k: (float(gm[k]), k))[0]\n'
                   "    sd = [r for r in records if str(r.get(gf) or '') == str(bot_ch)]\n"
                   "    w42 = [float(r.get('audience_reach') or 0) for r in sd if int(float(r.get('week_index') or 0)) "
                   '== 42]\n'
                   '    base = w42[0] if w42 else None\n'
                   '    if base is None:\n'
                   '        answer = 0\n'
                   '    else:\n'
                   '        count = sum(\n'
                   '            1\n'
                   '            for r in sd\n'
                   "            if 42 <= int(float(r.get('week_index') or 0)) <= 49 and float(r.get('audience_reach') "
                   'or 0) > base\n'
                   '        )\n'
                   '        answer = int(count)',
  'solution_note': 'Lowest mean channel; count weeks 42-49 strictly above week-42 baseline.'},
 {'id': 'stacked_area07_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which channel shows the most consistent decline in audience_reach over time based on its negative '
              'Pearson correlation? (A) organic_following  (B) affiliate_mentions  (C) retention_return  (D) '
              'search_discovery. Answer with the option letter only.',
  'solution_code': "corrs = ds['subgroup_pearson_r']\n"
                   'neg_corrs = {ch: corr for ch, corr in corrs.items() if corr < 0}\n'
                   'if not neg_corrs:\n'
                   "    answer = 'D'  # fallback\n"
                   'else:\n'
                   '    most_negative = min(neg_corrs, key=neg_corrs.get)\n'
                   "    if most_negative == 'organic_following':\n"
                   "        answer = 'A'\n"
                   "    elif most_negative == 'affiliate_mentions':\n"
                   "        answer = 'B'\n"
                   "    elif most_negative == 'retention_return':\n"
                   "        answer = 'C'\n"
                   "    elif most_negative == 'search_discovery':\n"
                   "        answer = 'D'\n"
                   '    else:\n'
                   "        answer = 'D'",
  'solution_note': 'Among channels with negative correlations, the one with the smallest (most negative) value shows '
                   'the strongest decline.'},
 {'id': 'stacked_area07_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "When comparing mean engaged_watch_time, which channel ranks higher: 'retention_return' or "
              "'organic_following'? (A) retention_return  (B) organic_following  (C) They are equal  (D) Cannot be "
              'determined. Answer with the option letter only.',
  'solution_code': "ewt_means = ds['multi_y_stats']['engaged_watch_time']['group_mean']\n"
                   "ret_mean = ewt_means['retention_return']\n"
                   "org_mean = ewt_means['organic_following']\n"
                   'if ret_mean > org_mean:\n'
                   "    answer = 'A'\n"
                   'elif org_mean > ret_mean:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Direct comparison of group mean engaged_watch_time values shows retention_return has a higher '
                   'mean.'},
 {'id': 'stacked_area07_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The title claims the reach recovery hides a quality collapse. Does switching to engaged_watch_time '
              'support this claim by showing lower total engagement post-recovery? (A) Yes  (B) No  (C) Cannot be '
              'determined  (D) Depends on conditions. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'pre_weeks = set(range(30, 41))  # pre-incident peak\n'
                   'post_weeks = set(range(100, 157))  # post-recovery\n'
                   "pre_total_ewt = sum(r['engaged_watch_time'] for r in records if int(r['week_index']) in "
                   'pre_weeks)\n'
                   "post_total_ewt = sum(r['engaged_watch_time'] for r in records if int(r['week_index']) in "
                   'post_weeks)\n'
                   'if post_total_ewt < pre_total_ewt * 0.75:  # at least 25% lower\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: aggregate reach recovers but total engaged_watch_time remains significantly lower '
                   'post-recovery, confirming the quality collapse.'},
 {'id': 'stacked_area07_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "In the initial view, 'paid_video_ads' appears dominant in the recovery phase. Does it also dominate in "
              'engagement efficiency (engaged_watch_time per reach)? (A) Yes  (B) No  (C) Cannot be determined  (D) '
              'Only in some weeks. Answer with the option letter only.',
  'solution_code': "ewt_means = ds['multi_y_stats']['engaged_watch_time']['group_mean']\n"
                   "reach_means = ds['group_mean_y']\n"
                   'efficiency = {ch: ewt_means[ch] / reach_means[ch] for ch in reach_means}\n'
                   "paid_eff = efficiency['paid_video_ads']\n"
                   'best_ch = max(efficiency, key=efficiency.get)\n'
                   "if best_ch == 'paid_video_ads':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: paid_video_ads dominates reach but has low engagement efficiency; retention_return or '
                   'organic_following are more efficient.'},
 {'id': 'stacked_area07_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'The total audience_reach recovers to pre-incident levels by week 65. Which statement correctly '
              'describes the compositional change? (A) Organic share fully recovers  (B) Paid channels replace organic '
              'as the main drivers  (C) All channels grow uniformly  (D) Minor channels drive the recovery. Answer '
              'with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def shares(lo, hi):\n'
                   "    rows = [r for r in records if lo <= int(r.get('week_index') or 0) <= hi]\n"
                   "    total = sum(float(r.get('audience_reach') or 0) for r in rows)\n"
                   '    result = {}\n'
                   '    for r in rows:\n'
                   "        channel = str(r.get('acquisition_channel') or '')\n"
                   '        if channel:\n'
                   "            result[channel] = result.get(channel, 0.0) + float(r.get('audience_reach') or 0)\n"
                   '    return {channel: value / total for channel, value in result.items()} if total else {}\n'
                   'pre = shares(30, 40)\n'
                   'recovered = shares(65, 80)\n'
                   "organic_recovered = recovered.get('organic_following', 0.0) >= pre.get('organic_following', 0.0)\n"
                   "paid_pre = pre.get('paid_video_ads', 0.0) + pre.get('homepage_promo', 0.0)\n"
                   "paid_recovered = recovered.get('paid_video_ads', 0.0) + recovered.get('homepage_promo', 0.0)\n"
                   "answer = 'A' if organic_recovered else ('B' if paid_recovered > paid_pre else 'D')",
  'solution_note': 'Trap: total reach recovery masks that organic share drops significantly while paid channels '
                   'increase their share.'},
 {'id': 'stacked_area07_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on rank constraints, which channel must rank first in audience_reach during weeks 70-156? (A) '
              'organic_following  (B) paid_video_ads  (C) retention_return  (D) homepage_promo. Answer with the option '
              'letter only.',
  'solution_code': "options = ['organic_following', 'paid_video_ads', 'retention_return', 'homepage_promo']\n"
                   'totals = {channel: 0.0 for channel in options}\n'
                   "for r in ds.get('_records', []):\n"
                   "    week = int(r.get('week_index') or 0)\n"
                   "    channel = str(r.get('acquisition_channel') or '')\n"
                   '    if 70 <= week <= 156 and channel in totals:\n'
                   "        totals[channel] += float(r.get('audience_reach') or 0)\n"
                   'leader = max(totals, key=totals.get)\n'
                   "answer = {'organic_following': 'A', 'paid_video_ads': 'B', 'retention_return': 'C', "
                   "'homepage_promo': 'D'}[leader]",
  'solution_note': 'Trap: the initial view may not show late weeks, but rank constraints enforce paid_video_ads as '
                   'rank 1 post-week 70.'},
 {'id': 'stacked_area07_q17',
 'level': 'L3',
 'question_type': 'multi_step_derivation',
 'question': 'What is the maximum visible primary plotted value in this stacked-area chart? Answer as a decimal '
             'rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'stacked_area07_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest audience_reach value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'audience_reach'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed audience_reach values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area07_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The scenario states that organic_following never recovers its pre-incident share. Is this supported by '
              'comparing its mean audience_reach share before and after the event? (A) Yes  (B) No  (C) Cannot be '
              'determined  (D) Only partially. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "before_records = [r for r in records if r['campaign_phase'] == 'before_event_1']\n"
                   "after_records = [r for r in records if r['campaign_phase'] == 'after_event_1']\n"
                   '\n'
                   "before_total = sum(r['audience_reach'] for r in before_records)\n"
                   "before_organic = sum(r['audience_reach'] for r in before_records if r['acquisition_channel'] == "
                   "'organic_following')\n"
                   'before_share = before_organic / before_total if before_total > 0 else 0\n'
                   '\n'
                   "after_total = sum(r['audience_reach'] for r in after_records)\n"
                   "after_organic = sum(r['audience_reach'] for r in after_records if r['acquisition_channel'] == "
                   "'organic_following')\n"
                   'after_share = after_organic / after_total if after_total > 0 else 0\n'
                   '\n'
                   'if after_share < before_share * 0.5:  # significant drop\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Trap: despite total reach recovery, organic_following's share remains much lower post-event, "
                   'supporting the claim.'},
 {'id': 'stacked_area07_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the pre-incident phase (weeks 1-40), which channel ranks highest in audience_reach? (A) '
              'paid_video_ads  (B) organic_following  (C) retention_return  (D) homepage_promo. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "pre_records = [r for r in records if int(r['week_index']) <= 40]\n"
                   'channel_sums = {}\n'
                   'for r in pre_records:\n'
                   "    ch = r['acquisition_channel']\n"
                   "    channel_sums[ch] = channel_sums.get(ch, 0) + r['audience_reach']\n"
                   'top_channel = max(channel_sums, key=channel_sums.get)\n'
                   "if top_channel == 'organic_following':\n"
                   "    answer = 'B'\n"
                   "elif top_channel == 'paid_video_ads':\n"
                   "    answer = 'A'\n"
                   "elif top_channel == 'retention_return':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: post-recovery dominance of paid_video_ads might mislead, but organic_following was dominant '
                   'pre-incident.'}]
def _median(v: List[float]) -> float:
    s = sorted(v)
    n = len(s)
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _std(v: List[float]) -> float:
    if len(v) < 2:
        return 0.0
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def _pearson(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx * dy == 0:
        return 0.0
    return num / (dx * dy)


def _p90(vals: List[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    idx = min(max(int(round(0.9 * (n - 1))), 0), n - 1)
    return float(s[idx])


def _core_ds(
    data: Dict[str, Any],
    records: List[Dict[str, Any]],
    *,
    theme_slug: str,
    chart_type: str,
    stage_field: str,
    default_x: str,
    default_group: str,
    default_y_fields: List[str],
) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    x_field = str(fr.get("x_axis_field") or default_x)
    group_field = str(fr.get("group_by_field") or default_group)
    y_fields = fr.get("y_axis_fields") or default_y_fields
    y_field = str(y_fields[0] if y_fields else default_y_fields[0])

    all_y: List[float] = []
    group_vals: Dict[str, List[float]] = {}
    stage_counts: Dict[str, int] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        yv = float(r.get(y_field) or 0)
        all_y.append(yv)
        if g:
            group_vals.setdefault(g, []).append(yv)
        st = str(r.get(stage_field, ""))
        if st:
            stage_counts[st] = stage_counts.get(st, 0) + 1

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = sorted(group_mean, key=group_mean.get, reverse=True)

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r[y_field]) for r in records if str(r.get(group_field)) == g]
        pr = _pearson(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    multi_y_stats: Dict[str, Any] = {}
    for yf in y_fields:
        yf = str(yf)
        gv: Dict[str, List[float]] = {}
        for r in records:
            g2 = str(r.get(group_field, ""))
            if g2:
                gv.setdefault(g2, []).append(float(r.get(yf) or 0))
        gm = {g: sum(v) / len(v) for g, v in gv.items()}
        all_yf = [float(r.get(yf) or 0) for r in records]
        rr_asc = sorted(gm, key=gm.get)
        multi_y_stats[yf] = {
            "group_mean": gm,
            "group_rank_asc": rr_asc,
            "group_rank_desc": sorted(gm, key=gm.get, reverse=True),
            "median": _median(all_yf) if all_yf else 0.0,
            "max": max(all_yf) if all_yf else 0.0,
        }

    raw_field_roles: Dict[str, Any] = dict(fr)
    raw_field_roles.setdefault("x_axis_field", x_field)
    raw_field_roles.setdefault("group_by_field", group_field)

    return {
        "_records": records,
        "raw_field_roles": raw_field_roles,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": sum(all_y) / len(all_y) if all_y else 0,
            "median": _median(all_y) if all_y else 0,
            "p90": _p90(all_y),
        },
        "group_mean_y": group_mean,
        "group_counts": {g: len(v) for g, v in group_vals.items()},
        "group_median_y": {g: _median(v) for g, v in group_vals.items()},
        "group_min_y": {g: min(v) for g, v in group_vals.items()},
        "group_max_y": {g: max(v) for g, v in group_vals.items()},
        "group_std_y": {g: _std(v) for g, v in group_vals.items()},
        "group_rank_by_mean_y_asc": rank_asc,
        "group_rank_by_mean_y_desc": rank_desc,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", chart_type),
        "theme_id": data.get("theme_id", theme_slug),
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "multi_y_stats": multi_y_stats,
    }



def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    ds = _core_ds(
        data,
        records,
        theme_slug="stacked_area07",
        chart_type="stacked_area",
        stage_field="campaign_phase",
        default_x="week_index",
        default_group="acquisition_channel",
        default_y_fields=["audience_reach", "engaged_watch_time"],
    )
    ds["flag_counts"] = {"incident_flag": sum(1 for r in records if r.get("incident_flag") is True)}
    ds["applied_mechanisms"] = data.get("applied_mechanisms") or []
    return ds


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


def _resolve_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    pl = data.get("payload") or {}
    rec = pl.get("records")
    if isinstance(rec, list):
        return rec
    if isinstance(data.get("records"), list):
        return data["records"]
    return []


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    sid = str(data.get("seed_id") or "")
    return f"Stacked Area ({THEME_SLUG}) {sid}".strip()


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": data.get("field_roles") or {},
        "layout": layout,
        "story_metadata": data.get("story_metadata") or {},
        "variation_profile": data.get("variation_profile") or {},
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "title": data.get("title"),
    }


def load_echarts_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "[]"
    raw = p.read_text(encoding="utf-8").strip()
    try:
        json.loads(raw)
        return raw if raw else "[]"
    except json.JSONDecodeError:
        return "[]"


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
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

    n = len(records)
    desc = (
        f"Stacked area chart: {n} records; theme {THEME_SLUG}; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or f"{THEME_SLUG}_instance",
        "title": title,
        "description": desc,
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_SLUG),
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": ["hover", "click", "zoom_data", "brush_data", "in_context_click"],
        "qa_pairs": qa_pairs,
    }


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if VIEW_OPTIONS:
        active["view"] = rng.choice(VIEW_OPTIONS)
    if active:
        cfg["active_controls"] = active
        if active.get("metric"):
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
        return False, f"no records in {data_path.name}"

    title = pick_title(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = _resolve_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
    else:
        pkg = {"chart_type": data.get("chart_type", CHART_TYPE)}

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

    if not overwrite and any(Path(t).exists() for t, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        Path(fp).write_text(content, encoding="utf-8")

    return True, f"{stem} (4 files)"


def find_data_files(data_path: Optional[Path]) -> List[Path]:
    if data_path and data_path.exists():
        if data_path.is_file() and data_path.suffix.lower() == ".json" and _is_instance_data_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="stacked_area07: inject template -> outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="Single data JSON or directory")
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--layout", type=str, default="L01")
    ap.add_argument("--all-layouts", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true")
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
        files = find_data_files(args.data_path.resolve())
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(p for p in data_dir.glob("*.json") if _is_instance_data_json(p))

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    out_dir = args.output_dir
    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    print(f"[data] {files[0].parent if files else data_dir}")
    print(f"[out]  {out_dir.resolve()}")
    print("-" * 60)

    ok = 0
    total = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p.resolve(), out_dir.resolve(), lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
