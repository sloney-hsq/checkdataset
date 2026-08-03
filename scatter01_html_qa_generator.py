#!/usr/bin/env python3
"""
scatter_01：数据 JSON → scatter01_template.html 注入 → outputs/dataset（HTML + QA JSON）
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
TEMPLATE_NAME = "scatter01_template.html"
THEME_JSON_NAME = "zzz_scatter_01_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter_01"

# === show_config 随机化常量 ===
GROUP_FIELD = "facility_id"
METRIC_OPTIONS: List[str] = ["first_pass_yield", "maintenance_backlog_hours", "relative_to_facility_median"]
BAND_OPTIONS: List[str] = ["all", "mid"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_01_package_re.json"

WINDOW_LOCATOR_SPECS: Dict[str, Dict[str, Any]] = {
    "scatter_01_q04": {
        "start": 0,
        "end": 8,
        "summary": "What is the mean first_pass_yield over that set?",
    },
    "scatter_01_q07": {
        "start": 5,
        "end": 13,
        "summary": "What is the mean first_pass_yield over that set?",
    },
    "scatter_01_q13": {
        "start": 0,
        "end": 6,
        "summary": "What is the median first_pass_yield over that set?",
    },
    "scatter_01_q17": {
        "start": 10,
        "end": 18,
        "summary": "What is the mean first_pass_yield over that set?",
    },
}

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [{'id': 'scatter_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Histogram. Answer with the option letter '
              'only.',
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
 {'id': 'scatter_01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by point color in the scatter plot? (A) staffing_model (B) facility_id (C) stage_code (D) '
              'overtime_share. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\n"
                   "if group_field == 'facility_id':\n"
                   "    answer = 'B'\n"
                   "elif group_field == 'staffing_model':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_code':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The group_by_field in raw_field_roles is 'facility_id', which maps to point color encoding."},
 {'id': 'scatter_01_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Are there at least four distinct color groups (legend series)? (A) Yes (B) No',
  'solution_code': "answer = 'A' if len(ds.get('group_counts') or {}) >= 4 else 'B'",
  'solution_note': 'Threshold on len(group_counts); avoids exact legend count from invisible tallies.'},
 {'id': 'scatter_01_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the largest first_pass_yield value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "values = [float(r.get('first_pass_yield') or 0) for r in ds.get('_records', []) if r.get('first_pass_yield') is not "
                   'None]\n'
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Extremum over the tooltip-visible first_pass_yield value; no source-file order.'},
 {'id': 'scatter_01_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum first_pass_yield value observed in the Meridian facility? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "max_yield = ds['group_max_y']['Meridian']\nanswer = round(max_yield, 4)",
  'solution_note': 'The group_max_y dictionary contains the maximum yield per facility.'},
 {'id': 'scatter_01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'How many facilities have a mean first_pass_yield greater than 80? Answer as an integer.',
  'solution_code': "count = sum(1 for mean in ds['group_mean_y'].values() if mean > 80)\nanswer = count",
  'solution_note': 'Count facilities whose group_mean_y exceeds 80.'},
 {'id': 'scatter_01_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Within the throughput range [260, 320], how many Aurora shifts have a first_pass_yield below 85? Answer as an integer.',
  'solution_code': 'records = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    u = r['units_per_hour']\n"
                   "    y = r['first_pass_yield']\n"
                   "    fid = r['facility_id']\n"
                   "    if fid == 'Aurora' and 260 <= u <= 320 and y < 85:\n"
                   '        records.append(r)\n'
                   'answer = len(records)',
  'solution_note': 'Filter Aurora records within the specified throughput window and count those with yield below 85.'},
 {'id': 'scatter_01_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'For Aurora and Valley separately, sort records by record_id and take the first 4 of each. What is the mean first_pass_yield '
              'difference (Aurora minus Valley)?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "a = sorted([r for r in records if str(r.get('facility_id') or '') == 'Aurora'], key=lambda r: str(r.get('record_id') "
                   "or ''))[:4]\n"
                   "b = sorted([r for r in records if str(r.get('facility_id') or '') == 'Valley'], key=lambda r: str(r.get('record_id') "
                   "or ''))[:4]\n"
                   "ma = sum(float(r.get('first_pass_yield') or 0) for r in a) / len(a) if a else 0.0\n"
                   "mb = sum(float(r.get('first_pass_yield') or 0) for r in b) / len(b) if b else 0.0\n"
                   'answer = round(ma - mb, 4)',
  'solution_note': 'Four records per named facility keep the total tooltip budget at eight.'},
 {'id': 'scatter_01_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Is the Pearson correlation coefficient between units_per_hour and first_pass_yield within the Harbor facility? positive, '
              'negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the option letter only.',
  'solution_code': "r = ds['subgroup_pearson_r']['Harbor']\n"
                   'answer = round(r, 4)\n'
                   'correlation = float(answer)\n'
                   'if correlation > 0:\n'
                   "    answer = 'A'\n"
                   'elif correlation < 0:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, then compare it with '
                   'zero; no exact coefficient is requested.'},
 {'id': 'scatter_01_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many facilities exhibit a negative within-facility slope direction for the relationship between units_per_hour and '
              'first_pass_yield? Answer as an integer.',
  'solution_code': "count = sum(1 for direction in ds['subgroup_slope_direction'].values() if direction == 'negative')\nanswer = count",
  'solution_note': "Count facilities where subgroup_slope_direction is 'negative'."},
 {'id': 'scatter_01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'After isolating the Summit facility, use Pearson r to classify the throughput-yield relationship: Strongly positive means r '
              '> 0.5; weakly positive means 0 < r <= 0.5. (A) Strongly positive (B) Weakly positive (C) Negative (D) No linear '
              'relationship. Answer with the option letter only.',
  'solution_code': "r=float((ds.get('subgroup_pearson_r') or {}).get('Summit',0.0))\n"
                   "answer='A' if r>0.5 else ('B' if r>0 else ('C' if r<0 else 'D'))",
  'solution_note': 'Apply the stated Pearson-r thresholds to the Summit series.'},
 {'id': 'scatter_01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which listed facility has the largest positive Pearson correlation coefficient between speed and quality? Break an exact '
              'tie alphabetically. (A) Aurora (B) Meridian (C) Valley (D) Pinecrest. Answer with the option letter only.',
  'solution_code': "opts=['Aurora','Meridian','Valley','Pinecrest']; corr=ds.get('subgroup_pearson_r') or {}\n"
                   "a={x:float(corr[x]) for x in opts if x in corr and float(corr[x])>0}; best=min(a,key=lambda x:(-a[x],x)) if a else ''\n"
                   "answer={'Aurora':'A','Meridian':'B','Valley':'C','Pinecrest':'D'}.get(best,'D')",
  'solution_note': 'Choose the listed positive Pearson-r maximum, using alphabetical tie-break.'},
 {'id': 'scatter_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For the Aurora facility, is the throughput-yield association positive, negative, or zero by Pearson r? (A) Positive (B) '
              'Negative (C) Zero (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "r=(ds.get('subgroup_pearson_r') or {}).get('Aurora')\n"
                   "answer='D' if r is None else ('A' if float(r)>0 else ('B' if float(r)<0 else 'C'))",
  'solution_note': 'This asks about observed association, not a causal effect.'},
 {'id': 'scatter_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest first_pass_yield value shown in a data-point tooltip? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'first_pass_yield'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed first_pass_yield values; no metadata, hidden flag, internal '
                   'ID, or implicit ordering is used.'},
 {'id': 'scatter_01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest first_pass_yield value shown in a data-point tooltip? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'first_pass_yield'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed first_pass_yield values; no metadata, hidden flag, internal '
                   'ID, or implicit ordering is used.'},
 {'id': 'scatter_01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which listed facility has the smallest Pearson correlation coefficient between speed and quality? Break an exact tie '
              'alphabetically. (A) Coastal (B) Ridgeline (C) Meridian (D) Harbor. Answer with the option letter only.',
  'solution_code': "opts=['Coastal','Ridgeline','Meridian','Harbor']; corr=ds.get('subgroup_pearson_r') or {}\n"
                   "a={x:float(corr[x]) for x in opts if x in corr}; worst=min(a,key=lambda x:(a[x],x)) if a else ''\n"
                   "answer={'Coastal':'A','Ridgeline':'B','Meridian':'C','Harbor':'D'}.get(worst,'D')",
  'solution_note': 'Use the smallest listed Pearson r and alphabetical tie-break.'},
 {'id': 'scatter_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For the Valley facility, sort records by record_id and use the first 8 records only. What is their mean first_pass_yield?',
  'solution_code': "recs = sorted([r for r in ds.get('_records', []) if str(r.get('facility_id') or '') == 'Valley'], key=lambda r: "
                   "str(r.get('record_id') or ''))[:8]\n"
                   "ys = [float(r.get('first_pass_yield') or 0) for r in recs]\n"
                   'answer = round(sum(ys) / len(ys), 4) if ys else 0.0',
  'solution_note': 'The explicit Valley subset uses at most eight tooltip points.'},
 {'id': 'scatter_01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many records fall into the high-throughput band (above 269.45 units_per_hour)? Answer as an integer.',
  'solution_code': "high_count = ds['x_band_high_count']\nanswer = high_count",
  'solution_note': 'The x_band_high_count is precomputed as the count above the high cutoff.'},
 {'id': 'scatter_01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does the Pinecrest facility follow the same speed-yield relationship direction as the aggregate trend? (A) Yes (B) No (C) '
              'Only partially (D) Relationship is flat. Answer with the option letter only.',
  'solution_code': "aggregate_r = ds['aggregate_xy_r']  # positive\n"
                   "pine_r = ds['subgroup_pearson_r']['Pinecrest']  # 0.9195, positive\n"
                   'if (aggregate_r > 0 and pine_r > 0) or (aggregate_r < 0 and pine_r < 0):\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Pinecrest does follow the aggregate direction (both positive), so no reversal here; the trap is that not all '
                   'facilities reverse.'},
 {'id': 'scatter_01_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "For Aurora and Valley, compare first_pass_yield at each facility's lowest and highest units_per_hour records. Do the two "
              'yield directions differ? (A) Yes (B) No (C) At least one direction is flat (D) Cannot determine. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def direction(facility):\n'
                   "    rows = [r for r in records if str(r.get('facility_id') or '') == facility and r.get('units_per_hour') is not None "
                   "and r.get('first_pass_yield') is not None]\n"
                   '    if len(rows) < 2:\n'
                   '        return None\n'
                   "    low = min(rows, key=lambda r: float(r.get('units_per_hour') or 0))\n"
                   "    high = max(rows, key=lambda r: float(r.get('units_per_hour') or 0))\n"
                   "    delta = float(high.get('first_pass_yield') or 0) - float(low.get('first_pass_yield') or 0)\n"
                   '    return 1 if delta > 0 else (-1 if delta < 0 else 0)\n'
                   "aurora, valley = direction('Aurora'), direction('Valley')\n"
                   'if aurora is None or valley is None:\n'
                   "    answer = 'D'\n"
                   'elif aurora == 0 or valley == 0:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'A' if aurora != valley else 'B'",
  'solution_note': "Use the four visible endpoint records defined by the two named facilities' lowest and highest units_per_hour values."}]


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
        "default_metric": data.get("default_metric", "first_pass_yield"),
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
    xf = str(fr.get("x_field") or "units_per_hour")
    yf = str(fr.get("y_field") or "first_pass_yield")
    gf = str(fr.get("group_by_field") or "facility_id")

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
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_median_y = {g: float(statistics.median(v)) if v else 0.0 for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    all_y = [float(r.get(yf) or 0) for r in records]

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys = [float(r.get(yf) or 0) for r in records if str(r.get(gf)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r.get(xf) or 0) for r in records]
    all_ys = [float(r.get(yf) or 0) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    x_high_cutoff = 269.45
    x_band_high_count = sum(1 for r in records if float(r.get(xf) or 0) > x_high_cutoff)

    if all_y:
        y_global = {
            "max": max(all_y),
            "min": min(all_y),
            "mean": sum(all_y) / len(all_y),
            "median": float(statistics.median(all_y)),
        }
    else:
        y_global = {"max": 0.0, "min": 0.0, "mean": 0.0, "median": 0.0}

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "aggregate_xy_r": aggregate_xy_r,
        "x_band_high_count": x_band_high_count,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def build_hover_locators(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Map raw record order to the scatter series/dataIndex addresses used by hover/click."""
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    series_index_map = {name: idx for idx, name in enumerate(series_names)}
    series_offsets: Dict[str, int] = {}
    locators: List[Dict[str, Any]] = []

    for record in records:
        series_name = str(record.get(GROUP_FIELD) or "")
        data_index = series_offsets.get(series_name, 0)
        locators.append(
            {
                "component_type": "series",
                "series_name": series_name,
                "series_index": series_index_map.get(series_name, 0),
                "data_index": data_index,
            }
        )
        series_offsets[series_name] = data_index + 1

    return locators


