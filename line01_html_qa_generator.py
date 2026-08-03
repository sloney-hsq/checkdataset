#!/usr/bin/env python3
"""line01: data_json -> line01_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line01_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line01"
THEME_JSON_NAME = "zzz_line_01_theme.json"
PACKAGE_RE = "zzz_line_01_package_re.json"
PACKAGE_LEGACY = "zzz_line_01_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "series_id"
METRIC_OPTIONS: List[str] = ["pass_yield", "rework_rate"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Scatter plot (C) Line chart (D) Pie chart. Answer '
              'with the option letter only.',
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
 {'id': 'line01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) series_id (B) pass_yield (C) day_index (D) rework_rate. '
              'Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'day_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'series_id':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'pass_yield':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'day_index' in the raw_field_roles from the seed data."},
 {'id': 'line01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the pass_yield value for formulation F3 on day 70? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('series_id')) == 'F3' and "
                   "int(r.get('day_index') or 0) == 70), None)\n"
                   "answer = round(float(row.get('pass_yield') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum pass_yield observed across all formulations and days? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(ds['y_global']['max'], 4)",
  'solution_note': 'The global maximum of pass_yield is precomputed in y_global statistics.'},
 {'id': 'line01_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any line-chart records in the stress_test phase? (A) Yes (B) No. Answer with the option letter only.',
 'solution_code': "answer = 'A' if int(ds.get('stage_counts', {}).get('stress_test', 0)) > 0 else 'B'",
 'solution_note': 'Check the named phase rather than calculating a broad proportion.'},
 {'id': 'line01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the mean pass_yield for formulation F5 on days 173, 174, 175, 176, 177, 178, 179, and 180 (8 '
              'days)? (Numeric.)',
  'solution_code': "fr = ds['raw_field_roles']\n"
                   "gf = fr['group_by_field']\n"
                   "xf = fr['x_axis_field']\n"
                   "yf = ds['field_mapping']['y_field']\n"
                   'vals = []\n'
                   "for r in ds['_records']:\n"
                   "    if str(r.get(gf)) != 'F5':\n"
                   '        continue\n'
                   '    d = int(float(r[xf]))\n'
                   '    if d < 173 or d > 180:\n'
                   '        continue\n'
                   '    vals.append(float(r.get(yf) or 0))\n'
                   'answer = round(sum(vals) / len(vals), 4) if vals else 0.0',
  'solution_note': 'Mean pass_yield for F5 on the eight-day window only; matches the explicit point-count budget in '
                   'the stem.'},
 {'id': 'line01_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the pass_yield for formulation F5 on day 180? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('series_id')) == 'F5' and "
                   "int(r.get('day_index') or 0) == 180), None)\n"
                   "answer = round(float(row.get('pass_yield') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line01_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'On day 100, what is the difference in rework_rate between F3 and F5? (F3 rework_rate minus F5 '
              'rework_rate). Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "fr = ds['raw_field_roles']\n"
                   "gf = fr['group_by_field']\n"
                   "xf = fr['x_axis_field']\n"
                   '\n'
                   'def _rr_at(series, day):\n'
                   "    for r in ds['_records']:\n"
                   '        if str(r.get(gf)) == series and int(float(r[xf])) == day:\n'
                   "            return float(r['rework_rate'])\n"
                   '    return 0.0\n'
                   '\n'
                   "answer = round(_rr_at('F3', 100) - _rr_at('F5', 100), 4)",
  'solution_note': 'Read exact rework_rate for F3 and F5 at day_index 100 from records.'},
 {'id': 'line01_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For formulation F5, what is the Pearson correlation between day_index and pass_yield on days 1, 2, 3, '
              '4, and 5 (5 points)? Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "fr = ds['raw_field_roles']\n"
                   "gf = fr['group_by_field']\n"
                   "xf = fr['x_axis_field']\n"
                   "yf = ds['field_mapping']['y_field']\n"
                   'xs, ys = [], []\n'
                   "for r in ds['_records']:\n"
                   "    if str(r.get(gf)) != 'F5':\n"
                   '        continue\n'
                   '    d = int(float(r[xf]))\n'
                   '    if d < 1 or d > 5:\n'
                   '        continue\n'
                   '    xs.append(float(d))\n'
                   '    ys.append(float(r.get(yf) or 0))\n'
                   'n = len(xs)\n'
                   'if n < 2:\n'
                   '    pr = 0.0\n'
                   'else:\n'
                   '    mx, my = sum(xs) / n, sum(ys) / n\n'
                   '    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   '    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))\n'
                   '    dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   '    pr = (num / (dx * dy)) if dx * dy else 0.0\n'
                   'answer = round(pr, 2)',
  'solution_note': 'Pearson r computed only on the five named days (five point pairs / ten tooltip values).'},
 {'id': 'line01_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'For formulation F3 on days 96 through 100 inclusive, what is the maximum displayed rework_rate? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'days = {96, 97, 98, 99, 100}\n'
                   "vals = [float(r.get('rework_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('formulation') or '') == 'F3' and int(r.get('day') or -1) in days]\n"
                   'answer = round(max(vals), 4) if vals else 0.0',
  'solution_note': 'Maximum over five explicitly named, tooltip-visible F3 days; no story metadata is used.'},
 {'id': 'line01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which formulation shows the most stable rework_rate across all 180 days? (A) F3 (B) F5 (C) F1 (D) F8. '
              'Answer with the option letter only.',
  'solution_code': "rework_means = ds['multi_y_stats']['rework_rate']['group_mean']\n"
                   "opts = ['F3', 'F5', 'F1', 'F8']\n"
                   'sub = {k: rework_means[k] for k in opts}\n'
                   'winner = min(sub, key=sub.get)\n'
                   "m = {'F3': 'A', 'F5': 'B', 'F1': 'C', 'F8': 'D'}\n"
                   'answer = m[winner]',
  'solution_note': 'Among the four listed formulations, the lowest mean rework_rate indicates the most stable burden '
                   'profile.'},
 {'id': 'line01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'After day 140, which formulation leads in pass_yield? (A) F3 (B) F5 (C) F1 (D) F8. Answer with the '
              'option letter only.',
  'solution_code': 'from collections import defaultdict\n'
                   "fr = ds['raw_field_roles']\n"
                   "gf = fr['group_by_field']\n"
                   "xf = fr['x_axis_field']\n"
                   "yf = ds['field_mapping']['y_field']\n"
                   'late = defaultdict(list)\n'
                   "for r in ds['_records']:\n"
                   '    if float(r[xf]) >= 141:\n'
                   '        late[str(r[gf])].append(float(r[yf]))\n'
                   'means = {k: sum(v) / len(v) for k, v in late.items()}\n'
                   'winner = max(means, key=means.get)\n'
                   "m = {'F3': 'A', 'F5': 'B', 'F1': 'C', 'F8': 'D'}\n"
                   "answer = m.get(winner, 'B')",
  'solution_note': 'Data constraints enforce that F5 ranks first on pass_yield during days 141-180.'},
 {'id': 'line01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The initial view (days 1-70) suggests F3 is the best performer. Does F3 remain the top performer by '
              'pass_yield through day 180? (A) Yes (B) No (C) Cannot be determined (D) Only if rework is ignored. '
              'Answer with the option letter only.',
  'solution_code': "fr = ds['raw_field_roles']\n"
                   "gf = fr['group_by_field']\n"
                   "xf = fr['x_axis_field']\n"
                   "yf = ds['field_mapping']['y_field']\n"
                   'day180 = {}\n'
                   "for r in ds['_records']:\n"
                   '    if int(float(r[xf])) == 180:\n'
                   '        day180[str(r[gf])] = float(r[yf])\n'
                   "lead = max(day180, key=day180.get) if day180 else ''\n"
                   "answer = 'A' if lead == 'F3' else 'B'",
  'solution_note': 'Trap: overall mean pass_yield can still favor F3 while day-180 snapshot shows F5 ahead; use the '
                   'final day leader.'},
 {'id': 'line01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the formulation with the highest average pass_yield also have the lowest average rework_rate? (A) '
              'Yes (B) No (C) Cannot be determined (D) Only before thermal shock. Answer with the option letter only.',
  'solution_code': "best_yield = ds['group_rank_by_mean_y_desc'][0]  # F3\n"
                   "best_rework = ds['multi_y_stats']['rework_rate']['group_rank_asc'][0]  # F6\n"
                   'if best_yield == best_rework:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: F3 has highest pass_yield but worst rework_rate; F6/F5 have lowest rework_rate — aggregate '
                   'metrics mislead.'},
 {'id': 'line01_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on the default view (days 1-70), one might conclude F3 is robust. Is F3 actually the most robust '
              'formulation when considering rework_rate stability? (A) Yes (B) No (C) Only in early phase (D) '
              'Robustness cannot be assessed. Answer with the option letter only.',
  'solution_code': "f3_rework_mean = ds['multi_y_stats']['rework_rate']['group_mean']['F3']\n"
                   "f5_rework_mean = ds['multi_y_stats']['rework_rate']['group_mean']['F5']\n"
                   'if f3_rework_mean < f5_rework_mean:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: F3 appears strong in yield but has high rework_rate; resilient formulations like F5 are '
                   'truly robust.'},
 {'id': 'line01_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'The aggregate trend of pass_yield appears smooth. Does every formulation follow this smooth trend? (A) '
              'Yes (B) No (C) Only resilient ones (D) Only vulnerable ones. Answer with the option letter only.',
  'solution_code': "by_series = {}\nfor r in ds['_records']:\n    by_series.setdefault(str(r.get('series_id') or ''), []).append((float(r.get('day_index') or 0), float(r.get('pass_yield') or 0)))\nall_smooth = True\nfor values in by_series.values():\n    values.sort(); changes = [abs(values[i][1] - values[i - 1][1]) for i in range(1, len(values))]\n    if changes and max(changes) > sum(changes) / len(changes) * 2:\n        all_smooth = False\nanswer = 'A' if all_smooth else 'B'",
  'solution_note': 'Inspect the visible pass_yield trajectory of each formulation and detect an outsized adjacent change.'},
 {'id': 'line01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Over days 96 through 103 inclusive (8 days), what is the maximum rework_rate for formulation F3 minus '
              'the mean rework_rate for F3 over those same days? Answer as a decimal rounded to 4 places.',
  'solution_code': "vals = [float(r.get('rework_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('series_id')) == 'F3' and 96 <= int(float(r.get('day_index') or 0)) <= 103]\n"
                   'answer = round((max(vals) - sum(vals) / len(vals)), 4) if vals else 0.0',
  'solution_note': 'Both operands use the same eight F3 tooltip values on days 96-103; no values outside this window '
                   'are needed.'},
 {'id': 'line01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many days are in the thermal shock window? Answer as an integer.',
  'solution_code': "days = {int(r.get('day_index') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('event_1_stage_label')) == 'in_thermal_shock'}\n"
                   'answer = len(days)',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Formulations F5, F6, F7, and F8 are resilient to thermal shock. Do all of them maintain rework_rate '
              'below 0.10 throughout the 180 days? (A) Yes (B) No (C) Only F5 (D) Cannot be verified. Answer with the '
              'option letter only.',
  'solution_code': "resilient = ['F5','F6','F7','F8']\n"
                   "rework_means = ds['multi_y_stats']['rework_rate']['group_mean']\n"
                   'all_low = all(rework_means[f] < 0.10 for f in resilient)\n'
                   'if all_low:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: The data constraints enforce that resilient formulations keep rework_rate under 0.10, so the '
                   'claim holds.'},
 {'id': 'line01_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default viewport (days 1-70), F3 leads in pass_yield. After day 140, does F5 surpass F3 in '
              'pass_yield? (A) Yes (B) No (C) They tie (D) F3 regains lead. Answer with the option letter only.',
  'solution_code': "m = ds['group_mean_y_post_day_140']\nanswer = 'A' if m['F5'] > m['F3'] else 'B'",
  'solution_note': 'Trap: Early leader F3 is overtaken by F5 in the final phase, a key reversal hidden in the default '
                   'view.'}]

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
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}

    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "day_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or "series_id")
    y_fields = fr.get("y_axis_fields") or ["pass_yield", "rework_rate"]
    y_field = y_fields[0] if y_fields else "pass_yield"
    condition_field = "phase_label"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    rr_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(condition_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        rr = float(r.get("rework_rate") or 0)
        if g:
            rr_group.setdefault(g, []).append(rr)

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
    rank_asc = sorted(group_mean, key=lambda group: group_mean[group])
    rank_desc = sorted(group_mean, key=lambda group: group_mean[group], reverse=True)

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

    rr_group_mean = {g: sum(v) / len(v) for g, v in rr_group.items()}
    rr_group_max = {g: max(v) if v else 0.0 for g, v in rr_group.items()}
    rr_all = [float(r.get("rework_rate") or 0) for r in records]
    rr_rank_asc = sorted(rr_group_mean, key=lambda group: rr_group_mean[group])

    post140_group_vals: Dict[str, List[float]] = {}
    for r in records:
        try:
            xi = float(r.get(x_field) or 0)
        except (TypeError, ValueError):
            xi = 0.0
        if xi > 140:
            g = str(r.get(group_field, ""))
            if g:
                post140_group_vals.setdefault(g, []).append(float(r.get(y_field) or 0))
    group_mean_y_post_day_140 = {g: sum(v) / len(v) for g, v in post140_group_vals.items()}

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
            "rework_rate": {
                "group_mean": rr_group_mean,
                "group_rank_asc": rr_rank_asc,
                "max": max(rr_all) if rr_all else 0.0,
                "group_max": rr_group_max,
            },
        },
        "group_mean_y_post_day_140": group_mean_y_post_day_140,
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
        f"Line chart: {n} records; metrics pass_yield / rework_rate; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line01_instance",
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
    """Hide 1~5 series randomly. Legend keys = all series names; count unchanged."""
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
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}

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
        description="line01: inject line01_template -> outputs/dataset",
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
