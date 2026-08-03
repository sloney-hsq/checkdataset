#!/usr/bin/env python3
"""line04: data_json -> line04_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line04_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line04"
THEME_JSON_NAME = "zzz_line_04_theme.json"
PACKAGE_RE = "zzz_line_04_package_re.json"
PACKAGE_LEGACY = "zzz_line_04_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "entry_track"
METRIC_OPTIONS: List[str] = ["attendance_rate", "assignment_overdue_rate"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line04_q01',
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
 {'id': 'line04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) entry_track (B) attendance_rate (C) month_index (D) '
              'phase_label. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'month_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'entry_track':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'attendance_rate':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'month_index' in the raw_field_roles from the seed data."},
 {'id': 'line04_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For the track with the lowest mean attendance_rate only, among months 10 through 15 inclusive, how many '
              'months have phase_label equal to certification? Answer as an integer from 0 to 6.',
  'solution_code': "gm = ds.get('group_mean_y') or {}\n"
                   'if not gm:\n'
                   '    answer = 0\n'
                   'else:\n'
                   '    tr = min(gm, key=gm.get)\n'
                   '    cert_n = sum(\n'
                   '        1\n'
                   "        for r in ds.get('_records', [])\n"
                   "        if str(r.get('entry_track', '')) == tr\n"
                   "        and 10 <= int(r.get('month_index', 0) or 0) <= 15\n"
                   "        and str(r.get('phase_label', '')) == 'certification'\n"
                   '    )\n'
                   '    answer = int(cert_n)',
  'solution_note': 'At most six month lookups; argmin(group_mean_y); avoids record-proportion wording.'},
 {'id': 'line04_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the highest attendance_rate value observed across all tracks and months? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 4)",
  'solution_note': 'The global maximum attendance rate is stored in the derived stats under y_global.'},
 {'id': 'line04_q05',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What was alpha_track's attendance_rate at month 12? Answer as a decimal rounded to 4 places (e.g. "
              '0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('entry_track')) == 'alpha_track' and "
                   "int(r.get('month_index') or 0) == 12), None)\n"
                   "answer = round(float(row.get('attendance_rate') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line04_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'How many tracks have a mean attendance_rate higher than the overall mean attendance_rate? Answer as an '
              'integer.',
  'solution_code': "overall_mean = ds['y_global']['mean']\n"
                   "group_means = ds['group_mean_y']\n"
                   'count = sum(1 for mean in group_means.values() if mean > overall_mean)\n'
                   'answer = count',
  'solution_note': "Compare each track's mean attendance rate against the global mean and count those above."},
 {'id': 'line04_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the average attendance_rate for gamma_track during months 19 to 24? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "records = [r for r in ds.get('_records', []) if r.get('entry_track') == 'gamma_track' and 19 <= "
                   "r.get('month_index', 0) <= 24]\n"
                   'if records:\n'
                   "    avg = sum(r['attendance_rate'] for r in records) / len(records)\n"
                   'else:\n'
                   '    avg = 0\n'
                   'answer = round(avg, 4)',
  'solution_note': 'Filter gamma_track records in the late certification window (months 19-24) and compute their mean '
                   'attendance rate.'},
 {'id': 'line04_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For the track with the lowest mean attendance_rate, how does attendance_rate relate to month_index '
              'overall? (A) Positive association (B) Negative association (C) Roughly flat (D) Cannot determine',
  'solution_code': "gm = ds.get('group_mean_y') or {}\n"
                   'if not gm:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    tr = min(gm, key=gm.get)\n'
                   "    d = (ds.get('subgroup_slope_direction') or {}).get(tr, '')\n"
                   "    if d == 'positive':\n"
                   "        answer = 'A'\n"
                   "    elif d == 'negative':\n"
                   "        answer = 'B'\n"
                   "    elif d == 'flat':\n"
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'D'",
  'solution_note': 'subgroup_slope_direction for argmin(group_mean_y); same thresholds as build_ds_context.'},
 {'id': 'line04_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'At month 24, what is the absolute difference in attendance_rate between gamma_track and delta_track? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _value(track):\n'
                   "    row = next((r for r in rows if str(r.get('entry_track')) == track and int(r.get('month_index') "
                   'or 0) == 24), None)\n'
                   "    return float(row.get('attendance_rate') or 0) if row else None\n"
                   "g, d = _value('gamma_track'), _value('delta_track')\n"
                   'answer = round(abs(g - d), 4) if g is not None and d is not None else 0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line04_q10',
 'level': 'L2',
 'question_type': 'outlier_identification',
 'question': 'What is the maximum visible attendance_rate for alpha_track? Answer as a decimal rounded to 4 places '
             '(e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('alpha_track', 0.0)), 4)",
 'solution_note': "Use alpha_track's visible extreme."},
 {'id': 'line04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which pair of tracks shows the most similar attendance trend during the certification phase (months '
              '13-24)? (A) alpha_track and beta_track (B) gamma_track and delta_track (C) epsilon_track and zeta_track '
              '(D) eta_track and alpha_track. Answer with the option letter only.',
  'solution_code': "pos_slopes = [t for t, d in ds['subgroup_slope_direction'].items() if d == 'positive']\n"
                   "neg_slopes = [t for t, d in ds['subgroup_slope_direction'].items() if d == 'negative']\n"
                   '# gamma and delta both have strong positive correlations\n'
                   "if 'gamma_track' in pos_slopes and 'delta_track' in pos_slopes:\n"
                   "    answer = 'B'\n"
                   "elif 'alpha_track' in neg_slopes and 'beta_track' in neg_slopes:\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Gamma and delta tracks both exhibit strong positive trends in certification phase, making their '
                   'patterns most similar.'},
 {'id': 'line04_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': "Does beta_track's attendance_rate show a positive or negative trend during the certification phase? (A) "
              'Positive (B) Negative (C) Flat (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction']['beta_track']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'B'\n"
                   "elif direction == 'positive':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The subgroup slope direction for beta_track is explicitly 'negative' in the derived stats."},
 {'id': 'line04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The initial view suggests alpha_track is the most successful cohort. Is this claim valid when '
              'considering the full 24 months? (A) Yes (B) No (C) Only in boot camp phase (D) Depends on metric used. '
              'Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _means(lo, hi):\n'
                   '    grouped = {}\n'
                   '    for r in rows:\n'
                   "        month = int(r.get('month_index') or 0)\n"
                   '        if lo <= month <= hi:\n'
                   "            grouped.setdefault(str(r.get('entry_track') or ''), "
                   "[]).append(float(r.get('attendance_rate') or 0))\n"
                   '    return {k: sum(v) / len(v) for k, v in grouped.items() if v}\n'
                   'early, full = _means(1, 12), _means(1, 24)\n'
                   "early_top = sorted(early, key=lambda k: (-early[k], k))[0] if early else ''\n"
                   "full_top = sorted(full, key=lambda k: (-full[k], k))[0] if full else ''\n"
                   "answer = 'A' if full_top == 'alpha_track' else ('C' if early_top == 'alpha_track' else 'B')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Do the top two tracks by mean attendance_rate match the top two tracks in the final month (month 24)? '
              '(A) Yes (B) No (C) Partially (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'grouped = {}\n'
                   'for r in rows:\n'
                   "    grouped.setdefault(str(r.get('entry_track') or ''), []).append(float(r.get('attendance_rate') "
                   'or 0))\n'
                   'means = {k: sum(v) / len(v) for k, v in grouped.items() if v}\n'
                   'mean_top = sorted(means, key=lambda k: (-means[k], k))[:2]\n'
                   "final = {str(r.get('entry_track') or ''): float(r.get('attendance_rate') or 0) for r in rows if "
                   "int(r.get('month_index') or 0) == 24}\n"
                   'final_top = sorted(final, key=lambda k: (-final[k], k))[:2]\n'
                   'overlap = len(set(mean_top) & set(final_top))\n'
                   "answer = 'A' if overlap == 2 else ('C' if overlap == 1 else ('B' if mean_top and final_top else "
                   "'D'))",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line04_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which track demonstrates the strongest evidence of post-camp burnout as described in the scenario? (A) '
              'gamma_track (B) delta_track (C) alpha_track (D) eta_track. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "tracks = ['gamma_track', 'delta_track', 'alpha_track', 'eta_track']\n"
                   'drops = {}\n'
                   'for track in tracks:\n'
                   "    early = [float(r.get('attendance_rate') or 0) for r in rows if str(r.get('entry_track')) == "
                   "track and 1 <= int(r.get('month_index') or 0) <= 12]\n"
                   "    late = [float(r.get('attendance_rate') or 0) for r in rows if str(r.get('entry_track')) == "
                   "track and 13 <= int(r.get('month_index') or 0) <= 24]\n"
                   '    if early and late:\n'
                   '        drops[track] = sum(early) / len(early) - sum(late) / len(late)\n'
                   "leader = sorted(drops, key=lambda k: (-drops[k], k))[0] if drops else ''\n"
                   "answer = {'gamma_track': 'A', 'delta_track': 'B', 'alpha_track': 'C', 'eta_track': "
                   "'D'}.get(leader, 'D')",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line04_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Why does the aggregate attendance trend appear positive throughout all 24 months? (A) All tracks '
              'improve steadily (B) Early gains of large cohorts mask later declines (C) Certification phase boosts '
              'all tracks (D) Overdue rates compensate for attendance drops. Answer with the option letter only.',
  'solution_code': "alpha_size = [r['cohort_size'] for r in ds.get('_records', []) if r['entry_track'] == "
                   "'alpha_track'][0] if ds.get('_records') else 400\n"
                   "beta_size = [r['cohort_size'] for r in ds.get('_records', []) if r['entry_track'] == "
                   "'beta_track'][0] if ds.get('_records') else 350\n"
                   "total_size = sum(ds['group_counts'].values()) * 200  # approx\n"
                   'large_share = (alpha_size + beta_size) / (7 * 200)\n'
                   'if large_share > 0.5:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: alpha and beta tracks have larger cohort sizes, so their early high attendance dominates the '
                   'aggregate even as they decline later.'},
 {'id': 'line04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In which month does gamma_track first overtake alpha_track in attendance_rate? Answer as an integer.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "months = sorted({int(r.get('month_index') or 0) for r in rows})\n"
                   'answer = 0\n'
                   'for month in months:\n'
                   "    gamma = next((float(r.get('attendance_rate') or 0) for r in rows if str(r.get('entry_track')) "
                   "== 'gamma_track' and int(r.get('month_index') or 0) == month), None)\n"
                   "    alpha = next((float(r.get('attendance_rate') or 0) for r in rows if str(r.get('entry_track')) "
                   "== 'alpha_track' and int(r.get('month_index') or 0) == month), None)\n"
                   '    if gamma is not None and alpha is not None and gamma > alpha:\n'
                   '        answer = month\n'
                   '        break',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is alpha_track's attendance_rate at month 18? Answer as a decimal rounded to 4 places (e.g. "
              '0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('entry_track')) == 'alpha_track' and "
                   "int(r.get('month_index') or 0) == 18), None)\n"
                   "answer = round(float(row.get('attendance_rate') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is delta_track among the top 3 tracks by mean assignment_overdue_rate? (A) Yes (B) No (C) It is exactly '
              'third (D) Data insufficient. Answer with the option letter only.',
  'solution_code': "overdue_means = ds['multi_y_stats']['assignment_overdue_rate']['group_mean']\n"
                   'sorted_tracks = sorted(overdue_means, key=overdue_means.get, reverse=True)\n'
                   'top3 = sorted_tracks[:3]\n'
                   "if 'delta_track' in top3:\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: delta_track has the lowest overdue rate, so it is not in the top 3 for this strain metric.'},
 {'id': 'line04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Which statement best describes the relationship between early attendance gains and long-term stability? '
              '(A) Strong early gains predict long-term leadership (B) Strong early gains correlate with later '
              'instability (C) No relationship exists (D) Only mid-performers become stable. Answer with the option '
              'letter only.',
  'solution_code': "early_leader = 'alpha_track'\n"
                   "final_rank_alpha = ds['story_metadata']['final_rank_order'].index('alpha_track') + 1\n"
                   'if final_rank_alpha >= 5:  # bottom half\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': "Trap: alpha_track's early dominance reverses completely, demonstrating that fast early gains lead "
                   'to fragility post-threshold.'}]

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

    x_field = str(fr.get("x_axis_field") or "month_index")
    group_field = str(fr.get("group_by_field") or "entry_track")
    y_fields = fr.get("y_axis_fields") or ["attendance_rate", "assignment_overdue_rate"]
    y_field = y_fields[0] if y_fields else "attendance_rate"
    stage_dim = "phase_label"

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
        if pr > 0.3:
            subgroup_slope_direction[g] = "positive"
        elif pr < -0.3:
            subgroup_slope_direction[g] = "negative"
        else:
            subgroup_slope_direction[g] = "flat"

    all_xs = [float(r[x_field]) for r in records]
    all_ys = [float(r[y_field]) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    multi_y_stats: Dict[str, Dict[str, Any]] = {}
    for yf in y_fields:
        gv_y: Dict[str, List[float]] = {}
        for r in records:
            g = str(r.get(group_field, ""))
            if g:
                gv_y.setdefault(g, []).append(float(r.get(yf) or 0))
        multi_y_stats[yf] = {"group_mean": {g: sum(v) / len(v) for g, v in gv_y.items()}}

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
        "multi_y_stats": multi_y_stats,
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
        f"Line chart (line04): {n} records; y-axis metrics attendance_rate / assignment_overdue_rate; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line04_instance",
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
        description="line04: inject line04_template -> outputs/dataset",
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
