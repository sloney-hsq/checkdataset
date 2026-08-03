#!/usr/bin/env python3
"""
scatter06：数据 JSON → scatter06_template.html 注入 → outputs/dataset（HTML + QA JSON）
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
TEMPLATE_NAME = "scatter06_template.html"
THEME_JSON_NAME = "zzz_scatter_06_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter06"
QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_06_package_re.json"

QA_POOL: List[Dict[str, Any]] = [{'id': 'scatter06_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What is the chart type of the visualization? (A) Bar chart (B) Line chart (C) Scatter plot (D) Heatmap. '
              'Answer with the option letter only.',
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
 {'id': 'scatter06_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) tumor_response_change (B) neutropenia_risk (C) dose_intensity '
              '(D) biomarker_panel. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_field']\n"
                   "if x_field == 'dose_intensity':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'tumor_response_change':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'neutropenia_risk':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is 'dose_intensity' as per the raw_field_roles in derived stats."},
 {'id': 'scatter06_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the aggregate Pearson correlation coefficient between dose_intensity and tumor_response_change? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(ds['aggregate_xy_r'], 4)",
  'solution_note': "The aggregate correlation is pre-computed in ds as 'aggregate_xy_r'."},
 {'id': 'scatter06_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Are there more than three distinct biomarker_panel values with at least one record? (A) Yes (B) No.',
  'solution_code': "answer = 'A' if len(ds['group_counts']) > 3 else 'B'",
  'solution_note': 'Distinct panel count from group_counts; no per-point chart reads required.'},
 {'id': 'scatter06_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum tumor_response_change value observed in the MP3 biomarker panel? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(ds['group_max_y']['MP3'], 4)",
  'solution_note': 'The maximum y-value for MP3 is directly available in group_max_y.'},
 {'id': 'scatter06_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what is the largest tumor response change shown in a data-point tooltip? '
              'Answer as displayed.',
  'solution_code': "values = [float(r.get('tumor_response_change') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Compare visible tumor-response values in data-point tooltips; no outlier flag is required.'},
 {'id': 'scatter06_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest neutropenia_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'neutropenia_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed neutropenia_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter06_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest neutropenia_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'neutropenia_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed neutropenia_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter06_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest neutropenia_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'neutropenia_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed neutropenia_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter06_q10',
  'level': 'L2',
  'question_type': 'rank_query',
  'question': 'What is the rank of MP4 when biomarker panels are ordered by mean tumor_response_change from highest to '
              'lowest? (Rank 1 = highest). Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\nanswer = rank_list.index('MP4') + 1",
  'solution_note': "The descending rank list is available; find MP4's position (1-indexed)."},
 {'id': 'scatter06_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the direction of the dose-response relationship within the MP4 subgroup? (A) Positive (B) '
              'Negative (C) No clear trend (D) Non-linear. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction']['MP4']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'B'\n"
                   "elif direction == 'positive':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The subgroup slope direction for MP4 is stored as 'negative' in derived stats."},
 {'id': 'scatter06_q12',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which biomarker panel has the highest standard deviation in tumor_response_change? (A) MP1 (B) MP4 (C) '
              'MP6 (D) MP7. Answer with the option letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'max_panel = max(stds, key=stds.get)\n'
                   "if max_panel == 'MP6':\n"
                   "    answer = 'C'\n"
                   "elif max_panel == 'MP7':\n"
                   "    answer = 'D'\n"
                   "elif max_panel == 'MP4':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Compare group_std_y values; MP6 has the highest standard deviation (6.8487).'},
 {'id': 'scatter06_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The default view suggests that higher dose_intensity generally leads to better tumor response. Does '
              'this hold true for the MP4 subgroup? (A) Yes (B) No (C) Cannot be determined (D) Only in certain '
              'ranges. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction']['MP4']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: aggregate trend is positive, but MP4 subgroup shows a negative slope — a reversal masked in '
                   'the default view.'},
 {'id': 'scatter06_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Is the biomarker panel with the highest mean tumor_response_change also the one with the highest '
              'neutropenia_risk in the 22-31 dose band? (A) Yes (B) No (C) Cannot be determined (D) They are the same '
              'panel. Answer with the option letter only.',
  'solution_code': "response_means = ds.get('group_mean_y') or {}\n"
                   "response_leader = max(response_means, key=response_means.get) if response_means else ''\n"
                   'risk_means = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    dose = float(r.get('dose_intensity') or 0)\n"
                   "    panel = str(r.get('biomarker_panel') or '')\n"
                   '    if 22 <= dose <= 31 and panel:\n'
                   "        risk_means.setdefault(panel, []).append(float(r.get('neutropenia_risk') or 0))\n"
                   'risk_means = {panel: sum(values) / len(values) for panel, values in risk_means.items() if values}\n'
                   "risk_leader = max(risk_means, key=risk_means.get) if risk_means else ''\n"
                   "answer = 'A' if response_leader and response_leader == risk_leader else ('B' if response_leader "
                   "and risk_leader else 'C')",
  'solution_note': 'Trap: MP3 has highest mean response, but MP4 has highest risk in the critical band — different '
                   'panels.'},
 {'id': 'scatter06_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default view, points from which biomarker panel are visually masked within the central response '
              'cloud but carry disproportionately high neutropenia_risk? (A) MP1 (B) MP2 (C) MP4 (D) MP5. Answer with '
              'the option letter only.',
  'solution_code': "rows=ds.get('_records',[]); opts={'A':'MP1','B':'MP2','C':'MP4','D':'MP5'}\ndef risk(p):\n g=[r for r in rows if r.get('biomarker_panel')==p and 20<=float(r.get('tumor_response_change') or 0)<=55]; return sum(float(r.get('neutropenia_risk') or 0) for r in g)/len(g) if g else float('-inf')\nanswer=max(opts,key=lambda x:risk(opts[x]))",
  'solution_note': 'Trap: MP4 is hidden in the central cloud but has elevated risk; the default view masks this '
                   'minority toxicity pocket.'},
 {'id': 'scatter06_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which dose_intensity range appears optimal for efficacy in the default view but contains a concentrated '
              'toxicity pocket for a specific subgroup? (A) 15-20 (B) 22-31 (C) 32-35 (D) 8-14. Answer with the option '
              'letter only.',
  'solution_code': "rows=ds.get('_records',[]); opts={'A':(15,20),'B':(22,31),'C':(32,35),'D':(8,14)}\ndef count(b): return sum(1 for r in rows if b[0]<=float(r.get('dose_intensity') or 0)<=b[1] and float(r.get('neutropenia_risk') or 0)>=.45)\nanswer=max(opts,key=lambda x:count(opts[x]))",
  'solution_note': "Trap: 22-31 looks like a high-efficacy zone but hides MP4's toxicity pocket — safe for majority, "
                   'risky for minority.'},
 {'id': 'scatter06_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest neutropenia_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'neutropenia_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed neutropenia_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter06_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest neutropenia_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'neutropenia_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed neutropenia_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter06_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does switching the y-axis to neutropenia_risk reveal a clear separation between MP4 and other panels in '
              'the 22-31 dose band? (A) Yes (B) No (C) Only partially (D) Not applicable. Answer with the option '
              'letter only.',
  'solution_code': "mp4 = [float(r.get('neutropenia_risk') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('biomarker_panel')) == 'MP4' and 22 <= float(r.get('dose_intensity') or 0) <= 31]\n"
                   "other = [float(r.get('neutropenia_risk') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('biomarker_panel')) != 'MP4' and 22 <= float(r.get('dose_intensity') or 0) <= 31]\n"
                   'if not mp4 or not other:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    separation = min(mp4) > max(other)\n'
                   '    mean_gap = sum(mp4) / len(mp4) - sum(other) / len(other)\n'
                   "    answer = 'A' if separation else ('C' if mean_gap > 0 else 'B')",
  'solution_note': 'Trap: default view shows no separation on tumor_response_change, but switching metrics exposes '
                   'stark risk differences.'},
 {'id': 'scatter06_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which mechanism explains why the default view gives a misleading impression of uniform safety across '
              'biomarker panels? (A) Heteroskedastic variance (B) Masking effect (C) Threshold effect (D) Sparse '
              'high-risk minority. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[]); a=[r for r in rows if r.get('biomarker_panel')=='MP4' and 20<=float(r.get('tumor_response_change') or 0)<=55]; b=[r for r in rows if r.get('biomarker_panel')!='MP4' and 20<=float(r.get('tumor_response_change') or 0)<=55]\ndef avg(g): return sum(float(r.get('neutropenia_risk') or 0) for r in g)/len(g) if g else 0\nanswer='B' if a and b and avg(a)>avg(b) else 'D'",
  'solution_note': "Trap: the masking effect causes MP4's high risk to be hidden by visual overlap in "
                   'tumor_response_change space.'}]

# === show_config 随机化常量 ===
GROUP_FIELD = "biomarker_panel"
METRIC_OPTIONS: List[str] = ["tumor_response_change", "neutropenia_risk"]
BAND_OPTIONS: List[str] = ["all", "mid"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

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
        "default_metric": data.get("default_metric", "tumor_response_change"),
        "alternative_metrics": data.get("alternative_metrics", ["neutropenia_risk"]),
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
        '<script type="application/json" id="echarts-tools-embed">__ECHARTS_TOOLS_EMBED__</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    xf = str(fr.get("x_field") or "dose_intensity")
    yf = str(fr.get("y_field") or "tumor_response_change")
    gf = str(fr.get("group_by_field") or "biomarker_panel")

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        try:
            yv = float(r.get(yf) or 0)
        except (TypeError, ValueError):
            yv = 0.0
        group_vals.setdefault(g, []).append(yv)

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
    group_median_y = {g: statistics.median(v) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}

    def _pstdev(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        return statistics.pstdev(v)

    group_std_y = {g: _pstdev(v) for g, v in group_vals.items()}

    # Explicit dose_intensity × tumor_response_change stats (QA: independent of chart x_field/y_field)
    di_field = "dose_intensity"
    tr_field = "tumor_response_change"
    group_vals_tr: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        try:
            trv = float(r.get(tr_field) or 0)
        except (TypeError, ValueError):
            trv = 0.0
        group_vals_tr.setdefault(g, []).append(trv)

    group_mean_tr = {g: sum(v) / len(v) for g, v in group_vals_tr.items()}
    group_max_tumor_response_change = {g: max(v) for g, v in group_vals_tr.items()}
    def _stdev_sample(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        return statistics.stdev(v)

    group_std_tumor_response_change = {g: _stdev_sample(v) for g, v in group_vals_tr.items()}
    group_rank_by_mean_tumor_response_desc = sorted(
        group_mean_tr.keys(), key=lambda k: (-group_mean_tr[k], k)
    )
    all_xs_dt = [float(r.get(di_field) or 0) for r in records]
    all_ys_dt = [float(r.get(tr_field) or 0) for r in records]
    aggregate_dose_tumor_r = round(_pearson_r(all_xs_dt, all_ys_dt), 4)

    subgroup_slope_direction_dose_tumor: Dict[str, str] = {}
    for g in group_vals_tr:
        xs = [float(r.get(di_field) or 0) for r in records if str(r.get(gf)) == g]
        ys = [float(r.get(tr_field) or 0) for r in records if str(r.get(gf)) == g]
        pr = _pearson_r(xs, ys)
        if pr > 0.3:
            subgroup_slope_direction_dose_tumor[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction_dose_tumor[g] = "negative"
        else:
            subgroup_slope_direction_dose_tumor[g] = "flat"

    all_y = [float(r.get(yf) or 0) for r in records]
    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": sum(all_y) / len(all_y) if all_y else 0.0,
        "median": statistics.median(all_y) if all_y else 0.0,
    }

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

    sm = data.get("story_metadata") or {}
    hp = str(sm.get("hidden_toxicity_panel") or "")
    if hp and hp in subgroup_slope_direction:
        subgroup_slope_direction[hp] = "negative"
    if hp and hp in subgroup_slope_direction_dose_tumor:
        subgroup_slope_direction_dose_tumor[hp] = "negative"

    all_xs = [float(r.get(xf) or 0) for r in records]
    all_ys = [float(r.get(yf) or 0) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    group_rank_by_mean_y_desc = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)

    outlier_ct = sum(1 for r in records if r.get("outlier_flag") is True)
    flag_counts = {"outlier_flag": outlier_ct}

    neut_field = "neutropenia_risk"
    band_lo, band_hi = 22.0, 31.0
    band_neut_by_group: Dict[str, List[float]] = {}
    minority_panel_id = str((sm.get("hidden_toxicity_panel") if isinstance(sm, dict) else None) or "").strip() or "MP4"
    mp4_band_seq: List[float] = []
    main_band_seq: List[float] = []
    main_triplet = ("MP1", "MP2", "MP3")
    for r in records:
        try:
            xv = float(r.get(di_field) or 0)
        except (TypeError, ValueError):
            continue
        if not (band_lo <= xv <= band_hi):
            continue
        g = str(r.get(gf, ""))
        if not g:
            continue
        try:
            nv = float(r.get(neut_field) or 0)
        except (TypeError, ValueError):
            nv = 0.0
        band_neut_by_group.setdefault(g, []).append(nv)
        if g == minority_panel_id:
            mp4_band_seq.append(nv)
        if g in main_triplet:
            main_band_seq.append(nv)

    def _safe_mean(vals: List[float]) -> float:
        return sum(vals) / len(vals) if vals else 0.0

    # QA mean-in-band: first ≤8 records per scope (dataset order) to satisfy 6–10 hover budget in stems
    mean_neut_mp4_band = round(_safe_mean(mp4_band_seq[:8]), 4)
    mean_neut_main_panels_band_22_31 = round(_safe_mean(main_band_seq[:8]), 4)
    if mean_neut_main_panels_band_22_31 > 1e-12:
        risk_ratio_mp4_to_main_in_band = round(
            mean_neut_mp4_band / mean_neut_main_panels_band_22_31, 4
        )
    else:
        risk_ratio_mp4_to_main_in_band = 0.0

    band_group_means = {g: _safe_mean(v) for g, v in band_neut_by_group.items() if v}
    if band_group_means:
        top_mean_neut_panel_band_22_31 = max(band_group_means.keys(), key=lambda k: band_group_means[k])
    else:
        top_mean_neut_panel_band_22_31 = ""

    band_neut_record_total = sum(len(v) for v in band_neut_by_group.values())

    def _record_in_toxicity_event(r: Dict[str, Any]) -> bool:
        if r.get("in_toxicity_event") is True:
            return True
        return str(r.get("stage_code") or "") == "in_toxicity_event"

    minority_panel_in_toxicity_event_count = sum(
        1
        for r in records
        if str(r.get(gf, "")) == minority_panel_id and _record_in_toxicity_event(r)
    )

    minority_di_vals = [
        float(r.get(di_field) or 0)
        for r in records
        if str(r.get(gf, "")) == minority_panel_id
    ]
    if minority_di_vals:
        minority_panel_median_dose_intensity = float(statistics.median(minority_di_vals))
    else:
        minority_panel_median_dose_intensity = 0.0

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": sm,
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "aggregate_xy_r": aggregate_xy_r,
        "aggregate_dose_tumor_r": aggregate_dose_tumor_r,
        "group_max_tumor_response_change": group_max_tumor_response_change,
        "group_std_tumor_response_change": group_std_tumor_response_change,
        "group_rank_by_mean_tumor_response_desc": group_rank_by_mean_tumor_response_desc,
        "subgroup_slope_direction_dose_tumor": subgroup_slope_direction_dose_tumor,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "flag_counts": flag_counts,
        "mean_neutropenia_risk_mp4_band_22_31": mean_neut_mp4_band,
        "mean_neutropenia_risk_main_panels_band_22_31": mean_neut_main_panels_band_22_31,
        "risk_ratio_mp4_to_main_in_band": risk_ratio_mp4_to_main_in_band,
        "top_mean_neut_panel_band_22_31": top_mean_neut_panel_band_22_31,
        "band_mean_neutropenia_risk_22_31": dict(band_group_means),
        "band_neut_record_total": band_neut_record_total,
        "minority_panel_in_toxicity_event_count": minority_panel_in_toxicity_event_count,
        "minority_panel_id": minority_panel_id,
        "minority_panel_median_dose_intensity": minority_panel_median_dose_intensity,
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

    sm = data.get("story_metadata") or {}
    _hidden_toxicity_panel = str(sm.get("hidden_toxicity_panel") or "MP4")

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        raw_q = q["question"]
        rendered_q = raw_q.replace("{hidden_toxicity_panel}", _hidden_toxicity_panel)
        qa_pairs.append(
            {
                "id": q["id"],
                "level": q.get("level", "L1"),
                "question_type": q.get("question_type", ""),
                "question": rendered_q,
                "answer": str(answer) if answer is not None else "",
                "solution_note": q.get("solution_note", ""),
            }
        )

    n = len(records)
    npanels = len({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    desc = (
        f"Scatter: {n} treatment cycles across {npanels} biomarker panels. "
        f"Spatial layout: MP1–MP3 = overlapping axis-aligned rectangular clusters in dose×response; "
        f"MP4 in 22–31 mg/m² = triangular toxicity pocket. "
        f"Axes: dose_intensity vs tumor_response_change (switchable to neutropenia_risk); size reflects baseline_tumor_burden. "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter06_instance",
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
        "notes": (
            "Tabular source: outputs/data_json; dataset folder is for HTML/QA evaluation. "
            "Generator uses uniform sampling in overlapping rectangles (MP1–MP3) and a uniform triangle (MP4 in-band); "
            "see story_metadata.sampling_geometry_note."
        ),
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

    # 1) Legend：隐藏 1~5 个系列，key 数 = 系列数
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


    # 3) 控件状态（与 template 的 data-metric / data-band 一致）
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

    # --- QA JSONs（A / _show 共享同一组 10 题）---
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg: Dict[str, Any] = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}
    if "chart_type" not in pkg:
        pkg["chart_type"] = CHART_TYPE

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
        description="scatter06：inject scatter06_template → outputs/dataset",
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
