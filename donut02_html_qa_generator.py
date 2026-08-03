#!/usr/bin/env python3
"""
Generate donut02 HTML (donut02_template.html) + QA JSON from tabular seed data.

Two-layer donut: inner ring = supplier_region (6), outer ring = sub_category (30 per condition).
Output: outputs/dataset/<stem>_<layout_id>.html + .json
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "donut02_template.html"
PACKAGE_NAME = "zzz_donut_02_package_re.json"
CHART_TYPE = "donut"
THEME_SLUG = "donut02"
QA_SAMPLE_SIZE = 4

REGIONS = [
    "North Belt",
    "Delta Farms",
    "Coastal Ring",
    "Highland Co-op",
    "Valley Fresh",
    "Summit Growers",
]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    return f"Donut chart ({THEME_SLUG})"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(
    data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str
) -> Dict[str, Any]:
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
        return "[]"
    raw = p.read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
        if isinstance(obj, list) or (isinstance(obj, dict) and "tools" in obj):
            return raw.strip()
    except json.JSONDecodeError:
        pass
    return "[]"


def render_html(
    template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'donut02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Donut chart (D) Scatter plot. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'donut')\n"
                   "if chart_type == 'donut':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'donut' in the package specification."},
 {'id': 'donut02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field determines the size of each slice in the donut chart? (A) supplier_region (B) sub_category '
              '(C) shipment_volume (D) spoilage_rate. Answer with the option letter only.',
  'solution_code': "ts = pkg.get('theme_spec') or {}\n"
                   "sc = ts.get('series_configuration') or {}\n"
                   "value_field = sc.get('value_field', '')\n"
                   "if value_field == 'shipment_volume':\n"
                   "    answer = 'C'\n"
                   "elif value_field == 'supplier_region':\n"
                   "    answer = 'A'\n"
                   "elif value_field == 'sub_category':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The value_field in series_configuration specifies 'shipment_volume' as the metric determining "
                   'slice size.'},
 {'id': 'donut02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What is the total shipment_volume for the 'North Belt' region? Answer as a decimal rounded to 4 places "
              '(e.g. 0.1234).',
  'solution_code': "total = ds['chart_specific']['category_sums']['North Belt']['shipment_volume']\n"
                   'answer = round(total, 4)',
  'solution_note': 'Directly retrieves the precomputed total shipment_volume for North Belt from category_sums.'},
 {'id': 'donut02_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'With Cold chain required active and Shipment Volume selected, what proportion of the current-view '
              'shipment_volume comes from North Belt? Answer as a decimal rounded to 3 places.',
  'solution_code': "regions = ['North Belt', 'Delta Farms', 'Coastal Ring', 'Highland Co-op', 'Summit Growers', "
                   "'Valley Fresh']\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('product_condition')) == "
                   "'cold_chain_required']\n"
                   "region_totals = {region: sum(float(r.get('shipment_volume') or 0) for r in rows if "
                   "str(r.get('supplier_region')) == region) for region in regions}\n"
                   'total = sum(region_totals.values())\n'
                   "answer = round(region_totals['North Belt'] / total, 3) if total else 0.0",
  'solution_note': 'The North Belt inner-ring tooltip directly displays its percentage of the current cold-chain '
                   'shipment-volume view; only the six visible inner-ring aggregates are involved.'},
 {'id': 'donut02_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum shipment_volume among all records? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 4)",
  'solution_note': 'Uses the precomputed global maximum shipment_volume from derived stats.'},
 {'id': 'donut02_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the mean shipment_volume for the sub_category 'north_belt_sub_category_3'? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "mean_val = ds['multi_y_stats']['shipment_volume']['group_mean']['north_belt_sub_category_3']\n"
                   'answer = round(mean_val, 4)',
  'solution_note': 'Retrieves the precomputed group mean for the specified sub-category.'},
 {'id': 'donut02_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the sum of shipment_volume for the top 3 sub_categories by mean shipment_volume? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "means = (ds.get('multi_y_stats') or {}).get('shipment_volume', {}).get('group_mean', {})\n"
                   'ranked = sorted(means, key=lambda category: (-float(means[category]), category))[:3]\n'
                   "answer = round(sum(float(r.get('shipment_volume') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('sub_category')) in ranked), 4)",
  'solution_note': 'Sums the mean shipment_volume of the top 3 sub_categories based on descending rank.'},
 {'id': 'donut02_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "What is the difference in mean shipment_volume between 'delta_farms_sub_category_5' and "
              "'valley_fresh_sub_category_4'? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "df5 = ds['multi_y_stats']['shipment_volume']['group_mean']['delta_farms_sub_category_5']\n"
                   "vf4 = ds['multi_y_stats']['shipment_volume']['group_mean']['valley_fresh_sub_category_4']\n"
                   'diff = df5 - vf4\n'
                   'answer = round(diff, 4)',
  'solution_note': 'Computes the difference between the mean shipment_volumes of two specific sub-categories.'},
 {'id': 'donut02_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'How many sub_categories have a mean shipment_volume greater than 80000? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "means = ds['multi_y_stats']['shipment_volume']['group_mean']\n"
                   'count = sum(1 for v in means.values() if v > 80000)\n'
                   'answer = round(float(count), 4)',
  'solution_note': 'Counts the number of sub_categories whose mean shipment_volume exceeds 80000.'},
 {'id': 'donut02_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the standard deviation of shipment_volume for 'north_belt_sub_category_3'? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "std_val = ds['group_std_y']['north_belt_sub_category_3']\nanswer = round(std_val, 4)",
  'solution_note': 'Retrieves the precomputed standard deviation for the specified sub-category.'},
 {'id': 'donut02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which region has the highest average spoilage_rate across its sub_categories? (A) North Belt (B) Delta '
              'Farms (C) Coastal Ring (D) Highland Co-op. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "regions = [('North Belt', 'A'), ('Delta Farms', 'B'), ('Coastal Ring', 'C'), ('Highland Co-op', "
                   "'D')]\n"
                   'avg_spoil = {}\n'
                   'for reg, _ in regions:\n'
                   "    spoil_vals = [float(r.get('spoilage_rate') or 0) for r in records if "
                   "str(r.get('supplier_region')) == reg]\n"
                   '    avg_spoil[reg] = sum(spoil_vals) / len(spoil_vals) if spoil_vals else 0.0\n'
                   'worst_reg = max(regions, key=lambda x: avg_spoil.get(x[0], 0.0))[0]\n'
                   "letter = {'North Belt': 'A', 'Delta Farms': 'B', 'Coastal Ring': 'C', 'Highland Co-op': 'D'}\n"
                   'answer = letter[worst_reg]',
  'solution_note': 'Among the four listed regions, compute mean spoilage_rate from tabular records; the highest '
                   'average determines the option letter.'},
 {'id': 'donut02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'After switching to the effective_fresh_volume metric, which sub_category ranks first by mean value? (A) '
              'north_belt_sub_category_3 (B) delta_farms_sub_category_5 (C) north_belt_sub_category_4 (D) '
              'delta_farms_sub_category_1. Answer with the option letter only.',
  'solution_code': "rank_asc = ds['multi_y_stats']['effective_fresh_volume']['group_rank_asc']\n"
                   'top = rank_asc[-1]\n'
                   'letter_by_cat = {\n'
                   "    'north_belt_sub_category_3': 'A',\n"
                   "    'delta_farms_sub_category_5': 'B',\n"
                   "    'north_belt_sub_category_4': 'C',\n"
                   "    'delta_farms_sub_category_1': 'D',\n"
                   '}\n'
                   "answer = letter_by_cat.get(top, 'A')",
  'solution_note': 'Uses the precomputed rank for effective_fresh_volume; north_belt_sub_category_3 remains top due to '
                   'high base volume despite spoilage.'},
 {'id': 'donut02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The chart title suggests that the leading supplier share reverses under cold-chain filtering. Is North '
              'Belt still the leader when viewing only cold_chain_required shipments? (A) Yes (B) No (C) Cannot be '
              'determined (D) Only if spoilage is ignored. Answer with the option letter only.',
  'solution_code': 'cold_sums = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('product_condition') or '') != 'cold_chain_required':\n"
                   '        continue\n'
                   "    region = str(r.get('supplier_region') or '')\n"
                   '    if region:\n'
                   "        cold_sums[region] = cold_sums.get(region, 0.0) + float(r.get('shipment_volume') or 0)\n"
                   "north = cold_sums.get('North Belt')\n"
                   "other_totals = [total for region, total in cold_sums.items() if region != 'North Belt']\n"
                   "answer = 'C' if north is None else ('A' if north > max(other_totals, default=float('-inf')) else "
                   "'B')",
  'solution_note': 'Use the visible Cold Chain control and the two visible inner-ring shipment-volume totals; no '
                   'metadata leader is used.'},
 {'id': 'donut02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the apparent dominance of North Belt in the aggregate view hold when considering only '
              'cold_chain_required products? (A) Yes (B) No (C) It becomes even stronger (D) It depends on the metric '
              'used. Answer with the option letter only.',
  'solution_code': 'cold_sums = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('product_condition') or '') != 'cold_chain_required':\n"
                   '        continue\n'
                   "    region = str(r.get('supplier_region') or '')\n"
                   '    if region:\n'
                   "        cold_sums[region] = cold_sums.get(region, 0.0) + float(r.get('shipment_volume') or 0)\n"
                   "north = cold_sums.get('North Belt')\n"
                   "other_totals = [total for region, total in cold_sums.items() if region != 'North Belt']\n"
                   "answer = 'A' if north is not None and north > max(other_totals, default=float('-inf')) else 'B'",
  'solution_note': 'Compare North Belt and Delta Farms using the visible Ambient and Cold Chain views; no metadata '
                   'rank labels are used.'},
 {'id': 'donut02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'The center total in the aggregate view masks a significant drop in cold-chain capacity. What is the '
              'approximate percentage drop? (A) 15% (B) 25% (C) 30% (D) 40%. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "aggregate_total = sum(float(r.get('shipment_volume') or 0) for r in rows)\n"
                   "cold_total = sum(float(r.get('shipment_volume') or 0) for r in rows if "
                   "str(r.get('product_condition')) == 'cold_chain_required')\n"
                   'drop_pct = 100.0 * (aggregate_total - cold_total) / aggregate_total if aggregate_total else 0.0\n'
                   "options = [('A', 15.0), ('B', 25.0), ('C', 30.0), ('D', 40.0)]\n"
                   'answer = min(options, key=lambda item: abs(drop_pct - item[1]))[0]',
  'solution_note': 'Compare total shipment_volume across all records with the cold_chain_required subset and select '
                   'the nearest percentage option.'},
 {'id': 'donut02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'With Cold chain required active and Shipment Volume selected, which has the larger visible inner-ring '
              'total? (A) North Belt (B) Delta Farms (C) They are equal. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('product_condition')) == "
                   "'cold_chain_required']\n"
                   "north = sum(float(r.get('shipment_volume') or 0) for r in rows if str(r.get('supplier_region')) == "
                   "'North Belt')\n"
                   "delta = sum(float(r.get('shipment_volume') or 0) for r in rows if str(r.get('supplier_region')) == "
                   "'Delta Farms')\n"
                   "answer = 'A' if north > delta else ('B' if north < delta else 'C')",
  'solution_note': 'The visible product-condition control and the two inner-ring totals replace the hidden-winner '
                   'metadata.'},
 {'id': 'donut02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the total effective_fresh_volume for Delta Farms in the cold_chain_required condition? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'total_cold = 0.0\n'
                   "for record in ds.get('_records', []):\n"
                   "    if record.get('supplier_region') == 'Delta Farms' and record.get('product_condition') == "
                   "'cold_chain_required':\n"
                   "        total_cold += record.get('effective_fresh_volume', 0.0)\n"
                   'answer = round(total_cold, 4)',
  'solution_note': 'Trap: Requires filtering to cold_chain_required and summing effective_fresh_volume for Delta '
                   'Farms, which is not visible in the aggregate view.'},
 {'id': 'donut02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the average spoilage_rate for North Belt in the cold_chain_required condition? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'spoil_vals = []\n'
                   "for record in ds.get('_records', []):\n"
                   "    if record.get('supplier_region') == 'North Belt' and record.get('product_condition') == "
                   "'cold_chain_required':\n"
                   "        spoil_vals.append(record.get('spoilage_rate', 0.0))\n"
                   'avg_spoil = sum(spoil_vals) / len(spoil_vals) if spoil_vals else 0.0\n'
                   'answer = round(avg_spoil, 4)',
  'solution_note': "The Cold Chain control, North Belt leaves, and each tooltip's spoilage rate are visible; no hidden "
                   'condition is used.'},
 {'id': 'donut02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is the statement 'North Belt is the most reliable supplier for cold-chain products' supported by the "
              'data? (A) Yes (B) No (C) Only in ambient conditions (D) Reliability cannot be measured. Answer with the '
              'option letter only.',
  'solution_code': 'by_region = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('product_condition')) != 'cold_chain_required':\n"
                   '        continue\n'
                   "    region = str(r.get('supplier_region') or '')\n"
                   '    if region:\n'
                   "        by_region.setdefault(region, []).append(float(r.get('spoilage_rate') or 0))\n"
                   'means = {region: sum(values) / len(values) for region, values in by_region.items() if values}\n'
                   "leader = min(means, key=means.get) if means else ''\n"
                   "answer = 'A' if leader == 'North Belt' else ('B' if leader else 'D')",
  'solution_note': 'Trap: North Belt has higher spoilage rates in cold-chain conditions than Delta Farms, making it '
                   'less reliable despite aggregate dominance.'},
 {'id': 'donut02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When comparing shipment_volume shares, does North Belt maintain its lead over Delta Farms in the '
              'cold_chain_required subset? (A) Yes (B) No (C) They tie (D) Shares are not comparable. Answer with the '
              'option letter only.',
  'solution_code': 'cold_sums = {}\n'
                   "for record in ds.get('_records', []):\n"
                   "    if record.get('product_condition') == 'cold_chain_required':\n"
                   "        reg = record.get('supplier_region')\n"
                   "        vol = record.get('shipment_volume', 0.0)\n"
                   '        cold_sums[reg] = cold_sums.get(reg, 0.0) + vol\n'
                   "nb_share = cold_sums.get('North Belt', 0.0)\n"
                   "df_share = cold_sums.get('Delta Farms', 0.0)\n"
                   'if nb_share > df_share:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'The Cold Chain control and North Belt/Delta Farms inner-ring shipment-volume totals are visible; '
                   'no metadata rank label is used.'}]

# Keep this repaired QA entry identical to the standalone source file.
def resolve_default_package_path() -> Path:
    p = SCRIPT_DIR / PACKAGE_NAME
    return p


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    cat_field = str(fr.get("category_field") or "supplier_region")
    group_field = str(fr.get("group_by_field") or "sub_category")
    metrics = fr.get("metrics")
    if not isinstance(metrics, list) or not metrics:
        metrics = ["shipment_volume", "effective_fresh_volume"]
    primary_y = str(metrics[0])

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        m = sum(vals) / len(vals)
        return (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5

    all_primary: List[float] = [float(r.get(primary_y) or 0) for r in records]

    stage_counts: Dict[str, int] = {}
    for r in records:
        cond = str(r.get("product_condition", ""))
        stage_counts[cond] = stage_counts.get(cond, 0) + 1

    cat_sums: Dict[str, Dict[str, float]] = {}
    for r in records:
        reg = str(r.get(cat_field, ""))
        if not reg:
            continue
        if reg not in cat_sums:
            cat_sums[reg] = {str(m): 0.0 for m in metrics}
        for m in metrics:
            mk = str(m)
            cat_sums[reg][mk] = cat_sums[reg].get(mk, 0.0) + float(r.get(mk) or 0)

    multi_y_stats: Dict[str, Any] = {}
    for metric in metrics:
        mk = str(metric)
        groups: Dict[str, List[float]] = {}
        for r in records:
            key = str(r.get(group_field, ""))
            if not key:
                continue
            groups.setdefault(key, []).append(float(r.get(mk) or 0))
        group_mean = {k: sum(v) / len(v) for k, v in groups.items()}
        rank_asc = sorted(group_mean.keys(), key=lambda k: group_mean[k])
        multi_y_stats[mk] = {"group_mean": group_mean, "group_rank_asc": rank_asc}

    gm_ship = multi_y_stats.get("shipment_volume", {}).get("group_mean", {})
    group_rank_by_mean_y_desc = sorted(gm_ship.keys(), key=lambda k: gm_ship[k], reverse=True)

    groups_ship: Dict[str, List[float]] = {}
    for r in records:
        key = str(r.get(group_field, ""))
        if not key:
            continue
        groups_ship.setdefault(key, []).append(float(r.get("shipment_volume") or 0))
    group_std_y = {k: _std(v) for k, v in groups_ship.items()}
    group_counts = {k: len(v) for k, v in groups_ship.items()}

    n_all = len(all_primary)
    mean_all = float(sum(all_primary) / n_all) if n_all else 0.0
    median_all = _median(all_primary) if all_primary else 0.0

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": primary_y},
        "y_global": {
            "max": max(all_primary) if all_primary else 0.0,
            "min": min(all_primary) if all_primary else 0.0,
            "mean": mean_all,
            "median": median_all,
        },
        "chart_specific": {"category_sums": cat_sums},
        "stage_counts": stage_counts,
        "multi_y_stats": multi_y_stats,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "group_std_y": group_std_y,
        "group_mean_y": gm_ship,
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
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

    sm = data.get("story_metadata") or {}
    vl = str(sm.get("apparent_leader") or sm.get("ambient_rank_leader") or "North Belt")
    hw = str(sm.get("hidden_winner") or sm.get("cold_chain_rank_leader") or "Delta Farms")
    n_reg = len({str(r.get("supplier_region")) for r in records if r.get("supplier_region")})
    gf = str((data.get("field_roles") or {}).get("group_by_field") or "sub_category")
    n_leaf = len({str(r.get(gf)) for r in records if r.get(gf)})

    desc = (
        f"Two-layer donut: inner ring supplier regions ({n_reg}), outer ring sub_category leaves ({n_leaf}). "
        f"Metrics shipment_volume and effective_fresh_volume; ambient vs cold_chain_required. "
        f"Story: apparent/ambient leader={vl}, hidden/cold-chain winner={hw}. "
        "Legend toggles sync inner and outer; tooltip shows regional and view-total shares."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Donut",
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
            "in_context_click",
            "getChartState",
        ],
        "qa_pairs": qa_pairs,
    }
def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    legend_sel = _random_legend_hide(REGIONS, rng)
    cfg["legend_selected"] = legend_sel
    cfg["visible_series"] = sorted([k for k, v in legend_sel.items() if v])
    cfg["hidden_series"] = sorted([k for k, v in legend_sel.items() if not v])
    focus_opts = [""] + REGIONS
    active: Dict[str, str] = {
        "metric": rng.choice(["shipment_volume", "effective_fresh_volume"]),
        "condition": rng.choice(["ambient", "cold_chain_required"]),
        "focus": rng.choice(focus_opts),
    }
    cfg["active_controls"] = active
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

    pkg_path = resolve_default_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    if not pkg.get("chart_type"):
        pkg = {**pkg, "chart_type": CHART_TYPE}

    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)

    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    show_cfg = build_show_config(stem, records, data)
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"

    all_targets = [html_path, json_path, html_show_path, json_show_path]
    if not overwrite and any(p.exists() for p in all_targets):
        return False, f"exists (use --overwrite): {html_path.name}"

    out_dir.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html_out, encoding="utf-8")
    json_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    html_show_path.write_text(html_show_out, encoding="utf-8")
    json_show_path.write_text(json.dumps(bundle_show, ensure_ascii=False, indent=2), encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate donut02 HTML + QA JSON")
    ap.add_argument("data_path", nargs="?", type=Path)
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--layout", type=str, default="L01")
    ap.add_argument("--all-layouts", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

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

    if not files:
        print("[error] no data json files found", file=sys.stderr)
        return 1

    layout_ids = (
        [x["id"] for x in get_layouts_for_chart(CHART_TYPE)]
        if args.all_layouts
        else [args.layout]
    )

    ok = 0
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p, args.output_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print(json.dumps({"ok": ok, "files": len(files), "layouts": layout_ids}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
