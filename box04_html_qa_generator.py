#!/usr/bin/env python3
"""
从 box_04 数据 JSON 生成可交互 HTML（box04_template.html）与配套 QA JSON。

目录约定（与 box_06 一致）：
  - 输入：Box/box_04/outputs/data_json/*.json（建议 stem 为 box_04_seedNN）
  - 输出：Box/box_04/outputs/dataset/{stem}_{layout}.html|.json 及 _show 变体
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
TEMPLATE_NAME = "box04_template.html"
PACKAGE_NAME = "zzz_box_04_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_04"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "phase": ["all", "early", "mid", "late"],
    "metric": ["intraday_price_change", "extreme_flag"],
}

SESSION_QUARTER_ORDER: Tuple[str, ...] = ("q1", "q2", "q3", "q4")

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'box_04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the intraday price change distributions across trading sessions? '
              '(A) Bar chart (B) Line chart (C) Box plot (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'box')\n"
                   "if chart_type == 'box':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'box' in the package specification."},
 {'id': 'box_04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) rally_phase (B) session_quarter (C) session_id '
              '(D) trading_day. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['category']\n"
                   "if x_field == 'session_id':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'rally_phase':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'session_quarter':\n"
                   "    answer = 'B'\n"
                   "elif x_field == 'trading_day':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The x-axis encodes 'session_id' as per the raw_field_roles mapping."},
 {'id': 'box_04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum visible intraday_price_change value in the q2 box-plot group? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('q2', 0.0)), 4)",
  'solution_note': 'Read the maximum whisker/visible extreme for the named q2 group; this is an extremum question.'},
 {'id': 'box_04_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what is the largest intraday_price_change value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'intraday_price_change'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed intraday_price_change values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_04_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum intraday_price_change value observed in the q3 session quarter? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['q3']\nanswer = round(max_val, 4)",
  'solution_note': 'The group_max_y dictionary provides the maximum value per session quarter.'},
 {'id': 'box_04_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'For session_01 in the q1 series, what Median intraday_price_change is displayed in the boxplot tooltip? '
              'Answer rounded to 2 decimal places.',
  'solution_code': "vals = sorted(float(r.get('intraday_price_change') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('session_id') or '') == 'session_01' and str(r.get('session_quarter') or '') == 'q1')\n"
                   'if not vals:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    k = (len(vals) - 1) * 0.5\n'
                   '    lo = int(k)\n'
                   '    hi = min(lo + 1, len(vals) - 1)\n'
                   '    answer = round(vals[lo] + (k - lo) * (vals[hi] - vals[lo]), 2)',
  'solution_note': 'The named session and quarter are visible labels, and Median is displayed directly in one boxplot '
                   'tooltip.'},
 {'id': 'box_04_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Which named box-plot group has the larger maximum intraday_price_change value: (A) q4 (B) q1 (C) They '
              'are equal. Answer with the option letter only.',
  'solution_code': "a = float(ds.get('group_max_y', {}).get('q4', 0.0))\n"
                   "b = float(ds.get('group_max_y', {}).get('q1', 0.0))\n"
                   "answer = 'A' if a > b else ('B' if b > a else 'C')",
  'solution_note': "Compare the two named groups' visible maximum whisker values."},
 {'id': 'box_04_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the maximum visible intraday_price_change value in the q2 box-plot group? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('q2', 0.0)), 4)",
  'solution_note': 'Read the maximum whisker/visible extreme for the named q2 group; this is an extremum question.'},
 {'id': 'box_04_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest intraday_price_change value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'intraday_price_change'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed intraday_price_change values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_04_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'For session_25 in the q4 series, what Max intraday_price_change is displayed in the boxplot tooltip? '
              'Answer rounded to 2 decimal places.',
  'solution_code': "vals = [float(r.get('intraday_price_change') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('session_id') or '') == 'session_25' and str(r.get('session_quarter') or '') == 'q4']\n"
                   'answer = round(max(vals), 2) if vals else 0.0',
  'solution_note': 'The named session and quarter are visible labels, and Max is displayed directly in one tooltip; no '
                   'extreme_flag count is used.'},
 {'id': 'box_04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which session quarter shows the highest mean intraday_price_change? (A) q1 (B) q2 (C) q3 (D) q4. Answer '
              'with the option letter only.',
  'solution_code': "group_means = ds['group_mean_y']\n"
                   'best = max(group_means, key=group_means.get)\n'
                   "if best == 'q1':\n"
                   "    answer = 'A'\n"
                   "elif best == 'q2':\n"
                   "    answer = 'B'\n"
                   "elif best == 'q3':\n"
                   "    answer = 'C'\n"
                   "elif best == 'q4':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare group means to find the session quarter with the highest average price change.'},
 {'id': 'box_04_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Which rally phase has the largest number of records? (A) early (B) mid (C) late (D) All equal. Answer '
              'with the option letter only.',
  'solution_code': "stage_counts = ds['stage_counts']\n"
                   'max_phase = max(stage_counts, key=stage_counts.get)\n'
                   "if max_phase == 'early':\n"
                   "    answer = 'A'\n"
                   "elif max_phase == 'mid':\n"
                   "    answer = 'B'\n"
                   "elif max_phase == 'late':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Identify the rally phase with the highest record count from stage_counts.'},
 {'id': 'box_04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the pooled IQR of intraday_price_change lower in early rally sessions than in late rally sessions? '
              '(A) Yes (B) No (C) Equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def iqr(v):\n'
                   ' s=sorted(v); n=len(s)\n'
                   ' if not n:return None\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   "by={'early':[],'late':[]}\n"
                   "for x in ds.get('_records',[]):\n"
                   " k=str(x.get('rally_phase') or '');\n"
                   " if k in by: by[k].append(float(x.get('intraday_price_change') or 0))\n"
                   "a,b=iqr(by['early']),iqr(by['late'])\n"
                   "if a is None or b is None: answer='D'\n"
                   "else: answer='A' if a<b else ('B' if a>b else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Is the session with the highest median intraday_price_change also the most distributionally stable? (A) '
              'Yes (B) No (C) Stability cannot be measured (D) It depends on the quarter. Answer with the option '
              'letter only.',
  'solution_code': 'by_session = {}\n'
                   "for r in ds['_records']:\n"
                   "    by_session.setdefault(str(r.get('session_id') or ''), "
                   "[]).append(float(r.get('intraday_price_change') or 0))\n"
                   'def median(v):\n'
                   '    v = sorted(v); n = len(v); return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2\n'
                   'def iqr(v):\n'
                   '    v = sorted(v); n = len(v); return v[(3 * (n - 1)) // 4] - v[(n - 1) // 4] if n else 0\n'
                   "highest = max(by_session, key=lambda k: median(by_session[k])) if by_session else ''\n"
                   "stable = min(by_session, key=lambda k: iqr(by_session[k])) if by_session else ''\n"
                   "answer = 'A' if highest == stable else 'B'",
  'solution_note': "Compute each visible session's median and IQR, then compare the highest-median session with the "
                   'narrowest-IQR session.'},
 {'id': 'box_04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Which rally phase has the lowest pooled IQR of intraday_price_change? If tied, choose the '
              'alphabetically earliest phase. (A) early (B) mid (C) late (D) Data unavailable. Answer with the option '
              'letter only.',
  'solution_code': 'def iqr(v):\n'
                   ' s=sorted(v); n=len(s)\n'
                   ' if not n:return None\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   "by={'early':[],'mid':[],'late':[]}\n"
                   "for x in ds.get('_records',[]):\n"
                   " k=str(x.get('rally_phase') or '');\n"
                   " if k in by: by[k].append(float(x.get('intraday_price_change') or 0))\n"
                   'sp={k:iqr(v) for k,v in by.items() if v}\n'
                   "if len(sp)!=3: answer='D'\n"
                   'else:\n'
                   ' low=min(sp.values()); leader=min(k for k,v in sp.items() if abs(v-low)<1e-12); '
                   "answer={'early':'A','mid':'B','late':'C'}[leader]",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Do early rally sessions show wider interquartile ranges than late rally sessions? (A) Yes (B) No (C) '
              'Equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def iqr(v):\n'
                   ' s=sorted(v); n=len(s)\n'
                   ' if not n:return None\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   "by={'early':[],'late':[]}\n"
                   "for x in ds.get('_records',[]):\n"
                   " k=str(x.get('rally_phase') or '');\n"
                   " if k in by: by[k].append(float(x.get('intraday_price_change') or 0))\n"
                   "a,b=iqr(by['early']),iqr(by['late'])\n"
                   "if a is None or b is None: answer='D'\n"
                   "else: answer='A' if a>b else ('B' if a<b else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest intraday_price_change value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'intraday_price_change'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed intraday_price_change values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the interquartile range (IQR) for the early rally phase (sessions 1-8)? Use p75 - p25 from '
              'individual session data. Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   '\n'
                   'def _pct(vals, p):\n'
                   '    if not vals:\n'
                   '        return 0.0\n'
                   '    s = sorted(vals)\n'
                   '    n = len(s)\n'
                   '    if n == 1:\n'
                   '        return float(s[0])\n'
                   '    k = (n - 1) * (p / 100.0)\n'
                   '    f = int(k)\n'
                   '    c = min(f + 1, n - 1)\n'
                   '    return float(s[f] + (k - f) * (s[c] - s[f]))\n'
                   '\n'
                   "early_vals = [float(r['intraday_price_change']) for r in records if r['rally_phase'] == 'early']\n"
                   'if not early_vals:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    q75 = _pct(early_vals, 75)\n'
                   '    q25 = _pct(early_vals, 25)\n'
                   '    iqr = q75 - q25\n'
                   '    answer = round(iqr, 4)',
  'solution_note': 'Trap: the IQR must be computed from pooled early-phase data, not from group-level stats; the '
                   'aggregate illusion hides true spread.'},
 {'id': 'box_04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest intraday price change shown in a boxplot tooltip? Answer '
              'as displayed.',
  'solution_code': "values = [float(r.get('intraday_price_change') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 2) if values else 0.0',
  'solution_note': 'Compare the visible Max values in boxplot tooltips; no extreme-flag count is required.'},
 {'id': 'box_04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the session quarter with the highest mean intraday_price_change also have the smallest standard '
              'deviation? (A) Yes (B) No (C) Standard deviations are equal (D) Not applicable. Answer with the option '
              'letter only.',
  'solution_code': "group_means = ds['group_mean_y']\n"
                   "group_stds = ds['group_std_y']\n"
                   'max_mean_q = max(group_means, key=group_means.get)\n'
                   'min_std_q = min(group_stds, key=group_stds.get)\n'
                   "answer = 'A' if max_mean_q == min_std_q else 'B'",
  'solution_note': 'Trap: q4 has the highest mean but also the largest standard deviation, contradicting naive '
                   'stability assumptions.'}]


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _series_order_from_data(data: Dict[str, Any]) -> List[str]:
    so = data.get("series_order")
    if isinstance(so, list) and so:
        return [str(x) for x in so]
    return list(SESSION_QUARTER_ORDER)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged."""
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
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    active: Dict[str, str] = {}
    if CONTROL_OPTIONS:
        active = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
        cfg["active_controls"] = active
        if active.get("metric") is not None:
            cfg["metric_field"] = active["metric"]
    series_names = _series_order_from_data(data)
    cfg["legend_selected"] = _random_legend_hide(series_names, rng)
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
    group_field = str(fr.get("group_by_field") or fr.get("series") or "session_quarter")
    value_field = str(
        fr.get("value")
        or fr.get("value_field")
        or (fr.get("y_axis_fields") or [""])[0]
        or "intraday_price_change"
    )
    cat_field = str(fr.get("category") or fr.get("category_field") or fr.get("x_axis_field") or "session_id")
    cond_field = str(fr.get("condition") or "rally_phase")

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    flag_extreme = 0

    for r in records:
        try:
            y = float(r.get(value_field) or 0)
        except (TypeError, ValueError):
            y = 0.0
        all_y.append(y)
        g = str(r.get(group_field, ""))
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        if r.get("extreme_flag") is True or r.get("extreme_flag") == 1:
            flag_extreme += 1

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
    gmean = sum(all_y) / len(all_y) if all_y else 0.0
    gmed = _median(all_y) if all_y else 0.0

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": gmean,
            "median": gmed,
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
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "flag_counts": {"extreme_flag": flag_extreme},
        "multi_y_stats": {value_field: {"median": gmed, "mean": gmean}},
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
    ap = argparse.ArgumentParser(description="Generate box_04 HTML + QA JSON (box04_template.html)")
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
