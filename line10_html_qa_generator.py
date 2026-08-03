#!/usr/bin/env python3
"""line10: data_json -> line10_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line10_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line10"
THEME_JSON_NAME = "zzz_line_10_theme.json"
PACKAGE_RE = "zzz_line_10_package_re.json"
PACKAGE_LEGACY = "zzz_line_10_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "series_id"
METRIC_OPTIONS: List[str] = ["fulfillment_accuracy", "substitution_rate"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line10_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Pie chart. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'line' in the package specification."},
 {'id': 'line10_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) series_id (B) fulfillment_accuracy (C) week_index (D) '
              'substitution_rate. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'week_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'series_id':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'fulfillment_accuracy':\n"
                   "    answer = 'B'\n"
                   "elif x_field == 'substitution_rate':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The x-axis field is specified as 'week_index' in the raw_field_roles from the seed data."},
 {'id': 'line10_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the fulfillment accuracy of series_7_premium_curated in week 156? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('series_id')) == "
                   "'series_7_premium_curated' and int(r.get('week_index') or 0) == 156), None)\n"
                   "answer = round(float(row.get('fulfillment_accuracy') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line10_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum fulfillment accuracy observed for series_7_premium_curated across all weeks? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y']['series_7_premium_curated']\nanswer = round(min_val, 4)",
  'solution_note': 'The group_min_y statistic provides the minimum fulfillment accuracy for each series.'},
 {'id': 'line10_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Where does the high-complexity profile segment (focus series) fall on mean fulfillment accuracy versus '
              'other series? (A) Highest mean (B) Lowest mean (C) Strictly between the lowest and highest series means '
              '(D) Ties for highest or lowest with at least one other series',
  'solution_code': "fs = ds.get('focus_series_id')\n"
                   "gm = ds.get('group_mean_y') or {}\n"
                   'if not fs or not gm or fs not in gm:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    seg = float(gm[fs])\n'
                   '    vals = [float(v) for v in gm.values()]\n'
                   '    mx = max(vals)\n'
                   '    mn = min(vals)\n'
                   '    eps = 1e-12\n'
                   '    at_max = [k for k, v in gm.items() if abs(float(v) - mx) < eps]\n'
                   '    at_min = [k for k, v in gm.items() if abs(float(v) - mn) < eps]\n'
                   '    if abs(seg - mx) < eps and abs(seg - mn) < eps:\n'
                   "        answer = 'D'\n"
                   '    elif abs(seg - mx) < eps and len(at_max) > 1:\n'
                   "        answer = 'D'\n"
                   '    elif abs(seg - mn) < eps and len(at_min) > 1:\n'
                   "        answer = 'D'\n"
                   '    elif abs(seg - mx) < eps:\n'
                   "        answer = 'A'\n"
                   '    elif abs(seg - mn) < eps:\n'
                   "        answer = 'B'\n"
                   '    else:\n'
                   "        answer = 'C'",
  'solution_note': 'Compares focus_series_id mean to min/max of group_mean_y; ties or unknown focus → D.'},
 {'id': 'line10_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the mean fulfillment_accuracy for series_7_premium_curated over week_index 1 through 8 '
              'inclusive (8 weekly points)?',
  'solution_code': "vals=[float(r.get('fulfillment_accuracy') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('series_id')) == 'series_7_premium_curated' and 1 <= int(float(r.get('week_index') or "
                   '0)) <= 8]\n'
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed weekly values for the named series.'},
 {'id': 'line10_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In week 23, what is the absolute difference in fulfillment accuracy between series_1_general_fiction '
              'and series_7_premium_curated? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   's1_val = None\n'
                   's7_val = None\n'
                   'for r in records:\n'
                   "    if r['week_index'] == 23:\n"
                   "        if r['series_id'] == 'series_1_general_fiction':\n"
                   "            s1_val = r['fulfillment_accuracy']\n"
                   "        elif r['series_id'] == 'series_7_premium_curated':\n"
                   "            s7_val = r['fulfillment_accuracy']\n"
                   'if s1_val is not None and s7_val is not None:\n'
                   '    answer = round(abs(s1_val - s7_val), 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'This requires filtering records for week 23 and extracting values for the two specific series.'},
 {'id': 'line10_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the average fulfillment accuracy of series_7_premium_curated during the failure window weeks '
              '23-24? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'values = []\n'
                   'for r in records:\n'
                   "    if r['series_id'] == 'series_7_premium_curated' and r['week_index'] in [23, 24]:\n"
                   "        values.append(r['fulfillment_accuracy'])\n"
                   'if values:\n'
                   '    answer = round(sum(values) / len(values), 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Filter records for series_7 in weeks 23-24 and compute the mean accuracy.'},
 {'id': 'line10_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For the alphabetically first visible series_id, using weeks 21 through 25 inclusive (5 weekly points), '
              'what is the Pearson correlation between week_index and fulfillment_accuracy? Answer rounded to 2 '
              'decimal places.',
  'solution_code': 'import math\n'
                   "labels = sorted({str(r.get('series_id') or '') for r in ds.get('_records', []) if "
                   "str(r.get('series_id') or '')})\n"
                   "fs = labels[0] if labels else ''\n"
                   'rows = []\n'
                   'if fs:\n'
                   "    for r in ds.get('_records', []):\n"
                   "        if str(r.get('series_id')) != str(fs):\n"
                   '            continue\n'
                   "        wk = r.get('week_index')\n"
                   '        if wk is None or not (21 <= int(wk) <= 25):\n'
                   '            continue\n'
                   "        fa = r.get('fulfillment_accuracy')\n"
                   '        if fa is not None:\n'
                   '            rows.append((float(wk), float(fa)))\n'
                   'xs = [p[0] for p in rows]\n'
                   'ys = [p[1] for p in rows]\n'
                   'n = len(xs)\n'
                   'if n < 2:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    mx, my = sum(xs) / n, sum(ys) / n\n'
                   '    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   '    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))\n'
                   '    dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   '    answer = round(num / (dx * dy), 2) if dx * dy else round(0.0, 2)',
  'solution_note': 'Pearson r from exactly five tooltip-visible week/value pairs for the alphabetically first legend '
                   'label.'},
 {'id': 'line10_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many weeks does series_7_premium_curated have fulfillment accuracy below 0.85? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'count = 0\n'
                   'for r in records:\n'
                   "    if r['series_id'] == 'series_7_premium_curated' and r['fulfillment_accuracy'] < 0.85:\n"
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Count records for series_7 where fulfillment accuracy is under 0.85.'},
 {'id': 'line10_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which statement best describes the volatility of series_7_premium_curated compared to other series? (A) '
              'It has the lowest standard deviation in fulfillment accuracy. (B) Its standard deviation is similar to '
              'the average of other series. (C) It has the highest standard deviation in fulfillment accuracy. (D) '
              'Volatility cannot be determined from the data. Answer with the option letter only.',
  'solution_code': "s7_std = ds['group_std_y']['series_7_premium_curated']\n"
                   "max_std = max(ds['group_std_y'].values())\n"
                   'if s7_std == max_std:\n'
                   "    answer = 'C'\n"
                   "elif s7_std == min(ds['group_std_y'].values()):\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'The group_std_y shows series_7 has the highest standard deviation (0.0425 vs ~0.007 for others).'},
 {'id': 'line10_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which series has the highest mean substitution rate? (A) series_1_general_fiction (B) series_4_romance '
              '(C) series_7_premium_curated (D) series_3_mystery_thriller. Answer with the option letter only.',
  'solution_code': "sub_means = ds['multi_y_stats']['substitution_rate']['group_mean']\n"
                   'best = max(sub_means, key=sub_means.get)\n'
                   "if best == 'series_7_premium_curated':\n"
                   "    answer = 'C'\n"
                   "elif best == 'series_1_general_fiction':\n"
                   "    answer = 'A'\n"
                   "elif best == 'series_4_romance':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The substitution rate group means show series_7 has the highest value (0.1673).'},
 {'id': 'line10_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The aggregate view suggests all segments maintain fulfillment accuracy above 92%. Is this true for '
              'series_7_premium_curated in week 23? (A) Yes (B) No (C) Cannot be determined (D) Only during '
              'promotions. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   's7_w23 = None\n'
                   'for r in records:\n'
                   "    if r['week_index'] == 23 and r['series_id'] == 'series_7_premium_curated':\n"
                   "        s7_w23 = r['fulfillment_accuracy']\n"
                   '        break\n'
                   'if s7_w23 is not None and s7_w23 > 0.92:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: The aggregate view hides that series_7 drops below 92% (to ~0.81) in week 23.'},
 {'id': 'line10_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does series_7_premium_curated rank last in fulfillment accuracy during pre_promotion weeks (1-20)? (A) '
              'Yes (B) No (C) Only in some weeks (D) Ranks first. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'last_count = 0\n'
                   'total_weeks = 0\n'
                   'for week in range(1, 21):\n'
                   "    week_records = [r for r in records if r['week_index'] == week]\n"
                   '    if not week_records:\n'
                   '        continue\n'
                   "    accuracies = {r['series_id']: r['fulfillment_accuracy'] for r in week_records}\n"
                   '    sorted_series = sorted(accuracies, key=accuracies.get)\n'
                   "    if sorted_series[0] == 'series_7_premium_curated':\n"
                   '        last_count += 1\n'
                   '    total_weeks += 1\n'
                   'if last_count == total_weeks:\n'
                   "    answer = 'A'\n"
                   'elif last_count == 0:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: In weeks 1-20, series_7 is in the bottom 2 but not always last; it ranks 6th or 7th.'},
 {'id': 'line10_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': "Why does the aggregate fulfillment accuracy appear stable despite series_7_premium_curated's failures? "
              '(A) Series_7 has higher volume than others. (B) Other series compensate with higher accuracy. (C) '
              'Failures are too brief to affect the average. (D) The chart uses a logarithmic scale. Answer with the '
              'option letter only.',
  'solution_code': "records = ds.get('_records', [])\nby_week = {}\nfor r in records:\n    week = int(float(r.get('week_index') or 0))\n    by_week.setdefault(week, []).append((str(r.get('series_id') or ''), float(r.get('fulfillment_accuracy') or 0)))\naggregate = []\nother_means = []\ns7_means = []\nfor rows in by_week.values():\n    if not rows:\n        continue\n    aggregate.append(sum(value for _, value in rows) / len(rows))\n    others = [value for name, value in rows if name != 'series_7_premium_curated']\n    s7 = [value for name, value in rows if name == 'series_7_premium_curated']\n    if others and s7:\n        other_means.append(sum(others) / len(others))\n        s7_means.append(s7[0])\ncompensate = aggregate and other_means and s7_means and sum(other_means) / len(other_means) > sum(s7_means) / len(s7_means)\nanswer = 'B' if compensate else 'C'",
  'solution_note': 'Trap: The stability is due to other series maintaining high accuracy (>94%) and having equal '
                   "record counts, so their stability outweighs series_7's drops."},
 {'id': 'line10_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'When do fulfillment accuracy drops occur for series_7_premium_curated relative to promotion pulses? (A) '
              'During the promotion pulse weeks. (B) 1-2 weeks after the promotion ends. (C) 2-3 weeks after promotion '
              'onset. (D) Before promotions start. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\ns7 = [r for r in records if str(r.get('series_id') or '') == 'series_7_premium_curated']\npromo_weeks = {int(float(r.get('week_index') or 0)) for r in s7 if bool(r.get('promotion_pulse'))}\nstarts = {week for week in promo_weeks if week - 1 not in promo_weeks}\ndrops = [int(float(r.get('week_index') or 0)) for r in s7 if bool(r.get('promotion_pulse')) and float(r.get('fulfillment_accuracy') or 0) <= 0.82]\noffsets = [week - max((start for start in starts if start <= week), default=-999) for week in drops]\nif drops and all(offset in (2, 3) for offset in offsets):\n    answer = 'C'\nelif drops and all(offset >= 0 for offset in offsets):\n    answer = 'A'\nelse:\n    answer = 'D'",
  'solution_note': 'Trap: The failure is lagged—drops happen in weeks 23-24 after the pulse starts in week 21, not '
                   'during the pulse itself.'},
 {'id': 'line10_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the fulfillment accuracy of series_7_premium_curated in the first failure week (week 23)? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r['week_index'] == 23 and r['series_id'] == 'series_7_premium_curated':\n"
                   "        answer = round(r['fulfillment_accuracy'], 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'This requires identifying the exact value in week 23, which is part of the hidden failure '
                   'pattern.'},
 {'id': 'line10_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the substitution rate for series_7_premium_curated in week 24? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r['week_index'] == 24 and r['series_id'] == 'series_7_premium_curated':\n"
                   "        answer = round(r['substitution_rate'], 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'This reveals the operational burden during failure weeks, which is high (~0.18-0.22).'},
 {'id': 'line10_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the fulfillment accuracy of non-series_7 segments always at least 0.94? (A) Yes (B) No (C) Only '
              'during promotions (D) Only after week 100. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'valid = True\n'
                   'for r in records:\n'
                   "    if r['series_id'] != 'series_7_premium_curated' and r['fulfillment_accuracy'] < 0.94:\n"
                   '        valid = False\n'
                   '        break\n'
                   "answer = 'A' if valid else 'B'",
  'solution_note': 'Trap: The data enforces non-series_7 accuracy >=0.94, so the claim holds despite the aggregate '
                   'illusion.'},
 {'id': 'line10_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "After week 100, does series_7_premium_curated's baseline fulfillment accuracy exceed 0.90? (A) Yes (B) "
              'No (C) Only during promotions (D) It recovers fully. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('series_id')) == 'series_7_premium_curated' "
                   "and int(r.get('week_index') or 0) > 100 and str(r.get('promotion_stage_label') or '').replace(' ', "
                   "'_') == 'baseline']\n"
                   "answer = 'A' if rows and any(float(r.get('fulfillment_accuracy') or 0) > 0.90 for r in rows) else "
                   "'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'}]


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
    sid = str(data.get("seed_id") or "")
    return f"Line ({THEME_SLUG}) {sid}".strip()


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
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}

    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "week_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or "series_id")
    y_fields = fr.get("y_axis_fields") or ["fulfillment_accuracy", "substitution_rate"]
    y_field = y_fields[0] if y_fields else "fulfillment_accuracy"
    condition_field = "profile_complexity"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    sub_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        tier = str(r.get(condition_field, ""))
        if tier:
            stage_counts[tier] = stage_counts.get(tier, 0) + 1
        sub = float(r.get("substitution_rate") or 0)
        if g:
            sub_group.setdefault(g, []).append(sub)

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

    sub_group_mean = {g: sum(v) / len(v) for g, v in sub_group.items()}

    focus_series_id: Optional[str] = None
    for ev in data.get("applied_events") or []:
        if isinstance(ev, dict) and ev.get("target"):
            focus_series_id = str(ev["target"])
            break
    if not focus_series_id:
        for r in records:
            if str(r.get(condition_field, "")) == "high":
                focus_series_id = str(r.get(group_field, ""))
                break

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
        "focus_series_id": focus_series_id,
        "multi_y_stats": {
            "substitution_rate": {
                "group_mean": sub_group_mean,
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
        f"Line chart: {n} records; metrics fulfillment_accuracy / substitution_rate; "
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
        description="line10: inject line10_template -> outputs/dataset",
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
