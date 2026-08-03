#!/usr/bin/env python3
"""
从 bar 数据 JSON 生成可交互 HTML（bar09_template.html）与配套 QA JSON。
输出命名对齐 AAA_Demo_Large/scatter：bar_09_seed01_L01.html / bar_09_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
数据条数与 bar_09_data_generator / package（默认 zzz_bar_09_package_re.json）的 default_seed_count（10 条 seed）一致。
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
TEMPLATE_NAME = "bar09_template.html"
PACKAGE_RE = "zzz_bar_09_package_re.json"
PACKAGE_LEGACY = "zzz_bar_09_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_09"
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
# 题目与 bar09_qa.json 同步
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [{'id': 'bar_09_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Scatter plot (C) Bar chart (D) Pie chart. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'bar')\n"
                   "if chart_type == 'bar':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'bar' in the package specification."},
 {'id': 'bar_09_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) irrigation_regime (B) marketable_crates (C) orchard_block (D) '
              'heatwave_phase. Answer with the option letter only.',
  'solution_code': "x_field = ds['field_mapping']['x_field']\n"
                   "if x_field == 'orchard_block':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'irrigation_regime':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'marketable_crates':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'orchard_block' as per the field mapping in derived stats."},
 {'id': 'bar_09_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum value of marketable_crates across all records? Answer as an integer.',
  'solution_code': "max_value = ds['y_global']['max']\nanswer = int(max_value)",
  'solution_note': 'The global maximum of marketable_crates is directly available in derived statistics.'},
 {'id': 'bar_09_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the 8 baseline_standard bars at Block_A, Block_B, Block_C, Block_D, Block_E, Block_F, Block_G, '
              'Block_H, what proportion are in post_heatwave? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "items = {'Block_A', 'Block_B', 'Block_C', 'Block_D', 'Block_E', 'Block_F', 'Block_G', 'Block_H'}\n"
                   "rows = [r for r in records if str(r.get('irrigation_regime') or '') == 'baseline_standard' and "
                   "str(r.get('orchard_block') or '') in items]\n"
                   "answer = round(sum(1 for r in rows if str(r.get('heatwave_phase') or '') == 'post_heatwave') / "
                   'len(rows), 4) if rows else 0.0',
  'solution_note': 'Use exactly the 8 named baseline_standard tooltip records and their heatwave_phase labels.'},
 {'id': 'bar_09_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum marketable_crates value in the hybrid_buffer irrigation regime? Answer as an '
              'integer.',
  'solution_code': "min_val = ds['group_min_y']['hybrid_buffer']\nanswer = int(min_val)",
  'solution_note': 'The group-specific minimum is precomputed in derived stats for each irrigation regime.'},
 {'id': 'bar_09_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'For the baseline conservative legend series only, what is the mean Marketable crates at Block_A, '
              'Block_B, Block_C, Block_D, Block_E, Block_F, Block_G, and Block_H?',
  'solution_code': "want = {'Block_A', 'Block_B', 'Block_C', 'Block_D', 'Block_E', 'Block_F', 'Block_G', 'Block_H'}\n"
                   "vals = [float(r.get('marketable_crates') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('irrigation_regime') or '') == 'baseline_conservative' and str(r.get('orchard_block') or "
                   "'') in want]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0',
  'solution_note': 'One named legend series and eight named blocks; exactly eight tooltip values are averaged.'},
 {'id': 'bar_09_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the marketable_crates value for Block_A in the heat_response_aggressive legend series? Answer '
              'as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('marketable_crates') or 0) for r in records if "
                   "str(r.get('irrigation_regime') or '') == 'heat_response_aggressive' and str(r.get('orchard_block') "
                   "or '') == 'Block_A'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Block_A in heat_response_aggressive.'},
 {'id': 'bar_09_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the marketable_crates value for Block_A in the sprinkler_adaptive legend series? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('marketable_crates') or 0) for r in records if "
                   "str(r.get('irrigation_regime') or '') == 'sprinkler_adaptive' and str(r.get('orchard_block') or "
                   "'') == 'Block_A'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Block_A in sprinkler_adaptive.'},
 {'id': 'bar_09_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the marketable_crates difference at Block_A between the drip_precision and hybrid_buffer bars '
              '(drip_precision minus hybrid_buffer)? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def value(series):\n'
                   "    return next((float(r.get('marketable_crates') or 0) for r in records if "
                   "str(r.get('orchard_block') or '') == 'Block_A' and str(r.get('irrigation_regime') or '') == "
                   'series), 0.0)\n'
                   "answer = int(round(value('drip_precision') - value('hybrid_buffer')))",
  'solution_note': 'Subtract the two named Block_A tooltip values.'},
 {'id': 'bar_09_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many records are there in the peak_heatwave phase? Answer as an integer.',
  'solution_code': "count = ds['stage_counts'].get('peak_heatwave', 0)\nanswer = int(count)",
  'solution_note': 'The count per heatwave phase is precomputed and directly available.'},
 {'id': 'bar_09_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among baseline_standard, drip_precision, hybrid_buffer, and heat_response_aggressive, which irrigation '
              'regime has the highest mean marketable_crates? (A) baseline_standard (B) drip_precision (C) '
              'hybrid_buffer (D) heat_response_aggressive. Answer with the option letter only.',
  'solution_code': "choices={'baseline_standard':'A','drip_precision':'B','hybrid_buffer':'C','heat_response_aggressive':'D'}\n"
                   'values={k:[] for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('irrigation_regime') or '')\n"
                   "    if k in values: values[k].append(float(x.get('marketable_crates') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in values.items() if v}\n'
                   'answer=choices[max(means,key=means.get)]',
  'solution_note': 'Compare only the four named irrigation regimes.'},
 {'id': 'bar_09_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Does the hybrid_buffer regime have a higher median than the drip_precision regime? (A) Yes (B) No (C) '
              'Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "med_hybrid = ds['group_median_y']['hybrid_buffer']\n"
                   "med_drip = ds['group_median_y']['drip_precision']\n"
                   'if med_hybrid > med_drip:\n'
                   "    answer = 'A'\n"
                   'elif med_hybrid < med_drip:\n'
                   "    answer = 'B'\n"
                   'elif med_hybrid == med_drip:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare precomputed medians; the values are known exactly from derived stats.'},
 {'id': 'bar_09_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Across heat_response_aggressive, heat_response_moderate, and heat_response_targeted, does Block_C have '
              'the highest mean crates_per_water_unit? (A) Yes (B) No (C) It ties for first (D) Data is insufficient. '
              'Answer with the option letter only.',
  'solution_code': "want={'heat_response_aggressive','heat_response_moderate','heat_response_targeted'}\n"
                   'by_block={}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    if str(x.get('irrigation_regime') or '') in want: "
                   "by_block.setdefault(str(x.get('orchard_block') or "
                   "''),[]).append(float(x.get('crates_per_water_unit') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in by_block.items() if k and v}\n'
                   "if not means or 'Block_C' not in means: answer='D'\n"
                   'else:\n'
                   '    top=max(means.values()); leaders={k for k,v in means.items() if abs(v-top)<1e-12}\n'
                   "    answer='A' if leaders=={'Block_C'} else ('C' if 'Block_C' in leaders else 'B')",
  'solution_note': 'The aggregation is explicitly the mean over the three named heat-response regimes.'},
 {'id': 'bar_09_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, Block_C leads in marketable_crates. Does it also lead in crates_per_water_unit '
              'across all irrigation regimes? (A) Yes (B) No (C) Only in baseline regimes (D) Cannot be determined. '
              'Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "regimes = sorted({str(r.get('irrigation_regime') or '') for r in rows if "
                   "r.get('irrigation_regime')})\n"
                   'top_by_regime = {}\n'
                   'for regime in regimes:\n'
                   "    vals = {str(r.get('orchard_block')): float(r.get('crates_per_water_unit') or 0) for r in rows "
                   "if str(r.get('irrigation_regime')) == regime}\n"
                   '    if vals:\n'
                   '        top = max(vals.values())\n'
                   '        top_by_regime[regime] = {b for b, v in vals.items() if abs(v - top) < 1e-12}\n'
                   "is_c = lambda winners: any('Block_C' in b for b in winners)\n"
                   'if not top_by_regime:\n'
                   "    answer = 'D'\n"
                   'elif all(is_c(v) for v in top_by_regime.values()):\n'
                   "    answer = 'A'\n"
                   "elif all(is_c(v) for k, v in top_by_regime.items() if k.startswith('baseline')) and any(not "
                   "is_c(v) for k, v in top_by_regime.items() if not k.startswith('baseline')):\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'bar_09_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Among Block_M, Block_A, Block_C, and Block_BL, which has the highest total marketable_crates across all '
              'irrigation regimes? If tied, choose the alphabetically earliest block. (A) Block_M (B) Block_A (C) '
              'Block_C (D) Block_BL. Answer with the option letter only.',
  'solution_code': "choices={'Block_M':'A','Block_A':'B','Block_C':'C','Block_BL':'D'}\n"
                   'totals={k:0.0 for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('orchard_block') or '')\n"
                   "    if k in totals: totals[k]+=float(x.get('marketable_crates') or 0)\n"
                   'top=max(totals.values()); leader=min(k for k,v in totals.items() if abs(v-top)<1e-12)\n'
                   'answer=choices[leader]',
  'solution_note': 'The wording now matches all-series QA evaluation used by both normal and show variants.'},
 {'id': 'bar_09_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Across heat_response_aggressive, heat_response_moderate, and heat_response_targeted, which listed block '
              'has the highest mean crates_per_water_unit? (A) Block_C (Sunridge North) (B) Block_M (Cedar Flat) (C) '
              'Block_A (D) Block_BL. Answer with the option letter only.',
  'solution_code': "opts={'Block_C':'A','Block_M':'B','Block_A':'C','Block_BL':'D'}; by={k:[] for k in opts}\n"
                   "for r in ds.get('_records', []):\n"
                   " k=str(r.get('orchard_block') or ''); g=str(r.get('irrigation_regime') or '')\n"
                   ' if k in by and g in '
                   "{'heat_response_aggressive','heat_response_moderate','heat_response_targeted'}: "
                   "by[k].append(float(r.get('crates_per_water_unit') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in by.items() if v}; answer=opts[max(means,key=means.get)] if means '
                   "else 'D'",
  'solution_note': "Recomputed only from ds['_records'] using visible fields and the scope stated in the question."},
 {'id': 'bar_09_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the crates_per_water_unit value for Block_C in the heat_response_aggressive regime? (Assume '
              'water_units_used is 1085 and marketable_crates is 2397 as in sample.) Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': 'marketable = 2397\nwater = 1085\nefficiency = marketable / water\nanswer = round(efficiency, 4)',
  'solution_note': 'Trap: Although Block_C has high yield, its efficiency is low under heat stress; calculation uses '
                   'sample record values.'},
 {'id': 'bar_09_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the sunscald_loss_rate for Block_C in heat_response_targeted? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "row=next(x for x in ds.get('_records',[]) if str(x.get('orchard_block') or '')=='Block_C' and "
                   "str(x.get('irrigation_regime') or '')=='heat_response_targeted')\n"
                   "answer=round(float(row.get('sunscald_loss_rate') or 0),4)",
  'solution_note': 'Read the uniquely identified visible record instead of a hardcoded sample constant.'},
 {'id': 'bar_09_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Across all irrigation regimes, does Block_C have the highest total marketable_crates? (A) Yes (B) No '
              '(C) It ties for first (D) Data is insufficient. Answer with the option letter only.',
  'solution_code': 'totals={}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('orchard_block') or ''); "
                   "totals[k]=totals.get(k,0)+float(x.get('marketable_crates') or 0)\n"
                   "if not totals or 'Block_C' not in totals: answer='D'\n"
                   'else:\n'
                   '    top=max(totals.values()); leaders={k for k,v in totals.items() if abs(v-top)<1e-12}\n'
                   "    answer='A' if leaders=={'Block_C'} else ('C' if 'Block_C' in leaders else 'B')",
  'solution_note': 'The visible-series wording was removed because show variants share the same precomputed QA '
                   'answer.'},
 {'id': 'bar_09_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Among heat_response_aggressive, heat_response_moderate, and heat_response_targeted, how many '
              'irrigation-regime names are present in the data? Answer as an integer.',
  'solution_code': "want={'heat_response_aggressive','heat_response_moderate','heat_response_targeted'}\n"
                   "seen={str(x.get('irrigation_regime') or '') for x in ds.get('_records',[])}\n"
                   'answer=len(want & seen)',
  'solution_note': 'The direct count cannot exceed three and no longer claims to depend on show-variant legend '
                   'visibility.'}]
def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    """与 bar_09_data_generator 一致：优先 *_package_re.json，否则旧文件名。"""
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
    """与 package theme_spec.seed_strategy.default_seed_count 对齐。"""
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
    """bar_09_seed01.json + L01 -> bar_09_seed01_L01（与 scatter_seed01_L01 同构）。"""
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
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    grp = str(fr.get("group_by_field") or "")
    val_field = str(fr.get("value_field") or "")
    cat_field = str(fr.get("category_field") or "")

    def _num(v: Any) -> float:
        if v is None:
            return 0.0
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    def _median_f(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _pstdev(vals: List[float]) -> float:
        n = len(vals)
        if n < 2:
            return 0.0
        m = sum(vals) / n
        return (sum((x - m) ** 2 for x in vals) / n) ** 0.5

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    for r in records:
        gkey = str(r.get(grp) or "")
        yv = _num(r.get(val_field))
        all_y.append(yv)
        if gkey:
            group_vals.setdefault(gkey, []).append(yv)

    group_mean_y = {k: sum(v) / len(v) for k, v in group_vals.items()}
    group_counts = {k: len(v) for k, v in group_vals.items()}
    group_median_y = {k: _median_f(v) for k, v in group_vals.items()}
    group_min_y = {k: min(v) if v else 0.0 for k, v in group_vals.items()}
    group_max_y = {k: max(v) if v else 0.0 for k, v in group_vals.items()}
    group_std_y = {k: _pstdev(v) for k, v in group_vals.items()}

    stage_counts: Dict[str, int] = {}
    for r in records:
        for k, v in r.items():
            if isinstance(k, str) and k.endswith("_phase") and v:
                ph = str(v)
                stage_counts[ph] = stage_counts.get(ph, 0) + 1

    y_max = max(all_y) if all_y else 0.0
    y_min = min(all_y) if all_y else 0.0
    y_mean = sum(all_y) / len(all_y) if all_y else 0.0
    y_median = _median_f(all_y)
    asc_keys = sorted(group_mean_y.keys(), key=lambda x: group_mean_y[x])
    group_rank_by_mean_y_asc = {name: i + 1 for i, name in enumerate(asc_keys)}
    group_rank_by_mean_y_desc = list(reversed(asc_keys))

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": val_field},
        "y_global": {"max": y_max, "min": y_min, "mean": y_mean, "median": y_median},
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "stage_counts": stage_counts,
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。
    使用单一命名空间 dict 避免生成器表达式在 locals 中找不到变量的问题。
    """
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
    """从 QA_POOL 随机抽取 n_sample 道题，执行 solution_code 得到答案，构建 QA bundle。
    stem 决定随机种子，保证同一 stem 每次抽样结果一致。
    """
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
    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or sm.get("visible_leader_class") or "")
    hw = str(sm.get("hidden_winner") or sm.get("hidden_efficiency_winner") or "")
    cat_f = str(fr.get("category_field") or "")
    grp_f = str(fr.get("group_by_field") or "")
    cats = sorted({str(r.get(cat_f)) for r in records if r.get(cat_f)})
    groups = sorted({str(r.get(grp_f)) for r in records if r.get(grp_f)})
    metrics = fr.get("metrics") or []

    desc = (
        f"Grouped bar chart ({THEME_SLUG}): {len(cats)} orchard blocks × {len(groups)} irrigation regimes. "
        f"Metrics: {', '.join(str(m) for m in metrics)}. "
        f"Story roles: visible_leader={vl}, hidden_efficiency_winner={hw}."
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
            "drag_node",
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged."""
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
    """B 变体：按 stem 确定性随机——随机 legend、分组筛选、sort、dataZoom。"""
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    legend_selected = _random_legend_hide(lanes, rng)
    hidden = sorted(lane for lane, on in legend_selected.items() if not on)
    visible = sorted(lane for lane, on in legend_selected.items() if on)

    start = rng.randint(0, 35)
    end = min(100, rng.randint(start + 30, 100))

    metrics = list(fr.get("metrics") or [])
    if not metrics:
        metrics = ["marketable_crates", "crates_per_water_unit", "sunscald_loss_rate"]
    metric = str(rng.choice(metrics))
    band_choice = rng.choice(["all", "baseline", "heat_response"])
    sort_choice = rng.choice(["class", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": start, "end": end},
        "metric_field": metric,
        "active_controls": {
            "metric": metric,
            "bands": band_choice,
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

    # --- A variant (original) ---
    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）---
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
    ap = argparse.ArgumentParser(description="Generate bar_09 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="输出目录")
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils 布局 id，如 L01（与 --all-layouts 互斥时优先全部）")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="对 bar 布局池（layout_utils CHART_TEMPLATE_POOL['bar']）每个 id 各生成一套 HTML/JSON",
    )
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
