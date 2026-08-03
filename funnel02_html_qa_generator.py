#!/usr/bin/env python3
"""从 funnel_02 数据 JSON 生成 HTML（funnel02_template.html）与 QA JSON，含 _show 四文件输出。"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "funnel02_template.html"
PACKAGE_NAME = "zzz_funnel_02_package_re.json"
CHART_TYPE = "funnel"
THEME_SLUG = "funnel_02"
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

QA_POOL: List[Dict[str, str]] = [{'id': 'funnel_02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Funnel chart  (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'funnel')\n"
                   "if chart_type == 'funnel':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'funnel' in the package specification."},
 {'id': 'funnel_02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to group the data series in the funnel chart? (A) pipeline_stage  (B) stage_order  '
              '(C) department  (D) hire_outcome. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group']\n"
                   "if group_field == 'department':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'pipeline_stage':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_order':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The 'department' field is designated as the grouping variable in the raw field roles."},
 {'id': 'funnel_02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What is the candidate_count for the engineering department at the 'technical_interview' stage? Answer "
              'as a number rounded to 4 decimal places (e.g. 12345.6789).',
  'solution_code': "value = ds['chart_specific']['group_stage_aggregates']['engineering']['technical_interview']\n"
                   'answer = round(value, 4)',
  'solution_note': 'Direct lookup of the candidate count for engineering at the technical interview stage from '
                   'precomputed aggregates.'},
 {'id': 'funnel_02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum candidate_count across all departments and stages? Answer as a number rounded to 4 '
              'decimal places.',
  'solution_code': "min_val = ds['y_global']['min']\nanswer = round(min_val, 4)",
  'solution_note': 'The global minimum candidate count is provided in the derived statistics.'},
 {'id': 'funnel_02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the engineering funnel, across stage_order 2 through 11 inclusive, what proportion of the ten '
              'tooltip-displayed Step retention values are below 90%? Answer as a decimal.',
  'solution_code': "rows = {int(r.get('stage_order') or 0): float(r.get('candidate_count') or 0) for r in "
                   "ds.get('_records', []) if str(r.get('department') or '') == 'engineering'}\n"
                   'retentions = [round((rows[o] / rows[o - 1]) * 100, 1) for o in range(2, 12) if o in rows and (o - '
                   '1) in rows and rows[o - 1] > 0]\n'
                   'answer = round(sum(1 for v in retentions if v < 90.0) / len(retentions), 4) if len(retentions) == '
                   '10 else 0.0',
  'solution_note': 'Exactly ten engineering stages (2–11); each tooltip directly shows the one-decimal Step retention '
                   'derived from its displayed count and previous stage.'},
 {'id': 'funnel_02_q06',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'For the finance department only, what is the mean candidate_count across stage_order 1 through 8?',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('department') or '') == 'finance' and 1 <= "
                   "int(r.get('stage_order') or 0) <= 8]\n"
                   "rows = sorted(rows, key=lambda r: int(r.get('stage_order') or 0))\n"
                   "vals = [float(r.get('candidate_count') or 0) for r in rows]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0',
  'solution_note': 'One named department and eight explicitly numbered funnel stages; exactly eight tooltip values are '
                   'averaged.'},
 {'id': 'funnel_02_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "At the 'offer_accepted' stage, how many more candidates does support have than marketing? Answer as an "
              'integer (round to nearest whole number).',
  'solution_code': "support_final = ds['chart_specific']['group_stage_aggregates']['support']['offer_accepted']\n"
                   "marketing_final = ds['chart_specific']['group_stage_aggregates']['marketing']['offer_accepted']\n"
                   'diff = support_final - marketing_final\n'
                   'answer = round(diff)',
  'solution_note': 'Compare final-stage counts between support and marketing departments using precomputed '
                   'aggregates.'},
 {'id': 'funnel_02_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the sum of candidate_count for engineering across stages 1 to 8 (inclusive)? Answer as a number '
              'rounded to 4 decimal places.',
  'solution_code': 'stages_1_to_8 = [\n'
                   "    'application_received',\n"
                   "    'resume_screen',\n"
                   "    'recruiter_phone_screen',\n"
                   "    'online_assessment',\n"
                   "    'hiring_manager_screen',\n"
                   "    'schedule_onsite',\n"
                   "    'onsite_round_one',\n"
                   "    'onsite_round_two'\n"
                   ']\n'
                   "eng_data = ds['chart_specific']['group_stage_aggregates']['engineering']\n"
                   'total = sum(eng_data[stage] for stage in stages_1_to_8)\n'
                   'answer = round(total, 4)',
  'solution_note': 'Sum the first 8 stages for engineering using precomputed stage aggregates.'},
 {'id': 'funnel_02_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the stage_conversion_rate for sales at stage_order 14? Answer as a decimal rounded to 4 places.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "sales_s14 = [r for r in records if r.get('department') == 'sales' and int(r.get('stage_order') or "
                   '0) == 14]\n'
                   "rate = float(sales_s14[0]['stage_conversion_rate']) if sales_s14 else 0.0\n"
                   'answer = round(rate, 4)',
  'solution_note': "Extract sales' stage_conversion_rate for the row with stage_order 14 from the raw records."},
 {'id': 'funnel_02_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the candidate_count for hr at the 'application_received' stage? Answer as a number rounded to 4 "
              'decimal places.',
  'solution_code': "value = ds['chart_specific']['group_stage_aggregates']['hr']['application_received']\n"
                   'answer = round(value, 4)',
  'solution_note': "Direct lookup of hr's initial application count from precomputed aggregates."},
 {'id': 'funnel_02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among engineering, sales, marketing, and finance, which department has the smallest largest '
              'single-stage candidate_count drop as a share of its total decline? This question defines a gradual '
              'decline as minimizing that share; if tied, choose alphabetically first. (A) engineering (B) sales (C) '
              'marketing (D) finance. Answer with the option letter only.',
  'solution_code': "choices = {'engineering': 'A', 'sales': 'B', 'marketing': 'C', 'finance': 'D'}\n"
                   'by_dept = {name: [] for name in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    dept = str(r.get('department') or '')\n"
                   '    if dept in by_dept:\n'
                   "        by_dept[dept].append((float(r.get('stage_order') or 0), float(r.get('candidate_count') or "
                   '0)))\n'
                   'def bottleneck(values):\n'
                   '    ordered = [value for _, value in sorted(values)]\n'
                   '    drops = [ordered[i - 1] - ordered[i] for i in range(1, len(ordered))]\n'
                   '    total = sum(drops)\n'
                   '    return max(drops) / total if drops and total else None\n'
                   'scores = {name: bottleneck(values) for name, values in by_dept.items()}\n'
                   'scores = {name: value for name, value in scores.items() if value is not None}\n'
                   'leader = min((name for name, value in scores.items() if value == min(scores.values())), '
                   "default='', key=str) if scores else ''\n"
                   "answer = choices.get(leader, 'D')",
  'solution_note': 'Computes the stated largest-adjacent-drop share only for the four listed departments and resolves '
                   'ties alphabetically.'},
 {'id': 'funnel_02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "At stage_order 10 ('cross_functional_interview'), which department has the highest candidate_count? (A) "
              'engineering  (B) sales  (C) support  (D) product. Answer with the option letter only.',
  'solution_code': "stage = 'cross_functional_interview'\n"
                   "groups = ds['chart_specific']['group_stage_aggregates']\n"
                   "counts = {dept: groups[dept][stage] for dept in ['engineering', 'sales', 'support', 'product']}\n"
                   'best = max(counts, key=counts.get)\n'
                   "if best == 'engineering':\n"
                   "    answer = 'A'\n"
                   "elif best == 'sales':\n"
                   "    answer = 'B'\n"
                   "elif best == 'support':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare candidate counts at stage 10 among the four listed departments using precomputed '
                   'aggregates.'},
 {'id': 'funnel_02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the engineering funnel, is the tooltip-displayed Step retention at stage_order 9 below 90%? (A) Yes '
              '(B) No (C) It is exactly 90%. Answer with the option letter only.',
  'solution_code': "rows = {int(r.get('stage_order') or 0): float(r.get('candidate_count') or 0) for r in "
                   "ds.get('_records', []) if str(r.get('department') or '') == 'engineering'}\n"
                   'rate = round((rows[9] / rows[8]) * 100, 1) if 8 in rows and 9 in rows and rows[8] > 0 else None\n'
                   "answer = 'A' if rate is not None and rate < 90.0 else ('B' if rate is not None and rate > 90.0 "
                   "else 'C')",
  'solution_note': 'One visible engineering funnel tooltip at stage order 9; Step retention is displayed from the '
                   'current and previous visible stage counts.'},
 {'id': 'funnel_02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Is stage_order 9 tied with at least one other stage for the lowest stage_conversion_rate in every '
              'department? (A) Yes (B) No (C) Data unavailable (D) Not applicable. Answer with the option letter only.',
  'solution_code': 'by_dept = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    dept = str(r.get('department') or '')\n"
                   '    if dept:\n'
                   "        by_dept.setdefault(dept, []).append((int(r.get('stage_order') or 0), "
                   "float(r.get('stage_conversion_rate') or 0)))\n"
                   'if not by_dept:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    tied_everywhere = True\n'
                   '    for values in by_dept.values():\n'
                   '        stage9 = [value for stage, value in values if stage == 9]\n'
                   '        minimum = min(value for _, value in values) if values else None\n'
                   '        minima = [stage for stage, value in values if value == minimum]\n'
                   '        if not stage9 or stage9[0] != minimum or len(minima) < 2:\n'
                   '            tied_everywhere = False\n'
                   '            break\n'
                   "    answer = 'A' if tied_everywhere else 'B'",
  'solution_note': 'A tie requires stage 9 to equal the departmental minimum and at least one other stage to share '
                   'that minimum.'},
 {'id': 'funnel_02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'For sales, is stage_order 9 the unique lowest stage_conversion_rate across all sales stages? (A) Yes '
              '(B) No (C) Data unavailable (D) It is tied for lowest. Answer with the option letter only.',
  'solution_code': "values = [(int(r.get('stage_order') or 0), float(r.get('stage_conversion_rate') or 0)) for r in "
                   "ds.get('_records', []) if r.get('department') == 'sales']\n"
                   'stage9 = [value for stage, value in values if stage == 9]\n'
                   'if not values or not stage9:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    minimum = min(value for _, value in values)\n'
                   '    minima = [stage for stage, value in values if value == minimum]\n'
                   "    answer = 'A' if stage9[0] == minimum and len(minima) == 1 else ('D' if stage9[0] == minimum "
                   "else 'B')",
  'solution_note': 'Distinguishes a unique sales minimum from a tied minimum and missing data.'},
 {'id': 'funnel_02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Does engineering have fewer candidates than sales at the final offer_accepted stage? (A) Yes (B) No (C) '
              'They are equal (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "data = ds.get('chart_specific', {}).get('group_stage_aggregates', {})\n"
                   "engineering = data.get('engineering', {}).get('offer_accepted')\n"
                   "sales = data.get('sales', {}).get('offer_accepted')\n"
                   'if engineering is None or sales is None:\n'
                   "    answer = 'D'\n"
                   'elif engineering < sales:\n'
                   "    answer = 'A'\n"
                   'elif engineering > sales:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Defines worse performance as a lower final-stage candidate count and handles equal or unavailable '
                   'values.'},
 {'id': 'funnel_02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the ratio of engineering's candidate_count at stage 9 to its count at stage 8? Answer as a "
              'decimal rounded to 4 places.',
  'solution_code': "eng_stage8 = ds['chart_specific']['group_stage_aggregates']['engineering']['onsite_round_two']\n"
                   "eng_stage9 = ds['chart_specific']['group_stage_aggregates']['engineering']['technical_interview']\n"
                   'ratio = eng_stage9 / eng_stage8 if eng_stage8 > 0 else 0\n'
                   'answer = round(ratio, 4)',
  'solution_note': 'Compute the stage-to-stage retention for engineering from stage 8 to 9, revealing the severe '
                   'bottleneck (~0.41).'},
 {'id': 'funnel_02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is sales' candidate_count at stage 13 minus its candidate_count at stage 14? Answer as a number "
              'rounded to 4 decimal places.',
  'solution_code': "sales_stage13 = ds['chart_specific']['group_stage_aggregates']['sales']['background_check']\n"
                   "sales_stage14 = ds['chart_specific']['group_stage_aggregates']['sales']['compensation_alignment']\n"
                   'answer = round(sales_stage13 - sales_stage14, 4)',
  'solution_note': 'Uses the explicitly stated stage-13-minus-stage-14 direction.'},
 {'id': 'funnel_02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does switching to stage_conversion_rate metric reveal that operations has the highest average '
              'conversion rate? (A) Yes  (B) No  (C) Only in early stages  (D) Cannot be determined. Answer with the '
              'option letter only.',
  'solution_code': "ops_mean_rate = ds['multi_y_stats']['stage_conversion_rate']['group_mean']['operations']\n"
                   "max_dept = max(ds['multi_y_stats']['stage_conversion_rate']['group_mean'], key=lambda k: "
                   "ds['multi_y_stats']['stage_conversion_rate']['group_mean'][k])\n"
                   "if max_dept == 'operations':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Operations has the highest average conversion rate (0.907), which is masked in the aggregate '
                   'count view.'},
 {'id': 'funnel_02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does every department have non-increasing candidate_count as stage_order increases? (A) Yes (B) No (C) '
              'No data (D) Equal counts. Answer with the option letter only.',
  'solution_code': 'd={}\n'
                   'for x in '
                   "ds.get('_records',[]):d.setdefault(x.get('department'),[]).append((x.get('stage_order'),float(x.get('candidate_count')or "
                   '0)))\n'
                   "answer='C' if not d else ('A' if all(all(b<=a for a,b in zip([v for _,v in sorted(z)],[v for _,v "
                   "in sorted(z)][1:])) for z in d.values()) else 'B')",
  'solution_note': 'Defines monotonic decline as non-increasing counts.'}]

def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_funnel_package_path() -> Path:
    return SCRIPT_DIR / PACKAGE_NAME


def package_expected_seed_count() -> int:
    return 10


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
    pkg_path = resolve_default_funnel_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    return f"Funnel ({THEME_SLUG})"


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
        "layout_id": layout_id,
        "chart_config": data.get("chart_config") or {},
        "story_metadata": data.get("story_metadata"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "title": data.get("title"),
    }


def load_echarts_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "{}"
    raw = p.read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
        if isinstance(obj, list) or (isinstance(obj, dict) and "tools" in obj):
            return raw.strip()
    except json.JSONDecodeError:
        pass
    return "{}"


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_f = str(fr.get("group") or fr.get("group_by_field") or "department")
    stage_f = str(fr.get("stage") or "pipeline_stage")
    value_f = str(fr.get("value") or fr.get("value_field") or "candidate_count")

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    all_y: List[float] = [float(r.get(value_f) or 0) for r in records]
    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(group_f) or "")
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(value_f) or 0))

    group_mean_y = {g: sum(vs) / len(vs) for g, vs in group_vals.items()}
    group_counts = {g: len(vs) for g, vs in group_vals.items()}
    group_median_y = {g: _median(vs) for g, vs in group_vals.items()}
    group_min_y = {g: min(vs) for g, vs in group_vals.items()}

    n_all = len(all_y)
    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": float(sum(all_y) / n_all) if n_all else 0.0,
        "median": _median(all_y),
    }

    stage_counts: Dict[str, int] = {}
    for r in records:
        sc = str(r.get("stage_code") or "")
        if sc:
            stage_counts[sc] = stage_counts.get(sc, 0) + 1

    stage_order_list: List[str] = []
    seen_st: set = set()
    for r in sorted(records, key=lambda x: int(x.get("stage_order") or 0)):
        st = str(r.get(stage_f) or "")
        if st and st not in seen_st:
            seen_st.add(st)
            stage_order_list.append(st)

    gsa: Dict[str, Dict[str, float]] = {}
    for r in records:
        g = str(r.get(group_f) or "")
        st = str(r.get(stage_f) or "")
        if g and st:
            gsa.setdefault(g, {})[st] = float(r.get(value_f) or 0)

    metric = "stage_conversion_rate"
    rates_all = [float(r.get(metric) or 0) for r in records]
    gr: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(group_f) or "")
        if g:
            gr.setdefault(g, []).append(float(r.get(metric) or 0))
    multi_y_stats = {
        "stage_conversion_rate": {
            "mean": float(sum(rates_all) / len(rates_all)) if rates_all else 0.0,
            "group_mean": {g: sum(vs) / len(vs) for g, vs in gr.items()},
        }
    }

    return {
        "_records": records,
        "field_mapping": {"x_field": stage_f, "y_field": value_f},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "stage_counts": stage_counts,
        "chart_specific": {"group_stage_aggregates": gsa, "stage_order": stage_order_list},
        "multi_y_stats": multi_y_stats,
    }


def eval_solution_code(solution_code: Any, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。"""
    if isinstance(solution_code, tuple):
        solution_code = "".join(str(x) for x in solution_code)
    elif not isinstance(solution_code, str):
        solution_code = str(solution_code)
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

    fr = data.get("field_roles") or {}
    group_f = str(fr.get("group") or "department")
    stage_f = str(fr.get("stage") or "pipeline_stage")
    n_grp = len({str(r.get(group_f)) for r in records if r.get(group_f)})
    n_stg = len({str(r.get(stage_f)) for r in records if r.get(stage_f)})

    desc = (
        f"Funnel chart: {n_grp} departments × {n_stg} pipeline stages. "
        "Metric toolbar buttons (.control-btn) switch between candidate_count and stage_conversion_rate. "
        "Legend toggles stage visibility (items are stages); plain legend (no paging). "
        "ECharts toolbox: vertical brush (lineY) with Clear and restore; funnel geometry snapped to grid (XY) region. "
        "No dataZoom; zoom_data and drag_node only return not-supported strings. "
        "_show: show_config may set legend_selected (stages), metric_field, and active_controls.metric."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Funnel",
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
            "getChartState",
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~4 stages randomly (legend items are stages). Key count unchanged."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(4, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def _ordered_stage_names(records: List[Dict[str, Any]], stage_field: str) -> List[str]:
    seen: Dict[str, bool] = {}
    out: List[str] = []
    for r in sorted(records, key=lambda x: int(x.get("stage_order") or 0)):
        st = str(r.get(stage_field) or "").strip()
        if st and st not in seen:
            seen[st] = True
            out.append(st)
    return out


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    out: Dict[str, Any] = {}
    fr = data.get("field_roles") or {}
    stage_f = str(fr.get("stage") or "pipeline_stage")
    stages = _ordered_stage_names(records, stage_f)
    if stages:
        out["legend_selected"] = _random_legend_hide(stages, rng)
    cfg = data.get("chart_config") or {}
    metric_opts = cfg.get("metric_fields") or fr.get("metrics") or []
    if not metric_opts:
        metric_opts = [str(fr.get("value") or "value")]
    metric_opts = [str(m) for m in metric_opts if m]
    if metric_opts:
        m = str(rng.choice(metric_opts))
        out["metric_field"] = m
        out["active_controls"] = {"metric": m}
    return out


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
    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)

    pkg_path = resolve_default_funnel_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]
    if not overwrite and any(path.exists() for path, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for path, content in all_targets:
        path.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description=f"Generate {THEME_SLUG} HTML + QA JSON")
    ap.add_argument("data_path", nargs="?", type=Path)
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
        files = [args.data_path.resolve()]
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(data_dir.glob("*.json"))
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed(\d+)\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != package_expected_seed_count():
            print(
                f"[warn] seed JSON files {len(seed_files)} vs expected {package_expected_seed_count()}",
                file=sys.stderr,
            )

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    ok = 0
    total_jobs = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p, args.output_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print(json.dumps({"ok": ok, "total_jobs": total_jobs, "files": len(files), "layouts": layout_ids}, ensure_ascii=False))
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
