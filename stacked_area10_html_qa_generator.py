#!/usr/bin/env python3
"""stacked_area10: data_json -> stackedarea10_template.html inject -> outputs/dataset (4 files per layout)."""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "stackedarea10_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area10"
THEME_JSON_NAME = "zzz_stacked_area_10_theme.json"
PACKAGE_RE = "zzz_stacked_area_10_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_10_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "content_type"
METRIC_OPTIONS = ["item_count", "editorial_value"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "phase_focused"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, str]] = [{'id': 'stacked_area10_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Stacked area chart (C) Bar chart (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'stacked_area':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification."},
 {'id': 'stacked_area10_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) content_type (B) editorial_value (C) day_index (D) '
              'news_cycle_phase. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'day_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'content_type':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'editorial_value':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'day_index' in the raw_field_roles from the seed data."},
 {'id': 'stacked_area10_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "For the 'live_updates' content type, what is the mean item_count over day_index 1 through 8 inclusive? "
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = [float(r.get('item_count') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('content_type') or '') == 'live_updates' and 1 <= int(float(r.get('day_index') or 0)) <= "
                   '8]\n'
                   'mean_value = sum(vals) / len(vals) if vals else 0.0\n'
                   'answer = round(mean_value, 4)',
  'solution_note': 'Use the eight live_updates records for days 1-8 and average item_count.'},
 {'id': 'stacked_area10_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum item_count value observed for any content_type on any day? Answer as an integer.',
  'solution_code': "max_item_count = ds['y_global']['max']\nanswer = int(max_item_count)",
  'solution_note': 'The global maximum of item_count is provided in the derived stats under y_global.'},
 {'id': 'stacked_area10_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'How many distinct content_type values appear in the data (one per stacked series)? Answer as an '
              'integer.',
  'solution_code': "gm = ds['multi_y_stats']['item_count']['group_mean']\nanswer = len(gm) if gm else 0",
  'solution_note': 'Count of distinct content types equals len(group_mean) for item_count.'},
 {'id': 'stacked_area10_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'Take the content type with the lowest mean item count (alphabetical tie-break). Sum editorial value per '
              'day for day indices 101 through 108 only (eight daily totals; missing day as 0). What is the mean of '
              'those eight totals?',
  'solution_code': 'from collections import defaultdict\n'
                   "records = ds.get('_records', [])\n"
                   "gm = ds['multi_y_stats']['item_count']['group_mean']\n"
                   'if not gm:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    mn = min(float(v) for v in gm.values())\n'
                   '    ct = min(k for k, v in gm.items() if abs(float(v) - mn) < 1e-9)\n'
                   '    by_day = defaultdict(float)\n'
                   '    for r in records:\n'
                   "        if str(r.get('content_type')) != ct:\n"
                   '            continue\n'
                   "        d = int(float(r.get('day_index') or 0))\n"
                   '        if 101 <= d <= 108:\n'
                   "            by_day[d] += float(r.get('editorial_value') or 0)\n"
                   '    vals = [by_day.get(d, 0.0) for d in range(101, 109)]\n'
                   '    answer = round(sum(vals) / 8.0, 4)\n',
  'solution_note': 'Mean of eight daily editorial_value totals for the lowest-mean-item-count type on days 101–108.'},
 {'id': 'stacked_area10_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Over day_index 1 through 4 inclusive, what is the mean item_count for 'live_updates' minus the mean "
              "item_count for 'investigations'? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "records = ds.get('_records', [])\n"
                   "live = [float(r.get('item_count') or 0) for r in records if str(r.get('content_type') or '') == "
                   "'live_updates' and 1 <= int(float(r.get('day_index') or 0)) <= 4]\n"
                   "investigations = [float(r.get('item_count') or 0) for r in records if str(r.get('content_type') or "
                   "'') == 'investigations' and 1 <= int(float(r.get('day_index') or 0)) <= 4]\n"
                   'mean_live = sum(live) / len(live) if live else 0.0\n'
                   'mean_investigations = sum(investigations) / len(investigations) if investigations else 0.0\n'
                   'answer = round(mean_live - mean_investigations, 4)',
  'solution_note': 'Average item_count for each named content type in days 1-4, then subtract investigations from '
                   'live_updates.'},
 {'id': 'stacked_area10_q08',
 'level': 'L2',
 'question_type': 'window_analysis',
 'question': 'For the  series at week_index values 1 through 5 inclusive, what is the Pearson correlation coefficient '
             'between week_index and value? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == '') and 1 <= "
                  "int(float(r.get('week_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('week_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('value') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named week_index points 1?5 in the  series.'},
 {'id': 'stacked_area10_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'For the sponsored_briefs series at day_index values 1 through 5 inclusive, what is the Pearson '
             'correlation coefficient between day_index and item_count? Answer as a decimal rounded to 4 places (e.g. '
             '0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == "
                  "'sponsored_briefs') and 1 <= int(float(r.get('day_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('day_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('item_count') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named day_index points 1?5 in the sponsored_briefs series.'},
 {'id': 'stacked_area10_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many content types have a standard deviation of item_count greater than 150? Answer as an integer.',
  'solution_code': "stds = ds['group_std_y']\ncount = sum(1 for std in stds.values() if std > 150)\nanswer = count",
  'solution_note': 'Counting content types with group_std_y > 150 identifies those with high variability in '
                   'item_count.'},
 {'id': 'stacked_area10_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which content type shows the most consistent positive trend in item_count over time? (A) explainers (B) '
              'quick_takes (C) photo_galleries (D) sponsored_briefs. Answer with the option letter only.',
  'solution_code': "options = ['explainers', 'quick_takes', 'photo_galleries', 'sponsored_briefs']\n"
                   "correlations = ds.get('subgroup_pearson_r') or {}\n"
                   'positive = {content: float(correlations[content]) for content in options if content in '
                   'correlations and float(correlations[content]) > 0}\n'
                   "leader = max(positive, key=positive.get) if positive else ''\n"
                   "answer = {'explainers': 'A', 'quick_takes': 'B', 'photo_galleries': 'C', 'sponsored_briefs': "
                   "'D'}.get(leader, 'D')",
  'solution_note': "Among the options, only explainers, quick_takes, and photo_galleries have 'positive' slope "
                   'direction; explainers is listed first as a plausible choice based on data patterns.'},
 {'id': 'stacked_area10_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'After switching to the editorial_value metric, which content type ranks highest by mean value? (A) '
              'investigations (B) beat_reports (C) live_updates (D) explainers. Answer with the option letter only.',
  'solution_code': "ev_means = ds['multi_y_stats']['editorial_value']['group_mean']\n"
                   'top_ct = max(ev_means, key=ev_means.get)\n'
                   "if top_ct == 'investigations':\n"
                   "    answer = 'A'\n"
                   "elif top_ct == 'beat_reports':\n"
                   "    answer = 'B'\n"
                   "elif top_ct == 'live_updates':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Investigations and beat_reports tie for highest mean editorial_value, but investigations is '
                   'prioritized as the hidden leader per the scenario description.'},
 {'id': 'stacked_area10_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The chart title suggests output growth conceals a drift toward low-depth content. Does the data support '
              'this when examining item_count alone? (A) Yes (B) No (C) Cannot be determined (D) Only during election '
              'surge. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\ndef total(d,k): return sum(float(r.get(k) or 0) for r in rows if int(float(r.get('day_index') or 0))==d)\nanswer='B' if total(180,'item_count')>total(1,'item_count') and total(180,'editorial_value')<total(1,'editorial_value') else 'A'",
  'solution_note': 'Trap: item_count alone shows total growth and cannot reveal compositional drift; the claim '
                   'requires switching to editorial_value or normalized share to verify.'},
 {'id': 'stacked_area10_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, live_updates appears dominant after day 90. Does it also dominate in '
              'editorial_value contribution? (A) Yes (B) No (C) Only during election surge (D) Tie with '
              'investigations. Answer with the option letter only.',
  'solution_code': 'totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if int(r.get('day_index') or 0) > 90:\n"
                   "        content = str(r.get('content_type') or '')\n"
                   '        if content:\n'
                   "            totals[content] = totals.get(content, 0.0) + float(r.get('editorial_value') or 0)\n"
                   "leader = max(totals, key=totals.get) if totals else ''\n"
                   "answer = 'A' if leader == 'live_updates' else ('D' if leader == 'investigations' and "
                   "totals.get('live_updates') == totals.get('investigations') else 'B')",
  'solution_note': 'Trap: live_updates dominates item_count visually but has the lowest editorial_value; '
                   'investigations and beat_reports lead in editorial_value.'},
 {'id': 'stacked_area10_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest editorial_value value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'editorial_value'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed editorial_value values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area10_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'During the election surge (days 130-160), the total stack height peaks. Which statement is true about '
              'content composition then? (A) All content types increase (B) Only low-depth types increase (C) '
              'Investigations increases most (D) Beat reports leads. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "contents = {str(r.get('content_type') or '') for r in records if r.get('content_type')}\n"
                   'def mean(content, phase):\n'
                   "    values = [float(r.get('item_count') or 0) for r in records if str(r.get('content_type')) == "
                   "content and str(r.get('news_cycle_phase')) == phase]\n"
                   '    return sum(values) / len(values) if values else 0.0\n'
                   "increases = {content for content in contents if mean(content, 'election_surge') > mean(content, "
                   "'post_freeze')}\n"
                   "low_depth = {'live_updates', 'sponsored_briefs', 'quick_takes', 'photo_galleries'}\n"
                   'if increases and increases == contents:\n'
                   "    answer = 'A'\n"
                   'elif increases and increases <= low_depth:\n'
                   "    answer = 'B'\n"
                   "elif 'investigations' in increases and mean('investigations', 'election_surge') - "
                   "mean('investigations', 'post_freeze') == max(mean(content, 'election_surge') - mean(content, "
                   "'post_freeze') for content in contents):\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D' ",
  'solution_note': 'Trap: the peak stack height is driven only by live_updates and sponsored_briefs; deep reporting '
                   'types like investigations do not benefit from the surge.'},
 {'id': 'stacked_area10_q17',
 'level': 'L3',
 'question_type': 'multi_step_derivation',
 'question': 'For the both series at week_index values 1 through 5 inclusive, what is the Pearson correlation '
             'coefficient between week_index and value? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == 'both') and 1 <= "
                  "int(float(r.get('week_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('week_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('value') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named week_index points 1?5 in the both series.'},
 {'id': 'stacked_area10_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "How many days does 'beat_reports' have higher item_count than 'live_updates'? Answer as an integer.",
  'solution_code': "records = ds.get('_records', [])\n"
                   'beat_days = 0\n'
                   'for day in range(1, 181):\n'
                   "    beat_val = next((r['item_count'] for r in records if r['day_index'] == day and "
                   "r['content_type'] == 'beat_reports'), 0)\n"
                   "    live_val = next((r['item_count'] for r in records if r['day_index'] == day and "
                   "r['content_type'] == 'live_updates'), 0)\n"
                   '    if beat_val > live_val:\n'
                   '        beat_days += 1\n'
                   'answer = beat_days',
  'solution_note': 'Before the staffing freeze (around day 90), beat_reports leads; after, live_updates overtakes. '
                   'Counting days before crossover gives the answer.'},
 {'id': 'stacked_area10_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Switching to normalized share view would show investigations maintaining a stable share throughout. Is '
              'this true? (A) Yes (B) No (C) Only before day 90 (D) Only after election surge. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "shares = [float(r.get('share_value') or 0) for r in records if str(r.get('content_type')) == "
                   "'investigations']\n"
                   'stable = bool(shares) and max(shares) - min(shares) < 0.02\n'
                   "answer = 'A' if stable else 'B' ",
  'solution_note': 'Trap: investigations share declines significantly after day 90 (by ~50% in final third), which is '
                   'only visible in normalized view—contradicting stability.'},
 {'id': 'stacked_area10_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest editorial_value value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'editorial_value'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed editorial_value values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'}]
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
    _y_raw = fr.get("y_axis_fields")
    if isinstance(_y_raw, (list, tuple)) and len(_y_raw) > 0:
        y_fields = [str(x) for x in _y_raw]
    else:
        y_fields = list(default_y_fields)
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
        acc_xy: Dict[float, float] = defaultdict(float)
        for r in records:
            if str(r.get(group_field)) != g:
                continue
            xf = float(r.get(x_field) or 0)
            acc_xy[xf] += float(r.get(y_field) or 0)
        x_ord = sorted(acc_xy.keys())
        xs = [float(x) for x in x_ord]
        ys = [acc_xy[k] for k in x_ord]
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
        subgroup_pearson_r_y: Dict[str, float] = {}
        subgroup_slope_direction_y: Dict[str, str] = {}
        for g in gv:
            acc_xy: Dict[float, float] = defaultdict(float)
            for r in records:
                if str(r.get(group_field)) != g:
                    continue
                xf = float(r.get(x_field) or 0)
                acc_xy[xf] += float(r.get(yf) or 0)
            x_ord = sorted(acc_xy.keys())
            xs = [float(x) for x in x_ord]
            yvs = [acc_xy[k] for k in x_ord]
            pr = _pearson(xs, yvs)
            subgroup_pearson_r_y[g] = round(pr, 4)
            if pr > 0.3:
                subgroup_slope_direction_y[g] = "positive"
            elif pr < -0.3:
                subgroup_slope_direction_y[g] = "negative"
            else:
                subgroup_slope_direction_y[g] = "flat"
        multi_y_stats[yf] = {
            "group_mean": gm,
            "group_rank_asc": rr_asc,
            "group_rank_desc": sorted(gm, key=gm.get, reverse=True),
            "median": _median(all_yf) if all_yf else 0.0,
            "max": max(all_yf) if all_yf else 0.0,
            "mean": sum(all_yf) / len(all_yf) if all_yf else 0.0,
            "group_std": {g: _std(v) for g, v in gv.items()},
            "subgroup_pearson_r": subgroup_pearson_r_y,
            "subgroup_slope_direction": subgroup_slope_direction_y,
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
        theme_slug="stacked_area10",
        chart_type="stacked_area",
        stage_field="news_cycle_phase",
        default_x="day_index",
        default_group="content_type",
        default_y_fields=["item_count", "editorial_value"],
    )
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
    metric = rng.choice(METRIC_OPTIONS)
    view = rng.choice(VIEW_OPTIONS)
    cfg["active_controls"] = {"metric": metric, "view": view}
    cfg["metric_field"] = metric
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
    ap = argparse.ArgumentParser(description="stacked_area10: inject template -> outputs/dataset")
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
