#!/usr/bin/env python3
"""stacked_area_06: data_json -> stackedarea06_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "stackedarea06_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area_06"
THEME_JSON_NAME = "zzz_stacked_area_06_theme.json"
PACKAGE_RE = "zzz_stacked_area_06_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_06_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "donor_segment"
METRIC_OPTIONS = ["donation_amount", "share_value", "retention_score"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "phase_focused"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, str]] = [{'id': 'stacked_area_06_q01',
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
 {'id': 'stacked_area_06_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) donor_segment (B) donation_amount (C) month_index (D) '
              'share_value. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'month_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'donor_segment':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'donation_amount':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'month_index' in the raw_field_roles from the seed data."},
 {'id': 'stacked_area_06_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "For the 'small_recurring' donor segment, what is the mean donation_amount over month_index 1 through 8 "
              'inclusive? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = [float(r.get('donation_amount') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('donor_segment') or '') == 'small_recurring' and 1 <= int(float(r.get('month_index') or "
                   '0)) <= 8]\n'
                   'mean_value = sum(vals) / len(vals) if vals else 0.0\n'
                   'answer = round(mean_value, 4)',
  'solution_note': 'Use the eight small_recurring records for months 1-8 and average donation_amount.'},
 {'id': 'stacked_area_06_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum donation amount recorded for the 'emergency_appeals' segment? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_emergency = ds['group_max_y']['emergency_appeals']\nanswer = round(max_emergency, 4)",
  'solution_note': 'The group_max_y dictionary contains the maximum donation_amount per donor_segment.'},
 {'id': 'stacked_area_06_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'With Donation Amount selected, what is the mean donation_amount for the emergency_appeals series at '
              'month_index 13 through 18 inclusive? Answer rounded to 2 decimal places.',
  'solution_code': "vals = [float(r.get('donation_amount') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('donor_segment')) == 'emergency_appeals' and 13 <= int(r.get('month_index') or 0) <= "
                   '18]\n'
                   'answer = round(sum(vals) / len(vals), 2) if vals else 0.0\n',
  'solution_note': 'Mean of six visible emergency_appeals values at months 13–18; the selected metric is Donation '
                   'Amount.'},
 {'id': 'stacked_area_06_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the rank of 'corporate_match' when segments are ordered by mean donation amount descending? "
              'Answer as an integer (e.g. 1).',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\n"
                   "rank = rank_list.index('corporate_match') + 1\n"
                   'answer = rank',
  'solution_note': 'The group_rank_by_mean_y_desc list orders segments by mean donation_amount from highest to '
                   'lowest.'},
 {'id': 'stacked_area_06_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "For the 'emergency_appeals' donor segment, what is the mean donation_amount over month_index 147 "
              'through 154 inclusive? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = [float(r.get('donation_amount') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('donor_segment') or '') == 'emergency_appeals' and 147 <= int(float(r.get('month_index') "
                   'or 0)) <= 154]\n'
                   'mean_value = sum(vals) / len(vals) if vals else 0.0\n'
                   'answer = round(mean_value, 4)',
  'solution_note': 'Use the eight emergency_appeals records for months 147-154 and average donation_amount.'},
 {'id': 'stacked_area_06_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Over month_index 1 through 4 inclusive, what is the mean donation_amount for 'small_recurring' minus "
              "the mean donation_amount for 'emergency_appeals'? Answer as a decimal rounded to 4 places (e.g. "
              '0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "small = [float(r.get('donation_amount') or 0) for r in records if str(r.get('donor_segment') or "
                   "'') == 'small_recurring' and 1 <= int(float(r.get('month_index') or 0)) <= 4]\n"
                   "emergency = [float(r.get('donation_amount') or 0) for r in records if str(r.get('donor_segment') "
                   "or '') == 'emergency_appeals' and 1 <= int(float(r.get('month_index') or 0)) <= 4]\n"
                   'mean_small = sum(small) / len(small) if small else 0.0\n'
                   'mean_emergency = sum(emergency) / len(emergency) if emergency else 0.0\n'
                   'answer = round(mean_small - mean_emergency, 4)',
  'solution_note': 'Average donation_amount for each named segment in months 1-4, then subtract emergency_appeals from '
                   'small_recurring.'},
 {'id': 'stacked_area_06_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'For the major_gifts series at month_index values 1 through 5 inclusive, what is the Pearson correlation '
             'coefficient between month_index and donation_amount? Answer as a decimal rounded to 4 places (e.g. '
             '0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == 'major_gifts') "
                  "and 1 <= int(float(r.get('month_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('month_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('donation_amount') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named month_index points 1?5 in the major_gifts series.'},
 {'id': 'stacked_area_06_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many records have a donation_amount above the 90th percentile of all donation amounts? Answer as an '
              'integer (e.g. 123).',
  'solution_code': "p90 = ds['y_global']['p90']\n"
                   "records = ds.get('_records', [])\n"
                   "count = sum(1 for r in records if float(r['donation_amount']) > p90)\n"
                   'answer = count',
  'solution_note': 'Count records where donation_amount exceeds the global 90th percentile value.'},
 {'id': 'stacked_area_06_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which donor segment shows the highest standard deviation in donation_amount? (A) small_recurring (B) '
              'emergency_appeals (C) major_gifts (D) corporate_match. Answer with the option letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'max_std_seg = max(stds, key=stds.get)\n'
                   "if max_std_seg == 'small_recurring':\n"
                   "    answer = 'A'\n"
                   "elif max_std_seg == 'emergency_appeals':\n"
                   "    answer = 'B'\n"
                   "elif max_std_seg == 'major_gifts':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare group_std_y values to find the segment with the highest variability in donation_amount.'},
 {'id': 'stacked_area_06_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'At month_index 13 in the donation_amount view, is emergency_appeals the top contributor? (A) Yes (B) No '
              '(C) It ties for first (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('month_index') or 0)) == 13]\n"
                   'if not rows:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    best = max(float(r.get('donation_amount') or 0) for r in rows)\n"
                   "    leaders = [str(r.get('donor_segment')) for r in rows if float(r.get('donation_amount') or 0) "
                   '== best]\n'
                   "    answer = 'C' if 'emergency_appeals' in leaders and len(leaders) > 1 else ('A' if leaders == "
                   "['emergency_appeals'] else 'B')",
  'solution_note': 'The month_index 13 tooltip shows every donor segment and its donation_amount, so the leader is '
                   'directly comparable.'},
 {'id': 'stacked_area_06_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "The title states 'Donation Growth Built on a Narrow and Shock-Sensitive Source Base.' Does the default "
              'view support this claim without interaction? (A) Yes (B) No (C) Cannot be determined (D) Only '
              'partially. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "months = sorted({int(r.get('month_index') or 0) for r in records if int(r.get('month_index') or 0) "
                   "> 42 and 'in_event' not in str(r.get('campaign_phase') or '')})\n"
                   'leaders = []\n'
                   'for month in months:\n'
                   "    rows = [r for r in records if int(r.get('month_index') or 0) == month]\n"
                   '    if rows:\n'
                   "        leaders.append(max(rows, key=lambda r: float(r.get('share_value') or "
                   "0)).get('donor_segment'))\n"
                   'if not leaders:\n'
                   "    answer = 'D'\n"
                   "elif all(leader == 'small_recurring' for leader in leaders):\n"
                   "    answer = 'A'\n"
                   "elif any(leader == 'small_recurring' for leader in leaders):\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B' ",
  'solution_note': 'Trap: The default absolute stacked view shows steady growth and masks the narrow/shock-sensitive '
                   'base; interaction (e.g., normalized view) is needed to reveal the truth.'},
 {'id': 'stacked_area_06_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "In the default view, 'small_recurring' appears dominant overall. Does it maintain the highest mean "
              'share_value across all segments? (A) Yes (B) No (C) Only in early months (D) Cannot be determined. '
              'Answer with the option letter only.',
  'solution_code': "mean_shares = ds['multi_y_stats']['share_value']['group_mean']\n"
                   'top_share_seg = max(mean_shares, key=mean_shares.get)\n'
                   "if top_share_seg == 'small_recurring':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Although small_recurring has the highest mean donation_amount, its mean share_value is also '
                   'highest, so no reversal here—but the question tests if the model confuses absolute vs. share '
                   'dominance.'},
 {'id': 'stacked_area_06_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest donation_amount value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'donation_amount'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed donation_amount values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area_06_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'At month_index 43 in the share_value view, is small_recurring the top contributor? (A) Yes (B) No (C) '
              'It ties for first (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('month_index') or 0)) == 43]\n"
                   'if not rows:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    best = max(float(r.get('share_value') or 0) for r in rows)\n"
                   "    leaders = [str(r.get('donor_segment')) for r in rows if float(r.get('share_value') or 0) == "
                   'best]\n'
                   "    answer = 'C' if 'small_recurring' in leaders and len(leaders) > 1 else ('A' if leaders == "
                   "['small_recurring'] else 'B')",
  'solution_note': 'The share_value tooltip at the explicit month_index 43 shows all donor-segment shares; no '
                   'event-phase label is required.'},
 {'id': 'stacked_area_06_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "For the 'small_recurring' donor segment, what is the mean share_value over month_index 1 through 8 "
              'inclusive? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = [float(r.get('share_value') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('donor_segment') or '') == 'small_recurring' and 1 <= int(float(r.get('month_index') or "
                   '0)) <= 8]\n'
                   'mean_value = sum(vals) / len(vals) if vals else 0.0\n'
                   'answer = round(mean_value, 4)',
  'solution_note': 'Use the eight small_recurring records for months 1-8 and average share_value.'},
 {'id': 'stacked_area_06_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest donation_amount value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'donation_amount'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed donation_amount values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area_06_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'At month_index 43 in the share_value view, do the four smallest segment values sum to less than 8%? (A) '
              'Yes (B) No (C) Exactly 8% (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "shares = sorted(round(float(r.get('share_value') or 0), 2) for r in ds.get('_records', []) if "
                   "int(float(r.get('month_index') or 0)) == 43)\n"
                   'if len(shares) < 4:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    total = sum(shares[:4])\n'
                   "    answer = 'A' if total < 8.0 else ('B' if total > 8.0 else 'C')",
  'solution_note': 'Only the four smallest share_value entries, rounded to the two decimals displayed in the '
                   'month_index 43 tooltip, are summed.'},
 {'id': 'stacked_area_06_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Does 'emergency_appeals' surpass 'small_recurring' in mean donation_amount? (A) Yes (B) No (C) Only "
              'during events (D) They are equal. Answer with the option letter only.',
  'solution_code': "mean_small = ds['group_mean_y']['small_recurring']\n"
                   "mean_emergency = ds['group_mean_y']['emergency_appeals']\n"
                   'if mean_emergency > mean_small:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Although emergency_appeals spikes during events, its overall mean (136,881) is less than '
                   "small_recurring's (152,119), so the aggregate view correctly shows small_recurring as higher—no "
                   'reversal in means.'}]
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
        theme_slug="stacked_area_06",
        chart_type="stacked_area",
        stage_field="campaign_phase",
        default_x="month_index",
        default_group="donor_segment",
        default_y_fields=["donation_amount", "share_value"],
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


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend key count equals series count (unchanged)."""
    if not names:
        return {}
    n = len(names)
    if n < 2:
        return {nm: True for nm in names}
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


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


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)
    # Template always includes x-axis slider + inside dataZoom
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    active = {
        "metric": rng.choice(METRIC_OPTIONS),
        "view": rng.choice(VIEW_OPTIONS),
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
    ap = argparse.ArgumentParser(description="stacked_area_06: inject template -> outputs/dataset")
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
