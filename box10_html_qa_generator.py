#!/usr/bin/env python3
"""
从 box_10 数据 JSON 生成可交互 HTML（box10_template.html）与配套 QA JSON。

目录约定：
  - 输入：Box/box_10/outputs/data_json/*.json
  - 输出：Box/box_10/outputs/dataset/*.html、*.json

页面内嵌 echarts_tools.json（__ECHARTS_TOOLS_EMBED__），与模板中 window.hover / click /
zoom_data / brush_data / in_context_click / drag_node（后者固定返回不支持）/ getChartState 对齐。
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
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "box10_template.html"
PACKAGE_NAME = "zzz_box_10_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_10"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


# --- QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道 ---
QA_POOL: List[Dict[str, str]] = [{'id': 'box_10_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the tutoring model performance data? (A) Bar chart (B) Line '
              'chart (C) Box plot (D) Scatter plot. Answer with the option letter only.',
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
 {'id': 'box_10_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) score_gain (B) readiness_band (C) '
              'tutoring_model (D) subject_track. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['category']\n"
                   "if x_field == 'tutoring_model':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'score_gain':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'readiness_band':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes the 'tutoring_model' field as per the raw_field_roles mapping."},
 {'id': 'box_10_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what Median is shown in the tooltip for Model_Alpha in the underprepared '
              'series? Answer as displayed.',
  'solution_code': "vals = sorted(float(r.get('score_gain') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('tutoring_model')) == 'Model_Alpha' and str(r.get('readiness_band')) == "
                   "'underprepared')\n"
                   'n = len(vals)\n'
                   'median = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2 if n else 0.0\n'
                   'answer = round(median, 2)',
  'solution_note': 'The default boxplot tooltip identifies Model_Alpha and underprepared and displays their Median '
                   'to two decimal places.'},
 {'id': 'box_10_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum visible score_gain value in the chart? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
  'solution_note': 'Read the chart-wide visible maximum; this is an extremum question.'},
 {'id': 'box_10_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum score gain observed in the underprepared readiness band? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y']['underprepared']\nanswer = round(min_val, 4)",
  'solution_note': 'Extract the minimum value for the underprepared group from precomputed stats.'},
 {'id': 'box_10_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what Min is shown in the tooltip for Model_Beta in the underprepared '
              'series? Answer as displayed.',
  'solution_code': "vals = [float(r.get('score_gain') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('tutoring_model')) == 'Model_Beta' and str(r.get('readiness_band')) == "
                   "'underprepared']\n"
                   'answer = round(min(vals), 1) if vals else 0.0',
  'solution_note': 'The default boxplot tooltip identifies Model_Beta and underprepared and displays their Min to '
                   'one decimal place.'},
 {'id': 'box_10_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the interquartile range (IQR) of score gains for Model_Beta in the underprepared band? '
              'Compute as Q3 minus Q1 and round to 4 decimal places.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "vals = [float(r.get('score_gain') or 0) for r in rows if str(r.get('tutoring_model') or '') == "
                   "'Model_Beta' and str(r.get('readiness_band') or '') == 'underprepared']\n"
                   'def _iqr(vals):\n'
                   '    vals = sorted(vals)\n'
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _pct(0.75) - _pct(0.25)\n'
                   'answer = round(_iqr(vals) or 0.0, 4)',
  'solution_note': 'Uses the same linear-interpolation Q1 and Q3 definition as the rendered box plot.'},
 {'id': 'box_10_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what Max is shown in the tooltip for Model_Gamma in the underprepared '
              'series? Answer as displayed.',
  'solution_code': "vals = [float(r.get('score_gain') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('tutoring_model')) == 'Model_Gamma' and str(r.get('readiness_band')) == "
                   "'underprepared']\n"
                   'answer = round(max(vals), 1) if vals else 0.0',
  'solution_note': 'The default boxplot tooltip identifies Model_Gamma and underprepared and displays their Max to '
                   'one decimal place.'},
 {'id': 'box_10_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the difference in median score gain between Model_Delta and Model_Beta in the underprepared '
              'band? (Delta minus Beta) Answer as a decimal rounded to 4 places.',
  'solution_code': 'import statistics\n'
                   "rows = ds.get('_records', [])\n"
                   'def _median(model):\n'
                   "    vals = [float(r.get('score_gain') or 0) for r in rows if str(r.get('tutoring_model') or '') "
                   "== model and str(r.get('readiness_band') or '') == 'underprepared']\n"
                   '    return statistics.median(vals) if vals else 0.0\n'
                   "answer = round(_median('Model_Delta') - _median('Model_Beta'), 4)",
  'solution_note': 'Uses the standard median, including averaging the two middle values for even-sized groups.'},
 {'id': 'box_10_q10',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'In the default chart view, what is the largest score gain shown in a boxplot tooltip? Answer as '
              'displayed.',
  'solution_code': "values = [float(r.get('score_gain') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 1) if values else 0.0',
  'solution_note': 'Compare the visible Max values in the boxplot tooltips; no student record ID is required.'},
 {'id': 'box_10_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'When comparing readiness bands from underprepared to advanced, how does the group median score gain '
              'change? (A) Decreases monotonically (B) Increases monotonically (C) Peaks at proficient then drops '
              '(D) No consistent pattern. Answer with the option letter only.',
  'solution_code': "medians = ds.get('group_median_y') or {}\n"
                   "order = ['underprepared','developing','proficient','advanced']\n"
                   'if any(band not in medians for band in order):\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    values = [medians[band] for band in order]\n'
                   '    if all(values[i] <= values[i + 1] for i in range(3)):\n'
                   "        answer = 'B'\n"
                   '    elif all(values[i] >= values[i + 1] for i in range(3)):\n'
                   "        answer = 'A'\n"
                   '    elif values[2] > values[0] and values[2] > values[1] and values[2] > values[3]:\n'
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'D'",
  'solution_note': 'The proficient-peak branch requires proficient to be the strict global peak and advanced to be '
                   'lower.'},
 {'id': 'box_10_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Which readiness band has the largest interquartile range (IQR) of score gains? (A) underprepared (B) '
              'developing (C) proficient (D) advanced. Answer with the option letter only.',
  'solution_code': "iqrs = ds.get('group_iqr_y') or {}\n"
                   'leader = max(iqrs, key=lambda band:(iqrs[band], band), default=None)\n'
                   "answer = {'underprepared':'A','developing':'B','proficient':'C','advanced':'D'}.get(leader,'D')",
  'solution_note': 'Uses the exact interpolated group IQR rather than standard deviation as a proxy.'},
 {'id': 'box_10_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is Model_Beta uniquely highest by median score gain in every readiness band? (A) Yes (B) No, it is '
              'lower in at least one band (C) It ties for first in one or more bands and is not lower in any band '
              '(D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'import statistics\n'
                   "rows = ds.get('_records', [])\n"
                   "bands = ['underprepared','developing','proficient','advanced']\n"
                   "models = sorted({str(r.get('tutoring_model') or '') for r in rows if r.get('tutoring_model')})\n"
                   'leaders_by_band = []\n'
                   'for band in bands:\n'
                   "    medians = {model:statistics.median([float(r.get('score_gain') or 0) for r in rows if "
                   "str(r.get('tutoring_model') or '') == model and str(r.get('readiness_band') or '') == band]) for "
                   "model in models if any(str(r.get('tutoring_model') or '') == model and "
                   "str(r.get('readiness_band') or '') == band for r in rows)}\n"
                   '    if len(medians) != len(models):\n'
                   '        leaders_by_band = None\n'
                   '        break\n'
                   '    best = max(medians.values())\n'
                   '    leaders_by_band.append([model for model,value in medians.items() if abs(value - best) < '
                   '1e-12])\n'
                   'if leaders_by_band is None:\n'
                   "    answer = 'D'\n"
                   "elif all(leaders == ['Model_Beta'] for leaders in leaders_by_band):\n"
                   "    answer = 'A'\n"
                   "elif all('Model_Beta' in leaders for leaders in leaders_by_band):\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Replaces the undefined equity claim and narrative metadata with an explicit per-band '
                   'median-ranking rule.'},
 {'id': 'box_10_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does Model_Delta outperform Model_Beta in terms of lower quartile score gain for underprepared '
              'students? (A) Yes (B) No (C) They are equal (D) Data insufficient. Answer with the option letter '
              'only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _q1(model):\n'
                   "    vals = sorted(float(r.get('score_gain') or 0) for r in rows if str(r.get('tutoring_model') "
                   "or '') == model and str(r.get('readiness_band') or '') == 'underprepared')\n"
                   '    if not vals:\n'
                   '        return None\n'
                   '    k = (len(vals) - 1) * 0.25\n'
                   '    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '    return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   "delta, beta = _q1('Model_Delta'), _q1('Model_Beta')\n"
                   'if delta is None or beta is None:\n'
                   "    answer = 'D'\n"
                   'elif delta > beta:\n'
                   "    answer = 'A'\n"
                   'elif delta < beta:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Uses the displayed linear-interpolation lower quartile and handles equality and unavailable '
                   'data.'},
 {'id': 'box_10_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': "Does Model_Beta's unique overall median lead disappear when the view is restricted to underprepared "
              'students? (A) Yes (B) No (C) Model_Beta ties for first in the restricted view (D) Data unavailable. '
              'Answer with the option letter only.',
  'solution_code': 'import statistics\n'
                   "rows = ds.get('_records', [])\n"
                   "models = sorted({str(r.get('tutoring_model') or '') for r in rows if r.get('tutoring_model')})\n"
                   'def _median(model, band=None):\n'
                   "    vals = [float(r.get('score_gain') or 0) for r in rows if str(r.get('tutoring_model') or '') "
                   "== model and (band is None or str(r.get('readiness_band') or '') == band)]\n"
                   '    return statistics.median(vals) if vals else None\n'
                   'overall = {model:_median(model) for model in models}\n'
                   "under = {model:_median(model,'underprepared') for model in models}\n"
                   'if not overall or any(value is None for value in overall.values()) or any(value is None for '
                   'value in under.values()):\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    overall_best = max(overall.values())\n'
                   '    under_best = max(under.values())\n'
                   '    overall_leaders = [model for model,value in overall.items() if '
                   'abs(value-overall_best)<1e-12]\n'
                   '    under_leaders = [model for model,value in under.items() if abs(value-under_best)<1e-12]\n'
                   "    if overall_leaders != ['Model_Beta']:\n"
                   "        answer = 'D'\n"
                   "    elif 'Model_Beta' not in under_leaders:\n"
                   "        answer = 'A'\n"
                   '    elif len(under_leaders) > 1:\n'
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'Directly tests the stated overall-versus-underprepared ranking change; no story metadata is '
                   'read.'},
 {'id': 'box_10_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which listed model has the highest minimum score_gain across all records? This question defines '
              'dependable progress as the highest worst-case observed score gain. If tied, choose the alphabetically '
              'earliest model name. (A) Model_Beta (B) Model_Delta (C) Model_Gamma (D) Model_Alpha. Answer with the '
              'option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "choices = ['Model_Beta','Model_Delta','Model_Gamma','Model_Alpha']\n"
                   "minimums = {model:min((float(r.get('score_gain') or 0) for r in rows if "
                   "str(r.get('tutoring_model') or '') == model), default=None) for model in choices}\n"
                   'leader = sorted((model for model in choices if minimums[model] is not None), key=lambda '
                   'model:(-minimums[model], model))[0] if any(value is not None for value in minimums.values()) '
                   'else None\n'
                   'answer = '
                   "{'Model_Beta':'A','Model_Delta':'B','Model_Gamma':'C','Model_Alpha':'D'}.get(leader,'D')",
  'solution_note': 'Defines dependable progress with a visible worst-case score criterion and computes it directly '
                   'from records.'},
 {'id': 'box_10_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the smallest score gain shown in a boxplot tooltip? Answer as '
              'displayed.',
  'solution_code': "values = [float(r.get('score_gain') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(min(values), 1) if values else 0.0',
  'solution_note': 'Compare the visible Min values in the boxplot tooltips; no regression flag or student record ID '
                   'is required.'},
 {'id': 'box_10_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the difference in lower quartile score gain between Model_Delta and Model_Beta for '
              'underprepared students? (Delta Q1 minus Beta Q1) Answer as a decimal rounded to 4 places.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _q1(model):\n'
                   "    vals = sorted(float(r.get('score_gain') or 0) for r in rows if str(r.get('tutoring_model') "
                   "or '') == model and str(r.get('readiness_band') or '') == 'underprepared')\n"
                   '    if not vals:\n'
                   '        return 0.0\n'
                   '    k = (len(vals) - 1) * 0.25\n'
                   '    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '    return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   "answer = round(_q1('Model_Delta') - _q1('Model_Beta'), 4)",
  'solution_note': 'Calculates the named underprepared Q1 difference using the template interpolation rule.'},
 {'id': 'box_10_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is Model_Beta uniquely highest by lower-quartile score gain in every readiness band? (A) Yes (B) No, '
              'it is lower in at least one band (C) It ties for first in one or more bands and is not lower in any '
              'band (D) Data unavailable. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "bands = ['underprepared','developing','proficient','advanced']\n"
                   "models = sorted({str(r.get('tutoring_model') or '') for r in rows if r.get('tutoring_model')})\n"
                   'def _q1(model, band):\n'
                   "    vals = sorted(float(r.get('score_gain') or 0) for r in rows if str(r.get('tutoring_model') "
                   "or '') == model and str(r.get('readiness_band') or '') == band)\n"
                   '    if not vals:\n'
                   '        return None\n'
                   '    k = (len(vals)-1)*0.25\n'
                   '    lo, hi = int(k), min(int(k)+1,len(vals)-1)\n'
                   '    return vals[lo]+(k-lo)*(vals[hi]-vals[lo])\n'
                   'leaders_by_band=[]\n'
                   'for band in bands:\n'
                   '    q1s={model:_q1(model,band) for model in models}\n'
                   '    if any(value is None for value in q1s.values()):\n'
                   '        leaders_by_band=None\n'
                   '        break\n'
                   '    best=max(q1s.values())\n'
                   '    leaders_by_band.append([model for model,value in q1s.items() if abs(value-best)<1e-12])\n'
                   'if leaders_by_band is None:\n'
                   "    answer='D'\n"
                   "elif all(leaders == ['Model_Beta'] for leaders in leaders_by_band):\n"
                   "    answer='A'\n"
                   "elif all('Model_Beta' in leaders for leaders in leaders_by_band):\n"
                   "    answer='C'\n"
                   'else:\n'
                   "    answer='B'",
  'solution_note': 'Replaces hidden narrative metadata with an explicit all-band lower-quartile comparison.'},
 {'id': 'box_10_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When filtering to only underprepared students, does Model_Beta still have the highest median score '
              'gain among all models? (A) Yes (B) No (C) It ties for first (D) Data unavailable. Answer with the '
              'option letter only.',
  'solution_code': 'import statistics\n'
                   "rows = ds.get('_records', [])\n"
                   "models = sorted({str(r.get('tutoring_model') or '') for r in rows if r.get('tutoring_model')})\n"
                   'medians = {}\n'
                   'for model in models:\n'
                   "    vals = [float(r.get('score_gain') or 0) for r in rows if str(r.get('tutoring_model') or '') "
                   "== model and str(r.get('readiness_band') or '') == 'underprepared']\n"
                   '    if not vals:\n'
                   '        medians = None\n'
                   '        break\n'
                   '    medians[model] = statistics.median(vals)\n'
                   'if not medians:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    best = max(medians.values())\n'
                   '    leaders = [model for model,value in medians.items() if abs(value-best)<1e-12]\n'
                   "    answer = 'A' if leaders == ['Model_Beta'] else ('C' if 'Model_Beta' in leaders else 'B')",
  'solution_note': 'Uses the standard median and returns the explicit tie option when Model_Beta shares the highest '
                   'underprepared median.'}]


SERIES_NAMES: list = []
HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "readiness": ["all", "underprepared", "developing", "proficient", "advanced"],
    "metric": ["score_gain", "regression_flag"],
}


READINESS_ORDER: Tuple[str, ...] = ("underprepared", "developing", "proficient", "advanced")


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _sorted_models_box10(records: List[Dict[str, Any]], data: Dict[str, Any]) -> List[str]:
    cat_f = str((data.get("field_roles") or {}).get("category") or "tutoring_model")
    return sorted({str(r.get(cat_f)) for r in records if r.get(cat_f) is not None})


def _value_from_record_box10(r: Dict[str, Any], metric: str) -> Optional[float]:
    if metric == "regression_flag":
        v = r.get("regression_flag")
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        try:
            return 1.0 if float(v) else 0.0
        except (TypeError, ValueError):
            return None
    try:
        fv = float(r.get(metric))
    except (TypeError, ValueError):
        return None
    if fv != fv:
        return None
    return fv


def _extract_aggregate_series_ordered(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    value_key: str,
) -> List[str]:
    fr = data.get("field_roles") or {}
    cat_f = str(fr.get("category") or "tutoring_model")
    ser_f = str(fr.get("series") or "readiness_band")
    ser_set: set = set()
    for r in records:
        v = _value_from_record_box10(r, value_key)
        if v is None:
            continue
        c = r.get(cat_f)
        s = r.get(ser_f)
        if c is None or s is None:
            continue
        ser_set.add(str(s))
    return [b for b in READINESS_ORDER if b in ser_set]


def _series_names_from_records(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    readiness_mode: str,
    metric_mode: str,
    drill_model: Optional[str],
) -> List[str]:
    """Mirror box10_template legend keys (always fixed 4 readiness series)."""
    return list(READINESS_ORDER)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend key count unchanged; false = hidden."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> dict:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: dict = {}
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    active: Dict[str, str] = {}
    if CONTROL_OPTIONS:
        active = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
        cfg["active_controls"] = active
    readiness_m = active.get("readiness", "all")
    metric_m = active.get("metric", "score_gain")
    cfg["metric_field"] = metric_m
    models = _sorted_models_box10(records, data)
    drill: Optional[str] = None
    if models and rng.random() < 0.45:
        drill = str(rng.choice(models))
    cfg["drill_model"] = drill
    series_names = _series_names_from_records(records, data, readiness_m, metric_m, drill)
    # 与 box10_template 一致：单 band 筛选时 legend 仅该 band 为 true；all 时按 SKILL 随机隐藏 1~5 个系列
    if readiness_m != "all":
        cfg["legend_selected"] = {nm: (nm == readiness_m) for nm in series_names}
    else:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)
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
        out = out.replace('<p class="page-tagline">__TAGLINE__</p>', "")
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _pct(vals: List[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    if n == 1:
        return float(s[0])
    k = (n - 1) * (p / 100.0)
    fi = int(k)
    c = min(fi + 1, n - 1)
    return float(s[fi] + (k - fi) * (s[c] - s[fi]))


def _median_local(vals: List[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _std_local(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = sum(vals) / len(vals)
    return math.sqrt(sum((x - m) ** 2 for x in vals) / (len(vals) - 1))


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds（readiness_band 为聚合分组；按模型× band 派生统计）。"""
    fr = data.get("field_roles") or {}
    cat_f = str(fr.get("category") or "tutoring_model")
    val_f = str(fr.get("value") or "score_gain")
    ser_f = str(fr.get("series") or "readiness_band")

    all_y: List[float] = []
    group_vals: Dict[str, List[float]] = {}
    for r in records:
        try:
            y = float(r.get(val_f) or 0)
        except (TypeError, ValueError):
            y = 0.0
        all_y.append(y)
        g = str(r.get(ser_f, ""))
        if g:
            group_vals.setdefault(g, []).append(y)

    reg_count = sum(1 for r in records if r.get("regression_flag") is True)

    models = sorted({str(r.get(cat_f)) for r in records if r.get(cat_f)})
    bands = ["underprepared", "developing", "proficient", "advanced"]

    model_medians: Dict[str, Dict[str, float]] = {}
    model_band_q1: Dict[str, Dict[str, float]] = {}
    model_band_q3: Dict[str, Dict[str, float]] = {}
    model_band_min: Dict[str, Dict[str, float]] = {}
    model_q1: Dict[str, float] = {}
    model_band_regression_rate: Dict[str, Dict[str, int]] = {}

    for m in models:
        mv = []
        for r in records:
            if str(r.get(cat_f)) != m:
                continue
            try:
                mv.append(float(r[val_f]))
            except (TypeError, ValueError):
                pass
        model_medians[m] = {"aggregate": _median_local(mv) if mv else 0.0}
        for b in bands:
            bv = [
                float(r[val_f])
                for r in records
                if str(r.get(cat_f)) == m and str(r.get(ser_f)) == b and r.get(val_f) is not None
            ]
            model_medians[m][b] = _median_local(bv) if bv else 0.0
        model_q1[m] = _pct(mv, 25) if mv else 0.0
        model_band_q1[m] = {}
        model_band_q3[m] = {}
        model_band_min[m] = {}
        model_band_regression_rate[m] = {}
        for b in bands:
            bv = [
                float(r[val_f])
                for r in records
                if str(r.get(cat_f)) == m and str(r.get(ser_f)) == b and r.get(val_f) is not None
            ]
            model_band_q1[m][b] = _pct(bv, 25) if bv else 0.0
            model_band_q3[m][b] = _pct(bv, 75) if bv else 0.0
            model_band_min[m][b] = min(bv) if bv else 0.0
            rc = sum(
                1
                for r in records
                if str(r.get(cat_f)) == m and str(r.get(ser_f)) == b and r.get("regression_flag") is True
            )
            model_band_regression_rate[m][b] = rc

    model_band_q1["ALL"] = {}
    model_band_q3["ALL"] = {}
    for b in bands:
        bv = [
            float(r[val_f])
            for r in records
            if str(r.get(ser_f)) == b and r.get(val_f) is not None
        ]
        model_band_q1["ALL"][b] = _pct(bv, 25) if bv else 0.0
        model_band_q3["ALL"][b] = _pct(bv, 75) if bv else 0.0

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    total_n = len(records)
    group_share = {g: (round(len(v) / total_n, 6) if total_n else 0.0) for g, v in group_vals.items()}
    group_iqr_y = {g: round(_pct(v, 75) - _pct(v, 25), 6) for g, v in group_vals.items()}

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_f, "y_field": val_f},
        "raw_field_roles": fr,
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": sum(all_y) / len(all_y) if all_y else 0,
            "median": _median_local(all_y) if all_y else 0,
        },
        "group_mean_y": group_mean,
        "group_counts": {g: len(v) for g, v in group_vals.items()},
        "group_median_y": {g: _median_local(v) for g, v in group_vals.items()},
        "group_min_y": {g: min(v) for g, v in group_vals.items()},
        "group_max_y": {g: max(v) for g, v in group_vals.items()},
        "group_std_y": {g: _std_local(v) for g, v in group_vals.items()},
        "group_iqr_y": group_iqr_y,
        "group_rank_by_mean_y_asc": rank_asc,
        "stage_counts": {g: len(v) for g, v in group_vals.items()},
        "group_share": group_share,
        "flag_counts": {"regression_flag": reg_count},
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "model_medians": model_medians,
        "model_band_q1": model_band_q1,
        "model_band_q3": model_band_q3,
        "model_band_min": model_band_min,
        "model_q1": model_q1,
        "model_band_regression_rate": model_band_regression_rate,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "_median": _median_local, "_pct": _pct}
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
    ap = argparse.ArgumentParser(description="Generate box_10 HTML + QA JSON (box10_template.html)")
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
