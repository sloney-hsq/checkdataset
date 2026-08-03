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
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

THEME_ID = "calendar_04"
CHART_TYPE = "calendar"
TEMPLATE_NAME = "calendar04_template.html"
PACKAGE_NAME = "zzz_calendar_04_package_re.json"
QA_SAMPLE_SIZE = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(SCRIPT_DIR))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda layout_id, chart_type: {}  # type: ignore
    get_layouts_for_chart = lambda chart_type: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, Any]] = [{'id': 'calendar_04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the data? (A) Line chart (B) Bar chart (C) Calendar heatmap (D) '
              'Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'calendar')\n"
                   "if chart_type == 'calendar':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'  # fallback, though not expected",
  'solution_note': "The chart type is explicitly defined as 'calendar' in the package and seed context."},
 {'id': 'calendar_04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the color intensity of each calendar cell? (A) transaction_volume (B) '
              'review_staff_count (C) backlog_age_hours (D) automation_status. Answer with the option letter only.',
  'solution_code': "value_field = ds['raw_field_roles']['value']\n"
                   "if value_field == 'backlog_age_hours':\n"
                   "    answer = 'C'\n"
                   "elif value_field == 'transaction_volume':\n"
                   "    answer = 'A'\n"
                   "elif value_field == 'review_staff_count':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The primary metric visualized via color in the calendar heatmap is backlog_age_hours, as per '
                   'raw_field_roles.'},
 {'id': 'calendar_04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the median backlog_age_hours over the first 8 calendar days in the dataset when records are '
              'sorted by date (earliest to latest)?',
  'solution_code': 'from datetime import datetime\n'
                   'import statistics\n'
                   "df = str(ds['field_mapping']['x_field'])\n"
                   "records = ds.get('_records', [])\n"
                   '\n'
                   'def _pd(r):\n'
                   '    raw = r.get(df)\n'
                   '    if raw is None:\n'
                   '        return None\n'
                   '    s = str(raw)[:10]\n'
                   '    try:\n'
                   "        return datetime.strptime(s, '%Y-%m-%d').date()\n"
                   '    except ValueError:\n'
                   '        return None\n'
                   '\n'
                   'dated = sorted(((d, r) for r in records for d in (_pd(r),) if d is not None), key=lambda t: t[0])\n'
                   'first8 = [backlog_val(r) for _, r in dated[:8]]\n'
                   'answer = round(float(statistics.median(first8)), 4) if first8 else 0.0',
  'solution_note': 'Median backlog on the earliest 8 dated rows (6–8 point window); uses backlog_val fallback to '
                   'encoded metric.'},
 {'id': 'calendar_04_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum observed value of backlog_age_hours in the dataset? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 4)",
  'solution_note': 'The maximum value is provided in the precomputed y_global statistics.'},
 {'id': 'calendar_04_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many Sundays are present in the two-year dataset? Answer as an integer.',
  'solution_code': "sundays = ds['stage_counts'].get('Sunday', 0)\nanswer = int(sundays)",
  'solution_note': 'The count of each weekday is precomputed in stage_counts.'},
 {'id': 'calendar_04_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many days have backlog_age_hours exceeding 75 hours? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "count = sum(1 for r in records if r['backlog_age_hours'] > 75)\n"
                   'answer = int(count)',
  'solution_note': 'Count records where backlog_age_hours is above 75, which corresponds to severe weekend bursts.'},
 {'id': 'calendar_04_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q12',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Across all displayed dates, is the largest weekend backlog_age_hours value higher than the largest '
              'weekday value? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option letter only.',
  'solution_code': 'from datetime import datetime\n'
                   "records = ds.get('_records', [])\n"
                   'def weekday(r):\n'
                   '    try:\n'
                   "        return datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n"
                   '    except ValueError:\n'
                   '        return None\n'
                   "weekend = [float(r.get('backlog_age_hours') or 0) for r in records if weekday(r) in {5, 6}]\n"
                   "weekday_values = [float(r.get('backlog_age_hours') or 0) for r in records if weekday(r) in {0, 1, "
                   '2, 3, 4}]\n'
                   'if not weekend or not weekday_values:\n'
                   "    answer = 'D'\n"
                   'elif max(weekend) > max(weekday_values):\n'
                   "    answer = 'A'\n"
                   'elif max(weekend) < max(weekday_values):\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare the visible backlog_age_hours maxima for weekend and weekday dates.'},
 {'id': 'calendar_04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Why do monthly summaries fail to reveal operational risk? (A) They exclude weekends (B) Monday recovery '
              'smooths the average (C) Transaction volume is averaged (D) Automation status is hidden. Answer with the '
              'option letter only.',
  'solution_code': 'from datetime import datetime\n'
                   'weekend = []; monday = []\n'
                   "for r in ds['_records']:\n"
                   "    try: day = datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n"
                   '    except ValueError: continue\n'
                   "    value = float(r.get('backlog_age_hours') or 0)\n"
                   '    (monday if day == 0 else weekend if day in {5, 6} else []).append(value)\n'
                   "answer = 'B' if weekend and monday and sum(monday) / len(monday) < sum(weekend) / len(weekend) "
                   "else 'A'",
  'solution_note': 'Compare visible Monday and weekend backlog_age_hours means; Monday recovery lowers the monthly '
                   'aggregate.'},
 {'id': 'calendar_04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default Aggregate view, what backlog_age_hours value is displayed in the tooltip for 2023-01-01? '
              'Answer rounded to 2 decimal places.',
  'solution_code': "roles = ds.get('raw_field_roles') or {}\n"
                   "fm = ds.get('field_mapping') or {}\n"
                   "date_field = str(roles.get('date') or fm.get('x_field') or 'date')\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get(date_field))[:10] == '2023-01-01']\n"
                   "vals = [float(r.get('backlog_age_hours') or 0) for r in rows]\n"
                   'answer = round(sum(vals) / len(vals), 2) if vals else 0.0',
  'solution_note': 'The calendar tooltip shows the date and the aggregate backlog_age_hours value rounded to two '
                   'decimals; no generator guardrail is required.'},
 {'id': 'calendar_04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest backlog_age_hours value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'backlog_age_hours'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed backlog_age_hours values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'}]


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
    fallback = data.get("records")
    return fallback if isinstance(fallback, list) else []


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


