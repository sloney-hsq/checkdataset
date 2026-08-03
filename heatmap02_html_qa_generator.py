#!/usr/bin/env python3
"""
heatmap02：数据 JSON -> heatmap02_template.html 注入 -> outputs/dataset（HTML + QA JSON）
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
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "heatmap02_template.html"
PACKAGE_NAME = "zzz_heatmap_02_package_re.json"
THEME_JSON_NAME = "zzz_heatmap_02_theme.json"
CHART_TYPE = "heatmap"
THEME_SLUG = "heatmap02"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道；_QA_POOL_EMBED 为源，_QA_JSON_EMBED_STR 供与 heatmap02_qa.json 同步
# ---------------------------------------------------------------------------
_QA_POOL_EMBED: List[Dict[str, Any]] = [
    {
        "id": "heatmap02_q01",
        "level": "L0",
        "question_type": "chart_type_identification",
        "question": "What type of chart is displayed? (A) Bar chart (B) Line chart (C) Heatmap (D) Scatter plot.",
        "solution_code": """chart_type = pkg.get('chart_type', 'heatmap')
if chart_type == 'heatmap':
    answer = 'C'
elif chart_type == 'bar':
    answer = 'A'
elif chart_type == 'line':
    answer = 'B'
else:
    answer = 'D'""",
        "solution_note": "The chart type is explicitly defined as heatmap in the package specification.",
    },
    {
        "id": "heatmap02_q02",
        "level": "L0",
        "question_type": "encoding_channel_lookup",
        "question": "Which field determines the color intensity in the heatmap? (A) shipment_volume (B) spoilage_rate (C) normalized_spoilage_index (D) chamber_profile.",
        "solution_code": """value_field = ds['raw_field_roles']['value']
if value_field == 'spoilage_rate':
    answer = 'B'
elif value_field == 'normalized_spoilage_index':
    answer = 'C'
elif value_field == 'shipment_volume':
    answer = 'A'
else:
    answer = 'D'""",
        "solution_note": "The value role in raw_field_roles maps to the active color metric.",
    },
    {
        "id": "heatmap02_q03",
        "level": "L1",
        "question_type": "proportion_calculation",
        "question": "For leaf_lettuce in chamber_01 through chamber_10, what proportion of the total shipment_volume comes from chamber_01 through chamber_05? Answer as a decimal rounded to 3 places.",
        "solution_code": """chambers = {f'chamber_{i:02d}' for i in range(1, 11)}
first_half = {f'chamber_{i:02d}' for i in range(1, 6)}
rows = [r for r in ds.get('_records', []) if str(r.get('produce_type')) == 'leaf_lettuce' and str(r.get('storage_chamber')) in chambers]
total = sum(float(r.get('shipment_volume') or 0) for r in rows)
numerator = sum(float(r.get('shipment_volume') or 0) for r in rows if str(r.get('storage_chamber')) in first_half)
answer = round(numerator / total, 3) if total else 0.0""",
        "solution_note": "Exactly ten named heatmap cells are used. Each tooltip identifies the produce and chamber and shows Shipment kg.",
    },
    {
        "id": "heatmap02_q04",
        "level": "L1",
        "question_type": "count_or_existence",
        "question": "How many distinct produce types are present in the dataset? Answer as an integer.",
        "solution_code": """produce_types = ds['group_counts']
answer = len(produce_types)""",
        "solution_note": "The group_counts dictionary contains one entry per produce type; its length gives the count.",
    },
    {
        "id": "heatmap02_q05",
        "level": "L1",
        "question_type": "value_retrieval",
        "question": "For the produce row with the lowest row-average spoilage_rate (tie-break: lexicographically smallest produce name), what is the spoilage value in the lexicographically smallest storage_chamber column? Use the chart value field from raw_field_roles.",
        "solution_code": """from collections import defaultdict
records = ds.get('_records', [])
xf = ds['field_mapping']['x_field']
yf = ds['field_mapping']['y_field']
vf = ds['raw_field_roles']['value']
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not gm_s or not records:
    answer = 0.0
else:
    pmin = min(gm_s.keys(), key=lambda p: (gm_s[p], p))
    chambers = sorted({str(r.get(xf) or '') for r in records if r.get(xf)})
    ch0 = chambers[0] if chambers else ''
    answer = 0.0
    for r in records:
        if str(r.get(yf) or '') == pmin and str(r.get(xf) or '') == ch0:
            answer = round(float(r.get(vf) or 0), 4)
            break""",
        "solution_note": "One cell lookup: argmin row mean then min column id.",
    },
    {
        "id": "heatmap02_q06",
        "level": "L1",
        "question_type": "proportion_calculation",
        "question": "For leaf_lettuce in chamber_01 through chamber_10, what proportion of the total shipment_volume comes from cells whose tooltip shows the pickup delay band delayed_2day? Answer as a decimal rounded to 3 places.",
        "solution_code": """chambers = {f'chamber_{i:02d}' for i in range(1, 11)}
rows = [r for r in ds.get('_records', []) if str(r.get('produce_type')) == 'leaf_lettuce' and str(r.get('storage_chamber')) in chambers]
total = sum(float(r.get('shipment_volume') or 0) for r in rows)
numerator = sum(float(r.get('shipment_volume') or 0) for r in rows if str(r.get('pickup_delay_band')) == 'delayed_2day')
answer = round(numerator / total, 3) if total else 0.0""",
        "solution_note": "Exactly ten named cells are used; the tooltip shows both Shipment kg and the pickup-delay label.",
    },
    {
        "id": "heatmap02_q07",
        "level": "L2",
        "question_type": "window_analysis",
        "question": "Consider exactly eight cells: the two produce types with the lowest row-average spoilage_rate (tie-break: lexicographically smaller name ranks earlier) crossed with all storage_chamber columns whose chamber_profile is tied for the highest frequency in stage_counts (tie-break: lexicographically smallest profile name). What is the mean spoilage_rate over those eight cells?",
        "solution_code": """from collections import defaultdict
