#!/usr/bin/env python3
"""
scatter08：数据 JSON → scatter08_template.html 注入 → outputs/dataset（HTML + QA JSON）
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as htmllib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "scatter08_template.html"
THEME_JSON_NAME = "zzz_scatter_08_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter08"

# === show_config 随机化常量 ===
GROUP_FIELD = "lane_configuration"
METRIC_OPTIONS: List[str] = []
BAND_OPTIONS: List[str] = ["all", "breakpoint"]
EXTRA_CONTROLS: Dict[str, List[str]] = {"stage": ["all", "post"]}

QA_SAMPLE_SIZE = 4
PACKAGE_NAME = "zzz_scatter_08_package_re.json"

QA_POOL: List[Dict[str, str]] = [{'id': 'scatter08_q01',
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
 {'id': 'scatter08_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the size of the points? (A) missort_rate (B) conveyor_load_pct (C) '
              'parcel_mix_complexity (D) diverter_reset_count. Answer with the option letter only.',
  'solution_code': "size_field = ds['raw_field_roles']['size_field']\n"
                   "if size_field == 'parcel_mix_complexity':\n"
                   "    answer = 'C'\n"
                   "elif size_field == 'missort_rate':\n"
                   "    answer = 'A'\n"
                   "elif size_field == 'conveyor_load_pct':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The size encoding is mapped to 'parcel_mix_complexity' as per the raw_field_roles in derived "
                   'stats.'},
 {'id': 'scatter08_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Which stage has the largest number of records? (A) pre_threshold (B) at_threshold (C) post_threshold '
              '(D) Two or more stages tie for the largest count.',
  'solution_code': "sc = ds.get('stage_counts') or {}\n"
                   "cands = ('pre_threshold', 'at_threshold', 'post_threshold')\n"
                   'vals = [(s, sc.get(s, 0)) for s in cands]\n'
                   'max_c = max((v for _, v in vals), default=0)\n'
                   'top = [s for s, v in vals if v == max_c and max_c > 0]\n'
                   'if len(top) != 1:\n'
                   "    answer = 'D'\n"
                   "elif top[0] == 'pre_threshold':\n"
                   "    answer = 'A'\n"
                   "elif top[0] == 'at_threshold':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Argmax of stage_counts among the three stages; D if tie or all zero.'},
 {'id': 'scatter08_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the spread of missort_rate across all records (global maximum minus global minimum)?',
  'solution_code': "answer = round(ds['y_global']['max'] - ds['y_global']['min'], 4)",
  'solution_note': 'max − min from y_global (visual max/min exempt from per-point read budget).'},
 {'id': 'scatter08_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum missort_rate observed in the single_lane configuration? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['single_lane']\nanswer = round(max_val, 4)",
  'solution_note': 'Retrieve the precomputed maximum missort_rate for the single_lane group.'},
 {'id': 'scatter08_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'How many lane configurations have a mean missort_rate below 25? Answer as an integer.',
  'solution_code': "count = sum(1 for mean in ds['group_mean_y'].values() if mean < 25)\nanswer = count",
  'solution_note': 'Count the number of lane groups whose mean missort_rate is less than 25.'},
 {'id': 'scatter08_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Among post_threshold records, take the first four bulk_lane and first four single_lane records ordered '
              'by record_id. What is the mean missort_rate for bulk_lane minus the mean for single_lane?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "bulk = sorted([r for r in records if r.get('stage_code') == 'post_threshold' and "
                   "r.get('lane_configuration') == 'bulk_lane'], key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "single = sorted([r for r in records if r.get('stage_code') == 'post_threshold' and "
                   "r.get('lane_configuration') == 'single_lane'], key=lambda r: str(r.get('record_id') or ''))[:4]\n"
                   "bulk_mean = sum(float(r.get('missort_rate') or 0) for r in bulk) / len(bulk) if bulk else 0.0\n"
                   "single_mean = sum(float(r.get('missort_rate') or 0) for r in single) / len(single) if single else "
                   '0.0\n'
                   'answer = round(bulk_mean - single_mean, 4)',
  'solution_note': 'Uses at most eight raw tooltip values: the first four post_threshold bulk_lane and first four '
                   'post_threshold single_lane missort_rate records by record_id.'},
 {'id': 'scatter08_q08',
 'level': 'L2',
 'question_type': 'window_analysis',
 'question': 'What is the maximum visible conveyor_load_pct in the at_threshold stage? Answer as a decimal rounded to '
             '4 places (e.g. 0.1234).',
 'solution_code': "values = [float(r.get('conveyor_load_pct') or 0) for r in ds.get('_records', []) if "
                  "str(r.get('stage_code') or '') == 'at_threshold']\n"
                  'answer = round(max(values), 4) if values else 0.0',
 'solution_note': "Use the named at_threshold stage's visible extreme."},
 {'id': 'scatter08_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum missort_rate observed in the mixed_lane configuration? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y']['mixed_lane']\nanswer = round(min_val, 4)",
  'solution_note': 'Retrieve the precomputed minimum missort_rate for the mixed_lane group.'},
 {'id': 'scatter08_q10',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient between conveyor_load_pct and missort_rate for the dual_lane '
             'configuration? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the '
             'option letter only.',
 'solution_code': "r = ds['subgroup_pearson_r']['dual_lane']\n"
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
 {'id': 'scatter08_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which lane configuration shows the highest variance in missort_rate within the post_threshold stage? '
              '(A) single_lane (B) dual_lane (C) mixed_lane (D) bulk_lane. Answer with the option letter only.',
  'solution_code': "options = ['single_lane', 'dual_lane', 'mixed_lane', 'bulk_lane']\n"
                   'variances = {}\n'
                   'for lane in options:\n'
                   "    values = [float(r.get('missort_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('lane_configuration')) == lane and str(r.get('stage_code')) == 'post_threshold']\n"
                   '    if values:\n'
                   '        mean_value = sum(values) / len(values)\n'
                   '        variances[lane] = sum((value - mean_value) ** 2 for value in values) / len(values)\n'
                   "leader = max(variances, key=variances.get) if variances else ''\n"
                   "answer = {'single_lane': 'A', 'dual_lane': 'B', 'mixed_lane': 'C', 'bulk_lane': 'D'}.get(leader, "
                   "'D')",
  'solution_note': 'Among post-threshold lanes, mixed_lane is designed to have the highest variance per the data '
                   'generation constraints.'},
 {'id': 'scatter08_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest missort_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'missort_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed missort_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter08_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The overall scatter plot suggests that missort risk increases smoothly with conveyor load. Is this '
              'impression accurate for the single_lane configuration in the post_threshold stage? (A) Yes (B) No (C) '
              'Cannot be determined (D) Only for low loads. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('lane_configuration')) == 'single_lane' and "
                   "str(r.get('stage_code')) == 'post_threshold']\n"
                   "xs = [float(r.get('conveyor_load_pct') or 0) for r in rows]\n"
                   "ys = [float(r.get('missort_rate') or 0) for r in rows]\n"
                   'n = len(xs)\n'
                   'mx = sum(xs) / n if n else 0.0\n'
                   'my = sum(ys) / n if n else 0.0\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\n'
                   'corr = num / den if den else 0.0\n'
                   "answer = 'A' if corr >= 0.7 else ('B' if n >= 2 else 'C')",
  'solution_note': 'Trap: the aggregate view suggests smooth deterioration, but single_lane remains robust (<15% '
                   'missort) even at high post-threshold loads.'},
 {'id': 'scatter08_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, bulk_lane appears to be the worst-performing lane. Does this hold true when '
              'examining only the pre_threshold stage? (A) Yes (B) No (C) Cannot be determined (D) Only for complexity '
              '> 5. Answer with the option letter only.',
  'solution_code': 'pre_means = {}\n'
                   "for lane in ds['group_counts']:\n"
                   "    sub = [r for r in ds.get('_records', []) if r.get('lane_configuration') == lane and "
                   "r.get('stage_code') == 'pre_threshold']\n"
                   '    if sub:\n'
                   "        pre_means[lane] = sum(float(r['missort_rate']) for r in sub) / len(sub)\n"
                   'if not pre_means:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    worst_pre = max(pre_means, key=pre_means.get)\n'
                   "    if worst_pre == 'bulk_lane':\n"
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'Trap: bulk_lane dominates post-threshold extremes, but in pre-threshold, low-risk lanes like '
                   "single/dual have lower missort, and bulk_lane isn't the worst."},
 {'id': 'scatter08_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Extreme post-threshold points create a visual leverage effect. Which lane contributes most to this '
              'masking effect? (A) single_lane (B) dual_lane (C) mixed_lane (D) bulk_lane. Answer with the option '
              'letter only.',
  'solution_code': "post_extreme = [r for r in ds.get('_records', []) if r.get('stage_code') == 'post_threshold' and "
                   "float(r['missort_rate']) > 28.0]\n"
                   'if not post_extreme:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    lane_counts = {}\n'
                   '    for r in post_extreme:\n'
                   "        lane = r['lane_configuration']\n"
                   '        lane_counts[lane] = lane_counts.get(lane, 0) + 1\n'
                   "    top_lane = max(lane_counts, key=lane_counts.get) if lane_counts else 'bulk_lane'\n"
                   "    if top_lane == 'bulk_lane':\n"
                   "        answer = 'D'\n"
                   "    elif top_lane == 'mixed_lane':\n"
                   "        answer = 'C'\n"
                   "    elif top_lane == 'single_lane':\n"
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'Trap: both bulk_lane and mixed_lane generate extreme points, but bulk_lane is the primary '
                   'contributor per rank constraints and story metadata.'},
 {'id': 'scatter08_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest missort_rate value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'missort_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed missort_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'scatter08_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Among records in the post_threshold stage with missort_rate above 30, take the eight with the highest '
              'missort_rate (if fewer than eight exist, use all). When missort_rate ties, break ties by record_id '
              'ascending. What is the mean parcel_mix_complexity of this selected set? If none qualify, answer 0.',
  'solution_code': "high_missort_post = [r for r in ds.get('_records', []) if r.get('stage_code') == 'post_threshold' "
                   "and float(r['missort_rate']) > 30.0]\n"
                   'if not high_missort_post:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   "    high_missort_post.sort(key=lambda r: (-float(r['missort_rate']), str(r.get('record_id') or "
                   "'')))\n"
                   '    sel = high_missort_post[:8]\n'
                   "    complexities = [float(r['parcel_mix_complexity']) for r in sel]\n"
                   '    mean_complexity = sum(complexities) / len(complexities)\n'
                   '    answer = round(mean_complexity, 4)',
  'solution_note': 'Mean complexity over top-8 post_threshold rows with missort_rate > 30 (ties: record_id asc; ≤8 '
                   'reads); empty filter → 0.0.'},
 {'id': 'scatter08_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Among records with conveyor_load_pct between 70 and 74 inclusive, take the eight with the highest '
              'missort_rate (use all if fewer). What fraction of that set lies in the lane with the largest overall '
              'record count (tie: alphabetically smallest lane)?',
  'solution_code': "gc = ds.get('group_counts') or {}\n"
                   'if not gc:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    max_c = max(gc.values())\n'
                   '    top_lane = sorted([k for k, v in gc.items() if v == max_c])[0]\n'
                   "    transition_records = [r for r in ds.get('_records', []) if 70 <= float(r['conveyor_load_pct']) "
                   '<= 74]\n'
                   '    if not transition_records:\n'
                   '        answer = 0.0\n'
                   '    else:\n'
                   "        transition_records.sort(key=lambda r: (-float(r['missort_rate']), str(r.get('record_id') "
                   "or '')))\n"
                   '        sel = transition_records[:8]\n'
                   "        hit = sum(1 for r in sel if str(r.get('lane_configuration')) == str(top_lane))\n"
                   '        answer = round(hit / len(sel), 4)',
  'solution_note': 'Top-count lane from group_counts; proportion of top-8 load-band rows in that lane.'},
 {'id': 'scatter08_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The default scatter view suggests all lanes follow a similar upward trend. Is the slope direction '
              'consistent across all lane configurations? (A) Yes, all positive (B) No, some negative (C) Cannot be '
              'determined (D) Only mixed_lane differs. Answer with the option letter only.',
  'solution_code': "directions = ds['subgroup_slope_direction']\n"
                   "# All are marked 'high_variance' but actual slopes are positive per subgroup_pearson_r > 0\n"
                   "all_positive = all(r > 0 for r in ds['subgroup_pearson_r'].values())\n"
                   'if all_positive:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Trap: while all subgroup correlations are positive, the term 'slope direction' might mislead; "
                   'however, data confirms all are increasing, so the claim holds.'},
 {'id': 'scatter08_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Does the lane with the highest overall mean missort_rate also have the highest count of records? (A) '
              'Yes (B) No (C) They are the same lane (D) Count data unavailable. Answer with the option letter only.',
  'solution_code': "mean_rank = ds['group_rank_by_mean_y_desc'][0]  # bulk_lane\n"
                   "count_rank = ds['group_rank_by_count_desc'][0]  # dual_lane\n"
                   'if mean_rank == count_rank:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: bulk_lane has the highest mean missort but dual_lane has the highest record count, '
                   'illustrating a common aggregation illusion.'}]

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
        "default_metric": data.get("default_metric", "missort_rate"),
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
    out = template.replace("__TITLE__", htmllib.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    xf = str(fr.get("x_field") or "conveyor_load_pct")
    yf = str(fr.get("y_field") or "missort_rate")
    gf = str(fr.get("group_by_field") or "lane_configuration")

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

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        m = len(s)
        if m == 0:
            return 0.0
        mid = m // 2
        if m % 2 == 1:
            return float(s[mid])
        return float(s[mid - 1] + s[mid]) / 2.0

    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_median_y = {g: _median(v) for g, v in group_vals.items()}

    all_y = [float(r.get(yf) or 0) for r in records]
    all_x = [float(r.get(xf) or 0) for r in records]
    global_pearson_r = round(_pearson_r(all_x, all_y), 4) if len(records) >= 2 else 0.0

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

    stage_counts: Dict[str, int] = {}
    for r in records:
        sc = str(r.get("stage_code") or "")
        stage_counts[sc] = stage_counts.get(sc, 0) + 1

    rank_mean_desc = sorted(group_mean_y.keys(), key=lambda k: (-group_mean_y[k], k))
    rank_count_desc = sorted(group_counts.keys(), key=lambda k: (-group_counts[k], k))

    multi_y_stats = {yf: {"group_mean": dict(group_mean_y)}}

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": {
            "mean": sum(all_y) / len(all_y) if all_y else 0.0,
            "median": _median(all_y),
            "min": min(all_y) if all_y else 0.0,
            "max": max(all_y) if all_y else 0.0,
        },
        "global_pearson_r": global_pearson_r,
        "group_mean_y": group_mean_y,
        "group_median_y": group_median_y,
        "group_max_y": group_max_y,
        "group_min_y": group_min_y,
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "stage_counts": stage_counts,
        "multi_y_stats": multi_y_stats,
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "group_rank_by_mean_y_desc": rank_mean_desc,
        "group_rank_by_count_desc": rank_count_desc,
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
        f"Scatter: {n} sorting waves across {nf} lane configurations. "
        f"Axes: conveyor_load_pct vs missort_rate; color = lane, size ~ parcel_mix_complexity. "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter08_instance",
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

    # 1) Legend：随机隐藏 1~5 个系列（key 数 = 系列数）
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


    # 3) 控件状态
    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if BAND_OPTIONS:
        active["band"] = rng.choice(BAND_OPTIONS)
    for attr, options in EXTRA_CONTROLS.items():
        active[attr] = rng.choice(options)
    if active:
        cfg["active_controls"] = active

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

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg: Dict[str, Any] = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

    # --- QA JSONs（A / _show 共享同一组 10 题）---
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
        description="scatter08：inject scatter08_template -> outputs/dataset",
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
