#!/usr/bin/env python3
"""
从 box_08 数据 JSON 生成可交互 HTML（box08_template.html）与配套 QA JSON。

目录约定（与 Calendar/calendar_01、Bar/bar_01 对齐）：
  - 输入数据：Box/box_08/outputs/data_json/*.json
  - 输出：Box/box_08/outputs/dataset/*.html、*.json（每实例 QA bundle）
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
TEMPLATE_NAME = "box08_template.html"
PACKAGE_NAME = "zzz_box_08_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_08"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "stage": ["all", "off_peak", "peak_load"],
    "metric": ["wait_minutes", "missed_window_flag"],
}
DRILL_SERIES_ORDER = ["Zone_Urban", "Zone_Suburb", "Zone_Airport", "Zone_Industrial"]
DEFAULT_SERIES_FIELD = "pickup_zone_type"

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [{'id': 'box_08_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Box plot (D) Scatter plot. Answer '
              'with the option letter only.',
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
 {'id': 'box_08_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the category (x) axis? (A) pickup_zone_type (B) wait_minutes (C) '
              'dispatch_policy (D) load_regime. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['category']\n"
                   "if x_field == 'dispatch_policy':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'pickup_zone_type':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'wait_minutes':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The category axis encodes 'dispatch_policy' as per raw_field_roles."},
 {'id': 'box_08_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum visible wait time for Zone_Urban? Give one number.',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('Zone_Urban', 0.0)), 4)",
  'solution_note': "Use the named zone's visible extreme."},
 {'id': 'box_08_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum wait time observed in Zone_Urban? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "answer = round(ds['group_max_y']['Zone_Urban'], 4)",
  'solution_note': 'The maximum wait time for Zone_Urban is precomputed in group_max_y.'},
 {'id': 'box_08_q05',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what is the largest wait time shown in a boxplot tooltip? Answer as '
              'displayed.',
  'solution_code': "values = [float(r.get('wait_minutes') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 2) if values else 0.0',
  'solution_note': 'Compare the visible Max values in the boxplot tooltips; no missed-window flag is required.'},
 {'id': 'box_08_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what Median is shown in the tooltip for Policy_Bravo in the Zone_Urban '
              'series? Answer as displayed.',
  'solution_code': "vals = sorted(float(r.get('wait_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('dispatch_policy')) == 'Policy_Bravo' and str(r.get('pickup_zone_type')) == "
                   "'Zone_Urban')\n"
                   'n = len(vals)\n'
                   'median = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2 if n else 0.0\n'
                   'answer = round(median, 2)',
  'solution_note': 'The default boxplot tooltip identifies Policy_Bravo and Zone_Urban and displays their Median to '
                   'two decimal places.'},
 {'id': 'box_08_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest wait_minutes value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'wait_minutes'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed wait_minutes values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_08_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Look at the pickup zone with the fewest records. What is the range of wait times there (maximum minus '
              'minimum)? Give one number.',
  'solution_code': "gc = ds.get('group_counts') or {}\n"
                   'if not gc:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    few = min(gc, key=gc.get)\n'
                   "    gmx, gmn = ds.get('group_max_y') or {}, ds.get('group_min_y') or {}\n"
                   '    answer = round(float(gmx.get(few, 0.0)) - float(gmn.get(few, 0.0)), 4)',
  'solution_note': 'Argmin group_counts; max/min per zone (same dimension); empty → 0.0.'},
 {'id': 'box_08_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what Max is shown in the tooltip for Policy_Bravo in the Zone_Urban '
              'series? Answer as displayed.',
  'solution_code': "vals = [float(r.get('wait_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('dispatch_policy')) == 'Policy_Bravo' and str(r.get('pickup_zone_type')) == "
                   "'Zone_Urban']\n"
                   'answer = round(max(vals), 2) if vals else 0.0',
  'solution_note': 'The default boxplot tooltip identifies Policy_Bravo and Zone_Urban and displays their Max to two '
                   'decimal places.'},
 {'id': 'box_08_q10',
  'level': 'L2',
  'question_type': 'rank_query',
  'question': 'What is the rank of Zone_Urban by mean wait time (1 = highest)? Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\nanswer = rank_list.index('Zone_Urban') + 1",
  'solution_note': 'Find the position of Zone_Urban in the descending mean wait time ranking.'},
 {'id': 'box_08_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Which zone has the highest standard deviation in wait times? (A) Zone_Suburb (B) Zone_Airport (C) '
              'Zone_Industrial (D) Zone_Urban. Answer with the option letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'max_zone = max(stds, key=stds.get)\n'
                   "if max_zone == 'Zone_Urban':\n"
                   "    answer = 'D'\n"
                   "elif max_zone == 'Zone_Industrial':\n"
                   "    answer = 'C'\n"
                   "elif max_zone == 'Zone_Suburb':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Compare precomputed standard deviations across zones to find the highest.'},
 {'id': 'box_08_q12',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which zone contributes the most records to the dataset? (A) Zone_Suburb (B) Zone_Airport (C) '
              'Zone_Industrial (D) Zone_Urban. Answer with the option letter only.',
  'solution_code': "counts = ds['group_counts']\n"
                   'max_zone = max(counts, key=counts.get)\n'
                   "if max_zone == 'Zone_Suburb':\n"
                   "    answer = 'A'\n"
                   "elif max_zone == 'Zone_Airport':\n"
                   "    answer = 'B'\n"
                   "elif max_zone == 'Zone_Industrial':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Identify the zone with the highest record count from group_counts.'},
 {'id': 'box_08_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does Policy_Bravo have a larger IQR of wait_minutes in peak_load than in off_peak? (A) Yes (B) No (C) '
              'They are equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _iqr_for(load):\n'
                   "    vals = [float(r.get('wait_minutes') or 0) for r in rows if str(r.get('dispatch_policy') or "
                   "'') == 'Policy_Bravo' and str(r.get('load_regime') or '') == load]\n"
                   'def _iqr(vals):\n'
                   '    vals = sorted(vals)\n'
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _pct(0.75) - _pct(0.25)\n'
                   "peak, off_peak = _iqr_for('peak_load'), _iqr_for('off_peak')\n"
                   'if peak is None or off_peak is None:\n'
                   "    answer = 'D'\n"
                   'elif peak > off_peak:\n'
                   "    answer = 'A'\n"
                   'elif peak < off_peak:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compares the visible peak_load and off_peak box IQRs from records, not scenario metadata.'},
 {'id': 'box_08_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In Zone_Urban, are the median wait_minutes of Policy_Bravo and Policy_Delta equal? (A) Yes (B) No (C) '
              'They are equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'import statistics\n'
                   "rows = ds.get('_records', [])\n"
                   'def _median(policy):\n'
                   "    vals = [float(r.get('wait_minutes') or 0) for r in rows if str(r.get('pickup_zone_type') or "
                   "'') == 'Zone_Urban' and str(r.get('dispatch_policy') or '') == policy]\n"
                   '    return statistics.median(vals) if vals else None\n'
                   "bravo, delta = _median('Policy_Bravo'), _median('Policy_Delta')\n"
                   'if bravo is None or delta is None:\n'
                   "    answer = 'D'\n"
                   'elif abs(bravo - delta) < 1e-12:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Replaces undefined similarity with the exact equality of the two visible Zone_Urban medians.'},
 {'id': 'box_08_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'For Policy_Bravo, is the wait_minutes range larger in records labelled peak (not off-peak) than in '
              'records labelled off-peak? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "peak = [float(r.get('wait_minutes') or 0) for r in records if str(r.get('dispatch_policy') or "
                   "'') == 'Policy_Bravo' and 'peak' in str(r.get('load_regime') or '').lower() and 'off' not in "
                   "str(r.get('load_regime') or '').lower()]\n"
                   "off_peak = [float(r.get('wait_minutes') or 0) for r in records if str(r.get('dispatch_policy') "
                   "or '') == 'Policy_Bravo' and 'off' in str(r.get('load_regime') or '').lower()]\n"
                   'peak_range = max(peak) - min(peak) if peak else None\n'
                   'off_range = max(off_peak) - min(off_peak) if off_peak else None\n'
                   'if peak_range is None or off_range is None:\n'
                   "    answer = 'D'\n"
                   'elif peak_range > off_range:\n'
                   "    answer = 'A'\n"
                   'elif peak_range < off_range:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare the visible wait_minutes distributions for Policy_Bravo in the peak and off-peak '
                   'load_regime records.'},
 {'id': 'box_08_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on the title and applied events, what happens to Policy_Bravo under peak load? (A) Wait times '
              'decrease (B) Variability remains low (C) Spread inflates significantly (D) It matches Policy_Delta '
              'exactly. Answer with the option letter only.',
  'solution_code': "events = ds['applied_events']\n"
                   "if 'peak_corridor_surge' in events:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: The peak_corridor_surge event specifically inflates spread for certain policies like Bravo '
                   'under peak load, contradicting the balanced aggregate appearance.'},
 {'id': 'box_08_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the smallest wait time shown in a boxplot tooltip? Answer as '
              'displayed.',
  'solution_code': "values = [float(r.get('wait_minutes') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(min(values), 1) if values else 0.0',
  'solution_note': 'Compare the visible Min values in the boxplot tooltips; no missed-window flag or hidden zone '
                   'count is required.'},
 {'id': 'box_08_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the minimum wait time observed in any zone? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "answer = round(ds['y_global']['min'], 4)",
  'solution_note': 'All zones share the same global minimum of 0.0, which is consistent across groups.'},
 {'id': 'box_08_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Across all visible records, do Policy_Bravo and Policy_Delta have identical median wait_minutes? (A) '
              'Yes (B) No (C) They tie only within one pickup zone (D) Cannot determine. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def median(values):\n'
                   '    values = sorted(values)\n'
                   '    n = len(values)\n'
                   '    return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2 if n else '
                   'None\n'
                   "bravo = [float(r.get('wait_minutes') or 0) for r in records if str(r.get('dispatch_policy') or "
                   "'') == 'Policy_Bravo']\n"
                   "delta = [float(r.get('wait_minutes') or 0) for r in records if str(r.get('dispatch_policy') or "
                   "'') == 'Policy_Delta']\n"
                   'mb, md = median(bravo), median(delta)\n'
                   "answer = 'D' if mb is None or md is None else ('A' if mb == md else 'B')",
  'solution_note': 'Compute the two visible-policy medians directly from wait_minutes records.'},
 {'id': 'box_08_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Within Zone_Urban, is the IQR of Policy_Bravo wait_minutes larger than the IQR of Policy_Delta? (A) '
              'Yes (B) No (C) They are equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _iqr_for(policy):\n'
                   "    vals = [float(r.get('wait_minutes') or 0) for r in rows if str(r.get('pickup_zone_type') or "
                   "'') == 'Zone_Urban' and str(r.get('dispatch_policy') or '') == policy]\n"
                   'def _iqr(vals):\n'
                   '    vals = sorted(vals)\n'
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _pct(0.75) - _pct(0.25)\n'
                   "bravo, delta = _iqr_for('Policy_Bravo'), _iqr_for('Policy_Delta')\n"
                   'if bravo is None or delta is None:\n'
                   "    answer = 'D'\n"
                   'elif bravo > delta:\n'
                   "    answer = 'A'\n"
                   'elif bravo < delta:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Replaces the undefined attribution claim with a direct, visible Zone_Urban IQR comparison.'}]


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend key count unchanged (= len(names))."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, _records: List[Dict[str, Any]], _data: Dict[str, Any]) -> dict:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: dict = {}
    # 与 box08_template 一致：聚合/下钻图例系列均为 DRILL_SERIES_ORDER（ZONES），key 数须与 option.series 一致
    zone_series = list(DRILL_SERIES_ORDER)
    if zone_series:
        cfg["legend_selected_aggregate"] = _random_legend_hide(zone_series, rng)
        cfg["legend_selected_drill"] = _random_legend_hide(zone_series, rng)

    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    if CONTROL_OPTIONS:
        active = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
        cfg["active_controls"] = active
        if active.get("metric") is not None:
            cfg["metric_field"] = active["metric"]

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
    """主标题下方一行说明：优先数据 JSON 的 page_subtitle，否则用 package 的分析钩子。"""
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
        out = out.replace(
            '<p class="page-tagline">__TAGLINE__</p>',
            "",
        )
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文（box_08：zone 有序字典、flag_counts、p90、group_share、scenario_mode）。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("series") or fr.get("group_by_field") or DEFAULT_SERIES_FIELD)
    value_field = str(fr.get("value") or fr.get("value_field") or "wait_minutes")
    cat_field = str(fr.get("category") or fr.get("category_field") or "dispatch_policy")
    cond_field = str(fr.get("condition") or "load_regime")
    flag_field = "missed_window_flag"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    missed_true = 0
    group_missed_flag: Dict[str, int] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        try:
            y = float(r.get(value_field) or 0)
        except (TypeError, ValueError):
            y = 0.0
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        if r.get(flag_field) is True:
            missed_true += 1
            if g:
                group_missed_flag[g] = group_missed_flag.get(g, 0) + 1

    def _median(v: List[float]) -> float:
        s = sorted(v)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    def _pctl(vals: List[float], p: float) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        if n == 1:
            return float(s[0])
        k = (n - 1) * (p / 100.0)
        f = int(k)
        c = min(f + 1, n - 1)
        return float(s[f] + (k - f) * (s[c] - s[f]))

    def _iqr(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        return float(_pctl(vals, 75.0) - _pctl(vals, 25.0))

    sorted_groups = sorted(group_vals.keys())
    group_mean = {g: sum(group_vals[g]) / len(group_vals[g]) for g in sorted_groups}
    rank_asc = sorted(sorted_groups, key=lambda z: group_mean[z])
    rank_desc = sorted(sorted_groups, key=lambda z: group_mean[z], reverse=True)
    group_missed_flag_counts = {g: group_missed_flag.get(g, 0) for g in sorted_groups}
    total = len(records)
    group_counts = {g: len(group_vals[g]) for g in sorted_groups}
    group_share = {g: (group_counts[g] / total if total else 0.0) for g in sorted_groups}
    count_y_gt_30 = sum(1 for y in all_y if y > 30.0)

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": sum(all_y) / len(all_y) if all_y else 0.0,
            "median": _median(all_y) if all_y else 0.0,
            "p90": _pctl(all_y, 90.0),
        },
        "group_mean_y": group_mean,
        "group_counts": group_counts,
        "group_median_y": {g: _median(group_vals[g]) for g in sorted_groups},
        "group_min_y": {g: min(group_vals[g]) for g in sorted_groups},
        "group_max_y": {g: max(group_vals[g]) for g in sorted_groups},
        "group_std_y": {g: _std(group_vals[g]) for g in sorted_groups},
        "group_iqr_y": {g: _iqr(group_vals[g]) for g in sorted_groups},
        "group_rank_by_mean_y_asc": rank_asc,
        "group_rank_by_mean_y_desc": rank_desc,
        "group_share": group_share,
        "group_missed_flag_counts": group_missed_flag_counts,
        "count_y_gt_30": count_y_gt_30,
        "flag_counts": {flag_field: missed_true},
        "stage_counts": stage_counts,
        "total_records": total,
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "applied_events": list(data.get("applied_events") or []),
        "raw_field_roles": fr,
        "scenario_mode": data.get("scenario_mode"),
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
    ap = argparse.ArgumentParser(
        description=(
            "Generate box_08 HTML + QA JSON (box08_template.html). "
            "Template implements echarts_tools: hover, click, zoom_data, brush_data, in_context_click; "
            "drag_node returns not-supported in-page."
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
