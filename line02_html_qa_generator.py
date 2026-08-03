#!/usr/bin/env python3
"""line02: data_json -> line02_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line02_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line02"
THEME_JSON_NAME = "zzz_line_02_theme.json"
PACKAGE_RE = "zzz_line_02_package_re.json"
PACKAGE_LEGACY = "zzz_line_02_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "clinic_region"
METRIC_OPTIONS: List[str] = ["missed_visit_rate"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line02_q01',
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
 {'id': 'line02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'At the displayed x-axis position 1, how many named region series have a tooltip value? Answer as an '
              'integer.',
  'solution_code': "answer = sum(1 for r in ds.get('_records', []) if int(r.get('week_index') or 0) == 1 and "
                   "r.get('missed_visit_rate') is not None)",
  'solution_note': 'The axis tooltip at position 1 lists every visible series with a value.'},
 {'id': 'line02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean missed_visit_rate for Metro_North over week_index 1 through 8 inclusive (8 weekly '
              'points)?',
  'solution_code': "vals=[float(r.get('missed_visit_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('clinic_region')) == 'Metro_North' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed Metro_North weekly tooltip values.'},
 {'id': 'line02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum missed_visit_rate observed in the Rural_East region? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "max_rate = ds['group_max_y']['Rural_East']\nanswer = round(max_rate, 4)",
  'solution_note': 'The group_max_y dictionary contains the maximum value per region, including Rural_East.'},
 {'id': 'line02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For Metro_North over week_index 1 through 10, what proportion of the total missed_visit_rate across '
              'these ten weeks comes from weeks 1 through 5? Answer as a decimal rounded to 2 places.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('clinic_region')) == 'Metro_North' and 1 <= "
                   "int(r.get('week_index') or 0) <= 10]\n"
                   "total = sum(float(r.get('missed_visit_rate') or 0) for r in rows)\n"
                   "numerator = sum(float(r.get('missed_visit_rate') or 0) for r in rows if int(r.get('week_index') or "
                   '0) <= 5)\n'
                   'answer = round(numerator / total, 2) if total else 0.0',
  'solution_note': 'Ten explicitly labeled x-axis positions for the Metro_North series; the axis tooltip shows each '
                   'weekly rate.'},
 {'id': 'line02_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the rank of Metro_North when regions are ordered by ascending mean missed_visit_rate (1 = '
              'lowest mean rate)? Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_asc']\n"
                   "rank = rank_list.index('Metro_North') + 1\n"
                   'answer = rank',
  'solution_note': 'The group_rank_by_mean_y_asc list gives the order from lowest to highest mean rate.'},
 {'id': 'line02_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the median missed_visit_rate for Rural_East during week_index 1 through 10? Answer rounded to 2 '
              'decimal places.',
  'solution_code': "values = sorted(float(r.get('missed_visit_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('clinic_region')) == 'Rural_East' and 1 <= int(r.get('week_index') or 0) <= 10)\n"
                   'n = len(values)\n'
                   'answer = round((values[n // 2 - 1] + values[n // 2]) / 2, 2) if n >= 2 and n % 2 == 0 else '
                   '(round(values[n // 2], 2) if n else 0.0)',
  'solution_note': 'The median uses exactly ten named Rural_East week positions, all shown in the axis tooltip.'},
 {'id': 'line02_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the Pearson correlation coefficient between week_index and missed_visit_rate for Metro_North '
              'using week_index 1 through 10 only? Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "pairs = sorted((float(r.get('week_index') or 0), float(r.get('missed_visit_rate') or 0)) for r in "
                   "ds.get('_records', []) if str(r.get('clinic_region')) == 'Metro_North' and 1 <= "
                   "int(r.get('week_index') or 0) <= 10)\n"
                   'xs = [p[0] for p in pairs]\n'
                   'ys = [p[1] for p in pairs]\n'
                   'n = len(xs)\n'
                   'if n < 2:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    mx, my = sum(xs) / n, sum(ys) / n\n'
                   '    numerator = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   '    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))\n'
                   '    dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   '    answer = round(numerator / (dx * dy), 2) if dx and dy else 0.0',
  'solution_note': 'Pearson r is computed from the ten visible Metro_North weekly points at x-axis positions 1-10.'},
 {'id': 'line02_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the mean missed_visit_rate for Metro_North over weeks 1-4 minus the mean for Rural_West over '
              'weeks 1-4? (8 points total.)',
  'solution_code': "a=[float(r.get('missed_visit_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('clinic_region')) == 'Metro_North' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\n"
                   "b=[float(r.get('missed_visit_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('clinic_region')) == 'Rural_West' and 1 <= int(float(r.get('week_index') or 0)) <= 4]\n"
                   'answer=round((sum(a)/len(a) if a else 0.0)-(sum(b)/len(b) if b else 0.0),4)',
  'solution_note': 'Four fixed weeks per named region, eight raw points total.'},
 {'id': 'line02_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many regions have a standard deviation of missed_visit_rate greater than 2.0? Answer as an integer.',
  'solution_code': 'count = 0\n'
                   "for region, std_val in ds['group_std_y'].items():\n"
                   '    if std_val > 2.0:\n'
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Count regions where group_std_y exceeds 2.0; only Rural_East qualifies.'},
 {'id': 'line02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which region shows the steepest negative slope in its trend line? (A) Metro_North (B) Rural_East (C) '
              'Hybrid_Mixed (D) Rural_West. Answer with the option letter only.',
  'solution_code': "slopes = ds['subgroup_pearson_r']\n"
                   '# Most negative correlation implies steepest negative slope\n'
                   'steepest = min(slopes, key=slopes.get)\n'
                   "if steepest == 'Hybrid_Mixed':\n"
                   "    answer = 'C'\n"
                   "elif steepest == 'Rural_East':\n"
                   "    answer = 'B'\n"
                   "elif steepest == 'Rural_West':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'The most negative Pearson correlation corresponds to the steepest declining trend; Hybrid_Mixed '
                   'has -0.6071.'},
 {'id': 'line02_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Does the Rural_East region exhibit a negative overall trend in missed_visit_rate across all weeks? (A) '
              'Yes (B) No (C) Cannot be determined (D) Only in early weeks. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction']['Rural_East']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "The subgroup_slope_direction for Rural_East is 'negative', indicating an overall decline despite "
                   'early deterioration.'},
 {'id': 'line02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For Rural_East, is the displayed missed_visit_rate at x-axis position 10 higher than at position 1? (A) '
              'Yes (B) No (C) Equal. Answer with the option letter only.',
  'solution_code': "values = {int(r.get('week_index') or 0): float(r.get('missed_visit_rate') or 0) for r in "
                   "ds.get('_records', []) if str(r.get('clinic_region')) == 'Rural_East' and int(r.get('week_index') "
                   'or 0) in {1, 10}}\n'
                   "answer = 'A' if values.get(10, 0) > values.get(1, 0) else ('B' if values.get(10, 0) < "
                   "values.get(1, 0) else 'C')",
  'solution_note': 'A direct two-point comparison replaces the unavailable region_type filter.'},
 {'id': 'line02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'At week 156, which region has the lowest missed_visit_rate? (A) Metro_North (B) Rural_East (C) '
              'Rural_West (D) Hybrid_Mixed. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(r.get('week_index') or 0) == 156]\n"
                   "rates = {str(r.get('clinic_region')): float(r.get('missed_visit_rate') or 0) for r in rows}\n"
                   "leader = sorted(rates, key=lambda k: (rates[k], k))[0] if rates else ''\n"
                   "answer = {'Metro_North': 'A', 'Rural_East': 'B', 'Rural_West': 'C', 'Hybrid_Mixed': "
                   "'D'}.get(leader, 'D')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Between x-axis positions 66 and 67, which series has the largest decrease in displayed '
              'missed_visit_rate among Metro_North, Rural_East, Rural_West, and Hybrid_Mixed? (A) Metro_North (B) '
              'Rural_East (C) Rural_West (D) Hybrid_Mixed. Answer with the option letter only.',
  'solution_code': "labels = ['Metro_North', 'Rural_East', 'Rural_West', 'Hybrid_Mixed']\n"
                   "letter = dict(zip(labels, 'ABCD'))\n"
                   "values = {(str(r.get('clinic_region')), int(r.get('week_index') or 0)): "
                   "float(r.get('missed_visit_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('clinic_region')) in labels and int(r.get('week_index') or 0) in {66, 67}}\n"
                   'drops = {name: values.get((name, 66), 0) - values.get((name, 67), 0) for name in labels}\n'
                   'answer = letter[max(drops, key=drops.get)]',
  'solution_note': 'Four named series at two displayed x positions use eight tooltip values; no event or region-type '
                   'field is required.'},
 {'id': 'line02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'During weeks 21-45, which region consistently ranked among the worst (highest missed_visit_rate)? (A) '
              'Metro_North (B) Rural_East (C) Hybrid_Mixed (D) Metro_South. Answer with the option letter only.',
  'solution_code': "rows = ds['_records']\nweeks = sorted({int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) for r in rows if 21 <= int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) <= 45})\ncounts = {}\nfor week in weeks:\n    vals = [(str(r.get('region') or r.get('series_id') or ''), float(r.get('missed_visit_rate') or 0)) for r in rows if int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) == week]\n    for region, _ in sorted(vals, key=lambda x: -x[1])[:2]: counts[region] = counts.get(region, 0) + 1\nregion = max(counts, key=counts.get) if counts else ''\nanswer = {'Metro_North': 'A', 'Rural_East': 'B', 'Hybrid_Mixed': 'C', 'Metro_South': 'D'}.get(region, 'B')",
  'solution_note': 'Rank visible missed_visit_rate values within each week 21–45 and identify the region most often in the worst two.'},
 {'id': 'line02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In what week did Rural_East actually peak in missed_visit_rate? Answer as an integer.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('clinic_region')) == 'Rural_East']\n"
                   'if rows:\n'
                   "    peak = max(float(r.get('missed_visit_rate') or 0) for r in rows)\n"
                   "    answer = min(int(r.get('week_index') or 0) for r in rows if "
                   "abs(float(r.get('missed_visit_rate') or 0) - peak) < 1e-12)\n"
                   'else:\n'
                   '    answer = 0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the missed_visit_rate for Rural_East at its peak? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "vals = [float(r.get('missed_visit_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('clinic_region')) == 'Rural_East']\n"
                   'answer = round(max(vals), 4) if vals else 0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'By week 156, do all regions converge within 3 percentage points of each other in missed_visit_rate? (A) '
              'Yes (B) No (C) Only metro regions converge (D) Convergence is not required. Answer with the option '
              'letter only.',
  'solution_code': "vals = [float(r.get('missed_visit_rate') or 0) for r in ds['_records'] if int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) == 156]\nanswer = 'A' if vals and max(vals) - min(vals) <= 0.03 else 'B'",
  'solution_note': 'At week 156, calculate the visible max-minus-min missed_visit_rate spread across regions.'},
 {'id': 'line02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'At x-axis position 156, which has the lowest displayed missed_visit_rate among Metro_North, Rural_East, '
              'Rural_West, and Hybrid_Mixed? (A) Metro_North (B) Rural_East (C) Rural_West (D) Hybrid_Mixed. Answer '
              'with the option letter only.',
  'solution_code': "labels = ['Metro_North', 'Rural_East', 'Rural_West', 'Hybrid_Mixed']\n"
                   "letter = dict(zip(labels, 'ABCD'))\n"
                   "values = {str(r.get('clinic_region')): float(r.get('missed_visit_rate') or 0) for r in "
                   "ds.get('_records', []) if str(r.get('clinic_region')) in labels and int(r.get('week_index') or 0) "
                   '== 156}\n'
                   "answer = letter[min(values, key=values.get)] if values else 'D'",
  'solution_note': 'One visible x-axis tooltip provides the four named series values; staffing metadata is not used.'}]

# Keep these repaired QA entries identical to the standalone source file.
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

    x_field = str(fr.get("x_axis_field") or "week_index")
    group_field = str(fr.get("group_by_field") or "clinic_region")
    y_fields = fr.get("y_axis_fields") or ["missed_visit_rate"]
    y_field = y_fields[0] if y_fields else "missed_visit_rate"
    stage_dim = "staffing_model"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        st = str(r.get(stage_dim, "") or "")
        if st:
            stage_counts[st] = stage_counts.get(st, 0) + 1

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
        n_g = len(xs)
        if n_g < 2:
            slope = 0.0
        else:
            mx_g = sum(xs) / n_g
            my_g = sum(ys) / n_g
            num_s = sum((xs[i] - mx_g) * (ys[i] - my_g) for i in range(n_g))
            den_s = sum((xs[i] - mx_g) ** 2 for i in range(n_g))
            slope = num_s / den_s if den_s else 0.0
        eps = 1e-12
        if slope > eps:
            subgroup_slope_direction[g] = "positive"
        elif slope < -eps:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r[x_field]) for r in records]
    all_ys = [float(r[y_field]) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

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
        f"Line chart (line02): {n} records; metric missed_visit_rate (metric toolbar); "
        f"dataZoom slider+inside; brush lineX via x_axis_range; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line02_instance",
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

    # Line theme has x-axis dataZoom (slider + inside)
    vis_pct = rng.randint(15, 100)
    x_start = rng.randint(0, 100 - vis_pct)
    x_end = x_start + vis_pct
    cfg["data_zoom"] = {"start": x_start, "end": x_end, "visible_percent": vis_pct}

    if METRIC_OPTIONS:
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
        description="line02: inject line02_template -> outputs/dataset",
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
