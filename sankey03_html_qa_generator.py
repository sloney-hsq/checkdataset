#!/usr/bin/env python3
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

THEME_ID = "sankey03"
CHART_TYPE = "sankey"
TEMPLATE_NAME = "sankey03_template.html"
QA_SAMPLE_SIZE = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_RE = SCRIPT_DIR / "zzz_sankey_03_package_re.json"
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"

# QA pool embedded below (sankey03_qa.json kept for reference / external tooling only).
_EMBEDDED_QA_POOL: List[Dict[str, Any]] = [
    {
        "id": "sankey03_q01",
        "level": "L0",
        "question_type": "chart_type_identification",
        "question": "What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Sankey diagram  (D) Scatter plot.",
        "solution_code": (
            "ct = str(pkg.get('chart_type', 'sankey') or 'sankey')\n"
            "m = {'bar': 'A', 'line': 'B', 'sankey': 'C', 'scatter': 'D'}\n"
            "answer = m.get(ct, 'D')"
        ),
        "solution_note": "The chart type is explicitly defined as 'sankey' in the package specification.",
    },
    {
        "id": "sankey03_q02",
        "level": "L0",
        "question_type": "encoding_channel_lookup",
        "question": "Which field determines the color encoding of the flows in the default view? (A) stage_code  (B) flow_volume  (C) recruitment_source  (D) path_efficiency.",
        "solution_code": (
            "roles = ds.get('raw_field_roles') or {}\n"
            "channel_field = str(roles.get('channel') or roles.get('group') or '').strip()\n"
            "if channel_field == 'recruitment_source':\n"
            "    answer = \"C\"\n"
            "elif channel_field == 'stage_code':\n"
            "    answer = \"A\"\n"
            "elif channel_field == 'flow_volume':\n"
            "    answer = \"B\"\n"
            "else:\n"
            "    answer = \"D\""
        ),
        "solution_note": "The 'channel' role in raw_field_roles maps to 'recruitment_source', which drives color encoding.",
    },
    {
        "id": "sankey03_q03",
        "level": "L1",
        "question_type": "encoding_channel_lookup",
        "question": "Which field controls the width of the flow links in this chart by default? (A) path_efficiency  (B) recruitment_source  (C) flow_volume  (D) stage_code.",
        "solution_code": (
            "default_y = str((ds.get('field_mapping') or {}).get('y_field') or 'flow_volume')\n"
            "if default_y == 'flow_volume':\n"
            "    answer = 'C'\n"
            "elif default_y == 'path_efficiency':\n"
            "    answer = 'A'\n"
            "elif default_y == 'recruitment_source':\n"
            "    answer = 'B'\n"
            "else:\n"
            "    answer = 'D'"
        ),
        "solution_note": "The y_field in field_mapping gives the default metric; flow_volume is the default width driver.",
    },
    {
        "id": "sankey03_q04",
        "level": "L1",
        "question_type": "extremum_identification",
        "question": "What is the minimum flow_volume value across all records? Answer as a decimal.",
        "solution_code": "answer = round(ds['y_global']['min'], 4)",
        "solution_note": "The global minimum flow_volume is precomputed in y_global stats.",
    },
    {
        "id": "sankey03_q05",
        "level": "L1",
        "question_type": "extremum_identification",
        "question": "What is the maximum flow_volume value among all records? Answer as a decimal.",
        "solution_code": "answer = round(ds['y_global']['max'], 4)",
        "solution_note": "The global maximum flow_volume is precomputed in y_global stats.",
    },
    {
        "id": "sankey03_q06",
        "level": "L1",
        "question_type": "value_retrieval",
        "question": "Among campus_fair recruitment-source links, sort by link_id ascending and use the first 8 records only. What is their mean flow_volume?",
        "solution_code": "records = [r for r in ds.get('_records', []) if str(r.get('recruitment_source') or '') == 'campus_fair']\nrecords.sort(key=lambda r: str(r.get('link_id') or ''))\nrecords = records[:8]\nanswer = round(sum(float(r.get('flow_volume') or 0) for r in records) / len(records), 4) if records else 0.0",
        "solution_note": "The calculation uses at most eight explicitly ordered campus_fair links.",
    },
    {
        "id": "sankey03_q07",
        "level": "L2",
        "question_type": "pattern_synthesis",
        "question": "Among the pipeline stages in this dataset, which has the most records? (A) preparatory  (B) specialization  (C) placement  (D) certification.",
        "solution_code": (
            "sc = ds['stage_counts']\n"
            "opts = ('preparatory', 'specialization', 'placement', 'certification')\n"
            "top = max(opts, key=lambda s: sc.get(s, 0))\n"
            "m = {'preparatory': 'A', 'specialization': 'B', 'placement': 'C', 'certification': 'D'}\n"
            "answer = m.get(top, 'D')"
        ),
        "solution_note": "Argmax of stage_counts among the four named stages; maps to A-D.",
    },
    {
        "id": "sankey03_q08",
        "level": "L2",
        "question_type": "cross_entity_comparison",
        "question": "For online_referral and employer_sponsored separately, sort links by link_id and take the first 4 of each. What is the mean flow_volume difference (online_referral minus employer_sponsored)?",
        "solution_code": (
            "records = ds.get('_records', [])\n"
            "a = sorted([r for r in records if str(r.get('recruitment_source') or '') == 'online_referral'], key=lambda r: str(r.get('link_id') or ''))[:4]\n"
            "b = sorted([r for r in records if str(r.get('recruitment_source') or '') == 'employer_sponsored'], key=lambda r: str(r.get('link_id') or ''))[:4]\n"
            "ma = sum(float(r.get('flow_volume') or 0) for r in a) / len(a) if a else 0.0\n"
            "mb = sum(float(r.get('flow_volume') or 0) for r in b) / len(b) if b else 0.0\n"
            "answer = round(ma - mb, 4)"
        ),
        "solution_note": "Four explicitly ordered links per named source keep the total tooltip budget at eight.",
    },
    {
        "id": "sankey03_q09",
        "level": "L2",
        "question_type": "outlier_identification",
        "question": "What is the minimum flow_volume value for the community_partner recruitment source? Answer as a decimal.",
        "solution_code": (
            "min_val = ds['group_min_y'].get('community_partner', 0)\n"
            "answer = round(min_val, 4)"
        ),
        "solution_note": "Group minimum flow_volume for community_partner is precomputed.",
    },
    {
        "id": "sankey03_q10",
        "level": "L2",
        "question_type": "value_retrieval",
        "question": "What is the median flow_volume for the walk_in recruitment source? Answer as a decimal.",
        "solution_code": "answer = round(float(ds['group_median_y'].get('walk_in', 0.0)), 4)",
        "solution_note": "Median flow_volume for walk_in is precomputed in group_median_y.",
    },
    {
        "id": "sankey03_q11",
        "level": "L2",
        "question_type": "pattern_synthesis",
        "question": "Which recruitment source has the highest mean flow_volume? (A) campus_fair  (B) community_partner  (C) employer_sponsored  (D) online_referral.",
        "solution_code": (
            "cands = ('campus_fair', 'community_partner', 'employer_sponsored', 'online_referral')\n"
            "means = ds['group_mean_y']\n"
            "neg_inf = -1e100\n"
            "top_source = max(cands, key=lambda s: float(means.get(s, neg_inf)))\n"
            "if top_source == 'online_referral':\n"
            "    answer = \"D\"\n"
            "elif top_source == 'campus_fair':\n"
            "    answer = \"A\"\n"
            "elif top_source == 'employer_sponsored':\n"
            "    answer = \"C\"\n"
            "else:\n"
            "    answer = \"B\""
        ),
        "solution_note": "Argmax over the four listed sources (missing keys score as -inf sentinel); maps to A–D.",
    },
    {
        "id": "sankey03_q12",
        "level": "L2",
        "question_type": "cross_entity_comparison",
        "question": "Which recruitment source has the most records? (A) campus_fair  (B) community_partner  (C) employer_sponsored  (D) online_referral.",
        "solution_code": (
            "cands = ('campus_fair', 'community_partner', 'employer_sponsored', 'online_referral')\n"
            "counts = ds['group_counts']\n"
            "neg_inf = -1e100\n"
            "top_source = max(cands, key=lambda s: float(counts.get(s, neg_inf)))\n"
            "if top_source == 'online_referral':\n"
            "    answer = \"D\"\n"
            "elif top_source == 'employer_sponsored':\n"
            "    answer = \"C\"\n"
            "elif top_source == 'campus_fair':\n"
            "    answer = \"A\"\n"
            "else:\n"
            "    answer = \"B\""
        ),
        "solution_note": "Restrict to the four listed sources; argmax of group_counts among those keys maps to A–D.",
    },
    {
        "id": "sankey03_q13",
        "level": "L3",
        "question_type": "claim_verification",
        "question": "When ranking recruitment sources by mean path_efficiency on certification-stage rows only (certification efficiency), is employer_sponsored uniquely the highest among sources that have certification rows? (A) Yes  (B) No  (C) Cannot be determined  (D) Depends on conditions (tie for highest).",
        "solution_code": (
            "means = {k: float(v) for k, v in (ds.get('cert_eff_mean_by_source') or {}).items()}\n"
            "if 'employer_sponsored' not in means:\n"
            "    answer = \"C\"\n"
            "else:\n"
            "    emp = means['employer_sponsored']\n"
            "    best = max(means.values())\n"
            "    n_best = sum(1 for v in means.values() if abs(v - best) < 1e-12)\n"
            "    if abs(emp - best) < 1e-12 and n_best == 1:\n"
            "        answer = \"A\"\n"
            "    elif abs(emp - best) < 1e-12 and n_best > 1:\n"
            "        answer = \"D\"\n"
            "    else:\n"
            "        answer = \"B\""
        ),
        "solution_note": "A/B from story_metadata cert-efficiency ordering; C if either source lacks certification rows; D on tie (Depends on conditions).",
    },
    {
        "id": "sankey03_q14",
        "level": "L3",
        "question_type": "reversal_detection",
        "question": "In the default view, online_referral appears dominant by volume. Does it also lead in certification efficiency? (A) Yes  (B) No  (C) Cannot be determined  (D) Only in some scenarios.",
        "solution_code": (
            "means = ds.get('cert_eff_mean_by_source') or {}\n"
            "if not means:\n"
            "    answer = \"C\"\n"
            "elif 'online_referral' not in means:\n"
            "    answer = \"C\"\n"
            "else:\n"
            "    online_m = float(means['online_referral'])\n"
            "    best_v = max(float(v) for v in means.values())\n"
            "    n_tie = sum(1 for v in means.values() if abs(float(v) - best_v) < 1e-12)\n"
            "    if abs(online_m - best_v) < 1e-12 and n_tie > 1:\n"
            "        answer = \"D\"\n"
            "    elif abs(online_m - best_v) < 1e-12:\n"
            "        answer = \"A\"\n"
            "    else:\n"
            "        answer = \"B\""
        ),
        "solution_note": "Cert-stage mean path_efficiency: C if missing data; A sole leader online; B not leader; D tied max among multiple sources.",
    },
    {
        "id": "sankey03_q15",
        "level": "L3",
        "question_type": "masking_effect_discovery",
        "question": "The apprenticeship hub appears stable in aggregate. Does filtering by recruitment_source reveal consistent downstream behavior across all sources? (A) Yes  (B) No  (C) Only for major sources  (D) Only after events.",
        "solution_code": (
            "means = ds.get('cert_eff_mean_by_source') or {}\n"
            "vals = sorted(float(v) for v in means.values())\n"
            "spread = (vals[-1] - vals[0]) if len(vals) >= 2 else 0.0\n"
            "vis = str(ds['story_metadata'].get('visible_leader_source') or '').strip()\n"
            "hid = str(ds['story_metadata'].get('hidden_winner_efficiency_source') or '').strip()\n"
            "if len(vals) < 2:\n"
            "    answer = \"B\"\n"
            "elif spread > 1e-6 or (vis and hid and vis != hid):\n"
            "    answer = \"B\"\n"
            "else:\n"
            "    answer = \"A\""
        ),
        "solution_note": "Theme trap: source-conditioned downstream paths diverge (e.g. volume vs certification efficiency), so aggregate hub stability is misleading.",
    },
    {
        "id": "sankey03_q16",
        "level": "L3",
        "question_type": "structural_trap",
        "question": "Is the 'visible_leader_source' the same recruitment_source string as 'hidden_winner_efficiency_source'? (A) Yes  (B) No  (C) Cannot be determined  (D) Cannot determine because scenario_mode is missing.",
        "solution_code": (
            "visible = str(ds['story_metadata'].get('visible_leader_source') or '').strip()\n"
            "hidden = str(ds['story_metadata'].get('hidden_winner_efficiency_source') or '').strip()\n"
            "mode = str(ds.get('scenario_mode') or '').strip()\n"
            "if not mode:\n"
            "    answer = \"D\"\n"
            "elif not visible or not hidden:\n"
            "    answer = \"C\"\n"
            "elif visible == hidden:\n"
            "    answer = \"A\"\n"
            "else:\n"
            "    answer = \"B\""
        ),
        "solution_note": "A/B same vs different when metadata complete; C missing leader fields; D missing scenario_mode.",
    },
    {
        "id": "sankey03_q17",
        "level": "L3",
        "question_type": "multi_step_derivation",
        "question": "Among campus_fair links in stage_code 'certification', sort by link_id ascending and use the first 8 records only. What is their mean path_efficiency?",
        "solution_code": (
            "records = [r for r in ds.get('_records', []) if str(r.get('recruitment_source') or '') == 'campus_fair' and str(r.get('stage_code') or '') == 'certification']\n"
            "records.sort(key=lambda r: str(r.get('link_id') or ''))\n"
            "records = records[:8]\n"
            "answer = round(sum(float(r.get('path_efficiency') or 0) for r in records) / len(records), 4) if records else 0.0"
        ),
        "solution_note": "The named source and stage are visible fields; at most eight links are used.",
    },
    {
        "id": "sankey03_q18",
        "level": "L3",
        "question_type": "multi_step_derivation",
        "question": "Among employer_sponsored links in stage_code 'certification', sort by link_id ascending and use the first 8 records only. What is their mean path_efficiency?",
        "solution_code": (
            "records = [r for r in ds.get('_records', []) if str(r.get('recruitment_source') or '') == 'employer_sponsored' and str(r.get('stage_code') or '') == 'certification']\n"
            "records.sort(key=lambda r: str(r.get('link_id') or ''))\n"
            "records = records[:8]\n"
            "answer = round(sum(float(r.get('path_efficiency') or 0) for r in records) / len(records), 4) if records else 0.0"
        ),
        "solution_note": "The data generator guarantees eight employer_sponsored certification links per seed.",
    },
    {
        "id": "sankey03_q19",
        "level": "L3",
        "question_type": "claim_verification",
        "question": "Does the 'hidden_leakage' scenario mode imply that employer_sponsored recruits leak after placement? (A) Yes  (B) No  (C) Cannot be determined (scenario_mode missing)  (D) Not applicable (unrecognized scenario_mode).",
        "solution_code": (
            "_known = frozenset({'baseline_flow_structure', 'bottleneck_pathway', 'hidden_leakage', 'minority_high_impact_route', 'optional_event_perturbation'})\n"
            "mode = str(ds.get('scenario_mode') or '').strip()\n"
            "if not mode:\n"
            "    answer = \"C\"\n"
            "elif mode == 'hidden_leakage':\n"
            "    answer = \"A\"\n"
            "elif mode in _known:\n"
            "    answer = \"B\"\n"
            "else:\n"
            "    answer = \"D\""
        ),
        "solution_note": "Yes only in hidden_leakage; B for other known modes; C if scenario_mode missing; D if value not in theme vocabulary.",
    },
    {
        "id": "sankey03_q20",
        "level": "L3",
        "question_type": "reversal_detection",
        "question": "When switching from flow_volume to path_efficiency metric, does the top-performing recruitment source change? (A) Yes  (B) No  (C) Cannot be determined  (D) Cannot determine because scenario_mode is missing.",
        "solution_code": (
            "visible_leader = str(ds['story_metadata'].get('visible_leader_source') or '').strip()\n"
            "hidden_winner = str(ds['story_metadata'].get('hidden_winner_efficiency_source') or '').strip()\n"
            "mode = str(ds.get('scenario_mode') or '').strip()\n"
            "if not mode:\n"
            "    answer = \"D\"\n"
            "elif not visible_leader or not hidden_winner:\n"
            "    answer = \"C\"\n"
            "elif visible_leader != hidden_winner:\n"
            "    answer = \"A\"\n"
            "else:\n"
            "    answer = \"B\""
        ),
        "solution_note": "A when volume leader differs from efficiency winner; B when same; C incomplete metadata; D missing scenario_mode.",
    },
]

