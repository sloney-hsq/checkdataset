#!/usr/bin/env python3
"""line08: data_json -> line08_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line08_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line08"
THEME_JSON_NAME = "zzz_line_08_theme.json"
PACKAGE_RE = "zzz_line_08_package_re.json"
PACKAGE_LEGACY = "zzz_line_08_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "trainee_group"
METRIC_OPTIONS: List[str] = ["accuracy_rate"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'line08_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Heatmap. Answer with '
              'the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'line')\n"
                   "if chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'line' in the package specification."},
 {'id': 'line08_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) trainee_group (B) accuracy_rate (C) session_index (D) '
              'module_family. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'session_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'trainee_group':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'accuracy_rate':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is 'session_index' as per the raw_field_roles in derived stats."},
 {'id': 'line08_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'For the alphabetically first trainee group, for session_index 1 through 8 inclusive, take one '
              'accuracy_rate per session (if several rows share a session, use their average for that session). What '
              'is the mean of those per-session values? Require at least six sessions with data; otherwise answer 0.',
  'solution_code': "names = sorted(ds.get('group_mean_y') or {})\n"
                   'if not names:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    g = names[0]\n'
                   '    by_s = {}\n'
                   "    for r in ds.get('_records', []):\n"
                   "        if str(r.get('trainee_group')) != g:\n"
                   '            continue\n'
                   "        if r.get('accuracy_rate') is None:\n"
                   '            continue\n'
                   "        s = r.get('session_index')\n"
                   '        if s is None:\n'
                   '            continue\n'
                   '        si = int(s)\n'
                   '        if not (1 <= si <= 8):\n'
                   '            continue\n'
                   "        by_s.setdefault(si, []).append(float(r['accuracy_rate']))\n"
                   '    vals = []\n'
                   '    for si in range(1, 9):\n'
                   '        if si in by_s:\n'
                   '            v = by_s[si]\n'
                   '            vals.append(sum(v) / len(v))\n'
                   '    if len(vals) < 6:\n'
                   '        answer = round(0.0, 4)\n'
                   '    else:\n'
                   '        answer = round(sum(vals) / len(vals), 4)',
  'solution_note': 'Mean of per-session accuracy_rate for sessions 1–8 for lexicographically first group; >=6 sessions '
                   'required else 0.'},
 {'id': 'line08_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum accuracy_rate observed for Group_Epsilon? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "max_eps = ds['group_max_y']['Group_Epsilon']\nanswer = round(max_eps, 4)",
  'solution_note': 'The group_max_y dictionary provides the maximum accuracy_rate per group.'},
 {'id': 'line08_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Which module_difficulty value occurs in the most records? (A) easy (B) medium (C) hard (D) Two or more '
              'tie for the largest count.',
  'solution_code': "sc = ds.get('stage_counts') or {}\n"
                   'if not sc:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    mx = max(sc.values())\n'
                   '    tops = [k for k, v in sc.items() if v == mx]\n'
                   '    if len(tops) > 1:\n'
                   "        answer = 'D'\n"
                   "    elif tops[0] == 'easy':\n"
                   "        answer = 'A'\n"
                   "    elif tops[0] == 'medium':\n"
                   "        answer = 'B'\n"
                   "    elif tops[0] == 'hard':\n"
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'D'",
  'solution_note': 'Argmax of stage_counts by record count; D if tie or unknown label.'},
 {'id': 'line08_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the rank of Group_Epsilon when groups are ordered by mean accuracy_rate in ascending order? '
              '(Rank 1 = lowest mean.) Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_asc']\n"
                   "rank = rank_list.index('Group_Epsilon') + 1\n"
                   'answer = rank',
  'solution_note': 'The group_rank_by_mean_y_asc list gives groups from lowest to highest mean accuracy_rate.'},
 {'id': 'line08_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'For the alphabetically second trainee group, for session_index 1 through 8 inclusive, take one '
              'accuracy_rate per session (average within the same session if needed). What is the mean of those '
              'per-session values? Require at least six sessions with data; otherwise answer 0.',
  'solution_code': "names = sorted(ds.get('group_mean_y') or {})\n"
                   'if len(names) < 2:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    g = names[1]\n'
                   '    by_s = {}\n'
                   "    for r in ds.get('_records', []):\n"
                   "        if str(r.get('trainee_group')) != g:\n"
                   '            continue\n'
                   "        if r.get('accuracy_rate') is None:\n"
                   '            continue\n'
                   "        s = r.get('session_index')\n"
                   '        if s is None:\n'
                   '            continue\n'
                   '        si = int(s)\n'
                   '        if not (1 <= si <= 8):\n'
                   '            continue\n'
                   "        by_s.setdefault(si, []).append(float(r['accuracy_rate']))\n"
                   '    vals = []\n'
                   '    for si in range(1, 9):\n'
                   '        if si in by_s:\n'
                   '            v = by_s[si]\n'
                   '            vals.append(sum(v) / len(v))\n'
                   '    if len(vals) < 6:\n'
                   '        answer = round(0.0, 4)\n'
                   '    else:\n'
                   '        answer = round(sum(vals) / len(vals), 4)',
  'solution_note': 'Same window rule as q03 but for the second group alphabetically.'},
 {'id': 'line08_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum accuracy_rate observed for Group_Eta? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "min_eta = ds['group_min_y']['Group_Eta']\nanswer = round(min_eta, 4)",
  'solution_note': "Group_Eta's minimum accuracy_rate is available in group_min_y; it enters at session 90."},
 {'id': 'line08_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the mean accuracy_rate for Group_Alpha over sessions 1-4 minus the mean for Group_Beta over '
              'sessions 1-4? (8 points total.)',
  'solution_code': "a=[float(r.get('accuracy_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('trainee_group')) == 'Group_Alpha' and 1 <= int(r.get('session_index') or 0) <= 4]\n"
                   "b=[float(r.get('accuracy_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('trainee_group')) == 'Group_Beta' and 1 <= int(r.get('session_index') or 0) <= 4]\n"
                   'answer=round((sum(a)/len(a) if a else 0.0)-(sum(b)/len(b) if b else 0.0),4)',
  'solution_note': 'Four fixed sessions per named group.'},
 {'id': 'line08_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For the alphabetically first visible trainee group, what is the Pearson correlation coefficient between '
              'session_index and accuracy_rate on sessions 1 through 5? Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('trainee_group') or '') for r in records if str(r.get('trainee_group') "
                   "or '')})\n"
                   "target = labels[0] if labels else ''\n"
                   "pairs = sorted([(float(r.get('session_index') or 0), float(r.get('accuracy_rate') or 0)) for r in "
                   "records if str(r.get('trainee_group')) == target and 1 <= int(r.get('session_index') or 0) <= 5])\n"
                   'xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]\n'
                   'n = len(xs); mx, my = (sum(xs) / n, sum(ys) / n) if n else (0.0, 0.0)\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'dx = math.sqrt(sum((x - mx) ** 2 for x in xs)); dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   'answer = round(num / (dx * dy), 2) if n >= 2 and dx * dy else 0.0',
  'solution_note': 'Pearson r from exactly five tooltip-visible session/value pairs for the alphabetically first '
                   'legend label.'},
 {'id': 'line08_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which group shows the largest standard deviation in accuracy_rate, indicating highest volatility? (A) '
              'Group_Alpha (B) Group_Epsilon (C) Group_Zeta (D) Group_Eta. Answer with the option letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'max_group = max(stds, key=stds.get)\n'
                   "if max_group == 'Group_Alpha':\n"
                   "    answer = 'A'\n"
                   "elif max_group == 'Group_Epsilon':\n"
                   "    answer = 'B'\n"
                   "elif max_group == 'Group_Zeta':\n"
                   "    answer = 'C'\n"
                   "elif max_group == 'Group_Eta':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'group_std_y over non-null accuracy_rate points; Group_Epsilon has the highest standard deviation '
                   'among the four listed groups.'},
 {'id': 'line08_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'After session 100, which group achieves the highest accuracy_rate on calibration modules? (A) '
              'Group_Alpha (B) Group_Epsilon (C) Group_Zeta (D) Group_Eta. Answer with the option letter only.',
  'solution_code': 'grouped = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if int(r.get('session_index') or 0) > 100 and str(r.get('module_family')) == 'calibration':\n"
                   "        grouped.setdefault(str(r.get('trainee_group') or ''), "
                   "[]).append(float(r.get('accuracy_rate') or 0))\n"
                   'means = {g: sum(v) / len(v) for g, v in grouped.items() if v}\n'
                   "leader = sorted(means, key=lambda g: (-means[g], g))[0] if means else ''\n"
                   "answer = {'Group_Alpha': 'A', 'Group_Epsilon': 'B', 'Group_Zeta': 'C', 'Group_Eta': "
                   "'D'}.get(leader, 'D')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line08_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The default chronological view suggests all groups plateau after session 50. Is this true for '
              'Group_Epsilon when considering only calibration modules? (A) Yes (B) No (C) Cannot be determined (D) '
              'Only for easy modules. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\nvals = [(int(float(r.get('session_index') or 0)), float(r.get('accuracy_rate') or 0)) for r in records if str(r.get('trainee_group') or '') == 'Group_Epsilon' and str(r.get('module_family') or '') == 'calibration' and r.get('accuracy_rate') is not None and int(float(r.get('session_index') or 0)) > 50]\nvals.sort()\nif len(vals) < 2:\n    answer = 'C'\nelse:\n    k = min(5, len(vals) // 2)\n    early_mean = sum(v for _, v in vals[:k]) / k\n    late_mean = sum(v for _, v in vals[-k:]) / k\n    answer = 'B' if late_mean > early_mean else 'A'",
  'solution_note': 'Trap: The plateau is a sequencing illusion; Group_Epsilon improves on calibration modules despite '
                   'flat chronological appearance.'},
 {'id': 'line08_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, Group_Alpha appears superior throughout. Does Group_Epsilon surpass Group_Alpha in '
              'mean accuracy on calibration modules after session 100? (A) Yes (B) No (C) They tie (D) Not applicable. '
              'Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _mean(group):\n'
                   "    vals = [float(r.get('accuracy_rate') or 0) for r in rows if str(r.get('trainee_group')) == "
                   "group and str(r.get('module_family')) == 'calibration' and int(r.get('session_index') or 0) > "
                   '100]\n'
                   '    return sum(vals) / len(vals) if vals else None\n'
                   "e, a = _mean('Group_Epsilon'), _mean('Group_Alpha')\n"
                   'if e is None or a is None:\n'
                   "    answer = 'D'\n"
                   'elif e > a:\n'
                   "    answer = 'A'\n"
                   'elif abs(e - a) < 1e-12:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line08_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which group’s apparent leadership in the default view is most dependent on performance in easy assembly '
              'modules rather than hard calibration tasks? (A) Group_Alpha (B) Group_Epsilon (C) Group_Zeta (D) '
              'Group_Eta. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\noptions = ['Group_Alpha', 'Group_Epsilon', 'Group_Zeta', 'Group_Eta']\noverall = {}\nfor name in options:\n    vals = [float(r.get('accuracy_rate') or 0) for r in records if str(r.get('trainee_group') or '') == name and r.get('accuracy_rate') is not None]\n    if vals:\n        overall[name] = sum(vals) / len(vals)\nleader = max(overall, key=overall.get) if overall else ''\nanswer = {'Group_Alpha': 'A', 'Group_Epsilon': 'B', 'Group_Zeta': 'C', 'Group_Eta': 'D'}.get(leader, 'D')",
  'solution_note': 'Trap: Group_Alpha leads overall but falls behind on hard calibration modules, revealing '
                   'task-specific weakness.'},
 {'id': 'line08_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'The interleaving of easy and hard modules creates a masking effect. Which interaction best reveals '
              'Group_Epsilon’s true improvement trajectory? (A) Zoom to sessions 1–50 (B) Reorder by module_family (C) '
              'Filter to v2 equipment (D) Toggle legend off. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\nvals = [(int(float(r.get('session_index') or 0)), float(r.get('accuracy_rate') or 0)) for r in records if str(r.get('trainee_group') or '') == 'Group_Epsilon' and str(r.get('module_family') or '') == 'calibration' and r.get('accuracy_rate') is not None]\nvals.sort()\nif len(vals) < 2:\n    answer = 'D'\nelse:\n    k = min(5, len(vals) // 2)\n    early_mean = sum(v for _, v in vals[:k]) / k\n    late_mean = sum(v for _, v in vals[-k:]) / k\n    answer = 'B' if late_mean > early_mean else 'A'",
  'solution_note': 'Trap: Chronological order masks improvement; reordering by module_family exposes Group_Epsilon’s '
                   'calibration gains.'},
 {'id': 'line08_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the session index where Group_Epsilon first exceeds Group_Alpha in accuracy_rate on a '
              'calibration module? Answer as an integer.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "sessions = sorted({int(r.get('session_index') or 0) for r in rows if str(r.get('module_family')) "
                   "== 'calibration'})\n"
                   'answer = 0\n'
                   'for session in sessions:\n'
                   "    epsilon = next((float(r.get('accuracy_rate') or 0) for r in rows if "
                   "str(r.get('trainee_group')) == 'Group_Epsilon' and str(r.get('module_family')) == 'calibration' "
                   "and int(r.get('session_index') or 0) == session), None)\n"
                   "    alpha = next((float(r.get('accuracy_rate') or 0) for r in rows if str(r.get('trainee_group')) "
                   "== 'Group_Alpha' and str(r.get('module_family')) == 'calibration' and int(r.get('session_index') "
                   'or 0) == session), None)\n'
                   '    if epsilon is not None and alpha is not None and epsilon > alpha:\n'
                   '        answer = session\n'
                   '        break',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line08_q18',
 'level': 'L3',
 'question_type': 'event_impact_assessment',
 'question': 'At the named equipment-swap boundary, is the average accuracy_rate at session 75 lower than at session '
             '74? (A) Yes (B) No (C) They are equal. Answer with the option letter only.',
 'solution_code': "records = ds.get('_records', [])\n"
                  'def mean_at(session):\n'
                  "    values = [float(r.get('accuracy_rate') or 0) for r in records if "
                  "int(float(r.get('session_index') or 0)) == session]\n"
                  '    return sum(values) / len(values) if values else 0.0\n'
                  'a, b = mean_at(75), mean_at(74)\n'
                  "answer = 'A' if a < b else ('B' if a > b else 'C')",
 'solution_note': 'Compare the two explicitly named visible session values.'},
 {'id': 'line08_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Group_Eta enters at session 90 and shows rapid initial learning. Does it maintain top-3 ranking in the '
              'late phase (sessions 101–150)? (A) Yes (B) No (C) Only in easy modules (D) Data insufficient. Answer '
              'with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\nby_session = {}\nfor r in records:\n    session = int(float(r.get('session_index') or 0))\n    if 101 <= session <= 150 and r.get('accuracy_rate') is not None:\n        by_session.setdefault(session, []).append((str(r.get('trainee_group') or ''), float(r.get('accuracy_rate') or 0)))\nranks = []\nfor rows in by_session.values():\n    ordered = sorted(rows, key=lambda item: item[1], reverse=True)\n    names = [name for name, _ in ordered]\n    if 'Group_Eta' in names:\n        ranks.append(names.index('Group_Eta') + 1)\nanswer = 'A' if ranks and all(rank <= 3 for rank in ranks) else ('B' if ranks else 'D')",
  'solution_note': 'Trap: Group_Eta starts strong but fails to retain gains post-swap and does not stay in top-3 '
                   'late.'},
 {'id': 'line08_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which mechanism explains why the default view misleads about learning progress? (A) Crossing '
              'trajectories (B) Regime shift (C) Secondary metric qualification (D) Sequencing artifact from mixed '
              'difficulty. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\ndef _gain(family):\n    vals = [(int(float(r.get('session_index') or 0)), float(r.get('accuracy_rate') or 0)) for r in records if str(r.get('trainee_group') or '') == 'Group_Epsilon' and str(r.get('module_family') or '') == family and r.get('accuracy_rate') is not None]\n    vals.sort()\n    if len(vals) < 2:\n        return None\n    k = min(5, len(vals) // 2)\n    return sum(v for _, v in vals[-k:]) / k - sum(v for _, v in vals[:k]) / k\ncalibration_gain = _gain('calibration')\nother_gains = [g for family in ('assembly', 'testing', 'maintenance') for g in [_gain(family)] if g is not None]\nanswer = 'D' if calibration_gain is not None and other_gains and calibration_gain > max(other_gains) else 'A'",
  'solution_note': 'Trap: The plateau illusion stems from interleaving easy/hard modules (sequencing artifact), not '
                   'just noise or events.'}]


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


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
    return f"Line ({THEME_SLUG})"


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


# ---------------------------------------------------------------------------
# ds context / eval / QA bundle
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文（line08：accuracy_rate 空值不参与 y 统计；stage_counts 按 module_difficulty）。"""
    fr = data.get("field_roles") or {}

    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "session_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or "trainee_group")
    y_fields = fr.get("y_axis_fields") or ["accuracy_rate"]
    y_field = y_fields[0] if y_fields else "accuracy_rate"
    stage_field = "module_difficulty"

    stage_counts: Dict[str, int] = {}
    for r in records:
        st = str(r.get(stage_field, ""))
        if st:
            stage_counts[st] = stage_counts.get(st, 0) + 1

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    for r in records:
        if r.get(y_field) is None:
            continue
        g = str(r.get(group_field, ""))
        y = float(r[y_field])
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)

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

    def _pearson_r(xs: List[float], ys: List[float]) -> float:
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

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = sorted(group_mean, key=group_mean.get, reverse=True)

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs: List[float] = []
        ys: List[float] = []
        for r in records:
            if str(r.get(group_field)) != g:
                continue
            if r.get(y_field) is None:
                continue
            xs.append(float(r[x_field]))
            ys.append(float(r[y_field]))
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs: List[float] = []
    all_ys: List[float] = []
    for r in records:
        if r.get(y_field) is None:
            continue
        all_xs.append(float(r[x_field]))
        all_ys.append(float(r[y_field]))
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    raw_field_roles: Dict[str, Any] = dict(fr)
    raw_field_roles["x_axis_field"] = x_field
    raw_field_roles["group_by_field"] = group_field

    return {
        "_records": records,
        "raw_field_roles": raw_field_roles,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": sum(all_y) / len(all_y) if all_y else 0,
            "median": _median(all_y) if all_y else 0,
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
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "aggregate_xy_r": aggregate_xy_r,
        "multi_y_stats": {},
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。"""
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
    """从 QA_POOL 随机抽取 n_sample 道题，执行 solution_code 得到答案。"""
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
        f"Line chart: {n} records; metric accuracy_rate (trainee groups / sessions); "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line08_instance",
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


# ---------------------------------------------------------------------------
# show_config
# ---------------------------------------------------------------------------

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
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)

    vis_pct = rng.randint(15, 100)
    x_start = rng.randint(0, 100 - vis_pct)
    x_end = x_start + vis_pct
    cfg["data_zoom"] = {"start": x_start, "end": x_end, "visible_percent": vis_pct}

    m = rng.choice(METRIC_OPTIONS)
    cfg["active_controls"] = {"metric": m}
    cfg["metric_field"] = m

    return cfg


# ---------------------------------------------------------------------------
# process / main
# ---------------------------------------------------------------------------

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
        if data_path.is_file() and data_path.suffix.lower() == ".json":
            return [data_path] if _is_instance_data_json(data_path) else []
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(
        description="line08: inject line08_template -> outputs/dataset",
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




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
