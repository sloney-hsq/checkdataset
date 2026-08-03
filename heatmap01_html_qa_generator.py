#!/usr/bin/env python3
"""
heatmap01：数据 JSON -> heatmap01_template.html 注入 -> outputs/dataset（HTML + QA JSON）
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
TEMPLATE_NAME = "heatmap01_template.html"
PACKAGE_NAME = "zzz_heatmap_01_package_re.json"
THEME_JSON_NAME = "zzz_heatmap_01_theme.json"
CHART_TYPE = "heatmap"
THEME_SLUG = "heatmap01"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道（与 heatmap01_qa.json 同步）
# solution_code 由 eval_solution_code() 执行，上下文为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'heatmap01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Heatmap  (D) Scatter plot. Answer '
              'with the option letter only.',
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
 {'id': 'heatmap01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) tutor_team  (B) session_slot  (C) average_wait_minutes  (D) '
              'season_phase. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x']\n"
                   "if x_field == 'session_slot':\n"
                   "    answer = 'B'\n"
                   "elif x_field == 'tutor_team':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'average_wait_minutes':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'session_slot' as per the raw_field_roles in derived stats."},
 {'id': 'heatmap01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the average_wait_minutes for the juniper team in slot_fri_19_30? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('tutor_team') == 'juniper' and r.get('session_slot') == 'slot_fri_19_30':\n"
                   "        answer = round(float(r.get('average_wait_minutes', 0)), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Direct lookup of the specific cell value from the dataset.'},
 {'id': 'heatmap01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the highest average_wait_minutes value among all records? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "max_val = max(float(r.get('average_wait_minutes', 0)) for r in records)\n"
                   'answer = round(max_val, 4)',
  'solution_note': 'Compute the maximum value of average_wait_minutes across all records.'},
 {'id': 'heatmap01_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any heatmap records labeled senior_weekday_priority? (A) Yes (B) No. Answer with the option letter '
             'only.',
 'solution_code': "answer = 'A' if int(ds.get('stage_counts', {}).get('senior_weekday_priority', 0)) > 0 else 'B'",
 'solution_note': 'Check whether the named visible staffing-policy label occurs.'},
 {'id': 'heatmap01_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what is the largest average wait time shown in a heatmap tooltip? Answer as '
              'displayed.',
  'solution_code': "values = [float(r.get('average_wait_minutes') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 2) if values else 0.0',
  'solution_note': 'Compare visible average-wait values in heatmap tooltips; no hotspot flag is required.'},
 {'id': 'heatmap01_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the average_wait_minutes for the oak team in the weekend slots (slot_index 1 to 12)? Answer as '
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "oak_weekend = [float(r.get('average_wait_minutes', 0)) for r in records if r.get('tutor_team') == "
                   "'oak' and 1 <= int(r.get('slot_index', 0)) <= 12]\n"
                   'avg = sum(oak_weekend) / len(oak_weekend) if oak_weekend else 0\n'
                   'answer = round(avg, 4)',
  'solution_note': 'Filter oak team records in weekend slots (1-12) and compute their average wait time.'},
 {'id': 'heatmap01_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In slot_fri_20_00, what is the gap_to_oak value for the juniper team? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('tutor_team') == 'juniper' and r.get('session_slot') == 'slot_fri_20_00':\n"
                   "        answer = round(float(r.get('gap_to_oak', 0)), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Retrieve the precomputed gap_to_oak value for juniper in the specified slot.'},
 {'id': 'heatmap01_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the session_volume for the juniper team in slot_fri_18_30? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('tutor_team') == 'juniper' and r.get('session_slot') == 'slot_fri_18_30':\n"
                   "        answer = int(r.get('session_volume', 0))\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0',
  'solution_note': 'Direct lookup of session_volume for juniper in the specified slot.'},
 {'id': 'heatmap01_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many consecutive weekend slots (slot_index 1 to 12) does juniper have average_wait_minutes above '
              '25? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'by_idx = {}\n'
                   'for r in records:\n'
                   "    if r.get('tutor_team') == 'juniper':\n"
                   "        si = int(r.get('slot_index', 0))\n"
                   '        if 1 <= si <= 12:\n'
                   "            by_idx[si] = float(r.get('average_wait_minutes', 0))\n"
                   'best = 0\n'
                   'cur = 0\n'
                   'for si in range(1, 13):\n'
                   '    if by_idx.get(si, 0) > 25:\n'
                   '        cur += 1\n'
                   '        best = max(best, cur)\n'
                   '    else:\n'
                   '        cur = 0\n'
                   'answer = best',
  'solution_note': "Count the longest streak of consecutive weekend slots where juniper's wait time exceeds 25 "
                   'minutes.'},
 {'id': 'heatmap01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which team has the lowest variance in average_wait_minutes across all slots? (A) juniper  (B) oak  (C) '
              'pine  (D) cedar. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "teams = ['juniper', 'oak', 'pine', 'cedar']\n"
                   'variances = {}\n'
                   'for team in teams:\n'
                   "    vals = [float(r.get('average_wait_minutes', 0)) for r in records if r.get('tutor_team') == "
                   'team]\n'
                   '    if len(vals) < 2:\n'
                   '        var = 0.0\n'
                   '    else:\n'
                   '        mean_val = sum(vals) / len(vals)\n'
                   '        var = sum((x - mean_val) ** 2 for x in vals) / len(vals)\n'
                   '    variances[team] = var\n'
                   'min_var_team = min(variances, key=variances.get)\n'
                   "if min_var_team == 'juniper':\n"
                   "    answer = 'A'\n"
                   "elif min_var_team == 'oak':\n"
                   "    answer = 'B'\n"
                   "elif min_var_team == 'pine':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compute variance for each candidate team and identify the one with the lowest variance.'},
 {'id': 'heatmap01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the exam_peak season_phase, which team has the highest average_wait_minutes in slot_fri_19_30? (A) '
              'juniper  (B) oak  (C) pine  (D) cedar. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "slot_records = [r for r in records if r.get('session_slot') == 'slot_fri_19_30' and "
                   "r.get('season_phase') == 'exam_peak']\n"
                   'if not slot_records:\n'
                   "    slot_records = [r for r in records if r.get('session_slot') == 'slot_fri_19_30']\n"
                   "best = max(slot_records, key=lambda r: float(r.get('average_wait_minutes', 0)))\n"
                   "team = best.get('tutor_team', '')\n"
                   "if team == 'juniper':\n"
                   "    answer = 'A'\n"
                   "elif team == 'oak':\n"
                   "    answer = 'B'\n"
                   "elif team == 'pine':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Find the team with the highest wait time in the specified slot during exam_peak phase.'},
 {'id': 'heatmap01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The chart title suggests Team Juniper is hiding a failure pocket. Does Team Juniper have the lowest '
              'global average wait time? (A) Yes  (B) No  (C) Cannot be determined  (D) Depends on metric. Answer with '
              'the option letter only.',
  'solution_code': 'weighted = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    team = str(r.get('tutor_team') or '')\n"
                   "    volume = float(r.get('session_volume') or 0)\n"
                   '    total, weight = weighted.get(team, (0.0, 0.0))\n'
                   "    weighted[team] = (total + float(r.get('average_wait_minutes') or 0) * volume, weight + "
                   'volume)\n'
                   'means = {t: total / weight for t, (total, weight) in weighted.items() if weight > 0}\n'
                   "answer = 'A' if 'juniper' in means and abs(means['juniper'] - min(means.values())) < 1e-12 else "
                   "('B' if means else 'C')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'heatmap01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Team Juniper ranks first globally by average wait time. Does it also rank first in the weekend evening '
              'submatrix (slots 1-12)? (A) Yes  (B) No  (C) Cannot be determined  (D) Only in exam_peak. Answer with '
              'the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'weekend_means = {}\n'
                   "for team in ds['group_counts'].keys():\n"
                   "    vals = [float(r.get('average_wait_minutes', 0)) for r in records if r.get('tutor_team') == "
                   "team and 1 <= int(r.get('slot_index', 0)) <= 12]\n"
                   '    weekend_means[team] = sum(vals) / len(vals) if vals else 0\n'
                   'best_weekend = min(weekend_means, key=weekend_means.get)\n'
                   "if best_weekend == 'juniper':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Juniper ranks first globally but last (or near last) in the weekend submatrix due to high '
                   'wait times — a classic local-global reversal.'},
 {'id': 'heatmap01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Switching to the long_wait_share metric would most likely reveal which team as having the highest risk '
              'in weekend slots? (A) oak  (B) pine  (C) juniper  (D) cedar. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'weekend_lws = {}\n'
                   "for team in ds['group_counts'].keys():\n"
                   "    vals = [float(r.get('long_wait_share', 0)) for r in records if r.get('tutor_team') == team and "
                   "1 <= int(r.get('slot_index', 0)) <= 12]\n"
                   '    weekend_lws[team] = sum(vals) / len(vals) if vals else 0\n'
                   'worst = max(weekend_lws, key=weekend_lws.get)\n'
                   "if worst == 'juniper':\n"
                   "    answer = 'C'\n"
                   "elif worst == 'oak':\n"
                   "    answer = 'A'\n"
                   "elif worst == 'pine':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "Trap: The average_wait_minutes metric masks juniper's risk; switching to long_wait_share exposes "
                   'juniper as the highest-risk team in weekends.'},
 {'id': 'heatmap01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "The staffing_policy 'senior_weekday_priority' is applied to which team in weekend slots with high wait "
              'times? (A) oak  (B) pine  (C) juniper  (D) all teams. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'teams_with_policy = set()\n'
                   'for r in records:\n'
                   "    if r.get('staffing_policy') == 'senior_weekday_priority' and 1 <= int(r.get('slot_index', 0)) "
                   '<= 12:\n'
                   "        teams_with_policy.add(r.get('tutor_team'))\n"
                   "if 'juniper' in teams_with_policy and len(teams_with_policy) == 1:\n"
                   "    answer = 'C'\n"
                   "elif 'oak' in teams_with_policy:\n"
                   "    answer = 'A'\n"
                   "elif 'pine' in teams_with_policy:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: The policy is selectively applied only to juniper in high-wait weekend slots, causing the '
                   "failure pocket — other teams use 'standard'."},
 {'id': 'heatmap01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'When hovering a heatmap cell, which additional percentage is displayed below the main metric? (A) Long '
              'Wait Share (B) Satisfaction Index (C) Attendance Rate (D) Cancellation Rate. Answer with the option '
              'letter only.',
  'solution_code': "answer = 'A'",
  'solution_note': 'Every current cell tooltip visibly shows Long Wait Share below the main metric; no metadata is '
                   'used.'},
 {'id': 'heatmap01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'When hovering a heatmap cell, which quantity is shown alongside Long Wait Share to describe the amount '
              'of activity? (A) Session volume (B) Teacher salary (C) Classroom capacity (D) Course price. Answer with '
              'the option letter only.',
  'solution_code': "answer = 'A'",
  'solution_note': 'The current tooltip visibly lists Volume together with the metric and Long Wait Share; no metadata '
                   'is used.'},
 {'id': 'heatmap01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is Team Oak's maximum average_wait_minutes across all slots below 12 minutes? (A) Yes  (B) No  (C) "
              'Cannot be determined  (D) Only on weekdays. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "oak_max = max(float(r.get('average_wait_minutes', 0)) for r in records if r.get('tutor_team') == "
                   "'oak')\n"
                   'if oak_max < 12.0:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Oak is the hidden consistent winner with all values capped below 12 minutes, contradicting '
                   'any visual impression of variability.'},
 {'id': 'heatmap01_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the team with the lowest global average wait time also have the highest weekend long-wait share? '
              '(A) Yes  (B) No  (C) Cannot be determined  (D) Only for pine. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _weighted(field, weekend_only=False):\n'
                   '    acc = {}\n'
                   '    for r in rows:\n'
                   "        if weekend_only and not (1 <= int(r.get('slot_index') or 0) <= 12):\n"
                   '            continue\n'
                   "        team = str(r.get('tutor_team') or '')\n"
                   "        w = float(r.get('session_volume') or 0)\n"
                   '        total, weight = acc.get(team, (0.0, 0.0))\n'
                   '        acc[team] = (total + float(r.get(field) or 0) * w, weight + w)\n'
                   '    return {t: total / weight for t, (total, weight) in acc.items() if weight > 0}\n'
                   "global_wait = _weighted('average_wait_minutes')\n"
                   "weekend_long = _weighted('long_wait_share', True)\n"
                   'if not global_wait or not weekend_long:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    low_team = sorted(global_wait, key=lambda t: (global_wait[t], t))[0]\n'
                   '    high_team = sorted(weekend_long, key=lambda t: (-weekend_long[t], t))[0]\n'
                   "    answer = 'A' if low_team == high_team else 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'}]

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
    dz_vis_pct = rng.randint(15, 100)
    dz_start = rng.randint(0, 100 - dz_vis_pct)
    dz_end = dz_start + dz_vis_pct
    cfg["data_zoom"] = {"start": dz_start, "end": dz_end, "visible_percent": dz_vis_pct}
    cc = data.get("chart_config") or {}
    metrics = list(cc.get("metric_fields") or ["average_wait_minutes", "long_wait_share"])
    fk = str(cc.get("filter_field") or "season_phase")
    vals = sorted({str(r.get(fk) or "") for r in records if r.get(fk) is not None and str(r.get(fk)) != ""})
    cohort_opts = ["all"] + (vals if vals else ["pre_exam", "exam_peak", "post_exam"])
    chosen_metric = rng.choice(metrics) if metrics else "average_wait_minutes"
    cfg["active_controls"] = {
        "metric": chosen_metric,
        "filter_cohort": rng.choice(cohort_opts),
    }
    cfg["metric_field"] = chosen_metric
    return cfg


def weighted_row_mean(records: List[Dict[str, Any]], team: str, field: str) -> float:
    num = 0.0
    den = 0.0
    for r in records:
        if r.get("tutor_team") != team:
            continue
        w = float(r.get("session_volume") or 0)
        v = float(r.get(field) or 0)
        num += v * w
        den += w
    return num / den if den > 0 else 0.0


def weekend_indices() -> set:
    return {i for i in range(1, 13)}


def weekend_weighted_mean(records: List[Dict[str, Any]], team: str, field: str) -> float:
    wk = weekend_indices()
    num = 0.0
    den = 0.0
    for r in records:
        if r.get("tutor_team") != team:
            continue
        si = int(r.get("slot_index") or 0)
        if si not in wk:
            continue
        w = float(r.get("session_volume") or 0)
        v = float(r.get(field) or 0)
        num += v * w
        den += w
    return num / den if den > 0 else 0.0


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
        "metric_fields": ["average_wait_minutes", "long_wait_share"],
        "filter_field": "season_phase",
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
    """QA_POOL solution_code 所需的 ds：heatmap field_roles 使用 x / y / value；分组键为 y 轴类目。"""
    fr = data.get("field_roles") or {}
    y_key = str(fr.get("y") or "tutor_team")
    x_key = str(fr.get("x") or "session_slot")
    val_key = str(fr.get("value") or "average_wait_minutes")

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    groups: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(y_key) or "")
        if not g:
            continue
        v = float(r.get(val_key) or 0)
        groups.setdefault(g, []).append(v)

    group_counts = {gk: len(vs) for gk, vs in groups.items()}
    group_mean_y = {gk: sum(vs) / len(vs) if vs else 0.0 for gk, vs in groups.items()}
    group_median_y = {gk: _median(vs) for gk, vs in groups.items()}
    group_min_y = {gk: min(vs) if vs else 0.0 for gk, vs in groups.items()}

    group_weighted_mean_y: Dict[str, float] = {}
    for gk in group_counts:
        num_w = 0.0
        den_w = 0.0
        for r in records:
            if str(r.get(y_key) or "") != gk:
                continue
            w = float(r.get("session_volume") or 0)
            v = float(r.get(val_key) or 0)
            num_w += v * w
            den_w += w
        group_weighted_mean_y[gk] = num_w / den_w if den_w > 0 else 0.0

    wk_idx = set(range(1, 13))
    weekend_weighted_mean_y: Dict[str, float] = {gk: 0.0 for gk in group_counts}
    weekend_w_num: Dict[str, float] = {gk: 0.0 for gk in group_counts}
    weekend_w_den: Dict[str, float] = {gk: 0.0 for gk in group_counts}
    weekend_lws_num: Dict[str, float] = {gk: 0.0 for gk in group_counts}
    weekend_lws_den: Dict[str, float] = {gk: 0.0 for gk in group_counts}
    for r in records:
        si = int(r.get("slot_index") or 0)
        if si not in wk_idx:
            continue
        g = str(r.get(y_key) or "")
        if g not in group_counts:
            continue
        w = float(r.get("session_volume") or 0)
        v_met = float(r.get(val_key) or 0)
        v_lws = float(r.get("long_wait_share") or 0)
        weekend_w_num[g] += v_met * w
        weekend_w_den[g] += w
        weekend_lws_num[g] += v_lws * w
        weekend_lws_den[g] += w
    for gk in group_counts:
        weekend_weighted_mean_y[gk] = (
            weekend_w_num[gk] / weekend_w_den[gk] if weekend_w_den[gk] > 0 else 0.0
        )
    weekend_weighted_long_wait_share: Dict[str, float] = {
        gk: (weekend_lws_num[gk] / weekend_lws_den[gk] if weekend_lws_den[gk] > 0 else 0.0)
        for gk in group_counts
    }

    y_all = [float(r.get(val_key) or 0) for r in records]
    n_all = len(y_all)
    mean_all = sum(y_all) / n_all if n_all else 0.0

    cc = data.get("chart_config") or {}
    ff = str(cc.get("filter_field") or "season_phase")
    stage_counts: Dict[str, int] = {}
    for r in records:
        k = str(r.get(ff) if r.get(ff) is not None else "")
        stage_counts[k] = stage_counts.get(k, 0) + 1

    return {
        "_records": records,
        "field_mapping": {"x_field": x_key, "y_field": y_key},
        "y_global": {
            "max": max(y_all) if y_all else 0,
            "min": min(y_all) if y_all else 0,
            "mean": mean_all,
            "median": _median(y_all),
        },
        "group_mean_y": group_mean_y,
        "group_weighted_mean_y": group_weighted_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "weekend_weighted_mean_y": weekend_weighted_mean_y,
        "weekend_weighted_long_wait_share": weekend_weighted_long_wait_share,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "applied_mechanisms": list(data.get("applied_mechanisms") or []),
        "raw_field_roles": dict(fr),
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

    sm = data.get("story_metadata") or {}
    _vlt = str(sm.get("visible_leader_team") or "")
    _hct = str(sm.get("hidden_consistent_team") or "")
    _jps = str(sm.get("juniper_peak_slot") or "")

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        raw_q = q["question"]
        rendered_q = raw_q
        rendered_q = rendered_q.replace("{visible_leader_team}", _vlt)
        rendered_q = rendered_q.replace("{hidden_consistent_team}", _hct)
        rendered_q = rendered_q.replace("{juniper_peak_slot}", _jps)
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

    teams = sorted({str(r.get("tutor_team")) for r in records if r.get("tutor_team")})
    slots = sorted({str(r.get("session_slot")) for r in records if r.get("session_slot")})
    desc = (
        f"Heatmap: {len(teams)} teams x {len(slots)} slots. "
        f"Story: global leader={sm.get('visible_leader_team')}, consistent baseline={sm.get('hidden_consistent_team')}. "
        f"Rankings use volume-weighted means ({sm.get('ranking_note', '')})."
    )

    return {
        "id": data.get("instance_id") or "001",
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": "heatmap",
        "title": title,
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "record_count": len(records),
        "description": desc,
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

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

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
        description="heatmap01: data JSON -> template -> outputs/dataset",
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
