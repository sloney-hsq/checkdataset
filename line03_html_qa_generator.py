#!/usr/bin/env python3
"""line03: data_json -> line03_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line03_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line03"
THEME_JSON_NAME = "zzz_line_03_theme.json"
PACKAGE_RE = "zzz_line_03_package_re.json"
PACKAGE_LEGACY = "zzz_line_03_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "series_id"
METRIC_OPTIONS: List[str] = ["clearance_minutes", "queue_overrun_rate"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Heatmap. Answer with '
              'the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'line' in the package specification."},
 {'id': 'line03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) series_id (B) clearance_minutes (C) day_index (D) '
              'queue_overrun_rate. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'day_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'series_id':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'clearance_minutes':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'day_index' in the raw_field_roles from the seed data."},
 {'id': 'line03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean clearance_minutes for Coastal-B on day_index 1 through 8 inclusive (8 daily points)?',
  'solution_code': "vals=[float(r.get('clearance_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('series_id')) == 'Coastal-B' and 1 <= int(r.get('day_index') or 0) <= 8]\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed Coastal-B daily values.'},
 {'id': 'line03_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum clearance_minutes value recorded for any terminal cluster on any day? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['y_global']['min']\nanswer = round(min_val, 4)",
  'solution_note': 'The global minimum clearance time is stored in y_global statistics.'},
 {'id': 'line03_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any line-chart records marked storm_alert_flag true? (A) Yes (B) No. Answer with the option letter '
             'only.',
 'solution_code': "records = ds.get('_records', [])\n"
                  "answer = 'A' if any(bool(r.get('storm_alert_flag')) for r in records) else 'B'",
 'solution_note': 'Check the named visible alert condition.'},
 {'id': 'line03_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the mean clearance_minutes for Inland-A on day_index 1 through 8 inclusive (8 daily points)?',
  'solution_code': "vals=[float(r.get('clearance_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('series_id')) == 'Inland-A' and 1 <= int(r.get('day_index') or 0) <= 8]\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed Inland-A daily values; no full-season ranks.'},
 {'id': 'line03_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the average clearance_minutes for Coastal-B specifically during pre-storm days (days 11-12, '
              '27-28, 43-44)? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'records = []\n'
                   'for day in range(1, 53):\n'
                   '    if day in [11, 12, 27, 28, 43, 44]:\n'
                   "        for r in ds.get('_records', []):\n"
                   "            if r.get('day_index') == day and r.get('series_id') == 'Coastal-B':\n"
                   "                records.append(r['clearance_minutes'])\n"
                   'if records:\n'
                   '    answer = round(sum(records) / len(records), 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'We compute the average clearance time for Coastal-B only on the 6 pre-storm days.'},
 {'id': 'line03_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'On day 11, what is the difference in clearance_minutes between Inland-A and Coastal-B? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'inland_a_val = None\n'
                   'coastal_b_val = None\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r['day_index'] == 11:\n"
                   "        if r['series_id'] == 'Inland-A':\n"
                   "            inland_a_val = r['clearance_minutes']\n"
                   "        elif r['series_id'] == 'Coastal-B':\n"
                   "            coastal_b_val = r['clearance_minutes']\n"
                   'if inland_a_val is not None and coastal_b_val is not None:\n'
                   '    answer = round(inland_a_val - coastal_b_val, 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'We retrieve the specific clearance times for both terminals on day 11 and compute their '
                   'difference.'},
 {'id': 'line03_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For the alphabetically first visible series label, what is the Pearson correlation between day_index '
              'and clearance_minutes on days 1 through 5? Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('series_id') or '') for r in records if str(r.get('series_id') or "
                   "'')})\n"
                   "target = labels[0] if labels else ''\n"
                   "pairs = sorted([(float(r.get('day_index') or 0), float(r.get('clearance_minutes') or 0)) for r in "
                   "records if str(r.get('series_id')) == target and 1 <= int(r.get('day_index') or 0) <= 5])\n"
                   'xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]\n'
                   'n = len(xs); mx, my = (sum(xs) / n, sum(ys) / n) if n else (0.0, 0.0)\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'dx = math.sqrt(sum((x - mx) ** 2 for x in xs)); dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   'answer = round(num / (dx * dy), 2) if n >= 2 and dx * dy else 0.0',
  'solution_note': 'Pearson r from exactly five tooltip-visible day/value pairs for the alphabetically first legend '
                   'series.'},
 {'id': 'line03_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many days does Inland-A have clearance_minutes above 35? Answer as an integer.',
  'solution_code': 'count = 0\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r['series_id'] == 'Inland-A' and r['clearance_minutes'] > 35:\n"
                   '        count += 1\n'
                   'answer = count',
  'solution_note': "We count the number of records where Inland-A's clearance time exceeds 35 minutes."},
 {'id': 'line03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which terminal cluster shows the most consistent performance (lowest standard deviation) in '
              'clearance_minutes? (A) Inland-A (B) Inland-B (C) Coastal-B (D) Hybrid-E. Answer with the option letter '
              'only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'min_std_series = min(stds, key=stds.get)\n'
                   "if min_std_series == 'Inland-A':\n"
                   "    answer = 'A'\n"
                   "elif min_std_series == 'Inland-B':\n"
                   "    answer = 'B'\n"
                   "elif min_std_series == 'Coastal-B':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Inland-B has the lowest standard deviation (2.8449) among all terminal clusters.'},
 {'id': 'line03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'When comparing queue_overrun_rate averages, which statement is true? (A) Inland-A has lower average '
              'than Coastal-B (B) Coastal-B has the highest average (C) Coastal-B has the lowest average (D) Hybrid-E '
              'has higher average than Inland-C. Answer with the option letter only.',
  'solution_code': "queue_means = ds['multi_y_stats']['queue_overrun_rate']['group_mean']\n"
                   "coastal_b_mean = queue_means['Coastal-B']\n"
                   '# Find the series with minimum queue_overrun_rate\n'
                   'min_series = min(queue_means, key=queue_means.get)\n'
                   "if min_series == 'Coastal-B':\n"
                   "    answer = 'C'\n"
                   "elif queue_means['Inland-A'] < coastal_b_mean:\n"
                   "    answer = 'A'\n"
                   'elif coastal_b_mean == max(queue_means.values()):\n'
                   "    answer = 'B'\n"
                   "elif queue_means['Hybrid-E'] > queue_means['Inland-C']:\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Coastal-B has the lowest average queue_overrun_rate (0.0759) among all terminal clusters.'},
 {'id': 'line03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The chart title suggests a crossover is visible only in the pre-storm window. Does Inland-A have a '
              'lower average clearance_minutes than Coastal-B across the full season? (A) Yes (B) No (C) Cannot be '
              'determined (D) Only during storm days. Answer with the option letter only.',
  'solution_code': "inland_a_mean = ds['group_mean_y']['Inland-A']\n"
                   "coastal_b_mean = ds['group_mean_y']['Coastal-B']\n"
                   'if inland_a_mean < coastal_b_mean:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Inland-A appears better overall (23.77 vs 24.83), but Coastal-B wins during critical '
                   'pre-storm windows.'},
 {'id': 'line03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'During pre-storm days, which terminal cluster has the best (lowest) average rank for clearance_minutes? '
              '(A) Inland-A (B) Coastal-B (C) Hybrid-E (D) Inland-B. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('phase_label')) == 'pre_storm']\n"
                   "days = sorted({int(r.get('day_index') or 0) for r in rows})\n"
                   'rank_sums, rank_counts = {}, {}\n'
                   'for day in days:\n'
                   "    day_rows = [r for r in rows if int(r.get('day_index') or 0) == day]\n"
                   "    ordered = sorted(day_rows, key=lambda r: (float(r.get('clearance_minutes') or 0), "
                   "str(r.get('series_id') or '')))\n"
                   '    for rank, r in enumerate(ordered, 1):\n'
                   "        series = str(r.get('series_id') or '')\n"
                   '        rank_sums[series] = rank_sums.get(series, 0.0) + rank\n'
                   '        rank_counts[series] = rank_counts.get(series, 0) + 1\n'
                   'means = {s: rank_sums[s] / rank_counts[s] for s in rank_sums}\n'
                   "leader = sorted(means, key=lambda s: (means[s], s))[0] if means else ''\n"
                   "answer = {'Inland-A': 'A', 'Coastal-B': 'B', 'Hybrid-E': 'C', 'Inland-B': 'D'}.get(leader, 'D')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line03_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'If you only consider the default viewport (days 1-26), which terminal appears to be the consistent '
              'leader in clearance_minutes? (A) Coastal-B (B) Inland-B (C) Inland-A (D) Hybrid-E. Answer with the '
              'option letter only.',
  'solution_code': 'by_series = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if 1 <= int(r.get('day_index') or 0) <= 26:\n"
                   "        series = str(r.get('series_id') or '')\n"
                   "        by_series.setdefault(series, []).append(float(r.get('clearance_minutes') or 0))\n"
                   'means = {s: sum(v) / len(v) for s, v in by_series.items() if v}\n'
                   "leader = sorted(means, key=lambda s: (means[s], s))[0] if means else ''\n"
                   "answer = {'Coastal-B': 'A', 'Inland-B': 'B', 'Inland-A': 'C', 'Hybrid-E': 'D'}.get(leader, 'D')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line03_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'When evaluating post-storm performance using queue_overrun_rate, which terminal shows the highest risk '
              'accumulation? (A) Coastal-B (B) Inland-A (C) Hybrid-E (D) Coastal-C. Answer with the option letter '
              'only.',
  'solution_code': "queue_means = ds['multi_y_stats']['queue_overrun_rate']['group_mean']\n"
                   'max_series = max(queue_means, key=queue_means.get)\n'
                   "if max_series == 'Inland-A':\n"
                   "    answer = 'B'\n"
                   "elif max_series == 'Coastal-B':\n"
                   "    answer = 'A'\n"
                   "elif max_series == 'Hybrid-E':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Inland-A has the highest average queue_overrun_rate (0.1073), revealing hidden congestion '
                   'risk masked by clearance time recovery.'},
 {'id': 'line03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the mean clearance_minutes for Inland-A on day_index 13 through 20 inclusive (8 daily points)?',
  'solution_code': "vals=[float(r.get('clearance_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('series_id')) == 'Inland-A' and 13 <= int(r.get('day_index') or 0) <= 20]\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed Inland-A daily values.'},
 {'id': 'line03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many days does Coastal-B achieve rank 1 in clearance_minutes? Answer as an integer.',
  'solution_code': 'count = 0\n'
                   'for day in range(1, 53):\n'
                   "    daily_records = [r for r in ds.get('_records', []) if r['day_index'] == day]\n"
                   "    sorted_records = sorted(daily_records, key=lambda x: x['clearance_minutes'])\n"
                   "    if sorted_records[0]['series_id'] == 'Coastal-B':\n"
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'We check each day to see if Coastal-B has the lowest clearance time (rank 1), which occurs '
                   'primarily during storm days.'},
 {'id': 'line03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is it true that Hybrid-E becomes the top performer when considering queue_overrun_rate in the final '
              'phase (days 45-52)? (A) Yes (B) No (C) Cannot be determined (D) Only compared to inland clusters. '
              'Answer with the option letter only.',
  'solution_code': 'final_phase_queue = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if 45 <= r['day_index'] <= 52:\n"
                   "        sid = r['series_id']\n"
                   '        if sid not in final_phase_queue:\n'
                   '            final_phase_queue[sid] = []\n'
                   "        final_phase_queue[sid].append(r['queue_overrun_rate'])\n"
                   '\n'
                   'avg_queue = {sid: sum(vals)/len(vals) for sid, vals in final_phase_queue.items()}\n'
                   'best_series = min(avg_queue, key=avg_queue.get)\n'
                   '\n'
                   "if best_series == 'Hybrid-E':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Coastal-B maintains the lowest queue_overrun_rate even in the final phase, not Hybrid-E.'},
 {'id': 'line03_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on full-season averages, which terminal cluster would be incorrectly chosen as the best performer '
              'if only clearance_minutes is considered? (A) Coastal-B (B) Inland-A (C) Hybrid-E (D) Inland-B. Answer '
              'with the option letter only.',
  'solution_code': "mean_clearance = ds['group_mean_y']\n"
                   'best_by_clearance = min(mean_clearance, key=mean_clearance.get)\n'
                   '# But Coastal-B is better during critical windows\n'
                   "if best_by_clearance == 'Inland-A':\n"
                   "    answer = 'B'\n"
                   "elif best_by_clearance == 'Coastal-B':\n"
                   "    answer = 'A'\n"
                   "elif best_by_clearance == 'Hybrid-E':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Inland-A has the lowest average clearance time (23.77), but this ignores its poor '
                   'performance during critical pre-storm windows.'}]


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
    return f"Line ({THEME_SLUG})"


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
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">[]</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
    return out


# ---------------------------------------------------------------------------
# ds context / eval / QA bundle
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}

    x_field = str(fr.get("x_axis_field") or "day_index")
    group_field = str(fr.get("group_by_field") or "series_id")
    y_fields = fr.get("y_axis_fields") or ["clearance_minutes", "queue_overrun_rate"]
    y_field = y_fields[0] if y_fields else "clearance_minutes"
    second_y = y_fields[1] if len(y_fields) > 1 else "queue_overrun_rate"
    stage_dim = "phase_label"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    q2_by_g: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
            q2_by_g.setdefault(g, []).append(float(r.get(second_y) or 0))
        st = str(r.get(stage_dim, "") or "")
        if st:
            stage_counts[st] = stage_counts.get(st, 0) + 1

    storm_flag = "storm_alert_flag"
    flag_counts: Dict[str, int] = {storm_flag: sum(1 for r in records if r.get(storm_flag) is True)}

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
        ys = [float(r[y_field]) for r in records if str(r.get(group_field)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r[x_field]) for r in records]
    all_ys = [float(r[y_field]) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    q2_mean = {g: sum(v) / len(v) for g, v in q2_by_g.items()}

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
        "flag_counts": flag_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "aggregate_xy_r": aggregate_xy_r,
        "multi_y_stats": {
            second_y: {"group_mean": q2_mean},
        },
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

    n = len(records)
    desc = (
        f"Line chart (line03): {n} records; metrics clearance_minutes / queue_overrun_rate; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line03_instance",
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


# ---------------------------------------------------------------------------
# show_config
# ---------------------------------------------------------------------------

def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (all keys present)."""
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
        legend_sel = _random_legend_hide(series_names, rng)
        cfg["legend_selected"] = legend_sel
        cfg["visible_series"] = sorted(s for s, vis in legend_sel.items() if vis)
        cfg["hidden_series"] = sorted(s for s, vis in legend_sel.items() if not vis)

    vis_pct = rng.randint(15, 100)
    x_start = rng.randint(0, 100 - vis_pct)
    x_end = x_start + vis_pct
    cfg["data_zoom"] = {"start": x_start, "end": x_end, "visible_percent": vis_pct}

    metric_pick = rng.choice(METRIC_OPTIONS)
    cfg["active_controls"] = {"metric": metric_pick}
    cfg["metric_field"] = metric_pick

    return cfg


# ---------------------------------------------------------------------------
# process / main
# ---------------------------------------------------------------------------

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

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(Path(t).exists() for t, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        Path(fp).write_text(content, encoding="utf-8")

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
    ap = argparse.ArgumentParser(
        description="line03: inject line03_template -> outputs/dataset",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("data_path", nargs="?", type=Path, help="Single data JSON or directory")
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

    data_dir = args.data_dir or DEFAULT_DATA_DIR
    files: List[Path] = []
    if args.data_path:
        files = find_data_files(args.data_path.resolve())
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(p for p in data_dir.glob("*.json") if _is_instance_data_json(p))

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    out_dir = args.output_dir
    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    print(f"[data] {files[0].parent if files else data_dir}")
    print(f"[out]  {out_dir.resolve()}")
    print("-" * 60)

    ok = 0
    total = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p.resolve(), out_dir.resolve(), lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
