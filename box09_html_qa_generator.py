#!/usr/bin/env python3
"""
从 box_09 数据 JSON 生成可交互 HTML（box09_template.html）与配套 QA JSON。

生成的 HTML 通过 window 导出与 echarts_tools.json 对齐的交互：hover、click、zoom_data、
brush_data、in_context_click、getChartState；drag_node 固定返回不支持（箱线图无节点拖拽）。

目录约定（与 Box/box_02 对齐）：
  - 输入：Box/box_09/outputs/data_json/*.json
  - 输出：Box/box_09/outputs/dataset/*.html、*.json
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
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "box09_template.html"
PACKAGE_NAME = "zzz_box_09_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_09"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "chamber": ["all", "standard_dry", "standard_humid", "humidity_crossover", "maintenance_mode"],
    "stage": ["all", "before_event_1", "in_event_1", "after_event_1"],
}


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'box_09_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the fabrication recipe yield loss data? (A) Bar chart (B) Line '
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
 {'id': 'box_09_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) yield_loss_pct (B) chamber_condition (C) '
              'fabrication_recipe (D) batch_phase. Answer with the option letter only.',
  'solution_code': "x_field = ds['field_mapping']['x_field']\n"
                   "if x_field == 'fabrication_recipe':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'yield_loss_pct':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'chamber_condition':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'fabrication_recipe' as per the field mapping in derived stats."},
 {'id': 'box_09_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Which box-plot group has the largest visible maximum value? Answer with the group name.',
  'solution_code': "gm = ds.get('group_max_y') or {}\n"
                   "answer = sorted(gm, key=lambda k: (-float(gm[k]), str(k)))[0] if gm else ''",
  'solution_note': 'Rank the visible maximum whiskers; this is an extremum/ranking question.'},
 {'id': 'box_09_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum yield loss percentage observed in the humidity_crossover chamber condition? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['humidity_crossover']\nanswer = round(max_val, 4)",
  'solution_note': 'The group-specific maximum for humidity_crossover is precomputed in derived stats.'},
 {'id': 'box_09_q05',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what is the largest yield_loss_pct value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'yield_loss_pct'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed yield_loss_pct values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_09_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Which chamber has the smallest IQR (box height)? (A) standard_dry (B) standard_humid (C) '
              'humidity_crossover (D) maintenance_mode.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "choices = ['standard_dry', 'standard_humid', 'humidity_crossover', 'maintenance_mode']\n"
                   'def _iqr_for(chamber):\n'
                   "    vals = [float(r.get('yield_loss_pct') or 0) for r in rows if str(r.get('chamber_condition') "
                   "or '') == chamber]\n"
                   'def _iqr(vals):\n'
                   '    vals = sorted(vals)\n'
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _pct(0.75) - _pct(0.25)\n'
                   'iqrs = {chamber: _iqr_for(chamber) for chamber in choices}\n'
                   'leader = min((chamber for chamber in choices if iqrs[chamber] is not None), key=lambda chamber: '
                   '(iqrs[chamber], chamber), default=None)\n'
                   'answer = '
                   "{'standard_dry':'A','standard_humid':'B','humidity_crossover':'C','maintenance_mode':'D'}.get(leader,'D')",
  'solution_note': 'Uses the template linear-interpolation quartiles for each chamber box IQR.'},
 {'id': 'box_09_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which named subset has the larger visible maximum value: (A) Recipe_Alpha (B) Recipe_Charlie (C) They '
              'are equal. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def maximum(name):\n'
                   "    values = [float(r.get('yield_loss_pct') or 0) for r in records if "
                   "str(r.get('fabrication_recipe') or '') == name]\n"
                   '    return max(values) if values else 0.0\n'
                   "a, b = maximum('Recipe_Alpha'), maximum('Recipe_Charlie')\n"
                   "answer = 'A' if a > b else ('B' if b > a else 'C')",
  'solution_note': 'Compare visible extremes for the two named subsets, rather than requesting an exact distribution '
                   'statistic.'},
 {'id': 'box_09_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Across all chamber conditions, what is the interquartile range (IQR) for Recipe_Alpha yield_loss_pct? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = sorted(float(r.get('yield_loss_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('fabrication_recipe')) == 'Recipe_Alpha')\n"
                   'def _q(p):\n'
                   '    if not vals: return 0.0\n'
                   '    k = (len(vals) - 1) * p\n'
                   '    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '    return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   'answer = round(_q(0.75) - _q(0.25), 4)',
  'solution_note': 'The scope is all Recipe_Alpha records across chamber conditions; Q1 and Q3 use the displayed '
                   'interpolation rule.'},
 {'id': 'box_09_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what is the largest yield_loss_pct value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'yield_loss_pct'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed yield_loss_pct values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_09_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'In the default chart view, what is the largest yield_loss_pct value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'yield_loss_pct'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed yield_loss_pct values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_09_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which chamber condition has the highest standard deviation in yield loss percentage? (A) standard_dry '
              '(B) standard_humid (C) humidity_crossover (D) maintenance_mode. Answer with the option letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'max_group = max(stds, key=stds.get)\n'
                   "if max_group == 'humidity_crossover':\n"
                   "    answer = 'C'\n"
                   "elif max_group == 'standard_humid':\n"
                   "    answer = 'B'\n"
                   "elif max_group == 'standard_dry':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Humidity_crossover has the highest std due to catastrophic outliers, making its distribution '
                   'highly variable.'},
 {'id': 'box_09_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'After filtering to humidity_crossover condition, which recipe has the highest maximum yield loss? (A) '
              'Recipe_Alpha (B) Recipe_Charlie (C) Recipe_Beta (D) Recipe_Delta. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('chamber_condition')) == "
                   "'humidity_crossover']\n"
                   "recipes = ['Recipe_Alpha', 'Recipe_Charlie', 'Recipe_Beta', 'Recipe_Delta']\n"
                   "maxima = {p: max((float(r.get('yield_loss_pct') or 0) for r in rows if "
                   "str(r.get('fabrication_recipe')) == p), default=float('-inf')) for p in recipes}\n"
                   'leader = sorted(recipes, key=lambda p: (-maxima[p], p))[0]\n'
                   "answer = {'Recipe_Alpha': 'A', 'Recipe_Charlie': 'B', 'Recipe_Beta': 'C', 'Recipe_Delta': "
                   "'D'}[leader]",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_09_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does Recipe_Alpha have the smallest maximum yield_loss_pct among the four listed recipes across all '
              'chamber conditions? (A) Yes (B) No (C) Cannot be determined (D) Depends on production volume. Answer '
              'with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "recipes = ['Recipe_Alpha','Recipe_Charlie','Recipe_Beta','Recipe_Delta']\n"
                   "maxima = {recipe:max((float(r.get('yield_loss_pct') or 0) for r in rows if "
                   "str(r.get('fabrication_recipe') or '') == recipe), default=None) for recipe in recipes}\n"
                   'if any(value is None for value in maxima.values()):\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'A' if abs(maxima['Recipe_Alpha'] - min(maxima.values())) < 1e-12 else 'B'",
  'solution_note': 'Defines tail risk as each recipe-level maximum and compares recipe maxima, not a raw-record '
                   'minimum.'},
 {'id': 'box_09_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does Recipe_Alpha remain the best performer when evaluated by maximum yield loss instead of median? '
              '(A) Yes (B) No (C) Only in dry conditions (D) Only before events. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "recipes = sorted({str(r.get('fabrication_recipe') or '') for r in rows if "
                   "r.get('fabrication_recipe')})\n"
                   "maxima = {p: max(float(r.get('yield_loss_pct') or 0) for r in rows if "
                   "str(r.get('fabrication_recipe')) == p) for p in recipes}\n"
                   "best = sorted(maxima, key=lambda p: (maxima[p], p))[0] if maxima else ''\n"
                   "answer = 'A' if best == 'Recipe_Alpha' else ('B' if best else 'C')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_09_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what Median is shown in the tooltip for Recipe_Alpha in the '
              'humidity_crossover series? Answer as displayed.',
  'solution_code': "vals = sorted(float(r.get('yield_loss_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('fabrication_recipe')) == 'Recipe_Alpha' and str(r.get('chamber_condition')) == "
                   "'humidity_crossover')\n"
                   'n = len(vals)\n'
                   'median = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2 if n else 0.0\n'
                   'answer = round(median, 2)',
  'solution_note': 'The default boxplot tooltip identifies Recipe_Alpha and humidity_crossover and displays their '
                   'Median to two decimal places.'},
 {'id': 'box_09_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which listed recipe has the lowest maximum yield_loss_pct across all chamber conditions? If values '
              'tie, choose the alphabetically earliest recipe name. (A) Recipe_Alpha (B) Recipe_Charlie (C) '
              'Recipe_Beta (D) Recipe_Delta. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "recipes = ['Recipe_Alpha','Recipe_Charlie','Recipe_Beta','Recipe_Delta']\n"
                   "maxima = {recipe:max((float(r.get('yield_loss_pct') or 0) for r in rows if "
                   "str(r.get('fabrication_recipe') or '') == recipe), default=None) for recipe in recipes}\n"
                   'leader = min((recipe for recipe in recipes if maxima[recipe] is not None), key=lambda '
                   'recipe:(maxima[recipe],recipe), default=None)\n'
                   'answer = '
                   "{'Recipe_Alpha':'A','Recipe_Charlie':'B','Recipe_Beta':'C','Recipe_Delta':'D'}.get(leader,'D')",
  'solution_note': 'Replaces the open-ended tail-sensitive criterion with the explicit lowest recipe-level maximum.'},
 {'id': 'box_09_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what Max is shown in the tooltip for Recipe_Alpha in the '
              'humidity_crossover series? Answer as displayed.',
  'solution_code': "vals = [float(r.get('yield_loss_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('fabrication_recipe')) == 'Recipe_Alpha' and str(r.get('chamber_condition')) == "
                   "'humidity_crossover']\n"
                   'answer = round(max(vals), 2) if vals else 0.0',
  'solution_note': 'The default boxplot tooltip identifies Recipe_Alpha and humidity_crossover and displays their '
                   'Max to two decimal places.'},
 {'id': 'box_09_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Which named subset has the larger visible maximum value: (A) Recipe_Alpha (B) Recipe_Charlie (C) They '
              'are equal. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def maximum(name):\n'
                   "    values = [float(r.get('yield_loss_pct') or 0) for r in records if "
                   "str(r.get('fabrication_recipe') or '') == name]\n"
                   '    return max(values) if values else 0.0\n'
                   "a, b = maximum('Recipe_Alpha'), maximum('Recipe_Charlie')\n"
                   "answer = 'A' if a > b else ('B' if b > a else 'C')",
  'solution_note': 'Compare visible extremes for the two named subsets, rather than requesting an exact distribution '
                   'statistic.'},
 {'id': 'box_09_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is it true that Recipe_Charlie has a higher median yield loss than Recipe_Alpha? (A) Yes (B) No (C) '
              'They are equal (D) Data insufficient. Answer with the option letter only.',
  'solution_code': 'def _median(recipe):\n'
                   "    vals = sorted(float(r.get('yield_loss_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('fabrication_recipe')) == recipe)\n"
                   '    n = len(vals)\n'
                   '    return (vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2) if n else None\n'
                   "c, a = _median('Recipe_Charlie'), _median('Recipe_Alpha')\n"
                   "answer = 'A' if c is not None and a is not None and c > a else ('C' if c is not None and a is "
                   "not None and abs(c - a) < 1e-12 else ('B' if c is not None and a is not None else 'D'))",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_09_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When sorted by maximum yield loss, does Recipe_Alpha rank first (lowest max) or last (highest max)? '
              '(A) First (B) Last (C) Middle (D) Same as median rank. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "recipes = sorted({str(r.get('fabrication_recipe') or '') for r in rows if "
                   "r.get('fabrication_recipe')})\n"
                   "maxima = {p: max(float(r.get('yield_loss_pct') or 0) for r in rows if "
                   "str(r.get('fabrication_recipe')) == p) for p in recipes}\n"
                   'ranking = sorted(recipes, key=lambda p: (maxima[p], p))\n'
                   "if 'Recipe_Alpha' not in ranking:\n"
                   "    answer = 'C'\n"
                   "elif ranking.index('Recipe_Alpha') == 0:\n"
                   "    answer = 'A'\n"
                   "elif ranking.index('Recipe_Alpha') == len(ranking) - 1:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'}]


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _filter_records_box09(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    chamber_mode: str,
    stage_mode: str,
) -> List[Dict[str, Any]]:
    fr = data.get("field_roles") or {}
    chamber_field = str(fr.get("chamber_filter_field") or fr.get("series") or "chamber_condition")
    stage_field = str(fr.get("condition") or "batch_phase")
    out = list(records)
    if chamber_mode != "all":
        out = [r for r in out if str(r.get(chamber_field)) == chamber_mode]
    if stage_mode != "all":
        out = [r for r in out if str(r.get(stage_field)) == stage_mode]
    return out


def _series_names_from_records(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    chamber_mode: str = "all",
    stage_mode: str = "all",
) -> List[str]:
    """Match box09_template: extractGrouped(filterRecords(...)).series (sorted chamber series names)."""
    fr = data.get("field_roles") or {}
    cat_f = str(fr.get("category") or fr.get("category_field") or "fabrication_recipe")
    ser_f = str(
        fr.get("series") or fr.get("group_by_field") or fr.get("chamber_filter_field") or "chamber_condition"
    )
    val_f = str(fr.get("value") or fr.get("value_field") or "yield_loss_pct")
    filtered = _filter_records_box09(records, data, chamber_mode, stage_mode)
    ser_set: set = set()
    for r in filtered:
        c = r.get(cat_f)
        s = r.get(ser_f)
        try:
            v = float(r.get(val_f) or 0)
        except (TypeError, ValueError):
            continue
        if c is None or s is None or v != v:
            continue
        ser_set.add(str(s))
    return sorted(ser_set)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly (false = hidden). Legend key count unchanged."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> dict:
    """Randomised initial display for _show variant (show-config-standardize; deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: dict = {}
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    if CONTROL_OPTIONS:
        cfg["active_controls"] = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
    # Align legend keys with template FIXED_LEGEND_SERIES (full bundle, not filter-scoped).
    series_names = _series_names_from_records(records, data, "all", "all")
    if series_names:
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
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">__ECHARTS_TOOLS_EMBED__</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文（box_09：按 chamber 分组、batch_phase 计数、flag 统计）。"""
    fr = data.get("field_roles") or {}
    group_field = str(
        fr.get("series") or fr.get("group_by_field") or fr.get("chamber_filter_field") or "chamber_condition"
    )
    value_field = str(fr.get("value") or fr.get("value_field") or "yield_loss_pct")
    cat_field = str(fr.get("category") or fr.get("category_field") or "fabrication_recipe")
    cond_field = str(fr.get("condition") or "batch_phase")

    group_vals: Dict[str, List[float]] = {}
    category_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    flag_catastrophic = 0
    flag_outlier = 0
    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(value_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        c = str(r.get(cat_field) or "")
        if c:
            category_vals.setdefault(c, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        if r.get("catastrophic_loss_flag") is True:
            flag_catastrophic += 1
        if r.get("outlier_flag") is True:
            flag_outlier += 1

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

    def _cat_iqr(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        q = statistics.quantiles(v, n=4)
        return float(q[2] - q[0])

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    group_iqr_y = {g: _cat_iqr(v) for g, v in group_vals.items()}

    category_median_y = {c: _median(v) for c, v in category_vals.items()}
    category_mean_y = {c: sum(v) / len(v) for c, v in category_vals.items()}
    category_max_y = {c: max(v) for c, v in category_vals.items()}
    category_min_y = {c: min(v) for c, v in category_vals.items()}
    category_iqr_y = {c: _cat_iqr(v) for c, v in category_vals.items()}

    return {
        "_records": records,
        "group_dimension_field": group_field,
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
        "group_iqr_y": group_iqr_y,
        "group_rank_by_mean_y_asc": rank_asc,
        "category_median_y": category_median_y,
        "category_mean_y": category_mean_y,
        "category_max_y": category_max_y,
        "category_min_y": category_min_y,
        "category_iqr_y": category_iqr_y,
        "stage_counts": stage_counts,
        "flag_counts": {
            "catastrophic_loss_flag": flag_catastrophic,
            "outlier_flag": flag_outlier,
        },
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "statistics": statistics, "math": math}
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
    if not pkg.get("chart_type"):
        pkg = {**pkg, "chart_type": data.get("chart_type", CHART_TYPE)}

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
            "Generate box_09 HTML + QA JSON (box09_template.html). "
            "HTML exposes echarts_tools hooks: hover/click/zoom_data/brush_data/in_context_click; "
            "drag_node is unsupported for box plots."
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
