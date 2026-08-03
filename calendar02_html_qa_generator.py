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

THEME_ID = "calendar02"
CHART_TYPE = "calendar"
TEMPLATE_NAME = "calendar02_template.html"
PACKAGE_NAME = "zzz_calendar_02_package_re.json"
QA_SAMPLE_SIZE = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda layout_id, chart_type: {}  # type: ignore
    get_layouts_for_chart = lambda chart_type: [{"id": "L01"}]  # type: ignore

QA_POOL: List[Dict[str, str]] = [{'id': 'calendar02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the attendance data? (A) Line chart (B) Bar chart (C) Calendar '
              'chart (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'calendar')\n"
                   "if chart_type == 'calendar':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'calendar' in the package specification."},
 {'id': 'calendar02_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'Which cohorts are represented in the legend of the chart? (A) Cortex, Axon, Vertex (B) Alpha, Beta, '
              'Gamma (C) Group1, Group2, Group3 (D) TeamA, TeamB, TeamC. Answer with the option letter only.',
  'solution_code': "cohorts = ds['group_counts'].keys()\n"
                   "if set(cohorts) == {'Cortex', 'Axon', 'Vertex'}:\n"
                   "    answer = 'A'\n"
                   "elif set(cohorts) == {'Alpha', 'Beta', 'Gamma'}:\n"
                   "    answer = 'B'\n"
                   "elif set(cohorts) == {'Group1', 'Group2', 'Group3'}:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The seed data shows exactly three cohorts: Cortex, Axon, and Vertex.'},
 {'id': 'calendar02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Filter to Cortex. What is the mean displayed attendance rate across the eight calendar dates 2023-01-01 '
              'through 2023-01-08 inclusive? Answer to 2 decimal places.',
  'solution_code': "dates = {f'2023-01-{d:02d}' for d in range(1, 9)}\n"
                   "vals = [float(r.get('attendance_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('cohort') or '') == 'Cortex' and str(r.get('date') or '') in dates]\n"
                   'answer = round(sum(vals) / len(vals), 2) if len(vals) == 8 else 0.0',
  'solution_note': 'Exactly eight visible Cortex calendar cells with explicitly named dates; no payload order is '
                   'used.'},
 {'id': 'calendar02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum attendance rate observed in the entire dataset? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "min_attendance = ds['y_global']['min']\nanswer = round(min_attendance, 4)",
  'solution_note': 'The global minimum attendance rate is provided in the derived stats.'},
 {'id': 'calendar02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Filter to Cortex. Across the ten calendar dates 2023-01-01 through 2023-01-10 inclusive, what '
              'proportion have a displayed attendance rate strictly below the displayed rate on 2023-01-01? Answer as '
              'a decimal.',
  'solution_code': "dates = [f'2023-01-{d:02d}' for d in range(1, 11)]\n"
                   "rows = {str(r.get('date') or ''): float(r.get('attendance_rate') or 0) for r in ds.get('_records', "
                   "[]) if str(r.get('cohort') or '') == 'Cortex' and str(r.get('date') or '') in dates}\n"
                   "base = rows.get('2023-01-01')\n"
                   "answer = round(sum(1 for d in dates if rows.get(d, float('inf')) < base) / 10, 4) if base is not "
                   'None and len(rows) == 10 else 0.0',
  'solution_note': 'Exactly ten visible Cortex calendar cells; the comparison threshold is the tooltip value on the '
                   'first named date.'},
 {'id': 'calendar02_q06',
  'level': 'L1',
  'question_type': 'window_analysis',
  'question': 'Filter to Vertex. What is the median displayed attendance rate across the nine calendar dates '
              '2023-01-01 through 2023-01-09 inclusive? Answer to 2 decimal places.',
  'solution_code': 'import statistics\n'
                   "dates = {f'2023-01-{d:02d}' for d in range(1, 10)}\n"
                   "vals = [float(r.get('attendance_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('cohort') or '') == 'Vertex' and str(r.get('date') or '') in dates]\n"
                   'answer = round(float(statistics.median(vals)), 2) if len(vals) == 9 else 0.0',
  'solution_note': 'Exactly nine visible Vertex calendar cells; the median is computed from their tooltip attendance '
                   'values.'},
 {'id': 'calendar02_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Take the first four Cortex observations and the first four Vertex observations in chronological date '
              'order. What is the mean attendance rate of the Vertex four minus the mean of the Cortex four?',
  'solution_code': "recs = ds.get('_records', [])\n"
                   "df, yf = ds['field_mapping']['x_field'], ds['field_mapping']['y_field']\n"
                   "chron = sorted(recs, key=lambda r: str(r.get(df) or ''))\n"
                   "vertex = [float(r.get(yf) or 0) for r in chron if str(r.get('cohort') or '') == 'Vertex'][:4]\n"
                   "cortex = [float(r.get(yf) or 0) for r in chron if str(r.get('cohort') or '') == 'Cortex'][:4]\n"
                   'answer = round(sum(vertex) / 4 - sum(cortex) / 4, 4) if len(vertex) == 4 and len(cortex) == 4 else '
                   '0.0',
  'solution_note': 'Two fixed named cohorts, four chronological tooltip values per cohort; no global cohort ranking is '
                   'used.'},
 {'id': 'calendar02_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Filter to Vertex. What attendance rate is displayed for the calendar date 2023-01-15? Answer to 2 '
              'decimal places.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('cohort') or '') == 'Vertex' and "
                   "str(r.get('date') or '') == '2023-01-15']\n"
                   "answer = round(float(rows[0].get('attendance_rate') or 0), 2) if len(rows) == 1 else 0.0",
  'solution_note': 'One explicitly named visible Vertex calendar cell; no holiday flag is required.'},
 {'id': 'calendar02_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the maximum attendance rate recorded for the Cortex cohort? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "max_cortex = ds['group_max_y']['Cortex']\nanswer = round(max_cortex, 4)",
  'solution_note': 'The highest attendance value for Cortex is stored in group_max_y.'},
 {'id': 'calendar02_q10',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Filter to Axon. What is the population standard deviation of the displayed attendance rates across the '
              'ten calendar dates 2023-01-01 through 2023-01-10 inclusive? Answer to 2 decimal places.',
  'solution_code': 'import statistics\n'
                   "dates = {f'2023-01-{d:02d}' for d in range(1, 11)}\n"
                   "vals = [float(r.get('attendance_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('cohort') or '') == 'Axon' and str(r.get('date') or '') in dates]\n"
                   'answer = round(float(statistics.pstdev(vals)), 2) if len(vals) == 10 else 0.0',
  'solution_note': 'Exactly ten visible Axon calendar cells; the calculation uses their tooltip attendance values.'},
 {'id': 'calendar02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which cohort shows the lowest average attendance rate overall? (A) Cortex (B) Axon (C) Vertex (D) All '
              'are equal. Answer with the option letter only.',
  'solution_code': "ranks = ds['group_rank_by_mean_y_asc']\n"
                   'lowest = ranks[0]\n'
                   "if lowest == 'Cortex':\n"
                   "    answer = 'A'\n"
                   "elif lowest == 'Axon':\n"
                   "    answer = 'B'\n"
                   "elif lowest == 'Vertex':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Cortex has the lowest mean attendance among the three cohorts.'},
 {'id': 'calendar02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Does the Vertex cohort have a higher mean attendance than the Axon cohort? (A) Yes (B) No (C) Cannot be '
              'determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "vertex_mean = ds['group_mean_y']['Vertex']\n"
                   "axon_mean = ds['group_mean_y']['Axon']\n"
                   'if vertex_mean > axon_mean:\n'
                   "    answer = 'A'\n"
                   'elif vertex_mean < axon_mean:\n'
                   "    answer = 'B'\n"
                   'elif vertex_mean == axon_mean:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "Vertex's mean (69.32) is greater than Axon's (66.39), so the answer is Yes."},
 {'id': 'calendar02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The title states that healthy monthly attendance conceals Monday absence streaks in one cohort. Is this '
              'pattern visible without filtering to that specific cohort? (A) Yes (B) No (C) Only partially (D) It '
              'depends on the month. Answer with the option letter only.',
  'solution_code': "rows = ds['_records']\ncohort = 'Cortex'\nall_values = [float(r.get('attendance_rate') or 0) for r in rows]\nmonday = [float(r.get('attendance_rate') or 0) for r in rows if str(r.get('cohort') or '') == cohort and str(r.get('weekday') or '') == 'Monday']\ncohort_values = [float(r.get('attendance_rate') or 0) for r in rows if str(r.get('cohort') or '') == cohort]\nmasked = monday and cohort_values and sum(monday) / len(monday) < sum(cohort_values) / len(cohort_values) and sum(cohort_values) / len(cohort_values) >= sum(all_values) / len(all_values) * 0.9\nanswer = 'B' if masked else 'A'",
  'solution_note': "Compare Cortex's visible Monday attendance with its overall and all-cohort attendance means."},
 {'id': 'calendar02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the aggregate view, Vertex appears to be the top-performing cohort. Does this ranking hold when '
              'considering only Monday attendance? (A) Yes (B) No (C) Cannot be determined (D) Vertex drops to last '
              'place. Answer with the option letter only.',
  'solution_code': "records = ds['_records']\n"
                   "y_key = ds['field_mapping']['y_field']\n"
                   "g_key = str(ds['raw_field_roles'].get('group') or 'cohort')\n"
                   "mon_rows = [r for r in records if str(r.get('weekday') or '') == 'Monday']\n"
                   'means = {}\n'
                   'for r in mon_rows:\n'
                   "    g = str(r.get(g_key) or '')\n"
                   '    if not g:\n'
                   '        continue\n'
                   '    means.setdefault(g, []).append(float(r.get(y_key) or 0))\n'
                   'mon_mean = {g: sum(vs) / len(vs) for g, vs in means.items()}\n'
                   "overall_top = max(ds['group_mean_y'], key=lambda c: ds['group_mean_y'][c])\n"
                   "monday_top = max(mon_mean, key=lambda c: mon_mean[c]) if mon_mean else ''\n"
                   'if not monday_top:\n'
                   "    answer = 'C'\n"
                   'elif overall_top != monday_top:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: Compare the overall top cohort (max of group_mean_y) with the Monday-only leader; answer A '
                   'if they match, B if a different cohort leads on Mondays, C if Monday subsample is empty.'},
 {'id': 'calendar02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Filter to Axon. Which date has the higher displayed attendance rate? (A) 2023-01-01 (B) 2023-01-02 (C) '
              'They are equal. Answer with the option letter only.',
  'solution_code': "vals = {str(r.get('date') or ''): float(r.get('attendance_rate') or 0) for r in ds.get('_records', "
                   "[]) if str(r.get('cohort') or '') == 'Axon' and str(r.get('date') or '') in {'2023-01-01', "
                   "'2023-01-02'}}\n"
                   "a, b = vals.get('2023-01-01'), vals.get('2023-01-02')\n"
                   "answer = 'A' if a is not None and b is not None and a > b else ('B' if a is not None and b is not "
                   "None and a < b else 'C')",
  'solution_note': 'Two explicitly named visible Axon calendar cells; no narrative metadata or viewport claim is '
                   'used.'},
 {'id': 'calendar02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Filter to Cortex. What is the median displayed attendance rate across the five calendar dates '
              '2023-01-03 through 2023-01-07 inclusive? Answer to 2 decimal places.',
  'solution_code': 'import statistics\n'
                   "dates = {f'2023-01-{d:02d}' for d in range(3, 8)}\n"
                   "vals = [float(r.get('attendance_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('cohort') or '') == 'Cortex' and str(r.get('date') or '') in dates]\n"
                   'answer = round(float(statistics.median(vals)), 2) if len(vals) == 5 else 0.0',
  'solution_note': 'Exactly five visible Cortex calendar cells with explicitly named dates; no generator mechanism is '
                   'used.'},
 {'id': 'calendar02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many distinct cohorts are present in the dataset? Answer as an integer.',
  'solution_code': "num_cohorts = len(ds['group_counts'])\nanswer = int(num_cohorts)",
  'solution_note': 'There are exactly three cohorts: Cortex, Axon, and Vertex.'},
 {'id': 'calendar02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the total number of days covered in the dataset? Answer as an integer.',
  'solution_code': "xf = ds['field_mapping']['x_field']\n"
                   "answer = len({str(r.get(xf)) for r in ds['_records'] if r.get(xf)})",
  'solution_note': 'Each of the 2193 records corresponds to one cohort on one day; with 3 cohorts, there are 731 '
                   'unique days.'},
 {'id': 'calendar02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Filter to Vertex. What is the displayed attendance-rate difference for 2023-01-08 minus 2023-01-01? '
              'Answer to 2 decimal places.',
  'solution_code': "vals = {str(r.get('date') or ''): float(r.get('attendance_rate') or 0) for r in ds.get('_records', "
                   "[]) if str(r.get('cohort') or '') == 'Vertex' and str(r.get('date') or '') in {'2023-01-01', "
                   "'2023-01-08'}}\n"
                   "a, b = vals.get('2023-01-08'), vals.get('2023-01-01')\n"
                   'answer = round(a - b, 2) if a is not None and b is not None else 0.0',
  'solution_note': 'Two explicitly named visible Vertex calendar cells; no scenario interpretation or hidden flag is '
                   'used.'},
 {'id': 'calendar02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Filter to Cortex. Is the displayed attendance rate on 2023-01-10 higher than on 2023-01-01? (A) Yes (B) '
              'No (C) They are equal. Answer with the option letter only.',
  'solution_code': "vals = {str(r.get('date') or ''): float(r.get('attendance_rate') or 0) for r in ds.get('_records', "
                   "[]) if str(r.get('cohort') or '') == 'Cortex' and str(r.get('date') or '') in {'2023-01-01', "
                   "'2023-01-10'}}\n"
                   "a, b = vals.get('2023-01-10'), vals.get('2023-01-01')\n"
                   "answer = 'A' if a is not None and b is not None and a > b else ('B' if a is not None and b is not "
                   "None and a < b else 'C')",
  'solution_note': 'Two explicitly named visible Cortex calendar cells; no weekday or hidden policy-stage condition is '
                   'used.'}]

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
    payload_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {payload_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _median_vals(vals: List[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _std_vals(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = sum(vals) / len(vals)
    return (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group") or fr.get("group_by_field") or "")
    value_field = str(fr.get("value") or fr.get("value_field") or "")
    date_field = str(fr.get("date") or fr.get("x_axis_field") or "date")

    by_group: Dict[str, List[float]] = defaultdict(list)
    all_y: List[float] = []
    for r in records:
        g = str(r.get(group_field) or "") if group_field else ""
        try:
            y = float(r.get(value_field) or 0)
        except (TypeError, ValueError):
            y = 0.0
        all_y.append(y)
        if g:
            by_group[g].append(y)

    group_mean_y = {g: sum(vs) / len(vs) for g, vs in by_group.items()}
    group_counts = {g: len(vs) for g, vs in by_group.items()}
    group_median_y = {g: _median_vals(vs) for g, vs in by_group.items()}
    group_min_y = {g: min(vs) if vs else 0.0 for g, vs in by_group.items()}
    group_max_y = {g: max(vs) if vs else 0.0 for g, vs in by_group.items()}
    group_std_y = {g: _std_vals(vs) for g, vs in by_group.items()}
    sorted_by_mean = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k])
    group_rank_by_mean_y_asc: List[str] = sorted_by_mean

    holiday_true = sum(1 for r in records if r.get("holiday_flag") is True)
    holiday_unique_days = len(
        {
            str(r.get(date_field))
            for r in records
            if r.get("holiday_flag") is True and r.get(date_field) is not None
        }
    )
    flag_counts = {"holiday_flag": holiday_true}

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0

    unique_date_count = len(
        {str(r.get(date_field)) for r in records if r.get(date_field) is not None}
    )

    return {
        "_records": records,
        "field_mapping": {"x_field": date_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": _median_vals(all_y),
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
        "flag_counts": flag_counts,
        "holiday_unique_days": holiday_unique_days,
        "unique_date_count": unique_date_count,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_ID),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg}
    try:
        exec(solution_code, ns)
        return ns.get("answer", "")
    except Exception as exc:
        return f"ERROR: {exc}"


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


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

    n_cohorts = len(ds["group_counts"])
    desc = (
        f"Calendar heatmap: {n_cohorts} cohorts × daily attendance_rate. "
        f"Metric/group filters via toolbar; aggregate view can mask per-cohort weekday effects."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Calendar",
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


# === show_config 随机化 ===
# Calendar 无传统 legend：跳过 legend_selected（规则 1）
HAS_DATA_ZOOM = False  # 本 theme 的 option 无 dataZoom；仅在为 True 时输出 data_zoom

CONTROL_OPTIONS: Dict[str, List[str]] = {
    "metric": ["value"],
    "group": ["all"],
}


def build_show_config(stem: str, data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    chart_cfg = data.get("chart_config") or {}
    roles = data.get("field_roles") or {}
    metric_opts = chart_cfg.get("metric_fields") or [roles.get("value") or "value"]
    metric_opts = [str(m) for m in metric_opts if m] or CONTROL_OPTIONS["metric"]
    records = (data.get("payload") or {}).get("records") or data.get("records") or []
    group_field = roles.get("group") or ""
    groups: List[str] = []
    if group_field:
        for rec in records:
            val = str(rec.get(group_field) or "")
            if val and val not in groups:
                groups.append(val)
    group_opts = ["all"] + sorted(groups) if groups else ["all"]
    active: Dict[str, str] = {
        "metric": rng.choice(metric_opts),
        "group": rng.choice(group_opts),
    }
    cfg: Dict[str, Any] = {
        "active_controls": active,
        "metric_field": active["metric"],
    }
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    return cfg


def scan_data_files(script_dir: Path, positional: str, data_dir_arg: str) -> List[Path]:
    if positional:
        path = Path(positional)
        if path.is_dir():
            return sorted(path.glob("*.json"))
        return [path]
    base = Path(data_dir_arg) if data_dir_arg else (script_dir / "outputs" / "data_json")
    return sorted(base.glob("*.json"))


def process_one(
    data_file: Path,
    output_dir: Path,
    layout_id: str,
    overwrite: bool,
    template: str,
    tools_embed: str,
    script_dir: Path,
    pkg: Dict[str, Any],
) -> Tuple[bool, str]:
    data = load_json(data_file)
    records = extract_records(data)
    if not data.get("seed_id"):
        return False, "skip no seed_id"
    if not records:
        return False, "no records"

    title = pick_title(data, script_dir)
    stem = f"{data_file.stem}_{layout_id}"
    data = copy.deepcopy(data)
    data["_source_name"] = data_file.name
    data["_layout_id"] = layout_id

    html_path = output_dir / f"{stem}.html"
    qa_path = output_dir / f"{stem}.json"
    html_show_path = output_dir / f"{stem}_show.html"
    json_show_path = output_dir / f"{stem}_show.json"
    all_targets = [html_path, qa_path, html_show_path, json_show_path]
    if any(p.exists() for p in all_targets) and not overwrite:
        return False, f"exists (use --overwrite): {stem}"

    demo_payload = dict(data)
    demo_payload["payload"] = {"kind": "tabular", "records": records}
    demo_payload["records"] = records
    demo_payload["layout"] = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    if len(bundle.get("qa_pairs") or []) != QA_SAMPLE_SIZE:
        return False, f"qa_pairs != {QA_SAMPLE_SIZE}: {stem}"
    for qp in bundle["qa_pairs"]:
        ans = str(qp.get("answer", ""))
        if ans.startswith("ERROR:"):
            print(f"[ERROR] {stem} {qp.get('id')}: {ans}", file=sys.stderr)
            return False, f"eval error: {stem}"

    show_cfg = build_show_config(stem, data)
    bundle["show_config"] = show_cfg

    save_text(html_path, render_html(template, title, demo_payload, tools_embed))
    save_json(qa_path, bundle)

    demo_show = copy.deepcopy(demo_payload)
    demo_show["show_config"] = show_cfg
    save_text(html_show_path, render_html(template, title, demo_show, tools_embed))

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"
    save_json(json_show_path, bundle_show)

    return True, stem


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate calendar02 html/qa dataset artifacts.")
    parser.add_argument("data_path", nargs="?")
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--layout", default="")
    parser.add_argument("--all-layouts", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    template_path = script_dir / TEMPLATE_NAME
    if not template_path.is_file():
        print(f"[error] template missing: {template_path}", file=sys.stderr)
        return 1
    template = template_path.read_text(encoding="utf-8")
    tools_embed = load_tools_embed()
    output_dir = Path(args.output_dir) if args.output_dir else (script_dir / "outputs" / "dataset")
    output_dir.mkdir(parents=True, exist_ok=True)

    pkg_path = script_dir / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

    data_files = [p for p in scan_data_files(script_dir, args.data_path or "", args.data_dir or "") if p.suffix.lower() == ".json"]
    layouts = choose_layouts(args.layout, args.all_layouts)
    wrote = 0
    errors = 0
    for data_file in data_files:
        for layout_id in layouts:
            ok, msg = process_one(data_file, output_dir, layout_id, args.overwrite, template, tools_embed, script_dir, pkg)
            if ok:
                wrote += 1
                print(f"[ok] {msg} qa_pairs={QA_SAMPLE_SIZE}")
            elif "skip" in msg or "exists" in msg:
                print(f"[skip] {data_file.name} {layout_id}: {msg}")
            else:
                errors += 1
                print(f"[fail] {data_file.name} {layout_id}: {msg}", file=sys.stderr)

    print(f"[ok] wrote {wrote} dataset artifact(s) for {THEME_ID}; qa_pairs={QA_SAMPLE_SIZE}; layouts={layouts}")
    if errors:
        return 1
    return 0 if wrote else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
