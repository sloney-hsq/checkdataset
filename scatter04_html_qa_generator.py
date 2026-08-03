#!/usr/bin/env python3
"""
scatter04：数据 JSON → scatter04_template.html 注入 → outputs/dataset（HTML + QA JSON）
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "scatter04_template.html"
THEME_JSON_NAME = "zzz_scatter_04_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter04"

QA_SAMPLE_SIZE = 4

# === show_config 随机化常量 ===
GROUP_FIELD = "tutoring_track"
METRIC_OPTIONS: List[str] = ["mock_exam_score", "final_exam_variance", "fatigue_index"]
BAND_OPTIONS: List[str] = ["all", "story", "cutoff"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'scatter04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Histogram. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'scatter')\n"
                   "if chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'scatter' in the package specification."},
 {'id': 'scatter04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the size of the points? (A) mock_exam_score (B) weekly_practice_hours (C) '
              'tutoring_track (D) attendance_consistency. Answer with the option letter only.',
  'solution_code': "size_field = ds['raw_field_roles']['size_field']\n"
                   "if size_field == 'attendance_consistency':\n"
                   "    answer = 'D'\n"
                   "elif size_field == 'mock_exam_score':\n"
                   "    answer = 'A'\n"
                   "elif size_field == 'weekly_practice_hours':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The size encoding is mapped to 'attendance_consistency' as per the raw_field_roles in derived "
                   'stats.'},
 {'id': 'scatter04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Among hybrid_basic students, sort records by record_id and use the first 8 records only. What is their '
              'mean mock_exam_score?',
  'solution_code': "records = sorted([r for r in ds.get('_records', []) if str(r.get('tutoring_track') or '') == "
                   "'hybrid_basic'], key=lambda r: str(r.get('record_id') or ''))[:8]\n"
                   "answer = round(sum(float(r.get('mock_exam_score') or 0) for r in records) / len(records), 4) if "
                   'records else 0.0',
  'solution_note': 'The named track and explicit first-eight slice are tooltip-bounded.'},
 {'id': 'scatter04_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum mock_exam_score observed among all students in the self_paced track? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_score = ds['group_max_y']['self_paced']\nanswer = round(max_score, 4)",
  'solution_note': 'The group-wise maximum for mock_exam_score is precomputed in derived stats for each tutoring '
                   'track.'},
 {'id': 'scatter04_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the 8 students with the lexicographically smallest record_id, what proportion belong to the '
              'guided_track tutoring group?',
  'solution_code': "answer = ds['qa_budget']['narrow8_guided_share']",
  'solution_note': 'guided_track count / 8 over the narrow8 slice (qa_budget.narrow8_guided_share).'},
 {'id': 'scatter04_q06',
 'level': 'L1',
 'question_type': 'rank_query',
 'question': 'What is the maximum visible plotted y-value for the remedial_support subgroup? Answer as a decimal '
             'rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('remedial_support', 0.0)), 4)",
 'solution_note': "Use the named remedial_support subgroup's visible extreme."},
 {'id': 'scatter04_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'How many more students are in the guided_track than in the remedial_support track? Answer as an '
              'integer.',
  'solution_code': "guided = ds['group_counts']['guided_track']\n"
                   "remedial = ds['group_counts']['remedial_support']\n"
                   'answer = guided - remedial',
  'solution_note': 'The difference in counts between two tutoring tracks is computed from precomputed group counts.'},
 {'id': 'scatter04_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest mock_exam_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'mock_exam_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed mock_exam_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter04_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient between weekly_practice_hours and mock_exam_score for the '
             'hybrid_advanced track? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer '
             'with the option letter only.',
 'solution_code': "r_val = ds['subgroup_pearson_r']['hybrid_advanced']\n"
                  'answer = round(r_val, 4)\n'
                  'correlation = float(answer)\n'
                  'if correlation > 0:\n'
                  "    answer = 'A'\n"
                  'elif correlation < 0:\n'
                  "    answer = 'B'\n"
                  'else:\n'
                  "    answer = 'C'",
 'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                  'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'scatter04_q10',
 'level': 'L2',
 'question_type': 'outlier_identification',
 'question': 'What is the maximum visible plotted y-value for the self_paced subgroup? Answer as a decimal rounded to '
             '4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('self_paced', 0.0)), 4)",
 'solution_note': "Use the named self_paced subgroup's visible extreme."},
 {'id': 'scatter04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which tutoring track shows the strongest positive relationship between practice hours and mock score? '
              '(A) guided_track (B) self_paced (C) hybrid_advanced (D) intensive_cohort. Answer with the option letter '
              'only.',
  'solution_code': "r_vals = ds['subgroup_pearson_r']\n"
                   'best_track = max(r_vals, key=r_vals.get)\n'
                   "if best_track == 'guided_track':\n"
                   "    answer = 'A'\n"
                   "elif best_track == 'self_paced':\n"
                   "    answer = 'B'\n"
                   "elif best_track == 'hybrid_advanced':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The track with the highest Pearson correlation coefficient has the strongest linear relationship.'},
 {'id': 'scatter04_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Comparing mean mock_exam_score, which statement is true? (A) guided_track > self_paced (B) self_paced > '
              'guided_track (C) They are equal (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "guided_mean = ds['group_mean_y']['guided_track']\n"
                   "self_paced_mean = ds['group_mean_y']['self_paced']\n"
                   'if self_paced_mean > guided_mean:\n'
                   "    answer = 'B'\n"
                   'elif guided_mean > self_paced_mean:\n'
                   "    answer = 'A'\n"
                   'elif guided_mean == self_paced_mean:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The mean scores for both tracks are directly comparable using precomputed group means.'},
 {'id': 'scatter04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "The title states that 'Practice Gains Flatten at Scholarship Cutoff'. Does the self_paced track exhibit "
              'this flattening in the cutoff band? (A) Yes (B) No (C) Cannot be determined (D) Only for some students. '
              'Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('tutoring_track')) == 'self_paced' and 28 "
                   "<= float(r.get('weekly_practice_hours') or 0) <= 38]\n"
                   "xs = [float(r['weekly_practice_hours']) for r in rows]\n"
                   "ys = [float(r['mock_exam_score']) for r in rows]\n"
                   'n = len(xs)\n'
                   'mx = sum(xs) / n if n else 0.0\n'
                   'my = sum(ys) / n if n else 0.0\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\n'
                   'corr = num / den if den else 0.0\n'
                   "answer = 'A' if n >= 2 and abs(corr) < 0.3 else ('B' if n >= 2 else 'C')",
  'solution_note': 'Trap: The global trend suggests continuous gains, but local inspection reveals flattening for '
                   'self_paced in the cutoff band due to the threshold_effect mechanism.'},
 {'id': 'scatter04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest mock_exam_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'mock_exam_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed mock_exam_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter04_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest mock_exam_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'mock_exam_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed mock_exam_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter04_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest mock_exam_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'mock_exam_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed mock_exam_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For hybrid_basic students with weekly_practice_hours 28-38 and mock_exam_score 85-92 inclusive, sort by '
              'record_id and use the first 8 records only. What is their mean final_exam_variance?',
  'solution_code': "records = [r for r in ds.get('_records', []) if str(r.get('tutoring_track') or '') == "
                   "'hybrid_basic' and 28 <= float(r.get('weekly_practice_hours') or 0) <= 38 and 85 <= "
                   "float(r.get('mock_exam_score') or 0) <= 92]\n"
                   "records.sort(key=lambda r: str(r.get('record_id') or ''))\n"
                   'records = records[:8]\n'
                   "answer = round(sum(float(r.get('final_exam_variance') or 0) for r in records) / len(records), 4) "
                   'if records else 0.0',
  'solution_note': 'The visible track and two numeric ranges are explicitly restricted to eight records.'},
 {'id': 'scatter04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For self_paced students with weekly_practice_hours 28-38 and mock_exam_score 85-92 inclusive, sort by '
              'record_id and use the first 8 records only. What is their mean final_exam_variance?',
  'solution_code': "records = [r for r in ds.get('_records', []) if str(r.get('tutoring_track') or '') == 'self_paced' "
                   "and 28 <= float(r.get('weekly_practice_hours') or 0) <= 38 and 85 <= "
                   "float(r.get('mock_exam_score') or 0) <= 92]\n"
                   "records.sort(key=lambda r: str(r.get('record_id') or ''))\n"
                   'records = records[:8]\n'
                   "answer = round(sum(float(r.get('final_exam_variance') or 0) for r in records) / len(records), 4) "
                   'if records else 0.0',
  'solution_note': 'The visible track and two numeric ranges are explicitly restricted to eight records.'},
 {'id': 'scatter04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the global Pearson correlation coefficient greater than 0.8? (A) Yes (B) No (C) Exactly 0.8 (D) '
              'Cannot be determined. Answer with the option letter only.',
  'solution_code': "r_global = ds['aggregate_xy_r']\n"
                   'if r_global > 0.8:\n'
                   "    answer = 'A'\n"
                   'elif r_global < 0.8:\n'
                   "    answer = 'B'\n"
                   'elif r_global == 0.8:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: While the global correlation is strong (0.8764), this masks the local breakdown in the '
                   'cutoff region for certain tracks.'},
 {'id': 'scatter04_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest mock_exam_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'mock_exam_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed mock_exam_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'}]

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
    return f"Scatter ({THEME_SLUG})"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "story_metadata": data.get("story_metadata"),
        "configuration": data.get("configuration"),
        "variation_profile": data.get("variation_profile"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "default_metric": data.get("default_metric", "mock_exam_score"),
        "alternative_metrics": data.get("alternative_metrics", []),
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


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    xf = str(fr.get("x_field") or "weekly_practice_hours")
    yf = str(fr.get("y_field") or "mock_exam_score")
    gf = str(fr.get("group_by_field") or "tutoring_track")

    def _regression_slope(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 3 or len(ys) != n:
            return 0.0
        mx, my = sum(xs) / n, sum(ys) / n
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = sum((x - mx) ** 2 for x in xs)
        return 0.0 if den < 1e-12 else num / den

    def _is_scholarship_cutoff_region(r: Dict[str, Any]) -> bool:
        h = float(r.get(xf) or 0)
        s = float(r.get("mock_exam_score") or 0)
        return 28.0 <= h <= 38.0 and 85.0 <= s <= 92.0

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(yf) or 0))

    def _pearson_r(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 2 or len(ys) != n:
            return 0.0
        mx, my = sum(xs) / n, sum(ys) / n
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
        dy = math.sqrt(sum((y - my) ** 2 for y in ys))
        if dx * dy == 0:
            return 0.0
        return num / (dx * dy)

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_median_y = {g: statistics.median(v) for g, v in group_vals.items()}
    group_std_y: Dict[str, float] = {}
    for g, v in group_vals.items():
        group_std_y[g] = statistics.stdev(v) if len(v) > 1 else 0.0

    all_y = [float(r.get(yf) or 0) for r in records]

    subgroup_pearson_r: Dict[str, float] = {}
    for g in group_vals:
        xs = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys = [float(r.get(yf) or 0) for r in records if str(r.get(gf)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)

    all_xs = [float(r.get(xf) or 0) for r in records]
    all_ys = [float(r.get(yf) or 0) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    y_mean = sum(all_y) / len(all_y) if all_y else 0.0

    # QA 固定按 mock_exam_score 出题（与当前 chart y_field 可切换无关）
    ms_field = "mock_exam_score"
    group_vals_ms: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals_ms.setdefault(g, []).append(float(r.get(ms_field) or 0))

    group_mean_ms = {g: sum(v) / len(v) for g, v in group_vals_ms.items()}
    group_max_ms = {g: max(v) for g, v in group_vals_ms.items()}
    group_median_ms = {g: statistics.median(v) for g, v in group_vals_ms.items()}
    group_std_ms: Dict[str, float] = {}
    for g, v in group_vals_ms.items():
        group_std_ms[g] = statistics.stdev(v) if len(v) > 1 else 0.0

    all_ms = [float(r.get(ms_field) or 0) for r in records]
    subgroup_pearson_ms: Dict[str, float] = {}
    for g in group_vals_ms:
        xs_g = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys_g = [float(r.get(ms_field) or 0) for r in records if str(r.get(gf)) == g]
        subgroup_pearson_ms[g] = round(_pearson_r(xs_g, ys_g), 4)

    all_xs_practice = [float(r.get(xf) or 0) for r in records]
    all_ys_mock = [float(r.get(ms_field) or 0) for r in records]
    aggregate_practice_vs_mock_r = round(_pearson_r(all_xs_practice, all_ys_mock), 4)

    y_mean_ms = sum(all_ms) / len(all_ms) if all_ms else 0.0

    qa_ms = {
        "y_global": {
            "mean": y_mean_ms,
            "min": min(all_ms) if all_ms else 0.0,
            "max": max(all_ms) if all_ms else 0.0,
            "median": statistics.median(all_ms) if all_ms else 0.0,
        },
        "group_mean_y": group_mean_ms,
        "group_max_y": group_max_ms,
        "group_median_y": group_median_ms,
        "group_std_y": group_std_ms,
        "subgroup_pearson_r": subgroup_pearson_ms,
    }

    narrow8 = sorted(records, key=lambda r: str(r.get("record_id") or ""))[:8]
    g8 = sum(1 for r in narrow8 if str(r.get(gf, "")) == "guided_track")
    r8 = sum(1 for r in narrow8 if str(r.get(gf, "")) == "remedial_support")
    qa_budget = {
        "narrow8_mean_mock": statistics.fmean(float(r.get("mock_exam_score") or 0) for r in narrow8)
        if narrow8
        else 0.0,
        "narrow8_guided_share": round(g8 / len(narrow8), 4) if narrow8 else 0.0,
        "narrow8_guided_minus_remedial": g8 - r8,
    }

    cutoff_region_record_count = sum(1 for r in records if _is_scholarship_cutoff_region(r))

    mean_var_lists: Dict[str, List[float]] = {}
    for r in records:
        if not _is_scholarship_cutoff_region(r):
            continue
        tr = str(r.get(gf, ""))
        if not tr:
            continue
        mean_var_lists.setdefault(tr, []).append(float(r.get("final_exam_variance") or 0))
    qa_mean_variance_by_track_in_cutoff = {
        tr: statistics.fmean(vs) for tr, vs in mean_var_lists.items() if vs
    }

    sp_co = [r for r in records if str(r.get(gf, "")) == "self_paced" and _is_scholarship_cutoff_region(r)]
    sx_co = [float(r.get(xf) or 0) for r in sp_co]
    sy_co = [float(r.get("mock_exam_score") or 0) for r in sp_co]
    qa_self_paced_cutoff_slope = _regression_slope(sx_co, sy_co)

    sp_hi = [r for r in sp_co if float(r.get(xf) or 0) > 28.0]
    sx_hi = [float(r.get(xf) or 0) for r in sp_hi]
    sy_hi = [float(r.get("mock_exam_score") or 0) for r in sp_hi]
    qa_self_paced_cutoff_slope_gt28 = _regression_slope(sx_hi, sy_hi)

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": {
            "mean": y_mean,
            "min": min(all_y) if all_y else 0.0,
            "max": max(all_y) if all_y else 0.0,
            "median": statistics.median(all_y) if all_y else 0.0,
        },
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_median_y": group_median_y,
        "group_std_y": group_std_y,
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "scenario_mode": data.get("scenario_mode"),
        "subgroup_pearson_r": subgroup_pearson_r,
        "aggregate_xy_r": aggregate_xy_r,
        "aggregate_practice_vs_mock_r": aggregate_practice_vs_mock_r,
        "qa_ms": qa_ms,
        "qa_budget": qa_budget,
        "qa_mean_variance_by_track_in_cutoff": qa_mean_variance_by_track_in_cutoff,
        "cutoff_region_record_count": cutoff_region_record_count,
        "qa_self_paced_cutoff_point_count": len(sp_co),
        "qa_self_paced_cutoff_gt28_point_count": len(sp_hi),
        "qa_self_paced_cutoff_slope": qa_self_paced_cutoff_slope,
        "qa_self_paced_cutoff_slope_gt28": qa_self_paced_cutoff_slope_gt28,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: object, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    code = "".join(solution_code) if isinstance(solution_code, tuple) else str(solution_code)
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg}
    try:
        exec(code, ns)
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
        f"Scatter: {n} observations; weekly_practice_hours vs switchable Y (mock score, variance, fatigue). "
        f"Color: tutoring_track; size: attendance_consistency (point symbol size). Scenario: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter04_instance",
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
        "notes": "Tabular source: outputs/data_json; dataset folder is for HTML/QA evaluation.",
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


def _random_data_zoom_axis(rng: random.Random) -> Tuple[int, int]:
    """start in [0, 35], end in [start+30, 100] (at least 30% window)."""
    start = rng.randint(0, 35)
    end = min(100, rng.randint(start + 30, 100))
    return start, end


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    # 1) Legend：隐藏 1~5 个系列（key 数 = 系列数）
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)

    # 2) dataZoom：x / y 滑块各一组随机范围（Scatter 双轴）
    x_start, x_end = _random_data_zoom_axis(rng)
    y_start, y_end = _random_data_zoom_axis(rng)
    cfg["data_zoom"] = {
        "x_start": x_start,
        "x_end": x_end,
        "y_start": y_start,
        "y_end": y_end,
    }

    # 3) 控件状态 + metric_field 与 active_controls.metric 一致
    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if BAND_OPTIONS:
        active["band"] = rng.choice(BAND_OPTIONS)
    for attr, options in EXTRA_CONTROLS.items():
        active[attr] = rng.choice(options)
    if active:
        cfg["active_controls"] = active
    if active.get("metric"):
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
        return False, f"no records in {data_path}"

    title = pick_title(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    # --- A variant (original) ---
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）；pkg 仅用实例 data JSON，不读 zzz package ---
    pkg: Dict[str, Any] = data

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = bundle_show.get("id", "") + "_show"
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
        description="scatter04：inject scatter04_template → outputs/dataset",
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


if __name__ == "__main__":
    raise SystemExit(main())
