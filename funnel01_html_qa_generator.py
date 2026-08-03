#!/usr/bin/env python3
"""
从 funnel 数据 JSON 生成可交互 HTML（funnel01_template.html）与配套 QA JSON。
输出命名对齐 bar：funnel_01_seed01_L01.html / funnel_01_seed01_L01.json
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
TEMPLATE_NAME = "funnel01_template.html"
PACKAGE_RE = "zzz_funnel_01_package_re.json"
PACKAGE_LEGACY = "zzz_funnel_01_package.json"
CHART_TYPE = "funnel"
THEME_SLUG = "funnel_01"
QA_SAMPLE_SIZE = 4

QA_POOL: List[Dict[str, str]] = [{'id': 'funnel_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Funnel chart (D) Scatter plot. '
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
 {'id': 'funnel_01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to group the data series in the funnel chart? (A) pipeline_stage (B) stage_order '
              '(C) payment_method (D) return_rate. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group']\n"
                   "if group_field == 'payment_method':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'pipeline_stage':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_order':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The grouping field is specified as 'payment_method' in the raw_field_roles from derived stats."},
 {'id': 'funnel_01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the conversion_count for express_checkout at the shipment_confirmed stage? Answer as a number '
              'rounded to 2 decimal places (e.g., 12345.67).',
  'solution_code': 'value = '
                   "ds['chart_specific']['group_stage_aggregates']['express_checkout']['shipment_confirmed']\n"
                   'answer = round(value, 2)',
  'solution_note': 'Direct lookup of conversion_count for express_checkout at the final stage.'},
 {'id': 'funnel_01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum conversion_count value across all records? Answer as a number rounded to 2 '
              'decimal places.',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 2)",
  'solution_note': 'The global maximum conversion_count is precomputed in y_global statistics.'},
 {'id': 'funnel_01_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For the wallet_payment cohort at stage_order 1, what is the conversion_count? Answer as a number '
              'rounded to 2 decimal places.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "answer = round(next((float(r['conversion_count']) for r in records if r.get('payment_method') == "
                   "'wallet_payment' and int(r.get('stage_order', 0)) == 1), 0.0), 2)",
  'solution_note': 'Read the single wallet_payment funnel tooltip at stage_order 1.'},
 {'id': 'funnel_01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'For the wallet_payment cohort only, what is the mean conversion_count across stage_order 1 through 8?',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('payment_method') or '') == "
                   "'wallet_payment' and 1 <= int(r.get('stage_order') or 0) <= 8]\n"
                   "rows = sorted(rows, key=lambda r: int(r.get('stage_order') or 0))\n"
                   "vals = [float(r.get('conversion_count') or 0) for r in rows]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0',
  'solution_note': 'One named cohort and its eight explicitly numbered funnel stages; exactly eight tooltip values '
                   'are averaged.'},
 {'id': 'funnel_01_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the difference in conversion_count between wallet_payment and express_checkout at the '
              'product_view stage? Answer as a positive number rounded to 2 decimal places.',
  'solution_code': "wallet_val = ds['chart_specific']['group_stage_aggregates']['wallet_payment']['product_view']\n"
                   'express_val = '
                   "ds['chart_specific']['group_stage_aggregates']['express_checkout']['product_view']\n"
                   'diff = abs(wallet_val - express_val)\n'
                   'answer = round(diff, 2)',
  'solution_note': 'Compare conversion counts of two cohorts at the first stage using group_stage_aggregates.'},
 {'id': 'funnel_01_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the sum of conversion_count values for standard_checkout across stages 16 to 18 '
              '(out_for_delivery to shipment_confirmed)? Answer as a number rounded to 2 decimal places.',
  'solution_code': "stages = ['out_for_delivery', 'delivery_confirmed', 'shipment_confirmed']\n"
                   "total = sum(ds['chart_specific']['group_stage_aggregates']['standard_checkout'][stage] for stage "
                   'in stages)\n'
                   'answer = round(total, 2)',
  'solution_note': 'Sum conversion counts for standard_checkout over the last three stages.'},
 {'id': 'funnel_01_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the conversion_count for installment_plan at the payment_completed stage? Answer as a number '
              'rounded to 2 decimal places.',
  'solution_code': "value = ds['chart_specific']['group_stage_aggregates']['installment_plan']['payment_completed']\n"
                   'answer = round(value, 2)',
  'solution_note': 'Direct retrieval of conversion_count at a specific stage where a known bottleneck occurs.'},
 {'id': 'funnel_01_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the return_rate for express_checkout at the shipment_confirmed stage? Answer as a decimal '
              'rounded to 4 places.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('payment_method') == 'express_checkout' and r.get('pipeline_stage') == "
                   "'shipment_confirmed':\n"
                   "        answer = round(float(r.get('return_rate', 0)), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Find the return_rate value for express_checkout at the final stage by scanning records.'},
 {'id': 'funnel_01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among express_checkout, wallet_payment, installment_plan, and pay_on_delivery, which has the highest '
              'conversion_count at product_view? (A) express_checkout (B) wallet_payment (C) installment_plan (D) '
              'pay_on_delivery. Answer with the option letter only.',
  'solution_code': "data = ds.get('chart_specific',{}).get('group_stage_aggregates',{})\n"
                   "choices={'express_checkout':'A','wallet_payment':'B','installment_plan':'C','pay_on_delivery':'D'}\n"
                   'leader=max(choices,key=lambda '
                   "cohort:(float(data.get(cohort,{}).get('product_view',float('-inf'))),cohort))\n"
                   'answer=choices[leader]',
  'solution_note': 'Ranks only the four named payment methods, so the option mapping is complete.'},
 {'id': 'funnel_01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Among loyalty_points, crypto_payment, gift_card, and standard_checkout, which has the lowest '
              'conversion_count at shipment_confirmed? (A) loyalty_points (B) crypto_payment (C) gift_card (D) '
              'standard_checkout. Answer with the option letter only.',
  'solution_code': "data=ds.get('chart_specific',{}).get('group_stage_aggregates',{})\n"
                   "choices={'loyalty_points':'A','crypto_payment':'B','gift_card':'C','standard_checkout':'D'}\n"
                   'leader=min(choices,key=lambda '
                   "cohort:(float(data.get(cohort,{}).get('shipment_confirmed',float('inf'))),cohort))\n"
                   'answer=choices[leader]',
  'solution_note': 'Ranks only the four named payment methods, so no unlisted method is silently mapped to an '
                   'option.'},
 {'id': 'funnel_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'After switching to return_rate, does express_checkout have the lowest mean return_rate among all '
              'payment methods? (A) Yes (B) No (C) Cannot be determined (D) Only at early stages. Answer with the '
              'option letter only.',
  'solution_code': "means=ds.get('multi_y_stats',{}).get('return_rate',{}).get('group_mean',{})\n"
                   "if 'express_checkout' not in means or not means:\n"
                   "    answer='C'\n"
                   'else:\n'
                   "    answer='A' if abs(means['express_checkout']-min(means.values()))<1e-12 else 'B'",
  'solution_note': 'Tests express_checkout against every payment method because lower return rate is the stated '
                   'best-performance criterion.'},
 {'id': 'funnel_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Using all payment methods, compare the conversion_count ranking at stage_order 12 with the '
              'return_rate ranking at stage_order 18 (lower return_rate ranks higher). Ties are broken '
              'alphabetically. (A) Same complete order (B) Complete reverse order (C) Partially different (D) Cannot '
              'compare. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   'by={}\n'
                   'for r in rows:\n'
                   "    group=str(r.get('payment_method') or r.get('checkout_cohort') or '')\n"
                   "    stage=int(float(r.get('stage_order') or 0))\n"
                   '    if group and stage in (12,18):\n'
                   "        by.setdefault(group,{})[stage]=float(r.get('conversion_count') if stage==12 else "
                   "r.get('return_rate'))\n"
                   'if not by or any(12 not in values or 18 not in values for values in by.values()):\n'
                   "    answer='D'\n"
                   'else:\n'
                   '    count_rank=sorted(by,key=lambda group:(-by[group][12],group))\n'
                   '    rate_rank=sorted(by,key=lambda group:(by[group][18],group))\n'
                   "    answer='A' if count_rank==rate_rank else ('B' if count_rank==list(reversed(rate_rank)) else "
                   "'C')",
  'solution_note': 'Uses the two requested stage windows and compares the complete rankings, not only their '
                   'leaders.'},
 {'id': 'funnel_01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Among express_checkout, standard_checkout, installment_plan, and pay_on_delivery, which has the '
              'largest conversion_count drop from order_processing to payment_verification? (A) express_checkout (B) '
              'standard_checkout (C) installment_plan (D) pay_on_delivery. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "choices={'express_checkout':'A','standard_checkout':'B','installment_plan':'C','pay_on_delivery':'D'}\n"
                   'values={group:{} for group in choices}\n'
                   'for r in rows:\n'
                   "    group=str(r.get('payment_method') or r.get('checkout_cohort') or '')\n"
                   "    stage=str(r.get('pipeline_stage') or '')\n"
                   "    if group in values and stage in {'order_processing','payment_verification'}:\n"
                   "        values[group][stage]=float(r.get('conversion_count') or 0)\n"
                   "drops={group:values[group]['order_processing']-values[group]['payment_verification'] for group "
                   "in choices if {'order_processing','payment_verification'} <= values[group].keys()}\n"
                   'leader=max(drops,key=lambda group:(drops[group],group)) if drops else None\n'
                   "answer=choices.get(leader,'D')",
  'solution_note': 'Uses the two real adjacent stages around payment_verification and a directly defined '
                   'conversion-count drop.'},
 {'id': 'funnel_01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'At the shipment_confirmed stage after selecting return_rate, which listed payment method has the '
              'lowest return_rate? If tied, choose the earliest listed method. (A) express_checkout (B) '
              'standard_checkout (C) wallet_payment (D) loyalty_points. Answer with the option letter only.',
  'solution_code': "methods = ['express_checkout', 'standard_checkout', 'wallet_payment', 'loyalty_points']\n"
                   'rates = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    method = str(r.get('payment_method') or '')\n"
                   "    if str(r.get('pipeline_stage') or '') == 'shipment_confirmed' and method in methods and "
                   "r.get('return_rate') is not None:\n"
                   "        rates[method] = round(float(r['return_rate']) * 100, 2)\n"
                   'if not rates:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    best = min(rates, key=lambda m: (rates[m], methods.index(m)))\n'
                   "    answer = {'express_checkout': 'A', 'standard_checkout': 'B', 'wallet_payment': 'C', "
                   "'loyalty_points': 'D'}[best]",
  'solution_note': 'Compare four tooltip-visible return_rate values at the named visible stage; no hidden-winner '
                   'metadata is used.'},
 {'id': 'funnel_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the return_rate for standard_checkout at the shipment_confirmed stage? Answer as a decimal '
              'rounded to 4 places.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('payment_method') == 'standard_checkout' and r.get('pipeline_stage') == "
                   "'shipment_confirmed':\n"
                   "        answer = round(float(r.get('return_rate', 0)), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Trap: While express_checkout has high volume, standard_checkout has a much lower return rate at '
                   'the final stage, making it the quality leader.'},
 {'id': 'funnel_01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the conversion_count for standard_checkout at the payment_completed stage? Answer as a number '
              'rounded to 2 decimal places.',
  'solution_code': 'value = '
                   "ds['chart_specific']['group_stage_aggregates']['standard_checkout']['payment_completed']\n"
                   'answer = round(value, 2)',
  'solution_note': 'Trap: Although standard_checkout has lower conversion counts than express_checkout at this '
                   'stage, it leads in quality-adjusted performance.'},
 {'id': 'funnel_01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is it true that express_checkout has a higher return_rate than standard_checkout at the '
              'shipment_confirmed stage? (A) Yes (B) No (C) They are equal (D) Data unavailable. Answer with the '
              'option letter only.',
  'solution_code': 'express_rr = None\n'
                   'standard_rr = None\n'
                   "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('pipeline_stage') == 'shipment_confirmed':\n"
                   "        if r.get('payment_method') == 'express_checkout':\n"
                   "            express_rr = float(r.get('return_rate', 0))\n"
                   "        elif r.get('payment_method') == 'standard_checkout':\n"
                   "            standard_rr = float(r.get('return_rate', 0))\n"
                   'if express_rr is not None and standard_rr is not None:\n'
                   "    answer = 'A' if express_rr > standard_rr else 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: The aggregate view suggests express_checkout is superior, but its return rate is actually '
                   "higher (worse) than standard_checkout's."},
 {'id': 'funnel_01_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'After switching the metric to return_rate, which payment method becomes the worst performer at '
              'shipment_confirmed? (A) express_checkout (B) crypto_payment (C) loyalty_points (D) installment_plan. '
              'Answer with the option letter only.',
  'solution_code': "stage = 'shipment_confirmed'\n"
                   'max_rate = -1\n'
                   'worst_cohort = None\n'
                   "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('pipeline_stage') == stage:\n"
                   "        rr = float(r.get('return_rate', 0))\n"
                   '        if rr > max_rate:\n'
                   '            max_rate = rr\n'
                   "            worst_cohort = r.get('payment_method')\n"
                   "if worst_cohort == 'express_checkout':\n"
                   "    answer = 'A'\n"
                   "elif worst_cohort == 'crypto_payment':\n"
                   "    answer = 'B'\n"
                   "elif worst_cohort == 'loyalty_points':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Express_checkout, the volume leader, becomes the worst performer on return rate, revealing '
                   'the core masking effect.'}]


sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_funnel_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
    pkg_path = resolve_default_funnel_package_path()
    if not pkg_path.is_file():
        return 10
    try:
        raw = load_json(pkg_path)
        gec = raw.get("generator_enhancement_contract") or {}
        sp = gec.get("seed_protocol") or {}
        n = int(sp.get("required_seed_count_per_theme") or 10)
        return max(1, n)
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
    pkg_path = resolve_default_funnel_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    mode = data.get("scenario_mode") or ""
    return f"Funnel chart ({THEME_SLUG}) — {mode}".strip(" —")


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
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group") or fr.get("group_by_field") or "payment_method")
    stage_field = str(fr.get("stage") or "pipeline_stage")
    value_field = str(fr.get("value") or "conversion_count")
    rr_field = "return_rate"

    all_y: List[float] = []
    group_vals: Dict[str, List[float]] = {}
    group_rr: Dict[str, List[float]] = {}
    group_stage_aggregates: Dict[str, Dict[str, float]] = {}
    group_stage_return_rate: Dict[str, Dict[str, float]] = {}
    stage_code_counts: Dict[str, int] = {}

    for r in records:
        y = float(r.get(value_field) or 0)
        all_y.append(y)
        g = str(r.get(group_field) or "")
        st = str(r.get(stage_field) or "")
        if g:
            group_vals.setdefault(g, []).append(y)
            group_rr.setdefault(g, []).append(float(r.get(rr_field) or 0))
        if g and st:
            group_stage_aggregates.setdefault(g, {})[st] = y
            group_stage_return_rate.setdefault(g, {})[st] = float(r.get(rr_field) or 0)
        sc = str(r.get("stage_code") or "")
        stage_code_counts[sc] = stage_code_counts.get(sc, 0) + 1

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if not n:
            return 0.0
        mid = n // 2
        return float(s[mid]) if n % 2 else (s[mid - 1] + s[mid]) / 2.0

    group_mean_y = {k: sum(v) / len(v) for k, v in group_vals.items()}
    group_counts = {k: len(v) for k, v in group_vals.items()}
    group_median_y = {k: _median(v) for k, v in group_vals.items()}
    group_min_y = {k: min(v) for k, v in group_vals.items()}

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0

    sorted_by_mean_desc = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)
    group_rank_by_mean_y_desc = sorted_by_mean_desc

    rr_group_mean = {k: sum(v) / len(v) if v else 0.0 for k, v in group_rr.items()}
    sorted_by_rr_asc = sorted(rr_group_mean.keys(), key=lambda k: rr_group_mean[k])

    stage_order_to_stage: Dict[int, str] = {}
    for r in sorted(records, key=lambda x: int(x.get("stage_order") or 0)):
        so = int(r.get("stage_order") or 0)
        stn = str(r.get(stage_field) or "").strip()
        if so and stn and so not in stage_order_to_stage:
            stage_order_to_stage[so] = stn

    multi_y_stats = {
        "return_rate": {
            "group_mean": rr_group_mean,
            "group_rank_asc": sorted_by_rr_asc,
        }
    }

    return {
        "_records": records,
        "field_mapping": {"x_field": stage_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": _median(all_y),
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "stage_counts": stage_code_counts,
        "chart_specific": {
            "group_stage_aggregates": group_stage_aggregates,
            "group_stage_return_rate": group_stage_return_rate,
        },
        "stage_order_to_stage": stage_order_to_stage,
        "multi_y_stats": multi_y_stats,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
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

    fr = data.get("field_roles") or {}
    gf = str(fr.get("group") or fr.get("group_by_field") or "payment_method")
    sf = str(fr.get("stage") or "pipeline_stage")
    cohorts = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    stages = _ordered_stage_names(records, sf)
    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")

    desc = (
        f"Funnel chart: {len(cohorts)} payment cohorts × {len(stages)} stages on {sf}. "
        "Metric switcher (.control-btn) toggles conversion_count / return_rate. "
        "Legend toggles stage visibility; plain legend (no paging). "
        "Toolbox brush is lineY only; programmatic brush_data supports clear and lineY with y_axis_range. "
        "No dataZoom (zoom_data returns not supported); drag_node not supported. "
        f"Story roles: visible_leader={vl}, hidden_winner={hw}."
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


def _ordered_stage_names(records: List[Dict[str, Any]], stage_field: str) -> List[str]:
    """Same order as funnel01_template normalizeBundle stages (by stage_order)."""
    seen: Dict[str, bool] = {}
    out: List[str] = []
    for r in sorted(records, key=lambda x: int(x.get("stage_order") or 0)):
        st = str(r.get(stage_field) or "").strip()
        if st and st not in seen:
            seen[st] = True
            out.append(st)
    return out


def _sorted_groups(records: List[Dict[str, Any]], group_field: str) -> List[str]:
    """Same order as funnel01_template normalizeBundle groups (sorted unique)."""
    g = sorted({str(r.get(group_field) or "").strip() for r in records if r.get(group_field)})
    return [x for x in g if x]


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~4 stages randomly (legend items are stages). Key count unchanged."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(4, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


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
        metric_opts = [str(fr.get("value") or "conversion_count"), "return_rate"]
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

    pkg_path = resolve_default_funnel_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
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
    ap = argparse.ArgumentParser(description="Generate funnel_01 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="输出目录")
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils 布局 id")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="对 funnel 布局池每个 id 各生成一套 HTML/JSON",
    )
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 funnel 可用布局后退出")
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
        exp_seeds = package_expected_seed_count()
        if seed_files and len(seed_files) != exp_seeds:
            print(
                f"[warn] {THEME_SLUG} seed 数据文件 {len(seed_files)} 个，与 package required_seed_count_per_theme={exp_seeds} 不一致",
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
            {
                "ok": ok,
                "total_jobs": total_jobs,
                "files": len(files),
                "layouts": layout_ids,
                "output_dir": str(args.output_dir),
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
