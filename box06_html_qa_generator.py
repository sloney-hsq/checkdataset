#!/usr/bin/env python3
"""
从 box_06 数据 JSON 生成可交互 HTML（box06_template.html）与配套 QA JSON。

目录约定：
  - 输入：Box/box_06/outputs/data_json/*.json
  - 输出：Box/box_06/outputs/dataset/*.html、*.json
"""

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
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "box06_template.html"
PACKAGE_NAME = "zzz_box_06_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_06"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
# 与 box06_template.html 中 FACILITIES 一致；legend 固定 4 个系列，legend_selected 键数须与此相同
BOX06_CHART_SERIES_NAMES = [
    "cold_storage",
    "dry_warehouse",
    "processing_plant",
    "retail_distribution",
]
CONTROL_OPTIONS = {
    "quarter": ["all", "Q1_2024", "Q2_2024", "Q3_2024", "Q4_2024"],
    "metric": ["correction_days", "extreme_case_flag"],
}

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'box_06_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed in the visualization? (A) Bar chart (B) Line chart (C) Box plot (D) '
              'Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'box':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'box' in the package specification."},
 {'id': 'box_06_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the y-axis of the chart? (A) inspection_team (B) facility_class (C) '
              'correction_days (D) issue_severity. Answer with the option letter only.',
  'solution_code': "y_field = ds['field_mapping']['y_field']\n"
                   "if y_field == 'correction_days':\n"
                   "    answer = 'C'\n"
                   "elif y_field == 'inspection_team':\n"
                   "    answer = 'A'\n"
                   "elif y_field == 'facility_class':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The y-axis encodes 'correction_days' as per the field mapping in derived stats."},
 {'id': 'box_06_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum visible correction_days value in the retail_distribution box-plot group? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('retail_distribution', 0.0)), 4)",
  'solution_note': 'Read the visible extreme for the named retail_distribution group.'},
 {'id': 'box_06_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum correction_days value observed in the cold_storage facility class? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['cold_storage']\nanswer = round(max_val, 4)",
  'solution_note': 'The maximum value for cold_storage is precomputed in group_max_y.'},
 {'id': 'box_06_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For Team_Alpha in the cold_storage series, what Median correction_days is displayed in the boxplot '
              'tooltip? Answer rounded to 2 decimal places.',
  'solution_code': "vals = sorted(float(r.get('correction_days') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('inspection_team') or '') == 'Team_Alpha' and str(r.get('facility_class') or '') == "
                   "'cold_storage')\n"
                   'if not vals:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    k = (len(vals) - 1) * 0.5\n'
                   '    lo = int(k)\n'
                   '    hi = min(lo + 1, len(vals) - 1)\n'
                   '    answer = round(vals[lo] + (k - lo) * (vals[hi] - vals[lo]), 2)',
  'solution_note': 'The team, facility series, and Median are visible in one tooltip; the hidden issue_severity '
                   'count is not used.'},
 {'id': 'box_06_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the maximum visible correction_days value in the dry_warehouse box-plot group? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('dry_warehouse', 0.0)), 4)",
  'solution_note': 'Read the visible extreme for the named dry_warehouse group.'},
 {'id': 'box_06_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the interquartile range (IQR) of correction_days for Team_Delta in cold_storage facilities? '
              'Use the formula IQR = Q3 - Q1. Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "vals = sorted(float(r.get('correction_days') or 0) for r in records if "
                   "str(r.get('inspection_team') or '') == 'Team_Delta' and str(r.get('facility_class') or '') == "
                   "'cold_storage')\n"
                   'def _pct(p):\n'
                   '    if not vals:\n'
                   '        return 0.0\n'
                   '    k = (len(vals) - 1) * p\n'
                   '    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '    return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   'answer = round(_pct(0.75) - _pct(0.25), 4)',
  'solution_note': 'Uses the same linear-interpolation Q1 and Q3 definition as the displayed box plot for the named '
                   'team and facility.'},
 {'id': 'box_06_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'For Team_Alpha in the cold_storage series, what Max correction_days is displayed in the boxplot '
              'tooltip? Answer rounded to 2 decimal places.',
  'solution_code': "vals = [float(r.get('correction_days') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('inspection_team') or '') == 'Team_Alpha' and str(r.get('facility_class') or '') == "
                   "'cold_storage']\n"
                   'answer = round(max(vals), 2) if vals else 0.0',
  'solution_note': 'Max is displayed directly for the named team/facility box; no extreme_case_flag or '
                   'underlying-record count is needed.'},
 {'id': 'box_06_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the difference in median correction_days between Team_Alpha and Team_Delta when considering '
              'only dry_warehouse facilities? Compute as median(Team_Delta) - median(Team_Alpha). Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "alpha_vals = [r['correction_days'] for r in records if r['inspection_team'] == 'Team_Alpha' and "
                   "r['facility_class'] == 'dry_warehouse']\n"
                   "delta_vals = [r['correction_days'] for r in records if r['inspection_team'] == 'Team_Delta' and "
                   "r['facility_class'] == 'dry_warehouse']\n"
                   'import statistics\n'
                   'alpha_med = statistics.median(alpha_vals) if alpha_vals else 0\n'
                   'delta_med = statistics.median(delta_vals) if delta_vals else 0\n'
                   'diff = delta_med - alpha_med\n'
                   'answer = round(diff, 4)',
  'solution_note': 'The median difference in dry_warehouse requires computing medians from filtered records for both '
                   'teams.'},
 {'id': 'box_06_q10',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'What is the maximum visible correction_days value in the retail_distribution box-plot group? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('retail_distribution', 0.0)), 4)",
  'solution_note': 'Read the visible extreme for the named retail_distribution group.'},
 {'id': 'box_06_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'When comparing facility classes by mean correction_days, which class has the highest mean? (A) '
              'cold_storage (B) dry_warehouse (C) processing_plant (D) retail_distribution. Answer with the option '
              'letter only.',
  'solution_code': "means = ds['group_mean_y']\n"
                   'top_class = max(means, key=means.get)\n'
                   "if top_class == 'cold_storage':\n"
                   "    answer = 'A'\n"
                   "elif top_class == 'dry_warehouse':\n"
                   "    answer = 'B'\n"
                   "elif top_class == 'processing_plant':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The class with the highest mean correction_days is identified from precomputed group_mean_y.'},
 {'id': 'box_06_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Which facility class shows the largest range (max - min) in correction_days? (A) cold_storage (B) '
              'dry_warehouse (C) processing_plant (D) retail_distribution. Answer with the option letter only.',
  'solution_code': 'ranges = {}\n'
                   "for fac in ds['group_min_y'].keys():\n"
                   "    r = ds['group_max_y'][fac] - ds['group_min_y'][fac]\n"
                   '    ranges[fac] = r\n'
                   'max_range_fac = max(ranges, key=ranges.get)\n'
                   "if max_range_fac == 'cold_storage':\n"
                   "    answer = 'A'\n"
                   "elif max_range_fac == 'dry_warehouse':\n"
                   "    answer = 'B'\n"
                   "elif max_range_fac == 'processing_plant':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The facility class with the largest range is determined by comparing precomputed min and max '
                   'values.'},
 {'id': 'box_06_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The aggregate view suggests Team_Alpha is the best performer due to its low median. Does Team_Alpha '
              'also have the narrowest IQR in cold_storage facilities? (A) Yes (B) No (C) Cannot be determined (D) '
              'Only in Q3_2024. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "choices = ['Team_Alpha', 'Team_Delta', 'Team_Beta', 'Team_Gamma']\n"
                   'def _iqr(team):\n'
                   "    vals = sorted(float(r.get('correction_days') or 0) for r in rows if "
                   "str(r.get('inspection_team') or '') == team and str(r.get('facility_class') or '') == "
                   "'cold_storage')\n"
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _pct(0.75) - _pct(0.25)\n'
                   'iqrs = {team: _iqr(team) for team in choices}\n'
                   'if any(v is None for v in iqrs.values()):\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    best = min(iqrs.values())\n'
                   "    answer = 'A' if abs(iqrs['Team_Alpha'] - best) < 1e-12 else 'B'",
  'solution_note': "Computes each listed team's cold_storage IQR with the template's linear-interpolation "
                   'quartiles.'},
 {'id': 'box_06_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the aggregate view, Team_Alpha has a lower median than Team_Delta. Is this ordering preserved in '
              'the dry_warehouse facility class? (A) Yes (B) No (C) They are equal (D) Data unavailable. Answer with '
              'the option letter only.',
  'solution_code': 'import statistics\n'
                   "records = ds.get('_records', [])\n"
                   'def _median(team):\n'
                   "    vals = [float(r.get('correction_days') or 0) for r in records if "
                   "str(r.get('inspection_team') or '') == team and str(r.get('facility_class') or '') == "
                   "'dry_warehouse']\n"
                   '    return statistics.median(vals) if vals else None\n'
                   "alpha_med, delta_med = _median('Team_Alpha'), _median('Team_Delta')\n"
                   'if alpha_med is None or delta_med is None:\n'
                   "    answer = 'D'\n"
                   'elif alpha_med < delta_med:\n'
                   "    answer = 'A'\n"
                   'elif alpha_med > delta_med:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compares the two named dry_warehouse medians and explicitly handles equality and unavailable '
                   'data.'},
 {'id': 'box_06_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the cold_storage series, which team has the larger IQR of correction_days based on the displayed '
              'Q1 and Q3 values? (A) Team_Alpha (B) Team_Delta (C) They are equal (D) Data unavailable. Answer with '
              'the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _iqr(team):\n'
                   "    vals = sorted(float(r.get('correction_days') or 0) for r in rows if "
                   "str(r.get('inspection_team') or '') == team and str(r.get('facility_class') or '') == "
                   "'cold_storage')\n"
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        if len(vals) == 1:\n'
                   '            return vals[0]\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo = int(k)\n'
                   '        hi = min(lo + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return round(round(_pct(0.75), 2) - round(_pct(0.25), 2), 2)\n'
                   "a = _iqr('Team_Alpha')\n"
                   "d = _iqr('Team_Delta')\n"
                   'if a is None or d is None:\n'
                   "    answer = 'D'\n"
                   'elif a > d:\n'
                   "    answer = 'A'\n"
                   'elif d > a:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The comparison uses only Q1 and Q3 from two named cold_storage tooltips; hidden extreme flags '
                   'and record counts are removed.'},
 {'id': 'box_06_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which listed team has the narrowest IQR of correction_days in cold_storage facilities? Use the '
              'displayed box-plot IQR (Q3 minus Q1). (A) Team_Alpha (B) Team_Delta (C) Team_Beta (D) Team_Gamma. '
              'Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "choices = ['Team_Alpha', 'Team_Delta', 'Team_Beta', 'Team_Gamma']\n"
                   'def _iqr(team):\n'
                   "    vals = sorted(float(r.get('correction_days') or 0) for r in rows if "
                   "str(r.get('inspection_team') or '') == team and str(r.get('facility_class') or '') == "
                   "'cold_storage')\n"
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _pct(0.75) - _pct(0.25)\n'
                   'iqrs = {team: _iqr(team) for team in choices}\n'
                   'leader = min((team for team in choices if iqrs[team] is not None), key=lambda team: (iqrs[team], '
                   'team), default=None)\n'
                   "answer = {'Team_Alpha': 'A', 'Team_Delta': 'B', 'Team_Beta': 'C', 'Team_Gamma': 'D'}.get(leader, "
                   "'D')",
  'solution_note': 'Replaces the undefined reliability composite with the directly displayed IQR and compares only '
                   'the four listed teams.'},
 {'id': 'box_06_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For Team_Alpha in the retail_distribution series, what is the displayed range of correction_days (Max '
              'minus Min)? Answer rounded to 2 decimal places.',
  'solution_code': "vals = [float(r.get('correction_days') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('inspection_team') or '') == 'Team_Alpha' and str(r.get('facility_class') or '') == "
                   "'retail_distribution']\n"
                   'if vals:\n'
                   '    min_display = round(min(vals), 1)\n'
                   '    max_display = round(max(vals), 2)\n'
                   '    answer = round(max_display - min_display, 2)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'The range uses only the displayed Min and Max for one named box; no hidden extreme_case_flag '
                   'count is used.'},
 {'id': 'box_06_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the processing_plant series, which team has the lower displayed Median correction_days? (A) '
              'Team_Alpha (B) Team_Delta (C) They are equal (D) Data unavailable. Answer with the option letter '
              'only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _median(team):\n'
                   "    vals = sorted(float(r.get('correction_days') or 0) for r in rows if "
                   "str(r.get('inspection_team') or '') == team and str(r.get('facility_class') or '') == "
                   "'processing_plant')\n"
                   '    if not vals:\n'
                   '        return None\n'
                   '    k = (len(vals) - 1) * 0.5\n'
                   '    lo = int(k)\n'
                   '    hi = min(lo + 1, len(vals) - 1)\n'
                   '    return round(vals[lo] + (k - lo) * (vals[hi] - vals[lo]), 2)\n'
                   "a = _median('Team_Alpha')\n"
                   "d = _median('Team_Delta')\n"
                   'if a is None or d is None:\n'
                   "    answer = 'D'\n"
                   'elif a < d:\n'
                   "    answer = 'A'\n"
                   'elif d < a:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'This compares two tooltip-visible Median values in one visible facility series; hidden flags and '
                   'total counts are not used.'},
 {'id': 'box_06_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the cold_storage series, which team has the higher displayed Max correction_days? (A) Team_Alpha '
              '(B) Team_Delta (C) They are equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _max(team):\n'
                   "    vals = [float(r.get('correction_days') or 0) for r in rows if str(r.get('inspection_team') "
                   "or '') == team and str(r.get('facility_class') or '') == 'cold_storage']\n"
                   '    return round(max(vals), 2) if vals else None\n'
                   "a = _max('Team_Alpha')\n"
                   "d = _max('Team_Delta')\n"
                   'if a is None or d is None:\n'
                   "    answer = 'D'\n"
                   'elif a > d:\n'
                   "    answer = 'A'\n"
                   'elif d > a:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The answer comes from the displayed Max values of two named cold_storage boxes; scenario_mode '
                   'and regulatory flags are not used.'},
 {'id': 'box_06_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "In the processing_plant facility class, is Team_Delta's median correction_days lower than "
              "Team_Alpha's? (A) Yes (B) No (C) They are equal (D) Data unavailable. Answer with the option letter "
              'only.',
  'solution_code': 'import statistics\n'
                   "rows = ds.get('_records', [])\n"
                   'def _median(team):\n'
                   "    vals = [float(r.get('correction_days') or 0) for r in rows if str(r.get('inspection_team') "
                   "or '') == team and str(r.get('facility_class') or '') == 'processing_plant']\n"
                   '    return statistics.median(vals) if vals else None\n'
                   "delta, alpha = _median('Team_Delta'), _median('Team_Alpha')\n"
                   'if delta is None or alpha is None:\n'
                   "    answer = 'D'\n"
                   'elif delta < alpha:\n'
                   "    answer = 'A'\n"
                   'elif delta > alpha:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Uses one visible facility class, so the answer choices are mutually exclusive and the medians '
                   'are directly comparable.'}]