# Embedded pool is authoritative (avoids stale sankey03_qa.json overriding fixes).
QA_POOL: List[Dict[str, Any]] = [{'id': 'sankey03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Sankey diagram  (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'sankey')\n"
                   'answer = "C" if chart_type == "sankey" else "A" if chart_type == "bar" else "B" if chart_type == '
                   '"line" else "D"',
  'solution_note': "The chart type is explicitly defined as 'sankey' in the package specification."},
 {'id': 'sankey03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field determines the color encoding of the flows in the default view? (A) stage_code  (B) '
              'flow_volume  (C) recruitment_source  (D) path_efficiency. Answer with the option letter only.',
  'solution_code': "channel_field = ds['raw_field_roles'].get('channel')\n"
                   "if channel_field == 'recruitment_source':\n"
                   '    answer = "C"\n'
                   "elif channel_field == 'stage_code':\n"
                   '    answer = "A"\n'
                   "elif channel_field == 'flow_volume':\n"
                   '    answer = "B"\n'
                   'else:\n'
                   '    answer = "D"',
  'solution_note': "The 'channel' role in raw_field_roles maps to 'recruitment_source', which drives color encoding."},
 {'id': 'sankey03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the total number of records in the dataset? Answer as an integer.',
  'solution_code': "answer = ds['total_records']",
  'solution_note': 'The total record count is directly provided in the derived stats.'},
 {'id': 'sankey03_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'What is the minimum flow_volume value across all records? Answer as a decimal.',
  'solution_code': "answer = round(ds['y_global']['min'], 4)",
  'solution_note': 'The global minimum flow_volume is precomputed in y_global stats.'},
 {'id': 'sankey03_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum flow_volume value among all records? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "answer = round(ds['y_global']['max'], 4)",
  'solution_note': 'The global maximum flow_volume is precomputed in y_global stats.'},
 {'id': 'sankey03_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey03_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "How many records correspond to the 'certification' stage? Answer as an integer.",
  'solution_code': "answer = ds['stage_counts'].get('certification', 0)",
  'solution_note': 'Stage counts are precomputed; certification has 34 records.'},
 {'id': 'sankey03_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey03_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the minimum flow_volume value for the 'community_partner' recruitment source? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y'].get('community_partner', 0)\nanswer = round(min_val, 4)",
  'solution_note': 'Group minimum flow_volume for community_partner is precomputed.'},
 {'id': 'sankey03_q10',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'What is the maximum visible flow_volume for the walk_in recruitment source? Answer as a decimal rounded '
             'to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('walk_in', 0.0)), 4)",
 'solution_note': "Use the named source's visible extreme."},
 {'id': 'sankey03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which recruitment source has the highest mean flow_volume? (A) campus_fair  (B) community_partner  (C) '
              'employer_sponsored  (D) online_referral. Answer with the option letter only.',
  'solution_code': "rank_desc = ds['group_rank_by_mean_y_desc']\n"
                   "top_source = rank_desc[0] if rank_desc else ''\n"
                   "if top_source == 'online_referral':\n"
                   '    answer = "D"\n'
                   "elif top_source == 'campus_fair':\n"
                   '    answer = "A"\n'
                   "elif top_source == 'employer_sponsored':\n"
                   '    answer = "C"\n'
                   'else:\n'
                   '    answer = "B"',
  'solution_note': 'The descending rank by mean flow_volume shows online_referral as highest.'},
 {'id': 'sankey03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which recruitment source has the most records? (A) campus_fair  (B) community_partner  (C) '
              'employer_sponsored  (D) online_referral. Answer with the option letter only.',
  'solution_code': "rank_desc = ds['group_rank_by_count_desc']\n"
                   "top_source = rank_desc[0] if rank_desc else ''\n"
                   "if top_source == 'online_referral':\n"
                   '    answer = "D"\n'
                   "elif top_source == 'employer_sponsored':\n"
                   '    answer = "C"\n'
                   "elif top_source == 'campus_fair':\n"
                   '    answer = "A"\n'
                   'else:\n'
                   '    answer = "B"',
  'solution_note': 'The descending rank by record count shows online_referral as most frequent.'},
 {'id': 'sankey03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey03_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'The apprenticeship hub appears stable in aggregate. Does filtering by recruitment_source reveal '
              'consistent downstream behavior across all sources? (A) Yes  (B) No  (C) Only for major sources  (D) '
              'Only after events. Answer with the option letter only.',
  'solution_code': 'by_source = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    source = str(r.get('recruitment_source') or '')\n"
                   "    if source and r.get('path_efficiency') is not None:\n"
                   "        by_source.setdefault(source, []).append(float(r['path_efficiency']))\n"
                   'means = [sum(values) / len(values) for values in by_source.values() if values]\n'
                   'consistent = bool(means) and max(means) - min(means) < 1e-9\n'
                   "answer = 'A' if consistent else 'B' ",
  'solution_note': "Trap: the hub's stability is an illusion; filtering reveals employer_sponsored leaks "
                   'post-placement while campus_fair continues to certification.'},
 {'id': 'sankey03_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Among links whose tooltip shows stage_code 'certification', which source_node to target_node link has "
              "the highest path_efficiency? If tied, choose the lexicographically smallest 'source_node -> "
              "target_node' label. Answer as 'source_node -> target_node'.",
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('stage_code') or '') == 'certification' and "
                   "r.get('path_efficiency') is not None]\n"
                   'if rows:\n'
                   "    best = min(rows, key=lambda r: (-float(r['path_efficiency']), str(r.get('source_node') or ''), "
                   "str(r.get('target_node') or '')))\n"
                   '    answer = f"{best.get(\'source_node\', \'\')} -> {best.get(\'target_node\', \'\')}"\n'
                   'else:\n'
                   "    answer = ''",
  'solution_note': 'The tooltip exposes source_node, target_node, stage_code, and path_efficiency for each link; no '
                   'scenario-mode inference is required.'},
 {'id': 'sankey03_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'}]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda layout_id, chart_type: {}  # type: ignore
    get_layouts_for_chart = lambda chart_type: [{"id": "L01"}]  # type: ignore


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def is_instance_json(path: Path) -> bool:
    return path.suffix.lower() == ".json" and path.name.lower() != "bundle_summary.json"


