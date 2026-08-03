#!/usr/bin/env python3
"""stacked_area_09: data_json -> stackedarea09_template.html inject -> outputs/dataset (4 files per stem)."""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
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
TEMPLATE_NAME = "stackedarea09_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area_09"
THEME_JSON_NAME = "zzz_stacked_area_09_theme.json"
PACKAGE_RE = "zzz_stacked_area_09_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_09_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "crop_block"
METRIC_OPTIONS = ["productive_output", "share_value", "water_use_efficiency"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "isolated_component"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, Any]] = [
    {
        'id': 'stacked_area_09_q01',
        'level': 'L0',
        'question_type': 'chart_type_identification',
        'question': 'What type of chart is displayed? (A) Line chart (B) Stacked area chart (C) Scatter plot (D) Bar chart. Answer with the option letter only.',
        'solution_code': "chart_type = pkg['chart_type']\nif chart_type == 'stacked_area':\n    answer = 'B'\nelif chart_type == 'line':\n    answer = 'A'\nelif chart_type == 'scatter':\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification.",
    },
    {
        'id': 'stacked_area_09_q02',
        'level': 'L0',
        'question_type': 'encoding_channel_lookup',
        'question': 'Which field is encoded on the x-axis? (A) crop_block (B) productive_output (C) week_index (D) share_value. Answer with the option letter only.',
        'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\nif x_field == 'week_index':\n    answer = 'C'\nelif x_field == 'crop_block':\n    answer = 'A'\nelif x_field == 'productive_output':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The x-axis field is specified as 'week_index' in the raw_field_roles from the seed data.",
    },
    {
        'id': 'stacked_area_09_q03',
        'level': 'L1',
        'question_type': 'value_retrieval',
        'question': "For the 'greenhouse_vines' crop block, what is the mean productive_output over week_index 1 through 8 inclusive? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "vals = [float(r.get('productive_output') or 0) for r in ds.get('_records', []) if str(r.get('crop_block') or '') == 'greenhouse_vines' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\nmean_value = sum(vals) / len(vals) if vals else 0.0\nanswer = round(mean_value, 4)",
        'solution_note': 'Use the eight greenhouse_vines records for weeks 1-8 and average productive_output.',
    },
    {
        'id': 'stacked_area_09_q04',
        'level': 'L1',
        'question_type': 'extremum_identification',
        'question': "What is the maximum productive_output value recorded for the 'greenhouse_vines' crop block? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "max_val = ds['group_max_y']['greenhouse_vines']\nanswer = round(max_val, 4)",
        'solution_note': 'The group_max_y dictionary contains the maximum productive_output per crop block.',
    },
    {
        'id': 'stacked_area_09_q05',
        'level': 'L1',
        'question_type': 'proportion_calculation',
        'question': 'Which field is the primary stacked y-axis metric (first entry in the y-axis field list)? (A) productive_output (B) share_value (C) water_use_efficiency (D) week_index.',
        'solution_code': "ys = ds['raw_field_roles'].get('y_axis_fields') or []\nprimary = str(ys[0]) if ys else ''\nif primary == 'productive_output':\n    answer = 'A'\nelif primary == 'share_value':\n    answer = 'B'\nelif primary == 'water_use_efficiency':\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': 'Primary stacked metric is the first y_axis_fields entry in raw_field_roles (matches field_mapping y_field).',
    },
    {
        'id': 'stacked_area_09_q06',
        'level': 'L1',
        'question_type': 'rank_query',
        'question': "What is the rank of 'reseeded_fields' when crop blocks are ordered by mean productive_output in ascending order? (Rank 1 is lowest.) Answer as an integer.",
        'solution_code': "rank_list = ds['group_rank_by_mean_y_asc']\nrank = rank_list.index('reseeded_fields') + 1\nanswer = rank",
        'solution_note': 'The group_rank_by_mean_y_asc list orders crop blocks from lowest to highest mean productive_output.',
    },
    {
        'id': 'stacked_area_09_q07',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': "For the 'pulses' crop block, what is the mean water_use_efficiency over week_index 101 through 108 inclusive? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "vals = [float(r.get('water_use_efficiency') or 0) for r in ds.get('_records', []) if str(r.get('crop_block') or '') == 'pulses' and 101 <= int(float(r.get('week_index') or 0)) <= 108]\nmean_value = sum(vals) / len(vals) if vals else 0.0\nanswer = round(mean_value, 4)",
        'solution_note': 'Use the eight pulses records for weeks 101-108 and average water_use_efficiency.',
    },
    {
        'id': 'stacked_area_09_q08',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': "Over week_index 1 through 4 inclusive, what is the mean productive_output for 'greenhouse_vines' minus the mean productive_output for 'orchard'? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "records = ds.get('_records', [])\ngreenhouse = [float(r.get('productive_output') or 0) for r in records if str(r.get('crop_block') or '') == 'greenhouse_vines' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\norchard = [float(r.get('productive_output') or 0) for r in records if str(r.get('crop_block') or '') == 'orchard' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\nmean_greenhouse = sum(greenhouse) / len(greenhouse) if greenhouse else 0.0\nmean_orchard = sum(orchard) / len(orchard) if orchard else 0.0\nanswer = round(mean_greenhouse - mean_orchard, 4)",
        'solution_note': 'Average productive_output for each named crop block in weeks 1-4, then subtract orchard from greenhouse_vines.',
    },
    {
        'id': 'stacked_area_09_q09',
        'level': 'L2',
        'question_type': 'trend_direction',
        'question': 'For the pulses series at week_index values 1 through 5 inclusive, what is the Pearson correlation coefficient between week_index and productive_output? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "records = ds.get('_records', [])\nfr = ds.get('raw_field_roles') or {}\ngroup_field = fr.get('group_by_field') or fr.get('group') or ''\nrows = [r for r in records if (not group_field or str(r.get(group_field) or '') == 'pulses') and 1 <= int(float(r.get('week_index') or 0)) <= 5]\nxs = [float(r.get('week_index') or 0) for r in rows]\nys = [float(r.get('productive_output') or 0) for r in rows]\nmx = sum(xs) / len(xs) if xs else 0.0\nmy = sum(ys) / len(ys) if ys else 0.0\nden = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\nanswer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0",
        'solution_note': 'Use exactly the five named week_index points 1?5 in the pulses series.',
    },
    {
        'id': 'stacked_area_09_q10',
        'level': 'L2',
        'question_type': 'outlier_identification',
        'question': 'How many crop blocks have a standard deviation of productive_output greater than 3000? Answer as an integer.',
        'solution_code': "count = 0\nfor crop, std_val in ds['group_std_y'].items():\n    if std_val > 3000:\n        count += 1\nanswer = count",
        'solution_note': 'Iterating through group_std_y counts how many crop blocks exceed the 3000 std threshold.',
    },
    {
        'id': 'stacked_area_09_q11',
        'level': 'L2',
        'question_type': 'pattern_synthesis',
        'question': 'Which crop block shows a negative trend in productive_output over time? (A) pulses (B) greenhouse_vines (C) orchard (D) leafy_greens. Answer with the option letter only.',
        'solution_code': "negative_crops = [crop for crop, direction in ds['subgroup_slope_direction'].items() if direction == 'negative']\nif 'orchard' in negative_crops:\n    answer = 'C'\nelif 'pulses' in negative_crops:\n    answer = 'A'\nelif 'greenhouse_vines' in negative_crops:\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The subgroup_slope_direction indicates 'orchard' has a negative trend, while others are positive or high_variance.",
    },
    {
        'id': 'stacked_area_09_q12',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': 'When comparing water_use_efficiency means, which crop block ranks lowest? (A) fallow_rotation (B) cover_crops (C) reseeded_fields (D) leafy_greens. Answer with the option letter only.',
        'solution_code': "rank_asc = ds['multi_y_stats']['water_use_efficiency']['group_rank_asc']\nlowest = rank_asc[0]\nif lowest == 'fallow_rotation':\n    answer = 'A'\nelif lowest == 'cover_crops':\n    answer = 'B'\nelif lowest == 'reseeded_fields':\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': 'The group_rank_asc for water_use_efficiency lists crop blocks from lowest to highest mean efficiency.',
    },
    {
        'id': 'stacked_area_09_q13',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "The title states 'Farm Water Use Efficiency Improving in Total While One Crop Regime Stays Weak'. Is 'reseeded_fields' the crop regime that stays weak? (A) Yes (B) No (C) Cannot be determined (D) Depends on the metric. Answer with the option letter only.",
        'solution_code': "rows=ds.get('_records',[]); crops={str(r.get('crop_block') or '') for r in rows}\ndef avg(c):\n g=[r for r in rows if str(r.get('crop_block') or '')==c]; return sum(float(r.get('water_use_efficiency') or 0) for r in g)/len(g) if g else float('inf')\nanswer='A' if crops and min(crops,key=avg)=='reseeded_fields' else ('B' if crops else 'C')",
        'solution_note': 'Trap: The aggregate improvement masks that reseeded_fields is indeed the weakest in both share and output, confirming the claim.',
    },
    {
        'id': 'stacked_area_09_q14',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': "In the absolute view, 'orchard' appears dominant throughout. Does 'greenhouse_vines' surpass 'orchard' in normalized share_value by week 100? (A) Yes (B) No (C) Cannot be determined (D) Only in some weeks. Answer with the option letter only.",
        'solution_code': "rows = [r for r in ds.get('_records', []) if int(r.get('week_index') or 0) == 100]\ngreenhouse = next((float(r.get('share_value') or 0) for r in rows if str(r.get('crop_block')) == 'greenhouse_vines'), None)\norchard = next((float(r.get('share_value') or 0) for r in rows if str(r.get('crop_block')) == 'orchard'), None)\nanswer = 'A' if greenhouse is not None and orchard is not None and greenhouse > orchard else ('B' if greenhouse is not None and orchard is not None else 'C')",
        'solution_note': 'Trap: The absolute view suggests orchard dominance, but normalized share shows greenhouse_vines exceeds orchard (0.2281 > 0.2165), revealing a reversal.',
    },
    {
        'id': 'stacked_area_09_q15',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': 'Is reseeded_fields productive_output at week_index 156 higher than at week_index 1? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "vals = {int(float(r.get('week_index') or 0)): float(r.get('productive_output') or 0) for r in ds.get('_records', []) if str(r.get('crop_block')) == 'reseeded_fields' and int(float(r.get('week_index') or 0)) in {1, 156}}\nif 1 not in vals or 156 not in vals:\n    answer = 'D'\nelif vals[156] > vals[1]:\n    answer = 'A'\nelif vals[156] < vals[1]:\n    answer = 'B'\nelse:\n    answer = 'C'",
        'solution_note': 'Only the two reseeded_fields tooltip values at the explicitly visible endpoints are compared.',
    },
    {
        'id': 'stacked_area_09_q16',
        'level': 'L3',
        'question_type': 'masking_effect_discovery',
        'question': 'Do crop blocks differ by more than 0.1 in mean water_use_efficiency change from weeks 1-51 to weeks 90-156? (A) Yes (B) No (C) Cannot be determined (D) Only during recovery phases. Answer with the option letter only.',
        'solution_code': "rows=ds.get('_records',[]); crops={r.get('crop_block') for r in rows}\ndef avg(c,lo,hi):\n g=[r for r in rows if r.get('crop_block')==c and lo<=int(float(r.get('week_index') or 0))<=hi]; return sum(float(r.get('water_use_efficiency') or 0) for r in g)/len(g) if g else 0\nd=[avg(c,90,156)-avg(c,1,51) for c in crops]\nanswer='B' if d and max(d)-min(d)>.1 else 'A'",
        'solution_note': 'Trap: The aggregate efficiency gain is masked by internal redistribution; only resilient crops improve while reseeded_fields stays weak.',
    },
    {
        'id': 'stacked_area_09_q17',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': "Over week_index 1 through 4 inclusive, what is the mean share_value for 'greenhouse_vines' divided by the mean share_value for 'reseeded_fields'? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "records = ds.get('_records', [])\ngreenhouse = [float(r.get('share_value') or 0) for r in records if str(r.get('crop_block') or '') == 'greenhouse_vines' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\nreseeded = [float(r.get('share_value') or 0) for r in records if str(r.get('crop_block') or '') == 'reseeded_fields' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\nmean_greenhouse = sum(greenhouse) / len(greenhouse) if greenhouse else 0.0\nmean_reseeded = sum(reseeded) / len(reseeded) if reseeded else 0.0\nanswer = round(mean_greenhouse / mean_reseeded, 4) if mean_reseeded else 0.0",
        'solution_note': 'Average share_value for each named crop block in weeks 1-4, then divide greenhouse_vines by reseeded_fields.',
    },
    {
        'id': 'stacked_area_09_q18',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': "Over week_index 1 through 4 inclusive, by how many percentage points does the mean share_value for 'pulses' exceed the mean share_value for 'leafy_greens'? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "records = ds.get('_records', [])\npulses = [float(r.get('share_value') or 0) for r in records if str(r.get('crop_block') or '') == 'pulses' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\nleafy = [float(r.get('share_value') or 0) for r in records if str(r.get('crop_block') or '') == 'leafy_greens' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\nmean_pulses = sum(pulses) / len(pulses) if pulses else 0.0\nmean_leafy = sum(leafy) / len(leafy) if leafy else 0.0\nanswer = round((mean_pulses - mean_leafy) * 100, 4)",
        'solution_note': 'Average share_value for each named crop block in weeks 1-4, subtract leafy_greens from pulses, and convert the proportion difference to percentage points.',
    },
    {
        'id': 'stacked_area_09_q19',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "After the salinity event (week 52+), does 'reseeded_fields' recover to at least 10% mean share_value? (A) Yes (B) No (C) Cannot be determined (D) Only temporarily. Answer with the option letter only.",
        'solution_code': "values = [float(r.get('share_value') or 0) for r in ds.get('_records', []) if str(r.get('crop_block')) == 'reseeded_fields' and int(r.get('week_index') or 0) >= 52]\nmean_share = sum(values) / len(values) if values else None\nanswer = 'A' if mean_share is not None and mean_share >= 0.10 else ('B' if mean_share is not None else 'C')",
        'solution_note': 'Trap: The mean share_value for reseeded_fields is 0.0747 (<10%), confirming it never recovers despite total system growth.',
    },
    {
        'id': 'stacked_area_09_q20',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': 'At week_index 156 in the share_value view, what is the rank of reseeded_fields? (A) 1st (B) 2nd (C) 3rd (D) 4th or lower. Answer with the option letter only.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('week_index') or 0)) == 156]\nranked = sorted(rows, key=lambda r: (-float(r.get('share_value') or 0), str(r.get('crop_block') or '')))\nrank = next((i + 1 for i, r in enumerate(ranked) if str(r.get('crop_block')) == 'reseeded_fields'), 0)\nanswer = 'A' if rank == 1 else ('B' if rank == 2 else ('C' if rank == 3 else 'D'))",
        'solution_note': 'The week_index 156 share_value tooltip shows all crop-block values needed to rank reseeded_fields; no growth-phase label is used.',
    },
]


