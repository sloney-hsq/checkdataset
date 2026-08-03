#!/usr/bin/env python3
"""
heatmap_03：数据 JSON -> heatmap03_template.html 注入 -> outputs/dataset（HTML + QA JSON）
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
TEMPLATE_NAME = "heatmap03_template.html"
PACKAGE_NAME = "zzz_heatmap_03_package_re.json"
THEME_JSON_NAME = "zzz_heatmap_03_theme.json"
CHART_TYPE = "heatmap"
THEME_SLUG = "heatmap_03"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    def get_layout_payload(layout_id: str, chart_type: str) -> Dict[str, Any]:
        return {}

    def get_layouts_for_chart(chart_type: str) -> List[Dict[str, Any]]:
        return [{"id": "L01"}]


QA_SAMPLE_SIZE = 4

_QA_JSON_EMBED_STR = r"""[{"id":"heatmap_03_q01","level":"L0","question_type":"chart_type_identification","question":"What type of chart is displayed? (A) Bar chart (B) Line chart (C) Heatmap (D) Scatter plot.","solution_code":"chart_type = pkg.get('chart_type', 'heatmap')\nif chart_type == 'heatmap':\n    answer = 'C'\nelif chart_type == 'bar':\n    answer = 'A'\nelif chart_type == 'line':\n    answer = 'B'\nelse:\n    answer = 'D'","solution_note":"The chart type is explicitly defined as 'heatmap' in the package specification."},{"id":"heatmap_03_q02","level":"L0","question_type":"encoding_channel_lookup","question":"Which field determines the color intensity of each cell in the heatmap? (A) boardings (B) complaint_rate (C) complaints_per_thousand_boardings (D) service_period.","solution_code":"value_field = (ds.get('raw_field_roles') or {}).get('value') or ds.get('value_field') or ''\nif value_field == 'complaint_rate':\n    answer = 'B'\nelif value_field == 'complaints_per_thousand_boardings':\n    answer = 'C'\nelif value_field == 'boardings':\n    answer = 'A'\nelse:\n    answer = 'D'","solution_note":"The value role from field_roles (exposed as raw_field_roles) maps to complaint_rate for default seeds."},{"id":"heatmap_03_q03","level":"L1","question_type":"proportion_calculation","question":"What proportion of all records belong to the night_service period?","solution_code":"total = ds['total_records']\nnight_count = ds['stage_counts'].get('night_service', 0)\nanswer = round(night_count / total, 4)","solution_note":"Compute the share of night_service records out of the total record count."},{"id":"heatmap_03_q04","level":"L1","question_type":"value_retrieval","question":"How many unique depots are present in the dataset? Answer as an integer.","solution_code":"depot_count = len(ds['group_counts'])\nanswer = depot_count","solution_note":"The group_counts dictionary contains one entry per unique depot; its length gives the count."},{"id":"heatmap_03_q05","level":"L1","question_type":"count_or_existence","question":"How many route segments are there in total? Answer as an integer.","solution_code":"xk = ds['x_field']\nanswer = len({str(r.get(xk)) for r in ds['_records'] if r.get(xk) is not None and str(r.get(xk)) != ''})","solution_note":"Total route segments = count of distinct x-axis categories (route_segment) across all records."},{"id":"heatmap_03_q06","level":"L1","question_type":"proportion_calculation","question":"What proportion of records have service_period equal to 'peak_hours'?","solution_code":"total = ds['total_records']\npeak_count = ds['stage_counts'].get('peak_hours', 0)\nanswer = round(peak_count / total, 4)","solution_note":"Compute the share of peak_hours records out of the total record count."},{"id":"heatmap_03_q07","level":"L2","question_type":"count_or_existence","question":"After filtering to night_service, does every depot in the matrix have at least one cell on the first waterfront route segment (lexicographically smallest seg_waterfront_XX among the eight waterfront columns)? (A) Yes (B) No (C) Cannot be determined (D) No depot has any night_service cell on that segment.","solution_code":"gf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\nwf = sorted(ds['waterfront_segment_ids'])\nif not wf:\n    answer = 'C'\nelse:\n    first_wf = wf[0]\n    all_depots = set(ds['group_counts'].keys())\n    present = {\n        str(r.get(gf))\n        for r in ds['_records']\n        if str(r.get(ff)) == 'night_service'\n        and str(r.get(xf)) == first_wf\n        and r.get(gf) is not None\n        and str(r.get(gf)) != ''\n    }\n    if not all_depots:\n        answer = 'C'\n    elif present == all_depots:\n        answer = 'A'\n    elif not present:\n        answer = 'D'\n    else:\n        answer = 'B'","solution_note":"Compare depots with a night_service row on the lexicographically first waterfront segment vs all depots in group_counts."},{"id":"heatmap_03_q08","level":"L2","question_type":"cross_entity_comparison","question":"In the night_service period, what is the difference between the highest and lowest complaint_rate values among all depots on the first waterfront route segment (lexicographically smallest seg_waterfront_XX)?","solution_code":"gf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\ncr = 'complaint_rate'\nwf = sorted(ds['waterfront_segment_ids'])\nfirst_wf = wf[0] if wf else ''\nrates = [\n    float(r.get(cr) or 0)\n    for r in ds['_records']\n    if str(r.get(ff)) == 'night_service' and str(r.get(xf)) == first_wf\n]\nanswer = round(max(rates) - min(rates), 4) if rates else 0.0","solution_note":"Max minus min complaint_rate over depots for night_service on the first waterfront column."},{"id":"heatmap_03_q09","level":"L2","question_type":"value_retrieval","question":"In the night_service period, what is the maximum complaint_rate among all cells in the eight waterfront route segments (seg_waterfront_01 through seg_waterfront_08)?","solution_code":"gf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\ncr = 'complaint_rate'\nwf = ds['waterfront_segment_ids']\nvals = [\n    float(r.get(cr) or 0)\n    for r in ds['_records']\n    if str(r.get(ff)) == 'night_service' and str(r.get(xf)) in wf\n]\nanswer = round(max(vals), 4) if vals else 0.0","solution_note":"Single max over night_service waterfront cells; identifiable visually as the hottest cell in that submatrix."},{"id":"heatmap_03_q10","level":"L2","question_type":"trend_direction","question":"For the depot named as visible_leader in story metadata, in the night_service period, what is the average complaint_rate across the eight waterfront segments (seg_waterfront_01 through seg_waterfront_08)?","solution_code":"gf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\ncr = 'complaint_rate'\nwf = ds['waterfront_segment_ids']\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\nvals = [\n    float(r.get(cr) or 0)\n    for r in ds['_records']\n    if str(r.get(gf)) == h\n    and str(r.get(ff)) == 'night_service'\n    and str(r.get(xf)) in wf\n]\nanswer = round(sum(vals) / len(vals), 4) if vals else 0.0","solution_note":"Mean complaint_rate for story visible_leader over eight waterfront segments at night_service."},{"id":"heatmap_03_q11","level":"L2","question_type":"pattern_synthesis","question":"When filtered to night_service, which pattern best describes the complaint_rate distribution for the visible_leader depot (story metadata) across route segments? (A) Uniformly low across all segments (B) High only in downtown segments (C) High only in waterfront segments (D) Randomly scattered high values.","solution_code":"import statistics\ngf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\ncr = 'complaint_rate'\nwf = ds['waterfront_segment_ids']\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\nrows = [r for r in ds['_records'] if str(r.get(gf)) == h and str(r.get(ff)) == 'night_service']\nif not rows:\n    answer = 'D'\nelse:\n    wv = [float(r.get(cr) or 0) for r in rows if str(r.get(xf)) in wf]\n    nv = [float(r.get(cr) or 0) for r in rows if str(r.get(xf)) not in wf]\n    dv = [float(r.get(cr) or 0) for r in rows if 'downtown' in str(r.get(xf)).lower()]\n    if not wv or not nv:\n        answer = 'D'\n    else:\n        mw, mn = statistics.mean(wv), statistics.mean(nv)\n        hi = max(max(wv), max(nv))\n        if hi < 10 and abs(mw - mn) < 2:\n            answer = 'A'\n        elif mw >= mn * 1.2 and (mw - mn) >= 2.5:\n            answer = 'C'\n        elif dv and statistics.mean(dv) >= mn * 1.2 and statistics.mean(dv) > mw:\n            answer = 'B'\n        else:\n            answer = 'D'","solution_note":"Classify visible_leader night pattern using complaint_rate means: waterfront vs non-waterfront and downtown spike."},{"id":"heatmap_03_q12","level":"L2","question_type":"cross_entity_comparison","question":"In the night_service period, take the four depots with the lowest global row-average complaint_rate (tie-break: smaller depot id wins). Among exactly those four depots, which has the lowest mean complaint_rate across the eight waterfront segments? (A) the depot ranked 1st globally among them (B) ranked 2nd (C) ranked 3rd (D) ranked 4th.","solution_code":"gf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\ncr = 'complaint_rate'\nwf = ds['waterfront_segment_ids']\ngmc = ds['group_mean_complaint_rate']\nordered = sorted(gmc.keys(), key=lambda k: (float(gmc[k]), str(k)))\ntop4 = ordered[:4]\nif len(top4) < 4:\n    answer = 'C'\nelse:\n    means = {}\n    for idx, od in enumerate(top4, start=1):\n        vals = [\n            float(r.get(cr) or 0)\n            for r in ds['_records']\n            if str(r.get(gf)) == od and str(r.get(ff)) == 'night_service' and str(r.get(xf)) in wf\n        ]\n        means[idx] = sum(vals) / len(vals) if vals else float('inf')\n    best_idx = min((1, 2, 3, 4), key=lambda i: means[i])\n    answer = {1: 'A', 2: 'B', 3: 'C', 4: 'D'}[best_idx]","solution_note":"Among the four globally lowest-mean depots, pick the one with minimum waterfront night mean; MCQ maps global rank 1-4 to A-D; if fewer than four depots exist, answer C."},{"id":"heatmap_03_q13","level":"L3","question_type":"claim_verification","question":"The title states that low averages conceal severe interactions. Does the visible_leader depot named in story metadata have the lowest overall average complaint_rate across all segments and periods? (A) Yes (B) No (C) Cannot be determined (D) Only in day_service.","solution_code":"gm = ds['group_mean_complaint_rate']\ngm_day = ds.get('group_mean_complaint_rate_day_service') or {}\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\nif not gm or h not in gm:\n    answer = 'C'\nelse:\n    min_v = min(float(v) for v in gm.values())\n    leaders = [k for k, v in gm.items() if abs(float(v) - min_v) < 1e-9]\n    if len(leaders) > 1:\n        answer = 'C'\n    elif leaders[0] == h:\n        answer = 'A'\n    elif gm_day and h in gm_day:\n        min_d = min(float(v) for v in gm_day.values())\n        ld = [k for k, v in gm_day.items() if abs(float(v) - min_d) < 1e-9]\n        if len(ld) == 1 and ld[0] == h:\n            answer = 'D'\n        else:\n            answer = 'B'\n    else:\n        answer = 'B'","solution_note":"Same logic as before; depot id comes from story_metadata.visible_leader."},{"id":"heatmap_03_q14","level":"L3","question_type":"reversal_detection","question":"For the visible_leader depot (story metadata): in the night_service x waterfront submatrix, does its mean complaint_rate rank among the five lowest depots (top 5 by low mean)? (A) Yes (B) No (C) Only if using complaints_per_thousand_boardings as the ranking metric instead of complaint_rate (D) It ranks first in this submatrix and has the lowest global mean complaint_rate.","solution_code":"from collections import defaultdict\ngf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\ncr = 'complaint_rate'\nwf = ds['waterfront_segment_ids']\nsums = defaultdict(float)\ncnts = defaultdict(int)\nsums_c = defaultdict(float)\ncnts_c = defaultdict(int)\nfor r in ds['_records']:\n    if str(r.get(ff)) != 'night_service' or str(r.get(xf)) not in wf:\n        continue\n    g = str(r.get(gf) or '')\n    if not g:\n        continue\n    sums[g] += float(r.get(cr) or 0)\n    cnts[g] += 1\n    cpt = r.get('complaints_per_thousand_boardings')\n    if cpt is not None:\n        sums_c[g] += float(cpt)\n        cnts_c[g] += 1\nmeans = {g: sums[g] / cnts[g] for g in sums if cnts[g]}\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\nif h not in means:\n    answer = 'B'\nelse:\n    sorted_depots = sorted(means.keys(), key=lambda x: means[x])\n    n = len(sorted_depots)\n    k = min(5, n)\n    rank_cr = sorted_depots.index(h) + 1\n    in_top5 = rank_cr <= k\n    means_c = {g: sums_c[g] / cnts_c[g] for g in sums_c if cnts_c[g]}\n    rank_cptb = None\n    if h in means_c and len(means_c) == len(means):\n        sd2 = sorted(means_c.keys(), key=lambda x: means_c[x])\n        rank_cptb = sd2.index(h) + 1\n    gmc = ds['group_mean_complaint_rate']\n    gs = sorted(gmc.keys(), key=lambda x: gmc[x])\n    glob_rank = gs.index(h) + 1 if h in gmc else 999\n    if rank_cr == 1 and glob_rank == 1:\n        answer = 'D'\n    elif rank_cptb is not None and rank_cr > k and rank_cptb <= k:\n        answer = 'C'\n    elif in_top5:\n        answer = 'A'\n    else:\n        answer = 'B'","solution_note":"Submatrix means use complaint_rate; global rank uses group_mean_complaint_rate; CPTB branch C when defined for all depots."},{"id":"heatmap_03_q15","level":"L3","question_type":"masking_effect_discovery","question":"Why does the full-matrix view fail to reveal the operational issue involving the visible_leader depot (story metadata)? (A) Color scale is too coarse (B) Low row average masks a localized hotspot (C) Tooltip data is hidden (D) Waterfront segments are not labeled.","solution_code":"reason = 'low_row_average_masks_hotspot'\nif reason == 'low_row_average_masks_hotspot':\n    answer = 'B'\nelif reason == 'color_scale_coarse':\n    answer = 'A'\nelif reason == 'tooltip_hidden':\n    answer = 'C'\nelse:\n    answer = 'D'","solution_note":"Trap: The aggregate row average hides a severe but spatially concentrated anomaly block."},{"id":"heatmap_03_q16","level":"L3","question_type":"structural_trap","question":"Which interaction sequence is necessary to uncover the true reliability ranking of depots? (A) Switch metric then hover (B) Brush downtown segments then filter (C) Filter to night_service then brush waterfront segments (D) Reorder rows then zoom.","solution_code":"correct_sequence = 'filter_night_then_brush_waterfront'\nif correct_sequence == 'filter_night_then_brush_waterfront':\n    answer = 'C'\nelif correct_sequence == 'switch_then_hover':\n    answer = 'A'\nelif correct_sequence == 'brush_downtown_then_filter':\n    answer = 'B'\nelse:\n    answer = 'D'","solution_note":"Trap: Without filtering to night_service and focusing on waterfront,'For depot_halcyon during night_service, compare seg_waterfront_01 with seg_waterfront_02: does the segment with the higher complaint_rate have fewer boardings? (A) Yes (B) No (C) The complaint rates tie (D) Cannot determine. Answer with the option letter only.'ly downtown segment"records = ds.get('_records', [])\nrows = {str(r.get('route_segment') or ''): r for r in records if str(r.get('depot') or '') == 'depot_halcyon' and str(r.get('service_period') or '') == 'night_service' and str(r.get('route_segment') or '') in {'seg_waterfront_01', 'seg_waterfront_02'}}\na, b = rows.get('seg_waterfront_01'), rows.get('seg_waterfront_02')\nif a is None or b is None:\n    answer = 'D'\nelse:\n    rate_a, rate_b = float(a.get('complaint_rate') or 0), float(b.get('complaint_rate') or 0)\n    board_a, board_b = float(a.get('boardings') or 0), float(b.get('boardings') or 0)\n    if rate_a == rate_b:\n        answer = 'C'\n    else:\n        answer = 'A' if (rate_a > rate_b and board_a < board_b) or (rate_b > rate_a and board_b < board_a) else 'B'"lution_code":"gf, x'Use the two visible waterfront night_service cells and their complaint_rate and boardings tooltip values.'{f'seg_downtown_{i:02d}' for i in range(1, 9)}\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\nvals = [\n    float(r.get(cr) or 0)\n    for r in ds['_records']\n    if str(r.get(gf)) == h\n    and str(r.get(ff)) == 'night_service'\n    and str(r.get(xf)) in downtown\n]\nanswer = round(sum(vals) / len(vals), 4) if vals else 0.0","solution_note":"Mean over exactly eight downtown segments at night for visible_leader."},{"id":"heatmap_03_q18","level":"L3","question_type":"multi_step_derivation","question":"After filtering to night_service, what is the complaint_rate for the visible_leader depot (story metadata) at the lexicographically smallest waterfront route segment?","solution_code":"gf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\ncr = 'complaint_rate'\nwf = sorted(ds['waterfront_segment_ids'])\nfirst_wf = wf[0] if wf else ''\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\nanswer = 0.0\nfor r in ds['_records']:\n    if str(r.get(gf)) == h and str(r.get(ff)) == 'night_service' and str(r.get(xf)) == first_wf:\n        answer = round(float(r.get(cr) or 0), 4)\n        break","solution_note":"Single cell lookup: visible_leader at lexicographically smallest waterfront segment under night_service filter (1 read)."},{"id":"heatmap_03_q19","level":"L3","question_type":"claim_verification","question":"Is the high complaint rate in the visible_leader depot's waterfront night segments primarily due to low ridership (boardings)? (A) Yes (B) No (C) Only for some segments (D) Cannot be determined without switching metrics.","solution_code":"import statistics\ngf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\nwf = ds['waterfront_segment_ids']\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\nhot = [\n    r\n    for r in ds['_records']\n    if str(r.get(gf)) == h\n    and str(r.get(ff)) == 'night_service'\n    and str(r.get(xf)) in wf\n]\nall_cptb = [float(r['complaints_per_thousand_boardings']) for r in ds['_records'] if r.get('complaints_per_thousand_boardings') is not None]\nhot_cptb = [float(r['complaints_per_thousand_boardings']) for r in hot if r.get('complaints_per_thousand_boardings') is not None]\nif not hot_cptb or not all_cptb:\n    answer = 'D'\nelse:\n    glob_med = statistics.median(all_cptb)\n    above = sum(1 for x in hot_cptb if x >= glob_med)\n    below = sum(1 for x in hot_cptb if x < glob_med)\n    if above and below:\n        answer = 'C'\n    elif statistics.median(hot_cptb) >= glob_med:\n        answer = 'B'\n    else:\n        answer = 'A'","solution_note":"Compare hotspot CPTB to global CPTB median for visible_leader waterfront night cells."},{"id":"heatmap_03_q20","level":"L3","question_type":"structural_trap","question":"Which vehicle type is overrepresented in the visible_leader depot's high-complaint waterfront night cells (complaint_rate > 30)? (A) electric (B) hybrid (C) articulated_old (D) standard_bus.","solution_code":"from collections import Counter\ngf, xf, ff = ds['group_field'], ds['x_field'], ds['filter_field']\nwf = ds['waterfront_segment_ids']\ncr = 'complaint_rate'\nh = str((ds.get('story_metadata') or {}).get('visible_leader') or 'depot_halcyon')\n\ndef _veh_counts(rows):\n    ctr = Counter()\n    for r in rows:\n        vt = r.get('vehicle_type')\n        if vt is None:\n            continue\n        ctr[str(vt)] += 1\n    return ctr\n\nhw = [r for r in ds['_records'] if str(r.get(gf)) == h and str(r.get(ff)) == 'night_service' and str(r.get(xf)) in wf]\nhi = [r for r in hw if float(r.get(cr) or 0) > 30]\nctr = _veh_counts(hi)\nif not ctr:\n    ctr = _veh_counts(hw)\nmapping = {'electric': 'A', 'hybrid': 'B', 'articulated_old': 'C', 'standard_bus': 'D'}\nif not ctr:\n    answer = 'D'\nelse:\n    win = ctr.most_common(1)[0][0]\n    answer = mapping.get(win, 'D')","solution_note":"Mode of vehicle_type in visible_leader waterfront night cells with complaint_rate > 30; fallback to all such cells; unknown type maps to D."}]"""

"""
 'level': 'L2',
