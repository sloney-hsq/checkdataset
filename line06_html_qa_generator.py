#!/usr/bin/env python3
"""line06: data_json -> line06_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line06_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line06"
THEME_JSON_NAME = "zzz_line_06_theme.json"
PACKAGE_RE = "zzz_line_06_package_re.json"
PACKAGE_LEGACY = "zzz_line_06_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "series_id"
METRIC_OPTIONS: List[str] = ["harvested_kg", "kg_per_kwh"]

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
QA_POOL: List[Dict[str, Any]] = [{'id': 'line06_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Scatter plot (C) Line chart (D) Pie chart. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'line')\n"
                   "if chart_type == 'line':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'line' in the package specification."},
 {'id': 'line06_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) series_id (B) harvested_kg (C) kg_per_kwh (D) '
              'week_index. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'week_index':\n"
                   "    answer = 'D'\n"
                   "elif x_field == 'series_id':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'harvested_kg':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The x-axis field is specified as 'week_index' in the raw_field_roles from the seed "
                   'data.'},
 {'id': 'line06_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean harvested_kg for the alphabetically first series_id during week_index 1 '
              'through 8 inclusive (eight weekly points)?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('series_id', '')) for r in records if str(r.get('series_id', "
                   "'')).strip()})\n"
                   'if not labels:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    reg = labels[0]\n'
                   '    vals = [\n'
                   "        float(r.get('harvested_kg') or 0)\n"
                   '        for r in records\n'
                   "        if str(r.get('series_id')) == reg and 1 <= int(float(r.get('week_index', 0))) <= "
                   '8\n'
                   '    ]\n'
                   '    mean_val = sum(vals) / len(vals) if vals else 0.0\n'
                   '    answer = round(mean_val, 4)',
  'solution_note': 'Mean harvested_kg for lexicographically smallest series_id over week_index 1-8 '
                   '(eight-point scope).'},
 {'id': 'line06_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum harvested_kg value observed for the 'heated_glasshouses' regime? Answer "
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['heated_glasshouses']\nanswer = round(max_val, 4)",
  'solution_note': "The group-wise maximum for 'heated_glasshouses' is available in ds['group_max_y']."},
 {'id': 'line06_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'At week_index 10, is harvested_kg for the alphabetically first series_id strictly greater '
              'than for the alphabetically second? (A) Yes (B) No (C) Equal (D) Cannot determine.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('series_id', '')) for r in records if str(r.get('series_id', "
                   "'')).strip()})\n"
                   '\n'
                   'def _v(reg):\n'
                   '    return next(\n'
                   "        (float(r.get('harvested_kg') or 0) for r in records if str(r.get('series_id')) "
                   "== reg and int(float(r.get('week_index', 0))) == 10),\n"
                   '        None,\n'
                   '    )\n'
                   '\n'
                   'if len(labels) < 2:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    a, b = labels[0], labels[1]\n'
                   '    va, vb = _v(a), _v(b)\n'
                   '    if va is None or vb is None:\n'
                   "        answer = 'D'\n"
                   '    elif abs(va - vb) < 1e-9:\n'
                   "        answer = 'C'\n"
                   '    elif va > vb:\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   "        answer = 'B'\n",
  'solution_note': 'Compare first vs second series_id by name at week_index 10.'},
 {'id': 'line06_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the rank of 'passive_solar' by mean harvested_kg among all regimes, where rank 1 is "
              'highest? Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\n"
                   "rank = rank_list.index('passive_solar') + 1\n"
                   'answer = round(rank, 4)',
  'solution_note': 'The descending rank list by mean harvested_kg is given; passive_solar is at position 3 '
                   '(1-indexed).'},
 {'id': 'line06_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the mean kg_per_kwh for 'heated_glasshouses' during the cold snap weeks (24-32)? "
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'cold_weeks = range(24, 33)\n'
                   "vals = [r['kg_per_kwh'] for r in records if r['series_id'] == 'heated_glasshouses' and "
                   "r['week_index'] in cold_weeks]\n"
                   'mean_val = sum(vals) / len(vals) if vals else 0\n'
                   'answer = round(mean_val, 4)',
  'solution_note': 'Filter records for heated_glasshouses in weeks 24-32 and compute mean kg_per_kwh.'},
 {'id': 'line06_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the Pearson correlation between week_index and harvested_kg for the alphabetically '
              'first visible series_id, using only week_index 10 through 14 inclusive (five weekly points)? '
              'Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('series_id', '')) for r in records if str(r.get('series_id', "
                   "'')).strip()})\n"
                   'if not labels:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    reg = labels[0]\n'
                   '    pairs = []\n'
                   '    for r in records:\n'
                   "        if str(r.get('series_id')) != reg:\n"
                   '            continue\n'
                   "        w = int(float(r.get('week_index', 0)))\n"
                   '        if not (10 <= w <= 14):\n'
                   '            continue\n'
                   "        pairs.append((float(w), float(r.get('harvested_kg') or 0)))\n"
                   '    xs = [a for a, _ in pairs]\n'
                   '    ys = [b for _, b in pairs]\n'
                   '    n = len(xs)\n'
                   '    if n < 2:\n'
                   '        answer = round(0.0, 4)\n'
                   '    else:\n'
                   '        mx, my = sum(xs) / n, sum(ys) / n\n'
                   '        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   '        dx = math.sqrt(sum((x - mx) ** 2 for x in xs))\n'
                   '        dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   '        r_val = (num / (dx * dy)) if dx * dy else 0.0\n'
                   '        answer = round(r_val, 2)\n',
  'solution_note': 'Pearson r from exactly five tooltip-visible week/value pairs for the alphabetically '
                   'first legend label.'},
 {'id': 'line06_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "At week 50, what is the difference in kg_per_kwh between 'passive_solar' and "
              "'heated_glasshouses'? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "records = ds.get('_records', [])\n"
                   "passive_val = next((r['kg_per_kwh'] for r in records if r['series_id'] == "
                   "'passive_solar' and r['week_index'] == 50), 0)\n"
                   "heated_val = next((r['kg_per_kwh'] for r in records if r['series_id'] == "
                   "'heated_glasshouses' and r['week_index'] == 50), 0)\n"
                   'diff = passive_val - heated_val\n'
                   'answer = round(diff, 4)',
  'solution_note': 'Retrieve kg_per_kwh values for both regimes at week 50 and compute the difference.'},
 {'id': 'line06_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "How many weeks does 'advanced_led' have harvested_kg above 900? Answer as an integer.",
  'solution_code': "records = ds.get('_records', [])\n"
                   "count = sum(1 for r in records if r['series_id'] == 'advanced_led' and r['harvested_kg'] "
                   '> 900)\n'
                   'answer = round(count, 4)',
  'solution_note': 'Count records for advanced_led where harvested_kg exceeds 900.'},
 {'id': 'line06_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which regime shows the most volatile kg_per_kwh trajectory around weeks 62-70? (A) '
              'geothermal_stable (B) hybrid_ventilated (C) insulated_poly (D) standard_tunnel. Answer with '
              'the option letter only.',
  'solution_code': "import math\nrecords = ds.get('_records', [])\noptions = ['geothermal_stable', 'hybrid_ventilated', 'insulated_poly', 'standard_tunnel']\nscores = {}\nfor name in options:\n    vals = [float(r.get('kg_per_kwh') or 0) for r in records if str(r.get('series_id') or '') == name and 62 <= int(float(r.get('week_index') or 0)) <= 70]\n    if len(vals) >= 2:\n        mean_val = sum(vals) / len(vals)\n        scores[name] = sum((v - mean_val) ** 2 for v in vals) / len(vals)\nbest = max(scores, key=scores.get) if scores else ''\nanswer = {'geothermal_stable': 'A', 'hybrid_ventilated': 'B', 'insulated_poly': 'C', 'standard_tunnel': 'D'}.get(best, 'D')",
  'solution_note': 'The generator code explicitly applies a volatility cluster to geothermal_stable around '
                   'weeks 62-70.'},
 {'id': 'line06_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'From week 81 to week 88, which regime has the largest increase in kg_per_kwh? (A) '
              'heated_glasshouses (B) passive_solar (C) advanced_led (D) geothermal_stable. Answer with the '
              'option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "options = ['heated_glasshouses', 'passive_solar', 'advanced_led', 'geothermal_stable']\n"
                   "values = {(str(r.get('series_id') or ''), int(float(r.get('week_index') or 0))): "
                   "float(r.get('kg_per_kwh') or 0) for r in records}\n"
                   'deltas = {name: values[(name, 88)] - values[(name, 81)] for name in options if (name, '
                   '81) in values and (name, 88) in values}\n'
                   "best = max(deltas, key=deltas.get) if deltas else ''\n"
                   "answer = {'heated_glasshouses': 'A', 'passive_solar': 'B', 'advanced_led': 'C', "
                   "'geothermal_stable': 'D'}.get(best, 'D')",
  'solution_note': 'Compare the eight visible kg_per_kwh values for the four named series at weeks 81 and '
                   '88.'},
 {'id': 'line06_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "The default view suggests 'heated_glasshouses' is the best performer. Is this true when "
              'considering kg_per_kwh after week 32? (A) Yes (B) No (C) Cannot be determined (D) Only during '
              'cold snap. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\nby_regime = {}\nfor r in records:\n    if int(float(r.get('week_index') or 0)) <= 32:\n        continue\n    name = str(r.get('series_id') or '')\n    by_regime.setdefault(name, []).append(float(r.get('kg_per_kwh') or 0))\nmeans = {name: sum(vals) / len(vals) for name, vals in by_regime.items() if vals}\nif 'heated_glasshouses' not in means:\n    answer = 'C'\nelse:\n    best = max(means, key=means.get)\n    answer = 'A' if best == 'heated_glasshouses' else 'B'",
  'solution_note': 'Trap: The aggregate illusion from harvested_kg misleads; on kg_per_kwh after week 32, '
                   'heated_glasshouses is actually the worst performer.'},
 {'id': 'line06_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Between week 24 and week 32, does the kg_per_kwh ordering of heated_glasshouses versus '
              'passive_solar reverse? (A) Yes (B) No (C) They tie at an endpoint (D) Cannot determine. '
              'Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "values = {(str(r.get('series_id') or ''), int(float(r.get('week_index') or 0))): "
                   "float(r.get('kg_per_kwh') or 0) for r in records}\n"
                   "keys = [('heated_glasshouses', 24), ('passive_solar', 24), ('heated_glasshouses', 32), "
                   "('passive_solar', 32)]\n"
                   'if not all(key in values for key in keys):\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    start = values[('heated_glasshouses', 24)] - values[('passive_solar', 24)]\n"
                   "    end = values[('heated_glasshouses', 32)] - values[('passive_solar', 32)]\n"
                   "    answer = 'C' if start == 0 or end == 0 else ('A' if start * end < 0 else 'B')",
  'solution_note': 'Use the four visible kg_per_kwh endpoint values for the two named series.'},
 {'id': 'line06_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'At week 33, is heated_glasshouses less efficient than passive_solar on kg_per_kwh? (A) Yes '
              '(B) No (C) They are equal (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "values = {str(r.get('series_id') or ''): float(r.get('kg_per_kwh') or 0) for r in "
                   "records if int(float(r.get('week_index') or 0)) == 33 and str(r.get('series_id') or '') "
                   "in {'heated_glasshouses', 'passive_solar'}}\n"
                   "a, b = values.get('heated_glasshouses'), values.get('passive_solar')\n"
                   "answer = 'D' if a is None or b is None else ('A' if a < b else ('B' if a > b else 'C'))",
  'solution_note': 'Compare the two visible week-33 kg_per_kwh values.'},
 {'id': 'line06_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'At week 88, does passive_solar have the highest kg_per_kwh among heated_glasshouses, '
              'passive_solar, advanced_led, and geothermal_stable? (A) Yes (B) No (C) It ties for highest '
              '(D) Cannot determine. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "options = {'heated_glasshouses', 'passive_solar', 'advanced_led', 'geothermal_stable'}\n"
                   "values = {str(r.get('series_id') or ''): float(r.get('kg_per_kwh') or 0) for r in "
                   "records if int(float(r.get('week_index') or 0)) == 88 and str(r.get('series_id') or '') "
                   'in options}\n'
                   'if set(values) != options:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    highest = max(values.values())\n'
                   '    leaders = [name for name, value in values.items() if value == highest]\n'
                   "    answer = 'A' if leaders == ['passive_solar'] else ('C' if 'passive_solar' in leaders "
                   "else 'B')",
  'solution_note': 'Rank the four visible week-88 kg_per_kwh values.'},
 {'id': 'line06_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the mean kg_per_kwh for the alphabetically first series_id during week_index 33-40 '
              'inclusive, for rows where event_1_stage_label equals after_cold_snap?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('series_id', '')) for r in records if str(r.get('series_id', "
                   "'')).strip()})\n"
                   'if not labels:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    reg = labels[0]\n'
                   '    vals = [\n'
                   "        float(r.get('kg_per_kwh') or 0)\n"
                   '        for r in records\n'
                   "        if str(r.get('series_id')) == reg\n"
                   "        and str(r.get('event_1_stage_label') or '') == 'after_cold_snap'\n"
                   "        and 33 <= int(float(r.get('week_index', 0))) <= 40\n"
                   '    ]\n'
                   '    mean_val = sum(vals) / len(vals) if vals else 0.0\n'
                   '    answer = round(mean_val, 4)',
  'solution_note': 'Eight-point window 33-40; filtered by after_cold_snap; first series_id.'},
 {'id': 'line06_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "How many weeks after entry (week 79) does 'advanced_led' first exceed 900 in harvested_kg? "
              'Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "advanced_records = [r for r in records if r['series_id'] == 'advanced_led' and "
                   "r['harvested_kg'] > 900]\n"
                   'if not advanced_records:\n'
                   '    answer = round(0, 4)\n'
                   'else:\n'
                   "    first_week = min(r['week_index'] for r in advanced_records)\n"
                   '    weeks_after = first_week - 79\n'
                   '    answer = round(weeks_after, 4)',
  'solution_note': 'Trap: The entry week is 79, but the time to reach high output must be computed from '
                   'actual records, not assumed.'},
 {'id': 'line06_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is 'heated_glasshouses' the most energy-efficient regime during the cold snap (weeks 24-32)? "
              '(A) Yes (B) No (C) Efficiency is equal for all (D) Data unavailable. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\nby_regime = {}\nfor r in records:\n    if not 24 <= int(float(r.get('week_index') or 0)) <= 32:\n        continue\n    name = str(r.get('series_id') or '')\n    by_regime.setdefault(name, []).append(float(r.get('kg_per_kwh') or 0))\nmeans = {name: sum(vals) / len(vals) for name, vals in by_regime.items() if vals}\nif 'heated_glasshouses' not in means:\n    answer = 'D'\nelse:\n    best = max(means.values())\n    leaders = [name for name, value in means.items() if abs(value - best) < 1e-12]\n    answer = 'A' if leaders == ['heated_glasshouses'] else ('C' if len(leaders) == len(means) else 'B')",
  'solution_note': 'Trap: The cold snap boosts harvested_kg for heated_glasshouses but at the cost of '
                   'efficiency, making it less efficient than passive_solar even during the event.'},
 {'id': 'line06_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Which regime transitions from apparent underperformer to hidden winner when switching from '
              'harvested_kg to kg_per_kwh? (A) heated_glasshouses (B) passive_solar (C) advanced_led (D) '
              'geothermal_stable. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\noptions = ['heated_glasshouses', 'passive_solar', 'advanced_led', 'geothermal_stable']\nharvest = {name: [] for name in options}\nefficiency = {name: [] for name in options}\nfor r in records:\n    name = str(r.get('series_id') or '')\n    if name not in harvest:\n        continue\n    harvest[name].append(float(r.get('harvested_kg') or 0))\n    if int(float(r.get('week_index') or 0)) > 32:\n        efficiency[name].append(float(r.get('kg_per_kwh') or 0))\nharvest_means = {name: sum(vals) / len(vals) for name, vals in harvest.items() if vals}\nefficiency_means = {name: sum(vals) / len(vals) for name, vals in efficiency.items() if vals}\nif not harvest_means or not efficiency_means:\n    answer = 'D'\nelse:\n    winner = max(efficiency_means, key=efficiency_means.get)\n    answer = {'heated_glasshouses': 'A', 'passive_solar': 'B', 'advanced_led': 'C', 'geothermal_stable': 'D'}.get(winner, 'D')",
  'solution_note': 'Trap: passive_solar appears mid-tier in the default view but is revealed as the '
                   'efficiency leader upon metric switch, embodying the hidden winner pattern.'}]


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
    cfg = data.get("configuration") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": data.get("field_roles") or {},
        "configuration": cfg,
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
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">__ECHARTS_TOOLS_EMBED__</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
    return out


# ---------------------------------------------------------------------------
# ds context / eval / QA bundle
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}

    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "week_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or "series_id")
    y_fields = fr.get("y_axis_fields") or ["harvested_kg", "kg_per_kwh"]
    y_field = y_fields[0] if y_fields else "harvested_kg"
    y2_field = y_fields[1] if len(y_fields) > 1 else "kg_per_kwh"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    secondary_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        band = str(r.get("outside_temp_band", "") or "")
        if band:
            stage_counts[band] = stage_counts.get(band, 0) + 1
        v2 = float(r.get(y2_field) or 0)
        if g:
            secondary_group.setdefault(g, []).append(v2)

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
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r[y_field]) for r in records if str(r.get(group_field)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r[x_field]) for r in records]
    all_ys = [float(r[y_field]) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    secondary_group_mean = {g: sum(v) / len(v) for g, v in secondary_group.items()}

    raw_field_roles: Dict[str, Any] = dict(fr)
    raw_field_roles.setdefault("x_axis_field", x_field)
    raw_field_roles.setdefault("group_by_field", group_field)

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
        "multi_y_stats": {
            y2_field: {
                "group_mean": secondary_group_mean,
            },
        },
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
        f"Line chart: {n} records; metrics harvested_kg / kg_per_kwh; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line06_instance",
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
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        legend_sel = _random_legend_hide(series_names, rng)
        cfg["legend_selected"] = legend_sel
        cfg["visible_series"] = sorted(s for s in series_names if legend_sel.get(s))
        cfg["hidden_series"] = sorted(s for s in series_names if not legend_sel.get(s))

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
        description="line06: inject line06_template -> outputs/dataset",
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
