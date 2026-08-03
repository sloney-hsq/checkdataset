#!/usr/bin/env python3
"""line09: data_json -> line09_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line09_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line09"
THEME_JSON_NAME = "zzz_line_09_theme.json"
PACKAGE_RE = "zzz_line_09_package_re.json"
PACKAGE_LEGACY = "zzz_line_09_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "plumbing_age_band"
METRIC_OPTIONS: List[str] = ["liters_per_unit", "leak_ticket_rate"]
BAND_OPTIONS: List[str] = []
EXTRA_CONTROLS: Dict[str, List[str]] = {}
POST_RECAL_MONTH = 64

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line09_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Scatter plot  (D) Area chart. '
              'Answer with the option letter only.',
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
 {'id': 'line09_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) plumbing_age_band  (B) liters_per_unit  (C) month_index  (D) '
              'leak_ticket_rate. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'month_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'plumbing_age_band':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'liters_per_unit':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'month_index' in the raw_field_roles from the seed data."},
 {'id': 'line09_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the liters_per_unit value for vintage_2020s at month 160? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('plumbing_age_band')) == "
                   "'vintage_2020s' and int(r.get('month_index') or 0) == 160), None)\n"
                   "answer = round(float(row.get('liters_per_unit') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line09_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum liters_per_unit value across all records? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "answer = round(ds['y_global']['min'], 4)",
  'solution_note': "The global minimum of the y-axis field 'liters_per_unit' is stored in ds['y_global']['min']."},
 {'id': 'line09_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any line-chart records in the post_recalibration phase? (A) Yes (B) No. Answer with the option '
             'letter only.',
 'solution_code': "answer = 'A' if int(ds.get('stage_counts', {}).get('post_recalibration', 0)) > 0 else 'B'",
 'solution_note': 'Check the named phase rather than calculating a broad proportion.'},
 {'id': 'line09_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the rank of vintage_1960s by mean liters_per_unit (1 = highest consumption)? Answer as an '
              'integer.',
  'solution_code': "ranks = ds['group_rank_by_mean_y_desc']\nrank = ranks.index('vintage_1960s') + 1\nanswer = rank",
  'solution_note': 'The group_rank_by_mean_y_desc list orders cohorts from highest to lowest mean consumption; '
                   'vintage_1960s is first.'},
 {'id': 'line09_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the liters_per_unit value for vintage_1960s at month 120? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('plumbing_age_band') == 'vintage_1960s' and r.get('month_index') == 120:\n"
                   "        answer = round(float(r['liters_per_unit']), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Retrieve the specific record for vintage_1960s at month 120 and extract its liters_per_unit '
                   'value.'},
 {'id': 'line09_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For the alphabetically first visible cohort label, what is the Pearson correlation between month_index '
              'and liters_per_unit on months 1 through 5? Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "records = ds.get('_records', [])\n"
                   "gf = str((ds.get('raw_field_roles') or {}).get('group_by_field') or 'cohort')\n"
                   "labels = sorted({str(r.get(gf) or '') for r in records if str(r.get(gf) or '')})\n"
                   "target = labels[0] if labels else ''\n"
                   "pairs = sorted([(float(r.get('month_index') or 0), float(r.get('liters_per_unit') or 0)) for r in "
                   "records if str(r.get(gf)) == target and 1 <= int(r.get('month_index') or 0) <= 5])\n"
                   'xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]\n'
                   'n = len(xs); mx, my = (sum(xs) / n, sum(ys) / n) if n else (0.0, 0.0)\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'dx = math.sqrt(sum((x - mx) ** 2 for x in xs)); dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   'answer = round(num / (dx * dy), 2) if n >= 2 and dx * dy else 0.0',
  'solution_note': 'Pearson r from exactly five tooltip-visible month/value pairs for the alphabetically first legend '
                   'label.'},
 {'id': 'line09_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'At month 160, what is the absolute difference in liters_per_unit between vintage_1960s and '
              'vintage_2020s? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _value(cohort):\n'
                   "    row = next((r for r in rows if str(r.get('plumbing_age_band')) == cohort and "
                   "int(r.get('month_index') or 0) == 160), None)\n"
                   "    return float(row.get('liters_per_unit') or 0) if row else None\n"
                   "old, new = _value('vintage_1960s'), _value('vintage_2020s')\n"
                   'answer = round(abs(old - new), 4) if old is not None and new is not None else 0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line09_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the leak_ticket_rate for vintage_1960s at month 120? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('plumbing_age_band')) == "
                   "'vintage_1960s' and int(r.get('month_index') or 0) == 120), None)\n"
                   "answer = round(float(row.get('leak_ticket_rate') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line09_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'After month 64, which cohort shows a positive slope in liters_per_unit? (A) vintage_2020s  (B) '
              'vintage_1990s  (C) vintage_1960s  (D) vintage_2010s. Answer with the option letter only.',
  'solution_code': "opts = {'A': 'vintage_2020s', 'B': 'vintage_1990s', 'C': 'vintage_1960s', 'D': 'vintage_2010s'}\n"
                   "answer = 'D'\n"
                   'for letter, cohort in opts.items():\n'
                   "    if ds['subgroup_slope_direction_post64'].get(cohort) == 'positive':\n"
                   '        answer = letter\n'
                   '        break',
  'solution_note': 'Post-recalibration window uses subgroup_slope_direction_post64; vintage_1960s shows a positive '
                   'liters_per_unit slope after month 64.'},
 {'id': 'line09_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For vintage_2020s, is the trend in liters_per_unit negative after month 64? (A) Yes  (B) No  (C) Cannot '
              'be determined  (D) Depends on conditions. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction_post64']['vintage_2020s']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'A'\n"
                   "elif direction == 'positive':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'After month 64, vintage_2020s shows a negative correlation between month_index and '
                   'liters_per_unit.'},
 {'id': 'line09_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The title states that early conservation gains are uniform. Does this hold true for reduction rates by '
              'month 60? (A) Yes  (B) No  (C) Cannot be determined  (D) Only for newer cohorts. Answer with the option '
              'letter only.',
  'solution_code': "records = ds.get('_records', [])\nby_cohort = {}\nfor r in records:\n    month = int(float(r.get('month_index') or 0))\n    if month in (1, 60):\n        by_cohort.setdefault(str(r.get('plumbing_age_band') or ''), {})[month] = float(r.get('liters_per_unit') or 0)\ncomparisons = [points[60] < points[1] for points in by_cohort.values() if 1 in points and 60 in points]\nanswer = 'A' if comparisons and all(comparisons) else ('B' if comparisons else 'C')",
  'solution_note': 'Trap: The aggregate illusion suggests uniformity, and validation confirms vintage_1960s ranks in '
                   'bottom 3 but still shows significant reduction, supporting the surface claim in early window.'},
 {'id': 'line09_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'The overall chart shows declining consumption. Does vintage_1960s continue to decline after month 64? '
              '(A) Yes  (B) No  (C) Cannot be determined  (D) Only temporarily. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction_post64']['vintage_1960s']\n"
                   "if direction == 'positive':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: The aggregate trend declines, but after month 64 vintage_1960s shows a positive slope in '
                   'liters_per_unit — consumption rises post-recalibration.'},
 {'id': 'line09_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Does the aggregate trend mask deterioration in older cohorts after month 64? (A) Yes  (B) No  (C) '
              'Cannot be determined  (D) Only before month 64. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\nby_cohort = {}\nfor r in records:\n    month = int(float(r.get('month_index') or 0))\n    if month in (64, 100):\n        by_cohort.setdefault(str(r.get('plumbing_age_band') or ''), {})[month] = float(r.get('liters_per_unit') or 0)\nolder_rises = [points[100] > points[64] for name, points in by_cohort.items() if name in {'vintage_1960s', 'vintage_1970s', 'vintage_1980s'} and 64 in points and 100 in points]\nanswer = 'A' if any(older_rises) else ('B' if older_rises else 'C')",
  'solution_note': 'Trap: The aggregate remains favorable due to newer cohorts, hiding the regime break affecting the '
                   'oldest cohorts.'},
 {'id': 'line09_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Is the recalibration event at month 64 beneficial for all cohorts? (A) Yes  (B) No  (C) Cannot be '
              'determined  (D) Only for leak metrics. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\nby_cohort = {}\nfor r in records:\n    month = int(float(r.get('month_index') or 0))\n    if month in (64, 100):\n        by_cohort.setdefault(str(r.get('plumbing_age_band') or ''), {})[month] = float(r.get('liters_per_unit') or 0)\ncomparisons = [points[100] < points[64] for points in by_cohort.values() if 64 in points and 100 in points]\nanswer = 'A' if comparisons and all(comparisons) else ('B' if comparisons else 'C')",
  'solution_note': 'Trap: The event appears neutral in aggregate, but it triggers regime shift and deterioration '
                   'specifically in pre-1980 cohorts.'},
 {'id': 'line09_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'At month 160, how many cohorts have liters_per_unit below 70? Answer as an integer.',
  'solution_code': "gf = ds['raw_field_roles']['group_by_field']\n"
                   "y_field = (ds['raw_field_roles'].get('y_axis_fields') or ['liters_per_unit'])[0]\n"
                   "recs = ds['_records']\n"
                   'cohorts = sorted({str(r.get(gf)) for r in recs if r.get(gf)})\n'
                   'count = 0\n'
                   'for cohort in cohorts:\n'
                   '    val = None\n'
                   '    for r in recs:\n'
                   "        if str(r.get(gf)) == cohort and int(r.get('month_index') or 0) == 160:\n"
                   '            val = float(r.get(y_field) or 0)\n'
                   '            break\n'
                   '    if val is not None and val < 70.0:\n'
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Count cohorts whose liters_per_unit at month_index 160 is strictly below 70.'},
 {'id': 'line09_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the leak_ticket_rate for vintage_1960s at month 120? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('plumbing_age_band')) == "
                   "'vintage_1960s' and int(r.get('month_index') or 0) == 120), None)\n"
                   "answer = round(float(row.get('leak_ticket_rate') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line09_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Do all cohorts show improved water conservation by month 160 compared to month 1? (A) Yes  (B) No  (C) '
              'Cannot be determined  (D) Only for leak metrics. Answer with the option letter only.',
  'solution_code': "gf = ds['raw_field_roles']['group_by_field']\n"
                   "y_field = (ds['raw_field_roles'].get('y_axis_fields') or ['liters_per_unit'])[0]\n"
                   "recs = ds['_records']\n"
                   'cohorts = sorted({str(r.get(gf)) for r in recs if r.get(gf)})\n'
                   'all_improved = True\n'
                   'for cohort in cohorts:\n'
                   '    m1 = m160 = None\n'
                   '    for r in recs:\n'
                   '        if str(r.get(gf)) != cohort:\n'
                   '            continue\n'
                   "        mi = int(r.get('month_index') or 0)\n"
                   '        if mi == 1:\n'
                   '            m1 = float(r.get(y_field) or 0)\n'
                   '        elif mi == 160:\n'
                   '            m160 = float(r.get(y_field) or 0)\n'
                   '    if m1 is None or m160 is None or m160 >= m1:\n'
                   '        all_improved = False\n'
                   '        break\n'
                   "answer = 'A' if all_improved else 'B'",
  'solution_note': 'Trap: vintage_1960s consumption increases from month 1 to 160, so not all cohorts improve — '
                   'contradicting the uniform gain narrative.'},
 {'id': 'line09_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'By month 160, has vintage_1960s crossed above vintage_2010s in liters_per_unit? (A) Yes  (B) No  (C) '
              'Cannot be determined  (D) They are equal. Answer with the option letter only.',
  'solution_code': "gf = ds['raw_field_roles']['group_by_field']\n"
                   "y_field = (ds['raw_field_roles'].get('y_axis_fields') or ['liters_per_unit'])[0]\n"
                   "recs = ds['_records']\n"
                   '\n'
                   'def _lit(cohort, month):\n'
                   '    for r in recs:\n'
                   "        if str(r.get(gf)) == cohort and int(r.get('month_index') or 0) == month:\n"
                   '            return float(r.get(y_field) or 0)\n'
                   '    return None\n'
                   '\n'
                   "v1960 = _lit('vintage_1960s', 160)\n"
                   "v2010 = _lit('vintage_2010s', 160)\n"
                   "answer = 'A' if (v1960 is not None and v2010 is not None and v1960 > v2010) else 'B'",
  'solution_note': 'Trap: Early on vintage_2010s can be higher than vintage_1960s, but by month 160 the oldest cohort '
                   'exceeds the 2010s cohort in liters_per_unit.'}]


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
    fr = data.get("field_roles") or {}
    cfg = (data.get("payload") or {}).get("configuration") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records, **({"configuration": cfg} if cfg else {})},
        "field_roles": fr,
        "layout": layout,
        "story_metadata": data.get("story_metadata"),
        "configuration": cfg if cfg else data.get("configuration"),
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

    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "month_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or GROUP_FIELD)
    y_fields = fr.get("y_axis_fields") or ["liters_per_unit", "leak_ticket_rate"]
    y_field = y_fields[0] if y_fields else "liters_per_unit"
    y2 = y_fields[1] if len(y_fields) > 1 else "leak_ticket_rate"
    condition_field = "phase_label"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    y2_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(condition_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        y2v = float(r.get(y2) or 0)
        if g:
            y2_group.setdefault(g, []).append(y2v)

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

    def _slope_direction(subrec: List[Dict[str, Any]]) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for g in group_vals:
            xs = [float(r[x_field]) for r in subrec if str(r.get(group_field)) == g]
            ys = [float(r[y_field]) for r in subrec if str(r.get(group_field)) == g]
            pr = _pearson_r(xs, ys)
            if pr > 0.3:
                out[g] = "positive"
            elif pr < -0.3:
                out[g] = "negative"
            else:
                out[g] = "flat"
        return out

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = sorted(group_mean, key=group_mean.get, reverse=True)

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    post64_records = [r for r in records if int(r.get(x_field) or 0) > POST_RECAL_MONTH]
    subgroup_slope_direction_post64 = _slope_direction(post64_records)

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

    y2_group_mean = {g: sum(v) / len(v) for g, v in y2_group.items()}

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
        "subgroup_slope_direction_post64": subgroup_slope_direction_post64,
        "aggregate_xy_r": aggregate_xy_r,
        "multi_y_stats": {
            y2: {"group_mean": y2_group_mean},
            y_field: {"group_mean": group_mean},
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
        f"Line chart: {n} rows; plumbing_age_band cohorts; liters_per_unit / leak_ticket_rate; "
        f"dataZoom slider+inside on x; brush lineX maps to x-axis category indices via dataZoom; "
        f"metric toolbar in_context_click; no node drag. "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line09_instance",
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

    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if BAND_OPTIONS:
        active["band"] = rng.choice(BAND_OPTIONS)
    for attr, options in EXTRA_CONTROLS.items():
        active[attr] = rng.choice(options)
    if active:
        cfg["active_controls"] = active
    if active.get("metric") is not None:
        cfg["metric_field"] = active["metric"]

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
        description="line09: inject line09_template -> outputs/dataset",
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
    return 0 if ok == total else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
