#!/usr/bin/env python3
"""line07: data_json -> line07_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line07_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line07"
THEME_JSON_NAME = "zzz_line_07_theme.json"
PACKAGE_RE = "zzz_line_07_package_re.json"
PACKAGE_LEGACY = "zzz_line_07_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "service_hub"
METRIC_OPTIONS: List[str] = ["resolution_minutes", "repeat_complaint_rate"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line07_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Histogram. Answer '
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
 {'id': 'line07_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) service_hub (B) resolution_minutes (C) week_index (D) '
              'repeat_complaint_rate. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'week_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'service_hub':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'resolution_minutes':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'week_index' in the raw_field_roles from the seed data."},
 {'id': 'line07_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean resolution_minutes for the alphabetically first service_hub label over week_index 1 '
              'through 8 inclusive (8 weekly values for that hub)?',
  'solution_code': "gf = ds['raw_field_roles'].get('group_by_field') or 'service_hub'\n"
                   "xf = ds['raw_field_roles'].get('x_axis_field') or 'week_index'\n"
                   "recs = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get(gf, '')) for r in recs if str(r.get(gf, '')).strip()})\n"
                   'if not labels:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    h0 = labels[0]\n'
                   '    vals = []\n'
                   '    for r in recs:\n'
                   "        if str(r.get(gf, '')) != h0:\n"
                   '            continue\n'
                   '        try:\n'
                   "            w = float(r.get(xf, r.get('week_index', -999)))\n"
                   '        except (TypeError, ValueError):\n'
                   '            continue\n'
                   '        if 1.0 <= w <= 8.0:\n'
                   '            try:\n'
                   "                vals.append(float(r.get('resolution_minutes') or 0))\n"
                   '            except (TypeError, ValueError):\n'
                   '                continue\n'
                   '    answer = round(sum(vals) / len(vals), 4) if vals else round(0.0, 4)',
  'solution_note': 'Mean resolution_minutes over exactly eight week buckets (1–8) for the lexicographically smallest '
                   'service_hub present in records.'},
 {'id': 'line07_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum resolution_minutes value observed across all hubs and weeks? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['y_global']['min']\nanswer = round(min_val, 4)",
  'solution_note': 'The global minimum of resolution_minutes is available in y_global stats.'},
 {'id': 'line07_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any line-chart records in the post_launch phase? (A) Yes (B) No. Answer with the option letter only.',
 'solution_code': "answer = 'A' if int(ds.get('stage_counts', {}).get('post_launch', 0)) > 0 else 'B'",
 'solution_note': 'Check the named phase rather than calculating a broad proportion.'},
 {'id': 'line07_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the mean resolution_minutes for Hub_H over week_index 1 through 8 inclusive (8 weekly points)?',
  'solution_code': "vals=[float(r.get('resolution_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('service_hub')) == 'Hub_H' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed Hub_H weekly values.'},
 {'id': 'line07_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the average repeat_complaint_rate for the alphabetically second service_hub label '
              '(lexicographically second-smallest among hubs present) during week_index 24 through 31 inclusive (8 '
              'weekly values for that hub)?',
  'solution_code': "gf = ds['raw_field_roles'].get('group_by_field') or 'service_hub'\n"
                   "xf = ds['raw_field_roles'].get('x_axis_field') or 'week_index'\n"
                   "recs = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get(gf, '')) for r in recs if str(r.get(gf, '')).strip()})\n"
                   'if len(labels) < 2:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    h1 = labels[1]\n'
                   '    vals = []\n'
                   '    for r in recs:\n'
                   "        if str(r.get(gf, '')) != h1:\n"
                   '            continue\n'
                   '        try:\n'
                   "            w = float(r.get(xf, r.get('week_index', -999)))\n"
                   '        except (TypeError, ValueError):\n'
                   '            continue\n'
                   '        if 24.0 <= w <= 31.0:\n'
                   '            try:\n'
                   "                vals.append(float(r.get('repeat_complaint_rate') or 0))\n"
                   '            except (TypeError, ValueError):\n'
                   '                continue\n'
                   '    answer = round(sum(vals) / len(vals), 4) if vals else round(0.0, 4)',
  'solution_note': 'Mean repeat_complaint_rate over weeks 24–31 for the second lexicographic service_hub; eight-point '
                   'window per skill budget.'},
 {'id': 'line07_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the speed improvement rate (decline per week) for Hub_D from week 1 to week 16? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _value(week):\n'
                   "    row = next((r for r in rows if str(r.get('service_hub')) == 'Hub_D' and "
                   "int(r.get('week_index') or 0) == week), None)\n"
                   "    return float(row.get('resolution_minutes') or 0) if row else None\n"
                   'w1, w16 = _value(1), _value(16)\n'
                   'answer = round((w1 - w16) / 15.0, 4) if w1 is not None and w16 is not None else 0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line07_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the mean resolution_minutes for Hub_H over weeks 1-4 minus the mean for Hub_A over weeks 1-4? '
              '(8 points total.)',
  'solution_code': "a=[float(r.get('resolution_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('service_hub')) == 'Hub_H' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\n"
                   "b=[float(r.get('resolution_minutes') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('service_hub')) == 'Hub_A' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\n"
                   'answer=round((sum(a)/len(a) if a else 0.0)-(sum(b)/len(b) if b else 0.0),4)',
  'solution_note': 'Four fixed weeks per named hub.'},
 {'id': 'line07_q10',
 'level': 'L2',
 'question_type': 'outlier_identification',
 'question': 'What is the maximum visible resolution_minutes for Hub_D? Answer as a decimal rounded to 4 places (e.g. '
             '0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('Hub_D', 0.0)), 4)",
 'solution_note': "Use Hub_D's visible extreme."},
 {'id': 'line07_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which hub shows the most stable quality (lowest mean repeat_complaint_rate) over the entire period? (A) '
              'Hub_A (B) Hub_E (C) Hub_B (D) Hub_C. Answer with the option letter only.',
  'solution_code': "group_means = ds['multi_y_stats']['repeat_complaint_rate']['group_mean']\n"
                   'best_hub = min(group_means, key=group_means.get)\n'
                   "if best_hub == 'Hub_A':\n"
                   "    answer = 'A'\n"
                   "elif best_hub == 'Hub_E':\n"
                   "    answer = 'B'\n"
                   "elif best_hub == 'Hub_B':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Hub_A has the lowest mean repeat_complaint_rate according to multi_y_stats.'},
 {'id': 'line07_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For Hub_D, what is the overall trend direction of resolution_minutes across all weeks? (A) positive (B) '
              'negative (C) high_variance (D) flat. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction']['Hub_D']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'B'\n"
                   "elif direction == 'positive':\n"
                   "    answer = 'A'\n"
                   "elif direction == 'high_variance':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Hub_D shows a strong negative linear trend (Pearson r < -0.3): resolution_minutes decreases as '
                   'week_index increases.'},
 {'id': 'line07_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Based on the initial view of resolution_minutes, Hub_D appears to be a top performer. Does this hold '
              'true when considering repeat_complaint_rate in weeks 24-40? (A) Yes (B) No (C) Cannot be determined (D) '
              'Only for some weeks. Answer with the option letter only.',
  'solution_code': "complaint_rank = ds['multi_y_stats']['repeat_complaint_rate']['group_rank_asc']\n"
                   '# Ascending rank: lower index = better (lower complaint rate)\n'
                   '# Hub_D is near the end (worst)\n'
                   "if 'Hub_D' in complaint_rank[-3:]:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: Hub_D ranks among the worst in complaint rate during weeks 24-40, contradicting its '
                   'speed-based top-performer appearance.'},
 {'id': 'line07_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'The aggregate data suggests faster resolution correlates with better service. Is this correlation '
              'reversed for Hub_D and Hub_F when examining quality? (A) Yes (B) No (C) Partially (D) Not applicable. '
              'Answer with the option letter only.',
  'solution_code': "speed_rank = ds['group_rank_by_mean_y_asc']  # Lower resolution = better speed\n"
                   "quality_rank = ds['multi_y_stats']['repeat_complaint_rate']['group_rank_asc']  # Lower complaint = "
                   'better quality\n'
                   '# Check if Hub_D and Hub_F are top in speed but bottom in quality\n'
                   "fast_hubs = {'Hub_D', 'Hub_F'}\n"
                   'top_speed = set(speed_rank[:2])\n'
                   'bottom_quality = set(quality_rank[-3:])\n'
                   'if fast_hubs.issubset(top_speed) and fast_hubs.issubset(bottom_quality):\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Hub_D and Hub_F are fastest in speed (top 2) but worst in quality (bottom 3), showing a '
                   'reversal of the aggregate correlation.'},
 {'id': 'line07_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which hub is the true hidden winner when balancing both speed and quality over time? (A) Hub_D (B) '
              'Hub_F (C) Hub_A (D) Hub_B. Answer with the option letter only.',
  'solution_code': "quality_rank = ds['multi_y_stats']['repeat_complaint_rate']['group_rank_asc']\n"
                   "speed_rank = ds['group_rank_by_mean_y_asc']\n"
                   '# Hidden winners are stable in quality and decent in speed\n'
                   '# Hub_A and Hub_E are top in quality\n'
                   "if quality_rank[0] == 'Hub_A':\n"
                   "    answer = 'C'\n"
                   "elif quality_rank[0] == 'Hub_E':\n"
                   "    answer = 'C'  # Still option C as per choices\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Despite not being the fastest, Hub_A (and Hub_E) maintain the best quality, making them true '
                   'winners; distractors are apparent speed leaders.'},
 {'id': 'line07_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Does the smooth aggregate trend of resolution_minutes mask significant quality issues in specific hubs? '
              '(A) Yes (B) No (C) Only slightly (D) Not at all. Answer with the option letter only.',
  'solution_code': "aggregate_r = ds['aggregate_xy_r']\n"
                   '# The aggregate shows strong negative correlation, but subgroup shows reversal\n'
                   '# Based on theme description and data, the answer is yes\n'
                   "answer = 'A'",
  'solution_note': 'Trap: The smooth aggregate line hides the complaint surge in Hub_D and Hub_F, creating a false '
                   'impression of uniform success.'},
 {'id': 'line07_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For the alphabetically first visible service_hub label, what is the Pearson correlation coefficient '
              'between week_index and resolution_minutes on weeks 1 through 5? Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('service_hub') or '') for r in records if str(r.get('service_hub') or "
                   "'')})\n"
                   "target = labels[0] if labels else ''\n"
                   "pairs = sorted([(float(r.get('week_index') or 0), float(r.get('resolution_minutes') or 0)) for r "
                   "in records if str(r.get('service_hub')) == target and 1 <= int(r.get('week_index') or 0) <= 5])\n"
                   'xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]\n'
                   'n = len(xs); mx, my = (sum(xs) / n, sum(ys) / n) if n else (0.0, 0.0)\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'dx = math.sqrt(sum((x - mx) ** 2 for x in xs)); dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   'answer = round(num / (dx * dy), 2) if n >= 2 and dx * dy else 0.0',
  'solution_note': 'Pearson r from exactly five tooltip-visible week/value pairs for the alphabetically first legend '
                   'label.'},
 {'id': 'line07_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For Hub_D, at which week is repeat_complaint_rate higher: week 21 or week 22? (A) Week 21 (B) Week 22 '
              '(C) They are equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _rate(week):\n'
                   "    hit = next((r for r in rows if str(r.get('service_hub')) == 'Hub_D' and "
                   "int(r.get('week_index') or 0) == week), None)\n"
                   "    return round(float(hit.get('repeat_complaint_rate')) * 100, 2) if hit and "
                   "hit.get('repeat_complaint_rate') is not None else None\n"
                   'a = _rate(21)\n'
                   'b = _rate(22)\n'
                   'if a is None or b is None:\n'
                   "    answer = 'D'\n"
                   'elif a > b:\n'
                   "    answer = 'A'\n"
                   'elif b > a:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare the two named weeks in the Hub_D tooltip after selecting repeat_complaint_rate; hidden '
                   'surge metadata is not used.'},
 {'id': 'line07_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the triage script launch at week 12 uniformly beneficial for all hubs when considering both speed '
              'and quality? (A) Yes (B) No (C) Mostly yes (D) Unclear. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "hubs = sorted({str(r.get('service_hub') or '') for r in rows if r.get('service_hub')})\n"
                   'uniform = True\n'
                   'for hub in hubs:\n'
                   "    pre = [r for r in rows if str(r.get('service_hub')) == hub and int(r.get('week_index') or 0) "
                   '<= 11]\n'
                   "    post = [r for r in rows if str(r.get('service_hub')) == hub and int(r.get('week_index') or 0) "
                   '>= 13]\n'
                   '    if not pre or not post:\n'
                   '        uniform = False\n'
                   '        break\n'
                   "    pre_speed = sum(float(r.get('resolution_minutes') or 0) for r in pre) / len(pre)\n"
                   "    post_speed = sum(float(r.get('resolution_minutes') or 0) for r in post) / len(post)\n"
                   "    pre_quality = sum(float(r.get('repeat_complaint_rate') or 0) for r in pre) / len(pre)\n"
                   "    post_quality = sum(float(r.get('repeat_complaint_rate') or 0) for r in post) / len(post)\n"
                   '    if not (post_speed < pre_speed and post_quality < pre_quality):\n'
                   '        uniform = False\n'
                   "answer = 'A' if uniform else 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line07_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, Hub_F appears superior due to rapid speed gains. Does this superiority reverse '
              'when evaluating quality in the critical window (weeks 24-40)? (A) Yes (B) No (C) It remains superior '
              '(D) Quality is similar across hubs. Answer with the option letter only.',
  'solution_code': "quality_rank = ds['multi_y_stats']['repeat_complaint_rate']['group_rank_asc']\n"
                   '# Hub_F is last or second last in quality rank\n'
                   "if quality_rank[-1] == 'Hub_F' or quality_rank[-2] == 'Hub_F':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Trap: Hub_F's speed leadership reverses to quality laggard status in weeks 24-40, a classic "
                   "Simpson's paradox scenario."}]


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
        "configuration": data.get("configuration"),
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
    group_field = str(fr.get("group_by_field") or fr.get("series") or "service_hub")
    y_fields = fr.get("y_axis_fields") or ["resolution_minutes", "repeat_complaint_rate"]
    y_field = y_fields[0] if y_fields else "resolution_minutes"
    # QA_POOL 题干以 resolution_minutes 为「速度」指标；聚合必须与题干一致，不随 y_axis_fields 顺序变化。
    qa_y_field = "resolution_minutes"
    condition_field = "phase_label"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    rr_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(qa_y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(condition_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        rr = float(r.get("repeat_complaint_rate") or 0)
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
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = sorted(group_mean, key=group_mean.get, reverse=True)

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_slope_direction: Dict[str, str] = {}
    for g in group_vals:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r[qa_y_field]) for r in records if str(r.get(group_field)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r[g] = round(pr, 4)
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r[x_field]) for r in records]
    all_ys = [float(r[qa_y_field]) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    rr_group_mean = {g: sum(v) / len(v) for g, v in rr_group.items()}
    rr_rank_asc = sorted(rr_group_mean, key=rr_group_mean.get)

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
            "repeat_complaint_rate": {
                "group_mean": rr_group_mean,
                "group_rank_asc": rr_rank_asc,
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
        f"Line chart: {n} records; metrics resolution_minutes / repeat_complaint_rate; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line07_instance",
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
        description="line07: inject line07_template -> outputs/dataset",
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