records = ds.get('_records', [])
sc = ds['stage_counts']
yf = ds['field_mapping']['y_field']
cf = str((ds.get('chart_config') or {}).get('filter_field') or 'chamber_profile')
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not records or not sc or len(gm_s) < 2:
    answer = 0.0
else:
    mx = max(sc.values())
    prof = sorted(k for k, v in sc.items() if v == mx)[0]
    prods = sorted(gm_s.keys(), key=lambda p: (gm_s[p], p))[:2]
    filt = [
        r
        for r in records
        if str(r.get(yf) or '') in prods and str(r.get(cf) or '') == prof
    ]
    if len(filt) != 8:
        answer = 0.0
    else:
        answer = round(sum(float(r.get('spoilage_rate') or 0) for r in filt) / 8.0, 4)""",
        "solution_note": "2 lowest-mean rows x 4 chambers in the modal profile => 8 cells.",
    },
    {
        "id": "heatmap02_q08",
        "level": "L2",
        "question_type": "cross_entity_comparison",
        "question": "Comparing row-average spoilage_rate across all produce types: (A) The largest row average is strictly greater than the smallest. (B) The largest and smallest row averages are equal (including the case of a single produce row). (C) Exactly one produce type exists in the matrix. (D) Cannot be determined.",
        "solution_code": """records = ds.get('_records', [])
yf = ds['field_mapping']['y_field']
from collections import defaultdict
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not gm_s:
    answer = 'D'
elif len(gm_s) == 1:
    answer = 'C'
else:
    mxv = max(gm_s.values())
    mnv = min(gm_s.values())
    answer = 'A' if mxv > mnv else 'B'""",
        "solution_note": "Visual-style global spread check via group_mean_y extrema.",
    },
    {
        "id": "heatmap02_q09",
        "level": "L2",
        "question_type": "outlier_identification",
        "question": "How many distinct storage_chamber columns contain at least one cell where the active chart value field (raw_field_roles.value) is strictly above 40.0? Answer as an integer.",
        "solution_code": """records = ds.get('_records', [])
xf = ds['field_mapping']['x_field']
vf = ds['raw_field_roles']['value']
high = set()
for r in records:
    if float(r.get(vf) or 0) > 40.0:
        high.add(r.get(xf))
answer = len(high)""",
        "solution_note": "Distinct x categories with any cell above threshold on the encoded value metric.",
    },
    {
        "id": "heatmap02_q10",
        "level": "L2",
        "question_type": "pattern_synthesis",
        "question": "Across potato in chamber_01 through chamber_10 only, what is the total shipment_volume from cells whose spoilage_rate is above 35.0? Answer as an integer.",
        "solution_code": """chambers = {f'chamber_{i:02d}' for i in range(1, 11)}
rows = [r for r in ds.get('_records', []) if str(r.get('produce_type')) == 'potato' and str(r.get('storage_chamber')) in chambers]
answer = sum(int(r.get('shipment_volume') or 0) for r in rows if float(r.get('spoilage_rate') or 0) > 35.0)""",
        "solution_note": "At most ten named potato cells are inspected; each tooltip shows both spoilage rate and Shipment kg.",
    },
    {
        "id": "heatmap02_q11",
        "level": "L2",
        "question_type": "trend_direction",
        "question": "Take the produce type with the lowest row-average spoilage_rate (tie-break: lexicographically smaller name). Among the eight lexicographically smallest storage_chamber columns, how many cells for that produce type have the active chart value (raw_field_roles.value) strictly greater than 30.0? Answer as an integer.",
        "solution_code": """from collections import defaultdict
records = ds.get('_records', [])
xf = ds['field_mapping']['x_field']
yf = ds['field_mapping']['y_field']
vf = ds['raw_field_roles']['value']
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not gm_s or not records:
    answer = 0
else:
    pmin = min(gm_s.keys(), key=lambda p: (gm_s[p], p))
    chambers = sorted({str(r.get(xf) or '') for r in records if r.get(xf)})
    ch8 = set(chambers[:8])
    answer = sum(
        1
        for r in records
        if str(r.get(yf) or '') == pmin
        and str(r.get(xf) or '') in ch8
        and float(r.get(vf) or 0) > 30.0
    )""",
        "solution_note": "Count high-value cells (>30) on the lowest-mean row within eight lexicographically smallest chambers (≤8 reads).",
    },
    {
        "id": "heatmap02_q12",
        "level": "L2",
        "question_type": "cross_entity_comparison",
        "question": "Label (A)-(D) as the four produce types with the lowest row-average spoilage_rate, ordered from lowest mean to fourth-lowest (tie-break: lexicographically smaller name is earlier). Among those labels, only considering cells whose chamber_profile is tied for the highest stage_counts frequency (tie-break: lexicographically smallest profile name), which label attains the highest single-cell value of the active chart metric (raw_field_roles.value)? (A) first (B) second (C) third (D) fourth in that ordered list. Ties on the max value: choose the smallest option letter.",
        "solution_code": """from collections import defaultdict
records = ds.get('_records', [])
sc = ds['stage_counts']
yf = ds['field_mapping']['y_field']
vf = ds['raw_field_roles']['value']
cf = str((ds.get('chart_config') or {}).get('filter_field') or 'chamber_profile')
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not records or not sc or len(gm_s) < 4:
    answer = 'D'