def resolve_package_path() -> Path:
    return SCRIPT_DIR / PACKAGE_NAME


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


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group") or fr.get("group_by_field") or "")
    value_field = str(
        fr.get("value")
        or fr.get("value_field")
        or fr.get("y_field")
        or (fr.get("y_axis_fields") or [""])[0]
        or "value"
    )
    date_field = str(fr.get("date") or fr.get("category_field") or fr.get("x_axis_field") or "date")

    ys: List[float] = []
    for r in records:
        try:
            ys.append(float(r.get(value_field) or 0.0))
        except (TypeError, ValueError):
            ys.append(0.0)

    def _median(vals: List[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (float(s[n // 2 - 1]) + float(s[n // 2])) / 2.0

    weekday_counts: Dict[str, int] = {}
    for r in records:
        w = str(r.get("weekday") or "")
        if w:
            weekday_counts[w] = weekday_counts.get(w, 0) + 1

    flag_counts: Dict[str, int] = {
        "audit_weekend_flag": sum(1 for r in records if r.get("audit_weekend_flag") is True)
    }

    group_buckets: Dict[str, List[float]] = {}
    if group_field:
        for r in records:
            g = str(r.get(group_field) or "")
            if not g:
                continue
            try:
                y = float(r.get(value_field) or 0.0)
            except (TypeError, ValueError):
                y = 0.0
            group_buckets.setdefault(g, []).append(y)

    group_mean_y = {g: sum(v) / len(v) for g, v in group_buckets.items()}
    group_counts = {g: len(v) for g, v in group_buckets.items()}
    group_median_y = {g: _median(v) for g, v in group_buckets.items()}
    group_min_y = {g: min(v) if v else 0.0 for g, v in group_buckets.items()}

    n_all = len(ys)
    mean_all = float(sum(ys) / n_all) if n_all else 0.0

    backlog_vals: List[float] = []
    for r in records:
        try:
            raw_b = r.get("backlog_age_hours")
            if raw_b is None:
                raw_b = r.get(value_field)
            backlog_vals.append(float(raw_b or 0.0))
        except (TypeError, ValueError):
            backlog_vals.append(0.0)

    backlog_y_global = {
        "max": max(backlog_vals) if backlog_vals else 0.0,
        "min": min(backlog_vals) if backlog_vals else 0.0,
        "mean": float(sum(backlog_vals) / len(backlog_vals)) if backlog_vals else 0.0,
        "median": _median(backlog_vals),
    }

    def _parse_record_date(r: Dict[str, Any]) -> Optional[date]:
        raw = r.get(date_field)
        if raw is None:
            return None
        s = str(raw)[:10]
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError:
            try:
                return datetime.fromisoformat(str(raw).replace("Z", "+00:00")[:10]).date()
            except Exception:
                return None

    def _timeline_month_index(d: date) -> int:
        return (d.year - 2023) * 12 + d.month

    monthly_bucket: Dict[Tuple[int, int], List[float]] = defaultdict(list)
    qa_period_max_backlog = {"A": 0.0, "B": 0.0, "C": 0.0, "D": 0.0}

    for r, bv in zip(records, backlog_vals):
        d = _parse_record_date(r)
        if d is None:
            continue
        monthly_bucket[(d.year, d.month)].append(bv)
        idx = _timeline_month_index(d)
        if 1 <= idx <= 8:
            qa_period_max_backlog["A"] = max(qa_period_max_backlog["A"], bv)
        if 9 <= idx <= 18:
            qa_period_max_backlog["B"] = max(qa_period_max_backlog["B"], bv)
        if d.month == 12:
            qa_period_max_backlog["C"] = max(qa_period_max_backlog["C"], bv)
        if d.month in (1, 2, 3):
            qa_period_max_backlog["D"] = max(qa_period_max_backlog["D"], bv)

    monthly_backlog_means: List[float] = []
    for key in sorted(monthly_bucket.keys()):
        vals = monthly_bucket[key]
        if vals:
            monthly_backlog_means.append(float(sum(vals) / len(vals)))

    monthly_mean_spread = (
        float(max(monthly_backlog_means) - min(monthly_backlog_means))
        if len(monthly_backlog_means) >= 2
        else 0.0
    )

    overall_mean_backlog = float(backlog_y_global["mean"])

    audit_backlogs = [
        bv for r, bv in zip(records, backlog_vals) if r.get("audit_weekend_flag") is True
    ]
    max_audit_flag_backlog = float(max(audit_backlogs)) if audit_backlogs else 0.0

    weekend_vals_m = [
        bv
        for r, bv in zip(records, backlog_vals)
        if str(r.get("weekday") or "") in ("Saturday", "Sunday")
    ]
    monday_vals_m = [
        bv for r, bv in zip(records, backlog_vals) if str(r.get("weekday") or "") == "Monday"
    ]
    wk_mean = sum(weekend_vals_m) / len(weekend_vals_m) if weekend_vals_m else None
    mo_mean = sum(monday_vals_m) / len(monday_vals_m) if monday_vals_m else None
    qa_monday_recovery_masking = bool(
        wk_mean is not None and mo_mean is not None and mo_mean < wk_mean
    )

    # Contiguous Saturday→Sunday audit pairs (chronological), for QA without full-calendar hovers
    audit_weekend_ss_pair_count = 0
    parsed_dates: List[Tuple[date, Dict[str, Any]]] = []
    for r in records:
        d = _parse_record_date(r)
        if d is not None:
            parsed_dates.append((d, r))
    parsed_dates.sort(key=lambda t: t[0])

    _i = 0
    while _i < len(parsed_dates) - 1:
        d1, r1 = parsed_dates[_i]
        d2, r2 = parsed_dates[_i + 1]
        if d2 == d1 + timedelta(days=1):
            if r1.get("audit_weekend_flag") is True and r2.get("audit_weekend_flag") is True:
                if str(r1.get("weekday") or "") == "Saturday" and str(r2.get("weekday") or "") == "Sunday":
                    audit_weekend_ss_pair_count += 1
                    _i += 2
                    continue
        _i += 1

    return {
        "_records": records,
        "field_mapping": {"x_field": date_field, "y_field": value_field},
        "y_global": {
            "max": max(ys) if ys else 0.0,
            "min": min(ys) if ys else 0.0,
            "mean": mean_all,
            "median": _median(ys),
        },
        "backlog_y_global": backlog_y_global,
        "monthly_backlog_means": monthly_backlog_means,
        "monthly_mean_spread": monthly_mean_spread,
        "overall_mean_backlog": overall_mean_backlog,
        "max_audit_flag_backlog": max_audit_flag_backlog,
        "qa_monday_recovery_masking": qa_monday_recovery_masking,
        "audit_weekend_ss_pair_count": int(audit_weekend_ss_pair_count),
        "qa_period_max_backlog": qa_period_max_backlog,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": dict(fr),
        "chart_type": str(data.get("chart_type") or CHART_TYPE),
        "theme_id": str(data.get("theme_id") or THEME_ID),
        "flag_counts": flag_counts,
        "weekday_counts": weekday_counts,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    vf = str(ds["field_mapping"]["y_field"])

    def backlog_val(r: Dict[str, Any]) -> float:
        x = r.get("backlog_age_hours")
        if x is None:
            x = r.get(vf)
        try:
            return float(x or 0)
        except (TypeError, ValueError):
            return 0.0

    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "backlog_val": backlog_val}
    try:
        exec(solution_code, ns)
        return ns.get("answer", "")
    except Exception as exc:
        return f"ERROR: {exc}"



def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
        if isinstance(answer, str) and answer.startswith("ERROR:"):
            raise RuntimeError(f"{q['id']}: {answer}")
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
        f"Calendar heatmap: {n} daily cells. Color encodes backlog age (hours); "
        f"auxiliary fields include weekday, audit_weekend_flag, automation_status, transaction_volume, review_staff_count."
    )

    return {
        "id": data.get("instance_id") or stem,
        "title": title,
        "description": desc,
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id") or THEME_ID,
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": ["hover", "click", "in_context_click"],
        "qa_pairs": qa_pairs,
    }


def _theme_has_calendar_data_zoom(data: Dict[str, Any]) -> bool:
    """calendar_04 template includes a calendar-range slider; honor opt-out via chart_config."""
    tid = str(data.get("theme_id") or THEME_ID)
    if tid != THEME_ID:
        return False
    chart_cfg = data.get("chart_config") or {}
    if chart_cfg.get("disable_calendar_data_zoom") is True:
        return False
    return True


def build_show_config(stem: str, data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    chart_cfg = data.get("chart_config") or {}
    roles = data.get("field_roles") or {}
    metric_opts = chart_cfg.get("metric_fields") or [str(roles.get("value") or "value")]
    metric_opts = [str(m) for m in metric_opts if m] or ["value"]
    records = (data.get("payload") or {}).get("records") or data.get("records") or []
    group_field = str(roles.get("group") or "")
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
    if _theme_has_calendar_data_zoom(data):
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
) -> tuple[bool, str]:
    data = load_json(data_file)
    if not data.get("seed_id"):
        return False, "no seed_id"
    records = extract_records(data)
    if not records:
        return False, "no records"

    title = pick_title(data, SCRIPT_DIR)
    stem = f"{data_file.stem}_{layout_id}"
    data = copy.deepcopy(data)
    data["_source_name"] = data_file.name
    data["_layout_id"] = layout_id

    demo_payload = dict(data)
    demo_payload["payload"] = {"kind": "tabular", "records": records}
    demo_payload["records"] = records
    demo_payload["layout"] = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}

    pkg_path = resolve_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

    try:
        bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    except RuntimeError as exc:
        return False, str(exc)

    show_cfg = build_show_config(stem, data)
    bundle["show_config"] = show_cfg

    html_path = output_dir / f"{stem}.html"
    qa_path = output_dir / f"{stem}.json"
    html_show_path = output_dir / f"{stem}_show.html"
    json_show_path = output_dir / f"{stem}_show.json"
    all_targets = [html_path, qa_path, html_show_path, json_show_path]
    if any(p.exists() for p in all_targets) and not overwrite:
        return False, "exists (use --overwrite)"

    save_text(html_path, render_html(template, title, demo_payload, tools_embed))
    save_json(qa_path, bundle)

    demo_show = copy.deepcopy(demo_payload)
    demo_show["show_config"] = show_cfg
    save_text(html_show_path, render_html(template, title, demo_show, tools_embed))

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"
    save_json(json_show_path, bundle_show)

    nq = len(bundle.get("qa_pairs") or [])
    return True, f"{stem} qa_pairs={nq}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate calendar_04 html/qa dataset artifacts.")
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

    data_files = [p for p in scan_data_files(script_dir, args.data_path or "", args.data_dir or "") if p.suffix.lower() == ".json"]
    layouts = choose_layouts(args.layout, args.all_layouts)

    ok = 0
    for data_file in data_files:
        for layout_id in layouts:
            success, msg = process_one(data_file, output_dir, layout_id, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {data_file.name} {layout_id}: {msg}")

    print(f"[summary] wrote {ok} dataset bundle(s) for {THEME_ID}; qa_pairs={QA_SAMPLE_SIZE}")
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
