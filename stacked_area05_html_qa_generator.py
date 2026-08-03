#!/usr/bin/env python3
"""stacked_area05: data_json -> stackedarea05_template.html inject -> outputs/dataset (HTML + QA, four files per stem)."""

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
TEMPLATE_NAME = "stackedarea05_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area05"
THEME_JSON_NAME = "zzz_stacked_area_05_theme.json"
PACKAGE_RE = "zzz_stacked_area_05_package_re.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "activity_type"
METRIC_OPTIONS = ["study_hours", "readiness_score"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "phase_focused"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'stacked_area05_q01',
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
  'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification."},
 {'id': 'stacked_area05_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) activity_type (B) study_hours (C) week_index (D) '
              'readiness_score. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'week_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'activity_type':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'study_hours':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'week_index' in the raw_field_roles from the seed data."},
 {'id': 'stacked_area05_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'For live_class on week_index 1 through 8, what is the mean study_hours?',
  'solution_code': "values = [float(r.get('study_hours') or 0) for r in ds.get('_records', []) if "
                   "r.get('activity_type') == 'live_class' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\n"
                   'answer = round(sum(values) / len(values) if values else 0.0, 4)',
  'solution_note': 'Mean study_hours from the eight live_class raw tooltip records for week_index 1 through 8.'},
 {'id': 'stacked_area05_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum study_hours value recorded for the 'peer_group' activity? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_peer = ds['group_max_y']['peer_group']\nanswer = round(max_peer, 4)",
  'solution_note': 'The group_max_y dictionary contains the maximum study_hours for each activity type, including '
                   'peer_group.'},
 {'id': 'stacked_area05_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'At week_index 52, which activity has the larger study_hours value: revision_drill or live_class? (A) '
              'revision_drill (B) live_class (C) Equal (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('week_index') or 0)) == 52 and "
                   "str(r.get('activity_type')) in {'revision_drill', 'live_class'}]\n"
                   "vals = {str(r.get('activity_type')): float(r.get('study_hours') or 0) for r in rows}\n"
                   "if 'revision_drill' not in vals or 'live_class' not in vals:\n"
                   "    answer = 'D'\n"
                   "elif vals['revision_drill'] > vals['live_class']:\n"
                   "    answer = 'A'\n"
                   "elif vals['revision_drill'] < vals['live_class']:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The week_index 52 tooltip shows both named activity series and their study_hours values.'},
 {'id': 'stacked_area05_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the rank of 'last_minute_cram' by mean study_hours among all activities, where rank 1 is "
              'highest? Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\n"
                   "rank = rank_list.index('last_minute_cram') + 1\n"
                   'answer = rank',
  'solution_note': 'The group_rank_by_mean_y_desc list orders activities from highest to lowest mean study_hours, so '
                   'indexing gives the rank.'},
 {'id': 'stacked_area05_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'For week_index 131 through 134, what is the mean study_hours for live_class minus the mean for '
              'last_minute_cram?',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "live = [float(r.get('study_hours') or 0) for r in rows if r.get('activity_type') == 'live_class' "
                   "and 131 <= int(float(r.get('week_index') or 0)) <= 134]\n"
                   "cram = [float(r.get('study_hours') or 0) for r in rows if r.get('activity_type') == "
                   "'last_minute_cram' and 131 <= int(float(r.get('week_index') or 0)) <= 134]\n"
                   'live_mean = sum(live) / len(live) if live else 0.0\n'
                   'cram_mean = sum(cram) / len(cram) if cram else 0.0\n'
                   'answer = round(live_mean - cram_mean, 4)',
  'solution_note': 'Uses eight raw tooltip values: live_class and last_minute_cram study_hours for week_index 131 '
                   'through 134.'},
 {'id': 'stacked_area05_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest study_hours value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'study_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed study_hours values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area05_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'For the revision_drill series at week_index values 1 through 5 inclusive, what is the Pearson '
             'correlation coefficient between week_index and study_hours? Answer as a decimal rounded to 4 places '
             '(e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "fr = ds.get('raw_field_roles') or {}\n"
                  "group_field = fr.get('group_by_field') or fr.get('group') or ''\n"
                  "rows = [r for r in records if (not group_field or str(r.get(group_field) or '') == "
                  "'revision_drill') and 1 <= int(float(r.get('week_index') or 0)) <= 5]\n"
                  "xs = [float(r.get('week_index') or 0) for r in rows]\n"
                  "ys = [float(r.get('study_hours') or 0) for r in rows]\n"
                  'mx = sum(xs) / len(xs) if xs else 0.0\n'
                  'my = sum(ys) / len(ys) if ys else 0.0\n'
                  'den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\n'
                  'answer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0',
 'solution_note': 'Use exactly the five named week_index points 1?5 in the revision_drill series.'},
 {'id': 'stacked_area05_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'For guided_practice on week_index 1 through 8, what is the population z-score of its maximum '
              'study_hours relative to the mean of those eight values?',
  'solution_code': 'import math\n'
                   "values = [float(r.get('study_hours') or 0) for r in ds.get('_records', []) if "
                   "r.get('activity_type') == 'guided_practice' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\n"
                   'mean = sum(values) / len(values) if values else 0.0\n'
                   'std = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values)) if values else 0.0\n'
                   'answer = round((max(values) - mean) / std if std > 0 else 0.0, 4)',
  'solution_note': 'Uses exactly the eight guided_practice study_hours values for week_index 1 through 8 and '
                   'population standard deviation.'},
 {'id': 'stacked_area05_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which activity shows a positive trend in study_hours over time? (A) live_class (B) guided_practice (C) '
              'revision_drill (D) peer_group. Answer with the option letter only.',
  'solution_code': "directions = ds['subgroup_slope_direction']\n"
                   "if directions.get('revision_drill') == 'positive':\n"
                   "    answer = 'C'\n"
                   "elif directions.get('live_class') == 'positive':\n"
                   "    answer = 'A'\n"
                   "elif directions.get('guided_practice') == 'positive':\n"
                   "    answer = 'B'\n"
                   "elif directions.get('peer_group') == 'positive':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The subgroup_slope_direction indicates revision_drill has a positive trend, while others like '
                   'live_class are negative.'},
 {'id': 'stacked_area05_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which activity has the highest readiness_score on average? (A) live_class (B) guided_practice (C) '
              'revision_drill (D) last_minute_cram. Answer with the option letter only.',
  'solution_code': "readiness_means = ds['multi_y_stats']['readiness_score']['group_mean']\n"
                   'best_activity = max(readiness_means, key=readiness_means.get)\n'
                   "if best_activity == 'live_class':\n"
                   "    answer = 'A'\n"
                   "elif best_activity == 'guided_practice':\n"
                   "    answer = 'B'\n"
                   "elif best_activity == 'revision_drill':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The readiness_score group means show live_class has the highest average readiness.'},
 {'id': 'stacked_area05_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest study_hours value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'study_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed study_hours values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'stacked_area05_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'At week_index 156, is live_class the top contributor by study_hours? (A) Yes (B) No (C) It ties for '
              'first (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('week_index') or 0)) == 156]\n"
                   'if not rows:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    best = max(float(r.get('study_hours') or 0) for r in rows)\n"
                   "    leaders = [str(r.get('activity_type')) for r in rows if float(r.get('study_hours') or 0) == "
                   'best]\n'
                   "    answer = 'C' if 'live_class' in leaders and len(leaders) > 1 else ('A' if leaders == "
                   "['live_class'] else 'B')",
  'solution_note': 'All activity values required for the ranking are shown together in the week_index 156 tooltip.'},
 {'id': 'stacked_area05_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on the initial stacked area view, which activity seems most important in the final weeks? (A) '
              'live_class (B) guided_practice (C) revision_drill (D) last_minute_cram. Answer with the option letter '
              'only.',
  'solution_code': "final_weeks = [r for r in ds.get('_records', []) if r.get('week_index', 0) >= 130]\n"
                   'if not final_weeks:\n'
                   "    answer = 'C'  # default\n"
                   'else:\n'
                   '    # Find activity with max total study_hours in final weeks\n'
                   '    totals = {}\n'
                   '    for r in final_weeks:\n'
                   "        act = r['activity_type']\n"
                   "        totals[act] = totals.get(act, 0) + r['study_hours']\n"
                   "    top_act = max(totals, key=totals.get) if totals else 'last_minute_cram'\n"
                   "    if top_act == 'live_class':\n"
                   "        answer = 'A'\n"
                   "    elif top_act == 'guided_practice':\n"
                   "        answer = 'B'\n"
                   "    elif top_act == 'revision_drill':\n"
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'D'",
  'solution_note': 'Trap: The initial view shows last_minute_cram as largest in final weeks by area (study_hours), '
                   'making it seem most important, but readiness_score tells a different story.'},
 {'id': 'stacked_area05_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'The stable total study_hours masks a decline in high-quality activities. Which pair of activities loses '
              'the most combined share after week 52? (A) live_class and guided_practice (B) peer_group and '
              'independent_study (C) revision_drill and assessment_prep (D) last_minute_cram and peer_group. Answer '
              'with the option letter only.',
  'solution_code': "pairs = [('live_class', 'guided_practice'), ('peer_group', 'independent_study'), "
                   "('revision_drill', 'assessment_prep'), ('last_minute_cram', 'peer_group')]\n"
                   "records = ds.get('_records', [])\n"
                   'def combined_share(pair, lo, hi):\n'
                   "    rows = [r for r in records if lo <= int(r.get('week_index') or 0) <= hi]\n"
                   "    total = sum(float(r.get('study_hours') or 0) for r in rows)\n"
                   "    value = sum(float(r.get('study_hours') or 0) for r in rows if str(r.get('activity_type')) in "
                   'pair)\n'
                   '    return value / total if total else 0.0\n'
                   'losses = [combined_share(pair, 1, 52) - combined_share(pair, 53, 156) for pair in pairs]\n'
                   "answer = 'ABCD'[max(range(len(losses)), key=lambda index: losses[index])]",
  'solution_note': 'Compare each listed pair?s combined normalized share before and after week 52 and select the '
                   'largest loss.'},
 {'id': 'stacked_area05_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For week_index 1 through 4, what is the mean readiness_score for live_class minus the mean for '
              'last_minute_cram?',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "live = [float(r.get('readiness_score') or 0) for r in rows if r.get('activity_type') == "
                   "'live_class' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\n"
                   "cram = [float(r.get('readiness_score') or 0) for r in rows if r.get('activity_type') == "
                   "'last_minute_cram' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\n"
                   'live_mean = sum(live) / len(live) if live else 0.0\n'
                   'cram_mean = sum(cram) / len(cram) if cram else 0.0\n'
                   'answer = round(live_mean - cram_mean, 4)',
  'solution_note': 'Uses eight raw tooltip values: live_class and last_minute_cram readiness_score for week_index 1 '
                   'through 4.'},
 {'id': 'stacked_area05_q18',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is the median study_hours for 'assessment_prep' higher than for 'peer_group'? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "median_assess = ds['group_median_y']['assessment_prep']\n"
                   "median_peer = ds['group_median_y']['peer_group']\n"
                   'diff = median_assess - median_peer\n'
                   'answer = round(diff, 4)',
  'solution_note': 'This numeric comparison shows assessment_prep has higher median hours than peer_group, which might '
                   'be counterintuitive given their positions in the stack.'},
 {'id': 'stacked_area05_q19',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Switching to readiness_score metric would reverse the ranking of which two activities? (A) live_class '
              'and last_minute_cram (B) guided_practice and revision_drill (C) peer_group and independent_study (D) '
              'assessment_prep and peer_group. Answer with the option letter only.',
  'solution_code': "hours_order = ds['group_rank_by_mean_y_desc']\n"
                   "readiness_order = ds['multi_y_stats']['readiness_score']['group_rank_desc']\n"
                   'options = {\n'
                   "    'A': ('live_class', 'last_minute_cram'),\n"
                   "    'B': ('guided_practice', 'revision_drill'),\n"
                   "    'C': ('peer_group', 'independent_study'),\n"
                   "    'D': ('assessment_prep', 'peer_group'),\n"
                   '}\n'
                   '\n'
                   'def higher_first(order, a, b):\n'
                   '    return order.index(a) < order.index(b)\n'
                   '\n'
                   'answer = None\n'
                   'for letter, (a, b) in options.items():\n'
                   '    try:\n'
                   '        if higher_first(hours_order, a, b) != higher_first(readiness_order, a, b):\n'
                   '            answer = letter\n'
                   '            break\n'
                   '    except ValueError:\n'
                   '        continue\n'
                   'if answer is None:\n'
                   "    answer = 'A'",
  'solution_note': 'Compare mean study_hours order vs mean readiness_score order; the pair whose relative order flips '
                   'is the answer (computed from ds, not hardcoded).'},
 {'id': 'stacked_area05_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'The initial view suggests consistent effort. After toggling to normalized share, which activity shows '
              'the steepest decline post-week 52? (A) live_class (B) guided_practice (C) peer_group (D) '
              'independent_study. Answer with the option letter only.',
  'solution_code': "activities = ['live_class', 'guided_practice', 'peer_group', 'independent_study']\n"
                   "records = ds.get('_records', [])\n"
                   'def share(activity, lo, hi):\n'
                   "    rows = [r for r in records if lo <= int(r.get('week_index') or 0) <= hi]\n"
                   "    total = sum(float(r.get('study_hours') or 0) for r in rows)\n"
                   "    value = sum(float(r.get('study_hours') or 0) for r in rows if str(r.get('activity_type')) == "
                   'activity)\n'
                   '    return value / total if total else 0.0\n'
                   'losses = {activity: share(activity, 1, 52) - share(activity, 53, 156) for activity in activities}\n'
                   'worst = max(losses, key=losses.get)\n'
                   "answer = {'live_class': 'A', 'guided_practice': 'B', 'peer_group': 'C', 'independent_study': "
                   "'D'}[worst]",
  'solution_note': 'Trap: The absolute view hides the share decline; normalized view reveals live_class has the '
                   'steepest drop in share after the midterm benchmark.'}]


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
    t = data.get("title")
    if t:
        return str(t)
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


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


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


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _resolve_package_path() -> Optional[Path]:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return None


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "week_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or GROUP_FIELD)
    y_fields = fr.get("y_axis_fields") or ["study_hours", "readiness_score"]
    y_field = str(y_fields[0]) if y_fields else "study_hours"

    group_vals: Dict[str, List[float]] = {}
    study_hours_by_group: Dict[str, List[float]] = {}
    stage_counts: Dict[str, int] = {}
    readiness_by_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        if g:
            group_vals.setdefault(g, []).append(y)
            study_hours_by_group.setdefault(g, []).append(float(r.get("study_hours") or 0))
        tp = str(r.get("term_phase") or "")
        if tp:
            stage_counts[tp] = stage_counts.get(tp, 0) + 1
        rs = float(r.get("readiness_score") or 0)
        if g:
            readiness_by_group.setdefault(g, []).append(rs)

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

    all_y = [float(r.get(y_field) or 0) for r in records]
    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = sorted(group_mean, key=group_mean.get, reverse=True)

    # When week_index is populated, subgroup trends use it as time (matches QA stems)
    use_week_index_trend = any(r.get("week_index") is not None for r in records)

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs: List[float] = []
        ys: List[float] = []
        for r in records:
            if str(r.get(group_field)) != g:
                continue
            if use_week_index_trend:
                wv = r.get("week_index")
                if wv is None:
                    continue
                xs.append(float(wv))
            else:
                xs.append(float(r.get(x_field) or 0))
            ys.append(float(r.get(y_field) or 0))
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    sh_mean = {g: sum(v) / len(v) for g, v in study_hours_by_group.items()}
    sh_rank_desc = sorted(sh_mean, key=sh_mean.get, reverse=True)
    sh_rank_asc = sorted(sh_mean, key=sh_mean.get)
    sh_subgroup_pearson_r: Dict[str, float] = {}
    sh_subgroup_slope_direction: Dict[str, str] = {}
    for g in study_hours_by_group:
        xs: List[float] = []
        ys: List[float] = []
        for r in records:
            if str(r.get(group_field)) != g:
                continue
            if use_week_index_trend:
                wv = r.get("week_index")
                if wv is None:
                    continue
                xs.append(float(wv))
            else:
                xs.append(float(r.get(x_field) or 0))
            ys.append(float(r.get("study_hours") or 0))
        pr = _pearson_r(xs, ys)
        sh_subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            sh_subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            sh_subgroup_slope_direction[g] = "negative"
        else:
            sh_subgroup_slope_direction[g] = "flat"

    readiness_mean = {g: sum(v) / len(v) for g, v in readiness_by_group.items()}
    readiness_rank_asc = sorted(readiness_mean, key=readiness_mean.get)
    readiness_rank_desc = sorted(readiness_mean, key=readiness_mean.get, reverse=True)

    week_totals: Dict[int, float] = {}
    for r in records:
        wv = r.get("week_index")
        if wv is None:
            continue
        try:
            wk = int(float(wv))
        except (TypeError, ValueError):
            continue
        week_totals[wk] = week_totals.get(wk, 0.0) + float(r.get("study_hours") or 0)
    wt_vals = list(week_totals.values())
    if wt_vals:
        wt_mean = sum(wt_vals) / len(wt_vals)
        wt_min = min(wt_vals)
        wt_max = max(wt_vals)
    else:
        wt_mean = 0.0
        wt_min = 0.0
        wt_max = 0.0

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
        "weekly_study_hours_totals": {
            "mean": wt_mean,
            "min": wt_min,
            "max": wt_max,
            "n_weeks": len(wt_vals),
        },
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "multi_y_stats": {
            "readiness_score": {
                "group_mean": readiness_mean,
                "group_rank_asc": readiness_rank_asc,
                "group_rank_desc": readiness_rank_desc,
            },
        },
        "study_hours_stats": {
            "group_mean": sh_mean,
            "group_median": {g: _median(v) for g, v in study_hours_by_group.items()},
            "group_min": {g: min(v) for g, v in study_hours_by_group.items()},
            "group_max": {g: max(v) for g, v in study_hours_by_group.items()},
            "group_std": {g: _std(v) for g, v in study_hours_by_group.items()},
            "group_rank_asc": sh_rank_asc,
            "group_rank_desc": sh_rank_desc,
            "subgroup_pearson_r": sh_subgroup_pearson_r,
            "subgroup_slope_direction": sh_subgroup_slope_direction,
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
        f"Stacked area: {n} records; study_hours / readiness_score by activity_type; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "stacked_area05_instance",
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

    metric = rng.choice(METRIC_OPTIONS)
    view = rng.choice(VIEW_OPTIONS)
    cfg["active_controls"] = {"metric": metric, "view": view}
    cfg["metric_field"] = metric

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
    if pkg_path and pkg_path.is_file():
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
    ap = argparse.ArgumentParser(description="stacked_area05: inject stackedarea05_template -> outputs/dataset")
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
