#!/usr/bin/env python3
"""
从 bar 数据 JSON 生成可交互 HTML（bar07_template.html）与配套 QA JSON。
输出命名对齐 AAA_Demo_Large/scatter：bar_07_seed01_L01.html / bar_07_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
数据条数与 bar_07_data_generator / package（默认 zzz_bar_07_package_re.json）的 default_seed_count（10 条 seed）一致。
"""

from __future__ import annotations

import argparse
import copy
from collections import defaultdict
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
TEMPLATE_NAME = "bar07_template.html"
PACKAGE_RE = "zzz_bar_07_package_re.json"
PACKAGE_LEGACY = "zzz_bar_07_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_07"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# 内容与 bar07_qa.json 同步；solution_code 由 eval_solution_code() 执行，上下文 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [{'id': 'bar_07_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Scatter plot  (D) Pie chart. Answer '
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
 {'id': 'bar_07_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the y-axis? (A) route_class  (B) temperature_band  (C) completed_deliveries  '
              '(D) damage_free_rate. Answer with the option letter only.',
  'solution_code': "y_field = ds['field_mapping']['y_field']\n"
                   "if y_field == 'route_class':\n"
                   "    answer = 'A'\n"
                   "elif y_field == 'temperature_band':\n"
                   "    answer = 'B'\n"
                   "elif y_field == 'completed_deliveries':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The y-axis encodes 'completed_deliveries' as per the field mapping in derived stats."},
 {'id': 'bar_07_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum value of completed_deliveries across all records? Answer as an integer.',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = int(max_val)",
  'solution_note': 'The global maximum of completed_deliveries is directly available in derived stats.'},
 {'id': 'bar_07_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the 6 ambient bars at Route_A, Route_B, Route_C, Route_D, Route_E, Route_F, what proportion are '
              'in post_switch? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "items = {'Route_A', 'Route_B', 'Route_C', 'Route_D', 'Route_E', 'Route_F'}\n"
                   "rows = [r for r in records if str(r.get('temperature_band') or '') == 'ambient' and "
                   "str(r.get('route_class') or '') in items]\n"
                   "answer = round(sum(1 for r in rows if str(r.get('packaging_phase') or '') == 'post_switch') / "
                   'len(rows), 4) if rows else 0.0',
  'solution_note': 'Use exactly the 6 named ambient tooltip records and their packaging_phase labels.'},
 {'id': 'bar_07_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum completed_deliveries value in the frozen_urgent temperature band? Answer as an '
              'integer.',
  'solution_code': "min_val = ds['group_min_y']['frozen_urgent']\nanswer = int(min_val)",
  'solution_note': 'The group-specific minimum for frozen_urgent is precomputed in derived stats.'},
 {'id': 'bar_07_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'Use the ambient legend series only. What is the mean Completed deliveries for Route_A, Route_B, '
              'Route_C, Route_D, Route_E, and Route_F?',
  'solution_code': "want = {'Route_A', 'Route_B', 'Route_C', 'Route_D', 'Route_E', 'Route_F'}\n"
                   "fr = ds.get('raw_field_roles') or {}\n"
                   "gf, cf, vf = fr.get('group_by_field'), fr.get('category_field'), fr.get('value_field')\n"
                   "vals = [float(r.get(vf) or 0) for r in ds.get('_records', []) if str(r.get(gf) or '') == 'ambient' "
                   "and str(r.get(cf) or '') in want]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 6 else 0.0',
  'solution_note': 'One named legend series and six named route classes; exactly six tooltip values are averaged.'},
 {'id': 'bar_07_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the completed_deliveries value for Route_A in the ambient legend series? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('completed_deliveries') or 0) for r in records if "
                   "str(r.get('temperature_band') or '') == 'ambient' and str(r.get('route_class') or '') == "
                   "'Route_A'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Route_A in ambient.'},
 {'id': 'bar_07_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the completed_deliveries value for Route_A in the chilled_priority legend series? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('completed_deliveries') or 0) for r in records if "
                   "str(r.get('temperature_band') or '') == 'chilled_priority' and str(r.get('route_class') or '') == "
                   "'Route_A'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Route_A in chilled_priority.'},
 {'id': 'bar_07_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Using **Completed deliveries**, take Route_A, Route_B, Route_C, and Route_D in the **ambient** legend '
              'series and the same four route classes in the **refrigerated** legend series. What is the mean of the '
              'ambient four bars minus the mean of the refrigerated four bars?',
  'solution_code': "want = {'Route_A', 'Route_B', 'Route_C', 'Route_D'}\n"
                   "fr = ds.get('raw_field_roles') or {}\n"
                   "gf, cf, vf = fr.get('group_by_field'), fr.get('category_field'), fr.get('value_field')\n"
                   "vals = {'ambient': [], 'refrigerated': []}\n"
                   "for r in ds.get('_records', []):\n"
                   "    band, cat = str(r.get(gf) or ''), str(r.get(cf) or '')\n"
                   '    if band in vals and cat in want:\n'
                   '        vals[band].append(float(r.get(vf) or 0))\n'
                   "answer = round(sum(vals['ambient']) / 4 - sum(vals['refrigerated']) / 4, 4) if "
                   "len(vals['ambient']) == 4 and len(vals['refrigerated']) == 4 else 0.0",
  'solution_note': 'Exactly four named bars in each of two named legend series (eight tooltip values total).'},
 {'id': 'bar_07_q10',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'For **completed_deliveries**, is the mean bar height pooled across all route classes in **ambient** '
              'strictly greater than that in **frozen**? (A) Yes  (B) No  (C) They are equal  (D) Cannot be determined '
              '(missing band in aggregates).',
  'solution_code': "gm = ds.get('group_mean_y') or {}\n"
                   "if 'ambient' not in gm or 'frozen' not in gm:\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    a = float(gm['ambient'])\n"
                   "    f = float(gm['frozen'])\n"
                   '    if a > f:\n'
                   "        answer = 'A'\n"
                   '    elif a < f:\n'
                   "        answer = 'B'\n"
                   '    else:\n'
                   "        answer = 'C'",
  'solution_note': 'Compare two precomputed band means; no multi-band hover sweep required.'},
 {'id': 'bar_07_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Among ambient, ambient_express, frozen_urgent, and deep_freeze, which temperature band has the highest '
              'mean completed_deliveries? (A) ambient (B) ambient_express (C) frozen_urgent (D) deep_freeze. Answer '
              'with the option letter only.',
  'solution_code': "choices={'ambient':'A','ambient_express':'B','frozen_urgent':'C','deep_freeze':'D'}\n"
                   'values={k:[] for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('temperature_band') or '')\n"
                   "    if k in values: values[k].append(float(x.get('completed_deliveries') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in values.items() if v}\n'
                   'answer=choices[max(means,key=means.get)]',
  'solution_note': 'Compare only the four named temperature bands.'},
 {'id': 'bar_07_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Does the ambient temperature band have a higher mean completed_deliveries than the frozen_urgent band? '
              '(A) Yes  (B) No  (C) Cannot be determined  (D) They are equal. Answer with the option letter only.',
  'solution_code': "mean_ambient = ds['group_mean_y']['ambient']\n"
                   "mean_frozen_urgent = ds['group_mean_y']['frozen_urgent']\n"
                   'if mean_ambient > mean_frozen_urgent:\n'
                   "    answer = 'A'\n"
                   'elif mean_ambient < mean_frozen_urgent:\n'
                   "    answer = 'B'\n"
                   'elif mean_ambient == mean_frozen_urgent:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare the precomputed means of two temperature bands directly.'},
 {'id': 'bar_07_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The chart title states that one route type leads on deliveries but loses on damage-free performance. Is '
              'Urban Loop the route class that fits this description? (A) Yes  (B) No  (C) Cannot be determined  (D) '
              'Only in some temperature bands. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'delivery, damage = {}, {}\n'
                   'for r in rows:\n'
                   "    route = str(r.get('route_class') or '')\n"
                   "    delivery.setdefault(route, []).append(float(r.get('completed_deliveries') or 0))\n"
                   "    damage.setdefault(route, []).append(float(r.get('damage_free_rate') or 0))\n"
                   'dmean = {k: sum(v) / len(v) for k, v in delivery.items() if v}\n'
                   'rmean = {k: sum(v) / len(v) for k, v in damage.items() if v}\n'
                   "if 'Urban Loop' not in dmean or 'Urban Loop' not in rmean:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    leads_volume = abs(dmean['Urban Loop'] - max(dmean.values())) < 1e-12\n"
                   "    loses_quality = rmean['Urban Loop'] < max(rmean.values())\n"
                   "    answer = 'A' if leads_volume and loses_quality else 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'bar_07_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view ranked by completed_deliveries, Urban Loop appears strongest. Does Rural Relay '
              'outperform Urban Loop on damage_free_rate in every temperature band? (A) Yes  (B) No  (C) Cannot be '
              'determined  (D) Only in frozen bands. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "bands = sorted({str(r.get('temperature_band') or '') for r in rows if r.get('temperature_band')})\n"
                   'def _rate(band, route):\n'
                   "    hit = next((r for r in rows if str(r.get('temperature_band')) == band and "
                   "str(r.get('route_class')) == route), None)\n"
                   "    return float(hit.get('damage_free_rate') or 0) if hit else None\n"
                   "pairs = [(_rate(b, 'Rural Relay'), _rate(b, 'Urban Loop')) for b in bands]\n"
                   'if not pairs or any(a is None or b is None for a, b in pairs):\n'
                   "    answer = 'C'\n"
                   'elif all(a > b for a, b in pairs):\n'
                   "    answer = 'A'\n"
                   "elif all(a > b for band, (a, b) in zip(bands, pairs) if 'frozen' in band) and any(a <= b for band, "
                   "(a, b) in zip(bands, pairs) if 'frozen' not in band):\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'bar_07_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'After switching to damage_free_rate, among Urban Loop, Rural Relay, Route_A, and Frozen Express, which '
              'route class has the highest mean value? (A) Urban Loop (B) Rural Relay (C) Route_A (D) Frozen Express. '
              'Answer with the option letter only.',
  'solution_code': "choices={'Urban Loop':'A','Rural Relay':'B','Route_A':'C','Frozen Express':'D'}\n"
                   'values={k:[] for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('route_class') or '')\n"
                   "    if k in values: values[k].append(float(x.get('damage_free_rate') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in values.items() if v}\n'
                   'answer=choices[max(means,key=means.get)]',
  'solution_note': 'An unlisted route can no longer be misreported as Route_A.'},
 {'id': 'bar_07_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "When route classes are ordered by mean damage_free_rate, what is Urban Loop's rank? (A) 1st (B) 4th or "
              'lower (C) 2nd (D) 3rd. Answer with the option letter only.',
  'solution_code': 'by_route={}\n'
                   "for x in ds.get('_records',[]): by_route.setdefault(str(x.get('route_class') or "
                   "''),[]).append(float(x.get('damage_free_rate') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in by_route.items() if k and v}\n'
                   "order=sorted(means,key=lambda k:(-means[k],k)); rank=order.index('Urban Loop')+1\n"
                   "answer='A' if rank==1 else ('C' if rank==2 else ('D' if rank==3 else 'B'))",
  'solution_note': "The previously undefined 'lower tier' is replaced by an exact rank range."},
 {'id': 'bar_07_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'With the Damage-free rate metric selected and the Frozen focus filter active, which route class has the '
              'higher displayed damage-free rate in the frozen_urgent band? (A) Rural Relay (B) Urban Loop (C) They '
              'are equal. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('temperature_band') or '') == "
                   "'frozen_urgent' and str(r.get('route_class') or '') in {'Rural Relay', 'Urban Loop'}]\n"
                   "vals = {str(r.get('route_class')): float(r.get('damage_free_rate') or 0) for r in rows}\n"
                   "a, b = vals.get('Rural Relay'), vals.get('Urban Loop')\n"
                   "answer = 'A' if a is not None and b is not None and a > b else ('B' if a is not None and b is not "
                   "None and b > a else 'C')",
  'solution_note': 'Two explicitly named route-class tooltips in one visible temperature band; no file order or hidden '
                   'constraints.'},
 {'id': 'bar_07_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many temperature bands show a reversal where Rural Relay outperforms Urban Loop on '
              'damage_free_rate? Answer as an integer.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "bands = sorted({str(r.get('temperature_band') or '') for r in rows if r.get('temperature_band')})\n"
                   'count = 0\n'
                   'for band in bands:\n'
                   "    rural = next((float(r.get('damage_free_rate') or 0) for r in rows if "
                   "str(r.get('temperature_band')) == band and str(r.get('route_class')) == 'Rural Relay'), None)\n"
                   "    urban = next((float(r.get('damage_free_rate') or 0) for r in rows if "
                   "str(r.get('temperature_band')) == band and str(r.get('route_class')) == 'Urban Loop'), None)\n"
                   '    if rural is not None and urban is not None and rural > urban:\n'
                   '        count += 1\n'
                   'answer = count',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'bar_07_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "With the Damage-free rate metric selected and the Frozen focus filter active, is Urban Loop's displayed "
              'damage-free rate in the frozen_urgent band below 80%? (A) Yes (B) No (C) No such displayed record. '
              'Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('temperature_band') or '') == "
                   "'frozen_urgent' and str(r.get('route_class') or '') == 'Urban Loop']\n"
                   "v = float(rows[0].get('damage_free_rate') or 0) if len(rows) == 1 else None\n"
                   "answer = 'A' if v is not None and v < 0.80 else ('B' if v is not None else 'C')",
  'solution_note': 'One explicitly named visible route-class tooltip; no file order or data-constraint lookup.'},
 {'id': 'bar_07_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'After switching to damage_free_rate, which listed route class has the highest mean rate? (A) Urban Loop '
              '(B) Rural Relay (C) Metro Link (D) Express Freight. Answer with the option letter only.',
  'solution_code': "opts={'Urban Loop':'A','Rural Relay':'B','Metro Link':'C','Express Freight':'D'}; by={k:[] for k "
                   'in opts}\n'
                   "for r in ds.get('_records', []):\n"
                   " k=str(r.get('route_class') or '');\n"
                   " if k in by: by[k].append(float(r.get('damage_free_rate') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in by.items() if v}; answer=opts[max(means,key=means.get)] if means '
                   "else 'A'",
  'solution_note': "Recomputed only from ds['_records'] using visible fields and the scope stated in the question."}]
def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    """与 bar_07_data_generator 一致：优先 *_package_re.json，否则旧文件名。"""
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
    """bar_07_seed01.json + L01 -> bar_07_seed01_L01（与 scatter_seed01_L01 同构）。"""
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
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">[]</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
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

    def _stdev_sample(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        return float(statistics.stdev(vals))

    def _percentile_linear(vals: List[float], p: float) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n == 1:
            return float(s[0])
        pos = p * (n - 1)
        lo = int(pos)
        hi = min(lo + 1, n - 1)
        frac = pos - lo
        return float(s[lo] + frac * (s[hi] - s[lo]))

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
    group_std_y = {k: _stdev_sample(v) for k, v in group_vals.items()}

    cat_totals_v: Dict[str, float] = {}
    cat_dmg_by_route: Dict[str, List[float]] = {}
    for r in records:
        if not isinstance(r, dict):
            continue
        ck = str(r.get(cat_field) or "").strip()
        if not ck:
            continue
        cat_totals_v[ck] = cat_totals_v.get(ck, 0.0) + _num(r.get(val_field))
        cat_dmg_by_route.setdefault(ck, []).append(_num(r.get("damage_free_rate")))

    def _lex_min_among_max(totals: Dict[str, float]) -> str:
        if not totals:
            return ""
        mx = max(totals.values())
        return min(k for k, v in totals.items() if abs(v - mx) < 1e-9)

    volume_leader_route = _lex_min_among_max(cat_totals_v)
    cat_mean_dmg = {k: sum(vs) / len(vs) for k, vs in cat_dmg_by_route.items() if vs}
    quality_mean_leader_route = _lex_min_among_max(cat_mean_dmg)

    stage_counts: Dict[str, int] = {}
    for r in records:
        if not isinstance(r, dict):
            continue
        for k, v in r.items():
            if isinstance(k, str) and k.endswith("_phase"):
                ph = str(v or "").strip()
                if ph:
                    stage_counts[ph] = stage_counts.get(ph, 0) + 1

    y_max = max(all_y) if all_y else 0.0
    y_min = min(all_y) if all_y else 0.0
    y_mean = sum(all_y) / len(all_y) if all_y else 0.0
    y_median = _median_f(all_y)
    y_p90 = _percentile_linear(all_y, 0.9)
    group_rank_by_mean_y_desc = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)
    asc_order = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k])
    group_rank_by_mean_y_asc = {name: idx + 1 for idx, name in enumerate(asc_order)}

    def _h_vs_v_damage_q14() -> str:
        """QA bar_07_q14: band-wise H vs V on damage_free_rate; same logic as former inline solution."""
        frozen_ty = frozenset({"frozen", "frozen_urgent", "deep_freeze"})
        canon = (
            "ambient",
            "chilled",
            "frozen",
            "refrigerated",
            "deep_freeze",
            "ambient_express",
            "chilled_priority",
            "frozen_urgent",
        )
        gf_l = str(fr.get("group_by_field") or "")
        cf_l = str(fr.get("category_field") or "")
        dmg_f = "damage_free_rate"
        v_route = str(volume_leader_route or "").strip()
        h_route = str(quality_mean_leader_route or "").strip()

        def _mean_route(recs: List[Dict[str, Any]], band: str, route: str) -> float | None:
            xs: List[float] = []
            for r in recs:
                if not isinstance(r, dict):
                    continue
                if str(r.get(gf_l) or "").strip() != band:
                    continue
                if str(r.get(cf_l) or "").strip() != route:
                    continue
                try:
                    xs.append(float(r.get(dmg_f)))
                except (TypeError, ValueError):
                    continue
            if not xs:
                return None
            return sum(xs) / len(xs)

        bands = sorted(
            {
                str(r.get(gf_l) or "").strip()
                for r in records
                if isinstance(r, dict) and str(r.get(gf_l) or "").strip()
            }
            & set(canon)
        )
        if not bands or not gf_l or not cf_l or not v_route or not h_route:
            return "C"
        pairs: List[Tuple[str, bool]] = []
        missing = False
        for b in bands:
            h_m = _mean_route(records, b, h_route)
            v_m = _mean_route(records, b, v_route)
            if h_m is None or v_m is None:
                missing = True
                break
            pairs.append((b, h_m > v_m))
        if missing:
            return "C"
        if all(ok for _, ok in pairs):
            return "A"
        has_frozen = any(b in frozen_ty for b, _ in pairs)
        has_non_frozen = any(b not in frozen_ty for b, _ in pairs)
        frozen_ok = all(ok for b, ok in pairs if b in frozen_ty)
        non_frozen_fail = any(not ok for b, ok in pairs if b not in frozen_ty)
        if has_frozen and has_non_frozen and frozen_ok and non_frozen_fail:
            return "D"
        return "B"

    h_vs_v_damage_q14 = _h_vs_v_damage_q14()

    def _reversal_rr_gt_ul_damage_band_count() -> int:
        """按 band 比较 quality_mean_leader_route 与 volume_leader_route 的 damage_free_rate 组内均值。"""
        v_route = str(volume_leader_route or "").strip()
        h_route = str(quality_mean_leader_route or "").strip()
        gf = str(fr.get("group_by_field") or "")
        cf = str(fr.get("category_field") or "")
        dmg_f = "damage_free_rate"
        if not gf or not cf or not v_route or not h_route:
            return 0
        bucket: Dict[Tuple[str, str], List[float]] = {}
        for r in records:
            if not isinstance(r, dict):
                continue
            b = str(r.get(gf) or "").strip()
            rt = str(r.get(cf) or "").strip()
            if not b or not rt:
                continue
            bucket.setdefault((b, rt), []).append(_num(r.get(dmg_f)))

        def _mean(xs: List[float]) -> float | None:
            if not xs:
                return None
            return sum(xs) / len(xs)

        bands = {b for (b, _) in bucket.keys()}
        n_rev = 0
        for b in bands:
            hm = _mean(bucket.get((b, h_route), []))
            vm = _mean(bucket.get((b, v_route), []))
            if hm is not None and vm is not None and hm > vm:
                n_rev += 1
        return n_rev

    reversal_rr_gt_ul_damage_band_count = _reversal_rr_gt_ul_damage_band_count()

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": val_field},
        "y_global": {"max": y_max, "min": y_min, "mean": y_mean, "median": y_median, "p90": y_p90},
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "stage_counts": stage_counts,
        "reversal_rr_gt_ul_damage_band_count": reversal_rr_gt_ul_damage_band_count,
        "h_vs_v_damage_q14": h_vs_v_damage_q14,
        "volume_leader_route": volume_leader_route,
        "quality_mean_leader_route": quality_mean_leader_route,
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。
    使用单一命名空间 dict 避免生成器表达式在 locals 中找不到变量的问题。
    """
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "statistics": statistics}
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
        f"Grouped bar chart ({THEME_SLUG}): {len(cats)} categories × {len(groups)} groups. "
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
            "drag_node",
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
    """B 变体：按 stem 确定性随机——legend 隐藏 1~5、分组筛选、sort、dataZoom（有则随机）。"""
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    legend_selected = _random_legend_hide(lanes, rng)
    hidden = sorted([lane for lane, on in legend_selected.items() if not on])
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    # Bar 主题含 x 轴 slider+inside dataZoom —— 随机窗口（整数百分比）
    start = rng.randint(0, 35)
    end = min(100, rng.randint(start + 30, 100))

    metrics = list(fr.get("metrics") or [])
    if not metrics:
        metrics = ["completed_deliveries", "damage_free_rate"]
    metric = str(rng.choice(metrics))
    band_choice = rng.choice(["all", "frozen_focus", "stable_lane"])
    sort_choice = rng.choice(["class", "value_desc"])
    vis_pct = end - start

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": start, "end": end, "visible_percent": vis_pct},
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
    ap = argparse.ArgumentParser(description="Generate bar_07 HTML + QA JSON into outputs/dataset")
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


# Keep the formal, visibility-safe QA source synchronized with the live pool.
# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
