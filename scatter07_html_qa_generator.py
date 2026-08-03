#!/usr/bin/env python3
"""
scatter_07：数据 JSON → scatter07_template.html 注入 → outputs/dataset（HTML + QA JSON）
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
TEMPLATE_NAME = "scatter07_template.html"
THEME_JSON_NAME = "zzz_scatter_07_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter_07"

# === show_config 随机化常量 ===
GROUP_FIELD = "resin_grade"
METRIC_OPTIONS: List[str] = ["output_kg_per_hour", "dimensional_deviation_rate", "output_vs_grade_median"]
BAND_OPTIONS: List[str] = ["all", "transition"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_07_package_re.json"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, str]] = [{'id': 'scatter_07_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed in the visualization? (A) Bar chart (B) Line chart (C) Scatter plot (D) '
              'Histogram Answer with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'scatter' in the package specification."},
 {'id': 'scatter_07_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the scatter plot? (A) output_kg_per_hour (B) resin_grade (C) '
              'nozzle_pressure (D) dimensional_deviation_rate Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_field']\n"
                   "if x_field == 'nozzle_pressure':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'output_kg_per_hour':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'resin_grade':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'nozzle_pressure' in the raw_field_roles from derived stats."},
 {'id': 'scatter_07_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What nozzle_pressure is shown in the tooltip for record RUN-00001? Answer in bar rounded to 3 decimal '
              'places.',
  'solution_code': "hit = next((r for r in ds.get('_records', []) if str(r.get('record_id') or '') == 'RUN-00001'), "
                   'None)\n'
                   "answer = round(float(hit.get('nozzle_pressure') or 0), 3) if hit else 0.0",
  'solution_note': 'RUN-00001 and nozzle_pressure are both displayed in the point tooltip; this is a one-tooltip '
                   'lookup.'},
 {'id': 'scatter_07_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'What is the mean output_kg_per_hour for records RUN-00001 through RUN-00005? Answer rounded to 3 '
              'decimal places.',
  'solution_code': "ids = {f'RUN-{i:05d}' for i in range(1, 6)}\n"
                   "vals = [float(r.get('output_kg_per_hour') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('record_id')) in ids]\n"
                   'answer = round(sum(vals) / len(vals), 3) if vals else 0.0',
  'solution_note': 'Mean of exactly five tooltip-visible RUN IDs; Output is displayed to three decimal places.'},
 {'id': 'scatter_07_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum value of output_kg_per_hour observed in the dataset? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "max_output = ds['y_global']['max']\nanswer = round(max_output, 4)",
  'solution_note': 'The global maximum of output_kg_per_hour is precomputed in y_global statistics.'},
 {'id': 'scatter_07_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'How many distinct resin grades are present in the dataset? Answer as an integer.',
  'solution_code': "grade_count = len(ds['group_counts'])\nanswer = grade_count",
  'solution_note': 'The number of resin grades equals the number of keys in group_counts, which is 6.'},
 {'id': 'scatter_07_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Among polyamide_66 records with nozzle_pressure above 29, sort by record_id and use the first 8 records '
              'only. What is their mean output_kg_per_hour?',
  'solution_code': "records = [r for r in ds.get('_records', []) if str(r.get('resin_grade') or '') == 'polyamide_66' "
                   "and float(r.get('nozzle_pressure') or 0) > 29]\n"
                   "records.sort(key=lambda r: str(r.get('record_id') or ''))\n"
                   'records = records[:8]\n'
                   "answer = round(sum(float(r.get('output_kg_per_hour') or 0) for r in records) / len(records), 4) if "
                   'records else 0.0',
  'solution_note': 'The visible named grade/pressure filter is explicitly restricted to eight records.'},
 {'id': 'scatter_07_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum dimensional_deviation_rate observed across all records? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "rates = [float(r.get('dimensional_deviation_rate') or 0) for r in ds['_records']]\n"
                   'answer = round(min(rates), 4)',
  'solution_note': 'Minimum dimensional_deviation_rate is computed from all tabular records.'},
 {'id': 'scatter_07_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'For abs_blend and hdpe_recycled separately, sort records by record_id and take the first 4 of each. '
              'What is the mean output_kg_per_hour difference (abs_blend minus hdpe_recycled)?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "a = sorted([r for r in records if str(r.get('resin_grade') or '') == 'abs_blend'], key=lambda r: "
                   "str(r.get('record_id') or ''))[:4]\n"
                   "b = sorted([r for r in records if str(r.get('resin_grade') or '') == 'hdpe_recycled'], key=lambda "
                   "r: str(r.get('record_id') or ''))[:4]\n"
                   "ma = sum(float(r.get('output_kg_per_hour') or 0) for r in a) / len(a) if a else 0.0\n"
                   "mb = sum(float(r.get('output_kg_per_hour') or 0) for r in b) / len(b) if b else 0.0\n"
                   'answer = round(ma - mb, 4)',
  'solution_note': 'Four records per named grade keep the total tooltip budget at eight.'},
 {'id': 'scatter_07_q10',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient between nozzle_pressure and output_kg_per_hour for the entire '
             'dataset? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the option '
             'letter only.',
 'solution_code': "r = ds['aggregate_xy_r']\n"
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
 {'id': 'scatter_07_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which resin grade shows the highest variance in output_kg_per_hour according to the standard deviation? '
              '(A) polyamide_66 (B) abs_blend (C) polycarbonate_clear (D) pet_g Answer with the option letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'max_std_grade = max(stds, key=stds.get)\n'
                   "if max_std_grade == 'polyamide_66':\n"
                   "    answer = 'A'\n"
                   "elif max_std_grade == 'abs_blend':\n"
                   "    answer = 'B'\n"
                   "elif max_std_grade == 'polycarbonate_clear':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare precomputed group standard deviations to identify the grade with highest output variance.'},
 {'id': 'scatter_07_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the transition_zone regime, which resin grade has the highest count of records? (A) polyamide_66 (B) '
              'polypropylene_std (C) abs_blend (D) Cannot be determined from provided statistics Answer with the '
              'option letter only.',
  'solution_code': "options = ['polyamide_66', 'polypropylene_std', 'abs_blend']\n"
                   'counts = {grade: 0 for grade in options}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('regime_label')) == 'transition_zone':\n"
                   "        grade = str(r.get('resin_grade') or '')\n"
                   '        if grade in counts:\n'
                   '            counts[grade] += 1\n'
                   'if not any(counts.values()):\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    maximum = max(counts.values())\n'
                   '    leaders = [grade for grade, count in counts.items() if count == maximum]\n'
                   "    answer = {'polyamide_66': 'A', 'polypropylene_std': 'B', 'abs_blend': 'C'}[leaders[0]] if "
                   "len(leaders) == 1 else 'D' ",
  'solution_note': 'The derived stats do not provide per-resin counts within each regime, so this cannot be '
                   'determined.'},
 {'id': 'scatter_07_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The default view suggests that higher pressure always leads to more reliable operation. Is this claim '
              'true when considering dimensional deviation rates beyond the pressure threshold? (A) Yes (B) No (C) '
              'Cannot be determined (D) Only for some resin grades Answer with the option letter only.',
  'solution_code': "high = [r for r in ds.get('_records', []) if float(r.get('nozzle_pressure') or 0) > 29]\n"
                   "low = [r for r in ds.get('_records', []) if float(r.get('nozzle_pressure') or 0) <= 29]\n"
                   "high_defect = sum(float(r.get('dimensional_deviation_rate') or 0) for r in high) / len(high) if "
                   'high else 0.0\n'
                   "low_defect = sum(float(r.get('dimensional_deviation_rate') or 0) for r in low) / len(low) if low "
                   'else 0.0\n'
                   "answer = 'B' if high and low and high_defect > low_defect else ('A' if high and low else 'C')",
  'solution_note': 'Trap: The aggregate positive trend masks that high pressure causes high defect rates for unstable '
                   'resins like polyamide_66, making operations unreliable.'},
 {'id': 'scatter_07_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the resin grade with the highest mean output_kg_per_hour also have the lowest dimensional '
              'deviation rate? (A) Yes (B) No (C) Cannot be determined (D) Only before the pressure threshold Answer '
              'with the option letter only.',
  'solution_code': "output_means = ds.get('group_mean_y') or {}\n"
                   "output_leader = max(output_means, key=output_means.get) if output_means else ''\n"
                   'defects = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    grade = str(r.get('resin_grade') or '')\n"
                   '    if grade:\n'
                   "        defects.setdefault(grade, []).append(float(r.get('dimensional_deviation_rate') or 0))\n"
                   'defect_means = {grade: sum(values) / len(values) for grade, values in defects.items() if values}\n'
                   "safest = min(defect_means, key=defect_means.get) if defect_means else ''\n"
                   "answer = 'A' if output_leader and output_leader == safest else ('B' if output_leader and safest "
                   "else 'C')",
  'solution_note': "Trap: abs_blend has highest mean output but is labeled 'high_risk_grade', while polypropylene_std "
                   "is 'hidden_reliable_grade' with lower output but better stability."},
 {'id': 'scatter_07_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Why might an operator be misled by the default scatter plot into thinking high-pressure operation is '
              'optimal? (A) Because all resin grades show consistent improvement (B) Because the upper-right region '
              'contains both best and worst performers, masking instability (C) Because defect rates decrease with '
              'pressure (D) Because only stable resins appear at high pressure Answer with the option letter only.',
  'solution_code': "rows=[r for r in ds.get('_records',[]) if float(r.get('nozzle_pressure') or 0)>=30]; out=[float(r.get('output_kg_per_hour') or 0) for r in rows]; defect=[float(r.get('dimensional_deviation_rate') or 0) for r in rows]\nanswer='B' if out and max(out)>min(out) and max(defect)>min(defect) else 'A'",
  'solution_note': 'Trap: The masking effect occurs because high average output in the upper-right hides extreme '
                   'variance and high defect rates for unstable resins.'},
 {'id': 'scatter_07_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "Which resin grade is described as the 'hidden reliable grade' despite not leading in output? (A) "
              'polyamide_66 (B) abs_blend (C) polypropylene_std (D) hdpe_recycled Answer with the option letter only.',
  'solution_code': "options = ['polyamide_66', 'abs_blend', 'polypropylene_std', 'hdpe_recycled']\n"
                   'means = {}\n'
                   'for grade in options:\n'
                   "    values = [float(r.get('dimensional_deviation_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('resin_grade')) == grade]\n"
                   '    if values:\n'
                   '        means[grade] = sum(values) / len(values)\n'
                   "best = min(means, key=means.get) if means else ''\n"
                   "answer = {'polyamide_66': 'A', 'abs_blend': 'B', 'polypropylene_std': 'C', 'hdpe_recycled': "
                   "'D'}.get(best, 'D')",
  'solution_note': 'Trap: The default view highlights polyamide_66 as the leader, but polypropylene_std is the hidden '
                   'reliable performer with consistent low defects.'},
 {'id': 'scatter_07_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Take the first 4 polyamide_66 records with nozzle_pressure above 29 and first 4 polypropylene_std '
              'records after sorting each subset by record_id. What is the ratio of their mean '
              'dimensional_deviation_rate (polyamide_66 divided by polypropylene_std)?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "a = sorted([r for r in records if str(r.get('resin_grade') or '') == 'polyamide_66' and "
                   "float(r.get('nozzle_pressure') or 0) > 29], key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "b = sorted([r for r in records if str(r.get('resin_grade') or '') == 'polypropylene_std'], "
                   "key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "ma = sum(float(r.get('dimensional_deviation_rate') or 0) for r in a) / len(a) if a else 0.0\n"
                   "mb = sum(float(r.get('dimensional_deviation_rate') or 0) for r in b) / len(b) if b else 0.0\n"
                   'answer = round(ma / mb, 4) if mb else 0.0',
  'solution_note': 'Four records per specified subset keep the total tooltip budget at eight.'},
 {'id': 'scatter_07_q18',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'How many records fall into the unstable_high_pressure regime? Answer as an integer.',
  'solution_code': "count = ds['stage_counts']['unstable_high_pressure']\nanswer = count",
  'solution_note': 'The count is directly available in stage_counts; this reveals the scale of the high-risk zone '
                   'masked in the default view.'},
 {'id': 'scatter_07_q19',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'If an operator switches the y-axis metric to dimensional_deviation_rate, which resin grade becomes the '
              'most desirable based on lowest defect rate? (A) polyamide_66 (B) abs_blend (C) polypropylene_std (D) '
              'pet_g Answer with the option letter only.',
  'solution_code': "options = ['polyamide_66', 'abs_blend', 'polypropylene_std', 'pet_g']\n"
                   'means = {}\n'
                   'for grade in options:\n'
                   "    values = [float(r.get('dimensional_deviation_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('resin_grade')) == grade]\n"
                   '    if values:\n'
                   '        means[grade] = sum(values) / len(values)\n'
                   "best = min(means, key=means.get) if means else ''\n"
                   "answer = {'polyamide_66': 'A', 'abs_blend': 'B', 'polypropylene_std': 'C', 'pet_g': 'D'}.get(best, "
                   "'D')",
  'solution_note': 'Trap: The ranking reverses when switching to defect rate—polypropylene_std emerges as best despite '
                   'mid-tier output in default view.'},
 {'id': 'scatter_07_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest output_kg_per_hour value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'output_kg_per_hour'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed output_kg_per_hour values; no metadata, '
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
        "default_metric": data.get("default_metric", "output_kg_per_hour"),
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


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr_src = data.get("field_roles")
    fr = dict(fr_src) if isinstance(fr_src, dict) else {}
    xf = str(fr.get("x_field") or "nozzle_pressure")
    yf = str(fr.get("y_field") or "output_kg_per_hour")
    gf = str(fr.get("group_by_field") or "resin_grade")
    fr["x_field"] = xf
    fr["y_field"] = yf
    fr["group_by_field"] = gf

    meta_src = data.get("story_metadata")
    story_metadata: Dict[str, Any] = dict(meta_src) if isinstance(meta_src, dict) else {}
    for sk in (
        "pressure_threshold_bar",
        "mean_defect_polyamide_high_p",
        "mean_defect_polypropylene_all_p",
        "hidden_reliable_grade",
    ):
        story_metadata.setdefault(sk, None)

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(yf) or 0))

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_std_y = {g: (statistics.pstdev(v) if len(v) > 1 else 0.0) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_median_y = {g: float(statistics.median(v)) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}

    all_y = [float(r.get(yf) or 0) for r in records]
    all_x = [float(r.get(xf) or 0) for r in records]

    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": sum(all_y) / len(all_y) if all_y else 0.0,
        "median": float(statistics.median(all_y)) if all_y else 0.0,
    }

    ranked = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)

    stage_counts: Dict[str, int] = {}
    for r in records:
        lab = str(r.get("regime_label") or "unknown")
        stage_counts[lab] = stage_counts.get(lab, 0) + 1

    aggregate_xy_r = round(_pearson_r(all_x, all_y), 4)
    all_nozzle = [float(r.get("nozzle_pressure") or 0) for r in records]
    all_output_kg = [float(r.get("output_kg_per_hour") or 0) for r in records]
    pearson_nozzle_vs_output_kg = round(_pearson_r(all_nozzle, all_output_kg), 4)

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_std_y": group_std_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": story_metadata,
        "stage_counts": stage_counts,
        "aggregate_xy_r": aggregate_xy_r,
        "pearson_nozzle_vs_output_kg": pearson_nozzle_vs_output_kg,
        "group_rank_by_mean_y_desc": ranked,
        "applied_mechanisms": list(data.get("applied_mechanisms") or []),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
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
        if isinstance(answer, str) and answer.startswith("ERROR"):
            raise RuntimeError(f"QA eval failed {q.get('id')}: {answer}")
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

    if len(qa_pairs) != n_sample:
        raise RuntimeError(f"expected {n_sample} qa_pairs, got {len(qa_pairs)}")

    n = len(records)
    ng = len({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    desc = (
        f"Scatter: {n} extrusion runs across {ng} resin grades. "
        f"Axes: nozzle_pressure vs output_kg_per_hour (switchable to deviation metrics); die width encodes symbol size. "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter_07_instance",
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


    # 3) 控件：每维随机一项；metric_field 与 active_controls.metric 一致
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

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg: Dict[str, Any] = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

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
    try:
        bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    except RuntimeError as e:
        return False, str(e)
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

    return True, f"{stem} (4 files, qa_pairs={len(bundle['qa_pairs'])})"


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
        description="scatter_07：inject scatter07_template → outputs/dataset",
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
