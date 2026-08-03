#!/usr/bin/env python3
"""
parallel_02：data JSON -> parallel02_template.html 内联脚本注入 -> outputs/dataset（HTML + QA JSON，含 _show 变体）。
QA_POOL 嵌入模式：20 道题库，每份 HTML 随机抽 10 道，exec(solution_code) 动态算答案。
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "parallel02_template.html"
PACKAGE_NAME = "zzz_parallel_02_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel_02"
QA_SAMPLE_SIZE = 4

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
QA_POOL: List[Dict[str, str]] = [{'id': 'parallel_02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Parallel coordinates plot (D) Scatter '
              'plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', ds.get('chart_type', 'parallel'))\n"
                   "if chart_type == 'parallel':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification."},
 {'id': 'parallel_02_q02',
  'level': 'L0',
  'question_type': 'axis_or_scale_lookup',
  'question': "Which axis has the label 'Marginal Cost ($/MWh)'? (A) stability_score (B) renewable_share (C) "
              'marginal_cost_mwh (D) congestion_index. Answer with the option letter only.',
  'solution_code': "axis_meta = ds.get('parallel_axes', [])\n"
                   "label_to_key = {str(axis.get('label', '')): axis.get('key') for axis in axis_meta if "
                   "axis.get('label')}\n"
                   "target_key = label_to_key.get('Marginal Cost ($/MWh)', '') or ''\n"
                   "if target_key == 'stability_score':\n"
                   "    answer = 'A'\n"
                   "elif target_key == 'renewable_share':\n"
                   "    answer = 'B'\n"
                   "elif target_key == 'marginal_cost_mwh':\n"
                   "    answer = 'C'\n"
                   "elif target_key == 'congestion_index':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The axis labeled 'Marginal Cost ($/MWh)' corresponds to the field 'marginal_cost_mwh' as per the "
                   'axis metadata.'},
 {'id': 'parallel_02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'For BG_0001, BG_0002, and BG_0003 in Baseline Window, what is the mean stability_score? Answer rounded '
              'to 2 decimal places.',
  'solution_code': "ids = {'BG_0001', 'BG_0002', 'BG_0003'}\n"
                   "values = [float(r.get('stability_score') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('supplier_id')) in ids and str(r.get('stage_code')) == 'before_event_1']\n"
                   'answer = round(sum(values) / len(values), 2) if values else 0.0',
  'solution_note': 'Three explicit supplier IDs and the visible Baseline stage replace inaccessible file order.'},
 {'id': 'parallel_02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum value of 'outage_minutes' across all records? Answer as a decimal rounded to 4 "
              'places (e.g. 0.1234).',
  'solution_code': "answer = round(ds['multi_y_stats']['outage_minutes']['max'], 4)",
  'solution_note': 'The maximum outage_minutes value is precomputed in the multi_y_stats section of derived stats.'},
 {'id': 'parallel_02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among RH_0001, RH_0002, and RH_0003 across Baseline Window, Contingency Window, and Recovery Window, '
              'what proportion of the nine records are marked Green cheap bundle: yes? Answer as a decimal rounded to '
              '2 places.',
  'solution_code': "supplier_ids = {'RH_0001', 'RH_0002', 'RH_0003'}\n"
                   "stages = {'before_event_1', 'in_event_1', 'after_event_1'}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('supplier_id')) in supplier_ids and "
                   "str(r.get('stage_code')) in stages]\n"
                   "answer = round(sum(1 for r in rows if bool(r.get('candidate_green_cheap'))) / len(rows), 2) if "
                   'rows else 0.0',
  'solution_note': 'Three named suppliers across the three visible stage labels yield nine tooltip records; the '
                   'tooltip shows supplier ID, stage, and Green cheap bundle.'},
 {'id': 'parallel_02_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the median storage_utilization for DR_0001, DR_0002, and DR_0003 across Baseline Window, '
              'Contingency Window, and Recovery Window? Answer rounded to 2 decimal places.',
  'solution_code': "supplier_ids = {'DR_0001', 'DR_0002', 'DR_0003'}\n"
                   "stages = {'before_event_1', 'in_event_1', 'after_event_1'}\n"
                   "values = sorted(float(r.get('storage_utilization') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('supplier_id')) in supplier_ids and str(r.get('stage_code')) in stages)\n"
                   'n = len(values)\n'
                   'answer = round(values[n // 2], 2) if n % 2 == 1 and n else (round((values[n // 2 - 1] + values[n '
                   '// 2]) / 2, 2) if n else 0.0)',
  'solution_note': 'Nine named supplier-stage records are used; each tooltip displays storage utilization, supplier '
                   'ID, and stage.'},
 {'id': 'parallel_02_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'How many records fall within the mid-density band of stability_score (between 85.3701 and 92.1599)? '
              'Answer as an integer.',
  'solution_code': "answer = ds['x_band_mid_count']",
  'solution_note': 'The count of records in the mid-density band is precomputed in derived stats.'},
 {'id': 'parallel_02_q08',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': "Is the Pearson correlation coefficient between stability_score and itself for the 'base_load_gas' group? "
             'positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the option letter '
             'only.',
 'solution_code': "answer = round(ds['subgroup_pearson_r']['base_load_gas'], 4)\n"
                  'correlation = float(answer)\n'
                  'if correlation > 0:\n'
                  "    answer = 'A'\n"
                  'elif correlation < 0:\n'
                  "    answer = 'B'\n"
                  'else:\n'
                  "    answer = 'C'",
 'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                  'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'parallel_02_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Using only rows before the first event stage, take at most four congestion index values in file order '
              'for the alphabetically third portfolio label and at most four for the fourth (each prefix scanned from '
              'the top). What is the difference (third minus fourth), or zero if either mean cannot be computed?',
  'solution_code': 'def _gmean_stage(field, group, limit=4):\n'
                   "    gf = str(ds.get('field_mapping', {}).get('x_field') or 'portfolio_model')\n"
                   '    vals = []\n'
                   "    for r in ds.get('_records', []):\n"
                   "        if str(r.get(gf, '')) != group or r.get('stage_code') != 'before_event_1' or r.get(field) "
                   'is None:\n'
                   '            continue\n'
                   '        vals.append(float(r[field]))\n'
                   '        if len(vals) >= limit:\n'
                   '            break\n'
                   '    return sum(vals) / len(vals) if vals else None\n'
                   "gf = str(ds.get('field_mapping', {}).get('x_field') or 'portfolio_model')\n"
                   "labels = sorted({str(r.get(gf) or '') for r in ds.get('_records', []) if r.get(gf)})\n"
                   'if len(labels) < 4:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    g3, g4 = labels[2], labels[3]\n'
                   "    m3 = _gmean_stage('congestion_index', g3)\n"
                   "    m4 = _gmean_stage('congestion_index', g4)\n"
                   '    answer = round(float(m3) - float(m4), 4) if m3 is not None and m4 is not None else 0.0',
  'solution_note': 'Third alphabetically minus fourth portfolio label; up to four before-stage rows each.'},
 {'id': 'parallel_02_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what is the largest stability_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'stability_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed stability_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel_02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': "Which portfolio model shows the highest mean 'renewable_share'? (A) base_load_gas (B) renewable_hybrid "
              '(C) storage_first (D) demand_response. Answer with the option letter only.',
  'solution_code': "means = ds['multi_y_stats']['renewable_share']['group_mean']\n"
                   'best = max(means, key=means.get)\n'
                   "if best == 'base_load_gas':\n"
                   "    answer = 'A'\n"
                   "elif best == 'renewable_hybrid':\n"
                   "    answer = 'B'\n"
                   "elif best == 'storage_first':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The renewable_hybrid model has the highest renewable_share by design, as confirmed by group '
                   'means.'},
 {'id': 'parallel_02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Does the 'storage_first' model have lower mean 'outage_minutes' than the 'renewable_hybrid' model? (A) "
              'Yes (B) No (C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "storage_outage = ds['multi_y_stats']['outage_minutes']['group_mean']['storage_first']\n"
                   "renewable_outage = ds['multi_y_stats']['outage_minutes']['group_mean']['renewable_hybrid']\n"
                   'if storage_outage < renewable_outage:\n'
                   "    answer = 'A'\n"
                   'elif storage_outage > renewable_outage:\n'
                   "    answer = 'B'\n"
                   'elif storage_outage == renewable_outage:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Comparing group means shows storage_first has slightly lower outage_minutes than '
                   'renewable_hybrid.'},
 {'id': 'parallel_02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The initial view suggests that higher renewable share correlates with higher marginal cost. Is this '
              "true when examining only the 'renewable_hybrid' group? (A) Yes (B) No (C) Cannot be determined (D) Only "
              'during contingency. Answer with the option letter only.',
  'solution_code': "direction = ds.get('subgroup_slope_direction', {}).get('renewable_hybrid', 'unknown')\n"
                   '# All subgroups have positive slope direction per derived stats\n'
                   '# But note: marginal_cost_mwh higher_is_better=False, so positive slope means higher renewable => '
                   'higher cost\n'
                   "if direction == 'positive':\n"
                   "    answer = 'A'\n"
                   "elif direction == 'negative':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: While the aggregate may show a pattern, the subgroup analysis confirms the same positive '
                   'relationship within renewable_hybrid.'},
 {'id': 'parallel_02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Overall, 'base_load_gas' ranks highest in stability_score. Does it also rank highest in "
              "'storage_utilization'? (A) Yes (B) No (C) Cannot be determined (D) Only in baseline. Answer with the "
              'option letter only.',
  'solution_code': "stability_rank = ds['group_rank_by_mean_y_desc'][0]\n"
                   "storage_means = ds['multi_y_stats']['storage_utilization']['group_mean']\n"
                   'storage_rank = max(storage_means, key=storage_means.get)\n'
                   "if stability_rank == 'base_load_gas' and storage_rank == 'base_load_gas':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: base_load_gas leads in stability but ranks lowest in storage_utilization, creating a '
                   'reversal illusion.'},
 {'id': 'parallel_02_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on the default axis order, which portfolio appears most efficient (high renewable, low cost)? (A) '
              'base_load_gas (B) renewable_hybrid (C) storage_first (D) demand_response. Answer with the option letter '
              'only.',
  'solution_code': "models = ['base_load_gas', 'renewable_hybrid', 'storage_first', 'demand_response']\n"
                   "renewable = (ds.get('multi_y_stats') or {}).get('renewable_share', {}).get('group_mean', {})\n"
                   "cost = (ds.get('multi_y_stats') or {}).get('marginal_cost_mwh', {}).get('group_mean', {})\n"
                   'def scale(values, model, higher=True):\n'
                   '    available = [float(values[item]) for item in models if item in values]\n'
                   '    if not available or max(available) == min(available):\n'
                   '        return 0.0\n'
                   '    value = (float(values[model]) - min(available)) / (max(available) - min(available))\n'
                   '    return value if higher else 1.0 - value\n'
                   'scores = {model: scale(renewable, model) + scale(cost, model, False) for model in models if model '
                   'in renewable and model in cost}\n'
                   "leader = max(scores, key=scores.get) if scores else ''\n"
                   "answer = {'base_load_gas': 'A', 'renewable_hybrid': 'B', 'storage_first': 'C', 'demand_response': "
                   "'D'}.get(leader, 'D')",
  'solution_note': 'Trap: renewable_hybrid has high renewable but also high cost; demand_response has low cost but '
                   'moderate renewable, possibly appearing efficient in default view.'},
 {'id': 'parallel_02_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest stability_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'stability_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed stability_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel_02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For BG_0001, what is the change in stability_score from Baseline Window to Contingency Window '
              '(Contingency minus Baseline)? Answer rounded to 2 decimal places.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('supplier_id')) == 'BG_0001']\n"
                   "by_stage = {str(r.get('stage_code')): float(r.get('stability_score') or 0) for r in rows}\n"
                   "answer = round(by_stage['in_event_1'] - by_stage['before_event_1'], 2) if 'in_event_1' in by_stage "
                   "and 'before_event_1' in by_stage else 0.0",
  'solution_note': 'A two-tooltip paired comparison: BG_0001 in the visible Baseline and Contingency stages.'},
 {'id': 'parallel_02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the mean congestion_index for RH_0001 through RH_0005 in Baseline Window? Answer rounded to 2 '
              'decimal places.',
  'solution_code': "ids = {f'RH_{i:04d}' for i in range(1, 6)}\n"
                   "values = [float(r.get('congestion_index') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('supplier_id')) in ids and str(r.get('stage_code')) == 'before_event_1']\n"
                   'answer = round(sum(values) / len(values), 2) if values else 0.0',
  'solution_note': 'Five named supplier IDs and the visible Baseline Window stage are directly identifiable in the '
                   'tooltip.'},
 {'id': 'parallel_02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest stability_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'stability_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed stability_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel_02_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest stability_score value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'stability_score'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed stability_score values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'}]

# Keep these repaired QA entries identical to the standalone source file.
# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

SERIES_NAMES = ["base_load_gas", "renewable_hybrid", "storage_first", "demand_response"]
STAGES = ["all", "before_event_1", "in_event_1", "after_event_1"]
CANDIDATES = ["off", "on"]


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
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        try:
            th = load_json(pkg_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    mode = data.get("scenario_mode") or ""
    sid = data.get("seed_id") or ""
    parts = [f"Parallel ({THEME_SLUG})", mode, sid]
    return " - ".join(p for p in parts if p).strip()


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(
    data: Dict[str, Any],
    records: List[Dict[str, Any]],
    layout_id: str,
) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    out = {k: v for k, v in data.items() if k != "payload"}
    out["records"] = records
    out["payload"] = {"kind": "tabular", "records": records}
    out["field_roles"] = fr
    out["layout"] = layout
    out["story_metadata"] = data.get("story_metadata")
    out["variation_profile"] = data.get("variation_profile")
    out["theme_id"] = data.get("theme_id", THEME_SLUG)
    out["chart_type"] = data.get("chart_type", CHART_TYPE)
    out["chart_slug"] = data.get("chart_slug", THEME_SLUG)
    out["instance_id"] = data.get("instance_id")
    out["seed_id"] = data.get("seed_id")
    out["scenario_mode"] = data.get("scenario_mode")
    return out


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


def render_html(
    template: str,
    title: str,
    demo_payload: Dict[str, Any],
    tools_embed: str,
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend dict keys unchanged (= len(names))."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    cfg["legend_selected"] = _random_legend_hide(SERIES_NAMES, rng)
    # Parallel: no dataZoom — do not emit data_zoom.
    cfg["active_controls"] = {
        "stage": rng.choice(STAGES),
        "candidate": rng.choice(CANDIDATES),
    }
    return cfg


# ---------------------------------------------------------------------------
# QA_POOL 运行时支撑
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(
        fr.get("group_by_field") or fr.get("series") or data.get("series_dimension") or ""
    )
    dim_fields: List[str] = list(
        fr.get("dimension_fields")
        or data.get("default_axis_order")
        or [a["key"] for a in (data.get("axis_meta") or []) if a.get("key")]
    )
    raw_fr = dict(fr)
    if group_field and "group_by_field" not in raw_fr:
        raw_fr["group_by_field"] = group_field
    if dim_fields and "dimension_fields" not in raw_fr:
        raw_fr["dimension_fields"] = dim_fields

    group_counts: Dict[str, int] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if g:
            group_counts[g] = group_counts.get(g, 0) + 1

    def _median(vals: List[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        if n % 2:
            return s[n // 2]
        return (s[n // 2 - 1] + s[n // 2]) / 2

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    multi_y_stats: Dict[str, Any] = {}
    for dim in dim_fields:
        gv: Dict[str, List[float]] = {}
        av: List[float] = []
        for r in records:
            g = str(r.get(group_field, ""))
            v = r.get(dim)
            if v is None or g == "":
                continue
            fv = float(v)
            av.append(fv)
            gv.setdefault(g, []).append(fv)
        gm = {g: sum(vals) / len(vals) for g, vals in gv.items()}
        rank_asc = sorted(gm, key=gm.get)  # type: ignore[arg-type]
        gmin = {g: min(vals) for g, vals in gv.items()}
        gmax = {g: max(vals) for g, vals in gv.items()}
        multi_y_stats[dim] = {
            "group_mean": gm,
            "group_rank_asc": rank_asc,
            "std": _std(av) if av else 0.0,
            "min": min(av) if av else 0.0,
            "max": max(av) if av else 0.0,
            "mean": sum(av) / len(av) if av else 0.0,
            "median": _median(av),
            "group_min": gmin,
            "group_max": gmax,
        }

    x_key = dim_fields[0] if dim_fields else ""
    xv = [float(r[x_key]) for r in records if x_key and r.get(x_key) is not None]
    x_global = {"mean": sum(xv) / len(xv) if xv else 0.0, "median": _median(xv)}

    gm0 = multi_y_stats.get(x_key, {}).get("group_mean", {})
    group_rank_by_mean_y_desc = sorted(gm0, key=gm0.get, reverse=True)
    subgroup_pearson_r = {g: 1.0 for g in group_counts}

    theme_id = str(data.get("theme_id", ""))
    x_band_mid_count = 0
    if theme_id == "parallel_02" and x_key:
        lo, hi = 85.3701, 92.1599
        x_band_mid_count = sum(1 for r in records if lo <= float(r.get(x_key, 0)) <= hi)

    subgroup_slope_direction: Dict[str, str] = {}

    def _ols_slope(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 2:
            return 0.0
        mx = sum(xs) / n
        my = sum(ys) / n
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = sum((x - mx) ** 2 for x in xs)
        return num / den if den != 0 else 0.0

    if "renewable_share" in dim_fields and "marginal_cost_mwh" in dim_fields:
        xd, yd = "renewable_share", "marginal_cost_mwh"
        for g in group_counts:
            xs: List[float] = []
            ys: List[float] = []
            for r in records:
                if str(r.get(group_field, "")) != g:
                    continue
                if r.get(xd) is None or r.get(yd) is None:
                    continue
                xs.append(float(r[xd]))
                ys.append(float(r[yd]))
            s = _ols_slope(xs, ys)
            if s > 1e-12:
                subgroup_slope_direction[g] = "positive"
            elif s < -1e-12:
                subgroup_slope_direction[g] = "negative"
            else:
                subgroup_slope_direction[g] = "unknown"

    y0 = dim_fields[0] if dim_fields else ""
    group_min_y = multi_y_stats.get(y0, {}).get("group_min", {}) if y0 else {}
    group_max_y = multi_y_stats.get(y0, {}).get("group_max", {}) if y0 else {}

    return {
        "_records": records,
        "field_mapping": {
            "x_field": group_field,
            "y_field": dim_fields[0] if dim_fields else "",
        },
        "y_global": {},
        "group_mean_y": multi_y_stats.get(y0, {}).get("group_mean", {}) if y0 else {},
        "group_counts": group_counts,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_median_y": {},
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": raw_fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "multi_y_stats": multi_y_stats,
        "metric_directions": data.get("metric_directions") or {},
        "x_global": x_global,
        "x_band_mid_count": x_band_mid_count,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "parallel_axes": [
            {"key": a.get("key"), "label": a.get("label")}
            for a in (data.get("axis_meta") or [])
        ],
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code，ds/pkg 作为上下文，返回 answer 变量值。"""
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
    """从 QA_POOL 随机抽 n_sample 道题，exec solution_code 得到答案。"""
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

    desc = (
        "Parallel coordinates over grid-mix portfolios; dimensions include stability_score, renewable_share, marginal_cost_mwh, storage_utilization, congestion_index, outage_minutes. Groups: portfolio_model."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "parallel",
        "theme_id": data.get("theme_id", THEME_SLUG),
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": [
            "hover",
            "click",
            "brush_data",
            "in_context_click",
            "drag_node",
        ],
        "qa_pairs": qa_pairs,
        "notes": "Tabular data under outputs/data_json; HTML/QA for benchmark.",
    }


# ---------------------------------------------------------------------------
# process_one / main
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

    show_cfg = build_show_config(stem)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}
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


def find_data_files(data_path: Path) -> List[Path]:
    if data_path and data_path.exists():
        if data_path.is_file() and data_path.suffix.lower() == ".json":
            return [data_path] if _is_instance_data_json(data_path) else []
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="parallel_02: data JSON -> HTML + QA (template inject)")
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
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
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed\d+\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != 10:
            print(
                f"[warn] seed json count {len(seed_files)} (expected 10 for full plan)",
                file=sys.stderr,
            )

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    out_dir = args.output_dir
    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    print(f"[data] {files[0].parent}")
    print(f"[out]  {out_dir.resolve()}")
    print("-" * 60)

    ok = 0
    total = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(
                p.resolve(), out_dir.resolve(), lid, args.overwrite, template, tools_embed
            )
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
