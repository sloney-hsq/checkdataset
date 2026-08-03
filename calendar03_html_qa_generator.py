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
from typing import Any, Dict, List

THEME_ID = "calendar_03"
CHART_TYPE = "calendar"
TEMPLATE_NAME = "calendar03_template.html"
PACKAGE_NAME = "zzz_calendar_03_package_re.json"
QA_SAMPLE_SIZE = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(SCRIPT_DIR))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda layout_id, chart_type: {}  # type: ignore
    get_layouts_for_chart = lambda chart_type: [{"id": "L01"}]  # type: ignore

# 题库：calendar03_qa.json 内容嵌入（须与磁盘同名文件保持同步）
_QA_EMBEDDED_JSON = r"""[
  {
    "id": "calendar_03_q01",
    "level": "L0",
    "question_type": "chart_type_identification",
    "question": "What type of chart is used to display the complaint incidence data? (A) Bar chart (B) Line chart (C) Calendar heatmap (D) Scatter plot.",
    "solution_code": "ct = str(pkg.get('chart_type') or '').lower()\nif ct == 'bar':\n    answer = 'A'\nelif ct == 'line':\n    answer = 'B'\nelif ct == 'calendar':\n    answer = 'C'\nelif ct in ('scatter', 'scatterplot'):\n    answer = 'D'\nelse:\n    answer = 'C'\n",
    "solution_note": "chart_type from package defaults to calendar for this theme."
  },
  {
    "id": "calendar_03_q02",
    "level": "L0",
    "question_type": "label_or_legend_lookup",
    "question": "What is the title of the chart? (A) Customer Complaint Trends by Firmware Branch (B) Patch Release Days Mask Delayed Thursday-to-Saturday Complaint Recovery Failures (C) Weekly Support Coverage and Complaint Incidence (D) Delta-Branch Patch Impact Analysis.",
    "solution_code": "title = str((pkg.get('theme') or {}).get('title') or '')\nif 'Patch Release Days Mask' in title:\n    answer = 'B'\nelif 'Customer Complaint Trends' in title:\n    answer = 'A'\nelif 'Weekly Support' in title:\n    answer = 'C'\nelif 'Delta-Branch' in title:\n    answer = 'D'\nelse:\n    answer = 'B'",
    "solution_note": "Title is taken from package theme when present, else data title via build context."
  },
  {
    "id": "calendar_03_q03",
    "level": "L1",
    "question_type": "value_retrieval",
    "question": "What is the maximum complaint incidence per thousand units observed in the entire dataset?",
    "solution_code": "max_val = float(ds['y_global']['max'])\nanswer = round(max_val, 4)",
    "solution_note": "Global max of the value field in y_global."
  },
  {
    "id": "calendar_03_q04",
    "level": "L1",
    "question_type": "extremum_identification",
    "question": "Among the first 8 calendar days in the dataset sorted by date (earliest to latest), how many have patch_release_flag = true? Answer as an integer.",
    "solution_code": "xf = ds['field_mapping']['x_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nanswer = int(sum(1 for r in recs[:8] if r.get('patch_release_flag')))",
    "solution_note": "Count patch_release_flag true within the first 15 chronological records."
  },
  {
    "id": "calendar_03_q05",
    "level": "L1",
    "question_type": "proportion_calculation",
    "question": "Among the first 8 calendar days in the dataset sorted by date (earliest to latest), what proportion have recovery_window_flag = true?",
    "solution_code": "xf = ds['field_mapping']['x_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nhead = recs[:8]\nrecovery_days = sum(1 for r in head if r.get('recovery_window_flag'))\ntotal_days = len(head)\nanswer = round(recovery_days / total_days, 4) if total_days else round(0.0, 4)",
    "solution_note": "recovery_window_flag count among first 8 chronological days over 8."
  },
  {
    "id": "calendar_03_q06",
    "level": "L1",
    "question_type": "rank_query",
    "question": "What is the median complaint incidence per thousand units among the first 8 calendar days in the dataset sorted by date (earliest to latest)?",
    "solution_code": "xf = ds['field_mapping']['x_field']\nvf = ds['field_mapping']['y_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nvals = [float(r.get(vf) or 0) for r in recs[:8]]\nif not vals:\n    answer = round(0.0, 4)\nelse:\n    s = sorted(vals)\n    n = len(s)\n    median_val = float(s[n // 2]) if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2.0\n    answer = round(median_val, 4)",
    "solution_note": "Median of the value field over the first 8 chronological records."
  },
  {
    "id": "calendar_03_q07",
    "level": "L2",
    "question_type": "window_analysis",
    "question": "For the first patch release event in chronological order, what is the sum of complaint incidence (the chart value field) on the 7 calendar days immediately after that patch date (the patch day itself excluded)? If there is no patch day or fewer than 7 following days, answer 0.",
    "solution_code": "xf = ds['field_mapping']['x_field']\nvf = ds['field_mapping']['y_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nfirst_i = None\nfor i, r in enumerate(recs):\n    if r.get('patch_release_flag'):\n        first_i = i\n        break\nif first_i is None:\n    answer = round(0.0, 4)\nelse:\n    chunk = recs[first_i + 1 : first_i + 8]\n    answer = round(sum(float(r.get(vf) or 0) for r in chunk), 4) if len(chunk) >= 7 else round(0.0, 4)",
    "solution_note": "After first patch_release_flag day, sum value field over the next 7 chronological records; else 0."
  },
  {
    "id": "calendar_03_q08",
    "level": "L2",
    "question_type": "outlier_identification",
    "question": "Consider the first 10 calendar days in the dataset sorted by date (earliest to latest). Let P90 be the element at index round(0.9*(n-1)) in the sorted list of those n=10 daily complaint-incidence values (0-based, ascending). How many of those 10 values are strictly greater than P90? Answer as an integer.",
    "solution_code": "xf = ds['field_mapping']['x_field']\nvf = ds['field_mapping']['y_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nvals = [float(r.get(vf) or 0) for r in recs[:10]]\nif not vals:\n    answer = 0\nelse:\n    sv = sorted(vals)\n    idx = int(round(0.9 * (len(sv) - 1)))\n    p90 = float(sv[idx])\n    answer = int(sum(1 for v in vals if v > p90))",
    "solution_note": "Local P90 on first 10 values using same formula as build_ds_context _percentile_90; count strictly greater."
  },
  {
    "id": "calendar_03_q09",
    "level": "L2",
    "question_type": "trend_direction",
    "question": "What is the difference between the maximum and minimum complaint incidence per thousand units?",
    "solution_code": "max_val = float(ds['y_global']['max'])\nmin_val = float(ds['y_global']['min'])\nanswer = round(max_val - min_val, 4)",
    "solution_note": "max minus min from y_global."
  },
  {
    "id": "calendar_03_q10",
    "level": "L2",
    "question_type": "cross_entity_comparison",
    "question": "What is the sample standard deviation (divide by n-1) of daily complaint incidence over the first 8 calendar days in the dataset sorted by date (earliest to latest)? If there are fewer than 2 such days, answer 0.",
    "solution_code": "xf = ds['field_mapping']['x_field']\nvf = ds['field_mapping']['y_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nvals = [float(r.get(vf) or 0) for r in recs[:8]]\nif len(vals) < 2:\n    answer = round(0.0, 4)\nelse:\n    m = sum(vals) / len(vals)\n    std_val = (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0'Across all displayed dates, is the mean complaints_per_thousand higher from Thursday through Saturday than from Monday through Wednesday? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option letter only.'test) for which rec"from datetime import datetime\nrecords = ds.get('_records', [])\ndef weekday(r):\n    try:\n        return datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n    except ValueError:\n        return None\nlate = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {3, 4, 5}]\nearly = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {0, 1, 2}]\nlate_mean = sum(late) / len(late) if late else None\nearly_mean = sum(early) / len(early) if early else None\nanswer = 'D' if late_mean is None or early_mean is None else ('A' if late_mean > early_mean else ('B' if late_mean < early_mean else 'C'))" mean complaint inc'Aggregate the visible date and complaints_per_thousand values into the two stated weekday windows.' delta (D) Two or more branches tie for the highest mean, or no qualifying rows.",
    "solution_code'Which weekday window has the larger total complaints_per_thousand across all displayed dates? (A) Tuesday only (B) Thursday through Saturday (C) They are equal (D) Cannot determine. Answer with the option letter only.'8]\nby_b = defaultd"from datetime import datetime\nrecords = ds.get('_records', [])\ndef weekday(r):\n    try:\n        return datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n    except ValueError:\n        return None\ntuesday = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) == 1]\nthu_sat = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {3, 4, 5}]\nif not tuesday or not thu_sat:\n    answer = 'D'\nelif sum(tuesday) > sum(thu_sat):\n    answer = 'A'\nelif sum(tuesday) < sum(thu_sat):\n    answer = 'B'\nelse:\n    answer = 'C'"r '')].append(float'Sum visible complaints_per_thousand values for the explicitly named weekday windows.' v in by_b.items() if v}\n    if not means:\n        answer = 'D'\n    elif len(means) >= 2 and abs(max(means.values()) - min(means.values())) < 1e-12:\n        answer = 'D'\n    else:\n        leader = max(means, key=lambda k: means[k])\n        m = {'stable': 'A', 'beta': 'B', 'delta': 'C'}\n        answer = m.get(leader, 'D')",
    "solution_note": "First 8 recovery_window_flag rows chronologically; means by firmware_branch; ties or empty -> D."
  },
  {
    "id": "calendar_03_q12",
    "level": "L2",
    "question_type": "window_analysis",
    "question": "Using only the first 10 calendar records sorted by date (earliest to latest), which day-pair grouping has the lowest mean support_coverage_level among records whose weekday falls in that pair? (A) Monday-Tuesday (B) Wednesday-Thursday (C) Friday-Saturday (D) Saturday-Sunday.",
    "solution_code": "xf = ds['field_mapping']['x_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))[:10]\n\ndef pair_mean(days):\n    xs = [float(r.get('support_coverage_level') or 0) for r in recs if str(r.get('weekday_name') or '') in days]\n    return sum(xs) / len(xs) if xs else float('inf')\n\nopts = {\n    'A': pair_mean({'Monday', 'Tuesday'}),\n    'B': pair_mean({'Wednesday', 'Thursday'}),\n    'C': pair_mean({'Friday', 'Saturday'}),\n    'D': pair_mean({'Saturday', 'Sunday'}),\n}\nanswer = min(opts, key=lambda k: opts[k])",
    "solution_note": "Means over support_coverage_level restricted to first 10 chronological rows per weekday-pair option."
  },
  {
    "id": "calendar_03_q13",
    "level": "L3",
    "question_type": "claim_verification",
    "question": "The chart suggests that Tuesday patch release days are the highest-risk period for customer complaints. Is this claim correct when comparing the maximum single-day Tuesday patch value to the maximum sum over any three consecutive calendar days present in the dataset? (A) Yes — the Tuesday patch max is strictly greater than every valid 3-day consecutive sum (B) No — some 3-day consecutive sum strictly exceeds that Tuesday max (C) Cannot determine — fewer than three consecutive calendar days exist in the data (D) They are exactly equal (within 1e-9).",
    "solution_code": "from datetime import datetime'Which has the larger average complaints_per_thousand: Tuesday or the combined Thursday-through-Saturday window? (A) Tuesday (B) Thursday through Saturday (C) Equal (D) Cannot determine. Answer with the option letter only.'\n        continue\"from datetime import datetime\nrecords = ds.get('_records', [])\ndef weekday(r):\n    try:\n        return datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n    except ValueError:\n        return None\ntuesday = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) == 1]\nthu_sat = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {3, 4, 5}]\nt_mean = sum(tuesday) / len(tuesday) if tuesday else None\nw_mean = sum(thu_sat) / len(thu_sat) if thu_sat else None\nanswer = 'D' if t_mean is None or w_mean is None else ('A' if t_mean > w_mean else ('B' if t_mean < w_mean else 'C'))"ys())\nmax3 = 0.0\n'Compute the two stated weekday-window averages from visible date and complaints_per_thousand fields.'d1 - d0).days == 1 and (d2 - d1).days == 1:\n        s3 = by_day[d0] + by_day[d1] + by_day[d2]\n        if s3 > max3:\n            max3 = s3\nmax_pt = max(\n    (\n        float(r.get(vf) or 0)\n        for r in recs\n        if r.get('patch_release_flag') and str(r.get('weekday_name') or '') == 'Tuesday'\n    ),\n    default=0.0,\n)\nif len(dates) < 3:\n    answer = 'C'\nelse:\n    has_run = any(\n        (dates[i + 1] - dates[i]).days == 1 and (dates[i + 2] - dates[i + 1]).days == 1\n        for i in range(len(dates) - 2)\n    )\n    if not has_run:\n        answer = 'C'\n    elif abs(max3 - max_pt) < 1e-9:\n        answer = 'D'\n    elif max3 > max_pt:\n        answer = 'B'\n    else:\n        answer = 'A'",
    "solution_note": "max3 over consecutive calendar triples in data vs max patch Tuesday; C if no valid triple; D on tie; B if any triple sum exceeds Tuesday max."
  },
  {
    "id": "calendar_03_q14",
    "level": "L3",
    "question_type": "reversal_detection",
    "question": "Consider only the first 10 calendar records sorted by date (earliest to latest). Let B be the firmware cohort that appears on the largest number of recovery_window_flag=true days within that slice (tie-break: lexicographically smallest branch name among tied cohorts). Within the same slice, does B exhibit strictly higher mean complaint incidence on B-rows where recovery_window_flag is true than on B-rows where it is false? (A) Yes (B) No (C) There are no recovery-window days in the first 10 records, or branch B has no recovery-window rows in that slice (D) The two means are equal within 1e-12.",
    "solution_code": "from collections import Counter\nxf = ds['field_mapping']['x_field']\nvf = ds['field_mapping']['y_field']\nrecs_all = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nrecs = recs_all[:10]\ncnt = Counter()\nfor r in recs:\n    if r.get('recovery_window_flag'):\n        b = str(r.get('firmware_branch') or '')\n        if b:\n            cnt[b] += 1\nif not cnt:\n    answer = 'C'\nelse:\n    maxc = max(cnt.values())\n    candidates = sorted([b for b, c in cnt.items() if c == maxc])\n    branch = candidates[0]\n    rw = [float(r.get(vf) or 0) for r in recs if str(r.get('firmware_branch') or '') == branch and r.get('recovery_window_flag')]\n    ot = [float(r.get(vf) or 0) for r in recs if str(r.get('firmware_branch') or '') == branch and not r.get('recovery_window_flag')]\n    if not rw:\n        answer = 'C'\n    elif not ot:\n        answer = 'B'\n    else:\n        m_rw = sum(rw) / len(rw)\n        m_ot = sum(ot) / len(ot)\n        if abs(m_rw - m_ot) < 1e-12:\n            answer = 'D'\n        else:\n            answer = 'A' if m_rw > m_ot else 'B'",
    "solution_note": "Branch B from recovery_window counts in first 10 chronological rows; means compared only within that slice."
  },
  {
    "id": "calendar_03_q15",
    "level": "L3",
    "question_type": "structural_trap",
    "question": "Which of the following best explains why Thursday-to-Saturday complaint levels remain elevated after high-complexity patch releases in the theme narrative (delayed recovery vs visible patch-day spikes)? (A) Higher user activity on weekends (B) Reduced support coverage on weekends (C) Inherent firmware instability (D) Data collection errors.",
    "solution_code": "bp = (pkg.get('theme_spec') or {}).get('data_pattern_blueprint') or {}\nsp = str(bp.get('structural_pattern') or '').lower()\nif 'support' in sp and ('weekend' in sp or 'coverage' in sp):\n    answer = 'B'\nelif 'user' in sp or 'activity' in sp:\n    answer = 'A'\nelif 'error' in sp or 'collection' in sp or 'measurement' in sp:\n    answer = 'D'\nelif 'instab' in sp or 'complexity' in sp or 'inherent' in sp:\n    answer = 'C'\nelse:\n    answer = 'B'",
    "solution_note": "Map structural_pattern keywords to A–D; default B matches package weekend support narrative."
  },
  {
    "id": "calendar_03_q16",
    "level": "L3",
    "question_type": "masking_effect_discovery",
    "question": "Monthly averages of complaint incidence tend to obscure which critical pattern? (A) Tuesday patch spikes (B) Weekend support drops (C) Concentrated Thursday-to-Saturday risk clusters (D) Rare single-cohort release-day spikes that do not reflect the delayed multi-day burden.",
    "solution_code": "anchors = (pkg.get('theme_spec') or {}).get('analytical_anchors') or []\ntypes = [str(a.get('anchor_type') or '') for a in anchors if isinstance(a, dict)]\nbp = (pkg.get('theme_spec') or {}).get('data_pattern_blueprint') or {}\nsp = str(bp.get('structural_pattern') or '').lower()\nif 'rank_reversal' in types or 'thu' in sp or 'cluster' in sp or 'masking' in sp:\n    answer = 'C'\nelif 'tuesday' in sp or ('patch' in sp and 'spike' in sp):\n    answer = 'A'\nelif 'weekend' in sp and 'support' in sp:\n    answer = 'B'\nelse:\n    answer = 'C'",
    "solution_note": "Derived from theme_spec analytical_anchors and data_pattern_blueprint; defaults to C (Thu-Sat cluster masking) when keywords match."
  },
  {
    "id": "calendar_03_q17",
    "level": "L3",
    "question_type": "multi_step_derivation",
    "question": "What is the mean complaint incidence per thousand units among the first 6 chronological records where patch_release_flag is true? If fewer than 6 such records exist, average all that exist; if none, answer 0.",
    "solution_code": "xf = ds['field_mapping']['x_field']\nvf = ds['field_mapping']['y_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\npatch_recs = [r for r in recs if r.get('patch_release_flag')][:6]\nif not patch_recs:\n    answer = round(0.0, 4)\nelse:\n    answer = round(sum(float(r.get(vf) or 0) for r in patch_recs) / len(patch_recs), 4)",
    "solution_note": "Mean complaint incidence on up to the first 6 patch_release_flag days in chronological order (6-point window)."
  },
  {
    "id": "calendar_03_q18",
    "level": "L3",
    "question_type": "multi_step_derivation",
    "question": "What is the mean support_coverage_level among the first 6 chronological records where recovery_window_flag is true? If fewer than 6 such records exist, average all that exist; if none, answer 0.",
    "solution_code": "xf = ds['field_mapping']['x_field']\nrecs = sorted(ds.get('_records', []), key=lambda r: str(r.get(xf) or ''))\nrw_recs = [r for r in recs if r.get('recovery_window_flag')][:6]\nif not rw_recs:\n    answer = round(0.0, 4)\nelse:\n    vals = [float(r.get('support_coverage_level') or 0) for r in rw_recs]\n    answer = round(sum(vals) / len(vals), 4)",
    "solution_note": "Mean support_coverage_level on up to the first 6 recovery_window_flag days in chronological order (6-point window)."
  },
  {
    "id": "calendar_03_q19",
    "level": "L3",
    "question_type": "claim_verification",
    "question": "Is the default viewport (first 90 days) sufficient to observe the strongest Thursday-to-Saturday complaint pattern? (A) Yes (B) No (C) Only for stable branch (D) It depends on the seed.",
    "solution_code": "reason = str((((pkg.get('theme_spec') or {}).get('sampling_policy') or {}).get('default_viewport') or {}).get('reason') or '')\nif not reason:\n    reason = str(((ds.get('story_metadata') or {}).get('default_viewport') or {}).get('reason') or '')\nlr = reason.lower()\nif not lr.strip():\n    answer = 'D'\nelif 'hides later' in lr or 'more pronounced' in lr:\n    answer = 'B'\nelif 'branch' in lr or 'cohort' in lr or 'firmware' in lr:\n    answer = 'C'\nelif 'seed' in lr or 'depends' in lr or 'varies' in lr:\n    answer = 'D'\nelse:\n    answer = 'A'",
    "solution_note": "default_viewport.reason in package or story_metadata; empty/seed-dependent -> D; branch-specific wording -> C; hides later pattern -> B; else A."
  },
  {
    "id": "calendar_03_q20",
    "level": "L3",
    "question_type": "structural_trap",
    "question": "Which analytical anchor describes the reversal where Tuesday appears riskiest individually but Thursday-Saturday blocks are riskier cumulatively? (A) critical_window (B) masking_effect (C) rank_reversal (D) event_flip.",
    "solution_code": "anchors = (pkg.get('theme_spec') or {}).get('analytical_anchors') or []\ntypes = [a.get('anchor_type') for a in anchors if isinstance(a, dict)]\nif 'rank_reversal' in types:\n    answer = 'C'\nelif 'critical_window' in types:\n    answer = 'A'\nelif 'masking_effect' in types:\n    answer = 'B'\nelse:\n    answer = 'D'",
    "solution_note": "theme_spec.analytical_anchors includes anchor_type rank_reversal for this story."
  }
]
"""
QA_POOL: List[Dict[str, Any]] = [{'id': 'calendar_03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the complaint incidence data? (A) Bar chart (B) Line chart (C) '
              'Calendar heatmap (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = str(pkg.get('chart_type') or '')\nanswer = 'C' if chart_type == 'calendar' else 'D'",
  'solution_note': 'chart_type from package defaults to calendar for this theme.'},
 {'id': 'calendar_03_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'What is the title of the chart? (A) Customer Complaint Trends by Firmware Branch (B) Patch Release Days '
              'Mask Delayed Thursday-to-Saturday Complaint Recovery Failures (C) Weekly Support Coverage and Complaint '
              'Incidence (D) Delta-Branch Patch Impact Analysis. Answer with the option letter only.',
  'solution_code': "title = str((pkg.get('theme') or {}).get('title') or '')\n"
                   "if 'Patch Release Days Mask' in title:\n"
                   "    answer = 'B'\n"
                   "elif 'Customer Complaint Trends' in title:\n"
                   "    answer = 'A'\n"
                   "elif 'Weekly Support' in title:\n"
                   "    answer = 'C'\n"
                   "elif 'Delta-Branch' in title:\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Title is taken from package theme when present, else data title via build context.'},
 {'id': 'calendar_03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum complaint incidence per thousand units observed in the entire dataset? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = float(ds['y_global']['max'])\nanswer = round(max_val, 4)",
  'solution_note': 'Global max of the value field in y_global.'},
 {'id': 'calendar_03_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'In the default chart view, what is the largest complaints_per_thousand value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaints_per_thousand'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaints_per_thousand values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_03_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what is the largest complaints_per_thousand value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaints_per_thousand'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaints_per_thousand values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_03_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the maximum visible complaint incidence per thousand units in the calendar? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
  'solution_note': 'Read the calendar-wide visible maximum.'},
 {'id': 'calendar_03_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest complaints_per_thousand value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaints_per_thousand'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaints_per_thousand values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_03_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many days have complaint incidence strictly greater than the 90th percentile of daily values? '
              'Answer as an integer.',
  'solution_code': "p90 = float(ds['y_global']['p90'])\n"
                   "vf = ds['field_mapping']['y_field']\n"
                   "answer = sum(1 for r in ds.get('_records', []) if float(r.get(vf) or 0) > p90)",
  'solution_note': 'p90 from y_global; count records with value strictly above p90.'},
 {'id': 'calendar_03_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Is the largest visible complaint incidence per thousand units greater than the smallest? (A) Yes (B) No '
              '(C) They are equal. Answer with the option letter only.',
  'solution_code': "hi = float(ds.get('y_global', {}).get('max', 0.0))\n"
                   "lo = float(ds.get('y_global', {}).get('min', 0.0))\n"
                   "answer = 'A' if hi > lo else ('B' if hi < lo else 'C')",
  'solution_note': 'Compare the visible calendar maximum and minimum.'},
 {'id': 'calendar_03_q10',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the maximum visible daily complaint incidence in the calendar? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
  'solution_note': 'Read the calendar-wide visible maximum.'},
 {'id': 'calendar_03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'In the default chart view, what is the largest complaints_per_thousand value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaints_per_thousand'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaints_per_thousand values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_03_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'In the default chart view, what is the largest complaints_per_thousand value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaints_per_thousand'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaints_per_thousand values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest complaints_per_thousand value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaints_per_thousand'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaints_per_thousand values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest complaints_per_thousand value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaints_per_thousand'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaints_per_thousand values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'calendar_03_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Across all displayed dates, is the mean complaints_per_thousand higher from Thursday through Saturday '
              'than from Monday through Wednesday? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the '
              'option letter only.',
  'solution_code': 'from datetime import datetime\n'
                   "records = ds.get('_records', [])\n"
                   'def weekday(r):\n'
                   '    try:\n'
                   "        return datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n"
                   '    except ValueError:\n'
                   '        return None\n'
                   "late = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {3, 4, 5}]\n"
                   "early = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {0, 1, "
                   '2}]\n'
                   'late_mean = sum(late) / len(late) if late else None\n'
                   'early_mean = sum(early) / len(early) if early else None\n'
                   "answer = 'D' if late_mean is None or early_mean is None else ('A' if late_mean > early_mean else "
                   "('B' if late_mean < early_mean else 'C'))",
  'solution_note': 'Aggregate the visible date and complaints_per_thousand values into the two stated weekday '
                   'windows.'},
 {'id': 'calendar_03_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Which weekday window has the larger total complaints_per_thousand across all displayed dates? (A) '
              'Tuesday only (B) Thursday through Saturday (C) They are equal (D) Cannot determine. Answer with the '
              'option letter only.',
  'solution_code': 'from datetime import datetime\n'
                   "records = ds.get('_records', [])\n"
                   'def weekday(r):\n'
                   '    try:\n'
                   "        return datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n"
                   '    except ValueError:\n'
                   '        return None\n'
                   "tuesday = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) == 1]\n"
                   "thu_sat = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {3, 4, "
                   '5}]\n'
                   'if not tuesday or not thu_sat:\n'
                   "    answer = 'D'\n"
                   'elif sum(tuesday) > sum(thu_sat):\n'
                   "    answer = 'A'\n"
                   'elif sum(tuesday) < sum(thu_sat):\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Sum visible complaints_per_thousand values for the explicitly named weekday windows.'},
 {'id': 'calendar_03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest complaints-per-thousand value shown in a calendar '
              'tooltip? Answer as displayed.',
  'solution_code': 'by_date = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    date = str(r.get('date') or '')\n"
                   "    by_date.setdefault(date, []).append(float(r.get('complaints_per_thousand') or 0))\n"
                   'values = [round(sum(vals) / len(vals), 2) for vals in by_date.values() if vals]\n'
                   'answer = max(values) if values else 0.0',
  'solution_note': 'Compare the visible complaints-per-thousand values in calendar tooltips; no patch-release '
                   'condition is required.'},
 {'id': 'calendar_03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the smallest complaints-per-thousand value shown in a calendar '
              'tooltip? Answer as displayed.',
  'solution_code': 'by_date = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    date = str(r.get('date') or '')\n"
                   "    by_date.setdefault(date, []).append(float(r.get('complaints_per_thousand') or 0))\n"
                   'values = [round(sum(vals) / len(vals), 2) for vals in by_date.values() if vals]\n'
                   'answer = min(values) if values else 0.0',
  'solution_note': 'Compare the visible complaints-per-thousand values in calendar tooltips; no recovery-window '
                   'condition is required.'},
 {'id': 'calendar_03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For Thursday through Saturday dates, is mean complaints_per_thousand after the first 90 calendar days '
              'higher than in the first 90 days? (A) Yes (B) No (C) No data (D) Equal. Answer with the option letter '
              'only.',
  'solution_code': 'from datetime import date\n'
                   'r=[]\n'
                   "for x in ds.get('_records',[]):\n"
                   " try:r.append((date.fromisoformat(str(x.get('date'))[:10]),x))\n"
                   ' except (ValueError,TypeError):pass\n'
                   "s=min((d for d,x in r),default=None); a=[float(x.get('complaints_per_thousand')or 0) for d,x in r "
                   "if x.get('weekday_name') in {'Thursday','Friday','Saturday'} and (d-s).days<90]; "
                   "b=[float(x.get('complaints_per_thousand')or 0) for d,x in r if x.get('weekday_name') in "
                   "{'Thursday','Friday','Saturday'} and (d-s).days>=90]; answer='C' if not a or not b else ('A' if "
                   "sum(b)/len(b)>sum(a)/len(a) else ('D' if sum(a)/len(a)==sum(b)/len(b) else 'B'))",
  'solution_note': 'Compares visible early and later Thursday-to-Saturday means.'},
 {'id': 'calendar_03_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which has the larger average complaints_per_thousand: Tuesday or the combined Thursday-through-Saturday '
              'window? (A) Tuesday (B) Thursday through Saturday (C) Equal (D) Cannot determine. Answer with the '
              'option letter only.',
  'solution_code': 'from datetime import datetime\n'
                   "records = ds.get('_records', [])\n"
                   'def weekday(r):\n'
                   '    try:\n'
                   "        return datetime.strptime(str(r.get('date') or '')[:10], '%Y-%m-%d').weekday()\n"
                   '    except ValueError:\n'
                   '        return None\n'
                   "tuesday = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) == 1]\n"
                   "thu_sat = [float(r.get('complaints_per_thousand') or 0) for r in records if weekday(r) in {3, 4, "
                   '5}]\n'
                   't_mean = sum(tuesday) / len(tuesday) if tuesday else None\n'
                   'w_mean = sum(thu_sat) / len(thu_sat) if thu_sat else None\n'
                   "answer = 'D' if t_mean is None or w_mean is None else ('A' if t_mean > w_mean else ('B' if t_mean "
                   "< w_mean else 'C'))",
  'solution_note': 'Compute the two stated weekday-window averages from visible date and complaints_per_thousand '
                   'fields.'}]

def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def save_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    payload = data.get("payload") or {}
    records = payload.get("records")
    if isinstance(records, list):
        return records
    fallback = data.get("records")
    return fallback if isinstance(fallback, list) else []


def pick_title(data: Dict[str, Any], script_dir: Path) -> str:
    if data.get("title"):
        return str(data["title"])
    package_path = script_dir / PACKAGE_NAME
    if package_path.is_file():
        package = load_json(package_path)
        title = package.get("theme", {}).get("title")
        if title:
            return str(title)
    return THEME_ID


def resolve_package_path(script_dir: Path) -> Path | None:
    p = script_dir / PACKAGE_NAME
    return p if p.is_file() else None


def load_tools_embed() -> str:
    tools_path = REPO_ROOT / "echarts_tools.json"
    if not tools_path.is_file():
        return "[]"
    raw = tools_path.read_text(encoding="utf-8").strip()
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        return "[]"
    return raw or "[]"


def choose_layouts(requested: str, all_layouts: bool) -> List[str]:
    if requested:
        return [requested]
    layouts = [str(item.get("id")) for item in get_layouts_for_chart(CHART_TYPE) if item.get("id")]
    if not layouts:
        layouts = ["L01"]
    return layouts if all_layouts else [layouts[0]]


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _median_float(vals: List[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def _std_sample(vals: List[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = sum(vals) / len(vals)
    return (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5


def _percentile_90(sorted_vals: List[float]) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    idx = int(round(0.9 * (len(sorted_vals) - 1)))
    return float(sorted_vals[idx])


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    vf = str(fr.get("value") or fr.get("value_field") or "complaints_per_thousand")
    xf = str(fr.get("date") or fr.get("category_field") or fr.get("x_axis_field") or "date")

    y_vals = [float(r.get(vf) or 0) for r in records]
    sorted_y = sorted(y_vals)
    n = len(y_vals)
    mean_all = float(sum(y_vals) / n) if n else 0.0

    flag_counts: Dict[str, int] = {
        "patch_release_flag": sum(1 for r in records if bool(r.get("patch_release_flag"))),
        "recovery_window_flag": sum(1 for r in records if bool(r.get("recovery_window_flag"))),
    }

    p90 = _percentile_90(sorted_y)

    return {
        "_records": records,
        "field_mapping": {"x_field": xf, "y_field": vf},
        "y_global": {
            "max": max(y_vals) if y_vals else 0.0,
            "min": min(y_vals) if y_vals else 0.0,
            "mean": mean_all,
            "median": _median_float(y_vals),
            "std": _std_sample(y_vals),
            "p90": p90,
        },
        "flag_counts": flag_counts,
        "group_mean_y": {},
        "group_counts": {},
        "group_median_y": {},
        "group_min_y": {},
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": str(data.get("chart_type") or CHART_TYPE),
        "theme_id": str(data.get("theme_id") or THEME_ID),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg}
    try:
        exec(solution_code, ns)
        return ns.get("answer", "")
    except Exception as exc:
        return f"ERROR: {exc}"



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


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
        answer = eval_solution_code(str(q["solution_code"]), ds, pkg)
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
        f"Calendar heatmap: {n} daily cells; primary metric from field_roles.value. "
        f"Flags patch_release_flag / recovery_window_flag; cohort firmware_branch; support_coverage_level."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_ID),
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": ["hover", "click", "in_context_click"],
        "qa_pairs": qa_pairs,
    }


def _theme_has_calendar_data_zoom(data: Dict[str, Any]) -> bool:
    """calendar_03 template includes a calendar-range slider; honor opt-out via chart_config."""
    tid = str(data.get("theme_id") or THEME_ID)
    if tid != THEME_ID:
        return False
    chart_cfg = data.get("chart_config") or {}
    if chart_cfg.get("disable_calendar_data_zoom") is True:
        return False
    return True


def build_show_config(stem: str, data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    chart_cfg = data.get("chart_config") or {}
    roles = data.get("field_roles") or {}
    metric_opts = chart_cfg.get("metric_fields") or [str(roles.get("value") or "value")]
    metric_opts = [str(m) for m in metric_opts if m] or ["value"]
    records = (data.get("payload") or {}).get("records") or data.get("records") or []
    group_field = str(roles.get("group") or "")
    groups: List[str] = []
    if group_field:
        for rec in records:
            val = str(rec.get(group_field) or "")
            if val and val not in groups:
                groups.append(val)
    group_opts = ["all"] + sorted(groups) if groups else ["all"]
    active: Dict[str, str] = {
        "metric": rng.choice(metric_opts),
        "group": rng.choice(group_opts),
    }
    cfg: Dict[str, Any] = {
        "active_controls": active,
        "metric_field": active["metric"],
    }
    if _theme_has_calendar_data_zoom(data):
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    return cfg


def scan_data_files(script_dir: Path, positional: str, data_dir_arg: str) -> List[Path]:
    if positional:
        path = Path(positional)
        if path.is_dir():
            return sorted(path.glob("*.json"))
        return [path]
    base = Path(data_dir_arg) if data_dir_arg else (script_dir / "outputs" / "data_json")
    return sorted(base.glob("*.json"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate calendar_03 html/qa dataset artifacts.")
    parser.add_argument("data_path", nargs="?")
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--output-dir", default="")
    parser.add_argument("--layout", default="")
    parser.add_argument("--all-layouts", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    template = (script_dir / TEMPLATE_NAME).read_text(encoding="utf-8")
    tools_embed = load_tools_embed()
    output_dir = Path(args.output_dir) if args.output_dir else (script_dir / "outputs" / "dataset")
    output_dir.mkdir(parents=True, exist_ok=True)

    pkg_path = resolve_package_path(script_dir)
    pkg = load_json(pkg_path) if pkg_path else {"chart_type": CHART_TYPE}

    data_files = [p for p in scan_data_files(script_dir, args.data_path or "", args.data_dir or "") if p.suffix.lower() == ".json"]
    layouts = choose_layouts(args.layout, args.all_layouts)
    wrote = 0
    for data_file in data_files:
        data = load_json(data_file)
        if not data.get("seed_id"):
            continue
        records = extract_records(data)
        title = pick_title(data, script_dir)
        for layout_id in layouts:
            stem = f"{data_file.stem}_{layout_id}"
            html_path = output_dir / f"{stem}.html"
            qa_path = output_dir / f"{stem}.json"
            html_show_path = output_dir / f"{stem}_show.html"
            json_show_path = output_dir / f"{stem}_show.json"
            all_targets = [html_path, qa_path, html_show_path, json_show_path]
            if any(p.exists() for p in all_targets) and not args.overwrite:
                continue
            demo_payload = dict(data)
            demo_payload["payload"] = {"kind": "tabular", "records": records}
            demo_payload["records"] = records
            demo_payload["layout"] = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
            save_text(html_path, render_html(template, title, demo_payload, tools_embed))

            data_run = copy.deepcopy(data)
            data_run["_source_name"] = data_file.name
            data_run["_layout_id"] = layout_id
            bundle = build_qa_bundle_from_template(records, data_run, title, pkg, stem)
            show_cfg = build_show_config(stem, data)
            bundle["show_config"] = show_cfg
            save_json(qa_path, bundle)

            demo_show = copy.deepcopy(demo_payload)
            demo_show["show_config"] = show_cfg
            save_text(html_show_path, render_html(template, title, demo_show, tools_embed))
            bundle_show = copy.deepcopy(bundle)
            bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
            bundle_show["variant"] = "show"
            save_json(json_show_path, bundle_show)
            wrote += 1

    print(f"[ok] wrote {wrote} dataset artifact(s) for {THEME_ID}")
    return 0




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
