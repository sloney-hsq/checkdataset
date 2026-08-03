#!/usr/bin/env python3
"""
从 bar 数据 JSON 生成可交互 HTML（bar01_template.html）与配套 QA JSON。
输出命名对齐 AAA_Demo_Large/scatter：bar_01_seed01_L01.html / bar_01_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
数据条数与 bar_01_data_generator / package（默认 zzz_bar_01_package_re.json）的 default_seed_count（10 条 seed）一致。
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
TEMPLATE_NAME = "bar01_template.html"
PACKAGE_RE = "zzz_bar_01_package_re.json"
PACKAGE_LEGACY = "zzz_bar_01_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_01"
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
QA_POOL: List[Dict[str, str]] = [{'id': 'bar_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Scatter plot (C) Bar chart (D) Pie chart. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'bar')\n"
                   "if chart_type == 'bar':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'bar' in the package specification."},
 {'id': 'bar_01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) service_lane (B) accepted_units (C) supplier_name (D) '
              'acceptance_rate. Answer with the option letter only.',
  'solution_code': "x_field = ds['field_mapping']['x_field']\n"
                   "if x_field == 'supplier_name':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'service_lane':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'accepted_units':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'supplier_name' as per the field mapping derived from the data."},
 {'id': 'bar_01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the acceptance_rate for Supplier_K in the rush_expedited lane? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('supplier_name') == 'Supplier_K' and r.get('service_lane') == 'rush_expedited':\n"
                   "        answer = round(float(r['acceptance_rate']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Direct lookup of acceptance_rate for Supplier_K in rush_expedited lane from the dataset.'},
 {'id': 'bar_01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum accepted_units value observed in the rush_expedited lane? Answer as an integer.',
  'solution_code': "max_val = ds['group_max_y']['rush_expedited']\nanswer = int(max_val)",
  'solution_note': 'The group_max_y statistic provides the maximum accepted_units per service lane.'},
 {'id': 'bar_01_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'With **Accepted Units** on the Y axis, compare the lane-average **Accepted Units** (mean across '
              'suppliers) for **rush expedited** vs **standard contracted**. Which is true? (A) Rush expedited mean '
              'is greater (B) Standard contracted mean is greater (C) They are equal (D) Cannot determine.',
  'solution_code': "gmy = ds['group_mean_y']\n"
                   "a = gmy.get('rush_expedited')\n"
                   "b = gmy.get('standard_contracted')\n"
                   'if a is None or b is None:\n'
                   "    answer = 'D'\n"
                   'elif a > b:\n'
                   "    answer = 'A'\n"
                   'elif a < b:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare group_mean_y for rush_expedited vs standard_contracted; D if either mean missing.'},
 {'id': 'bar_01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the rank of Supplier_D in the rush_expedited lane when sorted by acceptance_rate in '
              'descending order? Answer as an integer (1 = highest).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "rush_records = [r for r in records if r['service_lane'] == 'rush_expedited']\n"
                   "sorted_suppliers = sorted(rush_records, key=lambda x: float(x['acceptance_rate']), "
                   'reverse=True)\n'
                   'for i, r in enumerate(sorted_suppliers):\n'
                   "    if r['supplier_name'] == 'Supplier_D':\n"
                   '        answer = i + 1\n'
                   '        break',
  'solution_note': "Rank is determined by sorting rush_expedited records by acceptance_rate and finding Supplier_D's "
                   'position.'},
 {'id': 'bar_01_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "What is Supplier_D's acceptance_rate minus Supplier_K's acceptance_rate in the rush_expedited lane? "
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records=ds.get('_records',[])\n"
                   "rates={str(r.get('supplier_name') or ''):float(r.get('acceptance_rate') or 0) for r in records "
                   "if str(r.get('service_lane') or '') == 'rush_expedited' and str(r.get('supplier_name') or '') in "
                   "{'Supplier_D','Supplier_K'}}\n"
                   "answer=round(rates['Supplier_D']-rates['Supplier_K'],4)",
  'solution_note': 'The question explicitly states Supplier_D minus Supplier_K and the code reads those two named '
                   'rush_expedited records.'},
 {'id': 'bar_01_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the sum of accepted_units for the top 3 suppliers by accepted_units in the '
              'standard_contracted lane? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "std_records = [r for r in records if r['service_lane'] == 'standard_contracted']\n"
                   "sorted_records = sorted(std_records, key=lambda x: int(x['accepted_units']), reverse=True)\n"
                   "top3_sum = sum(int(r['accepted_units']) for r in sorted_records[:3])\n"
                   'answer = top3_sum',
  'solution_note': 'Sum the top 3 accepted_units values in standard_contracted lane after sorting.'},
 {'id': 'bar_01_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'How many rush lanes (rush_expedited, rush_hotlist, rush_shortfall) have a group mean accepted_units '
              'below 6000? Answer as an integer.',
  'solution_code': "rush_lanes = ['rush_expedited', 'rush_hotlist', 'rush_shortfall']\n"
                   'count = 0\n'
                   'for lane in rush_lanes:\n'
                   "    if ds['group_mean_y'][lane] < 6000:\n"
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Count rush lanes where the precomputed group mean accepted_units is below 6000.'},
 {'id': 'bar_01_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the rush_expedited lane, how many suppliers have an acceptance_rate below 0.65? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'count = 0\n'
                   'for r in records:\n'
                   "    if r['service_lane'] == 'rush_expedited' and float(r['acceptance_rate']) < 0.65:\n"
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Count suppliers in rush_expedited lane with acceptance_rate below the given threshold.'},
 {'id': 'bar_01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'After switching the metric to acceptance_rate, among Supplier_K, Supplier_D, Supplier_AP, and '
              'Supplier_AC, which supplier leads in the rush_expedited lane? (A) Supplier_K (B) Supplier_D (C) '
              'Supplier_AP (D) Supplier_AC. Answer with the option letter only.',
  'solution_code': "choices = {'Supplier_K': 'A', 'Supplier_D': 'B', 'Supplier_AP': 'C', 'Supplier_AC': 'D'}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('service_lane') or '') == "
                   "'rush_expedited' and str(r.get('supplier_name') or '') in choices]\n"
                   "leader = max(rows, key=lambda r: float(r.get('acceptance_rate') or 0))\n"
                   "answer = choices[str(leader.get('supplier_name') or '')]",
  'solution_note': "Compare only the four named suppliers' visible acceptance-rate bars in rush_expedited; the "
                   'option mapping is explicit.'},
 {'id': 'bar_01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Across rush_expedited, rush_hotlist, and rush_shortfall, in how many lanes does Supplier_K have a '
              'higher acceptance_rate than Supplier_D? (A) 0 (B) 1 (C) 2 (D) 3. Answer with the option letter only.',
  'solution_code': "lanes = ['rush_expedited', 'rush_hotlist', 'rush_shortfall']\n"
                   'wins = 0\n'
                   'for lane in lanes:\n'
                   "    rows = [r for r in ds.get('_records', []) if str(r.get('service_lane') or '') == lane]\n"
                   "    k_rate = next(float(r.get('acceptance_rate') or 0) for r in rows if "
                   "str(r.get('supplier_name') or '') == 'Supplier_K')\n"
                   "    d_rate = next(float(r.get('acceptance_rate') or 0) for r in rows if "
                   "str(r.get('supplier_name') or '') == 'Supplier_D')\n"
                   '    if k_rate > d_rate:\n'
                   '        wins += 1\n'
                   "answer = {0: 'A', 1: 'B', 2: 'C', 3: 'D'}[wins]",
  'solution_note': 'Read the two named supplier values in each of the three named rush lanes, then count Supplier_K '
                   'wins.'},
 {'id': 'bar_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The supplier with the highest total accepted_units is said to underperform in all rush lanes. Is that '
              'supplier in the bottom five by acceptance_rate in each of rush_expedited, rush_hotlist, and '
              'rush_shortfall? (A) Yes, in all three (B) No (C) Data is insufficient (D) Only in one lane. Answer '
              'with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'totals = {}\n'
                   'for r in records:\n'
                   "    supplier = str(r.get('supplier_name') or '')\n"
                   "    totals[supplier] = totals.get(supplier, 0.0) + float(r.get('accepted_units') or 0)\n"
                   "leader = max(totals, key=totals.get) if totals else ''\n"
                   "lanes = ['rush_expedited', 'rush_hotlist', 'rush_shortfall']\n"
                   'bottom_count = 0\n'
                   'complete = bool(leader)\n'
                   'for lane in lanes:\n'
                   "    lane_rows = [r for r in records if str(r.get('service_lane') or '') == lane]\n"
                   "    ranked = sorted(lane_rows, key=lambda r: (-float(r.get('acceptance_rate') or 0), "
                   "str(r.get('supplier_name') or '')))\n"
                   "    rank = next((i + 1 for i, r in enumerate(ranked) if str(r.get('supplier_name') or '') == "
                   'leader), None)\n'
                   '    if rank is None:\n'
                   '        complete = False\n'
                   '        break\n'
                   '    if rank > len(ranked) - 5:\n'
                   '        bottom_count += 1\n'
                   'if not complete:\n'
                   "    answer = 'C'\n"
                   'elif bottom_count == 3:\n'
                   "    answer = 'A'\n"
                   'elif bottom_count == 1:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'First identify the visible total-volume leader, then evaluate its acceptance-rate rank '
                   'independently in each named rush lane.'},
 {'id': 'bar_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the rush_expedited lane, does the relative order of Supplier_K and Supplier_D reverse when '
              'switching from accepted_units to acceptance_rate? (A) Yes (B) No (C) Cannot be determined because a '
              'value is missing (D) They are tied on at least one metric. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('service_lane') or '') == "
                   "'rush_expedited']\n"
                   "by_supplier = {str(r.get('supplier_name') or ''): r for r in rows}\n"
                   "k = by_supplier.get('Supplier_K')\n"
                   "d = by_supplier.get('Supplier_D')\n"
                   'if not k or not d:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    units_diff = float(k.get('accepted_units') or 0) - float(d.get('accepted_units') or 0)\n"
                   "    rate_diff = float(k.get('acceptance_rate') or 0) - float(d.get('acceptance_rate') or 0)\n"
                   '    if units_diff == 0 or rate_diff == 0:\n'
                   "        answer = 'D'\n"
                   '    elif units_diff * rate_diff < 0:\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'A reversal is present only when the two visible metric differences have opposite signs; ties and '
                   'missing values have their own options.'},
 {'id': 'bar_01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Compared with every other supplier, does Supplier_K have the highest total accepted_units in standard '
              "lanes and a lower mean acceptance_rate in rush lanes than the combined mean of all other suppliers' "
              'rush-lane records? (A) Yes (B) No (C) Data is insufficient (D) The two rush means are equal. Answer '
              'with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'standard_totals = {}\n'
                   'for r in records:\n'
                   "    if 'standard' in str(r.get('service_lane') or ''):\n"
                   "        supplier = str(r.get('supplier_name') or '')\n"
                   '        standard_totals[supplier] = standard_totals.get(supplier, 0.0) + '
                   "float(r.get('accepted_units') or 0)\n"
                   "k_standard = standard_totals.get('Supplier_K')\n"
                   "peer_standard = [v for supplier, v in standard_totals.items() if supplier != 'Supplier_K']\n"
                   "k_rush = [float(r.get('acceptance_rate') or 0) for r in records if str(r.get('supplier_name') or "
                   "'') == 'Supplier_K' and 'rush' in str(r.get('service_lane') or '')]\n"
                   "peer_rush = [float(r.get('acceptance_rate') or 0) for r in records if str(r.get('supplier_name') "
                   "or '') != 'Supplier_K' and 'rush' in str(r.get('service_lane') or '')]\n"
                   'if k_standard is None or not peer_standard or not k_rush or not peer_rush:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    k_mean = sum(k_rush) / len(k_rush)\n'
                   '    peer_mean = sum(peer_rush) / len(peer_rush)\n'
                   '    if abs(k_mean - peer_mean) < 1e-12:\n'
                   "        answer = 'D'\n"
                   '    elif k_standard > max(peer_standard) and k_mean < peer_mean:\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'The two stated conditions are computed from visible standard-lane volume and rush-lane '
                   'acceptance-rate records without relying on the story title.'},
 {'id': 'bar_01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "If the manager selects the supplier with the greatest total accepted_units, is that supplier's mean "
              "acceptance_rate across rush lanes lower than the combined mean for all other suppliers' rush-lane "
              'records? (A) Yes (B) No (C) Data is insufficient (D) They are equal. Answer with the option letter '
              'only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'totals = {}\n'
                   'for r in records:\n'
                   "    supplier = str(r.get('supplier_name') or '')\n"
                   "    totals[supplier] = totals.get(supplier, 0.0) + float(r.get('accepted_units') or 0)\n"
                   "leader = max(totals, key=totals.get) if totals else ''\n"
                   "leader_rush = [float(r.get('acceptance_rate') or 0) for r in records if "
                   "str(r.get('supplier_name') or '') == leader and 'rush' in str(r.get('service_lane') or '')]\n"
                   "peer_rush = [float(r.get('acceptance_rate') or 0) for r in records if str(r.get('supplier_name') "
                   "or '') != leader and 'rush' in str(r.get('service_lane') or '')]\n"
                   'if not leader or not leader_rush or not peer_rush:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    leader_mean = sum(leader_rush) / len(leader_rush)\n'
                   '    peer_mean = sum(peer_rush) / len(peer_rush)\n'
                   '    if abs(leader_mean - peer_mean) < 1e-12:\n'
                   "        answer = 'D'\n"
                   '    elif leader_mean < peer_mean:\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'This asks only the visible, data-supported risk: the rush-lane mean of the volume leader versus '
                   "the other suppliers' rush-lane mean."},
 {'id': 'bar_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the average acceptance_rate of Supplier_K across all rush lanes (rush_expedited, '
              'rush_hotlist, rush_shortfall)? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "rush_lanes = ['rush_expedited', 'rush_hotlist', 'rush_shortfall']\n"
                   'rates = []\n'
                   'for r in records:\n'
                   "    if r['supplier_name'] == 'Supplier_K' and r['service_lane'] in rush_lanes:\n"
                   "        rates.append(float(r['acceptance_rate']))\n"
                   'avg_rate = sum(rates) / len(rates) if rates else 0.0\n'
                   'answer = round(avg_rate, 4)',
  'solution_note': 'Compute average acceptance_rate for Supplier_K across the three rush lanes to reveal its '
                   'systemic weakness.'},
 {'id': 'bar_01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the accepted_units value for Supplier_D in the standard_contracted lane? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "answer = next((int(r['accepted_units']) for r in records if r['supplier_name'] == 'Supplier_D' "
                   "and r['service_lane'] == 'standard_contracted'), 0)",
  'solution_note': 'Read the single Supplier_D bar in the explicitly named standard_contracted lane.'},
 {'id': 'bar_01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is Supplier_D consistently in the top 3 for acceptance_rate across all rush lanes? (A) Yes (B) No (C) '
              'Only in two lanes (D) Data insufficient. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "rush_lanes = ['rush_expedited', 'rush_hotlist', 'rush_shortfall']\n"
                   'top3_count = 0\n'
                   'for lane in rush_lanes:\n'
                   "    lane_records = [r for r in records if r['service_lane'] == lane]\n"
                   "    sorted_by_rate = sorted(lane_records, key=lambda x: float(x['acceptance_rate']), "
                   'reverse=True)\n'
                   "    top3_names = {r['supplier_name'] for r in sorted_by_rate[:3]}\n"
                   "    if 'Supplier_D' in top3_names:\n"
                   '        top3_count += 1\n'
                   'if top3_count == 3:\n'
                   "    answer = 'A'\n"
                   'elif top3_count == 2:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: The hidden winner (Supplier_D) is designed to be top 3 in at least two rush lanes; '
                   'verification confirms robustness.'},
 {'id': 'bar_01_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'After filtering to rush_expedited, rush_hotlist, and rush_shortfall and switching to acceptance_rate, '
              "what is Supplier_K's rank when suppliers are ordered by their mean acceptance_rate across those three "
              'lanes? (A) 1st (B) 2nd–5th (C) 6th–10th (D) 11th or lower. Answer with the option letter only.',
  'solution_code': "lanes = {'rush_expedited', 'rush_hotlist', 'rush_shortfall'}\n"
                   'by_supplier = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('service_lane') or '') in lanes:\n"
                   "        supplier = str(r.get('supplier_name') or '')\n"
                   "        by_supplier.setdefault(supplier, []).append(float(r.get('acceptance_rate') or 0))\n"
                   'means = {supplier: sum(values) / len(values) for supplier, values in by_supplier.items() if '
                   'len(values) == 3}\n'
                   'ranking = sorted(means, key=lambda supplier: (-means[supplier], supplier))\n'
                   "rank = ranking.index('Supplier_K') + 1\n"
                   'if rank == 1:\n'
                   "    answer = 'A'\n"
                   'elif rank <= 5:\n'
                   "    answer = 'B'\n"
                   'elif rank <= 10:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Aggregate the three named rush-lane tooltip values to one mean per supplier before ranking; the '
                   'answer ranges are mutually exclusive.'}]



def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    """与 bar_01_data_generator 一致：优先 *_package_re.json，否则旧文件名。"""
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
    """与 package theme_spec.seed_strategy.default_seed_count 对齐。"""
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
    """bar_01_seed01.json + L01 -> bar_01_seed01_L01（与 scatter_seed01_L01 同构）。"""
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
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}

    lane_units: Dict[str, List[int]] = {}
    all_y: List[int] = []
    for r in records:
        lane = str(r.get("service_lane", ""))
        y = int(r.get("accepted_units") or 0)
        all_y.append(y)
        if lane:
            lane_units.setdefault(lane, []).append(y)

    group_mean_y = {lane: sum(vals) / len(vals) for lane, vals in lane_units.items()}
    group_counts = {lane: len(vals) for lane, vals in lane_units.items()}

    def _median(vals: List[int]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        m = sum(vals) / len(vals)
        return (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5

    group_median_y = {lane: _median(vals) for lane, vals in lane_units.items()}
    group_min_y = {lane: min(vals) for lane, vals in lane_units.items()}
    group_max_y = {lane: max(vals) for lane, vals in lane_units.items()}
    group_std_y = {lane: _std(vals) for lane, vals in lane_units.items()}

    sorted_lanes = sorted(group_mean_y, key=lambda ln: group_mean_y[ln])
    group_rank_by_mean_y_asc = {ln: i + 1 for i, ln in enumerate(sorted_lanes)}

    stage_field = "inspection_event_flag"
    stage_counts: Dict[str, int] = {}
    for r in records:
        s = str(r.get(stage_field, ""))
        stage_counts[s] = stage_counts.get(s, 0) + 1

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0
    median_all = _median(all_y) if all_y else 0.0

    x_field = str(fr.get("category_field") or fr.get("x_field") or "supplier_name")
    y_field = str(fr.get("value_field") or "accepted_units")

    return {
        "_records": records,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": mean_all,
            "median": median_all,
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "stage_counts": stage_counts,
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。
    使用单一命名空间 dict 避免生成器表达式在 locals 中找不到变量的问题。
    """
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
    """从 QA_POOL 随机抽取 n_sample 道题，执行 solution_code 得到答案，构建 QA bundle。
    stem 决定随机种子，保证同一 stem 每次抽样结果一致。
    """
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
    vl = str(sm.get("visible_leader") or "Supplier_K")
    hw = str(sm.get("hidden_winner") or "Supplier_D")
    fl = str(sm.get("failure_lane") or "rush_expedited")
    sups = sorted({str(r.get("supplier_name")) for r in records if r.get("supplier_name")})
    lanes = sorted({str(r.get("service_lane")) for r in records if r.get("service_lane")})
    n_sup, n_lane = len(sups), len(lanes)

    desc = (
        f"Grouped bar chart: {n_sup} suppliers × {n_lane} service lanes. "
        f"Y-axis switchable among accepted_units, acceptance_rate, substitute_part_rate. "
        f"Filters: all / rush / standard lanes; sort by supplier or by total. "
        f"Story roles: visible_leader={vl}, hidden_winner={hw}, failure_lane={fl}."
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


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    """B 变体：按 stem 确定性随机——随机 legend、lanes、sort、dataZoom。"""
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "service_lane")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    n = len(lanes)
    if n < 2:
        legend_selected = {lane: True for lane in lanes}
        hidden: List[str] = []
    else:
        max_hide = min(5, max(1, n - 1))
        k_hidden = rng.randint(1, max_hide)
        hidden_set = set(rng.sample(lanes, k_hidden))
        legend_selected = {lane: (lane not in hidden_set) for lane in lanes}
        hidden = sorted(hidden_set)
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct

    metric = rng.choice(["accepted_units", "acceptance_rate", "substitute_part_rate"])
    lane_choice = rng.choice(["all", "rush", "standard"])
    sort_choice = rng.choice(["supplier", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": start, "end": end, "visible_percent": vis_pct},
        "active_controls": {
            "metric": metric,
            "lanes": lane_choice,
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

    # --- A variant (original) ---
    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）---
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
    ap = argparse.ArgumentParser(description="Generate bar_01 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="输出目录")
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils 布局 id，如 L01（与 --all-layouts 互斥时优先全部）")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="对 bar 布局池（layout_utils CHART_TEMPLATE_POOL['bar']）每个 id 各生成一套 HTML/JSON",
    )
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
