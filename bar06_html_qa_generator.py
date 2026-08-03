#!/usr/bin/env python3
"""
从 bar 数据 JSON 生成可交互 HTML（bar06_template.html）与配套 QA JSON。
输出命名对齐 AAA_Demo_Large/scatter：bar_06_seed01_L01.html / bar_06_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
数据条数与 bar_06_data_generator / package（默认 zzz_bar_06_package_re.json）的 default_seed_count（10 条 seed）一致。
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "bar06_template.html"
PACKAGE_RE = "zzz_bar_06_package_re.json"
PACKAGE_LEGACY = "zzz_bar_06_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_06"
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
QA_POOL: List[Dict[str, str]] = [{'id': 'bar_06_q01',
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
 {'id': 'bar_06_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the y-axis? (A) meal_plan_id (B) residence_cluster (C) active_subscriptions '
              '(D) renewal_rate. Answer with the option letter only.',
  'solution_code': "y_field = ds['field_mapping']['y_field']\n"
                   "if y_field == 'active_subscriptions':\n"
                   "    answer = 'C'\n"
                   "elif y_field == 'meal_plan_id':\n"
                   "    answer = 'A'\n"
                   "elif y_field == 'residence_cluster':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The y-axis encodes 'active_subscriptions' as per the field mapping derived from the seed data."},
 {'id': 'bar_06_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'For the legend series **north tower a** (cluster key north_tower_a), with **Active subscriptions** '
              'selected, what is the mean **Active subscriptions** value for meal plans FlexMax, SmartPlate, '
              'BudgetBasic, PremiumPlus, EcoChoice, and AthleteFuel?',
  'solution_code': "fr = ds['raw_field_roles']\n"
                   "gf = str(fr.get('group_by_field') or '')\n"
                   "cf = str(fr.get('category_field') or '')\n"
                   "vf = str(fr.get('value_field') or '')\n"
                   "plans = ['FlexMax', 'SmartPlate', 'BudgetBasic', 'PremiumPlus', 'EcoChoice', 'AthleteFuel']\n"
                   'vals = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get(gf) or '') != 'north_tower_a':\n"
                   '        continue\n'
                   "    if str(r.get(cf) or '') not in plans:\n"
                   '        continue\n'
                   '    vals.append(float(r.get(vf) or 0))\n'
                   'answer = round(sum(vals) / len(vals), 4) if vals else round(0.0, 4)',
  'solution_note': 'Mean of value_field over six named meal plans in north_tower_a only; matches one legend series and '
                   'a fixed 6-point window.'},
 {'id': 'bar_06_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum value of active_subscriptions observed in any record? Answer as an integer.',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = int(round(max_val))",
  'solution_note': 'The global maximum is precomputed in y_global and corresponds to the tallest bar in the chart.'},
 {'id': 'bar_06_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the 6 north_tower_a bars at FlexMax, SmartPlate, BudgetBasic, PremiumPlus, EcoChoice, '
              'AthleteFuel, what proportion are in mid_relaunch? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "items = {'FlexMax', 'SmartPlate', 'BudgetBasic', 'PremiumPlus', 'EcoChoice', 'AthleteFuel'}\n"
                   "rows = [r for r in records if str(r.get('residence_cluster') or '') == 'north_tower_a' and "
                   "str(r.get('meal_plan_id') or '') in items]\n"
                   "answer = round(sum(1 for r in rows if str(r.get('relaunch_phase') or '') == 'mid_relaunch') / "
                   'len(rows), 4) if rows else 0.0',
  'solution_note': 'Use exactly the 6 named north_tower_a tooltip records and their relaunch_phase labels.'},
 {'id': 'bar_06_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many distinct residence clusters are present in the dataset? Answer as an integer.',
  'solution_code': "cluster_count = len(ds['group_counts'])\nanswer = cluster_count",
  'solution_note': 'The group_counts dictionary keys represent all distinct residence clusters.'},
 {'id': 'bar_06_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In **central quad east** (cluster key central_quad_east), with **Active subscriptions** selected, what '
              'is FlexMax minus SmartPlate (same metric)?',
  'solution_code': "fr = ds['raw_field_roles']\n"
                   "gf = str(fr.get('group_by_field') or '')\n"
                   "cf = str(fr.get('category_field') or '')\n"
                   "vf = str(fr.get('value_field') or '')\n"
                   'vals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get(gf) or '') != 'central_quad_east':\n"
                   '        continue\n'
                   "    p = str(r.get(cf) or '')\n"
                   "    if p in ('FlexMax', 'SmartPlate'):\n"
                   '        vals[p] = float(r.get(vf) or 0)\n'
                   "answer = round(vals.get('FlexMax', 0.0) - vals.get('SmartPlate', 0.0), 4)",
  'solution_note': 'Single-cluster pairwise difference on the default value_field; one legend series and two named '
                   'categories.'},
 {'id': 'bar_06_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the range (max minus min) of active_subscriptions within the 'west_complex_beta' cluster? "
              'Answer as an integer.',
  'solution_code': "max_val = ds['group_max_y']['west_complex_beta']\n"
                   "min_val = ds['group_min_y']['west_complex_beta']\n"
                   'range_val = max_val - min_val\n'
                   'answer = int(round(range_val))',
  'solution_note': 'The range is computed from precomputed group-wise min and max values.'},
 {'id': 'bar_06_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "In the 'north_tower_a' cluster, what is the minimum active_subscriptions value? Answer as an integer.",
  'solution_code': "min_val = ds['group_min_y']['north_tower_a']\nanswer = int(round(min_val))",
  'solution_note': 'The group_min_y statistic provides the smallest subscription count in the specified cluster.'},
 {'id': 'bar_06_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the active_subscriptions value for FlexMax in the south_hall_2 legend series? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('active_subscriptions') or 0) for r in records if "
                   "str(r.get('residence_cluster') or '') == 'south_hall_2' and str(r.get('meal_plan_id') or '') == "
                   "'FlexMax'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: FlexMax in south_hall_2.'},
 {'id': 'bar_06_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among central_quad_east, north_tower_b, west_complex_beta, and south_hall_1, which residence cluster '
              'has the highest mean active_subscriptions? (A) central_quad_east (B) north_tower_b (C) '
              'west_complex_beta (D) south_hall_1. Answer with the option letter only.',
  'solution_code': 'choices = '
                   "{'central_quad_east':'A','north_tower_b':'B','west_complex_beta':'C','south_hall_1':'D'}\n"
                   'values={k:[] for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('residence_cluster') or '')\n"
                   "    if k in values: values[k].append(float(x.get('active_subscriptions') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in values.items() if v}\n'
                   'answer=choices[max(means,key=means.get)]',
  'solution_note': 'Compare only the four named residence clusters; each option has an explicit mapping.'},
 {'id': 'bar_06_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Across all residence clusters, how often does FlexMax have higher active_subscriptions than SmartPlate? '
              '(A) Every cluster (B) No cluster (C) Data is insufficient (D) Some but not every cluster. Answer with '
              'the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "clusters=sorted({str(x.get('residence_cluster') or '') for x in rows if "
                   "x.get('residence_cluster')})\n"
                   'wins=[]\n'
                   'for cluster in clusters:\n'
                   "    vals={str(x.get('meal_plan_id') or ''):float(x.get('active_subscriptions') or 0) for x in rows "
                   "if str(x.get('residence_cluster') or '')==cluster}\n"
                   "    if 'FlexMax' not in vals or 'SmartPlate' not in vals:\n"
                   '        wins=[]; break\n'
                   "    wins.append(vals['FlexMax']>vals['SmartPlate'])\n"
                   "if not wins: answer='C'\n"
                   "elif all(wins): answer='A'\n"
                   "elif not any(wins): answer='B'\n"
                   "else: answer='D'",
  'solution_note': 'The four outcomes are now mutually exclusive: all, none, missing data, or a proper subset.'},
 {'id': 'bar_06_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Across all residence clusters, does FlexMax have the lowest mean waste_cost_per_subscriber? (A) Yes (B) '
              'No (C) Data is insufficient (D) It ties for lowest. Answer with the option letter only.',
  'solution_code': 'by_plan={}\n'
                   "for x in ds.get('_records',[]): by_plan.setdefault(str(x.get('meal_plan_id') or "
                   "''),[]).append(float(x.get('waste_cost_per_subscriber') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in by_plan.items() if k and v}\n'
                   "if 'FlexMax' not in means: answer='C'\n"
                   'else:\n'
                   '    low=min(means.values()); leaders={k for k,v in means.items() if abs(v-low)<1e-12}\n'
                   "    answer='A' if leaders=={'FlexMax'} else ('D' if 'FlexMax' in leaders else 'B')",
  'solution_note': 'The question now defines the cross-cluster aggregation and gives ties their own option.'},
 {'id': 'bar_06_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In how many residence clusters does SmartPlate have a higher renewal_rate than FlexMax? Answer as an '
              'integer.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "clusters={str(x.get('residence_cluster') or '') for x in rows if x.get('residence_cluster')}\n"
                   'count=0\n'
                   'for cluster in clusters:\n'
                   "    vals={str(x.get('meal_plan_id') or ''):float(x.get('renewal_rate') or 0) for x in rows if "
                   "str(x.get('residence_cluster') or '')==cluster}\n"
                   "    if 'SmartPlate' in vals and 'FlexMax' in vals and vals['SmartPlate']>vals['FlexMax']: "
                   'count+=1\n'
                   'answer=count',
  'solution_note': 'Return the direct count instead of overlapping yes/no/some/never options.'},
 {'id': 'bar_06_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Does FlexMax have the highest total active_subscriptions, a higher mean waste_cost_per_subscriber, and '
              'a lower mean renewal_rate than all other meal plans combined? (A) Yes (B) No (C) Data is insufficient '
              '(D) Its renewal-rate mean is equal to the peer mean. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "flex=[x for x in rows if str(x.get('meal_plan_id') or '')=='FlexMax']; peer=[x for x in rows if "
                   "str(x.get('meal_plan_id') or '')!='FlexMax']\n"
                   'by_plan={}\n'
                   "for x in rows: by_plan[str(x.get('meal_plan_id') or '')]=by_plan.get(str(x.get('meal_plan_id') or "
                   "''),0)+float(x.get('active_subscriptions') or 0)\n"
                   "if not flex or not peer or 'FlexMax' not in by_plan: answer='C'\n"
                   'else:\n'
                   "    waste=sum(float(x.get('waste_cost_per_subscriber') or 0) for x in flex)/len(flex); "
                   "peer_waste=sum(float(x.get('waste_cost_per_subscriber') or 0) for x in peer)/len(peer)\n"
                   "    renewal=sum(float(x.get('renewal_rate') or 0) for x in flex)/len(flex); "
                   "peer_renewal=sum(float(x.get('renewal_rate') or 0) for x in peer)/len(peer)\n"
                   "    if abs(renewal-peer_renewal)<1e-12: answer='D'\n"
                   "    elif by_plan['FlexMax']==max(by_plan.values()) and waste>peer_waste and renewal<peer_renewal: "
                   "answer='A'\n"
                   "    else: answer='B'",
  'solution_note': 'Both named poor-performance metrics and their comparison baselines are now explicit.'},
 {'id': 'bar_06_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the north_tower_a legend series, which meal plan has the lower waste_cost_per_subscriber: FlexMax or '
              'SmartPlate? (A) FlexMax (B) SmartPlate (C) They are equal (D) Data unavailable. Answer with the option '
              'letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _waste(plan):\n'
                   "    hit = next((r for r in rows if str(r.get('residence_cluster')) == 'north_tower_a' and "
                   "str(r.get('meal_plan_id')) == plan), None)\n"
                   "    return round(float(hit.get('waste_cost_per_subscriber')), 2) if hit and "
                   "hit.get('waste_cost_per_subscriber') is not None else None\n"
                   "flex = _waste('FlexMax')\n"
                   "smart = _waste('SmartPlate')\n"
                   'if flex is None or smart is None:\n'
                   "    answer = 'D'\n"
                   'elif flex < smart:\n'
                   "    answer = 'A'\n"
                   'elif smart < flex:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare two tooltip-visible waste_cost_per_subscriber values in the named north_tower_a series; no '
                   'hidden winner metadata is used.'},
 {'id': 'bar_06_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "In the 'north_tower_a' cluster, what is the waste_cost_per_subscriber for 'FlexMax'? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'records = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('meal_plan_id') == 'FlexMax' and r.get('residence_cluster') == 'north_tower_a':\n"
                   '        records.append(r)\n'
                   'if records:\n'
                   "    val = float(records[0].get('waste_cost_per_subscriber', 0))\n"
                   '    answer = round(val, 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Trap: Although not directly in ds stats, this value is fixed by generator rules (>14.0); the '
                   'record must be retrieved from _records.'},
 {'id': 'bar_06_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the renewal_rate for 'SmartPlate' in the 'north_tower_b' cluster? Answer as a decimal rounded "
              'to 4 places (e.g. 0.1234).',
  'solution_code': 'records = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('meal_plan_id') == 'SmartPlate' and r.get('residence_cluster') == 'north_tower_b':\n"
                   '        records.append(r)\n'
                   'if records:\n'
                   "    val = float(records[0].get('renewal_rate', 0))\n"
                   '    answer = round(val, 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Trap: SmartPlate’s renewal rate is consistently above 0.78; this specific value must be extracted '
                   'from the raw records.'},
 {'id': 'bar_06_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "In south_hall_1, how does FlexMax's churn_rate rank among meal plans? (A) Highest, including a tie for "
              'highest (B) Neither highest nor lowest (C) Data is unavailable (D) Lowest but not highest. Answer with '
              'the option letter only.',
  'solution_code': "rates={str(x.get('meal_plan_id') or ''):float(x.get('churn_rate') or 0) for x in "
                   "ds.get('_records',[]) if str(x.get('residence_cluster') or '')=='south_hall_1'}\n"
                   "if 'FlexMax' not in rates: answer='C'\n"
                   "elif abs(rates['FlexMax']-max(rates.values()))<1e-12: answer='A'\n"
                   "elif abs(rates['FlexMax']-min(rates.values()))<1e-12: answer='D'\n"
                   "else: answer='B'",
  'solution_note': 'The answer classes no longer overlap between not-highest and lowest.'},
 {'id': 'bar_06_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'After switching to waste_cost_per_subscriber, does SmartPlate rank better than FlexMax in '
              'north_tower_b? (A) Yes (B) No (C) They are equal (D) Data unavailable. Answer with the option letter '
              'only.',
  'solution_code': "vals={str(x.get('meal_plan_id') or ''):float(x.get('waste_cost_per_subscriber') or 0) for x in "
                   "ds.get('_records',[]) if str(x.get('residence_cluster') or '')=='north_tower_b'}\n"
                   "if 'SmartPlate' not in vals or 'FlexMax' not in vals: answer='D'\n"
                   "elif abs(vals['SmartPlate']-vals['FlexMax'])<1e-12: answer='C'\n"
                   "elif vals['SmartPlate']<vals['FlexMax']: answer='A'\n"
                   "else: answer='B'",
  'solution_note': 'All four stated comparison branches are implemented.'}]



def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    """与 bar_06_data_generator 一致：优先 *_package_re.json，否则旧文件名。"""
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
    """bar_06_seed01.json + L01 -> bar_06_seed01_L01（与 scatter_seed01_L01 同构）。"""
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
    """构建 QA_POOL solution_code 所需的 ds 执行上下文（field_roles 驱动分组/类目/数值列）。"""
    fr = data.get("field_roles") or {}
    grp = str(fr.get("group_by_field") or "")
    val_field = str(fr.get("value_field") or "")
    cat_field = str(fr.get("category_field") or "")

    def _num(v: Any) -> float:
        if v is None:
            return 0.0
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    def _median_f(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    for r in records:
        gkey = str(r.get(grp) or "")
        yv = _num(r.get(val_field))
        all_y.append(yv)
        if gkey:
            group_vals.setdefault(gkey, []).append(yv)

    group_mean_y = {k: sum(v) / len(v) for k, v in group_vals.items()}
    group_counts = {k: len(v) for k, v in group_vals.items()}
    group_median_y = {k: _median_f(v) for k, v in group_vals.items()}
    group_min_y = {k: min(v) if v else 0.0 for k, v in group_vals.items()}
    group_max_y = {k: max(v) if v else 0.0 for k, v in group_vals.items()}
    group_std_y = {k: (statistics.pstdev(v) if len(v) > 1 else 0.0) for k, v in group_vals.items()}
    group_rank_by_mean_y_desc = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)
    rank_asc_order = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k])
    group_rank_by_mean_y_asc = {g: i + 1 for i, g in enumerate(rank_asc_order)}

    phase_f = ""
    if records:
        phase_keys = [str(k) for k in records[0].keys() if str(k).endswith("_phase")]
        if len(phase_keys) == 1:
            phase_f = phase_keys[0]

    stage_counts: Dict[str, int] = {}
    if phase_f:
        for r in records:
            ph = str(r.get(phase_f) or "")
            if ph:
                stage_counts[ph] = stage_counts.get(ph, 0) + 1

    y_max = max(all_y) if all_y else 0.0
    y_min = min(all_y) if all_y else 0.0
    y_mean = sum(all_y) / len(all_y) if all_y else 0.0
    y_median = _median_f(all_y)

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": val_field},
        "y_global": {"max": y_max, "min": y_min, "mean": y_mean, "median": y_median},
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 注入同一命名空间，返回 answer。"""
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
    stem 决定随机种子，保证同一 stem 每次抽样一致。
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

    fr = data.get("field_roles") or {}
    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")
    cat_f = str(fr.get("category_field") or "")
    grp_f = str(fr.get("group_by_field") or "")
    cats = sorted({str(r.get(cat_f)) for r in records if r.get(cat_f)})
    groups = sorted({str(r.get(grp_f)) for r in records if r.get(grp_f)})
    metrics = fr.get("metrics") or []

    desc = (
        f"Grouped bar chart ({THEME_SLUG}): {len(cats)} meal plans × {len(groups)} residence clusters. "
        f"Metrics: {', '.join(str(m) for m in metrics)}. "
        f"Story roles: visible_leader={vl}, hidden_winner={hw}."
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
            "getChartState",
        ],
        "qa_pairs": qa_pairs,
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


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    """B 变体：按 stem 确定性随机——随机 legend、分组筛选、sort、dataZoom。"""
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    n = len(lanes)
    if n < 2:
        legend_selected = {lane: True for lane in lanes}
        hidden: List[str] = []
    else:
        legend_selected = _random_legend_hide(lanes, rng)
        hidden = sorted([lane for lane, on in legend_selected.items() if not on])
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    # Bar x-axis dataZoom: start in [0,35], end in [start+30, 100]
    vis_pct = rng.randint(15, 100)
    start_pct = rng.randint(0, 100 - vis_pct)
    end_pct = start_pct + vis_pct

    metrics = list(fr.get("metrics") or [])
    if not metrics:
        metrics = ["active_subscriptions"]
    metric = rng.choice(metrics)
    band_choice = rng.choice(["all", "north", "west"])
    sort_choice = rng.choice(["class", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": start_pct, "end": end_pct, "visible_percent": vis_pct},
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
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}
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
    ap = argparse.ArgumentParser(description="Generate bar_06 HTML + QA JSON into outputs/dataset")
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
