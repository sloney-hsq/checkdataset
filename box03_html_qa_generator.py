#!/usr/bin/env python3
"""
从 box_03 数据 JSON 生成可交互 HTML（box03_template.html）与配套 QA JSON。

目录约定（与 box_06 一致）：
  - 输入：Box/box_03/outputs/data_json/*.json（建议 stem 为 box_03_seedNN）
  - 输出：Box/box_03/outputs/dataset/{stem}_{layout}.html|.json 及 _show 变体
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
TEMPLATE_NAME = "box03_template.html"
PACKAGE_NAME = "zzz_box_03_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_03"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "cluster": ["all", "north_atlantic", "pacific_east", "mediterranean", "asian_corridor"],
    "metric": ["daily_rate", "rate_range"],
}
CLUSTER_SERIES_ORDER = ["north_atlantic", "pacific_east", "mediterranean", "asian_corridor"]

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'box_03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the shipping rate data? (A) Line chart (B) Bar chart (C) Box plot '
              '(D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'box')\n"
                   "if chart_type == 'box':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'box' in the package specification."},
 {'id': 'box_03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) daily_rate (B) route_cluster (C) route_id (D) '
              'observation_date. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['category']\n"
                   "if x_field == 'route_id':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'daily_rate':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'route_cluster':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'route_id' as per the raw_field_roles in derived stats."},
 {'id': 'box_03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum visible daily_rate value in the north_atlantic box-plot group? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('north_atlantic', 0.0)), 4)",
  'solution_note': 'Read the maximum whisker/visible extreme for the named north_atlantic group; this is an extremum '
                   'question.'},
 {'id': 'box_03_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum daily_rate observed in the entire dataset? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "answer = round(ds['y_global']['max'], 4)",
  'solution_note': 'The global maximum value of daily_rate is provided in y_global stats.'},
 {'id': 'box_03_q05',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what is the largest daily_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'daily_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed daily_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_03_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Which route cluster reaches the highest maximum daily rate (top of the whisker range)? (A) '
              'north_atlantic (B) pacific_east (C) mediterranean (D) asian_corridor (E) Cannot be determined.',
  'solution_code': "gmax = ds.get('group_max_y') or {}\n"
                   "letters = {'north_atlantic': 'A', 'pacific_east': 'B', 'mediterranean': 'C', 'asian_corridor': "
                   "'D'}\n"
                   "clusters = ['north_atlantic', 'pacific_east', 'mediterranean', 'asian_corridor']\n"
                   'present = {c: gmax[c] for c in clusters if c in gmax}\n'
                   'if not present:\n'
                   "    answer = 'E'\n"
                   'else:\n'
                   '    mx = max(present.values())\n'
                   '    top = [k for k, v in present.items() if v == mx]\n'
                   "    answer = 'E' if len(top) != 1 else letters.get(top[0], 'E')",
  'solution_note': 'Visual proxy for top of range: argmax group_max_y per cluster; ties yield E.'},
 {'id': 'box_03_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest daily_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'daily_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed daily_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_03_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the maximum visible daily_rate value in the asian_corridor box-plot group? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('asian_corridor', 0.0)), 4)",
  'solution_note': 'Read the maximum whisker/visible extreme for the named asian_corridor group; this is an extremum '
                   'question.'},
 {'id': 'box_03_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what is the largest daily_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'daily_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed daily_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_03_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the interquartile range (IQR) of daily_rate for route R03? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "r03_vals = [r['daily_rate'] for r in records if r['route_id'] == 'R03']\n"
                   'if not r03_vals:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    sorted_vals = sorted(r03_vals)\n'
                   '    n = len(sorted_vals)\n'
                   '    q1_idx = int(0.25 * (n - 1))\n'
                   '    q3_idx = int(0.75 * (n - 1))\n'
                   '    q1 = sorted_vals[q1_idx]\n'
                   '    q3 = sorted_vals[q3_idx]\n'
                   '    iqr_val = q3 - q1\n'
                   '    answer = round(iqr_val, 4)',
  'solution_note': 'Compute IQR manually from R03 records; feasible within interaction budget due to single route '
                   'focus.'},
 {'id': 'box_03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which route cluster has the highest group mean daily_rate? (A) north_atlantic (B) pacific_east (C) '
              'mediterranean (D) asian_corridor. Answer with the option letter only.',
  'solution_code': "means = ds['group_mean_y']\n"
                   'best = max(means, key=means.get)\n'
                   "if best == 'north_atlantic':\n"
                   "    answer = 'A'\n"
                   "elif best == 'pacific_east':\n"
                   "    answer = 'B'\n"
                   "elif best == 'mediterranean':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Identify cluster with max mean using precomputed group_mean_y.'},
 {'id': 'box_03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Does the pacific_east cluster have a higher group median daily_rate than the mediterranean cluster? (A) '
              'Yes (B) No (C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "pacific_med = ds['group_median_y']['pacific_east']\n"
                   "med_med = ds['group_median_y']['mediterranean']\n"
                   'if pacific_med > med_med:\n'
                   "    answer = 'A'\n"
                   'elif pacific_med < med_med:\n'
                   "    answer = 'B'\n"
                   'elif pacific_med == med_med:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare precomputed group medians for two clusters.'},
 {'id': 'box_03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does R03 have the unique lowest IQR of daily_rate among all routes? (A) Yes (B) No (C) It ties for '
              'lowest (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def iqr(v):\n'
                   ' s=sorted(v); n=len(s)\n'
                   ' if not n:return None\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   'by={}\n'
                   "for x in ds.get('_records',[]): by.setdefault(str(x.get('route_id') or "
                   "''),[]).append(float(x.get('daily_rate') or 0))\n"
                   'sp={k:iqr(v) for k,v in by.items() if v}\n'
                   "if not sp or 'R03' not in sp: answer='D'\n"
                   'else:\n'
                   " low=min(sp.values()); leaders={k for k,v in sp.items() if abs(v-low)<1e-12}; answer='A' if "
                   "leaders=={'R03'} else ('C' if 'R03' in leaders else 'B')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest daily_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'daily_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed daily_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_03_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest daily_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'daily_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed daily_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_03_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "Are both R14 and R19 IQRs more than twice R03's IQR, while all three route medians are within 10 of one "
              'another? (A) Yes (B) No (C) Data unavailable (D) Equal IQRs. Answer with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   'def iqr(v):\n'
                   ' s=sorted(v); n=len(s)\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   "by={k:[] for k in ['R03','R14','R19']}\n"
                   "for x in ds.get('_records',[]):\n"
                   " k=str(x.get('route_id') or '');\n"
                   " if k in by: by[k].append(float(x.get('daily_rate') or 0))\n"
                   "if not all(by.values()): answer='C'\n"
                   'else:\n'
                   ' m={k:med(v) for k,v in by.items()}; w={k:iqr(v) for k,v in by.items()}\n'
                   " answer='D' if w['R03']==w['R14']==w['R19'] else ('A' if w['R14']>2*w['R03'] and "
                   "w['R19']>2*w['R03'] and max(m.values())-min(m.values())<=10 else 'B')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest daily_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'daily_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed daily_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Which route has the larger visible daily_rate maximum: (A) R14 (B) R03 (C) They are equal. Answer with '
              'the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def mx(route):\n'
                   "    values = [float(r.get('daily_rate') or 0) for r in records if str(r.get('route_id') or '') == "
                   'route]\n'
                   '    return max(values) if values else 0.0\n'
                   "a, b = mx('R14'), mx('R03')\n"
                   "answer = 'A' if a > b else ('B' if b > a else 'C')",
  'solution_note': 'Compare the two named route extremes.'},
 {'id': 'box_03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the route with the highest median daily_rate also the most volatile? (A) Yes (B) No (C) Volatility '
              'cannot be measured (D) Only if measured by range. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   '# Find route with highest median\n'
                   'route_medians = {}\n'
                   "for rid in [f'R{i:02d}' for i in range(1, 29)]:\n"
                   "    vals = [r['daily_rate'] for r in records if r['route_id'] == rid]\n"
                   '    if vals:\n'
                   '        route_medians[rid] = sorted(vals)[len(vals)//2]\n'
                   '\n'
                   'max_median_route = max(route_medians, key=route_medians.get)\n'
                   '\n'
                   '# Compute IQR for that route and compare to others\n'
                   'max_iqr = 0\n'
                   "most_volatile = ''\n"
                   "for rid in [f'R{i:02d}' for i in range(1, 29)]:\n"
                   "    vals = [r['daily_rate'] for r in records if r['route_id'] == rid]\n"
                   '    if not vals:\n'
                   '        continue\n'
                   '    s = sorted(vals)\n'
                   '    n = len(s)\n'
                   '    q1 = s[int(0.25 * (n - 1))]\n'
                   '    q3 = s[int(0.75 * (n - 1))]\n'
                   '    iqr_val = q3 - q1\n'
                   '    if iqr_val > max_iqr:\n'
                   '        max_iqr = iqr_val\n'
                   '        most_volatile = rid\n'
                   '\n'
                   'if max_median_route == most_volatile:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: R05 has the highest median but is not the most volatile; R19 or R14 have higher spread.'},
 {'id': 'box_03_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'For route R19, what is the IQR of daily_rate using the Q1 and Q3 values displayed in its boxplot '
              'tooltip? Answer rounded to 2 decimal places.',
  'solution_code': "vals = sorted(float(r.get('daily_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('route_id') or '') == 'R19')\n"
                   'def _pct(p):\n'
                   '    if not vals:\n'
                   '        return 0.0\n'
                   '    if len(vals) == 1:\n'
                   '        return vals[0]\n'
                   '    k = (len(vals) - 1) * p\n'
                   '    lo = int(k)\n'
                   '    hi = min(lo + 1, len(vals) - 1)\n'
                   '    return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   'q1_display = round(_pct(0.25), 2)\n'
                   'q3_display = round(_pct(0.75), 2)\n'
                   'answer = round(q3_display - q1_display, 2)',
  'solution_note': 'R19 is a visible route label, and its tooltip supplies Q1 and Q3 directly; hidden outlier counts '
                   'and story metadata are not used.'}]



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _series_order_from_data(data: Dict[str, Any]) -> List[str]:
    so = data.get("series_order")
    if isinstance(so, list) and so:
        return [str(x) for x in so]
    return list(CLUSTER_SERIES_ORDER)


def _series_names_for_show(records: List[Dict[str, Any]], data: Dict[str, Any]) -> List[str]:
    return _series_order_from_data(data)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (false = hidden)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> dict:
    rng = random.Random(_deterministic_seed(stem))
    cfg: dict = {}
    series_names = _series_names_for_show(records, data)
    cfg["legend_selected"] = _random_legend_hide(series_names, rng)
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    active: Dict[str, str] = {}
    if CONTROL_OPTIONS:
        active = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
        cfg["active_controls"] = active
        if "metric" in active:
            cfg["metric_field"] = active["metric"]
    return cfg


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    pl = data.get("payload") or {}
    pr = pl.get("records")
    tr = data.get("records")
    if isinstance(tr, list) and len(tr) > 0:
        return tr
    if isinstance(pr, list) and len(pr) > 0:
        return pr
    if isinstance(tr, list):
        return tr
    if isinstance(pr, list):
        return pr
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
    """与 Bar/batch_render_bar_html.build_demo_payload 一致：合并 data 顶层（除 payload/records/layout），再写入 records 与当前 layout。"""
    out = {k: v for k, v in data.items() if k not in ("payload", "records", "layout")}
    fr = data.get("field_roles") or {}
    if layout_id:
        layout = dict(get_layout_payload(layout_id, CHART_TYPE))
        layout["layout_id"] = layout_id
    else:
        existing = data.get("layout")
        if isinstance(existing, dict) and existing:
            layout = dict(existing)
        else:
            layout = {}
    out["records"] = records
    out["payload"] = {"kind": "tabular", "records": records}
    out["field_roles"] = fr
    out["layout"] = layout
    out["layout_id"] = layout_id if layout_id else (layout.get("layout_id") if isinstance(layout, dict) else None)
    out["theme_id"] = data.get("theme_id", THEME_SLUG)
    out["chart_type"] = data.get("chart_type", CHART_TYPE)
    out["chart_slug"] = data.get("chart_slug", THEME_SLUG)
    out["instance_id"] = data.get("instance_id")
    out["seed_id"] = data.get("seed_id")
    out["scenario_mode"] = data.get("scenario_mode")
    out["story_metadata"] = data.get("story_metadata")
    out["variation_profile"] = data.get("variation_profile")
    out["configuration"] = data.get("configuration")
    if "series_order" not in out or not out["series_order"]:
        so = _series_order_from_data(data)
        if so:
            out["series_order"] = so
    return out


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
    te = tools_embed.strip() if isinstance(tools_embed, str) else tools_embed
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">[]</script>',
        f'<script type="application/json" id="echarts-tools-embed">{te}</script>',
    )
    out = out.replace("__ECHARTS_TOOLS_EMBED__", te)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or fr.get("series") or "route_cluster")
    value_field = str(
        fr.get("value") or fr.get("value_field") or (fr.get("y_axis_fields") or [""])[0] or "daily_rate"
    )
    cat_field = str(fr.get("category") or fr.get("category_field") or fr.get("x_axis_field") or "route_id")
    cond_field = str(fr.get("condition") or "route_cluster")

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    outlier_count = 0
    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(value_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        if r.get("outlier_flag") is True:
            outlier_count += 1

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

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)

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
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "scenario_mode": str(data.get("scenario_mode") or ""),
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "category_axis_field": cat_field,
        "flag_counts": {"outlier_flag": outlier_count},
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。"""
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

    # --- A variant ---
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）---
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    pkg.setdefault("chart_type", CHART_TYPE)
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
            "Generate box_03 HTML + QA JSON (box03_template.html). "
            "Template exposes window.hover/click/zoom_data/brush_data/in_context_click/getChartState; "
            "drag_node returns a fixed not-supported string (no Sankey-style dragging)."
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