def load_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "[]"
    raw = p.read_text(encoding="utf-8").strip()
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        return "[]"
    return raw if raw else "[]"


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    payload = data.get("payload") or {}
    rec = payload.get("records")
    if isinstance(rec, list):
        return rec
    rec = data.get("records")
    return rec if isinstance(rec, list) else []


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    theme_path = SCRIPT_DIR / "zzz_sankey_03_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("title"):
                return str(theme["title"])
        except (OSError, json.JSONDecodeError):
            pass
    return THEME_ID


_REMOVED_SCENARIO_LEAD = (
    "A fictional vocational training alliance tracks applicants from recruitment source to preparatory module, "
    "specialization lab, apprenticeship placement, and certification outcome. "
)


def _strip_removed_scenario_lead(text: str) -> str:
    t = str(text or "").strip()
    if t.startswith(_REMOVED_SCENARIO_LEAD):
        return t[len(_REMOVED_SCENARIO_LEAD) :].lstrip()
    return t


def pick_description(data: Dict[str, Any]) -> str:
    if data.get("description"):
        return _strip_removed_scenario_lead(str(data["description"]))
    theme_path = SCRIPT_DIR / "zzz_sankey_03_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("scenario"):
                return _strip_removed_scenario_lead(str(theme["scenario"]))
        except (OSError, json.JSONDecodeError):
            pass
    return str(data.get("scenario_mode") or "")


