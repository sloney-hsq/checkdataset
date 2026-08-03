#!/usr/bin/env python3
"""
从 bar_03 数据 JSON 生成可交互 HTML（bar03_template.html）与配套 QA JSON。
输出命名：bar_03_seed01_L01.html / bar_03_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
"""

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
TEMPLATE_NAME = "bar03_template.html"
PACKAGE_RE = "zzz_bar_03_package_re.json"
PACKAGE_LEGACY = "zzz_bar_03_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_03"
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
QA_POOL: List[Dict[str, Any]] = [{'id': 'bar_03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Bar chart (C) Scatter plot (D) Pie chart. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'bar':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'bar' in the package specification."},
 {'id': 'bar_03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'What does the bar height represent in the default view? (A) pass_margin_over_threshold (B) program_type '
              '(C) completed_learners (D) learner_status. Answer with the option letter only.',
  'solution_code': "y_field = ds['raw_field_roles']['value_field']\n"
                   "if y_field == 'completed_learners':\n"
                   "    answer = 'C'\n"
                   "elif y_field == 'pass_margin_over_threshold':\n"
                   "    answer = 'A'\n"
                   "elif y_field == 'program_type':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The default value field used for bar height is 'completed_learners' as per raw_field_roles."},
 {'id': 'bar_03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the total number of records in the dataset? Answer as an integer.',
  'solution_code': "answer = ds['total_records']",
  'solution_note': 'The total record count is directly provided in the derived stats.'},
 {'id': 'bar_03_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'What is the completed_learners value for Program_A in the returning legend series? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "answer = next((int(r['completed_learners']) for r in records if r.get('program_name') == "
                   "'Program_A' and r.get('learner_status') == 'returning'), 0)",
  'solution_note': 'Read the single Program_A bar in the returning legend series.'},
 {'id': 'bar_03_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum value of completed_learners across all records? Answer as an integer.',
  'solution_code': "answer = int(ds['y_global']['max'])",
  'solution_note': "The global maximum of the y_field (completed_learners) is stored in y_global['max']."},
 {'id': 'bar_03_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'For the first time legend series only, what is the mean Completed learners over exactly these eight '
              'programs on the category axis: Program_A, Program_B, Program_C, Program_D, Program_E, Program_F, '
              'Program_G, and Program_H?',
  'solution_code': "want = {'Program_A', 'Program_B', 'Program_C', 'Program_D', 'Program_E', 'Program_F', 'Program_G', "
                   "'Program_H'}\n"
                   "vals = [float(r.get('completed_learners') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('learner_status') or '') == 'first_time' and str(r.get('program_name') or '') in want]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0',
  'solution_note': 'One named legend series and eight named category bars; no global category count or mean is used.'},
 {'id': 'bar_03_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the post_rule_change period, what is returning completed_learners minus first_time '
              'completed_learners for Program_G? Answer as an integer.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('program_name') or '') == 'Program_G' and "
                   "str(r.get('rule_change_period') or '') == 'post_rule_change']\n"
                   "values = {str(r.get('learner_status') or ''): float(r.get('completed_learners') or 0) for r in "
                   'rows}\n'
                   "answer = int(values['returning'] - values['first_time'])",
  'solution_note': 'The period and subtraction direction are explicit; read the two named Program_G tooltip bars.'},
 {'id': 'bar_03_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'How many distinct program names have program_type advanced_welding, counting a program once regardless '
              'of learner_status or rule_change_period? Answer as an integer.',
  'solution_code': "programs = {str(r.get('program_name') or '') for r in ds.get('_records', []) if "
                   "str(r.get('program_type') or '') == 'advanced_welding' and str(r.get('program_name') or '')}\n"
                   'answer = len(programs)',
  'solution_note': 'Count distinct visible program_name values, not raw records that can repeat for learner status or '
                   'period.'},
 {'id': 'bar_03_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For Program_M in the first_time learner_status and post_rule_change period, what is '
              'pass_margin_over_threshold? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "row = next(r for r in ds.get('_records', []) if str(r.get('program_name') or '') == 'Program_M' "
                   "and str(r.get('learner_status') or '') == 'first_time' and str(r.get('rule_change_period') or '') "
                   "== 'post_rule_change')\n"
                   "answer = round(float(row.get('pass_margin_over_threshold') or 0), 4)",
  'solution_note': 'All three visible dimensions—program, learner status, and assessment period—identify exactly one '
                   'tooltip record.'},
 {'id': 'bar_03_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the minimum completed_learners value among all 'first_time' learners? Answer as an integer.",
  'solution_code': "min_val = ds['group_min_y'].get('first_time', 0)\nanswer = int(min_val)",
  'solution_note': 'The group_min_y dictionary stores the minimum y-value per group, which is efficient and within '
                   'interaction budget.'},
 {'id': 'bar_03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among hvac_systems, advanced_welding, culinary_arts, and medical_assisting, which program_type has the '
              'highest count of distinct program names? If there is a tie, choose the alphabetically earliest '
              'program_type. (A) hvac_systems (B) advanced_welding (C) culinary_arts (D) medical_assisting. Answer '
              'with the option letter only.',
  'solution_code': "choices = {'hvac_systems': 'A', 'advanced_welding': 'B', 'culinary_arts': 'C', "
                   "'medical_assisting': 'D'}\n"
                   'programs = {program_type: set() for program_type in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    program_type = str(r.get('program_type') or '')\n"
                   "    program_name = str(r.get('program_name') or '')\n"
                   '    if program_type in programs and program_name:\n'
                   '        programs[program_type].add(program_name)\n'
                   'counts = {program_type: len(names) for program_type, names in programs.items()}\n'
                   'best_count = max(counts.values())\n'
                   'leader = min(program_type for program_type, count in counts.items() if count == best_count)\n'
                   'answer = choices[leader]',
  'solution_note': 'The aggregation unit is distinct program_name; the named tie rule makes the multiple-choice answer '
                   'unique.'},
 {'id': 'bar_03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Does the 'returning' group have a higher mean completed_learners than the 'first_time' group? (A) Yes "
              '(B) No (C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "mean_returning = ds['group_mean_y'].get('returning', 0)\n"
                   "mean_first = ds['group_mean_y'].get('first_time', 0)\n"
                   'if mean_returning > mean_first:\n'
                   "    answer = 'A'\n"
                   'elif mean_returning < mean_first:\n'
                   "    answer = 'B'\n"
                   'elif mean_returning == mean_first:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'We compare the precomputed group means for the two learner_status categories.'},
 {'id': 'bar_03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "After switching to pass_margin_over_threshold and selecting post_rule_change, is Program_G's first_time "
              'value lower than its returning value? (A) Yes (B) No (C) Data is insufficient (D) They are equal. '
              'Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('program_name') or '') == 'Program_G' and "
                   "str(r.get('rule_change_period') or '') == 'post_rule_change']\n"
                   "values = {str(r.get('learner_status') or ''): float(r.get('pass_margin_over_threshold') or 0) for "
                   'r in rows}\n'
                   "if 'first_time' not in values or 'returning' not in values:\n"
                   "    answer = 'C'\n"
                   "elif abs(values['first_time'] - values['returning']) < 1e-12:\n"
                   "    answer = 'D'\n"
                   "elif values['first_time'] < values['returning']:\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'The comparison now uses the selected metric, a visible period control, and exactly two identified '
                   'Program_G bars.'},
 {'id': 'bar_03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'After switching to pass_margin_over_threshold and selecting post_rule_change, does Program_G have the '
              'highest mean across its first_time and returning bars? (A) Yes (B) No (C) It ties for first (D) Data is '
              'insufficient. Answer with the option letter only.',
  'solution_code': 'by_program = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('rule_change_period') or '') == 'post_rule_change':\n"
                   "        program = str(r.get('program_name') or '')\n"
                   "        by_program.setdefault(program, []).append(float(r.get('pass_margin_over_threshold') or "
                   '0))\n'
                   'means = {program: sum(values) / len(values) for program, values in by_program.items() if values}\n'
                   "if not means or 'Program_G' not in means:\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   '    best = max(means.values())\n'
                   '    leaders = {program for program, value in means.items() if abs(value - best) < 1e-12}\n'
                   "    if 'Program_G' not in leaders:\n"
                   "        answer = 'B'\n"
                   '    elif len(leaders) > 1:\n'
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'A'",
  'solution_note': 'The selected period and mean aggregation are explicit, and the tie option is now reachable when '
                   'applicable.'},
 {'id': 'bar_03_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the post_rule_change period, which listed program has the highest total completed_learners across '
              'first_time and returning? If there is a tie, choose the alphabetically earliest program name. (A) '
              'Program_G (B) Program_M (C) Program_N (D) Program_O. Answer with the option letter only.',
  'solution_code': "choices = {'Program_G': 'A', 'Program_M': 'B', 'Program_N': 'C', 'Program_O': 'D'}\n"
                   'totals = {program: 0.0 for program in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    program = str(r.get('program_name') or '')\n"
                   "    if program in totals and str(r.get('rule_change_period') or '') == 'post_rule_change':\n"
                   "        totals[program] += float(r.get('completed_learners') or 0)\n"
                   'best = max(totals.values())\n'
                   'leader = min(program for program, total in totals.items() if total == best)\n'
                   'answer = choices[leader]',
  'solution_note': 'Each option is evaluated as a stated post-period total across the two visible learner-status bars; '
                   'no unrelated statement is used as a fallback.'},
 {'id': 'bar_03_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'After switching to pass_margin_over_threshold, which listed program has the lowest mean value? (A) '
              'Program_G (B) Program_N (C) Program_O (D) Program_M. Answer with the option letter only.',
  'solution_code': "opts={'Program_G':'A','Program_N':'B','Program_O':'C','Program_M':'D'}\n"
                   'by={k:[] for k in opts}\n'
                   "for r in ds.get('_records', []):\n"
                   " p=str(r.get('program_name') or '');\n"
                   " if p in by: by[p].append(float(r.get('pass_margin_over_threshold') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in by.items() if v}\n'
                   "answer=opts[min(means,key=means.get)] if means else 'D'",
  'solution_note': "Recomputed only from ds['_records'] using visible fields and the scope stated in the question."},
 {'id': 'bar_03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For Program_M in the returning learner_status and post_rule_change period, what is '
              'pass_margin_over_threshold? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "row = next(r for r in ds.get('_records', []) if str(r.get('program_name') or '') == 'Program_M' "
                   "and str(r.get('learner_status') or '') == 'returning' and str(r.get('rule_change_period') or '') "
                   "== 'post_rule_change')\n"
                   "answer = round(float(row.get('pass_margin_over_threshold') or 0), 4)",
  'solution_note': 'All three visible dimensions identify the returning Program_M post-period tooltip record.'},
 {'id': 'bar_03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "In the post_rule_change period, by how many percentage points does Program_M's returning "
              'pass_margin_over_threshold exceed its first_time pass_margin_over_threshold? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('program_name') or '') == 'Program_M' and "
                   "str(r.get('rule_change_period') or '') == 'post_rule_change']\n"
                   "values = {str(r.get('learner_status') or ''): float(r.get('pass_margin_over_threshold') or 0) for "
                   'r in rows}\n'
                   "answer = round(values['returning'] - values['first_time'], 4)",
  'solution_note': 'The period, both learner-status bars, and subtraction direction are explicit.'},
 {'id': 'bar_03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'After switching to pass_margin_over_threshold and selecting post_rule_change, how many of Program_M, '
              'Program_N, and Program_O have a mean across first_time and returning below 3.0? (A) 0 (B) 1 (C) 2 (D) '
              '3. Answer with the option letter only.',
  'solution_code': "programs = ['Program_M', 'Program_N', 'Program_O']\n"
                   'values = {program: [] for program in programs}\n'
                   "for r in ds.get('_records', []):\n"
                   "    program = str(r.get('program_name') or '')\n"
                   "    if program in values and str(r.get('rule_change_period') or '') == 'post_rule_change':\n"
                   "        values[program].append(float(r.get('pass_margin_over_threshold') or 0))\n"
                   'means = {program: sum(rows) / len(rows) for program, rows in values.items() if len(rows) == 2}\n'
                   'if len(means) != len(programs):\n'
                   "    raise ValueError('The question requires two visible post-period bars for each named "
                   "program.')\n"
                   'count = sum(1 for value in means.values() if value < 3.0)\n'
                   "answer = {0: 'A', 1: 'B', 2: 'C', 3: 'D'}[count]",
  'solution_note': 'The count unit is a program-level mean over exactly the two visible post-period learner-status '
                   'bars, not an arbitrary number of raw records.'},
 {'id': 'bar_03_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'After switching to pass_margin_over_threshold and selecting post_rule_change, which listed program has '
              'the lowest mean across its first_time and returning bars? If there is a tie, choose the alphabetically '
              'earliest program name. (A) Program_G (B) Program_M (C) Program_N (D) Program_O. Answer with the option '
              'letter only.',
  'solution_code': "choices = {'Program_G': 'A', 'Program_M': 'B', 'Program_N': 'C', 'Program_O': 'D'}\n"
                   'values = {program: [] for program in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    program = str(r.get('program_name') or '')\n"
                   "    if program in values and str(r.get('rule_change_period') or '') == 'post_rule_change':\n"
                   "        values[program].append(float(r.get('pass_margin_over_threshold') or 0))\n"
                   'means = {program: sum(rows) / len(rows) for program, rows in values.items() if len(rows) == 2}\n'
                   'if len(means) != len(choices):\n'
                   "    raise ValueError('The question requires two visible post-period bars for each listed "
                   "program.')\n"
                   'lowest = min(means.values())\n'
                   'leader = min(program for program, value in means.items() if abs(value - lowest) < 1e-12)\n'
                   'answer = choices[leader]',
  'solution_note': 'Intervention priority is now precisely defined as the lowest post-period mean across the two '
                   'visible learner-status bars.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
    pkg_path = resolve_default_bar_package_path()
    if not pkg_path.is_file():
        return 10
    try:
        raw = load_json(pkg_path)
        ss = (raw.get("theme_spec") or {}).get("seed_strategy") or {}
        return max(1, int(ss.get("default_seed_count") or 10))
    except (TypeError, ValueError):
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
    pkg_path = resolve_default_bar_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    mode = data.get("scenario_mode") or ""
    return f"Bar chart ({THEME_SLUG}) — {mode}".strip(" —")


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
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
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
    """QA_POOL solution_code context for bar_03 (learner_status × program_name, completed_learners)."""
    fr = data.get("field_roles") or {}
    gb = str(fr.get("group_by_field") or "learner_status")
    y_key = str(fr.get("value_field") or "completed_learners")

    groups: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}

    for r in records:
        g = str(r.get(gb, "") or "")
        y = float(r.get(y_key) or 0)
        all_y.append(y)
        if g:
            groups.setdefault(g, []).append(y)
        pt = str(r.get("program_type", "") or "")
        if pt:
            stage_counts[pt] = stage_counts.get(pt, 0) + 1

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    group_mean_y = {k: sum(v) / len(v) for k, v in groups.items()}
    group_counts = {k: len(v) for k, v in groups.items()}
    group_min_y = {k: min(v) for k, v in groups.items()}

    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": sum(all_y) / len(all_y) if all_y else 0.0,
        "median": _median(all_y) if all_y else 0.0,
    }

    cat_f = str(fr.get("category_field") or "program_name")
    vf = str(fr.get("value_field") or "completed_learners")

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_f, "y_field": vf},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_min_y": group_min_y,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def _normalize_solution_code(solution_code: Any) -> str:
    if isinstance(solution_code, str):
        return solution_code
    if isinstance(solution_code, (list, tuple)):
        return "".join(str(x) for x in solution_code)
    return str(solution_code)


def eval_solution_code(solution_code: Any, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    code = _normalize_solution_code(solution_code)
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

    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")
    n_prog = len({str(r.get("program_name")) for r in records if r.get("program_name")})
    desc = (
        f"Program × learner_status bar chart ({len(records)} records, {n_prog} programs). "
        f"Metrics: completed_learners, pass_margin_over_threshold; rule_change_period filter. "
        f"Story: visible_leader={vl}, intervention focus={hw}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Bar",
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
            "zoom_data",
            "brush_data",
            "in_context_click",
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly; legend key count unchanged (show-config-standardize)."""
    if not names:
        return {}
    n = len(names)
    if n <= 1:
        return {nm: True for nm in names}
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "learner_status")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    legend_selected = _random_legend_hide(lanes, rng)
    hidden = sorted([lane for lane, on in legend_selected.items() if not on])
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    # Bar has x-axis dataZoom — integer percent, at least ~30% window
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct

    metric = rng.choice(["completed_learners", "pass_margin_over_threshold"])
    period_choice = rng.choice(["all", "pre_rule_change", "post_rule_change"])
    sort_choice = rng.choice(["class", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": start, "end": end, "visible_percent": vis_pct},
        "metric_field": metric,
        "active_controls": {
            "metric": metric,
            "period": period_choice,
            "sort": sort_choice,
        },
    }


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
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = resolve_default_bar_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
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

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        fp.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate bar_03 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="输出目录")
    ap.add_argument("--layout", type=str, default="L01", help="layout id")
    ap.add_argument("--all-layouts", action="store_true", help="对 bar 布局池每个 id 各生成一套")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 bar 可用布局后退出")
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
        exp_seeds = package_expected_seed_count()
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed(\d+)\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != exp_seeds:
            print(
                f"[warn] {THEME_SLUG} seed 数据文件 {len(seed_files)} 个，与 package default_seed_count={exp_seeds} 不一致",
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

    print(
        json.dumps(
            {"ok": ok, "total_jobs": total_jobs, "files": len(files), "layouts": layout_ids, "output_dir": str(args.output_dir)},
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