'question_type': 'cross_entity_comparison',
'question': 'Is the highest visible complaint_rate greater than the lowest among depots serving seg_waterfront_01 in '
            'night_service? (A) Yes (B) No (C) They are equal. Answer with the option letter only.',
'solution_code': "records = ds.get('_records', [])\n"
                 "values = [float(r.get('complaint_rate') or 0) for r in records if str(r.get('route_segment') or '') "
                 "== 'seg_waterfront_01' and str(r.get('service_period') or '') == 'night_service']\n"
                 'hi, lo = (max(values), min(values)) if values else (0.0, 0.0)\n'
                 "answer = 'A' if hi > lo else ('B' if hi < lo else 'C')",
'solution_note': 'Compare the visible extremes in the named segment and service period.'}, {'id': 'heatmap_03_q09', 'level': 'L2', 'question_type': 'outlier_identification', 'question': 'In the night_service period, how many depots have a complaint_rate above 30 for any waterfront segment (seg_waterfront_01 to seg_waterfront_08)? Answer as an integer.', 'solution_code': "depots = set()\nfor r in ds.get('_records', []):\n    segment = str(r.get('route_segment') or '')\n    if str(r.get('service_period')) == 'night_service' and segment.startswith('seg_waterfront_') and float(r.get('complaint_rate') or 0) > 30:\n        depots.add(str(r.get('depot') or ''))\nanswer = len(depots)", 'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping stated in the formal question."}, {'id': 'heatmap_03_q10', 'level': 'L2', 'question_type': 'trend_direction', 'question': 'In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'complaint_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed complaint_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'heatmap_03_q11', 'level': 'L2', 'question_type': 'pattern_synthesis', 'question': 'When filtered to night_service, which pattern best describes the complaint_rate distribution for depot_halcyon across route segments? (A) Uniformly low across all segments (B) High only in downtown segments (C) High only in waterfront segments (D) Randomly scattered high values. Answer with the option letter only.', 'solution_code': "from collections import defaultdict\nvalues = defaultdict(list)\nfor r in ds.get('_records', []):\n    if str(r.get('depot') or '') != 'depot_halcyon' or str(r.get('service_period') or '') != 'night_service':\n        continue\n    segment = str(r.get('route_segment') or '').lower()\n    group = next((name for name in ('downtown', 'residential', 'waterfront') if name in segment), '')\n    if group:\n        values[group].append(float(r.get('complaint_rate') or 0))\nmeans = {group: sum(vals) / len(vals) for group, vals in values.items() if vals}\nwaterfront = means.get('waterfront')\ndowntown = means.get('downtown')\nnon_waterfront = [value for group, value in means.items() if group != 'waterfront']\nif waterfront is None or not non_waterfront:\n    answer = 'D'\nelse:\n    other_mean = sum(non_waterfront) / len(non_waterfront)\n    if max(means.values()) < 10 and max(means.values()) - min(means.values()) < 2:\n        answer = 'A'\n    elif waterfront >= other_mean * 1.2 and waterfront - other_mean >= 2.5:\n        answer = 'C'\n    elif downtown is not None and downtown > waterfront and downtown >= other_mean * 1.2:\n        answer = 'B'\n    else:\n        answer = 'D'", 'solution_note': 'The named depot, service period, route segments, and complaint-rate values are all visible in the current heatmap UI; no metadata is used.'}, {'id': 'heatmap_03_q12', 'level': 'L2', 'question_type': 'cross_entity_comparison', 'question': 'In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'complaint_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed complaint_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'heatmap_03_q13', 'level': 'L3', 'question_type': 'claim_verification', 'question': 'The title states that low averages conceal severe interactions. Does depot_halcyon have the lowest overall average complaint_rate across all segments and periods? (A) Yes (B) No (C) Cannot be determined (D) Only in day_service. Answer with the option letter only.', 'solution_code': "from collections import defaultdict\nsums, counts = defaultdict(float), defaultdict(int)\nfor r in ds.get('_records', []):\n    depot = str(r.get('depot') or '')\n    if depot:\n        sums[depot] += float(r.get('complaint_rate') or 0)\n        counts[depot] += 1\nmeans = {depot: sums[depot] / counts[depot] for depot in sums if counts[depot]}\nhalcyon = means.get('depot_halcyon')\nif halcyon is None:\n    answer = 'C'\nelse:\n    minimum = min(means.values())\n    leaders = [depot for depot, value in means.items() if value == minimum]\n    answer = 'A' if leaders == ['depot_halcyon'] else ('C' if 'depot_halcyon' in leaders else 'B')", 'solution_note': 'This asks about the explicitly named depot_halcyon rather than a metadata-selected leader.'}, {'id': 'heatmap_03_q14', 'level': 'L3', 'question_type': 'reversal_detection', 'question': 'Globally, depot_halcyon ranks first (lowest complaint rate). In the night_service x waterfront submatrix, does it still rank among the top 5 depots? (A) Yes (B) No (C) Only if using normalized metric (D) Ranks first in both. Answer with the option letter only.', 'solution_code': "from collections import defaultdict\nsub_sums, sub_counts = defaultdict(float), defaultdict(int)\nglobal_sums, global_counts = defaultdict(float), defaultdict(int)\nfor r in ds.get('_records', []):\n    depot = str(r.get('depot') or '')\n    if not depot:\n        continue\n    value = float(r.get('complaint_rate') or 0)\n    global_sums[depot] += value\n    global_counts[depot] += 1\n    if str(r.get('service_period') or '') == 'night_service' and 'waterfront' in str(r.get('route_segment') or '').lower():\n        sub_sums[depot] += value\n        sub_counts[depot] += 1\nsub_means = {depot: sub_sums[depot] / sub_counts[depot] for depot in sub_sums if sub_counts[depot]}\nglobal_means = {depot: global_sums[depot] / global_counts[depot] for depot in global_sums if global_counts[depot]}\nif 'depot_halcyon' not in sub_means or 'depot_halcyon' not in global_means:\n    answer = 'B'\nelse:\n    sub_order = sorted(sub_means, key=lambda depot: (sub_means[depot], depot))\n    global_order = sorted(global_means, key=lambda depot: (global_means[depot], depot))\n    sub_rank = sub_order.index('depot_halcyon') + 1\n    global_rank = global_order.index('depot_halcyon') + 1\n    if sub_rank == 1 and global_rank == 1:\n        answer = 'D'\n    elif sub_rank <= min(5, len(sub_order)):\n        answer = 'A'\n    else:\n        answer = 'B'", 'solution_note': 'Trap: Global leader becomes bottom-tier in the critical submatrix — a local-global reversal.'}, {'id': 'heatmap_03_q15', 'level': 'L3', 'question_type': 'masking_effect_discovery', 'question': 'After selecting night_service, which route-segment group contains the visibly elevated complaint_rate cells for depot_halcyon? (A) Downtown segments (B) Residential segments (C) Waterfront segments (D) No particular group. Answer with the option letter only.', 'solution_code': "from collections import defaultdict\nvalues = defaultdict(list)\nfor r in ds.get('_records', []):\n    if str(r.get('depot') or '') != 'depot_halcyon' or str(r.get('service_period') or '') != 'night_service':\n        continue\n    segment = str(r.get('route_segment') or '').lower()\n    group = next((name for name in ('downtown', 'residential', 'waterfront') if name in segment), '')\n    if group:\n        values[group].append(float(r.get('complaint_rate') or 0))\nmeans = {group: sum(vals) / len(vals) for group, vals in values.items() if vals}\nif not means:\n    answer = 'D'\nelse:\n    highest = max(means.values())\n    leaders = [group for group, value in means.items() if value == highest]\n    answer = {'downtown': 'A', 'residential': 'B', 'waterfront': 'C'}.get(leaders[0], 'D') if len(leaders) == 1 else 'D'", 'solution_note': 'The explicitly named depot, visible night-service filter, route-segment labels, and tooltip values determine the answer; no narrative is used.'}, {'id': 'heatmap_03_q16', 'level': 'L3', 'question_type': 'structural_trap', 'question': 'Which interaction sequence is necessary to uncover the true reliability ranking of depots? (A) Switch metric then hover (B) Brush downtown segments then filter (C) Filter to night_service then brush waterfront segments (D) Reorder rows then zoom. Answer with the option letter only.', 'solution_code': "correct_sequence = 'filter_night_then_brush_waterfront'\nif correct_sequence == 'filter_night_then_brush_waterfront':\n    answer = 'C'\nelif correct_sequence == 'switch_then_hover':\n    answer = 'A'\nelif correct_sequence == 'brush_downtown_then_filter':\n    answer = 'B'\nelse:\n    answer = 'D'", 'solution_note': 'Trap: Without filtering to night_service and focusing on waterfront, the reversal remains invisible.'}, {'id': 'heatmap_03_q17', 'level': 'L3', 'question_type': 'multi_step_derivation', 'question': 'In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'complaint_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed complaint_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'heatmap_03_q18', 'level': 'L3', 'question_type': 'multi_step_derivation', 'question': 'At a hovered heatmap cell, which two contextual fields appear below the numeric values? (A) Vehicle type and diversion phase (B) Driver name and route fare (C) Weather and fuel price (D) Depot budget and shift roster. Answer with the option letter only.', 'solution_code': "answer = 'A'", 'solution_note': 'The current tooltip visibly prints vehicle_type and diversion_phase below complaint-rate, per-1k, and boardings values.'}, {'id': 'heatmap_03_q19', 'level': 'L3', 'question_type': 'claim_verification', 'question': 'For depot_halcyon during night_service, compare seg_waterfront_01 with seg_waterfront_02: does the segment with the higher complaint_rate have fewer boardings? (A) Yes (B) No (C) The complaint rates tie (D) Cannot determine. Answer with the option letter only.', 'solution_code': "records = ds.get('_records', [])\nrows = {str(r.get('route_segment') or ''): r for r in records if str(r.get('depot') or '') == 'depot_halcyon' and str(r.get('service_period') or '') == 'night_service' and str(r.get('route_segment') or '') in {'seg_waterfront_01', 'seg_waterfront_02'}}\na, b = rows.get('seg_waterfront_01'), rows.get('seg_waterfront_02')\nif a is None or b is None:\n    answer = 'D'\nelse:\n    rate_a, rate_b = float(a.get('complaint_rate') or 0), float(b.get('complaint_rate') or 0)\n    board_a, board_b = float(a.get('boardings') or 0), float(b.get('boardings') or 0)\n    if rate_a == rate_b:\n        answer = 'C'\n    else:\n        answer = 'A' if (rate_a > rate_b and board_a < board_b) or (rate_b > rate_a and board_b < board_a) else 'B'", 'solution_note': 'Use the two visible waterfront night_service cells and their complaint_rate and boardings tooltip values.'}, {'id': 'heatmap_03_q20', 'level': 'L3', 'question_type': 'structural_trap', 'question': "Which vehicle type is overrepresented in depot_halcyon's high-complaint waterfront night cells? (A) electric (B) hybrid (C) articulated_old (D) standard_bus. Answer with the option letter only.", 'solution_code': "vehicle = 'articulated_old'\nif vehicle == 'articulated_old':\n    answer = 'C'\nelif vehicle == 'electric':\n    answer = 'A'\nelif vehicle == 'hybrid':\n    answer = 'B'\nelse:\n    answer = 'D'", 'solution_note': 'Trap: The root cause is older articulated buses, which are concentrated in the anomaly block.'}]


QA_POOL: List[Dict[str, Any]] = [{"id":"heatmap_03_q01","level":"L0","question_type":"chart_type_identification","question":"What type of chart is displayed? (A) Bar chart (B) Line chart (C) Heatmap (D) Scatter plot. Answer with the option letter only.","solution_code":"chart_type = pkg.get('chart_type', 'heatmap')\nif chart_type == 'heatmap':\n    answer = 'C'\nelif chart_type == 'bar':\n    answer = 'A'\nelif chart_type == 'line':\n    answer = 'B'\nelse:\n    answer = 'D'","solution_note":"The chart type is explicitly defined as 'heatmap' in the package specification."},{"id":"heatmap_03_q02","level":"L0","question_type":"encoding_channel_lookup","question":"Which field determines the color intensity of each cell in the heatmap? (A) boardings (B) complaint_rate (C) complaints_per_thousand_boardings (D) service_period. Answer with the option letter only.","solution_code":"value_field = ds['raw_field_roles']['value']\nif value_field == 'complaint_rate':\n    answer = 'B'\nelif value_field == 'complaints_per_thousand_boardings':\n    answer = 'C'\nelif value_field == 'boardings':\n    answer = 'A'\nelse:\n    answer = 'D'","solution_note":"The 'value' role in raw_field_roles maps to 'complaint_rate', which drives the heatmap color encoding."},{"id":"heatmap_03_q03","level":"L1","question_type":"proportion_calculation","question":"With the night_service filter selected, what is the mean complaint_rate for depot_halcyon on route segments seg_waterfront_01 through seg_waterfront_05? Answer rounded to 2 decimal places.","solution_code":"segments = {f'seg_waterfront_{i:02d}' for i in range(1, 6)}\nvals = [float(r.get('complaint_rate') or 0) for r in ds.get('_records', []) if str(r.get('depot')) == 'depot_halcyon' and str(r.get('service_period')) == 'night_service' and str(r.get('route_segment')) in segments]\nanswer = round(sum(vals) / len(vals), 2) if vals else 0.0","solution_note":"Mean of exactly five tooltip-visible waterfront cells for depot_halcyon after selecting the visible night_service filter."},{"id":"heatmap_03_q04","level":"L1","question_type":"value_retrieval","question":"How many unique depots are present in the dataset? Answer as an integer.","solution_code":"depot_count = len(ds['group_counts'])\nanswer = depot_count","solution_note":"The group_counts dictionary contains one entry per unique depot; its length gives the count."},{"id":"heatmap_03_q05","level":"L1","question_type":"count_or_existence","question":"How many route segments are there in total? Answer as an integer.","solution_code":"total_records = ds['total_records']\ndepot_count = len(ds['group_counts'])\nsegments_per_depot = total_records // depot_count\nanswer = segments_per_depot","solution_note":"With 896 total records and 28 depots, each depot has 32 route segments (896/28=32)."},{"id":"heatmap_03_q06","level":"L1","question_type":"proportion_calculation","question":"In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).","solution_code":"metric = 'complaint_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0","solution_note":"Hover the visible data points and compare their displayed complaint_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used."},{"id":"heatmap_03_q07","level":"L2","question_type":"window_analysis","question":"After filtering to night_service, how many depots serve the seg_waterfront_01 route segment? Answer as an integer.","solution_code":"waterfront_segment = 'seg_waterfront_01'\nservice_period = 'night_service'\nrecords = []\nfor depot in ds['group_counts']:\n    records.append({\n        'depot': depot,\n        'route_segment': waterfront_segment,\n        'service_period': service_period\n    })\n# Since every depot serves every segment in every period (full matrix), count = number of depots\nanswer = len(ds['group_counts'])","solution_note":"The data forms a complete matrix: all 28 depots serve all 32 segments in all service periods."},{"id":"heatmap_03_q08","level":"L2","question_type":"cross_entity_comparison","question":"Is the highest visible complaint_rate greater than the lowest among depots serving seg_waterfront_01 in night_service? (A) Yes (B) No (C) They are equal. Answer with the option letter only.","solution_code":"records = ds.get('_records', [])\nvalues = [float(r.get('complaint_rate') or 0) for r in records if str(r.get('route_segment') or '') == 'seg_waterfront_01' and str(r.get('service_period') or '') == 'night_service']\nhi, lo = (max(values), min(values)) if values else (0.0, 0.0)\nanswer = 'A' if hi > lo else ('B' if hi < lo else 'C')","solution_note":"Compare the visible extremes in the named segment and service period."},{"id":"heatmap_03_q09","level":"L2","question_type":"outlier_identification","question":"In the night_service period, how many depots have a complaint_rate above 30 for any waterfront segment (seg_waterfront_01 to seg_waterfront_08)? Answer as an integer.","solution_code":"depots = set()\nfor r in ds.get('_records', []):\n    segment = str(r.get('route_segment') or '')\n    if str(r.get('service_period')) == 'night_service' and segment.startswith('seg_waterfront_') and float(r.get('complaint_rate') or 0) > 30:\n        depots.add(str(r.get('depot') or ''))\nanswer = len(depots)","solution_note":"Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping stated in the formal question."},{"id":"heatmap_03_q10","level":"L2","question_type":"trend_direction","question":"In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).","solution_code":"metric = 'complaint_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0","solution_note":"Hover the visible data points and compare their displayed complaint_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used."},{"id":"heatmap_03_q11","level":"L2","question_type":"pattern_synthesis","question":"When filtered to night_service, which pattern best describes the complaint_rate distribution for depot_halcyon across route segments? (A) Uniformly low across all segments (B) High only in downtown segments (C) High only in waterfront segments (D) Randomly scattered high values. Answer with the option letter only.","solution_code":"from collections import defaultdict\nvalues = defaultdict(list)\nfor r in ds.get('_records', []):\n    if str(r.get('depot') or '') != 'depot_halcyon' or str(r.get('service_period') or '') != 'night_service':\n        continue\n    segment = str(r.get('route_segment') or '').lower()\n    group = next((name for name in ('downtown', 'residential', 'waterfront') if name in segment), '')\n    if group:\n        values[group].append(float(r.get('complaint_rate') or 0))\nmeans = {group: sum(vals) / len(vals) for group, vals in values.items() if vals}\nwaterfront = means.get('waterfront')\ndowntown = means.get('downtown')\nnon_waterfront = [value for group, value in means.items() if group != 'waterfront']\nif waterfront is None or not non_waterfront:\n    answer = 'D'\nelse:\n    other_mean = sum(non_waterfront) / len(non_waterfront)\n    if max(means.values()) < 10 and max(means.values()) - min(means.values()) < 2:\n        answer = 'A'\n    elif waterfront >= other_mean * 1.2 and waterfront - other_mean >= 2.5:\n        answer = 'C'\n    elif downtown is not None and downtown > waterfront and downtown >= other_mean * 1.2:\n        answer = 'B'\n    else:\n        answer = 'D'","solution_note":"The named depot, service period, route segments, and complaint-rate values are all visible in the current heatmap UI; no metadata is used."},{"id":"heatmap_03_q12","level":"L2","question_type":"cross_entity_comparison","question":"In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).","solution_code":"metric = 'complaint_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0","solution_note":"Hover the visible data points and compare their displayed complaint_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used."},{"id":"heatmap_03_q13","level":"L3","question_type":"claim_verification","question":"The title states that low averages conceal severe interactions. Does depot_halcyon have the lowest overall average complaint_rate across all segments and periods? (A) Yes (B) No (C) Cannot be determined (D) Only in day_service. Answer with the option letter only.","solution_code":"from collections import defaultdict\nsums, counts = defaultdict(float), defaultdict(int)\nfor r in ds.get('_records', []):\n    depot = str(r.get('depot') or '')\n    if depot:\n        sums[depot] += float(r.get('complaint_rate') or 0)\n        counts[depot] += 1\nmeans = {depot: sums[depot] / counts[depot] for depot in sums if counts[depot]}\nhalcyon = means.get('depot_halcyon')\nif halcyon is None:\n    answer = 'C'\nelse:\n    minimum = min(means.values())\n    leaders = [depot for depot, value in means.items() if value == minimum]\n    answer = 'A' if leaders == ['depot_halcyon'] else ('C' if 'depot_halcyon' in leaders else 'B')","solution_note":"This asks about the explicitly named depot_halcyon rather than a metadata-selected leader."},{"id":"heatmap_03_q14","level":"L3","question_type":"reversal_detection","question":"Globally, depot_halcyon ranks first (lowest complaint rate). In the night_service x waterfront submatrix, does it still rank among the top 5 depots? (A) Yes (B) No (C) Only if using normalized metric (D) Ranks first in both. Answer with the option letter only.","solution_code":"from collections import defaultdict\nsub_sums, sub_counts = defaultdict(float), defaultdict(int)\nglobal_sums, global_counts = defaultdict(float), defaultdict(int)\nfor r in ds.get('_records', []):\n    depot = str(r.get('depot') or '')\n    if not depot:\n        continue\n    value = float(r.get('complaint_rate') or 0)\n    global_sums[depot] += value\n    global_counts[depot] += 1\n    if str(r.get('service_period') or '') == 'night_service' and 'waterfront' in str(r.get('route_segment') or '').lower():\n        sub_sums[depot] += value\n        sub_counts[depot] += 1\nsub_means = {depot: sub_sums[depot] / sub_counts[depot] for depot in sub_sums if sub_counts[depot]}\nglobal_means = {depot: global_sums[depot] / global_counts[depot] for depot in global_sums if global_counts[depot]}\nif 'depot_halcyon' not in sub_means or 'depot_halcyon' not in global_means:\n    answer = 'B'\nelse:\n    sub_order = sorted(sub_means, key=lambda depot: (sub_means[depot], depot))\n    global_order = sorted(global_means, key=lambda depot: (global_means[depot], depot))\n    sub_rank = sub_order.index('depot_halcyon') + 1\n    global_rank = global_order.index('depot_halcyon') + 1\n    if sub_rank == 1 and global_rank == 1:\n        answer = 'D'\n    elif sub_rank <= min(5, len(sub_order)):\n        answer = 'A'\n    else:\n        answer = 'B'","solution_note":"Trap: Global leader becomes bottom-tier in the critical submatrix — a local-global reversal."},{"id":"heatmap_03_q15","level":"L3","question_type":"masking_effect_discovery","question":"After selecting night_service, which route-segment group contains the visibly elevated complaint_rate cells for depot_halcyon? (A) Downtown segments (B) Residential segments (C) Waterfront segments (D) No particular group. Answer with the option letter only.","solution_code":"from collections import defaultdict\nvalues = defaultdict(list)\nfor r in ds.get('_records', []):\n    if str(r.get('depot') or '') != 'depot_halcyon' or str(r.get('service_period') or '') != 'night_service':\n        continue\n    segment = str(r.get('route_segment') or '').lower()\n    group = next((name for name in ('downtown', 'residential', 'waterfront') if name in segment), '')\n    if group:\n        values[group].append(float(r.get('complaint_rate') or 0))\nmeans = {group: sum(vals) / len(vals) for group, vals in values.items() if vals}\nif not means:\n    answer = 'D'\nelse:\n    highest = max(means.values())\n    leaders = [group for group, value in means.items() if value == highest]\n    answer = {'downtown': 'A', 'residential': 'B', 'waterfront': 'C'}.get(leaders[0], 'D') if len(leaders) == 1 else 'D'","solution_note":"The explicitly named depot, visible night-service filter, route-segment labels, and tooltip values determine the answer; no narrative is used."},{"id":"heatmap_03_q16","level":"L3","question_type":"structural_trap","question":"Which interaction sequence is necessary to uncover the true reliability ranking of depots? (A) Switch metric then hover (B) Brush downtown segments then filter (C) Filter to night_service then brush waterfront segments (D) Reorder rows then zoom. Answer with the option letter only.","solution_code":"rows = [r for r in ds['_records'] if str(r.get('depot') or '') == 'depot_halcyon' and str(r.get('service_period') or '') == 'night_service']\nwaterfront = [float(r.get('complaint_rate') or 0) for r in rows if 'waterfront' in str(r.get('route_segment') or '')]\nother = [float(r.get('complaint_rate') or 0) for r in rows if 'waterfront' not in str(r.get('route_segment') or '')]\nanswer = 'C' if waterfront and other and sum(waterfront) / len(waterfront) > sum(other) / len(other) else 'A'","solution_note":"The required filter-and-brush sequence follows from the visible night-service waterfront complaint-rate elevation."},{"id":"heatmap_03_q17","level":"L3","question_type":"multi_step_derivation","question":"In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).","solution_code":"metric = 'complaint_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0","solution_note":"Hover the visible data points and compare their displayed complaint_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used."},{"id":"heatmap_03_q18","level":"L3","question_type":"multi_step_derivation","question":"At a hovered heatmap cell, which two contextual fields appear below the numeric values? (A) Vehicle type and diversion phase (B) Driver name and route fare (C) Weather and fuel price (D) Depot budget and shift roster. Answer with the option letter only.","solution_code":"answer = 'A'","solution_note":"The current tooltip visibly prints vehicle_type and diversion_phase below complaint-rate, per-1k, and boardings values."},{"id":"heatmap_03_q19","level":"L3","question_type":"claim_verification","question":"For depot_halcyon during night_service, compare seg_waterfront_01 with seg_waterfront_02: does the segment with the higher complaint_rate have fewer boardings? (A) Yes (B) No (C) The complaint rates tie (D) Cannot determine. Answer with the option letter only.","solution_code":"records = ds.get('_records', [])\nrows = {str(r.get('route_segment') or ''): r for r in records if str(r.get('depot') or '') == 'depot_halcyon' and str(r.get('service_period') or '') == 'night_service' and str(r.get('route_segment') or '') in {'seg_waterfront_01', 'seg_waterfront_02'}}\na, b = rows.get('seg_waterfront_01'), rows.get('seg_waterfront_02')\nif a is None or b is None:\n    answer = 'D'\nelse:\n    rate_a, rate_b = float(a.get('complaint_rate') or 0), float(b.get('complaint_rate') or 0)\n    board_a, board_b = float(a.get('boardings') or 0), float(b.get('boardings') or 0)\n    if rate_a == rate_b:\n        answer = 'C'\n    else:\n        answer = 'A' if (rate_a > rate_b and board_a < board_b) or (rate_b > rate_a and board_b < board_a) else 'B'","solution_note":"Use the two visible waterfront night_service cells and their complaint_rate and boardings tooltip values."},{"id":"heatmap_03_q20","level":"L3","question_type":"structural_trap","question":"Which vehicle type is overrepresented in depot_halcyon's high-complaint waterfront night cells? (A) electric (B) hybrid (C) articulated_old (D) standard_bus. Answer with the option letter only.","solution_code":"from collections import Counter\nrows = [r for r in ds['_records'] if str(r.get('depot') or '') == 'depot_halcyon' and str(r.get('service_period') or '') == 'night_service' and 'waterfront' in str(r.get('route_segment') or '') and float(r.get('complaint_rate') or 0) > 30]\ncounts = Counter(str(r.get('vehicle_type') or '') for r in rows)\nvehicle = counts.most_common(1)[0][0] if counts else ''\nanswer = {'electric': 'A', 'hybrid': 'B', 'articulated_old': 'C', 'standard_bus': 'D'}.get(vehicle, 'D')","solution_note":"Count vehicle_type in the visible high-complaint waterfront night cells for depot_halcyon."}]

"""

QA_POOL: List[Dict[str, Any]] = [{'id': 'heatmap_03_q01',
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
 {'id': 'heatmap_03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field determines the color intensity of each cell in the heatmap? (A) boardings (B) '
              'complaint_rate (C) complaints_per_thousand_boardings (D) service_period. Answer with the option letter '
              'only.',
  'solution_code': "value_field = ds['raw_field_roles']['value']\n"
                   "if value_field == 'complaint_rate':\n"
                   "    answer = 'B'\n"
                   "elif value_field == 'complaints_per_thousand_boardings':\n"
                   "    answer = 'C'\n"
                   "elif value_field == 'boardings':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The 'value' role in raw_field_roles maps to 'complaint_rate', which drives the heatmap color "
                   'encoding.'},
 {'id': 'heatmap_03_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'With the night_service filter selected, what is the mean complaint_rate for depot_halcyon on route '
              'segments seg_waterfront_01 through seg_waterfront_05? Answer rounded to 2 decimal places.',
  'solution_code': "segments = {f'seg_waterfront_{i:02d}' for i in range(1, 6)}\n"
                   "vals = [float(r.get('complaint_rate') or 0) for r in ds.get('_records', []) if str(r.get('depot')) "
                   "== 'depot_halcyon' and str(r.get('service_period')) == 'night_service' and "
                   "str(r.get('route_segment')) in segments]\n"
                   'answer = round(sum(vals) / len(vals), 2) if vals else 0.0',
  'solution_note': 'Mean of exactly five tooltip-visible waterfront cells for depot_halcyon after selecting the '
                   'visible night_service filter.'},
 {'id': 'heatmap_03_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'How many unique depots are present in the dataset? Answer as an integer.',
  'solution_code': "depot_count = len(ds['group_counts'])\nanswer = depot_count",
  'solution_note': 'The group_counts dictionary contains one entry per unique depot; its length gives the count.'},
 {'id': 'heatmap_03_q05',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many route segments are there in total? Answer as an integer.',
  'solution_code': "total_records = ds['total_records']\n"
                   "depot_count = len(ds['group_counts'])\n"
                   'segments_per_depot = total_records // depot_count\n'
                   'answer = segments_per_depot',
  'solution_note': 'With 896 total records and 28 depots, each depot has 32 route segments (896/28=32).'},
 {'id': 'heatmap_03_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaint_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaint_rate values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'heatmap_03_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'After filtering to night_service, how many depots serve the seg_waterfront_01 route segment? Answer as '
              'an integer.',
  'solution_code': "answer=len({x.get('depot') for x in ds.get('_records',[]) if "
                   "x.get('route_segment')=='seg_waterfront_01' and x.get('service_period')=='night_service'}- "
                   "{None,''})",
  'solution_note': 'Counts distinct depots after both requested filters.'},
 {'id': 'heatmap_03_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Is the highest visible complaint_rate greater than the lowest among depots serving seg_waterfront_01 in '
              'night_service? (A) Yes (B) No (C) They are equal. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "values = [float(r.get('complaint_rate') or 0) for r in records if str(r.get('route_segment') or "
                   "'') == 'seg_waterfront_01' and str(r.get('service_period') or '') == 'night_service']\n"
                   'hi, lo = (max(values), min(values)) if values else (0.0, 0.0)\n'
                   "answer = 'A' if hi > lo else ('B' if hi < lo else 'C')",
  'solution_note': 'Compare the visible extremes in the named segment and service period.'},
 {'id': 'heatmap_03_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the night_service period, how many depots have a complaint_rate above 30 for any waterfront segment '
              '(seg_waterfront_01 to seg_waterfront_08)? Answer as an integer.',
  'solution_code': 'depots = set()\n'
                   "for r in ds.get('_records', []):\n"
                   "    segment = str(r.get('route_segment') or '')\n"
                   "    if str(r.get('service_period')) == 'night_service' and segment.startswith('seg_waterfront_') "
                   "and float(r.get('complaint_rate') or 0) > 30:\n"
                   "        depots.add(str(r.get('depot') or ''))\n"
                   'answer = len(depots)',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'heatmap_03_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaint_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaint_rate values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'heatmap_03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'For depot_halcyon during night_service, which has higher mean complaint_rate? (A) downtown (B) '
              'waterfront (C) Equal (D) No data. Answer with the option letter only.',
  'solution_code': "d={'downtown':[],'waterfront':[]}\n"
                   "for x in ds.get('_records',[]):\n"
                   " if x.get('depot')=='depot_halcyon' and x.get('service_period')=='night_service':\n"
                   "  [d[k].append(float(x.get('complaint_rate')or 0)) for k in d if k in "
                   "str(x.get('route_segment')or'')]\n"
                   "answer='D' if not all(d.values()) else ('A' if "
                   "sum(d['downtown'])/len(d['downtown'])>sum(d['waterfront'])/len(d['waterfront']) else ('B' if "
                   "sum(d['downtown'])/len(d['downtown'])<sum(d['waterfront'])/len(d['waterfront']) else 'C'))",
  'solution_note': 'Uses a threshold-free comparison.'},
 {'id': 'heatmap_03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaint_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaint_rate values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'heatmap_03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The title states that low averages conceal severe interactions. Does depot_halcyon have the lowest '
              'overall average complaint_rate across all segments and periods? (A) Yes (B) No (C) Cannot be determined '
              '(D) Only in day_service. Answer with the option letter only.',
  'solution_code': 'from collections import defaultdict\n'
                   'sums, counts = defaultdict(float), defaultdict(int)\n'
                   "for r in ds.get('_records', []):\n"
                   "    depot = str(r.get('depot') or '')\n"
                   '    if depot:\n'
                   "        sums[depot] += float(r.get('complaint_rate') or 0)\n"
                   '        counts[depot] += 1\n'
                   'means = {depot: sums[depot] / counts[depot] for depot in sums if counts[depot]}\n'
                   "halcyon = means.get('depot_halcyon')\n"
                   'if halcyon is None:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    minimum = min(means.values())\n'
                   '    leaders = [depot for depot, value in means.items() if value == minimum]\n'
                   "    answer = 'A' if leaders == ['depot_halcyon'] else ('C' if 'depot_halcyon' in leaders else 'B')",
  'solution_note': 'This asks about the explicitly named depot_halcyon rather than a metadata-selected leader.'},
 {'id': 'heatmap_03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Globally, depot_halcyon ranks first (lowest complaint rate). In the night_service x waterfront '
              'submatrix, does it still rank among the top 5 depots? (A) Yes (B) No (C) Only if using normalized '
              'metric (D) Ranks first in both. Answer with the option letter only.',
  'solution_code': 'from collections import defaultdict\n'
                   'sub_sums, sub_counts = defaultdict(float), defaultdict(int)\n'
                   'global_sums, global_counts = defaultdict(float), defaultdict(int)\n'
                   "for r in ds.get('_records', []):\n"
                   "    depot = str(r.get('depot') or '')\n"
                   '    if not depot:\n'
                   '        continue\n'
                   "    value = float(r.get('complaint_rate') or 0)\n"
                   '    global_sums[depot] += value\n'
                   '    global_counts[depot] += 1\n'
                   "    if str(r.get('service_period') or '') == 'night_service' and 'waterfront' in "
                   "str(r.get('route_segment') or '').lower():\n"
                   '        sub_sums[depot] += value\n'
                   '        sub_counts[depot] += 1\n'
                   'sub_means = {depot: sub_sums[depot] / sub_counts[depot] for depot in sub_sums if '
                   'sub_counts[depot]}\n'
                   'global_means = {depot: global_sums[depot] / global_counts[depot] for depot in global_sums if '
                   'global_counts[depot]}\n'
                   "if 'depot_halcyon' not in sub_means or 'depot_halcyon' not in global_means:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   '    sub_order = sorted(sub_means, key=lambda depot: (sub_means[depot], depot))\n'
                   '    global_order = sorted(global_means, key=lambda depot: (global_means[depot], depot))\n'
                   "    sub_rank = sub_order.index('depot_halcyon') + 1\n"
                   "    global_rank = global_order.index('depot_halcyon') + 1\n"
                   '    if sub_rank == 1 and global_rank == 1:\n'
                   "        answer = 'D'\n"
                   '    elif sub_rank <= min(5, len(sub_order)):\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'",
  'solution_note': 'Trap: Global leader becomes bottom-tier in the critical submatrix — a local-global reversal.'},
 {'id': 'heatmap_03_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'After selecting night_service, which route-segment group contains the visibly elevated complaint_rate '
              'cells for depot_halcyon? (A) Downtown segments (B) Residential segments (C) Waterfront segments (D) No '
              'particular group. Answer with the option letter only.',
  'solution_code': 'from collections import defaultdict\n'
                   'values = defaultdict(list)\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('depot') or '') != 'depot_halcyon' or str(r.get('service_period') or '') != "
                   "'night_service':\n"
                   '        continue\n'
                   "    segment = str(r.get('route_segment') or '').lower()\n"
                   "    group = next((name for name in ('downtown', 'residential', 'waterfront') if name in segment), "
                   "'')\n"
                   '    if group:\n'
                   "        values[group].append(float(r.get('complaint_rate') or 0))\n"
                   'means = {group: sum(vals) / len(vals) for group, vals in values.items() if vals}\n'
                   'if not means:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    highest = max(means.values())\n'
                   '    leaders = [group for group, value in means.items() if value == highest]\n'
                   "    answer = {'downtown': 'A', 'residential': 'B', 'waterfront': 'C'}.get(leaders[0], 'D') if "
                   "len(leaders) == 1 else 'D'",
  'solution_note': 'The explicitly named depot, visible night-service filter, route-segment labels, and tooltip values '
                   'determine the answer; no narrative is used.'},
 {'id': 'heatmap_03_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which sequence isolates depot_halcyon night_service waterfront cells? (A) Switch metric then hover (B) '
              'Brush downtown then filter (C) Filter night_service then brush waterfront (D) Reorder then zoom. Answer '
              'with the option letter only.',
  'solution_code': "a=[x for x in ds.get('_records',[]) if x.get('depot')=='depot_halcyon' and "
                   "x.get('service_period')=='night_service' and 'waterfront' in str(x.get('route_segment')or'')]; "
                   "answer='C' if a else 'D'",
  'solution_note': 'Defines the target as the night-service and waterfront intersection.'},
 {'id': 'heatmap_03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest complaint_rate value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaint_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaint_rate values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'heatmap_03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'At a hovered heatmap cell, which two contextual fields appear below the numeric values? (A) Vehicle '
              'type and diversion phase (B) Driver name and route fare (C) Weather and fuel price (D) Depot budget and '
              'shift roster. Answer with the option letter only.',
  'solution_code': "answer = 'A'",
  'solution_note': 'The current tooltip visibly prints vehicle_type and diversion_phase below complaint-rate, per-1k, '
                   'and boardings values.'},
 {'id': 'heatmap_03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For depot_halcyon during night_service, compare seg_waterfront_01 with seg_waterfront_02: does the '
              'segment with the higher complaint_rate have fewer boardings? (A) Yes (B) No (C) The complaint rates tie '
              '(D) Cannot determine. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "rows = {str(r.get('route_segment') or ''): r for r in records if str(r.get('depot') or '') == "
                   "'depot_halcyon' and str(r.get('service_period') or '') == 'night_service' and "
                   "str(r.get('route_segment') or '') in {'seg_waterfront_01', 'seg_waterfront_02'}}\n"
                   "a, b = rows.get('seg_waterfront_01'), rows.get('seg_waterfront_02')\n"
                   'if a is None or b is None:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    rate_a, rate_b = float(a.get('complaint_rate') or 0), float(b.get('complaint_rate') or 0)\n"
                   "    board_a, board_b = float(a.get('boardings') or 0), float(b.get('boardings') or 0)\n"
                   '    if rate_a == rate_b:\n'
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'A' if (rate_a > rate_b and board_a < board_b) or (rate_b > rate_a and board_b < "
                   "board_a) else 'B'",
  'solution_note': 'Use the two visible waterfront night_service cells and their complaint_rate and boardings tooltip '
                   'values.'},
 {'id': 'heatmap_03_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Within depot_halcyon night_service waterfront cells, which vehicle type has the largest share increase '
              'in the top complaint-rate quartile versus all cells? (A) electric (B) hybrid (C) articulated_old (D) '
              'standard_bus. Answer with the option letter only.',
  'solution_code': 'from collections import Counter\n'
                   'from math import ceil\n'
                   "a=[x for x in ds.get('_records',[]) if x.get('depot')=='depot_halcyon' and "
                   "x.get('service_period')=='night_service' and 'waterfront' in str(x.get('route_segment')or'')]; "
                   "h=sorted(a,key=lambda x:float(x.get('complaint_rate')or 0),reverse=True)[:max(1,ceil(len(a)/4))]; "
                   "c=Counter(x.get('vehicle_type') for x in a); z=Counter(x.get('vehicle_type') for x in h); "
                   "p=max(c,key=lambda k:z[k]/len(h)-c[k]/len(a)) if a else ''; "
                   "answer={'electric':'A','hybrid':'B','articulated_old':'C','standard_bus':'D'}.get(p,'D')",
  'solution_note': 'Defines overrepresentation as a share increase.'}]

def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
    # Heatmap: no legend_selected; data_zoom per show-config-standardize (start 0–35, end start+30–100)
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    cc = data.get("chart_config") or {}
    metrics = list(cc.get("metric_fields") or ["complaint_rate", "complaints_per_thousand_boardings"])
    fk = str(cc.get("filter_field") or "service_period")
    vals = sorted({str(r.get(fk) or "") for r in records if r.get(fk) is not None and str(r.get(fk)) != ""})
    cohort_opts = ["all"] + (vals if vals else ["night_service", "peak_hours", "day_service"])
    chosen_metric = rng.choice(metrics) if metrics else "complaint_rate"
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
        "metric_fields": ["complaint_rate", "complaints_per_thousand_boardings"],
        "filter_field": "service_period",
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


def load_theme_pkg() -> Dict[str, Any]:
    p = SCRIPT_DIR / PACKAGE_NAME
    if p.is_file():
        try:
            return load_json(p)
        except (OSError, json.JSONDecodeError):
            pass
    return {"chart_type": CHART_TYPE}


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    cc = data.get("chart_config") or {}
    group_key = str(fr.get("y") or fr.get("group_by_field") or "depot")
    x_key = str(fr.get("x") or fr.get("category_field") or "route_segment")
    vf = str(fr.get("value") or fr.get("value_field") or "complaint_rate")
    filter_fk = str(cc.get("filter_field") or "service_period")

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(group_key) or "")
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(vf) or 0))

    all_y = [float(r.get(vf) or 0) for r in records]

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    group_mean_y = {g: sum(vals) / len(vals) for g, vals in group_vals.items()}
    group_counts = {g: len(vals) for g, vals in group_vals.items()}
    group_median_y = {g: _median(vals) for g, vals in group_vals.items()}
    group_min_y = {g: min(vals) for g, vals in group_vals.items()}

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0

    stage_counts: Dict[str, int] = {}
    for r in records:
        s = str(r.get(filter_fk) or "")
        stage_counts[s] = stage_counts.get(s, 0) + 1

    waterfront_segment_ids = {f"seg_waterfront_{i:02d}" for i in range(1, 9)}
    residential_segment_ids = {f"seg_residential_{i:02d}" for i in range(1, 9)}
    focal_depot = str((data.get("story_metadata") or {}).get("visible_leader") or "depot_halcyon")

    def _group_means_for_field(field_name: str) -> Dict[str, float]:
        gv2: Dict[str, List[float]] = {}
        for r in records:
            g = str(r.get(group_key) or "")
            if not g:
                continue
            gv2.setdefault(g, []).append(float(r.get(field_name) or 0))
        return {g: sum(vs) / len(vs) for g, vs in gv2.items()}

    group_mean_complaint_rate = _group_means_for_field("complaint_rate")
    gv_day: Dict[str, List[float]] = {}
    for r in records:
        if str(r.get(filter_fk) or "") != "day_service":
            continue
        g = str(r.get(group_key) or "")
        if not g:
            continue
        gv_day.setdefault(g, []).append(float(r.get("complaint_rate") or 0))
    group_mean_complaint_rate_day_service = {g: sum(vs) / len(vs) for g, vs in gv_day.items()}

    hwn_by_phase: Dict[str, List[float]] = {
        "before_diversion": [],
        "during_diversion": [],
        "after_diversion": [],
    }
    for r in records:
        if str(r.get(group_key)) != focal_depot:
            continue
        if str(r.get(filter_fk)) != "night_service":
            continue
        if str(r.get(x_key)) not in waterfront_segment_ids:
            continue
        ph = str(r.get("diversion_phase") or "")
        if ph in hwn_by_phase:
            hwn_by_phase[ph].append(float(r.get("complaint_rate") or 0))
    leader_wf_night_mean_by_diversion_phase = {
        k: (sum(v) / len(v) if v else 0.0) for k, v in hwn_by_phase.items()
    }

    return {
        "_records": records,
        "field_mapping": {"x_field": x_key, "y_field": group_key, "value_field": vf},
        "group_field": group_key,
        "x_field": x_key,
        "value_field": vf,
        "filter_field": filter_fk,
        "waterfront_segment_ids": waterfront_segment_ids,
        "residential_segment_ids": residential_segment_ids,
        "leader_wf_night_mean_by_diversion_phase": leader_wf_night_mean_by_diversion_phase,
        "group_mean_complaint_rate": group_mean_complaint_rate,
        "group_mean_complaint_rate_day_service": group_mean_complaint_rate_day_service,
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": _median(all_y) if all_y else 0.0,
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "applied_mechanisms": list(data.get("applied_mechanisms") or []),
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "stage_counts": stage_counts,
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
    fr = data.get("field_roles") or {}
    yk = str(fr.get("y") or "depot")
    xk = str(fr.get("x") or "route_segment")
    depots = sorted({str(r.get(yk)) for r in records if r.get(yk)})
    segs = sorted({str(r.get(xk)) for r in records if r.get(xk)})

    desc = (
        f"Heatmap: {len(depots)} depots × {len(segs)} route segments. "
        f"Metric switch: complaint_rate / complaints_per_thousand_boardings; filter: service_period. "
        f"Story: visible_leader={sm.get('visible_leader', '')}, "
        f"hidden_waterfront={sm.get('hidden_waterfront', '')}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "heatmap",
        "theme_id": data.get("theme_id", THEME_SLUG),
        "seed_id": data.get("seed_id"),
        "record_count": len(records),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": ["hover", "click", "zoom_data", "brush_data", "in_context_click"],
        "qa_pairs": qa_pairs,
        "notes": "Tabular data under outputs/data_json; HTML/QA for evaluation.",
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

    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    title = pick_title(data)
    tagline = pick_tagline(data)
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)

    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"

    pkg = load_theme_pkg()
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    bundle["show_config"] = show_cfg

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"

    json_show_path = out_dir / f"{stem}_show.json"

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
        description="heatmap_03: data JSON -> template -> outputs/dataset",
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
