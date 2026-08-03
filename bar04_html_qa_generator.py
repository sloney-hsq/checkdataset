#!/usr/bin/env python3
"""
从 bar04 数据 JSON 生成可交互 HTML（bar04_template.html）与配套 QA JSON。
输出命名：bar04_seed01_L01.html / bar04_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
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
TEMPLATE_NAME = "bar04_template.html"
PACKAGE_RE = "zzz_bar_04_package_re.json"
PACKAGE_LEGACY = "zzz_bar_04_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar04"
QA_SAMPLE_SIZE = 4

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
QA_POOL: List[Dict[str, str]] = [{'id': 'bar04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Pie chart. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'bar' in the package specification."},
 {'id': 'bar04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the y-axis of the default view? (A) hub_id (B) claim_type (C) completed_jobs '
              '(D) first_visit_fix_rate. Answer with the option letter only.',
  'solution_code': "y_field = ds['field_mapping']['y_field']\n"
                   "if y_field == 'hub_id':\n"
                   "    answer = 'A'\n"
                   "elif y_field == 'claim_type':\n"
                   "    answer = 'B'\n"
                   "elif y_field == 'completed_jobs':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The y-axis encodes 'completed_jobs' as per the field mapping derived from the seed data."},
 {'id': 'bar04_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the warranty_expedited legend series, which hub has the highest completed_jobs bar? If tied, choose '
              'the option whose hub name is alphabetically first among ties. (A) Harbor_Hub (B) Pine_Yard (C) Hub_C '
              '(D) Hub_D. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "ct = 'warranty_expedited'\n"
                   "opts = ['Harbor_Hub', 'Pine_Yard', 'Hub_C', 'Hub_D']\n"
                   'vals = {}\n'
                   'for h in opts:\n'
                   '    vals[h] = 0.0\n'
                   '    for r in records:\n'
                   "        if str(r.get('hub_id', '') or '') == h and str(r.get('claim_type', '') or '') == ct:\n"
                   "            vals[h] = float(r.get('completed_jobs', 0) or 0)\n"
                   '            break\n'
                   'best = max(vals.values())\n'
                   'cands = sorted([h for h in opts if vals[h] == best])\n'
                   'winner = cands[0]\n'
                   "letter = {'Harbor_Hub': 'A', 'Pine_Yard': 'B', 'Hub_C': 'C', 'Hub_D': 'D'}\n"
                   'answer = letter[winner]',
  'solution_note': 'Single value per hub in that claim type; tie-break by alphabetical hub id among options.'},
 {'id': 'bar04_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the completed_jobs value for Harbor_Hub in the paid_repair legend series? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'v = 0.0\n'
                   'for r in records:\n'
                   "    if str(r.get('hub_id', '') or '') == 'Harbor_Hub' and str(r.get('claim_type', '') or '') == "
                   "'paid_repair':\n"
                   "        v = float(r.get('completed_jobs', 0) or 0)\n"
                   '        break\n'
                   'answer = int(round(v))',
  'solution_note': 'One row per hub x claim_type; lookup completed_jobs for that pair.'},
 {'id': 'bar04_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum completed_jobs value observed in the paid_repair claim type? Answer as an integer.',
  'solution_code': "max_val = ds['group_max_y']['paid_repair']\nanswer = int(round(max_val))",
  'solution_note': 'The maximum completed_jobs for paid_repair is precomputed in group_max_y.'},
 {'id': 'bar04_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Is the maximum completed_jobs (across all hubs) larger in the paid_repair legend series than in the '
              'warranty_standard legend series? (A) Yes (B) No (C) They are equal (D) Cannot be determined. Answer '
              'with the option letter only.',
  'solution_code': "pr = float(ds['group_max_y'].get('paid_repair', 0.0) or 0.0)\n"
                   "ws = float(ds['group_max_y'].get('warranty_standard', 0.0) or 0.0)\n"
                   'if pr > ws:\n'
                   "    answer = 'A'\n"
                   'elif pr < ws:\n'
                   "    answer = 'B'\n"
                   'elif abs(pr - ws) < 1e-9:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare group_max_y peaks for two legend series (no full-network summation).'},
 {'id': 'bar04_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "After filtering to warranty claim types only, what is the difference between Pine_Yard's and "
              "Harbor_Hub's mean first_visit_fix_rate? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "records = ds.get('_records', [])\n"
                   "warranty_records = [r for r in records if r['claim_type'].startswith('warranty')]\n"
                   "pine_rates = [r['first_visit_fix_rate'] for r in warranty_records if r['hub_id'] == 'Pine_Yard']\n"
                   "harbor_rates = [r['first_visit_fix_rate'] for r in warranty_records if r['hub_id'] == "
                   "'Harbor_Hub']\n"
                   'pine_mean = sum(pine_rates) / len(pine_rates) if pine_rates else 0\n'
                   'harbor_mean = sum(harbor_rates) / len(harbor_rates) if harbor_rates else 0\n'
                   'answer = round(pine_mean - harbor_mean, 4)',
  'solution_note': 'Compute mean first_visit_fix_rate for each hub within warranty claim types and find the '
                   'difference.'},
 {'id': 'bar04_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the sum of completed_jobs for Harbor_Hub across all paid claim types (paid_repair, '
              'paid_maintenance, paid_installation, paid_upgrade)? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "paid_types = ['paid_repair', 'paid_maintenance', 'paid_installation', 'paid_upgrade']\n"
                   "harbor_paid = [r for r in records if r['hub_id'] == 'Harbor_Hub' and r['claim_type'] in "
                   'paid_types]\n'
                   "total = sum(r['completed_jobs'] for r in harbor_paid)\n"
                   'answer = int(round(total))',
  'solution_note': 'Sum completed_jobs for Harbor_Hub in all paid claim types.'},
 {'id': 'bar04_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the warranty_expedited claim type, what is the minimum completed_jobs value among all hubs? Answer '
              'as an integer.',
  'solution_code': "min_val = ds['group_min_y']['warranty_expedited']\nanswer = int(round(min_val))",
  'solution_note': 'The minimum completed_jobs for warranty_expedited is precomputed in group_min_y.'},
 {'id': 'bar04_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the completed_jobs value for Harbor_Hub in the paid_upgrade legend series? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('completed_jobs') or 0) for r in records if str(r.get('claim_type') or "
                   "'') == 'paid_upgrade' and str(r.get('hub_id') or '') == 'Harbor_Hub'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Harbor_Hub in paid_upgrade.'},
 {'id': 'bar04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among warranty_expedited, warranty_bulk, paid_maintenance, and paid_upgrade, which claim type has the '
              'highest mean completed_jobs? If there is a tie, choose the alphabetically earliest claim type. (A) '
              'warranty_expedited (B) warranty_bulk (C) paid_maintenance (D) paid_upgrade. Answer with the option '
              'letter only.',
  'solution_code': "choices = {'warranty_expedited': 'A', 'warranty_bulk': 'B', 'paid_maintenance': 'C', "
                   "'paid_upgrade': 'D'}\n"
                   'values = {claim_type: [] for claim_type in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    claim_type = str(r.get('claim_type') or '')\n"
                   '    if claim_type in values:\n'
                   "        values[claim_type].append(float(r.get('completed_jobs') or 0))\n"
                   'means = {claim_type: sum(rows) / len(rows) for claim_type, rows in values.items() if rows}\n'
                   'best = max(means.values())\n'
                   'leader = min(claim_type for claim_type, value in means.items() if value == best)\n'
                   'answer = choices[leader]',
  'solution_note': 'Compare only the four named claim types; a specific option is never used as an otherwise '
                   'fallback.'},
 {'id': 'bar04_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'When comparing only warranty claim types, which hub has a higher first_visit_fix_rate: Harbor_Hub or '
              'Pine_Yard? (A) Harbor_Hub (B) Pine_Yard (C) They are equal (D) Cannot be determined. Answer with the '
              'option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "warranty_records = [r for r in records if r['claim_type'].startswith('warranty')]\n"
                   "pine_rates = [r['first_visit_fix_rate'] for r in warranty_records if r['hub_id'] == 'Pine_Yard']\n"
                   "harbor_rates = [r['first_visit_fix_rate'] for r in warranty_records if r['hub_id'] == "
                   "'Harbor_Hub']\n"
                   'pine_mean = sum(pine_rates) / len(pine_rates) if pine_rates else 0\n'
                   'harbor_mean = sum(harbor_rates) / len(harbor_rates) if harbor_rates else 0\n'
                   'if pine_mean > harbor_mean:\n'
                   "    answer = 'B'\n"
                   'elif harbor_mean > pine_mean:\n'
                   "    answer = 'A'\n"
                   'elif abs(pine_mean - harbor_mean) < 1e-6:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare average first_visit_fix_rate between the two hubs within warranty claim types.'},
 {'id': 'bar04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For Harbor_Hub, is the mean first_visit_fix_rate across the four warranty claim types below 60%? (A) '
              'Yes (B) No (C) Data is insufficient (D) It is exactly 60%. Answer with the option letter only.',
  'solution_code': "warranty_types = {'warranty_standard', 'warranty_expedited', 'warranty_premium', 'warranty_bulk'}\n"
                   "values = [float(r.get('first_visit_fix_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('hub_id') or '') == 'Harbor_Hub' and str(r.get('claim_type') or '') in warranty_types]\n"
                   'if len(values) != 4:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    mean_rate = sum(values) / len(values)\n'
                   '    if abs(mean_rate - 0.60) < 1e-12:\n'
                   "        answer = 'D'\n"
                   '    elif mean_rate < 0.60:\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'The threshold is stated directly in the question and the calculation uses exactly the four visible '
                   'warranty claim-type values.'},
 {'id': 'bar04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does Harbor_Hub rank higher than Pine_Yard in completed_jobs when considering only warranty claim '
              'types? (A) Yes (B) No (C) They tie (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "warranty_records = [r for r in records if r['claim_type'].startswith('warranty')]\n"
                   "harbor_total = sum(r['completed_jobs'] for r in warranty_records if r['hub_id'] == 'Harbor_Hub')\n"
                   "pine_total = sum(r['completed_jobs'] for r in warranty_records if r['hub_id'] == 'Pine_Yard')\n"
                   'if harbor_total > pine_total:\n'
                   "    answer = 'A'\n"
                   'elif pine_total > harbor_total:\n'
                   "    answer = 'B'\n"
                   'elif harbor_total == pine_total:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Harbor_Hub may still have higher volume in warranty types, but the key reversal is in '
                   'quality metrics, not volume.'},
 {'id': 'bar04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'For Harbor_Hub, which of these claim types has the greatest completed_jobs total? If there is a tie, '
              'choose the alphabetically earliest claim type. (A) warranty_standard (B) warranty_expedited (C) '
              'paid_repair (D) warranty_bulk. Answer with the option letter only.',
  'solution_code': "choices = {'warranty_standard': 'A', 'warranty_expedited': 'B', 'paid_repair': 'C', "
                   "'warranty_bulk': 'D'}\n"
                   'totals = {claim_type: 0.0 for claim_type in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    claim_type = str(r.get('claim_type') or '')\n"
                   "    if str(r.get('hub_id') or '') == 'Harbor_Hub' and claim_type in totals:\n"
                   "        totals[claim_type] += float(r.get('completed_jobs') or 0)\n"
                   'best = max(totals.values())\n'
                   'leader = min(claim_type for claim_type, value in totals.items() if value == best)\n'
                   'answer = choices[leader]',
  'solution_note': 'The code compares the four claim-type options themselves rather than treating every paid claim '
                   'type as paid_repair.'},
 {'id': 'bar04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default completed_jobs view, among Pine_Yard, Harbor_Hub, Hub_C, and Hub_D, which hub has the '
              'highest total across all claim types? (A) Pine_Yard (B) Harbor_Hub (C) Hub_C (D) Hub_D. Answer with the '
              'option letter only.',
  'solution_code': "choices = {'Pine_Yard': 'A', 'Harbor_Hub': 'B', 'Hub_C': 'C', 'Hub_D': 'D'}\n"
                   'totals = {hub: 0.0 for hub in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    hub = str(r.get('hub_id') or '')\n"
                   '    if hub in totals:\n'
                   "        totals[hub] += float(r.get('completed_jobs') or 0)\n"
                   'leader = max(totals, key=totals.get)\n'
                   'answer = choices[leader]',
  'solution_note': 'The ranking scope is restricted to the four named hubs, so an unlisted hub is never mislabelled as '
                   'Hub_D.'},
 {'id': 'bar04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For Harbor_Hub in post_policy, what is the mean first_visit_fix_rate across exactly these 4 series: '
              'warranty_standard, warranty_expedited, warranty_premium, warranty_bulk? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "items = {'warranty_standard', 'warranty_expedited', 'warranty_premium', 'warranty_bulk'}\n"
                   'by_type = {claim_type: [] for claim_type in items}\n'
                   "for r in ds.get('_records', []):\n"
                   "    claim_type = str(r.get('claim_type') or '')\n"
                   "    if str(r.get('hub_id') or '') == 'Harbor_Hub' and str(r.get('policy_phase') or '') == "
                   "'post_policy' and claim_type in by_type:\n"
                   "        by_type[claim_type].append(float(r.get('first_visit_fix_rate') or 0))\n"
                   'if any(len(values) != 1 for values in by_type.values()):\n'
                   "    raise ValueError('The question requires exactly one post_policy record for each listed "
                   "warranty claim type.')\n"
                   'answer = round(sum(values[0] for values in by_type.values()) / len(by_type), 4)',
  'solution_note': 'The code verifies the stated exactly-four-series precondition before taking their mean.'},
 {'id': 'bar04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many warranty claim type records exist for Pine_Yard in the post_policy phase? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "warranty_types = ['warranty_standard', 'warranty_expedited', 'warranty_premium', 'warranty_bulk']\n"
                   "count = sum(1 for r in records if r['hub_id'] == 'Pine_Yard' and r['claim_type'] in warranty_types "
                   "and r['policy_phase'] == 'post_policy')\n"
                   'answer = count',
  'solution_note': 'Count requires filtering to Pine_Yard, warranty types, and post_policy phase.'},
 {'id': 'bar04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For each warranty claim type, does Pine_Yard have the highest first_visit_fix_rate among hubs? (A) Yes, '
              'for all warranty claim types (B) No, for none (C) Only for some (D) Data is insufficient. Answer with '
              'the option letter only.',
  'solution_code': "warranty_types = ['warranty_standard', 'warranty_expedited', 'warranty_premium', 'warranty_bulk']\n"
                   'results = []\n'
                   'for claim_type in warranty_types:\n'
                   "    rows = [r for r in ds.get('_records', []) if str(r.get('claim_type') or '') == claim_type]\n"
                   "    pine = next((float(r.get('first_visit_fix_rate') or 0) for r in rows if str(r.get('hub_id') or "
                   "'') == 'Pine_Yard'), None)\n"
                   '    if pine is None or not rows:\n'
                   '        results = []\n'
                   '        break\n'
                   "    best = max(float(r.get('first_visit_fix_rate') or 0) for r in rows)\n"
                   '    results.append(abs(pine - best) < 1e-12)\n'
                   'if len(results) != len(warranty_types):\n'
                   "    answer = 'D'\n"
                   'elif all(results):\n'
                   "    answer = 'A'\n"
                   'elif not any(results):\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "'Top performer' is now defined as the highest visible first_visit_fix_rate in each named warranty "
                   'claim type; the all/none/some options are exhaustive.'},
 {'id': 'bar04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When switching from completed_jobs to first_visit_fix_rate and filtering to warranty claim types, does '
              'the ranking of Harbor_Hub improve or decline relative to its aggregate position? (A) Improves (B) '
              'Declines (C) Stays same (D) Cannot tell. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'hub_jobs = {}\n'
                   'for r in records:\n'
                   "    h = r['hub_id']\n"
                   "    hub_jobs[h] = hub_jobs.get(h, 0.0) + float(r['completed_jobs'])\n"
                   'sorted_jobs = sorted(hub_jobs.items(), key=lambda x: x[1], reverse=True)\n'
                   'cr = 1\n'
                   'aggregate_rank = 1000\n'
                   'for i, (hid, v) in enumerate(sorted_jobs):\n'
                   '    if i > 0 and v < sorted_jobs[i - 1][1]:\n'
                   '        cr = i + 1\n'
                   "    if hid == 'Harbor_Hub':\n"
                   '        aggregate_rank = cr\n'
                   '        break\n'
                   "warranty_records = [r for r in records if str(r['claim_type']).startswith('warranty')]\n"
                   'hub_sums = {}\n'
                   'hub_counts = {}\n'
                   'for r in warranty_records:\n'
                   "    h = r['hub_id']\n"
                   "    hub_sums[h] = hub_sums.get(h, 0.0) + float(r['first_visit_fix_rate'])\n"
                   '    hub_counts[h] = hub_counts.get(h, 0) + 1\n'
                   'hub_means = {h: hub_sums[h] / hub_counts[h] for h in hub_sums}\n'
                   'sorted_means = sorted(hub_means.items(), key=lambda x: x[1], reverse=True)\n'
                   'cr = 1\n'
                   'warranty_rank = 1000\n'
                   'for i, (hid, rate) in enumerate(sorted_means):\n'
                   '    if i > 0 and rate < sorted_means[i - 1][1]:\n'
                   '        cr = i + 1\n'
                   "    if hid == 'Harbor_Hub':\n"
                   '        warranty_rank = cr\n'
                   '        break\n'
                   'if warranty_rank > aggregate_rank:\n'
                   "    answer = 'B'\n"
                   'elif warranty_rank < aggregate_rank:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: Harbor_Hub drops dramatically in rank when evaluated on warranty quality, revealing the '
                   'aggregate illusion.'}]

def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
    pkg_path = resolve_default_bar_package_path()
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
    pkg_path = resolve_default_bar_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    mode = data.get("scenario_mode") or ""
    return f"Bar chart ({THEME_SLUG}) — {mode}".strip(" —")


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
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
    }


def load_echarts_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "{}"
    raw = p.read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
        if isinstance(obj, list) or (isinstance(obj, dict) and "tools" in obj):
            return raw.strip()
    except json.JSONDecodeError:
        pass
    return "{}"


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """QA_POOL solution_code context for bar04 (claim_type × hub_id, completed_jobs)."""
    fr = data.get("field_roles") or {}
    gb = str(fr.get("group_by_field") or "claim_type")
    y_key = str(fr.get("value_field") or "completed_jobs")
    stage_key = "policy_phase"

    groups: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}

    for r in records:
        g = str(r.get(gb, "") or "")
        y = float(r.get(y_key) or 0)
        all_y.append(y)
        if g:
            groups.setdefault(g, []).append(y)
        sv = str(r.get(stage_key, "") or "")
        if sv:
            stage_counts[sv] = stage_counts.get(sv, 0) + 1

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(vals: List[float]) -> float:
        if not vals:
            return 0.0
        m = sum(vals) / len(vals)
        return (sum((x - m) ** 2 for x in vals) / len(vals)) ** 0.5

    group_mean_y = {k: sum(v) / len(v) for k, v in groups.items()}
    group_counts = {k: len(v) for k, v in groups.items()}
    group_median_y = {k: _median(v) for k, v in groups.items()}
    group_min_y = {k: min(v) for k, v in groups.items()}
    group_std_y = {k: _std(v) for k, v in groups.items()}
    group_max_y = {k: max(v) for k, v in groups.items()}

    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": sum(all_y) / len(all_y) if all_y else 0.0,
        "median": _median(all_y) if all_y else 0.0,
    }

    cat_f = str(fr.get("category_field") or "hub_id")
    vf = str(fr.get("value_field") or "completed_jobs")

    jobs_by_hub: Dict[str, float] = {}
    for r in records:
        h = str(r.get(cat_f, "") or "")
        if not h:
            continue
        jobs_by_hub[h] = jobs_by_hub.get(h, 0.0) + float(r.get(y_key, 0) or 0)
    busiest_hub_by_jobs = max(jobs_by_hub, key=jobs_by_hub.get) if jobs_by_hub else ""

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_f, "y_field": vf},
        "busiest_hub_by_jobs": busiest_hub_by_jobs,
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_std_y": group_std_y,
        "group_max_y": group_max_y,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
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

    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")
    desc = (
        f"Repair hub × claim_type bar chart ({len(records)} records). "
        f"Metrics include completed_jobs, first_visit_fix_rate, repeat_visit_rate; policy_phase. "
        f"Story: aggregate leader={vl}, warranty-quality winner={hw}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Bar",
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
            "zoom_data",
            "brush_data",
            "in_context_click",
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (show-config-standardize)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "claim_type")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    n = len(lanes)
    if n < 2:
        legend_selected = {lane: True for lane in lanes}
        hidden: List[str] = []
    else:
        legend_selected = _random_legend_hide(lanes, rng)
        hidden = sorted([lane for lane, on in legend_selected.items() if not on])
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    # data_zoom: start in [0, 35], end in [start+30, 100] (at least 30% window)
    dz_vis_pct = rng.randint(15, 100)
    dz_start = rng.randint(0, 100 - dz_vis_pct)
    dz_end = dz_start + dz_vis_pct

    metric = rng.choice(["completed_jobs", "first_visit_fix_rate", "repeat_visit_rate"])
    claims_choice = rng.choice(["all", "warranty", "paid"])
    sort_choice = rng.choice(["hub", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": dz_start, "end": dz_end, "visible_percent": dz_vis_pct},
        "metric_field": metric,
        "active_controls": {
            "metric": metric,
            "claims": claims_choice,
            "sort": sort_choice,
        },
    }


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

    pkg_path = resolve_default_bar_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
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

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        fp.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate bar04 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="输出目录")
    ap.add_argument("--layout", type=str, default="L01", help="layout id")
    ap.add_argument("--all-layouts", action="store_true", help="对 bar 布局池每个 id 各生成一套")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 bar 可用布局后退出")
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
