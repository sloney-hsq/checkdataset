#!/usr/bin/env python3
"""
scatter05：数据 JSON → scatter05_template.html 注入 → outputs/dataset（HTML + QA JSON）
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "scatter05_template.html"
THEME_JSON_NAME = "zzz_scatter_05_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter05"

QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_05_package_re.json"

# === show_config 随机化常量 ===
GROUP_FIELD = "vehicle_class"
METRIC_OPTIONS: List[str] = ["on_time_delivery_rate", "temperature_excursion_count", "punctuality_vs_class_median"]
BAND_OPTIONS: List[str] = ["all", "pocket"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

QA_POOL: List[Dict[str, Any]] = [{'id': 'scatter05_q01',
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
 {'id': 'scatter05_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the size of the points? (A) on_time_delivery_rate (B) '
              'temperature_excursion_count (C) shipment_volume (D) trailer_unit_age. Answer with the option letter '
              'only.',
  'solution_code': "size_field = str(ds['raw_field_roles'].get('size_field') or '')\n"
                   "if size_field == 'shipment_volume':\n"
                   "    answer = 'C'\n"
                   "elif size_field == 'on_time_delivery_rate':\n"
                   "    answer = 'A'\n"
                   "elif size_field == 'temperature_excursion_count':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The size encoding is mapped to 'shipment_volume' in the series configuration."},
 {'id': 'scatter05_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Among the 8 records with the lowest transit_minutes (ties broken by ascending record_id), what is the '
              'median on_time_delivery_rate?',
  'solution_code': 'import statistics\n'
                   "xf = str(ds['field_mapping'].get('x_field') or 'transit_minutes')\n"
                   "yf = str(ds['field_mapping'].get('y_field') or 'on_time_delivery_rate')\n"
                   "recs = list(ds['_records'])\n"
                   "recs.sort(key=lambda r: (float(r.get(xf) or 0), str(r.get('record_id') or '')))\n"
                   'chunk = recs[:8]\n'
                   'ys = [float(r.get(yf) or 0) for r in chunk]\n'
                   'answer = round(float(statistics.median(ys)), 4) if ys else 0.0',
  'solution_note': 'Median y over the 8 lowest-x records (tie-break record_id); 8-point explicit scope fits the 6–8 '
                   'aggregate window.'},
 {'id': 'scatter05_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'How many records belong to the vehicle class that has the largest record count? Answer as an integer.',
  'solution_code': "gc = ds['group_counts']\nif not gc:\n    answer = 0\nelse:\n    answer = int(max(gc.values()))\n",
  'solution_note': 'Max group size (mode class count); avoids invisible proportion-of-total wording.'},
 {'id': 'scatter05_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum on_time_delivery_rate observed for the 'refrigerated_truck' vehicle class? Answer "
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['refrigerated_truck']\nanswer = round(max_val, 4)",
  'solution_note': 'The maximum y-value for refrigerated_truck is precomputed in group_max_y.'},
 {'id': 'scatter05_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': "How many records are there in the 'in_event_1' stage? Answer as an integer.",
  'solution_code': "answer = ds['stage_counts']['in_event_1']",
  'solution_note': 'The count of records in each stage is provided in stage_counts.'},
 {'id': 'scatter05_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest on_time_delivery_rate value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'on_time_delivery_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed on_time_delivery_rate values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter05_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'For motorcycle_courier and ambient_van separately, sort records by record_id and take the first 4 of '
              'each. What is the mean on_time_delivery_rate difference (motorcycle_courier minus ambient_van)?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "a = sorted([r for r in records if str(r.get('vehicle_class') or '') == 'motorcycle_courier'], "
                   "key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "b = sorted([r for r in records if str(r.get('vehicle_class') or '') == 'ambient_van'], key=lambda "
                   "r: str(r.get('record_id') or ''))[:4]\n"
                   "ma = sum(float(r.get('on_time_delivery_rate') or 0) for r in a) / len(a) if a else 0.0\n"
                   "mb = sum(float(r.get('on_time_delivery_rate') or 0) for r in b) / len(b) if b else 0.0",
  'solution_note': 'Four records per named vehicle class keep the total tooltip budget at eight.'},
 {'id': 'scatter05_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient between transit_minutes and on_time_delivery_rate for the '
             "'refrigerated_van' subgroup? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. "
             'Answer with the option letter only.',
 'solution_code': "r = ds['subgroup_pearson_r']['refrigerated_van']\n"
                  'answer = round(r, 4)\n'
                  'correlation = float(answer)\n'
                  'if correlation > 0:\n'
                  "    answer = 'A'\n"
                  'elif correlation < 0:\n'
                  "    answer = 'B'\n"
                  'else:\n'
                  "    answer = 'C'",
 'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                  'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'scatter05_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the minimum on_time_delivery_rate observed for the 'cargo_bike' vehicle class? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y']['cargo_bike']\nanswer = round(min_val, 4)",
  'solution_note': 'The minimum y-value for cargo_bike is precomputed in group_min_y.'},
 {'id': 'scatter05_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which vehicle class shows the weakest (closest to zero) negative correlation between transit_minutes '
              'and on_time_delivery_rate? (A) refrigerated_van (B) ambient_van (C) motorcycle_courier (D) cargo_bike. '
              'Answer with the option letter only.',
  'solution_code': "options = ['refrigerated_van', 'ambient_van', 'motorcycle_courier', 'cargo_bike']\n"
                   "correlations = ds.get('subgroup_pearson_r') or {}\n"
                   'negative = {vehicle: float(correlations[vehicle]) for vehicle in options if vehicle in '
                   'correlations and float(correlations[vehicle]) < 0}\n'
                   "weakest = max(negative, key=negative.get) if negative else ''\n"
                   "answer = {'refrigerated_van': 'A', 'ambient_van': 'B', 'motorcycle_courier': 'C', 'cargo_bike': "
                   "'D'}.get(weakest, 'D')",
  'solution_note': 'Among all subgroups, motorcycle_courier has the Pearson r closest to zero (-0.2303), indicating '
                   'weakest trend.'},
 {'id': 'scatter05_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest on_time_delivery_rate value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'on_time_delivery_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed on_time_delivery_rate values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter05_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest on_time_delivery_rate value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'on_time_delivery_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed on_time_delivery_rate values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter05_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the vehicle class with the highest mean on_time_delivery_rate also have the lowest temperature '
              'excursion risk? (A) Yes (B) No (C) Cannot be determined (D) Risk is uniform across classes. Answer with '
              'the option letter only.',
  'solution_code': "group_field = str((ds.get('raw_field_roles') or {}).get('group_by_field') or 'vehicle_class')\n"
                   'on_time = {}\n'
                   'excursions = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    group = str(r.get(group_field) or '')\n"
                   '    if group:\n'
                   "        on_time.setdefault(group, []).append(float(r.get('on_time_delivery_rate') or 0))\n"
                   "        excursions.setdefault(group, []).append(float(r.get('temperature_excursion_count') or 0))\n"
                   'on_time_means = {group: sum(values) / len(values) for group, values in on_time.items() if values}\n'
                   'excursion_means = {group: sum(values) / len(values) for group, values in excursions.items() if '
                   'values}\n'
                   "leader = max(on_time_means, key=on_time_means.get) if on_time_means else ''\n"
                   "safest = min(excursion_means, key=excursion_means.get) if excursion_means else ''\n"
                   "answer = 'A' if leader and leader == safest else ('B' if leader and safest else 'C')",
  'solution_note': 'Trap: motorcycle_courier has the highest punctuality mean, but ambient_van has lower temperature '
                   "excursions (always <=1 vs up to 3), so it doesn't have the lowest risk."},
 {'id': 'scatter05_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default view, the dense cluster of points with transit_minutes under 45 appears uniformly '
              'reliable. What interaction is necessary to reveal the hidden risk within this cluster? (A) Toggle '
              'legend to hide ambient vehicles (B) Brush the transit_minutes 25-45 range and switch y-axis to '
              'temperature_excursion_count (C) Hover over the largest points to inspect shipment_volume (D) Zoom out '
              'to see global trends. Answer with the option letter only.',
  'solution_code': "rows=[r for r in ds.get('_records',[]) if 25<=float(r.get('transit_minutes') or 0)<=45]\nanswer='B' if any(str(r.get('vehicle_class') or '').startswith('refrigerated') and float(r.get('temperature_excursion_count') or 0)>=3 for r in rows) else 'D'",
  'solution_note': 'Trap: The default punctuality view masks the failure pocket; brushing the 25-45 window and '
                   'switching to excursion count is required to expose the risk, as per the interaction '
                   'justification.'},
 {'id': 'scatter05_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which statement correctly describes the relationship between punctuality and cold-chain safety in the '
              'short-transit region? (A) Higher punctuality always indicates better cold-chain safety. (B) Cold-chain '
              'safety is independent of punctuality in this region. (C) High punctuality can coexist with poor '
              'cold-chain safety for refrigerated vehicles. (D) Only ambient vehicles show high punctuality in this '
              'region. Answer with the option letter only.',
  'solution_code': "rows=[r for r in ds.get('_records',[]) if 25<=float(r.get('transit_minutes') or 0)<=45]\nanswer='C' if any(str(r.get('vehicle_class') or '').startswith('refrigerated') and float(r.get('on_time_delivery_rate') or 0)>=82 and float(r.get('temperature_excursion_count') or 0)>=3 for r in rows) else 'A'",
  'solution_note': 'Trap: The failure pocket demonstrates that refrigerated vehicles in 25-45 min transit have high '
                   'punctuality (82-94%) but high excursions (>=3), showing punctuality does not guarantee safety.'},
 {'id': 'scatter05_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest on_time_delivery_rate value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'on_time_delivery_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed on_time_delivery_rate values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter05_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the aggregate Pearson correlation coefficient between transit_minutes and '
              'on_time_delivery_rate? Answer as a decimal rounded to 4 places (e.g. -0.1234).',
  'solution_code': "r = ds['aggregate_xy_r']\nanswer = round(r, 4)",
  'solution_note': 'The strong negative global correlation (-0.9314) masks the local risk structure, creating a false '
                   'sense of consistent trade-off.'},
 {'id': 'scatter05_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is it true that all vehicle classes exhibit a strong negative correlation between transit time and '
              'punctuality? (A) Yes (B) No (C) Only refrigerated classes do (D) Correlation is positive for all. '
              'Answer with the option letter only.',
  'solution_code': "r_vals = ds['subgroup_pearson_r']\n"
                   '# Check if all are strongly negative (e.g., < -0.5)\n'
                   'all_strong = all(r < -0.5 for r in r_vals.values())\n'
                   'if all_strong:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: While most classes have strong negative correlations, motorcycle_courier (-0.2303) and '
                   'cargo_bike (-0.5337) are weaker, so the claim is false.'},
 {'id': 'scatter05_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'The default view suggests refrigerated vehicles dominate the high-punctuality short-transit region. '
              'After accounting for temperature excursions, which vehicle class is safest for cold-chain shipments in '
              'this region? (A) refrigerated_van (B) refrigerated_truck (C) ambient_van (D) None, all refrigerated '
              'vehicles show elevated risk. Answer with the option letter only.',
  'solution_code': "rows=[r for r in ds.get('_records',[]) if 25<=float(r.get('transit_minutes') or 0)<=45]; risky={r.get('vehicle_class') for r in rows if r.get('vehicle_class') in {'refrigerated_van','refrigerated_truck'} and float(r.get('temperature_excursion_count') or 0)>=3}\nanswer='D' if risky=={'refrigerated_van','refrigerated_truck'} else ('A' if 'refrigerated_van' not in risky else 'B')",
  'solution_note': 'Trap: Although refrigerated vehicles appear dominant and punctual in the short-transit region, '
                   'they all exhibit elevated temperature excursions there, making none truly safe for cold-chain.'}]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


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
        "default_metric": data.get("default_metric", "on_time_delivery_rate"),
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
    xf = str(fr.get("x_field") or "transit_minutes")
    yf = str(fr.get("y_field") or "on_time_delivery_rate")
    gf = str(fr.get("group_by_field") or "vehicle_class")

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(yf) or 0))

    all_y = [float(r.get(yf) or 0) for r in records]
    mean_y = sum(all_y) / len(all_y) if all_y else 0.0
    med_y = float(statistics.median(all_y)) if all_y else 0.0

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_median_y = {g: float(statistics.median(v)) for g, v in group_vals.items()}

    stage_counts: Dict[str, int] = defaultdict(int)
    for r in records:
        sc = str(r.get("stage_code") or "")
        if sc:
            stage_counts[sc] += 1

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

    subgroup_pearson_r: Dict[str, float] = {}
    for g in group_vals:
        xs = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys = [float(r.get(yf) or 0) for r in records if str(r.get(gf)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)

    all_xs = [float(r.get(xf) or 0) for r in records]
    all_ys = [float(r.get(yf) or 0) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": {
            "mean": mean_y,
            "median": med_y,
            "min": min(all_y) if all_y else 0.0,
            "max": max(all_y) if all_y else 0.0,
        },
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_min_y": group_min_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "total_records": len(records),
        "stage_counts": dict(stage_counts),
        "story_metadata": data.get("story_metadata") or {},
        "subgroup_pearson_r": subgroup_pearson_r,
        "aggregate_xy_r": aggregate_xy_r,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: Any, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "math": math, "statistics": statistics}
    try:
        code = (
            "".join(solution_code)
            if isinstance(solution_code, (tuple, list))
            else str(solution_code)
        )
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
    nv = len({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    desc = (
        f"Scatter: {n} route-day batches across {nv} vehicle classes; axes transit_minutes vs "
        f"on-time / risk metrics; symbol size ~ shipment_volume. Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter05_instance",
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

    # 1) Legend：隐藏 1~5 个系列（key 数 = 系列数，不增不减）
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


    # 3) 控件：每维度随机选一值；metric_field 与 active_controls.metric 一致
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

    # --- QA JSONs（A / _show 共享同一组题）---
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg: Dict[str, Any] = dict(load_json(pkg_path) if pkg_path.is_file() else {})
    # chart_type：以实例 data_json 为准（可不依赖 package_re）
    pkg["chart_type"] = data.get("chart_type", pkg.get("chart_type", CHART_TYPE))

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    for qp in bundle["qa_pairs"]:
        ans = str(qp.get("answer", ""))
        if ans.startswith("ERROR:"):
            return False, f"qa eval failed {qp.get('id')}: {ans}"
    if len(bundle["qa_pairs"]) != QA_SAMPLE_SIZE:
        return False, f"qa_pairs expected {QA_SAMPLE_SIZE}, got {len(bundle['qa_pairs'])}"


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
        description="scatter05：inject scatter05_template → outputs/dataset",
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