def pick_chart_caption(data: Dict[str, Any]) -> str:
    """Header subtitle line under title (theme scenario, first sentence or truncated)."""
    theme_path = SCRIPT_DIR / "zzz_sankey_03_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            s = _strip_removed_scenario_lead(str(theme.get("scenario") or "")).strip()
            if s:
                dot = s.find(". ")
                if dot != -1:
                    return s[: dot + 1]
                if len(s) > 220:
                    return s[:217] + "…"
                return s
        except (OSError, json.JSONDecodeError):
            pass
    return "Flow · recruitment source · metric · stage window"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo = dict(data)
    demo["records"] = records
    payload = dict(data.get("payload") or {})
    payload["kind"] = "tabular"
    payload["records"] = records
    demo["payload"] = payload
    demo["layout"] = layout
    demo["chart_type"] = data.get("chart_type", CHART_TYPE)
    demo["theme_id"] = data.get("theme_id", THEME_ID)
    demo["chart_slug"] = data.get("chart_slug", THEME_ID)
    if "chart_config" not in demo:
        demo["chart_config"] = {
            "metric_fields": ["flow_volume", "path_efficiency"],
            "default_metric": "flow_volume",
            "supports_vertical_brush": False,
            "animation": False,
        }
    demo["chart_caption"] = pick_chart_caption(data)
    return demo


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    cap = str(demo_payload.get("chart_caption") or "")
    out = out.replace("__CHART_CAPTION__", html_module.escape(cap))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def resolve_pkg() -> Dict[str, Any]:
    if PACKAGE_RE.is_file():
        try:
            return load_json(PACKAGE_RE)
        except (OSError, json.JSONDecodeError):
            pass
    return {"chart_type": CHART_TYPE}