else:
    mx = max(sc.values())
    prof = sorted(k for k, v in sc.items() if v == mx)[0]
    four = sorted(gm_s.keys(), key=lambda p: (gm_s[p], p))[:4]
    letter = {four[i]: chr(65 + i) for i in range(4)}
    best_r = -1.0
    best_letters = []
    for r in records:
        if str(r.get(cf) or '') != prof:
            continue
        p = str(r.get(yf) or '')
        if p not in letter:
            continue
        v = float(r.get(vf) or 0)
        if v > best_r + 1e-12:
            best_r = v
            best_letters = [letter[p]]
        elif abs(v - best_r) <= 1e-12:
            best_letters.append(letter[p])
    answer = min(set(best_letters)) if best_letters else 'D'""",
        "solution_note": "Argmax over 4 lowest-mean rows on modal profile only; active value field.",
    },
    {
        "id": "heatmap02_q13",
        "level": "L3",
        "question_type": "claim_verification",
        "question": "Let P be the modal chamber_profile (tie-break: lexicographically smallest name among those tied for max stage_counts). Let L2 be the two produce types with the lowest row-mean spoilage (tie-break: lexicographically smaller name ranks earlier) and H2 the two with the highest row-mean spoilage (same tie-break). Restrict to cells with chamber_profile==P. Let k be the number of distinct storage_chamber labels that carry profile P (standard 28×32 grid: k is 3 or 4, so 2*k is 6–8 cells per side, within the hover budget). Compare the mean active chart value (raw_field_roles.value) over the 2*k cells from L2 versus the mean over the 2*k cells from H2. (A) L2 mean is strictly lower than H2 mean (B) L2 mean is strictly greater than H2 mean (C) The two means are equal (D) Cannot be determined.",
        "solution_code": """from collections import defaultdict
records = ds.get('_records', [])
sc = ds['stage_counts']
yf = ds['field_mapping']['y_field']
vf = ds['raw_field_roles']['value']
cf = str((ds.get('chart_config') or {}).get('filter_field') or 'chamber_profile')
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not records or not sc or len(gm_s) < 4:
    answer = 'D'
else:
    mx = max(sc.values())
    prof = sorted(k for k, v in sc.items() if v == mx)[0]
    asc = sorted(gm_s.keys(), key=lambda p: (gm_s[p], p))
    low2 = set(asc[:2])
    high2 = set(asc[-2:])
    block_l = [
        float(r.get(vf) or 0)
        for r in records
        if str(r.get(cf) or '') == prof and str(r.get(yf) or '') in low2
    ]
    block_h = [
        float(r.get(vf) or 0)
        for r in records
        if str(r.get(cf) or '') == prof and str(r.get(yf) or '') in high2
    ]
    if not block_l or not block_h or len(block_l) != len(block_h):
        answer = 'D'
    elif not (6 <= len(block_l) <= 8):
        answer = 'D'
    else:
        avg_l = sum(block_l) / len(block_l)
        avg_h = sum(block_h) / len(block_h)
        if abs(avg_l - avg_h) < 1e-12:
            answer = 'C'
        elif avg_l < avg_h:
            answer = 'A'
        else:
            answer = 'B'""",
        "solution_note": "2*n cells per side with n chambers carrying modal profile; n in 6–10 for the 28x32 generator; active value field.",
    },
    {
        "id": "heatmap02_q14",
        "level": "L3",
        "question_type": "reversal_detection",
        "question": "Parse the two chamber numeric suffixes in the hidden_block range ({hidden_block}) and restrict to those storage_chamber labels in the inclusive suffix range (eight columns when the story uses a standard band). Label (A)-(D) as the four produce types with the highest row-average spoilage_rate, ordered from highest mean to fourth-highest (tie-break: lexicographically smaller name is earlier). Which label reaches the highest single-cell spoilage_rate within that chamber window (using the active value field from raw_field_roles)? Ties on the max value: choose the smallest option letter.",
        "solution_code": """import re
from collections import defaultdict
records = ds.get('_records', [])
xf = ds['field_mapping']['x_field']
yf = ds['field_mapping']['y_field']
vf = ds['raw_field_roles']['value']
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
hb = str((ds.get('story_metadata') or {}).get('hidden_block', ''))
nums = [int(x) for x in re.findall(r'\\b(\\d{1,3})\\b', hb)]
if len(nums) < 2 or not records or len(gm_s) < 4:
    answer = 'D'
else:
    lo, hi = sorted(nums[:2])
    block_chambers = {f'chamber_{i:02d}' for i in range(lo, hi + 1)}
    four = sorted(gm_s.keys(), key=lambda p: (-gm_s[p], p))[:4]
    if len(four) < 4:
        answer = 'D'
    else:
        letter = {four[i]: chr(65 + i) for i in range(4)}
        best_r = -1.0
        best_letters = []
        for r in records:
            if str(r.get(xf) or '') not in block_chambers:
                continue
            p = str(r.get(yf) or '')
            if p not in letter:
                continue
            v = float(r.get(vf) or 0)
            if v > best_r + 1e-12:
                best_r = v
                best_letters = [letter[p]]
            elif abs(v - best_r) <= 1e-12:
                best_letters.append(letter[p])
        answer = min(set(best_letters)) if best_letters else 'D'""",
        "solution_note": "Chamber band from story_metadata.hidden_block; argmax uses active value field.",
    },
    {
        "id": "heatmap02_q15",
        "level": "L3",
        "question_type": "masking_effect_discovery",
        "question": "Does the default unsorted column arrangement hide a structural spoilage pattern that becomes visible only after reordering by chamber_profile? (A) Yes (B) No (C) The pattern is visible in both views (D) Reordering destroys the pattern.",
        "solution_code": """mechanisms = ds.get('applied_mechanisms', [])
if 'ordering_sensitive_visibility' in mechanisms:
    answer = 'A'
