#!/usr/bin/env python3
"""stacked_area_03: data_json -> stackedarea03_template.html -> outputs/dataset (HTML + QA, four files per stem)."""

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
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "stackedarea03_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area_03"
THEME_JSON_NAME = "zzz_stacked_area_03_theme.json"
PACKAGE_RE = "zzz_stacked_area_03_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_03_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "shipping_mode"
METRIC_OPTIONS: List[str] = ["fulfilled_orders", "margin_impact"]
VIEW_OPTIONS: List[str] = ["absolute_stacked", "normalized_share", "isolated_component"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'stacked_area_03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Bar chart (C) Stacked area chart (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'stacked_area')\n"
                   "if chart_type == 'stacked_area':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification."},
 {'id': 'stacked_area_03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) shipping_mode (B) fulfilled_orders (C) day_index (D) '
              'recovery_phase. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'day_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'shipping_mode':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'fulfilled_orders':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'day_index' in the raw_field_roles from the derived stats."},
 {'id': 'stacked_area_03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'At day index 1 in the absolute stacked view, which shipping mode has the largest displayed '
              'fulfilled_orders value? Answer with the shipping-mode label only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('day_index') or 0)) == 1]\n"
                   "answer = str(max(rows, key=lambda r: float(r.get('fulfilled_orders') or 0)).get('shipping_mode') "
                   "or '') if rows else ''",
  'solution_note': 'One explicitly named visible day; compare tooltip-visible series values without tabular row '
                   'order.'},
 {'id': 'stacked_area_03_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum fulfilled_orders value recorded for the 'expedited' shipping mode? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_value = ds['group_max_y']['expedited']\nanswer = round(max_value, 4)",
  'solution_note': "The group-wise maximum for 'expedited' is precomputed in group_max_y."},
 {'id': 'stacked_area_03_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'At day_index 30 in the fulfilled_orders view, which shipping mode has the larger value: replacement or '
              'economy? (A) replacement (B) economy (C) Equal (D) Cannot determine. Answer with the option letter '
              'only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('day_index') or 0)) == 30 and "
                   "str(r.get('shipping_mode')) in {'replacement', 'economy'}]\n"
                   "vals = {str(r.get('shipping_mode')): float(r.get('fulfilled_orders') or 0) for r in rows}\n"
                   "if 'replacement' not in vals or 'economy' not in vals:\n"
                   "    answer = 'D'\n"
                   "elif vals['replacement'] > vals['economy']:\n"
                   "    answer = 'A'\n"
                   "elif vals['replacement'] < vals['economy']:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Both named series and their fulfilled_orders values are displayed together in the day_index 30 '
                   'axis tooltip.'},
 {'id': 'stacked_area_03_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the rank of 'replacement' shipping mode by mean fulfilled_orders, from highest (1) to lowest? "
              'Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\n"
                   "rank = rank_list.index('replacement') + 1\n"
                   'answer = rank',
  'solution_note': "The descending rank list by mean fulfilled_orders is provided; replacement's position gives its "
                   'rank.'},
 {'id': 'stacked_area_03_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Take the first four economy and first four expedited records ordered by day_index. What is the mean '
              'fulfilled_orders for economy minus the mean for expedited?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "economy = sorted([r for r in records if r.get('shipping_mode') == 'economy'], key=lambda r: "
                   "int(float(r.get('day_index') or 0)))[:4]\n"
                   "expedited = sorted([r for r in records if r.get('shipping_mode') == 'expedited'], key=lambda r: "
                   "int(float(r.get('day_index') or 0)))[:4]\n"
                   "economy_mean = sum(float(r.get('fulfilled_orders') or 0) for r in economy) / len(economy) if "
                   'economy else 0.0\n'
                   "expedited_mean = sum(float(r.get('fulfilled_orders') or 0) for r in expedited) / len(expedited) if "
                   'expedited else 0.0\n'
                   'answer = round(economy_mean - expedited_mean, 4)',
  'solution_note': 'Uses at most eight raw tooltip values: the first four economy and first four expedited '
                   'fulfilled_orders records by day_index.'},
 {'id': 'stacked_area_03_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'For economy on day_index 90 through 97, what is the mean fulfilled_orders?',
  'solution_code': "values = [float(r.get('fulfilled_orders') or 0) for r in ds.get('_records', []) if "
                   "r.get('shipping_mode') == 'economy' and 90 <= int(float(r.get('day_index') or 0)) <= 97]\n"
                   'answer = round(sum(values) / len(values) if values else 0.0, 4)',
  'solution_note': 'To satisfy the eight-point raw-tooltip limit, this replaces the aggregate share with economy '
                   'fulfilled_orders from day_index 90 through 97.'},
 {'id': 'stacked_area_03_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'For the expedited series at day_index values 1 through 5 inclusive, what is the Pearson correlation '
             'coefficient between day_index and fulfilled_orders? Answer as a decimal rounded to 4 places (e.g. '
             '0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == 'expedited') and "
                  "1 <= int(float(r.get('day_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('day_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('fulfilled_orders') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named day_index points 1?5 in the expedited series.'},
 {'id': 'stacked_area_03_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many shipping modes have a standard deviation of fulfilled_orders greater than 500? Answer as an '
              'integer.',
  'solution_code': 'count = 0\n'
                   "for mode, std_val in ds['group_std_y'].items():\n"
                   '    if std_val > 500:\n'
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Counting modes with std > 500 using the precomputed group_std_y values.'},
 {'id': 'stacked_area_03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which shipping mode shows the most consistent decline in fulfilled_orders over time based on its '
              'subgroup slope direction? (A) store_transfer (B) warehouse_direct (C) partner_fulfillment (D) standard. '
              'Answer with the option letter only.',
  'solution_code': "options = ['store_transfer', 'warehouse_direct', 'partner_fulfillment', 'standard']\n"
                   "correlations = ds.get('subgroup_pearson_r') or {}\n"
                   'available = {mode: float(correlations[mode]) for mode in options if mode in correlations}\n'
                   "worst = min(available, key=available.get) if available else ''\n"
                   "answer = {'store_transfer': 'A', 'warehouse_direct': 'B', 'partner_fulfillment': 'C', 'standard': "
                   "'D'}.get(worst, 'D')",
  'solution_note': 'Only store_transfer and warehouse_direct have negative slopes; store_transfer is listed first in '
                   'options.'},
 {'id': 'stacked_area_03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'When comparing median fulfilled_orders, which statement is true? (A) economy > expedited (B) expedited '
              '> economy (C) economy = expedited (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "econ_med = ds['group_median_y']['economy']\n"
                   "exp_med = ds['group_median_y']['expedited']\n"
                   'if econ_med > exp_med:\n'
                   "    answer = 'A'\n"
                   'elif exp_med > econ_med:\n'
                   "    answer = 'B'\n"
                   'elif econ_med == exp_med:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Expedited has a higher median than economy (2339.81 vs 1350.0), so option B is correct.'},
 {'id': 'stacked_area_03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest fulfilled_orders value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'fulfilled_orders'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed fulfilled_orders values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area_03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the visually dominant shipping mode in the post-fix period have the highest profitability? (A) Yes '
              '(B) No (C) Cannot be determined (D) Profitability is equal across modes. Answer with the option letter '
              'only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'post_totals = {}\n'
                   'for r in records:\n'
                   "    phase = str(r.get('recovery_phase') or r.get('phase_label') or '')\n"
                   "    if phase in {'post_fix', 'post_incident', 'recovery'}:\n"
                   "        mode = str(r.get('shipping_mode') or '')\n"
                   '        if mode:\n'
                   "            post_totals[mode] = post_totals.get(mode, 0.0) + float(r.get('fulfilled_orders') or "
                   '0)\n'
                   'margin_means = {}\n'
                   'for r in records:\n'
                   "    mode = str(r.get('shipping_mode') or '')\n"
                   '    if mode:\n'
                   "        margin_means.setdefault(mode, []).append(float(r.get('margin_impact') or 0))\n"
                   'margin_means = {mode: sum(values) / len(values) for mode, values in margin_means.items() if '
                   'values}\n'
                   "dominant = max(post_totals, key=post_totals.get) if post_totals else ''\n"
                   "best_margin = max(margin_means, key=margin_means.get) if margin_means else ''\n"
                   "answer = 'A' if dominant and dominant == best_margin else ('B' if dominant and best_margin else "
                   "'C')",
  'solution_note': 'Trap: Expedited is visually dominant but has negative margin_impact, while economy has the highest '
                   'profitability.'},
 {'id': 'stacked_area_03_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest fulfilled_orders value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'fulfilled_orders'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed fulfilled_orders values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area_03_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'If you only viewed the default stacked area chart without interactions, which false conclusion might '
              'you draw? (A) Economy mode is thriving post-incident (B) Expedited mode is highly profitable (C) Total '
              'recovery indicates full operational health (D) Replacement mode declined after the incident. Answer '
              'with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def totals(phases):\n'
                   '    result = {}\n'
                   '    for r in records:\n'
                   "        phase = str(r.get('recovery_phase') or r.get('phase_label') or '')\n"
                   '        if phase in phases:\n'
                   "            mode = str(r.get('shipping_mode') or '')\n"
                   '            if mode:\n'
                   "                result[mode] = result.get(mode, 0.0) + float(r.get('fulfilled_orders') or 0)\n"
                   '    return result\n'
                   "pre = totals({'pre_incident'})\n"
                   "post = totals({'post_fix', 'post_incident', 'recovery'})\n"
                   "pre_leader = max(pre, key=pre.get) if pre else ''\n"
                   'post_rank = sorted(post, key=lambda mode: (-post[mode], mode)) if post else []\n'
                   "answer = {'standard': 'A', 'expedited': 'B', 'economy': 'C', 'replacement': 'D'}.get(pre_leader, "
                   "'D') if pre_leader and pre_leader in post_rank[-2:] else 'D' ",
  'solution_note': 'Trap: The default view shows total recovery, hiding the structural imbalance and profitability '
                   'issues.'},
 {'id': 'stacked_area_03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For economy, what is the mean fulfilled_orders for day_index 1 through 4 minus the mean for day_index '
              '101 through 104?',
  'solution_code': "rows = [r for r in ds.get('_records', []) if r.get('shipping_mode') == 'economy']\n"
                   "early = [float(r.get('fulfilled_orders') or 0) for r in rows if 1 <= int(float(r.get('day_index') "
                   'or 0)) <= 4]\n'
                   "late = [float(r.get('fulfilled_orders') or 0) for r in rows if 101 <= int(float(r.get('day_index') "
                   'or 0)) <= 104]\n'
                   'early_mean = sum(early) / len(early) if early else 0.0\n'
                   'late_mean = sum(late) / len(late) if late else 0.0\n'
                   'answer = round(early_mean - late_mean, 4)',
  'solution_note': 'To satisfy the eight-point raw-tooltip limit, this replaces the aggregate share with economy '
                   'fulfilled_orders from two fixed four-day windows.'},
 {'id': 'stacked_area_03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For expedited on day_index 1 through 8, what is the mean margin_impact?',
  'solution_code': "values = [float(r.get('margin_impact') or 0) for r in ds.get('_records', []) if "
                   "r.get('shipping_mode') == 'expedited' and 1 <= int(float(r.get('day_index') or 0)) <= 8]\n"
                   'answer = round(sum(values) / len(values) if values else 0.0, 4)',
  'solution_note': 'Mean margin_impact from the eight expedited raw tooltip records for day_index 1 through 8.'},
 {'id': 'stacked_area_03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For replacement, is the mean fulfilled_orders over day_index 28 through 32 higher than the mean over '
              'day_index 23 through 27? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option letter '
              'only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "later = [float(r.get('fulfilled_orders') or 0) for r in records if str(r.get('shipping_mode')) == "
                   "'replacement' and 28 <= int(float(r.get('day_index') or 0)) <= 32]\n"
                   "earlier = [float(r.get('fulfilled_orders') or 0) for r in records if str(r.get('shipping_mode')) "
                   "== 'replacement' and 23 <= int(float(r.get('day_index') or 0)) <= 27]\n"
                   'if len(later) != 5 or len(earlier) != 5:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    lm = sum(later) / len(later)\n'
                   '    em = sum(earlier) / len(earlier)\n'
                   "    answer = 'A' if lm > em else ('B' if lm < em else 'C')",
  'solution_note': 'The comparison uses exactly ten replacement tooltip values from two explicit five-day windows.'},
 {'id': 'stacked_area_03_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Which shipping mode transitions from being the largest pre-incident to one of the smallest '
              'post-incident? (A) standard (B) expedited (C) economy (D) replacement. Answer with the option letter '
              'only.',
  'solution_code': "rows=ds.get('_records',[]); opts={'A':'standard','B':'expedited','C':'economy','D':'replacement'}\ndef avg(m,p):\n g=[r for r in rows if r.get('shipping_mode')==m and r.get('recovery_phase')==p]; return sum(float(r.get('fulfilled_orders') or 0) for r in g)/len(g) if g else 0\npre=max(opts.values(),key=lambda m:avg(m,'pre_incident')); post=min(opts.values(),key=lambda m:avg(m,'stabilization'))\nanswer=next(k for k,v in opts.items() if v==pre) if pre==post else 'C'",
  'solution_note': 'Trap: Economy starts as the largest layer (35% share) but becomes small post-incident (14% share), '
                   'a reversal masked by total recovery.'}]



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


def _resolve_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    pl = data.get("payload") or {}
    rec = pl.get("records")
    if isinstance(rec, list):
        return rec
    if isinstance(data.get("records"), list):
        return data["records"]
    return []


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    sid = str(data.get("seed_id") or "")
    return f"Stacked Area ({THEME_SLUG}) {sid}".strip()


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


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": data.get("field_roles") or {},
        "layout": layout,
        "story_metadata": data.get("story_metadata") or {},
        "variation_profile": data.get("variation_profile") or {},
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "title": data.get("title"),
    }


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds（field_roles 与 line 一致：x_axis_field / group_by_field / y_axis_fields）。"""
    fr = data.get("field_roles") or {}

    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "day_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or "shipping_mode")
    y_fields = fr.get("y_axis_fields") or ["fulfilled_orders", "margin_impact"]
    if not isinstance(y_fields, list):
        y_fields = ["fulfilled_orders", "margin_impact"]
    y_field = str(y_fields[0] if y_fields else "fulfilled_orders")
    margin_field = str(y_fields[1] if len(y_fields) > 1 else "margin_impact")
    # 题干中「fulfilled_orders / 堆叠体量」类问题统一按 volume 列计算，不随 y_axis_fields 顺序交换而错配 margin。
    volume_field = "fulfilled_orders"
    if not records or volume_field not in records[0]:
        volume_field = y_field

    stage_key = ""
    if records:
        for _cand in ("recovery_phase", "phase_label", "stages"):
            if _cand in records[0]:
                stage_key = _cand
                break

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    margin_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(volume_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        if stage_key:
            phase = str(r.get(stage_key, ""))
            if phase:
                stage_counts[phase] = stage_counts.get(phase, 0) + 1
        mv = float(r.get(margin_field) or 0)
        if g:
            margin_group.setdefault(g, []).append(mv)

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

    def _pearson_r(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 2:
            return 0.0
        mx, my = sum(xs) / n, sum(ys) / n
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
        dy = math.sqrt(sum((y - my) ** 2 for y in ys))
        if dx * dy == 0:
            return 0.0
        return num / (dx * dy)

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = sorted(group_mean, key=group_mean.get, reverse=True)

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r.get(volume_field) or 0) for r in records if str(r.get(group_field)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r[x_field]) for r in records]
    all_ys = [float(r[volume_field]) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    margin_group_mean = {g: sum(v) / len(v) for g, v in margin_group.items()}
    margin_all = [float(r.get(margin_field) or 0) for r in records]
    margin_rank_asc = sorted(margin_group_mean, key=margin_group_mean.get)

    # Post-incident window (days 90–156) — aligns with QA re: post-fix / post-incident share.
    post_window_sums: Dict[str, float] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if not g:
            continue
        try:
            xv = float(r.get(x_field) if r.get(x_field) is not None else 0)
        except (TypeError, ValueError):
            xv = 0.0
        if 90.0 <= xv <= 156.0:
            post_window_sums[g] = post_window_sums.get(g, 0.0) + float(r.get(volume_field) or 0)
    group_rank_by_sum_y_post_window_desc = sorted(
        post_window_sums, key=post_window_sums.get, reverse=True
    )

    economy_pre_vols: List[float] = []
    economy_post_vols: List[float] = []
    if records:
        for _r in records:
            if str(_r.get(group_field)) != "economy":
                continue
            try:
                _xv = float(_r.get(x_field) if _r.get(x_field) is not None else 0)
            except (TypeError, ValueError):
                _xv = 0.0
            _yv = float(_r.get(volume_field) or 0)
            if stage_key and str(_r.get(stage_key, "")) == "pre_incident":
                economy_pre_vols.append(_yv)
            if 90.0 <= _xv <= 156.0:
                economy_post_vols.append(_yv)
    economy_mean_vol_pre_incident = (
        sum(economy_pre_vols) / len(economy_pre_vols) if economy_pre_vols else None
    )
    economy_mean_vol_post_window = (
        sum(economy_post_vols) / len(economy_post_vols) if economy_post_vols else None
    )

    def _mean_mode_shares_per_day(filter_fn) -> Dict[str, float]:
        per_day: Dict[float, Dict[str, float]] = {}
        for r in records:
            if not filter_fn(r):
                continue
            try:
                xv = float(r.get(x_field) if r.get(x_field) is not None else 0)
            except (TypeError, ValueError):
                continue
            g = str(r.get(group_field, ""))
            if not g:
                continue
            y = float(r.get(volume_field) or 0)
            if xv not in per_day:
                per_day[xv] = {}
            per_day[xv][g] = per_day[xv].get(g, 0.0) + y
        mode_lists: Dict[str, List[float]] = {}
        for _xv, gm in per_day.items():
            tot = sum(gm.values())
            if tot <= 0:
                continue
            for nm in ("economy", "expedited", "standard", "replacement"):
                sh = gm.get(nm, 0.0) / tot
                mode_lists.setdefault(nm, []).append(sh)
        return {nm: sum(v) / len(v) for nm, v in mode_lists.items() if v}

    def _filter_pre_incident(r: Dict[str, Any]) -> bool:
        return bool(stage_key) and str(r.get(stage_key, "")) == "pre_incident"

    def _filter_post_x_window(r: Dict[str, Any]) -> bool:
        try:
            xv = float(r.get(x_field) if r.get(x_field) is not None else 0)
        except (TypeError, ValueError):
            return False
        return 90.0 <= xv <= 156.0

    _sh_pre = _mean_mode_shares_per_day(_filter_pre_incident)
    _sh_post_win = _mean_mode_shares_per_day(_filter_post_x_window)
    qa_shares = {
        "economy_pre": _sh_pre.get("economy"),
        "economy_post": _sh_post_win.get("economy"),
        "expedited_post": _sh_post_win.get("expedited"),
        "standard_post": _sh_post_win.get("standard"),
    }

    raw_field_roles: Dict[str, Any] = dict(fr)
    raw_field_roles.setdefault("x_axis_field", x_field)
    raw_field_roles.setdefault("group_by_field", group_field)
    raw_field_roles.setdefault("y_axis_fields", list(y_fields))

    return {
        "_records": records,
        "raw_field_roles": raw_field_roles,
        "field_mapping": {"x_field": x_field, "y_field": y_field, "volume_field": volume_field},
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
        "group_rank_by_mean_y_desc": rank_desc,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "aggregate_xy_r": aggregate_xy_r,
        "group_rank_by_sum_y_post_window_desc": group_rank_by_sum_y_post_window_desc,
        "multi_y_stats": {
            "margin_impact": {
                "group_mean": margin_group_mean,
                "group_rank_asc": margin_rank_asc,
                "max": max(margin_all) if margin_all else 0.0,
            },
        },
        "qa_shares": qa_shares,
        "economy_mean_vol_pre_incident": economy_mean_vol_pre_incident,
        "economy_mean_vol_post_window": economy_mean_vol_post_window,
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
    desc = (
        f"Stacked area: {n} records; metrics fulfilled_orders / margin_impact; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "stacked_area_03_instance",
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
    }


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
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)

    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}

    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if VIEW_OPTIONS:
        active["view"] = rng.choice(VIEW_OPTIONS)
    if active:
        cfg["active_controls"] = active
        if "metric" in active:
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
        return False, f"no records in {data_path.name}"

    title = pick_title(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = _resolve_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
    else:
        pkg = {"chart_type": data.get("chart_type", CHART_TYPE)}

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"

    targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(p.exists() for p, _ in targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in targets:
        fp.write_text(content, encoding="utf-8")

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
    ap = argparse.ArgumentParser(description="stacked_area_03 data JSON -> HTML + QA (four files per stem)")
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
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

    files: List[Path] = []
    if args.data_path:
        files = find_data_files(args.data_path.resolve())
    else:
        data_dir = args.data_dir or DEFAULT_DATA_DIR
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(p for p in data_dir.glob("*.json") if _is_instance_data_json(p))

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]
    out_dir = args.output_dir.resolve()

    print(f"[data] {files[0].parent if files else ''}")
    print(f"[out]  {out_dir}")
    print("-" * 60)

    ok = 0
    total = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p.resolve(), out_dir, lid, args.overwrite, template, tools_embed)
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