def _median(v: List[float]) -> float:
    s = sorted(v)
    n = len(s)
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _std(v: List[float]) -> float:
    if len(v) < 2:
        return 0.0
    m = sum(v) / len(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))


def _pearson(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx * dy == 0:
        return 0.0
    return num / (dx * dy)


def _p90(vals: List[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    idx = min(max(int(round(0.9 * (n - 1))), 0), n - 1)
    return float(s[idx])


def _core_ds(
    data: Dict[str, Any],
    records: List[Dict[str, Any]],
    *,
    theme_slug: str,
    chart_type: str,
    stage_field: str,
    default_x: str,
    default_group: str,
    default_y_fields: List[str],
) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    x_field = str(fr.get("x_axis_field") or default_x)
    group_field = str(fr.get("group_by_field") or default_group)
    y_fields_cfg = fr.get("y_axis_fields") or default_y_fields
    if not isinstance(y_fields_cfg, list):
        y_fields_cfg = list(default_y_fields)
    y_fields_ordered = [str(y) for y in y_fields_cfg if y]
    if not y_fields_ordered:
        y_fields_ordered = [str(y) for y in default_y_fields]
    y_field = str(y_fields_ordered[0])
    # Union with default_y_fields so multi_y_stats always exposes PO / share / WUE for QA oracles.
    multi_y_keys = list(dict.fromkeys(y_fields_ordered + [str(y) for y in default_y_fields]))

    all_y: List[float] = []
    group_vals: Dict[str, List[float]] = {}
    stage_counts: Dict[str, int] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        yv = float(r.get(y_field) or 0)
        all_y.append(yv)
        if g:
            group_vals.setdefault(g, []).append(yv)
        st = str(r.get(stage_field, ""))
        if st:
            stage_counts[st] = stage_counts.get(st, 0) + 1

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = sorted(group_mean, key=group_mean.get, reverse=True)

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r[y_field]) for r in records if str(r.get(group_field)) == g]
        pr = _pearson(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    multi_y_stats: Dict[str, Any] = {}
    for yf in multi_y_keys:
        yf = str(yf)
        gv: Dict[str, List[float]] = {}
        for r in records:
            g2 = str(r.get(group_field, ""))
            if g2:
                gv.setdefault(g2, []).append(float(r.get(yf) or 0))
        gm = {g: sum(v) / len(v) for g, v in gv.items()}
        all_yf = [float(r.get(yf) or 0) for r in records]
        rr_asc = sorted(gm, key=gm.get)
        multi_y_stats[yf] = {
            "group_mean": gm,
            "group_rank_asc": rr_asc,
            "group_rank_desc": sorted(gm, key=gm.get, reverse=True),
            "median": _median(all_yf) if all_yf else 0.0,
            "max": max(all_yf) if all_yf else 0.0,
        }

    raw_field_roles: Dict[str, Any] = dict(fr)
    raw_field_roles.setdefault("x_axis_field", x_field)
    raw_field_roles.setdefault("group_by_field", group_field)
    raw_field_roles.setdefault("y_axis_fields", y_fields_ordered)

    return {
        "_records": records,
        "raw_field_roles": raw_field_roles,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": sum(all_y) / len(all_y) if all_y else 0,
            "median": _median(all_y) if all_y else 0,
            "p90": _p90(all_y),
        },
        "group_mean_y": group_mean,
        "group_counts": {g: len(v) for g, v in group_vals.items()},
        "group_median_y": {g: _median(v) for g, v in group_vals.items()},
        "group_min_y": {g: min(v) for g, v in group_vals.items()},
        "group_max_y": {g: max(v) for g, v in group_vals.items()},
        "group_std_y": {g: _std(v) for g, v in group_vals.items()},
        "group_rank_by_mean_y_asc": rank_asc,
        "group_rank_by_mean_y_desc": rank_desc,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", chart_type),
        "theme_id": data.get("theme_id", theme_slug),
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "multi_y_stats": multi_y_stats,
    }



def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    ds = _core_ds(
        data,
        records,
        theme_slug="stacked_area_09",
        chart_type="stacked_area",
        stage_field="growth_phase",
        default_x="week_index",
        default_group="crop_block",
        default_y_fields=["productive_output", "share_value", "water_use_efficiency"],
    )
    ds["applied_mechanisms"] = data.get("applied_mechanisms") or []
    return ds


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


def _resolve_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    pl = data.get("payload") or {}
    rec = pl.get("records")
    if isinstance(rec, list):
        return rec
    if isinstance(data.get("records"), list):
        return data["records"]
    return []


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    sid = str(data.get("seed_id") or "")
    return f"Stacked Area ({THEME_SLUG}) {sid}".strip()


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": data.get("field_roles") or {},
        "layout": layout,
        "story_metadata": data.get("story_metadata") or {},
        "variation_profile": data.get("variation_profile") or {},
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "title": data.get("title"),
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


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly; legend key count unchanged (all names present)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "math": math}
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
    desc = (
        f"Stacked area chart: {n} records; theme {THEME_SLUG}; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or f"{THEME_SLUG}_instance",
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
    }


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    metric = rng.choice(METRIC_OPTIONS)
    view = rng.choice(VIEW_OPTIONS)
    cfg["active_controls"] = {"metric": metric, "view": view}
    cfg["metric_field"] = metric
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
        return False, f"no records in {data_path.name}"

    title = pick_title(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = _resolve_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
    else:
        pkg = {"chart_type": data.get("chart_type", CHART_TYPE)}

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

    if not overwrite and any(Path(t).exists() for t, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        Path(fp).write_text(content, encoding="utf-8")

    return True, f"{stem} (4 files)"


def find_data_files(data_path: Optional[Path]) -> List[Path]:
    if data_path and data_path.exists():
        if data_path.is_file() and data_path.suffix.lower() == ".json" and _is_instance_data_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="stacked_area_09: inject template -> outputs/dataset")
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
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