def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (all keys present)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, _records: List[Dict[str, Any]], _data: Dict[str, Any]) -> dict:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: dict = {}
    active: Dict[str, str] = {}
    if CONTROL_OPTIONS:
        active = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
        cfg["active_controls"] = active
        if active.get("metric") is not None:
            cfg["metric_field"] = active["metric"]
    # 与模板 option 中 series 名一致（固定 4 类目），避免按季度/指标过滤后键数少于图例系列数
    names = list(BOX06_CHART_SERIES_NAMES)
    if names:
        cfg["legend_selected"] = _random_legend_hide(names, rng)
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    return cfg


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    mode = data.get("scenario_mode") or ""
    return f"Box plot ({THEME_SLUG}) — {mode}".strip(" —")


def pick_tagline(data: Dict[str, Any]) -> str:
    t = data.get("page_subtitle") or data.get("theme_tagline") or data.get("tagline")
    if t:
        return str(t).strip()
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return ""
    pkg = load_json(pkg_path)
    sm = (pkg.get("theme_spec") or {}).get("semantic_summary") or {}
    if sm.get("analytical_challenge"):
        return str(sm["analytical_challenge"]).strip()
    tensions = (pkg.get("theme") or {}).get("analysis_tensions") or []
    if tensions:
        return str(tensions[0]).strip()
    return ""


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    existing = data.get("layout")
    if isinstance(existing, dict) and existing:
        layout = existing
    else:
        layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "layout_id": layout_id,
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "scenario_mode": data.get("scenario_mode"),
        "applied_events": data.get("applied_events"),
        "story_metadata": data.get("story_metadata"),
    }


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
    template: str,
    title: str,
    tagline: str,
    demo_payload: Dict[str, Any],
    tools_embed: str,
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    if tagline:
        out = out.replace("__TAGLINE__", html_module.escape(tagline))
    else:
        out = out.replace(
            '<p class="page-tagline">__TAGLINE__</p>',
            "",
        )
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("series") or fr.get("group_by_field") or "facility_class")
    value_field = str(fr.get("value") or fr.get("value_field") or "correction_days")
    cat_field = str(fr.get("category") or fr.get("category_field") or "inspection_team")
    cond_field = str(fr.get("condition") or "inspection_quarter")

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    issue_severity_counts: Dict[str, int] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(value_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        sev = str(r.get("issue_severity", ""))
        if sev:
            issue_severity_counts[sev] = issue_severity_counts.get(sev, 0) + 1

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

    def _iqr(vals: List[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        q1 = s[int(0.25 * (n - 1))]
        q3 = s[int(0.75 * (n - 1))]
        return float(q3 - q1)

    def _p90(vals: List[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        return float(s[int(0.90 * (n - 1))])

    team_facility_vals: Dict[str, Dict[str, List[float]]] = {}
    team_aggregate: Dict[str, List[float]] = {}
    for r in records:
        team = str(r.get(cat_field, ""))
        fac = str(r.get(group_field, ""))
        y = float(r.get(value_field) or 0)
        if team:
            team_aggregate.setdefault(team, []).append(y)
        if team and fac:
            team_facility_vals.setdefault(team, {}).setdefault(fac, []).append(y)

    team_facility_iqr: Dict[str, Dict[str, float]] = {}
    team_facility_max: Dict[str, Dict[str, float]] = {}
    team_facility_median: Dict[str, Dict[str, float]] = {}
    team_facility_percentile: Dict[str, Dict[str, Dict[int, float]]] = {}
    for team, facs in team_facility_vals.items():
        team_facility_iqr[team] = {}
        team_facility_max[team] = {}
        team_facility_median[team] = {}
        team_facility_percentile[team] = {}
        for fac, vals in facs.items():
            team_facility_iqr[team][fac] = _iqr(vals)
            team_facility_max[team][fac] = max(vals) if vals else 0.0
            team_facility_median[team][fac] = _median(vals)
            team_facility_percentile[team][fac] = {90: _p90(vals)}

    team_aggregate_median = {t: _median(v) for t, v in team_aggregate.items()}

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    extreme_n = sum(1 for r in records if r.get("extreme_case_flag"))
    extreme_count_by_facility: Dict[str, int] = {}
    team_facility_extreme_count: Dict[str, Dict[str, int]] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if g and r.get("extreme_case_flag"):
            extreme_count_by_facility[g] = extreme_count_by_facility.get(g, 0) + 1
        if r.get("extreme_case_flag"):
            team = str(r.get(cat_field, ""))
            fac = str(r.get(group_field, ""))
            if team and fac:
                d = team_facility_extreme_count.setdefault(team, {})
                d[fac] = d.get(fac, 0) + 1

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": sum(all_y) / len(all_y) if all_y else 0,
            "median": _median(all_y) if all_y else 0,
        },
        "group_mean_y": group_mean,
        "group_counts": {g: len(v) for g, v in group_vals.items()},
        "group_median_y": {g: _median(v) for g, v in group_vals.items()},
        "group_min_y": {g: min(v) for g, v in group_vals.items()},
        "group_max_y": {g: max(v) for g, v in group_vals.items()},
        "group_std_y": {g: _std(v) for g, v in group_vals.items()},
        "group_rank_by_mean_y_asc": rank_asc,
        "stage_counts": stage_counts,
        "issue_severity_counts": issue_severity_counts,
        "scenario_mode": str(data.get("scenario_mode") or ""),
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "flag_counts": {"extreme_case_flag": extreme_n},
        "extreme_count_by_facility": extreme_count_by_facility,
        "team_facility_iqr": team_facility_iqr,
        "team_facility_max": team_facility_max,
        "team_facility_median": team_facility_median,
        "team_facility_percentile": team_facility_percentile,
        "team_aggregate_median": team_aggregate_median,
        "team_facility_extreme_count": team_facility_extreme_count,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。"""
    if isinstance(solution_code, tuple):
        solution_code = "".join(solution_code)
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
    """从 QA_POOL 随机抽取 n_sample 道题，执行 solution_code 得到答案。"""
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

    return {
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "title": title,
        "instance_id": data.get("instance_id"),
        "scenario_mode": data.get("scenario_mode"),
        "record_count": len(records),
        "qa_pairs": qa_pairs,
    }


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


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
    tagline = pick_tagline(data)
    stem = parse_seed_layout_stem(data_path, layout_id)

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("instance_id") or bundle_show.get("theme_id", "")) + "_show"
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
    ap = argparse.ArgumentParser(
        description=(
            "Generate box_06 HTML + QA JSON (box06_template.html). "
            "Embedded echarts_tools: hover, click, zoom_data (x dataZoom), "
            "brush_data (x category range / clear), in_context_click (.control-btn); "
            "drag_node is not supported (returns a fixed message)."
        )
    )
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="HTML 与 QA JSON 输出目录（默认 outputs/dataset）",
    )
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils 布局 id")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="对 box 布局池每个 id 各生成一套 HTML/JSON",
    )
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 box 可用布局后退出")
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
        files = [p for p in files if p.is_file()]

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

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
            {"ok": ok, "total_jobs": total_jobs, "files": len(files), "layouts": layout_ids, "output_dir": str(args.output_dir)},
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