def render_question(question_spec: Dict[str, Any], records: List[Dict[str, Any]]) -> str:
    qid = str(question_spec.get("id") or "")
    locator_spec = WINDOW_LOCATOR_SPECS.get(qid)
    if not locator_spec:
        return str(question_spec["question"])

    locators = build_hover_locators(records)[locator_spec["start"]:locator_spec["end"]]
    locator_json = json.dumps(locators, ensure_ascii=False, separators=(", ", ": "))
    return (
        'First set Throughput band to "Full range". '
        "If any listed series is hidden, make it visible from the legend. "
        "Use only these chart points, addressed exactly as hover arguments: "
        f"{locator_json} "
        f"{locator_spec['summary']}"
    )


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
                "question": render_question(q, records),
                "answer": str(answer) if answer is not None else "",
                "solution_note": q.get("solution_note", ""),
            }
        )

    n = len(records)
    nf = len({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    desc = (
        f"Scatter: {n} assembly shifts across {nf} facilities. "
        f"Axes: units_per_hour vs first_pass_yield; overtime encodes symbol size. "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter_01_instance",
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


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    # 1) Legend：隐藏 1~5 个系列（key 数 = 系列数）
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)

    # 2) dataZoom：各轴随机可见比例 + 平移窗口
    x_vis = rng.randint(15, 100)
    x_start = rng.randint(0, 100 - x_vis)
    x_end = x_start + x_vis
    y_vis = rng.randint(15, 100)
    y_start = rng.randint(0, 100 - y_vis)
    y_end = y_start + y_vis
    cfg["data_zoom"] = {
        "x_start": x_start,
        "x_end": x_end,
        "x_visible_percent": x_vis,
        "y_start": y_start,
        "y_end": y_end,
        "y_visible_percent": y_vis,
    }


    # 3) 控件：各维度从真实可选值随机
    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if BAND_OPTIONS:
        active["band"] = rng.choice(BAND_OPTIONS)
    for attr, options in EXTRA_CONTROLS.items():
        active[attr] = rng.choice(options)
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

    # --- QA JSONs（A / _show 共享同一组 10 题）---
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg: Dict[str, Any] = {"chart_type": CHART_TYPE}
    if pkg_path.is_file():
        pkg.update(load_json(pkg_path))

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
        description="scatter_01：inject scatter01_template → outputs/dataset",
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


# Keep formerly source-order-based questions synchronized with their formal QA source.
if __name__ == "__main__":
    raise SystemExit(main())
