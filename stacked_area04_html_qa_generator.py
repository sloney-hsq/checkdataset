#!/usr/bin/env python3
"""stacked_area_04: data_json -> stackedarea04_template.html inject -> outputs/dataset (HTML + QA, four files per stem)."""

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
TEMPLATE_NAME = "stackedarea04_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area_04"
THEME_JSON_NAME = "zzz_stacked_area_04_theme.json"
QA_SAMPLE_SIZE = 4
PACKAGE_RE = "zzz_stacked_area_04_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_04_package.json"

GROUP_FIELD = "route_corridor"
METRIC_OPTIONS = ["passenger_count", "share_value", "fare_yield"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "isolated_component"]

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

QA_POOL: List[Dict[str, str]] = [{'id': 'stacked_area_04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Stacked area chart (C) Scatter plot (D) Bar chart. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'stacked_area')\n"
                   "if chart_type == 'stacked_area':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The chart type is explicitly defined as stacked_area in the package specification.'},
 {'id': 'stacked_area_04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) route_corridor (B) passenger_count (C) week_index (D) '
              'share_value. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'week_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'route_corridor':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'passenger_count':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The x-axis field is specified as week_index in the raw_field_roles from the seed data.'},
 {'id': 'stacked_area_04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the passenger_count for harbor_commute in week 1? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('week_index') == 1 and r.get('route_corridor') == 'harbor_commute':\n"
                   "        answer = round(float(r['passenger_count']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Direct lookup of the passenger_count value for harbor_commute at week_index 1 from the dataset.'},
 {'id': 'stacked_area_04_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum passenger_count observed for island_leisure across all weeks? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['island_leisure']\nanswer = round(max_val, 4)",
  'solution_note': 'Uses precomputed group_max_y statistic for island_leisure to find its peak passenger count.'},
 {'id': 'stacked_area_04_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': "Let G be the corridor with the highest mean passenger_count (group_mean_y). What is G's mean "
              'passenger_count over week_index 1, 2, 3, 4, 5, and 6 only?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "y_field = str(ds['field_mapping'].get('y_field') or 'passenger_count')\n"
                   "gf = str(ds['raw_field_roles'].get('group_by_field') or 'route_corridor')\n"
                   'def _iw(x):\n'
                   '    try:\n'
                   '        return int(x)\n'
                   '    except (TypeError, ValueError):\n'
                   '        return None\n'
                   "G = (ds.get('group_rank_by_mean_y_desc') or [''])[0]\n"
                   'W = set(range(1, 7))\n'
                   'if not G:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    vals = []\n'
                   '    for wi in sorted(W):\n'
                   '        v = None\n'
                   '        for r in records:\n'
                   "            if _iw(r.get('week_index')) != wi:\n"
                   '                continue\n'
                   "            if str(r.get(gf) or '') != G:\n"
                   '                continue\n'
                   '            v = float(r.get(y_field) or 0)\n'
                   '            break\n'
                   '        vals.append(v if v is not None else 0.0)\n'
                   '    answer = round(sum(vals) / 6.0, 4) if len(vals) == 6 else 0.0',
  'solution_note': 'Mean over six explicit weeks for the top-mean corridor; uses group_rank_by_mean_y_desc[0] and '
                   '_records.'},
 {'id': 'stacked_area_04_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'For coastal_express on week_index 1 through 8, what is the mean passenger_count?',
  'solution_code': "values = [float(r.get('passenger_count') or 0) for r in ds.get('_records', []) if "
                   "r.get('route_corridor') == 'coastal_express' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\n"
                   'answer = round(sum(values) / len(values) if values else 0.0, 4)',
  'solution_note': 'Mean passenger_count from the eight coastal_express raw tooltip records for week_index 1 through '
                   '8.'},
 {'id': 'stacked_area_04_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the passenger_count for festival_shuttle in week 50? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('week_index') == 50 and r.get('route_corridor') == 'festival_shuttle':\n"
                   "        answer = round(float(r['passenger_count']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': "Direct retrieval of festival_shuttle's passenger count during the first festival window (week "
                   '50).'},
 {'id': 'stacked_area_04_q08',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'For the harbor_commute series at week_index values 1 through 5 inclusive, what is the Pearson '
             'correlation coefficient between week_index and passenger_count? Answer as a decimal rounded to 4 places '
             '(e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == "
                  "'harbor_commute') and 1 <= int(float(r.get('week_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('week_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('passenger_count') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named week_index points 1?5 in the harbor_commute series.'},
 {'id': 'stacked_area_04_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is passenger_count for coastal_express minus passenger_count for harbor_commute in the stated comparison? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'ce_val = 0.0\n'
                   'hc_val = 0.0\n'
                   'for r in records:\n'
                   "    if r.get('week_index') == 100:\n"
                   "        if r.get('route_corridor') == 'coastal_express':\n"
                   "            ce_val = float(r['passenger_count'])\n"
                   "        elif r.get('route_corridor') == 'harbor_commute':\n"
                   "            hc_val = float(r['passenger_count'])\n"
                   'diff = ce_val - hc_val\n'
                   'answer = round(diff, 4)',
  'solution_note': 'Compares passenger counts of coastal_express and harbor_commute at week 100, when their ranks are '
                   'close.'},
 {'id': 'stacked_area_04_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum passenger_count observed for medical_access across all weeks? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y']['medical_access']\nanswer = round(min_val, 4)",
  'solution_note': 'Retrieves the precomputed minimum passenger count for the medical_access corridor.'},
 {'id': 'stacked_area_04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Across week_index 45 through 52 inclusive, does festival_shuttle have the highest passenger_count at '
              'every week? (A) Yes (B) No (C) It ties for highest in at least one week (D) Cannot determine. Answer '
              'with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'checks = []\n'
                   'tied = False\n'
                   'for week in range(45, 53):\n'
                   "    rows = [r for r in records if int(float(r.get('week_index') or 0)) == week]\n"
                   '    if not rows:\n'
                   '        continue\n'
                   "    best = max(float(r.get('passenger_count') or 0) for r in rows)\n"
                   "    leaders = [str(r.get('route_corridor')) for r in rows if float(r.get('passenger_count') or 0) "
                   '== best]\n'
                   "    checks.append('festival_shuttle' in leaders)\n"
                   "    tied = tied or ('festival_shuttle' in leaders and len(leaders) > 1)\n"
                   "answer = 'D' if len(checks) != 8 else ('C' if tied else ('A' if all(checks) else 'B'))",
  'solution_note': 'The eight explicit week tooltips show all corridor values needed for this ranking check; no '
                   'event-stage label is used.'},
 {'id': 'stacked_area_04_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Which corridor shows a negative trend in passenger_count over time? (A) island_leisure (B) '
              'festival_shuttle (C) harbor_commute (D) coastal_express. Answer with the option letter only.',
  'solution_code': 'neg_trend = None\n'
                   "for corridor, direction in ds['subgroup_slope_direction'].items():\n"
                   "    if direction == 'negative':\n"
                   '        neg_trend = corridor\n'
                   '        break\n'
                   "if neg_trend == 'harbor_commute':\n"
                   "    answer = 'C'\n"
                   "elif neg_trend == 'island_leisure':\n"
                   "    answer = 'A'\n"
                   "elif neg_trend == 'festival_shuttle':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Only harbor_commute has a negative slope direction per subgroup_slope_direction statistics.'},
 {'id': 'stacked_area_04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The chart title suggests demand reorders itself by corridor. Does island_leisure remain the top-ranked '
              'corridor in every week? (A) Yes (B) No (C) Cannot be determined (D) Only in non-festival weeks. Answer '
              'with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "weeks = sorted({int(r.get('week_index') or 0) for r in records})\n"
                   "always_top = bool(weeks) and all(max((r for r in records if int(r.get('week_index') or 0) == "
                   "week), key=lambda r: float(r.get('passenger_count') or 0)).get('route_corridor') == "
                   "'island_leisure' for week in weeks)\n"
                   "answer = 'A' if always_top else 'B' ",
  'solution_note': 'Trap: although island_leisure leads most weeks, it is overtaken by festival_shuttle during '
                   'festival weeks (45-52 and 97-104), contradicting a naive interpretation of the title.'},
 {'id': 'stacked_area_04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest passenger_count value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'passenger_count'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed passenger_count values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area_04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default view (weeks 1-80), harbor_commute appears as the second-largest corridor. Is this still '
              'true in the full 156-week view? (A) Yes, always second (B) No, it drops to fourth by week 156 (C) It '
              'becomes first (D) It disappears. Answer with the option letter only.',
  'solution_code': "records = [r for r in ds.get('_records', []) if int(r.get('week_index') or 0) == 156]\n"
                   "ranked = sorted(records, key=lambda r: (-float(r.get('passenger_count') or 0), "
                   "str(r.get('route_corridor') or '')))\n"
                   "rank = next((index for index, row in enumerate(ranked, 1) if str(row.get('route_corridor')) == "
                   "'harbor_commute'), 0)\n"
                   "answer = 'A' if rank == 2 else ('B' if rank == 4 else ('C' if rank == 1 else 'D'))",
  'solution_note': 'Trap: the default viewport hides later erosion; by week 156, harbor_commute falls to fourth rank '
                   'due to steady decline while coastal_express rises.'},
 {'id': 'stacked_area_04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Festival weeks show the highest total passenger counts. Is this driven by growth in core commuter '
              'routes? (A) Yes (B) No (C) Partially (D) Only in the second festival. Answer with the option letter '
              'only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "festival = [r for r in records if str(r.get('event_stage')) in {'in_festival_1', "
                   "'in_festival_2'}]\n"
                   "nonfestival = [r for r in records if str(r.get('event_stage')) not in {'in_festival_1', "
                   "'in_festival_2'}]\n"
                   'def mean(rows, corridors):\n'
                   "    values = [float(r.get('passenger_count') or 0) for r in rows if str(r.get('route_corridor')) "
                   'in corridors]\n'
                   '    return sum(values) / len(values) if values else 0.0\n'
                   "core = {'harbor_commute', 'coastal_express'}\n"
                   'core_growth = mean(festival, core) - mean(nonfestival, core)\n'
                   "shuttle_growth = mean(festival, {'festival_shuttle'}) - mean(nonfestival, {'festival_shuttle'})\n"
                   "answer = 'A' if core_growth > shuttle_growth else ('B' if shuttle_growth > core_growth else 'C')",
  'solution_note': 'Trap: peak totals are caused by festival_shuttle surges, while harbor_commute (core route) '
                   'actually declines during these same weeks.'},
 {'id': 'stacked_area_04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the share_value of festival_shuttle in week 50? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('week_index') == 50 and r.get('route_corridor') == 'festival_shuttle':\n"
                   "        answer = round(float(r['share_value']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Retrieves the normalized share of festival_shuttle during its peak dominance in the first festival '
                   'window.'},
 {'id': 'stacked_area_04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the passenger_count for island_leisure in week 100? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('week_index') == 100 and r.get('route_corridor') == 'island_leisure':\n"
                   "        answer = round(float(r['passenger_count']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': "Fetches island_leisure's absolute count in a non-festival week to contrast with its share decline "
                   'despite high volume.'},
 {'id': 'stacked_area_04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "The scenario states that 'normalized view reveals local contributor order reversals.' In absolute "
              'terms, does festival_shuttle ever exceed island_leisure in passenger_count? (A) Yes (B) No (C) Only in '
              'share, not absolute (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': 'by_week = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    week = int(r.get('week_index') or 0)\n"
                   "    corridor = str(r.get('route_corridor') or '')\n"
                   "    if corridor in {'festival_shuttle', 'island_leisure'}:\n"
                   "        by_week.setdefault(week, {})[corridor] = float(r.get('passenger_count') or 0)\n"
                   "ever = any(values.get('festival_shuttle', 0.0) > values.get('island_leisure', 0.0) for values in "
                   'by_week.values())\n'
                   "answer = 'A' if ever else 'B' ",
  'solution_note': 'Trap: the reversal happens in both absolute and share terms during festival weeks; the claim about '
                   'normalization is about visibility, not existence.'},
 {'id': 'stacked_area_04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Coastal_express starts as a minor corridor but grows steadily. By week 156, has it overtaken '
              'harbor_commute in passenger_count? (A) Yes (B) No (C) They are equal (D) harbor_commute remains higher. '
              'Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'ce_156 = 0\n'
                   'hc_156 = 0\n'
                   'for r in records:\n'
                   "    if r['week_index'] == 156:\n"
                   "        if r['route_corridor'] == 'coastal_express':\n"
                   "            ce_156 = r['passenger_count']\n"
                   "        elif r['route_corridor'] == 'harbor_commute':\n"
                   "            hc_156 = r['passenger_count']\n"
                   'if float(ce_156) > float(hc_156):\n'
                   '    answer = "A"\n'
                   'else:\n'
                   '    answer = "B"',
  'solution_note': 'Trap: the initial view suggests harbor_commute is stable, but long-term data shows coastal_express '
                   'surpasses it due to opposing trends.'}]



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _resolve_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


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


# ---------------------------------------------------------------------------
# ds context / eval / QA bundle
# ---------------------------------------------------------------------------


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文（stacked_area / line 系 field_roles）。"""
    fr = data.get("field_roles") or {}
    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "week_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or "route_corridor")
    y_fields = fr.get("y_axis_fields") or ["passenger_count"]
    y_field = str(y_fields[0]) if y_fields else "passenger_count"
    stage_field = "season_phase"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    share_by_group: Dict[str, List[float]] = {}
    fare_by_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(stage_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        if g:
            share_by_group.setdefault(g, []).append(float(r.get("share_value") or 0))
            fare_by_group.setdefault(g, []).append(float(r.get("fare_yield") or 0))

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
    # Deterministic tie-break: higher mean first in desc, then lexicographically smaller corridor name.
    rank_asc = sorted(group_mean.keys(), key=lambda k: (group_mean[k], k))
    rank_desc = sorted(group_mean.keys(), key=lambda k: (-group_mean[k], k))

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r[y_field]) for r in records if str(r.get(group_field)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    share_all = [float(r.get("share_value") or 0) for r in records]
    fare_all = [float(r.get("fare_yield") or 0) for r in records]

    def _secondary_stats(by_g: Dict[str, List[float]], flat: List[float]) -> Dict[str, Any]:
        gm = {g: sum(v) / len(v) for g, v in by_g.items()}
        rank_asc_s = sorted(gm, key=gm.get)
        return {
            "group_mean": gm,
            "group_rank_asc": rank_asc_s,
            "max": max(flat) if flat else 0.0,
        }

    raw_field_roles: Dict[str, Any] = dict(fr)
    raw_field_roles.setdefault("x_axis_field", x_field)
    raw_field_roles.setdefault("group_by_field", group_field)

    return {
        "_records": records,
        "raw_field_roles": raw_field_roles,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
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
        "multi_y_stats": {
            "share_value": _secondary_stats(share_by_group, share_all),
            "fare_yield": _secondary_stats(fare_by_group, fare_all),
        },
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
        f"Stacked area: {n} weekly records; passenger_count by route_corridor; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "stacked_area_04_instance",
        "title": title,
        "description": desc,
        "chart_type": "StackedArea",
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
    # StackedArea x-axis dataZoom (slider + inside)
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
        if active.get("metric") is not None:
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
    data = dict(data)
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
    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"
    json_show_path = out_dir / f"{stem}_show.json"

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


def find_data_files(data_path: Optional[Path]) -> List[Path]:
    if data_path and data_path.exists():
        if data_path.is_file() and _is_instance_data_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="stacked_area_04 data JSON -> HTML + QA (four files per stem)")
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--layout", type=str, default="L01")
    ap.add_argument("--all-layouts", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    tmpl_path = SCRIPT_DIR / TEMPLATE_NAME
    if not tmpl_path.is_file():
        print(f"[error] template missing: {tmpl_path}", file=sys.stderr)
        return 1
    template = tmpl_path.read_text(encoding="utf-8")
    tools_embed = load_echarts_tools_embed()

    files = find_data_files(args.data_path.resolve()) if args.data_path else []
    if not files:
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
    print(f"[data] {files[0].parent}")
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