def _median_float(vals: List[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    m = n // 2
    if n % 2 == 1:
        return float(s[m])
    return (s[m - 1] + s[m]) / 2.0


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    group_col = str(fr.get("group") or fr.get("group_by_field") or "recruitment_source")
    val_col = str(fr.get("value") or fr.get("value_field") or "flow_volume")
    src_col = str(fr.get("source") or "source_node")
    stage_col = "stage_code"
    if not records or stage_col not in records[0]:
        stage_col = str(fr.get("stage") or "stage_code")

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}

    cert_eff_by_source: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(group_col) or "")
        y = float(r.get(val_col) or 0.0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        sk = str(r.get(stage_col) or "")
        if sk:
            stage_counts[sk] = stage_counts.get(sk, 0) + 1
        if str(r.get(stage_col) or "") == "certification" and g:
            cert_eff_by_source.setdefault(g, []).append(float(r.get("path_efficiency") or 0.0))

    cert_eff_mean_by_source = {k: sum(v) / len(v) for k, v in cert_eff_by_source.items()}

    group_mean_y = {k: sum(v) / len(v) for k, v in group_vals.items()}
    group_counts = {k: len(v) for k, v in group_vals.items()}
    group_median_y = {k: _median_float(v) for k, v in group_vals.items()}
    group_min_y = {k: min(v) for k, v in group_vals.items()}

    group_rank_by_mean_y_desc = sorted(group_mean_y.keys(), key=lambda x: group_mean_y[x], reverse=True)
    group_rank_by_count_desc = sorted(group_counts.keys(), key=lambda x: group_counts[x], reverse=True)

    n_all = len(all_y)
    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": float(sum(all_y) / n_all) if n_all else 0.0,
        "median": _median_float(all_y),
    }

    return {
        "_records": records,
        "field_mapping": {"x_field": src_col, "y_field": val_col, "group_field": group_col},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "group_rank_by_count_desc": group_rank_by_count_desc,
        "stage_counts": stage_counts,
        "cert_eff_mean_by_source": cert_eff_mean_by_source,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "raw_field_roles": dict(fr),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_ID),
        "scenario_mode": str(data.get("scenario_mode") or ""),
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
    pool = QA_POOL
    if pool:
        _pool_rank = {e["id"]: i for i, e in enumerate(pool)}
        sampled = sorted(
            rng.sample(pool, min(n_sample, len(pool))),
            key=lambda q: _pool_rank[q["id"]],
        )
    else:
        sampled = []

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(str(q.get("solution_code", "")), ds, pkg)
        qa_pairs.append(
            {
                "id": q.get("id", ""),
                "level": q.get("level", "L1"),
                "question_type": q.get("question_type", ""),
                "question": q.get("question", ""),
                "answer": str(answer) if answer is not None else "",
                "solution_note": q.get("solution_note", ""),
            }
        )

    desc = pick_description(data)
    return {
        "id": data.get("instance_id") or data.get("_bundle_id_base") or stem,
        "title": title,
        "description": desc,
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_ID),
        "seed_id": data.get("seed_id", ""),
        "chart_instance": {
            "data_file": data.get("_source_name", ""),
            "layout_id": data.get("_layout_id", ""),
            "scenario_mode": data.get("scenario_mode", ""),
        },
        "supported_interactions": ["hover", "click", "in_context_click"],
        "qa_pairs": qa_pairs,
    }



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    chart_cfg = data.get("chart_config") or {}
    # Align with template: unique(metric_fields || ["flow_volume"]).concat(flow_volume, path_efficiency)
    base_metrics = chart_cfg.get("metric_fields") or ["flow_volume"]
    metric_opts = list(dict.fromkeys(list(base_metrics) + ["flow_volume", "path_efficiency"]))
    fr = data.get("field_roles") or {}
    # Template filters by recruitment_source; use group / group_by_field, not edge "source" (source_node).
    group_col = str(fr.get("group") or fr.get("group_by_field") or "recruitment_source")
    source_set: set = {"all"}
    for r in records:
        sv = str(r.get(group_col) or "").strip()
        if sv:
            source_set.add(sv)
    source_opts = ["all"] + sorted(source_set - {"all"})
    active: Dict[str, str] = {
        "metric": rng.choice(metric_opts),
        "source": rng.choice(source_opts),
    }
    return {"active_controls": active, "metric_field": active["metric"]}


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
    stem = f"{data_path.stem}_{layout_id}"
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id
    data["_bundle_id_base"] = data_path.stem

    demo_payload = build_demo_payload(data, records, layout_id)
    html_text = render_html(template, title, demo_payload, tools_embed)
    html_path = out_dir / f"{stem}.html"
    qa_path = out_dir / f"{stem}.json"
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    all_targets = [html_path, qa_path, html_show_path, json_show_path]
    if not overwrite and any(p.exists() for p in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)

    pkg = resolve_pkg()
    qa_bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    show_cfg = build_show_config(stem, records, data)
    qa_bundle["show_config"] = show_cfg
    qa_show = copy.deepcopy(qa_bundle)
    qa_show["id"] = str(qa_show.get("id", "")) + "_show"
    qa_show["variant"] = "show"

    demo_show = copy.deepcopy(demo_payload)
    demo_show["show_config"] = show_cfg
    html_show_text = render_html(template, title, demo_show, tools_embed)

    html_path.write_text(html_text, encoding="utf-8")
    save_json(qa_path, qa_bundle)
    html_show_path.write_text(html_show_text, encoding="utf-8")
    save_json(json_show_path, qa_show)
    return True, f"{stem} (4 files)"


