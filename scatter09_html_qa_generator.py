#!/usr/bin/env python3
"""
scatter09：数据 JSON → scatter09_template.html 注入 → outputs/dataset（HTML + QA JSON）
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
TEMPLATE_NAME = "scatter09_template.html"
THEME_JSON_NAME = "zzz_scatter_09_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter09"

# === show_config 随机化常量 ===
GROUP_FIELD = "mineral_source_type"
METRIC_OPTIONS: List[str] = ["accepted_cells_per_ton", "month_to_month_yield_variation"]
BAND_OPTIONS: List[str] = []
EXTRA_CONTROLS: Dict[str, List[str]] = {}

QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_09_package_re.json"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'scatter09_q01',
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
 {'id': 'scatter09_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the size of the points? (A) delivered_tonnage (B) accepted_cells_per_ton (C) '
              'contract_share (D) month_to_month_yield_variation. Answer with the option letter only.',
  'solution_code': "size_field = ds['raw_field_roles']['size_field']\n"
                   "if size_field == 'contract_share':\n"
                   "    answer = 'C'\n"
                   "elif size_field == 'delivered_tonnage':\n"
                   "    answer = 'A'\n"
                   "elif size_field == 'accepted_cells_per_ton':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The point size encodes 'contract_share' as per the raw_field_roles in derived stats."},
 {'id': 'scatter09_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Take the up to 8 records with the smallest x-axis values (use all records if there are fewer than 8). '
              'What is the median of the y-axis metric over those records?',
  'solution_code': "xf = ds['field_mapping']['x_field']\n"
                   "yf = ds['field_mapping']['y_field']\n"
                   "recs = sorted(ds.get('_records', []), key=lambda r: float(r.get(xf) or 0))[:8]\n"
                   'ys = [float(r.get(yf) or 0) for r in recs]\n'
                   'answer = round(float(statistics.median(ys)), 4) if ys else 0.0',
  'solution_note': 'Audit trail only; not an answer key.'},
 {'id': 'scatter09_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum value of delivered_tonnage observed in the dataset? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "max_x = ds['x_global']['max']\nanswer = round(max_x, 4)",
  'solution_note': 'The global maximum of the x-field (delivered_tonnage) is provided in derived stats.'},
 {'id': 'scatter09_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any visible records in the pegmatite_hardrock subgroup? (A) Yes (B) No. Answer with the option '
             'letter only.',
 'solution_code': "answer = 'A' if int(ds.get('group_counts', {}).get('pegmatite_hardrock', 0)) > 0 else 'B'",
 'solution_note': 'Check whether the named pegmatite_hardrock subgroup is present.'},
 {'id': 'scatter09_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the rank of 'recycled_cathode' when mineral source types are ordered by mean "
              'accepted_cells_per_ton from highest to lowest? (Rank 1 is highest.) Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\n"
                   "rank = rank_list.index('recycled_cathode') + 1\n"
                   'answer = round(rank, 4)',
  'solution_note': 'The rank is derived from the precomputed descending rank list of group means for y-field.'},
 {'id': 'scatter09_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Take the first four pegmatite_hardrock and first four brine_salar records ordered by record_id. What is '
              'the mean accepted_cells_per_ton for pegmatite_hardrock minus the mean for brine_salar?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "pegmatite = sorted([r for r in records if r.get('mineral_source_type') == 'pegmatite_hardrock'], "
                   "key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "brine = sorted([r for r in records if r.get('mineral_source_type') == 'brine_salar'], key=lambda "
                   "r: str(r.get('record_id') or ''))[:4]\n"
                   "pegmatite_mean = sum(float(r.get('accepted_cells_per_ton') or 0) for r in pegmatite) / "
                   'len(pegmatite) if pegmatite else 0.0\n'
                   "brine_mean = sum(float(r.get('accepted_cells_per_ton') or 0) for r in brine) / len(brine) if brine "
                   'else 0.0\n'
                   'answer = round(pegmatite_mean - brine_mean, 4)',
  'solution_note': 'Uses at most eight raw tooltip values: the first four pegmatite_hardrock and first four '
                   'brine_salar accepted_cells_per_ton records by record_id.'},
 {'id': 'scatter09_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'How many records have delivered_tonnage greater than 5711.5 (the high band cutoff)? Answer as an '
              'integer.',
  'solution_code': "answer = int(ds.get('x_band_high_count') or 0)",
  'solution_note': 'The count of records above the high band cutoff is precomputed in derived stats.'},
 {'id': 'scatter09_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the minimum value of month_to_month_yield_variation for the 'recycled_cathode' group? Answer as "
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_var = min(float(r['month_to_month_yield_variation']) for r in ds.get('_records', []) if "
                   "r['mineral_source_type'] == 'recycled_cathode')\n"
                   'answer = round(min_var, 4)',
  'solution_note': 'Scan records to find the minimum variation value within the recycled_cathode subgroup.'},
 {'id': 'scatter09_q10',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient between delivered_tonnage and accepted_cells_per_ton for the '
             'entire dataset? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the '
             'option letter only.',
 'solution_code': "r_global = ds['aggregate_xy_r']\n"
                  'answer = round(r_global, 4)\n'
                  'correlation = float(answer)\n'
                  'if correlation > 0:\n'
                  "    answer = 'A'\n"
                  'elif correlation < 0:\n'
                  "    answer = 'B'\n"
                  'else:\n'
                  "    answer = 'C'",
 'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                  'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'scatter09_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which mineral source type shows a negative relationship between delivered_tonnage and '
              'month_to_month_yield_variation? (A) spodumene_concentrate (B) clay_ion_exchange (C) both A and B (D) '
              'neither A nor B. Answer with the option letter only.',
  'solution_code': "slope_spod = ds['subgroup_slope_direction_x_vs_variation']['spodumene_concentrate']\n"
                   "slope_clay = ds['subgroup_slope_direction_x_vs_variation']['clay_ion_exchange']\n"
                   "if slope_spod == 'negative' and slope_clay == 'negative':\n"
                   "    answer = 'C'\n"
                   "elif slope_spod == 'negative':\n"
                   "    answer = 'A'\n"
                   "elif slope_clay == 'negative':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Check the precomputed slope directions for the two specified subgroups to determine negativity.'},
 {'id': 'scatter09_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest month_to_month_yield_variation value shown in a '
              'data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'month_to_month_yield_variation'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed month_to_month_yield_variation values; '
                   'no metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter09_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The title states that the supplier frontier collapses when reliability replaces volume. Does switching '
              "the y-axis to month_to_month_yield_variation cause 'pegmatite_hardrock' to lose its position as the "
              'top-performing group? (A) Yes (B) No (C) Cannot be determined (D) Only for some suppliers. Answer with '
              'the option letter only.',
  'solution_code': "eff_rank = ds['group_rank_by_mean_y_desc'][0]  # top on efficiency\n"
                   '# On reliability (lower variation is better), check if pegmatite is NOT among the best\n'
                   'var_medians = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    mtype = r['mineral_source_type']\n"
                   "    var = float(r['month_to_month_yield_variation'])\n"
                   '    if mtype not in var_medians:\n'
                   '        var_medians[mtype] = []\n'
                   '    var_medians[mtype].append(var)\n'
                   'var_medians = {k: statistics.median(v) for k, v in var_medians.items()}\n'
                   '# Lower median variation is better; find group with min median variation\n'
                   'best_var_group = min(var_medians, key=var_medians.get)\n'
                   "# pegmatite has high variation, so it won't be best_var_group\n"
                   "if eff_rank == 'pegmatite_hardrock' and best_var_group != 'pegmatite_hardrock':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: pegmatite_hardrock leads on efficiency but has high variation, so it loses top status when '
                   'y-axis switches to reliability (lower variation is better).'},
 {'id': 'scatter09_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'The aggregate view suggests higher delivered_tonnage correlates with higher accepted_cells_per_ton. '
              "Does this positive trend hold for the 'clay_ion_exchange' subgroup? (A) Yes (B) No (C) Cannot be "
              'determined (D) Only at low tonnage. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction']['clay_ion_exchange']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'B'\n"
                   "elif direction == 'positive':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: the global correlation is positive, but the clay_ion_exchange subgroup has a negative slope '
                   'direction, reversing the trend.'},
 {'id': 'scatter09_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest month_to_month_yield_variation value shown in a '
              'data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'month_to_month_yield_variation'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed month_to_month_yield_variation values; '
                   'no metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter09_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "Based on the default view, one might conclude that 'spodumene_concentrate' is a mid-tier performer. "
              'When considering reliability (month_to_month_yield_variation), does it become a top-tier stable '
              'supplier? (A) Yes (B) No (C) It becomes the most stable (D) Stability cannot be assessed. Answer with '
              'the option letter only.',
  'solution_code': 'medians = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    source = str(r.get('mineral_source_type') or '')\n"
                   '    if source:\n'
                   "        medians.setdefault(source, []).append(float(r.get('month_to_month_yield_variation') or "
                   '0))\n'
                   'for source, values in list(medians.items()):\n'
                   '    values.sort()\n'
                   '    n = len(values)\n'
                   '    medians[source] = values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2\n'
                   'ranked = sorted(medians, key=lambda source: (medians[source], source))\n'
                   "rank = ranked.index('spodumene_concentrate') + 1 if 'spodumene_concentrate' in ranked else 0\n"
                   "answer = 'C' if rank == 1 else ('A' if rank and rank <= max(1, len(ranked) // 3) else ('B' if rank "
                   "else 'D'))",
  'solution_note': 'Trap: spodumene_concentrate appears mid-tier on efficiency but is not among the most stable '
                   '(recycled/brine have lower variation).'},
 {'id': 'scatter09_q17',
 'level': 'L3',
 'question_type': 'multi_step_derivation',
 'question': 'What is the maximum visible plotted y-value for the pegmatite_hardrock subgroup? Answer as a decimal '
             'rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('pegmatite_hardrock', 0.0)), 4)",
 'solution_note': "Use the named pegmatite_hardrock subgroup's visible extreme."},
 {'id': 'scatter09_q18',
 'level': 'L3',
 'question_type': 'multi_step_derivation',
 'question': 'Are any visible records in the pegmatite_hardrock subgroup? (A) Yes (B) No. Answer with the option '
             'letter only.',
 'solution_code': "answer = 'A' if int(ds.get('group_counts', {}).get('pegmatite_hardrock', 0)) > 0 else 'B'",
 'solution_note': 'Check whether the named pegmatite_hardrock subgroup is present.'},
 {'id': 'scatter09_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "The narrative states that 'brine_salar' forms a tight low-variation cluster. Is the standard deviation "
              "of its accepted_cells_per_ton less than that of 'pegmatite_hardrock'? (A) Yes (B) No (C) They are equal "
              '(D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "std_brine = ds['group_std_y']['brine_salar']\n"
                   "std_peg = ds['group_std_y']['pegmatite_hardrock']\n"
                   'if std_brine < std_peg:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: although brine has lower variation (reliability metric), its efficiency '
                   '(accepted_cells_per_ton) has higher standard deviation than pegmatite, but the claim is about '
                   'variation cluster tightness, which is confirmed by lower variation std (not efficiency std). '
                   "However, the question asks about accepted_cells_per_ton std, and brine's is higher, so the answer "
                   'is B, revealing a nuance in the trap.'},
 {'id': 'scatter09_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Does the 'recycled_cathode' group have a higher mean accepted_cells_per_ton than the 'deep_sea_nodule' "
              'group? (A) Yes (B) No (C) They are equal (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "mean_recy = ds['group_mean_y']['recycled_cathode']\n"
                   "mean_deep = ds['group_mean_y']['deep_sea_nodule']\n"
                   'if mean_recy > mean_deep:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: recycled_cathode has slightly higher mean efficiency than deep_sea_nodule, but both are low; '
                   'the reversal is that recycled is more stable, making it preferable despite similar efficiency.'}]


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
        "default_metric": data.get("default_metric", "accepted_cells_per_ton"),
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
    xf = str(fr.get("x_field") or fr.get("x_axis_field") or "delivered_tonnage")
    yf = str(fr.get("y_field") or "accepted_cells_per_ton")
    gf = str(fr.get("group_by_field") or "mineral_source_type")
    variation_field = "month_to_month_yield_variation"

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(yf) or 0))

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

    def _pstdev(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        m = sum(vals) / len(vals)
        return math.sqrt(sum((v - m) ** 2 for v in vals) / len(vals))

    def _slope_dir_from_r(pr: float) -> str:
        if pr > 0.3:
            return "positive"
        if pr < -0.3:
            return "negative"
        return "flat"

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_median_y = {g: float(statistics.median(v)) if v else 0.0 for g, v in group_vals.items()}
    group_std_y = {g: round(_pstdev(v), 4) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_rank_by_mean_y_desc = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)
    all_y = [float(r.get(yf) or 0) for r in records]

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    subgroup_slope_direction_x_vs_variation: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys = [float(r.get(yf) or 0) for r in records if str(r.get(gf)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        subgroup_slope_direction[g] = _slope_dir_from_r(pr)
        vs = [float(r.get(variation_field) or 0) for r in records if str(r.get(gf)) == g]
        pr_var = _pearson_r(xs, vs)
        subgroup_slope_direction_x_vs_variation[g] = _slope_dir_from_r(pr_var)

    all_xs = [float(r.get(xf) or 0) for r in records]
    all_ys = [float(r.get(yf) or 0) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    _first_n = min(8, len(records))
    if _first_n >= 2:
        _slice = records[:_first_n]
        _xs_fn = [float(r.get(xf) or 0) for r in _slice]
        _ys_fn = [float(r.get(yf) or 0) for r in _slice]
        _pearson_first = round(_pearson_r(_xs_fn, _ys_fn), 4)
    else:
        _pearson_first = 0.0

    x_high_cutoff = 5711.5
    x_band_high_count = sum(1 for r in records if float(r.get(xf) or 0) > x_high_cutoff)

    if all_y:
        y_global = {
            "max": max(all_y),
            "min": min(all_y),
            "mean": sum(all_y) / len(all_y),
            "median": float(statistics.median(all_y)),
        }
    else:
        y_global = {"max": 0.0, "min": 0.0, "mean": 0.0, "median": 0.0}

    if all_xs:
        x_global = {
            "max": max(all_xs),
            "min": min(all_xs),
            "mean": sum(all_xs) / len(all_xs),
            "median": float(statistics.median(all_xs)),
        }
    else:
        x_global = {"max": 0.0, "min": 0.0, "mean": 0.0, "median": 0.0}

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "group_by_field": gf,
        "x_global": x_global,
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_counts": group_counts,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "subgroup_slope_direction_x_vs_variation": subgroup_slope_direction_x_vs_variation,
        "aggregate_xy_r": aggregate_xy_r,
        "pearson_xy_first_payload": {"n": _first_n, "r": _pearson_first},
        "x_band_high_count": x_band_high_count,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "statistics": statistics}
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
        f"Scatter: {n} supplier-month records across {nf} mineral source types. "
        f"Axes: delivered_tonnage vs efficiency metric; contract_share encodes point size. "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter09_instance",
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
    """Hide 1~5 series randomly. Legend item count unchanged (all keys present)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def _random_zoom_range(rng: random.Random) -> Tuple[int, int, int]:
    """Random visible_percent in [15,100], then random start on axis."""
    vis = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis)
    end = start + vis
    return start, end, vis


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)

    x_start, x_end, x_vis = _random_zoom_range(rng)
    y_start, y_end, y_vis = _random_zoom_range(rng)
    cfg["data_zoom"] = {
        "x_start": x_start,
        "x_end": x_end,
        "x_visible_percent": x_vis,
        "y_start": y_start,
        "y_end": y_end,
        "y_visible_percent": y_vis,
    }

    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if BAND_OPTIONS:
        active["band"] = rng.choice(BAND_OPTIONS)
    for attr, options in EXTRA_CONTROLS.items():
        active[attr] = rng.choice(options)
    if active:
        cfg["active_controls"] = active
        if active.get("metric") is not None:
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
    pkg: Dict[str, Any] = {"chart_type": CHART_TYPE}
    if pkg_path.is_file():
        pkg.update(load_json(pkg_path))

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
        description="scatter09：inject scatter09_template → outputs/dataset",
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


# Keep the formerly payload-order-based question synchronized with its formal QA source.
if __name__ == "__main__":
    raise SystemExit(main())
