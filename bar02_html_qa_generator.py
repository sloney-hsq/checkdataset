#!/usr/bin/env python3
"""
从 bar_02 数据 JSON 生成可交互 HTML（bar02_template.html）与配套 QA JSON。
输出命名：bar_02_seed01_L01.html / bar_02_seed01_L01.json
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
TEMPLATE_NAME = "bar02_template.html"
PACKAGE_RE = "zzz_bar_02_package_re.json"
PACKAGE_LEGACY = "zzz_bar_02_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_02"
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
QA_POOL: List[Dict[str, str]] = [{'id': 'bar_02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed in the visualization? (A) Line chart (B) Scatter plot (C) Bar chart (D) '
              'Pie chart. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type') or ds.get('chart_type') or 'bar'\n"
                   "if chart_type == 'bar':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'bar' in the package specification."},
 {'id': 'bar_02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the y-axis of the default view? (A) food_sales_per_occupied_seat (B) '
              'occupied_seats (C) food_sales (D) seat_capacity. Answer with the option letter only.',
  'solution_code': "y_field = ds['field_mapping']['y_field']\n"
                   "if y_field == 'food_sales':\n"
                   "    answer = 'C'\n"
                   "elif y_field == 'food_sales_per_occupied_seat':\n"
                   "    answer = 'A'\n"
                   "elif y_field == 'occupied_seats':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The y-axis encodes 'food_sales' as per the field mapping in derived stats."},
 {'id': 'bar_02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the food_sales value for Premium_Sleeper_A in the commuter_morning route band? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('service_class') == 'Premium_Sleeper_A' and r.get('route_band') == "
                   "'commuter_morning':\n"
                   "        answer = int(r['food_sales'])\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0',
  'solution_note': 'Retrieves the exact food_sales value for the specified service class and route band from the '
                   'records.'},
 {'id': 'bar_02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum food_sales value across all records? Answer as an integer.',
  'solution_code': "answer = int(ds['y_global']['max'])",
  'solution_note': 'Uses the precomputed global maximum of food_sales from derived stats.'},
 {'id': 'bar_02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Use the regional_day legend series. Among exactly these eight service classes—Business_Premier_A, '
              'Business_Premier_B, Business_Premier_C, Business_Premier_D, Business_Premier_E, Business_Premier_F, '
              'Business_Premier_G, and Business_Premier_H—what proportion have tooltip phase post_policy? Answer as a '
              'decimal.',
  'solution_code': "want = {'Business_Premier_A', 'Business_Premier_B', 'Business_Premier_C', 'Business_Premier_D', "
                   "'Business_Premier_E', 'Business_Premier_F', 'Business_Premier_G', 'Business_Premier_H'}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('route_band') or '') == 'regional_day' and "
                   "str(r.get('service_class') or '') in want]\n"
                   "post = sum(1 for r in rows if str(r.get('trip_phase_policy') or '') == 'post_policy')\n"
                   'answer = round(post / len(rows), 4) if len(rows) == 8 else 0.0',
  'solution_note': 'Exactly eight named bars in one visible legend series; the tooltip exposes the phase for each '
                   'bar.'},
 {'id': 'bar_02_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many distinct route bands are present in the dataset? Answer as an integer.',
  'solution_code': "answer = len(ds['group_counts'])",
  'solution_note': 'Counts the number of keys in group_counts, which correspond to distinct route bands.'},
 {'id': 'bar_02_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'After switching to food_sales_per_occupied_seat, what is the value for Express_Standard_A in the '
              'commuter_morning route band? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('service_class') == 'Express_Standard_A' and r.get('route_band') == "
                   "'commuter_morning':\n"
                   "        answer = round(float(r['food_sales_per_occupied_seat']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Retrieves the normalized efficiency metric for the specified entity after metric switch.'},
 {'id': 'bar_02_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Use the default Food sales (total) metric. In the regional day legend series, what is the mean across '
              'exactly these eight service classes: Business_Premier_A, Business_Premier_B, Business_Premier_C, '
              'Business_Premier_D, Business_Premier_E, Business_Premier_F, Business_Premier_G, and Business_Premier_H?',
  'solution_code': "want = {'Business_Premier_A', 'Business_Premier_B', 'Business_Premier_C', 'Business_Premier_D', "
                   "'Business_Premier_E', 'Business_Premier_F', 'Business_Premier_G', 'Business_Premier_H'}\n"
                   "vals = [float(r.get('food_sales') or 0) for r in ds.get('_records', []) if str(r.get('route_band') "
                   "or '') == 'regional_day' and str(r.get('service_class') or '') in want]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0\n',
  'solution_note': 'One named legend series and eight named categories; exactly eight tooltip values are averaged.'},
 {'id': 'bar_02_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum food_sales value in the commuter_evening route band? Answer as an integer.',
  'solution_code': "min_val = ds['group_min_y'].get('commuter_evening', 0)\nanswer = int(min_val)",
  'solution_note': 'Uses the precomputed group minimum for the specified route band.'},
 {'id': 'bar_02_q10',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Use the default Food sales (total) metric and the overnight_short legend series. What is the median '
              'across exactly these eight service classes: Business_Premier_A, Business_Premier_B, Business_Premier_C, '
              'Business_Premier_D, Business_Premier_E, Business_Premier_F, Business_Premier_G, and Business_Premier_H? '
              'Answer as a number.',
  'solution_code': 'import statistics\n'
                   "want = {'Business_Premier_A', 'Business_Premier_B', 'Business_Premier_C', 'Business_Premier_D', "
                   "'Business_Premier_E', 'Business_Premier_F', 'Business_Premier_G', 'Business_Premier_H'}\n"
                   "vals = [float(r.get('food_sales') or 0) for r in ds.get('_records', []) if str(r.get('route_band') "
                   "or '') == 'overnight_short' and str(r.get('service_class') or '') in want]\n"
                   'answer = round(float(statistics.median(vals)), 2) if len(vals) == 8 else 0.0\n',
  'solution_note': 'Exactly eight named bars in the overnight_short series; the median is computed only from their '
                   'visible Food sales values.'},
 {'id': 'bar_02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among commuter_morning, overnight_short, seasonal_tourist, and regional_day, which route band has the '
              'highest mean food_sales? (A) commuter_morning (B) overnight_short (C) seasonal_tourist (D) '
              'regional_day. Answer with the option letter only.',
  'solution_code': "choices = {'commuter_morning': 'A', 'overnight_short': 'B', 'seasonal_tourist': 'C', "
                   "'regional_day': 'D'}\n"
                   'values = {band: [] for band in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    band = str(r.get('route_band') or '')\n"
                   '    if band in values:\n'
                   "        values[band].append(float(r.get('food_sales') or 0))\n"
                   'means = {band: sum(rows) / len(rows) for band, rows in values.items() if rows}\n'
                   'leader = max(means, key=means.get)\n'
                   'answer = choices[leader]',
  'solution_note': 'Compare the mean food_sales values only for the four route bands named by the options.'},
 {'id': 'bar_02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default view, does Premium_Sleeper_A have higher food_sales than Express_Standard_A in the '
              'overnight_long route band? (A) Yes (B) No (C) Cannot be determined (D) They are equal. Answer with the '
              'option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'ps_val = 0\n'
                   'es_val = 0\n'
                   'for r in records:\n'
                   "    if r.get('route_band') == 'overnight_long':\n"
                   "        if r.get('service_class') == 'Premium_Sleeper_A':\n"
                   "            ps_val = r['food_sales']\n"
                   "        elif r.get('service_class') == 'Express_Standard_A':\n"
                   "            es_val = r['food_sales']\n"
                   'if ps_val > es_val:\n'
                   "    answer = 'A'\n"
                   'elif ps_val < es_val:\n'
                   "    answer = 'B'\n"
                   'elif ps_val == es_val:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compares food_sales values of two specific service classes within the same route band.'},
 {'id': 'bar_02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The title states that the revenue champion disappears after seat-normalized comparison. Is '
              'Premium_Sleeper_A still the top performer under food_sales_per_occupied_seat in the commuter_morning '
              'route band? (A) Yes (B) No (C) Cannot be determined (D) Only in some cases. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "commuter_records = [r for r in records if r.get('route_band') == 'commuter_morning']\n"
                   'if not commuter_records:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    best = max(commuter_records, key=lambda x: x['food_sales_per_occupied_seat'])\n"
                   "    if best.get('service_class') == 'Premium_Sleeper_A':\n"
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'Trap: Premium_Sleeper_A leads in raw sales but loses to Express_Standard_A in efficiency for '
                   'commuter routes.'},
 {'id': 'bar_02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does Express_Standard_A outperform Premium_Sleeper_A in food_sales_per_occupied_seat in the '
              'regional_day route band? (A) Yes (B) No (C) Cannot be determined (D) They tie. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'ps_val = 0\n'
                   'es_val = 0\n'
                   'for r in records:\n'
                   "    if r.get('route_band') == 'regional_day':\n"
                   "        if r.get('service_class') == 'Premium_Sleeper_A':\n"
                   "            ps_val = r['food_sales_per_occupied_seat']\n"
                   "        elif r.get('service_class') == 'Express_Standard_A':\n"
                   "            es_val = r['food_sales_per_occupied_seat']\n"
                   'if es_val > ps_val:\n'
                   "    answer = 'A'\n"
                   'elif es_val < ps_val:\n'
                   "    answer = 'B'\n"
                   'elif es_val == ps_val:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: The aggregate view suggests Premium Sleeper dominance, but Express Standard wins on '
                   'efficiency in regional bands.'},
 {'id': 'bar_02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'After excluding overnight route bands, does Premium_Sleeper_A have the highest total food_sales? (A) '
              'Yes (B) No (C) Data is insufficient (D) It ties for first. Answer with the option letter only.',
  'solution_code': "records = [r for r in ds.get('_records', []) if str(r.get('route_band') or '') not in "
                   "{'overnight_long', 'overnight_short'}]\n"
                   'totals = {}\n'
                   'for r in records:\n'
                   "    service_class = str(r.get('service_class') or '')\n"
                   "    totals[service_class] = totals.get(service_class, 0.0) + float(r.get('food_sales') or 0)\n"
                   "if not totals or 'Premium_Sleeper_A' not in totals:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   '    top = max(totals.values())\n'
                   '    leaders = {service_class for service_class, total in totals.items() if abs(total - top) < '
                   '1e-12}\n'
                   "    if 'Premium_Sleeper_A' not in leaders:\n"
                   "        answer = 'B'\n"
                   '    elif len(leaders) > 1:\n'
                   "        answer = 'D'\n"
                   '    else:\n'
                   "        answer = 'A'",
  'solution_note': 'The comparison is exactly the stated overnight exclusion; the former uncomputed seasonal-tourist '
                   'counterfactual is removed.'},
 {'id': 'bar_02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Across all route-band records, does the same service class lead both in total food_sales and in mean '
              'food_sales_per_occupied_seat? (A) Yes (B) No (C) Data is insufficient (D) There is a tie for first in '
              'at least one ranking. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'totals, efficiencies = {}, {}\n'
                   'for r in records:\n'
                   "    service_class = str(r.get('service_class') or '')\n"
                   '    if not service_class:\n'
                   '        continue\n'
                   "    totals[service_class] = totals.get(service_class, 0.0) + float(r.get('food_sales') or 0)\n"
                   "    efficiencies.setdefault(service_class, []).append(float(r.get('food_sales_per_occupied_seat') "
                   'or 0))\n'
                   'means = {service_class: sum(values) / len(values) for service_class, values in '
                   'efficiencies.items() if values}\n'
                   'if not totals or not means:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    total_best = max(totals.values())\n'
                   '    mean_best = max(means.values())\n'
                   '    total_leaders = {service_class for service_class, value in totals.items() if abs(value - '
                   'total_best) < 1e-12}\n'
                   '    mean_leaders = {service_class for service_class, value in means.items() if abs(value - '
                   'mean_best) < 1e-12}\n'
                   '    if len(total_leaders) != 1 or len(mean_leaders) != 1:\n'
                   "        answer = 'D'\n"
                   '    else:\n'
                   "        answer = 'A' if total_leaders == mean_leaders else 'B'",
  'solution_note': 'The question now explicitly defines the efficiency aggregation as the arithmetic mean of '
                   'route-band records and handles ties.'},
 {'id': 'bar_02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Set the Metric control to Per occupied seat. What Food sales per occupied seat value is shown for '
              'Express_Standard_A in the commuter_evening legend series? Answer to 2 decimal places.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('service_class') or '') == "
                   "'Express_Standard_A' and str(r.get('route_band') or '') == 'commuter_evening']\n"
                   "answer = round(float(rows[0].get('food_sales_per_occupied_seat') or 0), 2) if len(rows) == 1 else "
                   '0.0',
  'solution_note': 'One explicitly named bar; both the service class and commuter_evening series are visible in the '
                   'chart and tooltip.'},
 {'id': 'bar_02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the rank of Premium_Sleeper_A by food_sales in the regional_weekend route band? (Assume rank 1 '
              'is highest.) Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "regional_weekend_records = [r for r in records if r.get('route_band') == 'regional_weekend']\n"
                   "sorted_records = sorted(regional_weekend_records, key=lambda x: x['food_sales'], reverse=True)\n"
                   'rank = 1\n'
                   'for r in sorted_records:\n'
                   "    if r.get('service_class') == 'Premium_Sleeper_A':\n"
                   '        answer = rank\n'
                   '        break\n'
                   '    rank += 1\n'
                   'else:\n'
                   '    answer = len(sorted_records) + 1',
  'solution_note': 'Computes the rank of Premium_Sleeper_A within a specific route band by sorting food_sales values.'},
 {'id': 'bar_02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Set the Metric control to Per occupied seat. In the commuter_evening legend series, does '
              'Express_Standard_A have a higher Food sales per occupied seat value than Premium_Sleeper_A? (A) Yes (B) '
              'No (C) They are equal. Answer with the option letter only.',
  'solution_code': "vals = {str(r.get('service_class') or ''): float(r.get('food_sales_per_occupied_seat') or 0) for r "
                   "in ds.get('_records', []) if str(r.get('route_band') or '') == 'commuter_evening' and "
                   "str(r.get('service_class') or '') in {'Express_Standard_A', 'Premium_Sleeper_A'}}\n"
                   "a, b = vals.get('Express_Standard_A'), vals.get('Premium_Sleeper_A')\n"
                   "answer = 'A' if a is not None and b is not None and a > b else ('B' if a is not None and b is not "
                   "None and a < b else 'C')",
  'solution_note': 'Two explicitly named bars in one visible legend series; no hidden-winner metadata is used.'},
 {'id': 'bar_02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In how many route bands does Express_Standard_A have a higher food_sales_per_occupied_seat than '
              'Premium_Sleeper_A? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'by_band = {}\n'
                   'for r in records:\n'
                   "    band = str(r.get('route_band') or '')\n"
                   "    service_class = str(r.get('service_class') or '')\n"
                   "    if service_class in {'Express_Standard_A', 'Premium_Sleeper_A'}:\n"
                   "        by_band.setdefault(band, {})[service_class] = float(r.get('food_sales_per_occupied_seat') "
                   'or 0)\n'
                   "answer = sum(1 for values in by_band.values() if 'Express_Standard_A' in values and "
                   "'Premium_Sleeper_A' in values and values['Express_Standard_A'] > values['Premium_Sleeper_A'])",
  'solution_note': 'Return the direct count rather than incorrectly mapping every count outside 4–6 to the option for '
                   '7.'}]

# Keep UI-answerable replacements co-located with the runtime pool: no story metadata
# or hidden winner label is needed for either question below.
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
    """QA_POOL solution_code context for bar_02 (route_band × service_class, food_sales)."""
    fr = data.get("field_roles") or {}
    gb = str(fr.get("group_by_field") or "route_band")
    y_key = str(fr.get("value_field") or "food_sales")
    stage_key = "trip_phase_policy"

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

    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": sum(all_y) / len(all_y) if all_y else 0.0,
    }

    cat_f = str(fr.get("category_field") or "service_class")
    vf = str(fr.get("value_field") or "food_sales")

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_f, "y_field": vf},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_std_y": group_std_y,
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
    n_rec = len(records)
    desc = (
        f"Rail food revenue bar chart: service_class × route_band ({n_rec} cells). "
        f"Default metric food_sales vs food_sales_per_occupied_seat; trip_phase_policy context. "
        f"Story: visible_leader={vl}, hidden_efficiency={hw}."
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
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "route_band")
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

    # Bar theme has x-axis slider + inside dataZoom; integer % per show-config-standardize
    dz_vis_pct = rng.randint(15, 100)
    dz_start = rng.randint(0, 100 - dz_vis_pct)
    dz_end = dz_start + dz_vis_pct

    metric = rng.choice(["food_sales", "food_sales_per_occupied_seat"])
    band_choice = rng.choice(["all", "overnight", "commuter_regional"])
    sort_choice = rng.choice(["class", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": dz_start, "end": dz_end, "visible_percent": dz_vis_pct},
        "metric_field": metric,
        "active_controls": {
            "metric": metric,
            "bands": band_choice,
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
    ap = argparse.ArgumentParser(description="Generate bar_02 HTML + QA JSON into outputs/dataset")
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
