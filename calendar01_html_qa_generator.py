#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_ID = "calendar_01"
CHART_TYPE = "calendar"
TEMPLATE_NAME = "calendar01_template.html"
PACKAGE_NAME = "zzz_calendar_01_package_re.json"
QA_SAMPLE_SIZE = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda layout_id, chart_type: {}  # type: ignore
    get_layouts_for_chart = lambda chart_type: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'calendar_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the dispatch completion rates over time? (A) Line chart  (B) '
              'Calendar heatmap  (C) Bar chart  (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'calendar')\n"
                   "if chart_type == 'calendar':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'calendar' in the package specification."},
 {'id': 'calendar_01_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'Which field is used to color the cells in the default view of the chart? (A) order_volume  (B) '
              'staffing_gap  (C) dispatch_completion_rate  (D) weekday. Answer with the option letter only.',
  'solution_code': "value_field = ds['raw_field_roles']['value']\n"
                   "if value_field == 'dispatch_completion_rate':\n"
                   "    answer = 'C'\n"
                   "elif value_field == 'order_volume':\n"
                   "    answer = 'A'\n"
                   "elif value_field == 'staffing_gap':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The 'value' role in raw_field_roles maps to 'dispatch_completion_rate', which drives cell "
                   'coloring.'},
 {'id': 'calendar_01_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Are any calendar days labeled post_promotion? (A) Yes (B) No. Answer with the option letter only.',
  'solution_code': "answer = 'A' if int(ds.get('stage_counts', {}).get('post_promotion', 0)) > 0 else 'B'",
  'solution_note': 'Check whether the named visible stage occurs; this is a comparison/existence question.'},
 {'id': 'calendar_01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the lowest dispatch completion rate observed on any Friday? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "min_friday = ds['group_min_y'].get('Friday', 0)\nanswer = round(min_friday, 4)",
  'solution_note': 'Retrieved directly from the precomputed group-wise minimum for Friday.'},
 {'id': 'calendar_01_q05',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean dispatch completion rate over the first eight daily observations in chronological '
              'order (by calendar date)? Use every available day if fewer than eight exist.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "df, vf = fr['date'], fr['value']\n"
                   "chron = sorted(records, key=lambda r: str(r.get(df) or ''))\n"
                   'slice_r = chron[:8]\n'
                   'if not slice_r:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    answer = round(sum(float(r.get(vf) or 0) for r in slice_r) / len(slice_r), 4)',
  'solution_note': 'Sorts records by the configured date field, takes the first eight value-field entries, and '
                   'averages them.'},
 {'id': 'calendar_01_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what is the largest dispatch completion rate shown in a calendar tooltip? '
              'Answer as displayed.',
  'solution_code': 'by_date = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    date = str(r.get('date') or '')\n"
                   "    by_date.setdefault(date, []).append(float(r.get('dispatch_completion_rate') or 0))\n"
                   'values = [round(sum(vals) / len(vals), 2) for vals in by_date.values() if vals]\n'
                   'answer = max(values) if values else 0.0',
  'solution_note': 'Compare visible dispatch-completion values in calendar tooltips; no anomaly flag is required.'},
 {'id': 'calendar_01_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the mean dispatch completion rate on Fridays in the 'post_promotion' window, using only the "
              'first eight such Friday observations in chronological order (by calendar date)? Use every matching day '
              'if fewer than eight exist.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "df, gf, vf = fr['date'], fr['group'], fr['value']\n"
                   "filtered = [r for r in records if r.get(gf) == 'Friday' and r.get('promotion_cycle') == "
                   "'post_promotion']\n"
                   "filtered = sorted(filtered, key=lambda r: str(r.get(df) or ''))[:8]\n"
                   'if filtered:\n'
                   '    total = sum(float(r[vf]) for r in filtered)\n'
                   '    answer = round(total / len(filtered), 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Filters to post-promotion Fridays, sorts by date, takes the first eight rows, then averages the '
                   'value field.'},
 {'id': 'calendar_01_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Take the first four Tuesday observations and the first four Friday observations in chronological order. '
              'What is the mean dispatch completion rate of the Tuesday four minus the mean of the Friday four?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "df, gf, vf = fr['date'], fr['group'], fr['value']\n"
                   "chron = sorted(records, key=lambda r: str(r.get(df) or ''))\n"
                   "tue = [float(r.get(vf) or 0) for r in chron if r.get(gf) == 'Tuesday'][:4]\n"
                   "fri = [float(r.get(vf) or 0) for r in chron if r.get(gf) == 'Friday'][:4]\n"
                   'answer = round(sum(tue) / 4 - sum(fri) / 4, 4) if len(tue) == 4 and len(fri) == 4 else 0.0',
  'solution_note': 'Uses four chronological Tuesday tooltip values and four chronological Friday tooltip values only.'},
 {'id': 'calendar_01_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many Fridays have a dispatch completion rate below 65.0? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "gf, vf = fr['group'], fr['value']\n"
                   "count = sum(1 for r in records if r.get(gf) == 'Friday' and float(r.get(vf, 0) or 0) < 65.0)\n"
                   'answer = int(count)',
  'solution_note': 'Counts Fridays with completion rates under 65.0 by scanning all records.'},
 {'id': 'calendar_01_q10',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which weekday has the higher visible maximum dispatch completion rate: (A) Saturday (B) Friday (C) They '
              'are equal. Answer with the option letter only.',
  'solution_code': "sat = float(ds.get('group_max_y', {}).get('Saturday', 0.0))\n"
                   "fri = float(ds.get('group_max_y', {}).get('Friday', 0.0))\n"
                   "answer = 'A' if sat > fri else ('B' if fri > sat else 'C')",
  'solution_note': 'Compare the two named weekday maxima.'},
 {'id': 'calendar_01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which weekday shows the greatest standard deviation in dispatch completion rates, indicating highest '
              'variability? (A) Monday  (B) Wednesday  (C) Friday  (D) Sunday. Answer with the option letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'max_weekday = max(stds, key=stds.get)\n'
                   "if max_weekday == 'Friday':\n"
                   "    answer = 'C'\n"
                   "elif max_weekday == 'Monday':\n"
                   "    answer = 'A'\n"
                   "elif max_weekday == 'Wednesday':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Friday has the highest standard deviation due to recurring post-promotion slumps.'},
 {'id': 'calendar_01_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Does the mean dispatch completion rate increase or decrease from Monday to Friday? (A) Increases  (B) '
              'Decreases  (C) No clear trend  (D) Peaks on Wednesday. Answer with the option letter only.',
  'solution_code': "means = ds['group_mean_y']\n"
                   "mon_to_fri = [means.get(d, 0) for d in ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']]\n"
                   'if mon_to_fri == sorted(mon_to_fri, reverse=True):\n'
                   "    answer = 'B'\n"
                   'elif mon_to_fri == sorted(mon_to_fri):\n'
                   "    answer = 'A'\n"
                   "elif means.get('Wednesday', 0) == max(mon_to_fri):\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The sequence of means shows a general decline from Monday to Friday.'},
 {'id': 'calendar_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the mean dispatch completion rate for post-promotion Fridays lower than the mean for other '
              'post-promotion dates? (A) Yes (B) No (C) No data (D) Equal. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[]); "
                   "v=(ds.get('raw_field_roles')or{}).get('value','dispatch_completion_rate'); post=[r for r in rows "
                   "if r.get('promotion_cycle')=='post_promotion']; a=[float(r.get(v)or 0) for r in post if "
                   "r.get('weekday')=='Friday']; b=[float(r.get(v)or 0) for r in post if r.get('weekday')!='Friday']; "
                   "answer='C' if not a or not b else ('A' if sum(a)/len(a)<sum(b)/len(b) else ('D' if "
                   "sum(a)/len(a)==sum(b)/len(b) else 'B'))",
  'solution_note': 'Compares Fridays with the other dates within the same post-promotion window.'},
 {'id': 'calendar_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, promotion days appear as the worst performers. Are post-promotion Fridays actually '
              'worse on average than promotion days? (A) Yes  (B) No  (C) They are equal  (D) Depends on the event. '
              'Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "gf, vf = fr['group'], fr['value']\n"
                   "promo_days = [float(r[vf]) for r in records if r.get('promotion_flag')]\n"
                   "post_fridays = [float(r[vf]) for r in records if r.get(gf) == 'Friday' and "
                   "r.get('promotion_cycle') == 'post_promotion']\n"
                   'if promo_days and post_fridays:\n'
                   '    avg_promo = sum(promo_days) / len(promo_days)\n'
                   '    avg_post_fri = sum(post_fridays) / len(post_fridays)\n'
                   '    if avg_post_fri < avg_promo:\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: Promotion days look bad visually, but post-promotion Fridays have lower average completion '
                   'rates, revealing a reversal.'},
 {'id': 'calendar_01_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Monthly averages suggest stable performance above 85%. Does this hold true for every individual Friday '
              'in post-promotion windows? (A) Yes  (B) No  (C) Only in Q1  (D) Cannot be verified. Answer with the '
              'option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "gf, vf = fr['group'], fr['value']\n"
                   "post_fridays = [r for r in records if r.get(gf) == 'Friday' and r.get('promotion_cycle') == "
                   "'post_promotion']\n"
                   'all_above_85 = all(float(r[vf]) >= 85.0 for r in post_fridays)\n'
                   "answer = 'B' if not all_above_85 else 'A'",
  'solution_note': 'Trap: Monthly averages mask that many post-promotion Fridays fall well below 85%, some even below '
                   '65%.'},
 {'id': 'calendar_01_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Is the mean dispatch completion rate for post-promotion Fridays lower than the full-calendar mean? (A) '
              'Yes (B) No (C) No data (D) Equal. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[]); "
                   "v=(ds.get('raw_field_roles')or{}).get('value','dispatch_completion_rate'); a=[float(r.get(v)or 0) "
                   "for r in rows if r.get('weekday')=='Friday' and r.get('promotion_cycle')=='post_promotion']; "
                   "b=[float(r.get(v)or 0) for r in rows]; answer='C' if not a or not b else ('A' if "
                   "sum(a)/len(a)<sum(b)/len(b) else ('D' if sum(a)/len(a)==sum(b)/len(b) else 'B'))",
  'solution_note': 'Defines the comparison as the post-promotion Friday mean versus the full-calendar mean.'},
 {'id': 'calendar_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the mean dispatch completion rate for the eight consecutive calendar dates from 2023-01-09 '
              'through 2023-01-16, inclusive?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "df, vf = fr['date'], fr['value']\n"
                   "want = {'2023-01-09', '2023-01-10', '2023-01-11', '2023-01-12', '2023-01-13', '2023-01-14', "
                   "'2023-01-15', '2023-01-16'}\n"
                   "rows = [r for r in records if str(r.get(df) or '') in want]\n"
                   'answer = round(sum(float(r.get(vf) or 0) for r in rows) / len(rows), 4) if len(rows) == 8 else 0.0',
  'solution_note': 'An explicit eight-date range; no value-dependent selection is required.'},
 {'id': 'calendar_01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the maximum visible dispatch completion rate among post_promotion Fridays? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "fr = ds.get('raw_field_roles') or {}\n"
                   "gf, vf = fr.get('group', 'weekday'), fr.get('value', 'dispatch_completion_rate')\n"
                   "values = [float(r.get(vf) or 0) for r in records if str(r.get(gf) or '') == 'Friday' and "
                   "str(r.get('promotion_cycle') or '') == 'post_promotion']\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Use the visible extreme in the named post_promotion Friday subset.'},
 {'id': 'calendar_01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Across all six after-event windows, is the mean Friday dispatch completion rate lower than the mean for '
              'other dates within every window? (A) Yes (B) No (C) No data (D) Fewer than six windows. Answer with the '
              'option letter only.',
  'solution_code': "rows=ds.get('_records',[]); "
                   "v=(ds.get('raw_field_roles')or{}).get('value','dispatch_completion_rate'); w={};\n"
                   'for r in rows:\n'
                   " s=str(r.get('stage_code')or'');\n"
                   " if s.startswith('after_event_'): w.setdefault(s,[[],[]])[0 if r.get('weekday')=='Friday' else "
                   '1].append(float(r.get(v)or 0))\n'
                   "answer='D' if len(w)!=6 else ('C' if any(not x[0] or not x[1] for x in w.values()) else ('A' if "
                   "all(sum(x[0])/len(x[0])<sum(x[1])/len(x[1]) for x in w.values()) else 'B'))",
  'solution_note': 'Uses the six event-specific after-event windows.'},
 {'id': 'calendar_01_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When comparing weekdays by mean dispatch completion rate, does Friday rank last both in the full '
              'dataset and within the post-promotion window? (A) Yes for both  (B) Yes overall, but not in '
              'post-promotion  (C) No overall, but yes in post-promotion  (D) No for both. Answer with the option '
              'letter only.',
  'solution_code': "rank_map = ds['group_rank_by_mean_y_asc']\n"
                   'overall_rank = min(rank_map, key=lambda k: rank_map[k])\n'
                   "records = ds.get('_records', [])\n"
                   "fr = ds['raw_field_roles']\n"
                   "gf, vf = fr['group'], fr['value']\n"
                   "post_records = [r for r in records if r.get('promotion_cycle') == 'post_promotion']\n"
                   'if not post_records:\n'
                   "    post_rank = ''\n"
                   'else:\n'
                   '    weekday_means = {}\n'
                   '    for r in post_records:\n'
                   '        wd = r[gf]\n'
                   '        if wd not in weekday_means:\n'
                   '            weekday_means[wd] = []\n'
                   '        weekday_means[wd].append(float(r[vf]))\n'
                   '    post_means = {wd: sum(vals)/len(vals) for wd, vals in weekday_means.items()}\n'
                   '    post_rank = min(post_means, key=post_means.get)\n'
                   '\n'
                   "if overall_rank == 'Friday' and post_rank == 'Friday':\n"
                   "    answer = 'A'\n"
                   "elif overall_rank == 'Friday' and post_rank != 'Friday':\n"
                   "    answer = 'B'\n"
                   "elif overall_rank != 'Friday' and post_rank == 'Friday':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Friday ranks last overall, and also has the lowest mean in the post-promotion window, so the '
                   'reversal is in visibility, not rank.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def save_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    payload = data.get("payload") or {}
    records = payload.get("records")
    if isinstance(records, list):
        return records
    records = data.get("records")
    return records if isinstance(records, list) else []


def pick_title(data: Dict[str, Any], script_dir: Path) -> str:
    if data.get("title"):
        return str(data["title"])
    package_path = script_dir / PACKAGE_NAME
    if package_path.is_file():
        package = load_json(package_path)
        title = package.get("theme", {}).get("title")
        if title:
            return str(title)
    return THEME_ID


def load_tools_embed() -> str:
    tools_path = REPO_ROOT / "echarts_tools.json"
    if not tools_path.is_file():
        return "[]"
    raw = tools_path.read_text(encoding="utf-8").strip()
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        return "[]"
    return raw or "[]"


def choose_layouts(requested: str, all_layouts: bool) -> List[str]:
    if requested:
        return [requested]
    layouts = [str(item.get("id")) for item in get_layouts_for_chart(CHART_TYPE) if item.get("id")]
    if not layouts:
        layouts = ["L01"]
    return layouts if all_layouts else [layouts[0]]


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = dict(data.get("field_roles") or {})
    date_f = str(fr.get("date") or "date")
    value_f = str(fr.get("value") or fr.get("value_field") or "")
    group_f = str(fr.get("group") or fr.get("group_by_field") or "")

    group_vals: defaultdict[str, List[float]] = defaultdict(list)
    for r in records:
        g = str(r.get(group_f) or "")
        if g:
            group_vals[g].append(float(r.get(value_f) or 0.0))
    all_y = [float(r.get(value_f) or 0.0) for r in records]

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        m = sum(vals) / len(vals)
        return (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_median_y = {g: _median(v) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_std_y = {g: _std(v) for g, v in group_vals.items()}

    sorted_groups = sorted(group_mean_y, key=lambda k: group_mean_y[k])
    group_rank_by_mean_y_asc = {k: i + 1 for i, k in enumerate(sorted_groups)}

    stage_counts: Dict[str, int] = {}
    for r in records:
        cyc = str(r.get("promotion_cycle") or "")
        stage_counts[cyc] = stage_counts.get(cyc, 0) + 1

    flag_counts: Dict[str, int] = {}
    for r in records:
        if r.get("anomaly_window_flag"):
            flag_counts["anomaly_window_flag"] = flag_counts.get("anomaly_window_flag", 0) + 1

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0

    # QA solution_code 使用 fr['value'] / fr['group']；与聚合逻辑对齐，补全 value_field、group_by_field 别名
    raw_field_roles = dict(fr)
    if value_f:
        raw_field_roles["value"] = value_f
    if group_f:
        raw_field_roles["group"] = group_f
    if date_f:
        raw_field_roles["date"] = date_f

    return {
        "_records": records,
        "field_mapping": {"x_field": date_f, "y_field": value_f},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": _median(all_y),
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": raw_field_roles,
        "chart_type": str(data.get("chart_type") or CHART_TYPE),
        "theme_id": str(data.get("theme_id") or THEME_ID),
        "stage_counts": stage_counts,
        "flag_counts": flag_counts,
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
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
    n_days = len(records)
    mode = str(data.get("scenario_mode") or "")
    desc = (
        f"Calendar heatmap: {n_days} daily cells; weekday grouping; promotion_cycle windows; "
        f"metrics include dispatch completion, order volume, staffing gap. Scenario: {mode}. "
        f"Story focus: {sm.get('focus_weekday', 'Friday')} vs promotion recovery."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_ID),
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": ["hover", "click", "in_context_click"],
        "qa_pairs": qa_pairs,
    }


# === show_config 随机化（Calendar 无 legend：跳过规则 1；无 dataZoom 的 theme 不输出 data_zoom）===
CONTROL_METRIC_FALLBACK: List[str] = [
    "dispatch_completion_rate",
    "order_volume",
    "staffing_gap",
]


def _calendar_cycle_options(records: List[Dict[str, Any]]) -> List[str]:
    """与 template 中 cycleOptions() 一致：仅包含数据中出现的 cycle。"""
    seen: Dict[str, bool] = {}
    for r in records:
        cyc = str(r.get("promotion_cycle") or "")
        if cyc:
            seen[cyc] = True
    ordered = ["pre_promotion", "during_promotion", "post_promotion"]
    return ["all"] + [x for x in ordered if seen.get(x)]


def _calendar_group_options(
    records: List[Dict[str, Any]], data: Dict[str, Any]
) -> List[str]:
    """与 template 中 groupOpts 一致。"""
    fr = data.get("field_roles") or {}
    chart_cfg = data.get("chart_config") or {}
    sc = chart_cfg.get("series_configuration") or {}
    group_f = str(fr.get("group") or sc.get("group_by_field") or "")
    if not group_f:
        return ["all"]
    groups: List[str] = []
    seen: set[str] = set()
    for r in records:
        g = str(r.get(group_f) or "")
        if g and g not in seen:
            seen.add(g)
            groups.append(g)
    groups.sort()
    return ["all"] + groups


def _calendar_view_options(data: Dict[str, Any]) -> List[str]:
    """与 template 中 viewOptions() 一致。"""
    opts = ["full"]
    sm = data.get("story_metadata") or {}
    dv = data.get("default_viewport") or sm.get("default_viewport")
    if isinstance(dv, dict) and str(dv.get("unit") or "") == "day":
        opts.append("default")
    if sm.get("cluster_month"):
        opts.append("cluster")
    return opts


def _calendar_preset_options(data: Dict[str, Any]) -> List[str]:
    """与 template 中 presetOptions() 一致。"""
    base = ["all", "post_promo_fridays", "promotion_days", "recovery_window", "weekends"]
    sm = data.get("story_metadata") or {}
    if sm.get("cluster_month"):
        base = base + ["cluster_month"]
    return base


def build_show_config(stem: str, data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    records = extract_records(data)
    chart_cfg = data.get("chart_config") or {}
    metric_opts = chart_cfg.get("metric_fields") or CONTROL_METRIC_FALLBACK
    metric_opts = [str(m) for m in metric_opts if m] or list(CONTROL_METRIC_FALLBACK)
    metric_choice = rng.choice(metric_opts)

    cycle_opts = _calendar_cycle_options(records) or ["all"]
    preset_opts = _calendar_preset_options(data)
    view_opts = _calendar_view_options(data)
    group_opts = _calendar_group_options(records, data)

    active: Dict[str, str] = {
        "metric": metric_choice,
        "cycle": rng.choice(cycle_opts),
        "preset": rng.choice(preset_opts),
        "view": rng.choice(view_opts),
        "group": rng.choice(group_opts),
    }
    cfg: Dict[str, Any] = {"active_controls": active, "metric_field": metric_choice}
    return cfg


def scan_data_files(script_dir: Path, positional: str, data_dir_arg: str) -> List[Path]:
    if positional:
        path = Path(positional)
        if path.is_dir():
            return sorted(path.glob("*.json"))
        return [path]
    base = Path(data_dir_arg) if data_dir_arg else (script_dir / "outputs" / "data_json")
    return sorted(base.glob("*.json"))


def load_package(script_dir: Path) -> Dict[str, Any]:
    package_path = script_dir / PACKAGE_NAME
    if package_path.is_file():
        return load_json(package_path)
    return {"chart_type": CHART_TYPE}


def process_one(
    data_path: Path,
    out_dir: Path,
    layout_id: str,
    overwrite: bool,
    template: str,
    tools_embed: str,
    pkg: Dict[str, Any],
) -> Tuple[bool, str]:
    data = load_json(data_path)
    if not data.get("seed_id"):
        return False, "no seed_id"
    records = extract_records(data)
    if not records:
        return False, f"no records in {data_path}"

    title = pick_title(data, SCRIPT_DIR)
    stem = f"{data_path.stem}_{layout_id}"
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo_payload = dict(data)
    demo_payload["payload"] = {"kind": "tabular", "records": records}
    demo_payload["records"] = records
    demo_payload["layout"] = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}

    html_out = render_html(template, title, demo_payload, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, data)
    demo_show = copy.deepcopy(demo_payload)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    all_targets: List[Tuple[Path, Any]] = [
        (html_path, html_out),
        (json_path, bundle),
        (html_show_path, html_show_out),
        (json_show_path, bundle_show),
    ]

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        if isinstance(content, dict):
            save_json(fp, content)
        else:
            save_text(fp, content)
    return True, f"{stem} (4 files)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate calendar_01 html/qa dataset artifacts.")
    parser.add_argument("data_path", nargs="?")
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--layout", default="")
    parser.add_argument("--all-layouts", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    template = (script_dir / TEMPLATE_NAME).read_text(encoding="utf-8")
    tools_embed = load_tools_embed()
    output_dir = Path(args.output_dir) if args.output_dir else (script_dir / "outputs" / "dataset")
    output_dir.mkdir(parents=True, exist_ok=True)

    data_files = [p for p in scan_data_files(script_dir, args.data_path or "", args.data_dir or "") if p.suffix.lower() == ".json"]
    layouts = choose_layouts(args.layout, args.all_layouts)
    pkg = load_package(script_dir)

    ok_count = 0
    for data_file in data_files:
        for layout_id in layouts:
            success, msg = process_one(data_file, output_dir, layout_id, args.overwrite, template, tools_embed, pkg)
            if success:
                ok_count += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {data_file.name} {layout_id}: {msg}")

    wrote = ok_count * 4
    print(f"[ok] wrote {wrote} dataset artifact(s) for {THEME_ID}")
    return 0 if ok_count else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