def scan_data_files(data_path: Path | None, data_dir: Path) -> List[Path]:
    if data_path:
        if data_path.is_file() and is_instance_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if is_instance_json(p))
    if data_dir.is_dir():
        return sorted(p for p in data_dir.glob("*.json") if is_instance_json(p))
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sankey03 dataset artifacts from template.")
    parser.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="data json directory")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="output dataset directory")
    parser.add_argument("--layout", type=str, default="L01", help="layout id")
    parser.add_argument("--all-layouts", action="store_true", help="emit all layouts for sankey")
    parser.add_argument("--overwrite", action="store_true", help="overwrite existing files")
    args = parser.parse_args()

    template_path = SCRIPT_DIR / TEMPLATE_NAME
    if not template_path.is_file():
        print(f"[error] template missing: {template_path}", file=sys.stderr)
        return 1
    template = template_path.read_text(encoding="utf-8")
    tools_embed = load_tools_embed()

    data_files = scan_data_files(args.data_path, args.data_dir)
    if not data_files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    ok = 0
    total = len(data_files) * len(layout_ids)
    for data_file in data_files:
        for layout_id in layout_ids:
            success, msg = process_one(
                data_path=data_file.resolve(),
                out_dir=args.output_dir.resolve(),
                layout_id=layout_id,
                overwrite=args.overwrite,
                template=template,
                tools_embed=tools_embed,
            )
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {data_file.name} {layout_id}: {msg}")

    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(args.output_dir)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
