#!/usr/bin/env python3
"""
scatter_02：数据 JSON → scatter02_template.html 注入 → outputs/dataset（HTML + QA JSON）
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
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "scatter02_template.html"
THEME_JSON_NAME = "zzz_scatter_02_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter_02"

# === show_config 随机化常量 ===
GROUP_FIELD = "renovation_cohort"
METRIC_OPTIONS: List[str] = ["annual_energy_use_per_sq_m", "cooling_system_load", "energy_vs_cohort_median"]
BAND_OPTIONS: List[str] = ["all", "mid"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_02_package_re.json"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'scatter_02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Histogram. Answer '
              'with the option letter only.',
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
 {'id': 'scatter_02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the color of the points? (A) facade_type (B) renovation_cohort (C) '
              'stage_label (D) unit_count. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\n"
                   "if group_field == 'renovation_cohort':\n"
                   "    answer = 'B'\n"
                   "elif group_field == 'facade_type':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_label':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'unit_count':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "The 'renovation_cohort' field is used for grouping and thus color encoding, as per "
                   'raw_field_roles.'},
 {'id': 'scatter_02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Among heritage_preserved buildings, sort records by record_id and use the first 8 records only. What is '
              'their mean annual_energy_use_per_sq_m?',
  'solution_code': "records = sorted([r for r in ds.get('_records', []) if str(r.get('renovation_cohort') or '') == "
                   "'heritage_preserved'], key=lambda r: str(r.get('record_id') or ''))[:8]\n"
                   "answer = round(sum(float(r.get('annual_energy_use_per_sq_m') or 0) for r in records) / "
                   'len(records), 4) if records else 0.0',
  'solution_note': 'The named cohort and explicit first-eight slice are tooltip-bounded.'},
 {'id': 'scatter_02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum annual energy use per square meter observed in the post_retrofit cohort? Answer as '
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_energy = ds['group_max_y']['post_retrofit']\nanswer = round(max_energy, 4)",
  'solution_note': 'The maximum y-value for the post_retrofit group is precomputed in group_max_y.'},
 {'id': 'scatter_02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the ten tooltip points labelled PRE-001, PRE-002, MID-001, MID-002, POST-001, POST-002, HER-001, '
              'HER-002, NEW-001, and TRA-001, what proportion belong to the pre_retrofit cohort?',
  'solution_code': "ids = {'PRE-001', 'PRE-002', 'MID-001', 'MID-002', 'POST-001', 'POST-002', 'HER-001', 'HER-002', "
                   "'NEW-001', 'TRA-001'}\n"
                   "subset = [r for r in ds.get('_records', []) if str(r.get('record_id') or '') in ids]\n"
                   "answer = round(sum(1 for r in subset if str(r.get('renovation_cohort') or '') == 'pre_retrofit') / "
                   'len(subset), 4) if subset else 0.0',
  'solution_note': 'All ten record IDs and cohorts are visible in tooltips; the sample size is exactly ten.'},
 {'id': 'scatter_02_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'For the nine visible mid_cycle points labelled MID-001 through MID-009, what is the median '
              'monthly_rent_per_unit? Answer rounded to 2 decimal places.',
  'solution_code': "ids = {f'MID-{i:03d}' for i in range(1, 10)}\n"
                   "vals = sorted(float(r.get('monthly_rent_per_unit') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('record_id') or '') in ids)\n"
                   'answer = round(vals[len(vals) // 2], 2) if vals else 0.0',
  'solution_note': 'Nine explicitly labelled tooltip points give an odd-sized median with no hidden sort or '
                   'full-cohort scan.'},
 {'id': 'scatter_02_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'How many buildings fall within the middle rent band (1500 ≤ monthly_rent_per_unit ≤ 2800)? Answer as an '
              'integer.',
  'solution_code': "count = ds['x_band_mid_count']\nanswer = int(count)",
  'solution_note': 'The count of buildings in the middle rent band is precomputed as x_band_mid_count.'},
 {'id': 'scatter_02_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'Among the ten visible points labelled PRE-001, PRE-002, MID-001, MID-002, POST-001, POST-002, HER-001, '
              'HER-002, NEW-001, and TRA-001, how many have monthly_rent_per_unit from 2400 to 2600 inclusive? Answer '
              'as an integer.',
  'solution_code': "ids = {'PRE-001', 'PRE-002', 'MID-001', 'MID-002', 'POST-001', 'POST-002', 'HER-001', 'HER-002', "
                   "'NEW-001', 'TRA-001'}\n"
                   "answer = sum(1 for r in ds.get('_records', []) if str(r.get('record_id') or '') in ids and 2400 <= "
                   "float(r.get('monthly_rent_per_unit') or 0) <= 2600)",
  'solution_note': 'This replaces the hidden boundary_case_flag with a displayed rent condition on ten explicitly '
                   'labelled points.'},
 {'id': 'scatter_02_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'For heritage_preserved and post_retrofit separately, sort records by record_id and take the first 4 of '
              'each. What is the mean annual_energy_use_per_sq_m difference (heritage_preserved minus post_retrofit)?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "a = sorted([r for r in records if str(r.get('renovation_cohort') or '') == 'heritage_preserved'], "
                   "key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "b = sorted([r for r in records if str(r.get('renovation_cohort') or '') == 'post_retrofit'], "
                   "key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "ma = sum(float(r.get('annual_energy_use_per_sq_m') or 0) for r in a) / len(a) if a else 0.0\n"
                   "mb = sum(float(r.get('annual_energy_use_per_sq_m') or 0) for r in b) / len(b) if b else 0.0\n"
                   'answer = round(ma - mb, 4)',
  'solution_note': 'Four records per named cohort keep the total tooltip budget at eight.'},
 {'id': 'scatter_02_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For the five visible pre_retrofit points labelled PRE-001 through PRE-005, what is the Pearson '
              'correlation between monthly_rent_per_unit and annual_energy_use_per_sq_m? Answer rounded to 4 decimal '
              'places.',
  'solution_code': "ids = {f'PRE-{i:03d}' for i in range(1, 6)}\n"
                   "subset = [r for r in ds.get('_records', []) if str(r.get('record_id') or '') in ids]\n"
                   "xs = [float(r.get('monthly_rent_per_unit') or 0) for r in subset]\n"
                   "ys = [float(r.get('annual_energy_use_per_sq_m') or 0) for r in subset]\n"
                   'n = len(xs)\n'
                   'mx = sum(xs) / n if n else 0.0\n'
                   'my = sum(ys) / n if n else 0.0\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'dx = sum((x - mx) ** 2 for x in xs) ** 0.5\n'
                   'dy = sum((y - my) ** 2 for y in ys) ** 0.5\n'
                   'answer = round(num / (dx * dy), 4) if dx and dy else 0.0',
  'solution_note': 'Five labelled points provide five rent and five energy values: exactly ten tooltip numbers.'},
 {'id': 'scatter_02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which cohort shows the highest variance in annual energy use per square meter? (A) pre_retrofit (B) '
              'heritage_preserved (C) transitional (D) mid_cycle. Answer with the option letter only.',
  'solution_code': "std_map = ds['group_std_y']\n"
                   'cohort_with_max_std = max(std_map, key=std_map.get)\n'
                   "if cohort_with_max_std == 'heritage_preserved':\n"
                   "    answer = 'B'\n"
                   "elif cohort_with_max_std == 'transitional':\n"
                   "    answer = 'C'\n"
                   "elif cohort_with_max_std == 'pre_retrofit':\n"
                   "    answer = 'A'\n"
                   "elif cohort_with_max_std == 'mid_cycle':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Variance is proportional to standard deviation; heritage_preserved has the highest std_y among '
                   'cohorts.'},
 {'id': 'scatter_02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which cohort has the lowest mean monthly rent per unit? (A) heritage_preserved (B) transitional (C) '
              'pre_retrofit (D) mid_cycle. Answer with the option letter only.',
  'solution_code': "mean_x = ds['group_mean_x']\n"
                   'cohort_with_min_rent = min(mean_x, key=mean_x.get)\n'
                   "if cohort_with_min_rent == 'heritage_preserved':\n"
                   "    answer = 'A'\n"
                   "elif cohort_with_min_rent == 'transitional':\n"
                   "    answer = 'B'\n"
                   "elif cohort_with_min_rent == 'pre_retrofit':\n"
                   "    answer = 'C'\n"
                   "elif cohort_with_min_rent == 'mid_cycle':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Compare precomputed group_mean_x values to find the cohort with the lowest average rent.'},
 {'id': 'scatter_02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The aggregate view suggests higher rent correlates with lower energy use. Is this also true within the '
              'mid_cycle cohort? (A) Yes (B) No (C) Cannot be determined (D) Only for rents above 2500. Answer with '
              'the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('renovation_cohort')) == 'mid_cycle']\n"
                   'def corr(subset):\n'
                   "    xs = [float(r.get('monthly_rent_per_unit') or 0) for r in subset]\n"
                   "    ys = [float(r.get('annual_energy_use_per_sq_m') or 0) for r in subset]\n"
                   '    n = len(xs)\n'
                   '    mx = sum(xs) / n if n else 0.0\n'
                   '    my = sum(ys) / n if n else 0.0\n'
                   '    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   '    den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\n'
                   '    return num / den if den else None\n'
                   'all_corr = corr(rows)\n'
                   "high_corr = corr([r for r in rows if float(r.get('monthly_rent_per_unit') or 0) > 2500])\n"
                   "answer = 'A' if all_corr is not None and all_corr < 0 else ('D' if high_corr is not None and "
                   "high_corr < 0 else ('B' if all_corr is not None else 'C'))",
  'solution_note': 'Trap: The aggregate slope is negative, but mid_cycle has a positive within-cohort slope — a '
                   'reversal due to masking effect.'},
 {'id': 'scatter_02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the pre_retrofit cohort follow the same rent-energy trend as the citywide aggregate? (A) Yes (B) '
              'No (C) Only partially (D) Trend is flat. Answer with the option letter only.',
  'solution_code': "agg_r = ds['aggregate_xy_r']\n"
                   "pre_r = ds['subgroup_pearson_r']['pre_retrofit']\n"
                   '# Aggregate is negative, pre_retrofit is positive → opposite trends\n'
                   'if (agg_r < 0 and pre_r > 0) or (agg_r > 0 and pre_r < 0):\n'
                   "    answer = 'B'\n"
                   'elif abs(agg_r) < 0.01 or abs(pre_r) < 0.01:\n'
                   "    answer = 'D'\n"
                   'elif (agg_r >= 0 and pre_r >= 0) or (agg_r <= 0 and pre_r <= 0):\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: Citywide trend is negative, but pre_retrofit shows a strong positive correlation — classic '
                   "Simpson's paradox."},
 {'id': 'scatter_02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest annual_energy_use_per_sq_m value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'annual_energy_use_per_sq_m'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed annual_energy_use_per_sq_m values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter_02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'If you only consider buildings with monthly rent above 2400, which cohort dominates this high-rent '
              'segment? (A) new_construction (B) mid_cycle (C) post_retrofit (D) pre_retrofit. Answer with the option '
              'letter only.',
  'solution_code': "high_rent_records = [r for r in ds.get('_records', []) if r['monthly_rent_per_unit'] > 2400]\n"
                   'if not high_rent_records:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    cohort_counts = {}\n'
                   '    for r in high_rent_records:\n'
                   "        c = r['renovation_cohort']\n"
                   '        cohort_counts[c] = cohort_counts.get(c, 0) + 1\n'
                   '    dominant = max(cohort_counts, key=cohort_counts.get)\n'
                   "    if dominant == 'post_retrofit':\n"
                   "        answer = 'C'\n"
                   "    elif dominant == 'new_construction':\n"
                   "        answer = 'A'\n"
                   "    elif dominant == 'mid_cycle':\n"
                   "        answer = 'B'\n"
                   "    elif dominant == 'pre_retrofit':\n"
                   "        answer = 'D'\n"
                   '    else:\n'
                   "        answer = 'C'",
  'solution_note': "Trap: While the aggregate view suggests efficiency at high rent, it's driven by post_retrofit "
                   'dominance above 2400, not inherent efficiency of high rent.'},
 {'id': 'scatter_02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Among the ten visible points labelled PRE-001, PRE-002, MID-001, MID-002, POST-001, POST-002, HER-001, '
              'HER-002, NEW-001, and TRA-001, what proportion have monthly_rent_per_unit in the displayed middle band '
              'from 1500 to 2800 inclusive?',
  'solution_code': "ids = {'PRE-001', 'PRE-002', 'MID-001', 'MID-002', 'POST-001', 'POST-002', 'HER-001', 'HER-002', "
                   "'NEW-001', 'TRA-001'}\n"
                   "subset = [r for r in ds.get('_records', []) if str(r.get('record_id') or '') in ids]\n"
                   "answer = round(sum(1 for r in subset if 1500 <= float(r.get('monthly_rent_per_unit') or 0) <= "
                   '2800) / len(subset), 4) if subset else 0.0',
  'solution_note': 'This replaces the hidden dense_cluster_flag with the tooltip-visible rent-band condition on '
                   'exactly ten points.'},
 {'id': 'scatter_02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For the five visible points labelled PRE-001, MID-001, POST-001, HER-001, and NEW-001, what is the '
              'Pearson correlation between monthly_rent_per_unit and annual_energy_use_per_sq_m? Answer rounded to 4 '
              'decimal places.',
  'solution_code': "ids = {'PRE-001', 'MID-001', 'POST-001', 'HER-001', 'NEW-001'}\n"
                   "subset = [r for r in ds.get('_records', []) if str(r.get('record_id') or '') in ids]\n"
                   "xs = [float(r.get('monthly_rent_per_unit') or 0) for r in subset]\n"
                   "ys = [float(r.get('annual_energy_use_per_sq_m') or 0) for r in subset]\n"
                   'n = len(xs)\n'
                   'mx = sum(xs) / n if n else 0.0\n'
                   'my = sum(ys) / n if n else 0.0\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'dx = sum((x - mx) ** 2 for x in xs) ** 0.5\n'
                   'dy = sum((y - my) ** 2 for y in ys) ** 0.5\n'
                   'answer = round(num / (dx * dy), 4) if dx and dy else 0.0',
  'solution_note': 'Five explicitly labelled points expose five rent and five energy values, for a ten-number '
                   'correlation.'},
 {'id': 'scatter_02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is the transitional cohort's rent-energy relationship consistent with the citywide trend? (A) Yes (B) "
              'No (C) It is flat (D) Data insufficient. Answer with the option letter only.',
  'solution_code': "agg_r = ds['aggregate_xy_r']\n"
                   "transitional_r = ds['subgroup_pearson_r']['transitional']\n"
                   '# Citywide is negative; transitional is slightly positive\n'
                   'if (agg_r < 0 and transitional_r > 0) or (agg_r > 0 and transitional_r < 0):\n'
                   "    answer = 'B'\n"
                   'elif abs(transitional_r) < 0.05:\n'
                   "    answer = 'C'\n"
                   'elif (agg_r >= 0 and transitional_r >= 0) or (agg_r <= 0 and transitional_r <= 0):\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Although weak, transitional has a positive slope while the aggregate is strongly negative — '
                   'another reversal masked in the full view.'},
 {'id': 'scatter_02_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest annual_energy_use_per_sq_m value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'annual_energy_use_per_sq_m'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed annual_energy_use_per_sq_m values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'}]

# Keep bounded-tooltip QA definitions in lockstep with the standalone source
# file; the remaining pool entries retain their local generator definitions.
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
        "default_metric": data.get("default_metric", "annual_energy_use_per_sq_m"),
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
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">__ECHARTS_TOOLS_EMBED__</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    xf = str(fr.get("x_field") or "monthly_rent_per_unit")
    yf = str(fr.get("y_field") or "annual_energy_use_per_sq_m")
    gf = str(fr.get("group_by_field") or "renovation_cohort")

    group_vals: Dict[str, List[float]] = defaultdict(list)
    group_xs: Dict[str, List[float]] = defaultdict(list)
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals[g].append(float(r.get(yf) or 0))
        group_xs[g].append(float(r.get(xf) or 0))

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_median_y = {g: statistics.median(v) for g, v in group_vals.items()}
    group_std_y = {g: statistics.pstdev(v) if len(v) > 1 else 0.0 for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_mean_x = {g: sum(group_xs[g]) / len(group_xs[g]) for g in group_xs}

    all_y = [float(r.get(yf) or 0) for r in records]
    all_x = [float(r.get(xf) or 0) for r in records]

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

    aggregate_xy_r = round(_pearson_r(all_x, all_y), 4)

    x_band_mid_count = sum(1 for r in records if 1500 <= float(r.get(xf) or 0) <= 2800)
    mid_band_sorted = sorted(
        [r for r in records if 1500 <= float(r.get(xf) or 0) <= 2800],
        key=lambda r: float(r.get(xf) or 0),
    )
    mid_band_low8 = mid_band_sorted[:8]
    mid_band_low8_pre_ratio = (
        (sum(1 for r in mid_band_low8 if str(r.get(gf, "")) == "pre_retrofit") / len(mid_band_low8))
        if mid_band_low8
        else 0.0
    )
    mid_band_low8_dense_ratio = (
        (sum(1 for r in mid_band_low8 if r.get("dense_cluster_flag")) / len(mid_band_low8))
        if mid_band_low8
        else 0.0
    )
    mid_cycle_sorted = sorted(
        [r for r in records if str(r.get(gf, "")) == "mid_cycle"],
        key=lambda r: float(r.get(xf) or 0),
    )
    mid_cycle_low8 = mid_cycle_sorted[:8]
    mid_cycle_low8_median_rent = (
        statistics.median([float(r.get(xf) or 0) for r in mid_cycle_low8]) if mid_cycle_low8 else 0.0
    )
    dense_cluster_mid_band_count = sum(
        1 for r in records if 1500 <= float(r.get(xf) or 0) <= 2800 and r.get("dense_cluster_flag")
    )
    flag_counts = {
        "boundary_case_flag": sum(1 for r in records if r.get("boundary_case_flag")),
        "dense_cluster_flag": sum(1 for r in records if r.get("dense_cluster_flag")),
    }

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": {
            "mean": statistics.fmean(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "max": max(all_y) if all_y else 0.0,
            "median": statistics.median(all_y) if all_y else 0.0,
        },
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_min_y": group_min_y,
        "group_median_y": group_median_y,
        "group_std_y": group_std_y,
        "group_counts": group_counts,
        "group_mean_x": group_mean_x,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "x_band_mid_count": x_band_mid_count,
        "mid_band_low8_pre_ratio": mid_band_low8_pre_ratio,
        "mid_band_low8_dense_ratio": mid_band_low8_dense_ratio,
        "mid_cycle_low8_median_rent": mid_cycle_low8_median_rent,
        "dense_cluster_mid_band_count": dense_cluster_mid_band_count,
        "flag_counts": flag_counts,
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "aggregate_xy_r": aggregate_xy_r,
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
    nf = len({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    desc = (
        f"Scatter: {n} buildings across {nf} renovation cohorts. "
        f"Axes: monthly_rent_per_unit vs annual_energy_use_per_sq_m; point size encodes unit_count (symbolSize). "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter_02_instance",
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


def _random_data_zoom_axis(rng: random.Random) -> Tuple[int, int, int]:
    """Random visible_percent in [15,100], then random start on axis."""
    vis = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis)
    end = start + vis
    return start, end, vis


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    # 1) Legend：隐藏 1~max_hide 个系列（key 数不变）
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)

    # 2) dataZoom：x / y 轴各自独立随机范围
    x_start, x_end, x_vis = _random_data_zoom_axis(rng)
    y_start, y_end, y_vis = _random_data_zoom_axis(rng)
    cfg["data_zoom"] = {
        "x_start": x_start,
        "x_end": x_end,
        "x_visible_percent": x_vis,
        "y_start": y_start,
        "y_end": y_end,
        "y_visible_percent": y_vis,
    }

    # 3) 控件状态 + metric_field（与 active_controls.metric 一致）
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
        description="scatter_02：inject scatter02_template → outputs/dataset",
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
    err_answers = 0
    wrong_n = 0
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p.resolve(), out_dir.resolve(), lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
                stem = f"{p.stem}_{lid}"
                jp = Path(out_dir) / f"{stem}.json"
                if jp.is_file():
                    b = json.loads(jp.read_text(encoding="utf-8"))
                    nq = len(b.get("qa_pairs", []))
                    if nq != QA_SAMPLE_SIZE:
                        wrong_n += 1
                    for q in b.get("qa_pairs", []):
                        if str(q.get("answer", "")).startswith("ERROR:"):
                            err_answers += 1
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print("-" * 60)
    print(
        json.dumps(
            {
                "ok": ok,
                "jobs": total,
                "output_dir": str(out_dir),
                "qa_pairs": QA_SAMPLE_SIZE,
                "qa_count_mismatch_jobs": wrong_n,
                "error_answers": err_answers,
            },
            ensure_ascii=False,
        )
    )
    if err_answers or wrong_n:
        print("[ERROR] QA validation failed", file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
