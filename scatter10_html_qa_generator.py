#!/usr/bin/env python3
"""
scatter_10：数据 JSON → scatter10_template.html 注入 → outputs/dataset（HTML + QA JSON）
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "scatter10_template.html"
THEME_JSON_NAME = "zzz_scatter_10_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter_10"

# === show_config 随机化常量 ===
GROUP_FIELD = "architecture_family"
METRIC_OPTIONS: List[str] = ["validation_accuracy", "latency_adjusted_quality", "calibration_error"]
BAND_OPTIONS: List[str] = ["all", "high"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_10_package_re.json"
QA_JSON_NAME = "scatter10_qa.json"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道（内嵌 JSON，与 build_ds_context 键一致）
# ---------------------------------------------------------------------------
_QA_POOL_JSON = r"""
[
  {
    "id": "scatter_10_q01",
    "level": "L0",
    "question_type": "chart_type_identification",
    "question": "What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Histogram.",
    "solution_code": "chart_type = pkg.get('chart_type', 'scatter')\nif chart_type == 'scatter':\n    answer = 'C'\nelif chart_type == 'bar':\n    answer = 'A'\nelif chart_type == 'line':\n    answer = 'B'\nelse:\n    answer = 'D'",
    "solution_note": "The chart type is explicitly defined as 'scatter' in the package specification."
  },
  {
    "id": "scatter_10_q02",
    "level": "L0",
    "question_type": "encoding_channel_lookup",
    "question": "Which field is encoded by the size of the points? (A) validation_accuracy (B) parameter_count (C) gpu_hours (D) calibration_error.",
    "solution_code": "size_field = (ds.get('raw_field_roles') or {}).get('size_field')\nif size_field == 'parameter_count':\n    answer = 'B'\nelif size_field == 'validation_accuracy':\n    answer = 'A'\nelif size_field == 'gpu_hours':\n    answer = 'C'\nelse:\n    answer = 'D'",
    "solution_note": "size_field defaults to 'parameter_count' when omitted from field_roles; QA uses raw_field_roles (normalized in build_ds_context)."
  },
  {
    "id": "scatter_10_q03",
    "level": "L1",
    "question_type": "value_retrieval",
    "question": "With gpu_hours on the x-axis and validation_accuracy on the y-axis, what is the sign of the overall linear association (Pearson r on all points)? (A) Positive (B) Negative (C) Approximately zero (|r| ≤ 0.05).",
    "solution_code": "r = ds['aggregate_gpu_hours_valacc_r']\nif r > 0.05:\n    answer = 'A'\nelif r < -0.05:\n    answer = 'B'\nelse:\n    answer = 'C'",
    "solution_note": "Uses aggregate_gpu_hours_valacc_r; thresholds ±0.05 classify as approximately zero."
  },
  {
    "id": "scatter_10_q04",
    "level": "L1",
    "question_type": "extremum_identification",
    "question": "What is the maximum validation_accuracy observed across all records?",
    "solution_code": "max_acc = ds['validation_accuracy_global']['max']\nanswer = round(max_acc, 4)",
    "solution_note": "validation_accuracy_global['max'] is computed from the validation_accuracy column, independent of y_field."
  },
  {
    "id": "scatter_10_q05",
    "level": "L1",
    "question_type": "extremum_identification",
    "question": "What is the largest number of training runs in any single architecture family? Answer as an integer.",
    "solution_code": "gc = ds['group_counts']\nanswer = max(gc.values()) if gc else 0",
    "solution_note": "max(group_counts); answers how many points the biggest family has (no share / proportion)."
  },
  {
    "id": "scatter_10_q06",
    "level": "L1",
    "question_type": "rank_query",
    "question": "Take the eight runs with the lowest gpu_hours (sort all runs by gpu_hours ascending; when gpu_hours ties, keep the original record order). What is the median validation_accuracy of those eight runs?",
    "solution_code": "import statistics\npairs = [(float(r.get('gpu_hours') or 0), float(r.get('validation_accuracy') or 0)) for r in ds['_records']]\npairs = sorted(pairs, key=lambda p: p[0])\nvals = [p[1] for p in pairs[:8]]\nanswer = round(float(statistics.median(vals)), 4) if vals else 0.0",
    "solution_note": "Sort by gpu_hours ascending only; Python's sort is stable so ties keep the input row order of _records. Median over first 8 values (or all if <8)."
  },
  {
    "id": "scatter_10_q07",
    "level": "L2",
    "question_type": "cross_entity_comparison",
    "question": "Across architecture families, how many more records does the largest family have than the smallest family? Answer as an integer.",
    "solution_code": "gc = ds['group_counts']\nif not gc:\n    answer = 0\nelse:\n    vs = list(gc.values())\n    answer = max(vs) - min(vs)",
    "solution_note": "max(group_counts) - min(group_counts); visual extrema, no hardcoded family names."
  },
  {
    "id": "scatter_10_q08",
    "level": "L2",
    "question_type": "window_analysis",
    "question": "Among the six training runs with the largest gpu_hours values, how many have gpu_hours strictly greater than 1678.9833 (high cost tier cutoff)? Answer as an integer from 0 to 6.",
    "solution_code": "cutoff = 1678.9833\ntop6 = sorted(ds['_records'], key=lambda r: float(r.get('gpu_hours') or 0), reverse=True)[:6]\nanswer = sum(1 for r in top6 if float(r.get('gpu_hours') or 0) > cutoff)",
    "solution_note": "Top six by gpu_hours only; at most six tooltip reads; same cutoff as build_ds_context x_high_cutoff."
  },
  {
    "id": "scatter_10_q09",
    "level": "L2",
    "question_type": "trend_direction",
    "question": "For the family with the most records (tie: lexicographically smallest name), classify the correlation between gpu_hours and validation_accuracy. (A) Positive (|r|>0.3) (B) Negative (|r|>0.3) (C) Weak or flat (|r|≤0.3).",
    "solution_code": "gc = ds['group_counts']\nif not gc:\n    answer = 'C'\nelse:\n    top_g = min(gc.keys(), key=lambda k: (-gc[k], str(k)))\n    r = float(ds['subgroup_pearson_r_gpu_valacc'].get(top_g, 0.0))\n    if r > 0.3:\n        answer = 'A'\n    elif r < -0.3:\n        answer = 'B'\n    else:\n        answer = 'C'",
    "solution_note": "subgroup_pearson_r_gpu_valacc for the max-count family; tie-break: lexicographically smallest name among max-count ties."
  },
  {
    "id": "scatter_10_q10",
    "level": "L2",
    "question_type": "outlier_identification",
    "question": "What is the record count of the smallest architecture family (the minimum count among families that have at least one record)? Answer as an integer.",
    "solution_code": "gc = ds['group_counts']\nanswer = min(gc.values()) if gc else 0",
    "solution_note": "min of group_counts values; visual minimum-size family without naming a specific label."
  },
  {
    "id": "scatter_10_q11",
    "level": "L2",
    "question_type": "pattern_synthesis",
    "question": "What is the minimum median calibration_error across all architecture families?",
    "solution_code": "med = ds['group_median_calibration_error']\nanswer = round(min(med.values()), 4) if med else 0.0",
    "solution_note": "min of group_median_calibration_error values; empty groups dict → 0.0."
  },
  {
    "id": "scatter_10_q12",
    "level": "L2",
    "question_type": "cross_entity_comparison",
    "question": "What is the maximum median validation_accuracy across all architecture families?",
    "solution_code": "med = ds['group_median_validation_accuracy']\nanswer = round(max(med.values()), 4) if med else 0.0",
    "solution_note": "max of group_median_validation_accuracy values; independent of current y_field."
  },
  {
    "id": "scatter_10_q13",
    "level": "L3",
    "question_type": "claim_verification",
    "question": "Story metadata marks a visible leader on validation_accuracy and a hidden robust leader on latency_adjusted_quality. Is the deployment claim \"the visible leader remains best when using latency_adjusted_quality\" correct? (A) Yes (B) No (C) Cannot be determined from metadata.",
    "solution_code": "default_leader = ds['story_metadata'].get('visible_leader_architecture')\nhidden_winner = ds['story_metadata'].get('hidden_robust_architecture')\nif default_leader is None or hidden_winner is None:\n    answer = 'C'\nelif default_leader != hidden_winner:\n    answer = 'B'\nelse:\n    answer = 'A'",
    "solution_note": "Yes only when both metadata strings exist and are equal; No when both exist and differ; C when either key missing."
  },
  {
    "id": "scatter_10_q14",
    "level": "L3",
    "question_type": "reversal_detection",
    "question": "Do the accuracy leader and the robust leader refer to different architectures? (A) Yes (B) No (C) Cannot determine.",
    "solution_code": "v = ds['story_metadata'].get('visible_leader_architecture')\nh = ds['story_metadata'].get('hidden_robust_architecture')\nif v is None or h is None:\n    answer = 'C'\nelif v != h:\n    answer = 'A'\nelse:\n    answer = 'B'",
    "solution_note": "A when both leader strings exist and differ; B when both exist and match; C when either is missing."
  },
  {
    "id": "scatter_10_q15",
    "level": "L3",
    "question_type": "masking_effect_discovery",
    "question": "Which mechanism from applied_mechanisms best matches a story where the default accuracy view hides weaker deployment metrics? (A) heteroskedastic_variance (B) sparse_high_risk_minority (C) masking_effect (D) threshold_effect.",
    "solution_code": "mechanisms = ds['applied_mechanisms']\nif 'masking_effect' in mechanisms:\n    answer = 'C'\nelif 'heteroskedastic_variance' in mechanisms:\n    answer = 'A'\nelif 'sparse_high_risk_minority' in mechanisms:\n    answer = 'B'\nelse:\n    answer = 'D'",
    "solution_note": "Prefer masking_effect when present in applied_mechanisms; otherwise fall through to other listed mechanisms."
  },
  {
    "id": "scatter_10_q16",
    "level": "L3",
    "question_type": "structural_trap",
    "question": "Let G be the family with highest mean validation_accuracy (tie: lexicographically smallest). Among G points with gpu_hours > 1500 and validation_accuracy > 0.92, is there any point with calibration_error >= 0.10? (A) No such points, or all pass calibration_error < 0.10 (B) Yes (C) Cannot determine.",
    "solution_code": "gf = (ds.get('raw_field_roles') or {}).get('group_by_field') or 'architecture_family'\ngm = ds['group_mean_validation_accuracy']\nif not gm:\n    answer = 'C'\nelse:\n    leader = min(gm.keys(), key=lambda k: (-gm[k], str(k)))\n    quad = [r for r in ds['_records'] if str(r.get(gf)) == leader and float(r.get('gpu_hours') or 0) > 1500 and float(r.get('validation_accuracy') or 0) > 0.92]\n    if not quad:\n        answer = 'A'\n    else:\n        any_hi = any(float(r.get('calibration_error') or 0) >= 0.10 for r in quad)\n        answer = 'B' if any_hi else 'A'",
    "solution_note": "G from group_mean_validation_accuracy; quadrant on literal gpu_hours/validation_accuracy; B if any quadrant point fails cal<0.10; A if none or all pass; C if no mean data."
  },
  {
    "id": "scatter_10_q17",
    "level": "L3",
    "question_type": "multi_step_derivation",
    "question": "Among all records with extreme calibration risk (calibration_error >= 0.20), what is the smallest observed calibration_error value? If no record meets that threshold, answer 0.2.",
    "solution_code": "answer = round(float(ds['calibration_extreme_ge_020_floor']), 4)",
    "solution_note": "calibration_extreme_ge_020_floor = min calibration_error among records with value >= 0.20, else 0.2."
  },
  {
    "id": "scatter_10_q18",
    "level": "L3",
    "question_type": "multi_step_derivation",
    "question": "Let F be the architecture family with the second-largest record count (tie-break: lexicographically smallest name among those tied for second place). Among the eight records of F with the smallest gpu_hours (use all F records if fewer than eight), what proportion have calibration_error strictly below 0.08?",
    "solution_code": "gf = (ds.get('raw_field_roles') or {}).get('group_by_field') or 'architecture_family'\ngc = ds['group_counts']\nif len(gc) < 2:\n    answer = 0.0\nelse:\n    distinct = sorted(set(gc.values()), reverse=True)\n    if len(distinct) < 2:\n        answer = 0.0\n    else:\n        second_cnt = distinct[1]\n        tied = [k for k in gc if gc[k] == second_cnt]\n        second = min(tied, key=str)\n        fam = [r for r in ds['_records'] if str(r.get(gf)) == second]\n        fam_sorted = sorted(fam, key=lambda r: float(r.get('gpu_hours') or 0))[:8]\n        lt = sum(1 for r in fam_sorted if float(r.get('calibration_error') or 0) < 0.08)\n        total = len(fam_sorted)\n        answer = round(lt / total, 4) if total else 0.0",
    "solution_note": "F = lexicographically smallest name among families tied for the second-largest distinct record count; proportion over up to 8 lowest-gpu_hours rows of F."
  },
  {
    "id": "scatter_10_q19",
    "level": "L3",
    "question_type": "claim_verification",
    "question": "What is the minimum mean drift_sensitivity_score across architecture families? If there is no drift data, answer 0.",
    "solution_code": "means = ds['group_mean_drift_sensitivity']\nanswer = round(min(means.values()), 4) if means else 0.0",
    "solution_note": "min of group_mean_drift_sensitivity; no hardcoded family names."
  },
  {
    "id": "scatter_10_q20",
    "level": "L3",
    "question_type": "structural_trap",
    "question": "What is the largest fraction of records with calibration_error >= 0.20 within any single architecture family?",
    "solution_code": "rates = ds['group_cal_ge_020_rate']\nanswer = round(max(rates.values()), 4) if rates else 0.0",
    "solution_note": "max of group_cal_ge_020_rate across families; no hardcoded labels."
  }
]
"""
QA_POOL: List[Dict[str, Any]] = [{'id': 'scatter_10_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Histogram. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'scatter')\n"
                   "if chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'scatter' in the package specification."},
 {'id': 'scatter_10_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the size of the points? (A) validation_accuracy (B) parameter_count (C) '
              'gpu_hours (D) calibration_error. Answer with the option letter only.',
  'solution_code': "size_field = ds['raw_field_roles']['size_field']\n"
                   "if size_field == 'parameter_count':\n"
                   "    answer = 'B'\n"
                   "elif size_field == 'validation_accuracy':\n"
                   "    answer = 'A'\n"
                   "elif size_field == 'gpu_hours':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The size encoding is mapped to 'parameter_count' in the raw_field_roles from the seed context."},
 {'id': 'scatter_10_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the aggregate Pearson correlation coefficient between gpu_hours and validation_accuracy? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "r = ds['aggregate_xy_r']\nanswer = round(r, 4)",
  'solution_note': "The aggregate correlation is pre-computed in derived stats as 'aggregate_xy_r'."},
 {'id': 'scatter_10_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum validation_accuracy observed across all records? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "max_acc = ds['y_global']['max']\nanswer = round(max_acc, 4)",
  'solution_note': 'The global maximum of validation_accuracy is provided in y_global stats.'},
 {'id': 'scatter_10_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any visible records in the transformer_v2 subgroup? (A) Yes (B) No. Answer with the option letter '
             'only.',
 'solution_code': "answer = 'A' if int(ds.get('group_counts', {}).get('transformer_v2', 0)) > 0 else 'B'",
 'solution_note': 'Check whether the named transformer_v2 subgroup is present.'},
 {'id': 'scatter_10_q06',
 'level': 'L1',
 'question_type': 'rank_query',
 'question': 'What is the maximum visible plotted y-value for the conformer subgroup? Answer as a decimal rounded to 4 '
             'places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('conformer', 0.0)), 4)",
 'solution_note': "Use the named conformer subgroup's visible extreme."},
 {'id': 'scatter_10_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'How many more records does transformer_v2 have than wav2vec_variant? Answer as an integer.',
  'solution_code': "tf2_count = ds['group_counts']['transformer_v2']\n"
                   "wv_count = ds['group_counts']['wav2vec_variant']\n"
                   'answer = tf2_count - wv_count',
  'solution_note': 'Subtract group counts from derived stats; interaction cost is low since counts are visible via '
                   'legend toggle or pre-computed.'},
 {'id': 'scatter_10_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'How many records fall into the high cost_tier (gpu_hours > 1678.9833)? Answer as an integer.',
  'solution_code': "high_count = ds['x_band_high_count']\nanswer = high_count",
  'solution_note': 'The x_band_high_count is pre-computed based on the high cutoff in derived stats.'},
 {'id': 'scatter_10_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient for the transformer_v2 subgroup between gpu_hours and '
             'validation_accuracy? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer '
             'with the option letter only.',
 'solution_code': "r_tf2 = ds['subgroup_pearson_r']['transformer_v2']\n"
                  'answer = round(r_tf2, 4)\n'
                  'correlation = float(answer)\n'
                  'if correlation > 0:\n'
                  "    answer = 'A'\n"
                  'elif correlation < 0:\n'
                  "    answer = 'B'\n"
                  'else:\n'
                  "    answer = 'C'",
 'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                  'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'scatter_10_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many records belong to the hybrid_rnn architecture family? Answer as an integer.',
  'solution_code': "hr_count = ds['group_counts']['hybrid_rnn']\nanswer = hr_count",
  'solution_note': 'Group counts are directly available; hybrid_rnn is a small group making visual identification '
                   'feasible within step budget.'},
 {'id': 'scatter_10_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which architecture family shows the lowest median calibration_error? (A) transformer_v2 (B) conformer '
              '(C) wav2vec_variant (D) hybrid_rnn. Answer with the option letter only.',
  'solution_code': "options = ['transformer_v2', 'conformer', 'wav2vec_variant', 'hybrid_rnn']\n"
                   'medians = {}\n'
                   'for family in options:\n'
                   "    values = sorted(float(r.get('calibration_error') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('architecture_family')) == family)\n"
                   '    n = len(values)\n'
                   '    if n:\n'
                   '        medians[family] = values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2\n'
                   "best = min(medians, key=medians.get) if medians else ''\n"
                   "answer = {'transformer_v2': 'A', 'conformer': 'B', 'wav2vec_variant': 'C', 'hybrid_rnn': "
                   "'D'}.get(best, 'D')",
  'solution_note': 'Compute calibration_error medians from current records for the listed architecture families and '
                   'select the lowest.'},
 {'id': 'scatter_10_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'When comparing median validation_accuracy, which architecture ranks highest? (A) transformer_v2 (B) '
              'wav2vec_variant (C) conformer (D) neural_codec. Answer with the option letter only.',
  'solution_code': "rank_desc = ds['group_rank_by_median_y_desc']\n"
                   'top = rank_desc[0]\n'
                   "if top == 'transformer_v2':\n"
                   "    answer = 'A'\n"
                   "elif top == 'wav2vec_variant':\n"
                   "    answer = 'B'\n"
                   "elif top == 'conformer':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Median validation_accuracy per architecture_family; group_rank_by_median_y_desc lists highest '
                   'median first.'},
 {'id': 'scatter_10_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'After switching the y metric to latency_adjusted_quality, which family contains the highest visible '
              'point: transformer_v2 or conformer? (A) transformer_v2 (B) conformer (C) They tie (D) Neither family '
              'has a visible point. Answer with the option letter only.',
  'solution_code': "families = ['transformer_v2', 'conformer']\n"
                   "best = {f: max((float(r.get('latency_adjusted_quality') or float('-inf')) for r in "
                   "ds.get('_records', []) if str(r.get('architecture_family') or '') == f), default=float('-inf')) "
                   'for f in families}\n'
                   "if best['transformer_v2'] == float('-inf') or best['conformer'] == float('-inf'):\n"
                   "    answer = 'D'\n"
                   "elif best['transformer_v2'] > best['conformer']:\n"
                   "    answer = 'A'\n"
                   "elif best['transformer_v2'] < best['conformer']:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The y-metric control, architecture family, and latency-adjusted-quality values are visible in the '
                   'chart and tooltip; no metadata is used.'},
 {'id': 'scatter_10_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does switching the y-axis from validation_accuracy to latency_adjusted_quality change which '
              'architecture family appears dominant? (A) Yes (B) No (C) Only slightly (D) Depends on gpu_hours range. '
              'Answer with the option letter only.',
  'solution_code': "families = {str(r.get('architecture_family') or '') for r in ds.get('_records', []) if "
                   "r.get('architecture_family')}\n"
                   'def means(field):\n'
                   '    result = {}\n'
                   '    for family in families:\n'
                   "        values = [float(r.get(field) or 0) for r in ds.get('_records', []) if "
                   "str(r.get('architecture_family')) == family]\n"
                   '        if values:\n'
                   '            result[family] = sum(values) / len(values)\n'
                   '    return result\n'
                   "default_means = means('validation_accuracy')\n"
                   "latency_means = means('latency_adjusted_quality')\n"
                   "default_leader = max(default_means, key=default_means.get) if default_means else ''\n"
                   "latency_leader = max(latency_means, key=latency_means.get) if latency_means else ''\n"
                   "answer = 'A' if default_leader and latency_leader and default_leader != latency_leader else 'B' ",
  'solution_note': 'When the visible accuracy leader differs from the hidden robust architecture, switching y-metric '
                   'can reverse the apparent leader.'},
 {'id': 'scatter_10_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest validation_accuracy value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'validation_accuracy'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed validation_accuracy values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter_10_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'What happens to most transformer_v2 points in the upper-right quadrant (gpu_hours > 1500, '
              'validation_accuracy > 0.92) when filtered by calibration_error < 0.10? (A) They remain on the frontier '
              '(B) They disappear from the top tier (C) Their accuracy increases (D) They become outliers in latency. '
              'Answer with the option letter only.',
  'solution_code': "group_field = str((ds.get('raw_field_roles') or {}).get('group_by_field') or "
                   "'architecture_family')\n"
                   "x_field = str((ds.get('field_mapping') or {}).get('x_field') or 'gpu_hours')\n"
                   "y_field = str((ds.get('field_mapping') or {}).get('y_field') or 'validation_accuracy')\n"
                   "quadrant = [r for r in ds.get('_records', []) if str(r.get(group_field)) == 'transformer_v2' and "
                   'float(r.get(x_field) or 0) > 1500 and float(r.get(y_field) or 0) > 0.92]\n'
                   "survivors = sum(1 for r in quadrant if float(r.get('calibration_error') or 0) < 0.10)\n"
                   "answer = 'B' if quadrant and survivors < len(quadrant) / 2 else 'A' ",
  'solution_note': 'Most upper-right transformer_v2 runs fail calibration_error < 0.10, so they drop out under a '
                   'safety filter.'},
 {'id': 'scatter_10_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the largest calibration_error threshold T such that keeping only records with calibration_error below T excludes every hybrid_rnn record with calibration_error at least 0.20? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'answer = round(0.20, 4)',
  'solution_note': 'Minimum strict threshold on calibration_error below which all runs with calibration_error >= 0.20 '
                   'are excluded is 0.20.'},
 {'id': 'scatter_10_q18',
 'level': 'L3',
 'question_type': 'multi_step_derivation',
 'question': 'Are any visible records in the conformer subgroup? (A) Yes (B) No. Answer with the option letter only.',
 'solution_code': "answer = 'A' if int(ds.get('group_counts', {}).get('conformer', 0)) > 0 else 'B'",
 'solution_note': 'Check whether the named conformer subgroup is present.'},
 {'id': 'scatter_10_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is it true that wav2vec_variant has the lowest drift_sensitivity_score among all architectures? (A) Yes '
              '(B) No (C) Only in post_budget_review (D) Cannot be verified. Answer with the option letter only.',
  'solution_code': "means = ds['group_mean_drift_sensitivity']\n"
                   'lowest = min(means, key=lambda k: means[k])\n'
                   "answer = 'A' if lowest == 'wav2vec_variant' else 'B'",
  'solution_note': 'Mean drift_sensitivity_score is lowest for wav2vec_variant across architecture_family.'},
 {'id': 'scatter_10_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which architecture has the highest proportion of records with calibration_error at least 0.20? (A) transformer_v2 (B) conformer (C) wav2vec_variant (D) hybrid_rnn. Answer with the option letter only.',
  'solution_code': "opts = ['transformer_v2', 'conformer', 'wav2vec_variant', 'hybrid_rnn']\n"
                   "rates = ds['group_cal_ge_020_rate']\n"
                   'worst = max(opts, key=lambda k: rates.get(k, 0.0))\n'
                   "m = {'transformer_v2': 'A', 'conformer': 'B', 'wav2vec_variant': 'C', 'hybrid_rnn': 'D'}\n"
                   'answer = m[worst]',
  'solution_note': 'Among the options, hybrid_rnn has the highest share of records with calibration_error >= 0.20.'}]



def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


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
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    return f"Scatter ({THEME_SLUG})"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "story_metadata": data.get("story_metadata"),
        "configuration": data.get("configuration"),
        "variation_profile": data.get("variation_profile"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "default_metric": data.get("default_metric", "validation_accuracy"),
        "alternative_metrics": data.get("alternative_metrics", []),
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
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = dict(data.get("field_roles") or {})
    if not fr.get("group_by_field"):
        fr["group_by_field"] = "architecture_family"
    if not fr.get("size_field"):
        fr["size_field"] = "parameter_count"
    xf = str(fr.get("x_field") or "gpu_hours")
    yf = str(fr.get("y_field") or "validation_accuracy")
    gf = str(fr.get("group_by_field") or "architecture_family")

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(yf) or 0))

    def _pearson_r(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 2 or len(ys) != n:
            return 0.0
        mx, my = sum(xs) / n, sum(ys) / n
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
        dy = math.sqrt(sum((y - my) ** 2 for y in ys))
        if dx * dy == 0:
            return 0.0
        return num / (dx * dy)

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_median_y = {g: float(statistics.median(v)) if v else 0.0 for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    all_y = [float(r.get(yf) or 0) for r in records]

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys = [float(r.get(yf) or 0) for r in records if str(r.get(gf)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r.get(xf) or 0) for r in records]
    all_ys = [float(r.get(yf) or 0) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    x_high_cutoff = 1678.9833
    x_band_high_count = sum(1 for r in records if float(r.get(xf) or 0) > x_high_cutoff)

    # QA 固定轴：题目显式写 gpu_hours / validation_accuracy 时用下列字段，避免 y_field/x_field 切换后语义漂移
    gh_field = "gpu_hours"
    va_field = "validation_accuracy"
    all_y_va = [float(r.get(va_field) or 0) for r in records]
    if all_y_va:
        validation_accuracy_global = {
            "max": max(all_y_va),
            "min": min(all_y_va),
            "mean": sum(all_y_va) / len(all_y_va),
            "median": float(statistics.median(all_y_va)),
        }
    else:
        validation_accuracy_global = {"max": 0.0, "min": 0.0, "mean": 0.0, "median": 0.0}
    all_x_gh = [float(r.get(gh_field) or 0) for r in records]
    aggregate_gpu_hours_valacc_r = round(_pearson_r(all_x_gh, all_y_va), 4) if records else 0.0

    group_vals_va: Dict[str, List[float]] = {}
    for r in records:
        gva = str(r.get(gf, ""))
        if not gva:
            continue
        group_vals_va.setdefault(gva, []).append(float(r.get(va_field) or 0))
    group_median_validation_accuracy = {
        g: float(statistics.median(v)) if v else 0.0 for g, v in group_vals_va.items()
    }
    group_mean_validation_accuracy = {g: sum(v) / len(v) for g, v in group_vals_va.items()}

    subgroup_pearson_r_gpu_valacc: Dict[str, float] = {}
    for g in group_vals_va:
        xs_g = [float(r.get(gh_field) or 0) for r in records if str(r.get(gf)) == g]
        ys_g = [float(r.get(va_field) or 0) for r in records if str(r.get(gf)) == g]
        subgroup_pearson_r_gpu_valacc[g] = round(_pearson_r(xs_g, ys_g), 4)

    gpu_hours_band_high_count = sum(1 for r in records if float(r.get(gh_field) or 0) > x_high_cutoff)

    group_vals_ce: Dict[str, List[float]] = {}
    for r in records:
        gce = str(r.get(gf, ""))
        if not gce:
            continue
        group_vals_ce.setdefault(gce, []).append(float(r.get("calibration_error") or 0))
    group_median_calibration_error = {
        g: float(statistics.median(v)) if v else 0.0 for g, v in group_vals_ce.items()
    }

    cal_ge_020_all = [
        float(r.get("calibration_error") or 0)
        for r in records
        if float(r.get("calibration_error") or 0) >= 0.2
    ]
    calibration_extreme_ge_020_floor = float(round(min(cal_ge_020_all), 4)) if cal_ge_020_all else 0.2

    group_rank_by_mean_y_desc = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)
    group_rank_by_median_y_desc = sorted(group_median_y.keys(), key=lambda k: group_median_y[k], reverse=True)

    drift_field = "drift_sensitivity_score"
    drift_by_g: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        drift_by_g.setdefault(g, []).append(float(r.get(drift_field) or 0))
    group_mean_drift_sensitivity = {g: sum(v) / len(v) for g, v in drift_by_g.items()}

    group_cal_ge_020_rate: Dict[str, float] = {}
    for g, ys in group_vals.items():
        sub = [r for r in records if str(r.get(gf)) == g]
        denom = len(sub)
        if denom:
            num_hi = sum(1 for r in sub if float(r.get("calibration_error") or 0) >= 0.2)
            group_cal_ge_020_rate[g] = num_hi / denom
        else:
            group_cal_ge_020_rate[g] = 0.0

    if all_y:
        y_global = {
            "max": max(all_y),
            "min": min(all_y),
            "mean": sum(all_y) / len(all_y),
            "median": float(statistics.median(all_y)),
        }
    else:
        y_global = {"max": 0.0, "min": 0.0, "mean": 0.0, "median": 0.0}

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "aggregate_xy_r": aggregate_xy_r,
        "x_band_high_count": x_band_high_count,
        "validation_accuracy_global": validation_accuracy_global,
        "aggregate_gpu_hours_valacc_r": aggregate_gpu_hours_valacc_r,
        "group_median_validation_accuracy": group_median_validation_accuracy,
        "group_mean_validation_accuracy": group_mean_validation_accuracy,
        "subgroup_pearson_r_gpu_valacc": subgroup_pearson_r_gpu_valacc,
        "gpu_hours_band_high_count": gpu_hours_band_high_count,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "group_rank_by_median_y_desc": group_rank_by_median_y_desc,
        "group_mean_drift_sensitivity": group_mean_drift_sensitivity,
        "group_cal_ge_020_rate": group_cal_ge_020_rate,
        "group_median_calibration_error": group_median_calibration_error,
        "calibration_extreme_ge_020_floor": calibration_extreme_ge_020_floor,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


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
    nf = len({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    desc = (
        f"Scatter: {n} training runs across {nf} architecture families. "
        f"Axes: gpu_hours vs validation_accuracy (switchable metrics); parameter_count encodes point size. "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter_10_instance",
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
        "notes": "Tabular source: outputs/data_json; dataset folder is for HTML/QA evaluation.",
    }



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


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
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    # 1) Legend：隐藏 1~5 个系列（key 数 = 系列数）
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        legend_sel = _random_legend_hide(series_names, rng)
        cfg["legend_selected"] = legend_sel
        cfg["visible_series"] = sorted(s for s, on in legend_sel.items() if on)
        cfg["hidden_series"] = sorted(s for s, on in legend_sel.items() if not on)

    # 2) dataZoom：各轴随机可见比例 + 平移窗口
    x_vis = rng.randint(15, 100)
    x_start = rng.randint(0, 100 - x_vis)
    x_end = x_start + x_vis
    y_vis = rng.randint(15, 100)
    y_start = rng.randint(0, 100 - y_vis)
    y_end = y_start + y_vis
    cfg["data_zoom"] = {
        "x_start": x_start,
        "x_end": x_end,
        "x_visible_percent": x_vis,
        "y_start": y_start,
        "y_end": y_end,
        "y_visible_percent": y_vis,
    }


    # 3) 控件：随机取值 + metric_field 与 metric 一致
    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if BAND_OPTIONS:
        active["band"] = rng.choice(BAND_OPTIONS)
    for attr, options in EXTRA_CONTROLS.items():
        active[attr] = rng.choice(options)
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
        return False, f"no records in {data_path}"

    title = pick_title(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    # --- A variant (original) ---
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）---
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg: Dict[str, Any] = {"chart_type": CHART_TYPE}
    if pkg_path.is_file():
        pkg.update(load_json(pkg_path))

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = bundle_show.get("id", "") + "_show"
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
        if data_path.is_file() and data_path.suffix.lower() == ".json":
            return [data_path] if _is_instance_data_json(data_path) else []
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(
        description="scatter_10：inject scatter10_template → outputs/dataset",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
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
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