else:
    answer = 'B'""",
        "solution_note": "ordering_sensitive_visibility in applied_mechanisms implies hidden-until-reorder.",
    },
    {
        "id": "heatmap02_q16",
        "level": "L3",
        "question_type": "structural_trap",
        "question": "Per the hotspot_profile ({hotspot_profile}), is elevated spoilage best described as isolated pockets, a contiguous block, scattered highs, or uniform? (A) Isolated chambers (B) Contiguous block after reordering (C) Random distribution (D) Uniform across all chambers.",
        "solution_code": """hotspot = ds['story_metadata'].get('hotspot_profile')
if hotspot == 'solid_block':
    answer = 'B'
elif hotspot == 'split_block':
    answer = 'A'
elif hotspot == 'scattered_high':
    answer = 'C'
else:
    answer = 'D'""",
        "solution_note": "Wording aligned with story_metadata hotspot_profile; no hardcoded produce names.",
    },
    {
        "id": "heatmap02_q17",
        "level": "L3",
        "question_type": "multi_step_derivation",
        "question": "For the produce row with the lowest row-average spoilage_rate (tie-break: lexicographically smallest name), what is the mean active chart value (raw_field_roles.value) over exactly the eight lexicographically smallest storage_chamber labels present in the data?",
        "solution_code": """from collections import defaultdict
records = ds.get('_records', [])
xf = ds['field_mapping']['x_field']
yf = ds['field_mapping']['y_field']
vf = ds['raw_field_roles']['value']
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not records or not gm_s:
    answer = 0.0
else:
    pmin = min(gm_s.keys(), key=lambda p: (gm_s[p], p))
    chambers = sorted({str(r.get(xf) or '') for r in records if r.get(xf)})
    ch8 = set(chambers[:8])
    filt = [r for r in records if str(r.get(yf) or '') == pmin and str(r.get(xf) or '') in ch8]
    if len(filt) != 8:
        answer = 0.0
    else:
        answer = round(sum(float(r.get(vf) or 0) for r in filt) / len(filt), 4)""",
        "solution_note": "Eight explicit chambers (lexicographic minima); uses active value field.",
    },
    {
        "id": "heatmap02_q18",
        "level": "L3",
        "question_type": "multi_step_derivation",
        "question": "Parse the two chamber numeric suffixes in the hidden_block range ({hidden_block}) and restrict to that inclusive storage_chamber band. For the produce row with the lowest row-average spoilage_rate (tie-break: lexicographically smallest name), how many cells in that band have the active chart value (raw_field_roles.value) strictly greater than 35.0? Answer as an integer.",
        "solution_code": """import re
from collections import defaultdict
records = ds.get('_records', [])
xf = ds['field_mapping']['x_field']
yf = ds['field_mapping']['y_field']
vf = ds['raw_field_roles']['value']
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
hb = str((ds.get('story_metadata') or {}).get('hidden_block', ''))
nums = [int(x) for x in re.findall(r'\\b(\\d{1,3})\\b', hb)]
if len(nums) < 2 or not gm_s:
    answer = 0
else:
    lo, hi = sorted(nums[:2])
    block = {f'chamber_{i:02d}' for i in range(lo, hi + 1)}
    pmin = min(gm_s.keys(), key=lambda p: (gm_s[p], p))
    answer = sum(
        1
        for r in records
        if str(r.get(xf) or '') in block
        and str(r.get(yf) or '') == pmin
        and float(r.get(vf) or 0) > 35.0
    )""",
        "solution_note": "Band from story_metadata; at most eight reads on one row; active value field.",
    },
    {
        "id": "heatmap02_q19",
        "level": "L3",
        "question_type": "claim_verification",
        "question": "Let R2 be the two produce types with the lowest row-mean spoilage_rate (tie-break: lexicographically smaller name ranks earlier). Compare the mean normalized_spoilage_index over all cells belonging to R2 whose chamber_profile equals the most frequent stage_counts category (tie-break: lexicographically smallest profile name among ties) versus the mean over all cells belonging to R2 whose chamber_profile equals the least frequent category (tie-break: lexicographically smallest among ties). In the standard 28×32 grid each pool has 2*k cells where k is the number of chambers carrying that profile (typically 6–8 values per pool). (A) Mean is strictly higher on the most-frequent profile cells (B) The two means are equal (C) Mean is strictly lower on the most-frequent profile cells (D) Cannot be determined.",
        "solution_code": """from collections import defaultdict
records = ds.get('_records', [])
sc = ds['stage_counts']
yf = ds['field_mapping']['y_field']
cf = str((ds.get('chart_config') or {}).get('filter_field') or 'chamber_profile')
_g = defaultdict(list)
for _r in records:
    _k = str(_r.get(yf) or '')
    if _k:
        _g[_k].append(float(_r.get('spoilage_rate') or 0))
gm_s = {k: sum(v) / len(v) for k, v in _g.items()}
if not records or not sc or len(gm_s) < 2:
    answer = 'D'
else:
    asc = sorted(gm_s.keys(), key=lambda p: (gm_s[p], p))
    r2 = set(asc[:2])
    mx = max(sc.values())
    mn = min(sc.values())
    prof_hi = sorted(k for k, v in sc.items() if v == mx)[0]
    prof_lo = sorted(k for k, v in sc.items() if v == mn)[0]

    def _vals(prof):
        out = []
        for r in records:
            if str(r.get(yf) or '') not in r2:
                continue
            if str(r.get(cf) or '') != prof:
                continue
            v = r.get('normalized_spoilage_index')
            if v is None:
                continue
            out.append(float(v))
        return out

    va = _vals(prof_hi)
    vb = _vals(prof_lo)
    if not va or not vb or not (6 <= len(va) <= 10) or not (6 <= len(vb) <= 10):
        answer = 'D'
    else:
        ma = sum(va) / len(va)
        mb = sum(vb) / len(vb)
        if ma > mb:
            answer = 'A'
        elif ma < mb:
            answer = 'C'
        else:
            answer = 'B'""",
        "solution_note": "Two lowest-mean rows crossed with modal vs rarest profile; equal-sized pools in 6–10 range.",
    },
    {
        "id": "heatmap02_q20",
        "level": "L3",
        "question_type": "reversal_detection",
        "question": "Sort all produce type names lexicographically. If fewer than 28 produce types exist, answer (D). Otherwise take the 1st, 10th, 19th, and 28th entries in that ordered list. Which ordinal position has the lowest row-average spoilage_rate for the active chart value field? (A) 1st (B) 10th (C) 19th (D) 28th or insufficient types. Ties on the mean: smaller option letter wins.",
        "solution_code": """gm = ds.get('group_mean_y', {})
if not gm or len(gm) < 28:
    answer = 'D'
else:
    names = sorted(gm.keys())
    idxs = [0, 9, 18, 27]
    quartet = [names[i] for i in idxs]
    letter_map = {quartet[i]: chr(65 + i) for i in range(4)}
    pairs = sorted((float(gm[p]), letter_map[p]) for p in quartet)
    answer = pairs[0][1]""",
        "solution_note": "Fixed ordinal slots avoid hardcoded produce names; requires full 28-type grid.",
    },
]

_QA_JSON_EMBED_STR = json.dumps(_QA_POOL_EMBED, ensure_ascii=False, separators=(",", ":"))
QA_POOL: List[Dict[str, Any]] = [{'id': 'heatmap02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Heatmap (D) Scatter plot. Answer with '
              'the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'heatmap')\n"
                   "if chart_type == 'heatmap':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'heatmap' in the package specification."},
 {'id': 'heatmap02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field determines the color intensity in the heatmap? (A) shipment_volume (B) spoilage_rate (C) '
              'normalized_spoilage_index (D) chamber_profile. Answer with the option letter only.',
  'solution_code': "value_field = ds['raw_field_roles']['value']\n"
                   "if value_field == 'spoilage_rate':\n"
                   "    answer = 'B'\n"
                   "elif value_field == 'normalized_spoilage_index':\n"
                   "    answer = 'C'\n"
                   "elif value_field == 'shipment_volume':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The 'value' role in raw_field_roles maps to 'spoilage_rate', which drives color encoding."},
 {'id': 'heatmap02_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For leaf_lettuce in chamber_01 through chamber_10, what proportion of the total shipment_volume comes '
              'from chamber_01 through chamber_05? Answer as a decimal rounded to 3 places.',
  'solution_code': "chambers = {f'chamber_{i:02d}' for i in range(1, 11)}\n"
                   "first_half = {f'chamber_{i:02d}' for i in range(1, 6)}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('produce_type')) == 'leaf_lettuce' and "
                   "str(r.get('storage_chamber')) in chambers]\n"
                   "total = sum(float(r.get('shipment_volume') or 0) for r in rows)\n"
                   "numerator = sum(float(r.get('shipment_volume') or 0) for r in rows if "
                   "str(r.get('storage_chamber')) in first_half)\n"
                   'answer = round(numerator / total, 3) if total else 0.0',
  'solution_note': 'Exactly ten named heatmap cells are used. Each tooltip identifies the produce and chamber and '
                   'shows Shipment kg.'},
 {'id': 'heatmap02_q04',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many distinct produce types are present in the dataset? Answer as an integer.',
  'solution_code': "produce_types = ds['group_counts']\nanswer = len(produce_types)",
  'solution_note': 'The group_counts dictionary contains one entry per produce type; its length gives the count.'},
 {'id': 'heatmap02_q05',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What is the spoilage rate for 'leaf_lettuce' in 'chamber_01'? Answer as a decimal rounded to 4 places "
              '(e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('produce_type') == 'leaf_lettuce' and r.get('storage_chamber') == 'chamber_01':\n"
                   "        answer = round(float(r['spoilage_rate']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Direct lookup of the specific cell value from the record list.'},
 {'id': 'heatmap02_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For leaf_lettuce in chamber_01 through chamber_10, what proportion of the total shipment_volume comes '
              'from cells whose tooltip shows the pickup delay band delayed_2day? Answer as a decimal rounded to 3 '
              'places.',
  'solution_code': "chambers = {f'chamber_{i:02d}' for i in range(1, 11)}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('produce_type')) == 'leaf_lettuce' and "
                   "str(r.get('storage_chamber')) in chambers]\n"
                   "total = sum(float(r.get('shipment_volume') or 0) for r in rows)\n"
                   "numerator = sum(float(r.get('shipment_volume') or 0) for r in rows if "
                   "str(r.get('pickup_delay_band')) == 'delayed_2day')\n"
                   'answer = round(numerator / total, 3) if total else 0.0',
  'solution_note': 'Exactly ten named cells are used; the tooltip shows both Shipment kg and the pickup-delay label.'},
 {'id': 'heatmap02_q07',
 'level': 'L2',
 'question_type': 'window_analysis',
 'question': 'Does the low_vent_mid_humid chamber profile occur for potato? (A) Yes (B) No. Answer with the option '
             'letter only.',
 'solution_code': "records = ds.get('_records', [])\n"
                  "answer = 'A' if any(str(r.get('produce_type') or '') == 'potato' and str(r.get('chamber_profile') "
                  "or '') == 'low_vent_mid_humid' for r in records) else 'B'",
 'solution_note': 'Check the named potato/profile subset rather than averaging a broad range.'},
 {'id': 'heatmap02_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Across chamber_01, chamber_02, chamber_03, and chamber_04 only, what is the mean spoilage_rate for '
              'leaf_lettuce minus the mean spoilage_rate for potato?',
  'solution_code': "ch = {'chamber_01', 'chamber_02', 'chamber_03', 'chamber_04'}\n"
                   "rows = ds.get('_records', [])\n"
                   "leaf = [float(r.get('spoilage_rate') or 0) for r in rows if str(r.get('produce_type') or '') == "
                   "'leaf_lettuce' and str(r.get('storage_chamber') or '') in ch]\n"
                   "potato = [float(r.get('spoilage_rate') or 0) for r in rows if str(r.get('produce_type') or '') == "
                   "'potato' and str(r.get('storage_chamber') or '') in ch]\n"
                   'answer = round(sum(leaf) / 4 - sum(potato) / 4, 4) if len(leaf) == 4 and len(potato) == 4 else 0.0',
  'solution_note': 'Two named produce rows and four named chambers each: eight tooltip values total.'},
 {'id': 'heatmap02_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many chambers show a spoilage rate above 40.0 for any produce type? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'high_spoilage_chambers = set()\n'
                   'for r in records:\n'
                   "    if r.get('spoilage_rate', 0) > 40.0:\n"
                   "        high_spoilage_chambers.add(r['storage_chamber'])\n"
                   'answer = len(high_spoilage_chambers)',
  'solution_note': 'Collect unique chambers where any produce exceeds 40% spoilage rate.'},
 {'id': 'heatmap02_q10',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Across potato in chamber_01 through chamber_10 only, what is the total shipment_volume from cells whose '
              'spoilage_rate is above 35.0? Answer as an integer.',
  'solution_code': "chambers = {f'chamber_{i:02d}' for i in range(1, 11)}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('produce_type')) == 'potato' and "
                   "str(r.get('storage_chamber')) in chambers]\n"
                   "answer = sum(int(r.get('shipment_volume') or 0) for r in rows if float(r.get('spoilage_rate') or "
                   '0) > 35.0)',
  'solution_note': 'At most ten named potato cells are inspected; each tooltip shows both spoilage rate and Shipment '
                   'kg.'},
 {'id': 'heatmap02_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For potato in chamber_14 through chamber_21, are all eight displayed spoilage_rate values above 35.0? '
              '(A) Yes (B) No (C) Cannot be determined. Answer with the option letter only.',
  'solution_code': "chambers = {f'chamber_{i:02d}' for i in range(14, 22)}\n"
                   "values = [float(r.get('spoilage_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('produce_type')) == 'potato' and str(r.get('storage_chamber')) in chambers]\n"
                   "answer = 'A' if len(values) == 8 and all(v > 35.0 for v in values) else ('B' if len(values) == 8 "
                   "else 'C')",
  'solution_note': 'Eight named, visible potato cells are checked directly; no reorder or hidden-block metadata is '
                   'used.'},
 {'id': 'heatmap02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Which produce type has the highest spoilage rate in the 'low_vent_mid_humid' chamber profile? (A) "
              'leaf_lettuce (B) potato (C) carrot (D) beet. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'max_spoilage = -1\n'
                   'best_produce = None\n'
                   'for r in records:\n'
                   "    if r.get('chamber_profile') == 'low_vent_mid_humid':\n"
                   "        if r['spoilage_rate'] > max_spoilage:\n"
                   "            max_spoilage = r['spoilage_rate']\n"
                   "            best_produce = r['produce_type']\n"
                   "if best_produce == 'potato':\n"
                   "    answer = 'B'\n"
                   "elif best_produce == 'leaf_lettuce':\n"
                   "    answer = 'A'\n"
                   "elif best_produce == 'carrot':\n"
                   "    answer = 'C'\n"
                   "elif best_produce == 'beet':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Scan all low_vent_mid_humid records to find the produce with maximum spoilage rate.'},
 {'id': 'heatmap02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Based on row averages alone, root vegetables appear more stable than leafy greens. Does this hold true '
              "within the 'low_vent_mid_humid' chamber block? (A) Yes (B) No (C) Only for some root vegetables (D) "
              'Cannot be determined. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "root_veggies = {'potato', 'carrot', 'beet', 'turnip'}\n"
                   "leafy_greens = {'leaf_lettuce', 'romaine', 'spinach', 'kale', 'arugula', 'swiss_chard', "
                   "'bok_choy', 'cabbage'}\n"
                   "block_root = [r['spoilage_rate'] for r in records if r.get('chamber_profile') == "
                   "'low_vent_mid_humid' and r.get('produce_type') in root_veggies]\n"
                   "block_leafy = [r['spoilage_rate'] for r in records if r.get('chamber_profile') == "
                   "'low_vent_mid_humid' and r.get('produce_type') in leafy_greens]\n"
                   'avg_root = sum(block_root) / len(block_root) if block_root else 0\n'
                   'avg_leafy = sum(block_leafy) / len(block_leafy) if block_leafy else 0\n'
                   'if avg_root > avg_leafy:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: Row averages suggest root veggies are stable, but within the risk block, their spoilage '
                   'exceeds leafy greens.'},
 {'id': 'heatmap02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'At chamber_17, which has the highest displayed spoilage_rate among leaf_lettuce, potato, carrot, and '
              'beet? (A) leaf_lettuce (B) potato (C) carrot (D) beet. Answer with the option letter only.',
  'solution_code': "produce = {'leaf_lettuce': 'A', 'potato': 'B', 'carrot': 'C', 'beet': 'D'}\n"
                   "values = {p: float(r.get('spoilage_rate') or 0) for r in ds.get('_records', []) for p in produce "
                   "if str(r.get('produce_type')) == p and str(r.get('storage_chamber')) == 'chamber_17'}\n"
                   "answer = produce[max(values, key=values.get)] if values else 'D'",
  'solution_note': 'Four named cells at one visible chamber are compared directly.'},
 {'id': 'heatmap02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'For potato, is the displayed spoilage_rate at chamber_14 higher than at chamber_13? (A) Yes (B) No (C) '
              'They are equal. Answer with the option letter only.',
  'solution_code': "values = {str(r.get('storage_chamber')): float(r.get('spoilage_rate') or 0) for r in "
                   "ds.get('_records', []) if str(r.get('produce_type')) == 'potato' and str(r.get('storage_chamber')) "
                   "in {'chamber_13', 'chamber_14'}}\n"
                   "answer = 'A' if values.get('chamber_14', 0) > values.get('chamber_13', 0) else ('B' if "
                   "values.get('chamber_14', 0) < values.get('chamber_13', 0) else 'C')",
  'solution_note': 'A direct two-cell comparison replaces the unavailable reorder interaction.'},
 {'id': 'heatmap02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'For potato, is the mean displayed spoilage_rate in chamber_14 through chamber_17 higher than the mean '
              'in chamber_18 through chamber_21? (A) First four higher (B) Last four higher (C) Equal. Answer with the '
              'option letter only.',
  'solution_code': "first = {f'chamber_{i:02d}' for i in range(14, 18)}\n"
                   "last = {f'chamber_{i:02d}' for i in range(18, 22)}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('produce_type')) == 'potato']\n"
                   "a = [float(r.get('spoilage_rate') or 0) for r in rows if str(r.get('storage_chamber')) in first]\n"
                   "b = [float(r.get('spoilage_rate') or 0) for r in rows if str(r.get('storage_chamber')) in last]\n"
                   'ma, mb = (sum(a) / len(a) if a else 0.0), (sum(b) / len(b) if b else 0.0)\n'
                   "answer = 'A' if ma > mb else ('B' if ma < mb else 'C')",
  'solution_note': 'Two explicitly named four-cell windows are compared using eight visible tooltip values.'},
 {'id': 'heatmap02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For potato, carrot, beet, and turnip, what is the mean spoilage_rate across chamber_08 and chamber_17 '
              'only?',
  'solution_code': "produce = {'potato', 'carrot', 'beet', 'turnip'}\n"
                   "ch = {'chamber_08', 'chamber_17'}\n"
                   "vals = [float(r.get('spoilage_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('produce_type') or '') in produce and str(r.get('storage_chamber') or '') in ch]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0',
  'solution_note': 'Four named root-vegetable rows times two fixed low_vent_mid_humid chambers: eight tooltip values.'},
 {'id': 'heatmap02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many root vegetable records (potato, carrot, beet, turnip) have spoilage_rate above 35.0? Answer as '
              'an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "root_veggies = {'potato', 'carrot', 'beet', 'turnip'}\n"
                   "count = sum(1 for r in records if r.get('produce_type') in root_veggies and r.get('spoilage_rate', "
                   '0) > 35.0)\n'
                   'answer = count',
  'solution_note': 'Trap: Despite low row averages, many root veg records exceed 35% spoilage in the hidden block.'},
 {'id': 'heatmap02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Does switching to the 'normalized_spoilage_index' metric confirm that root vegetables show anomalous "
              'spoilage in the risk block beyond their baseline fragility? (A) Yes (B) No (C) Normalized index is '
              'lower (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "metrics = (ds.get('raw_field_roles') or {}).get('metrics') or []\n"
                   "has_normalized = 'normalized_spoilage_index' in metrics\n"
                   'if has_normalized:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: The normalized metric is designed to reveal condition-specific anomalies for root vegetables '
                   'in the block.'},
 {'id': 'heatmap02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, which produce type appears most stable by row average? (A) potato (B) leaf_lettuce '
              '(C) carrot (D) beet. Answer with the option letter only.',
  'solution_code': "group_ranks = ds.get('group_rank_by_mean_y_asc', [])\n"
                   'if group_ranks:\n'
                   '    most_stable = group_ranks[0]\n'
                   "    if most_stable == 'potato':\n"
                   "        answer = 'A'\n"
                   "    elif most_stable == 'carrot':\n"
                   "        answer = 'C'\n"
                   "    elif most_stable == 'beet':\n"
                   "        answer = 'D'\n"
                   '    else:\n'
                   "        answer = 'A'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: Potato appears most stable globally (lowest row average), but is worst in the hidden block.'}]
# Keep these repaired QA entries identical to the standalone source file.
def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_pkg_for_qa() -> Dict[str, Any]:
    p = SCRIPT_DIR / PACKAGE_NAME
    if p.is_file():
        return load_json(p)
    return {"chart_type": CHART_TYPE}


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


def package_expected_seed_count() -> int:
    if not DEFAULT_DATA_DIR.is_dir():
        return 10
    files = [p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p)]
    return max(10, len(files)) if files else 10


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
            pkg = load_json(pkg_path)
            th = pkg.get("theme") or {}
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    mode = data.get("scenario_mode") or ""
    sid = data.get("seed_id") or ""
    parts = [f"Heatmap ({THEME_SLUG})", mode, sid]
    return " - ".join(p for p in parts if p).strip()


def pick_tagline(data: Dict[str, Any]) -> str:
    t = data.get("page_subtitle") or data.get("theme_tagline") or data.get("tagline")
    if t:
        return str(t).strip()
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return ""
    try:
        pkg = load_json(pkg_path)
        sm = (pkg.get("theme_spec") or {}).get("semantic_summary") or {}
        if sm.get("analytical_challenge"):
            return str(sm["analytical_challenge"]).strip()
        tensions = (pkg.get("theme") or {}).get("analysis_tensions") or []
        if tensions:
            return str(tensions[0]).strip()
    except (OSError, json.JSONDecodeError):
        pass
    return ""


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    cc = data.get("chart_config") or {}
    metrics = list(cc.get("metric_fields") or ["spoilage_rate", "normalized_spoilage_index"])
    fk = str(cc.get("filter_field") or "chamber_profile")
    vals = sorted({str(r.get(fk) or "") for r in records if r.get(fk) is not None and str(r.get(fk)) != ""})
    cohort_opts = ["all"] + (
        vals if vals else ["high_vent_low_humid", "low_vent_mid_humid", "mid_vent_high_humid"]
    )
    chosen_metric = rng.choice(metrics) if metrics else "spoilage_rate"
    cfg["active_controls"] = {
        "metric": chosen_metric,
        "filter_cohort": rng.choice(cohort_opts),
    }
    cfg["metric_field"] = chosen_metric
    return cfg


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    existing = data.get("layout")
    if isinstance(existing, dict) and existing:
        layout = existing
    else:
        layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    cc = data.get("chart_config") or {
        "metric_fields": ["spoilage_rate", "normalized_spoilage_index"],
        "filter_field": "chamber_profile",
    }
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "chart_config": cc,
        "layout": layout,
        "layout_id": layout_id,
        "story_metadata": data.get("story_metadata"),
        "variation_profile": data.get("variation_profile"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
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
        pass
    return "[]"


def render_html(
    template: str,
    title: str,
    tagline: str,
    demo_payload: Dict[str, Any],
    tools_embed: str,
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    if tagline:
        out = out.replace("__TAGLINE__", html_module.escape(tagline))
    else:
        out = out.replace(
            '<p class="chart-subtitle page-tagline">__TAGLINE__</p>\n        ',
            "",
        )
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds（heatmap：x/y/value + 行分组 + chamber_profile stage_counts）。"""
    fr = data.get("field_roles") or {}
    cc = data.get("chart_config") or {}
    x_field = str(fr.get("x") or "storage_chamber")
    y_field = str(fr.get("y") or "produce_type")
    value_field = str(fr.get("value") or "spoilage_rate")
    metric_fields = list(cc.get("metric_fields") or ["spoilage_rate", "normalized_spoilage_index"])
    raw_field_roles_out = dict(fr)
    raw_field_roles_out.setdefault("x", x_field)
    raw_field_roles_out.setdefault("y", y_field)
    raw_field_roles_out.setdefault("value", value_field)
    raw_field_roles_out.setdefault("metrics", metric_fields)

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    for r in records:
        gk = str(r.get(y_field, ""))
        if not gk:
            continue
        v = float(r.get(value_field) or 0)
        all_y.append(v)
        group_vals.setdefault(gk, []).append(v)

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    group_mean_y = {g: sum(vs) / len(vs) for g, vs in group_vals.items()}
    group_counts = {g: len(vs) for g, vs in group_vals.items()}
    group_median_y = {g: _median(vs) for g, vs in group_vals.items()}
    group_min_y = {g: min(vs) if vs else 0.0 for g, vs in group_vals.items()}

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0
    median_all = _median(all_y)

    stage_field = str(cc.get("filter_field") or "chamber_profile")
    stage_counts: Dict[str, int] = {}
    for r in records:
        sk = str(r.get(stage_field, "") or "")
        stage_counts[sk] = stage_counts.get(sk, 0) + 1

    sorted_groups = sorted(group_mean_y.keys(), key=lambda g: group_mean_y[g])
    group_rank_by_mean_y_asc: List[str] = sorted_groups

    return {
        "_records": records,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": median_all,
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": raw_field_roles_out,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "stage_counts": stage_counts,
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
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

    sm = data.get("story_metadata") or {}
    _hidden_block = str(sm.get("hidden_block") or "")
    _hotspot_profile = str(sm.get("hotspot_profile") or "")

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        raw_q = q["question"]
        rendered_q = raw_q.replace("{hidden_block}", _hidden_block).replace("{hotspot_profile}", _hotspot_profile)
        qa_pairs.append(
            {
                "id": q["id"],
                "level": q.get("level", "L1"),
                "question_type": q.get("question_type", ""),
                "question": rendered_q,
                "answer": str(answer) if answer is not None else "",
                "solution_note": q.get("solution_note", ""),
            }
        )

    fr = data.get("field_roles") or {}
    produces = sorted({str(r.get(fr.get("y") or "produce_type")) for r in records if r.get(fr.get("y") or "produce_type")})
    chambers = sorted({str(r.get(fr.get("x") or "storage_chamber")) for r in records if r.get(fr.get("x") or "storage_chamber")})

    desc = (
        f"Heatmap: {len(produces)} produce types x {len(chambers)} chambers. "
        f"Story: {sm.get('visible_leader', '')} vs hidden block {sm.get('hidden_block', '')}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Heatmap",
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
    tagline = pick_tagline(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg = load_pkg_for_qa()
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

    if not overwrite and any(Path(fp).exists() for fp, _ in all_targets):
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
        description="heatmap02: data JSON -> template -> outputs/dataset",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON (default: scan outputs/data_json)")
    ap.add_argument("--data-dir", type=Path, default=None, help="data directory")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="output directory")
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils id")
    ap.add_argument("--all-layouts", action="store_true", help="emit every layout in heatmap pool")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="print layout ids and exit")
    args = ap.parse_args()

    if not QA_POOL:
        print("[error] QA pool empty (embed)", file=sys.stderr)
        return 1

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
        exp = package_expected_seed_count()
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed\d+\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != exp:
            print(
                f"[warn] {THEME_SLUG} seed files {len(seed_files)} vs expected {exp}",
                file=sys.stderr,
            )

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    out_dir = args.output_dir
    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    print(f"[data] {files[0].parent if files else data_dir}")
    print(f"[out]  {out_dir.resolve()}")
    print("-" * 60)

    data0 = load_json(files[0].resolve())
    rec0 = extract_records(data0)
    ds0 = build_ds_context(data0, rec0)
    pkg0 = load_pkg_for_qa()
    for q in QA_POOL:
        ans = eval_solution_code(q["solution_code"], ds0, pkg0)
        if isinstance(ans, str) and str(ans).startswith("ERROR:"):
            print(f"[ERROR] preflight {q['id']}: {ans}", file=sys.stderr)
            return 1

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




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
