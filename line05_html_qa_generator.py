#!/usr/bin/env python3
"""line05: data_json -> line05_template.html inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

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
TEMPLATE_NAME = "line05_template.html"
CHART_TYPE = "line"
THEME_SLUG = "line05"
THEME_JSON_NAME = "zzz_line_05_theme.json"
PACKAGE_RE = "zzz_line_05_package_re.json"
PACKAGE_LEGACY = "zzz_line_05_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "subplan_id"
METRIC_OPTIONS: List[str] = ["claims_rate", "denied_followup_rate"]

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
QA_POOL: List[Dict[str, str]] = [{'id': 'line05_q01',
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
 {'id': 'line05_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) subplan_id (B) claims_rate (C) week_index (D) risk_tier. '
              'Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\n"
                   "if x_field == 'week_index':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'subplan_id':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'claims_rate':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis field is specified as 'week_index' in the raw field roles from the seed data."},
 {'id': 'line05_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean claims_rate for Subplan_HD1 over week_index 1 through 8 inclusive (8 weekly points)?',
  'solution_code': "vals=[float(r.get('claims_rate') or 0) for r in ds.get('_records', []) if str(r.get('subplan_id')) "
                   "== 'Subplan_HD1' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed Subplan_HD1 weekly values.'},
 {'id': 'line05_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum denied_followup_rate observed for Subplan_HD1 in weeks 121-180? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = [float(r.get('denied_followup_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('subplan_id')) == 'Subplan_HD1' and 121 <= int(r.get('week_index') or 0) <= 180]\n"
                   'answer = round(max(vals), 4) if vals else 0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line05_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'How many distinct subplan_id series (lines) are in the chart? Answer as an integer.',
  'solution_code': "answer = len(ds.get('group_mean_y') or {})",
  'solution_note': 'Series count matches len(group_mean_y); verifiable from the chart legend.'},
 {'id': 'line05_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the rank of Subplan_HD1 by mean claims_rate among all subplans, where rank 1 is the lowest? '
              'Answer as an integer.',
  'solution_code': "rank_list = ds['group_rank_by_mean_y_asc']\n"
                   "rank = rank_list.index('Subplan_HD1') + 1\n"
                   'answer = rank',
  'solution_note': 'The group_rank_by_mean_y_asc list orders subplans from lowest to highest mean claims_rate, so the '
                   'index gives the rank.'},
 {'id': 'line05_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the mean claims_rate for Subplan_HD1 in post_notice over week_index 73 through 80 inclusive (8 '
              'weekly points)?',
  'solution_code': "vals=[float(r.get('claims_rate') or 0) for r in ds.get('_records', []) if str(r.get('subplan_id')) "
                   "== 'Subplan_HD1' and str(r.get('phase_label')) == 'post_notice' and 73 <= "
                   "int(float(r.get('week_index') or 0)) <= 80]\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed post_notice weeks for Subplan_HD1.'},
 {'id': 'line05_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For the alphabetically first visible subplan_id, what is the Pearson correlation between week_index and '
              'claims_rate using only week_index 1 through 5? Answer rounded to 2 decimal places.',
  'solution_code': 'import math\n'
                   "records = ds.get('_records', [])\n"
                   "labels = sorted({str(r.get('subplan_id') or '') for r in records if str(r.get('subplan_id') or "
                   "'')})\n"
                   'if not labels:\n'
                   '    answer = 0.0\n'
                   'else:\n'
                   '    target = labels[0]\n'
                   '    pts = []\n'
                   '    for r in records:\n'
                   "        if str(r.get('subplan_id')) != target:\n"
                   '            continue\n'
                   "        w = r.get('week_index')\n"
                   '        if w is None:\n'
                   '            continue\n'
                   '        wi = int(float(w))\n'
                   '        if 1 <= wi <= 5:\n'
                   "            pts.append((wi, float(r.get('claims_rate') or 0)))\n"
                   '    pts.sort(key=lambda t: t[0])\n'
                   '    xs = [p[0] for p in pts]\n'
                   '    ys = [p[1] for p in pts]\n'
                   '    n = len(xs)\n'
                   '    if n < 2:\n'
                   '        answer = 0.0\n'
                   '    else:\n'
                   '        mx, my = sum(xs) / n, sum(ys) / n\n'
                   '        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   '        dx = math.sqrt(sum((x - mx) ** 2 for x in xs))\n'
                   '        dy = math.sqrt(sum((y - my) ** 2 for y in ys))\n'
                   '        r = num / (dx * dy) if dx * dy else 0.0\n'
                   '        answer = round(r, 2)',
  'solution_note': 'Pearson r from exactly five tooltip-visible week/value pairs for the alphabetically first legend '
                   'label.'},
 {'id': 'line05_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "At week 140, what is the difference between Subplan_HD1's denied_followup_rate and Subplan_Std2's "
              'denied_followup_rate? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _value(subplan):\n'
                   "    row = next((r for r in rows if str(r.get('subplan_id')) == subplan and int(r.get('week_index') "
                   'or 0) == 140), None)\n'
                   "    return float(row.get('denied_followup_rate') or 0) if row else None\n"
                   "hd1, std2 = _value('Subplan_HD1'), _value('Subplan_Std2')\n"
                   'answer = round(hd1 - std2, 4) if hd1 is not None and std2 is not None else 0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line05_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'For Subplan_HD1, how many week_index values from 1 through 8 have claims_rate strictly greater than 60? '
              'Answer as an integer.',
  'solution_code': "vals=[float(r.get('claims_rate') or 0) for r in ds.get('_records', []) if str(r.get('subplan_id')) "
                   "== 'Subplan_HD1' and 1 <= int(float(r.get('week_index') or 0)) <= 8]\n"
                   'answer=sum(v > 60 for v in vals)',
  'solution_note': 'A fixed threshold is applied to eight Subplan_HD1 values.'},
 {'id': 'line05_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which subplan shows the most stable claims_rate trajectory (lowest standard deviation) across all '
              'weeks? (A) Subplan_HD1 (B) Subplan_HD2 (C) Subplan_Premium (D) Subplan_Std1. Answer with the option '
              'letter only.',
  'solution_code': "stds = ds['group_std_y']\n"
                   'min_std_subplan = min(stds, key=stds.get)\n'
                   "if min_std_subplan == 'Subplan_Premium':\n"
                   "    answer = 'C'\n"
                   "elif min_std_subplan == 'Subplan_HD1':\n"
                   "    answer = 'A'\n"
                   "elif min_std_subplan == 'Subplan_HD2':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Subplan_Premium has the lowest standard deviation in claims_rate, indicating the most stable '
                   'trajectory.'},
 {'id': 'line05_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For Subplan_HD1, does the claims_rate trend show a positive or negative slope over the entire period? '
              '(A) Positive (B) Negative (C) Flat (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "direction = ds['subgroup_slope_direction']['Subplan_HD1']\n"
                   "if direction == 'negative':\n"
                   "    answer = 'B'\n"
                   "elif direction == 'positive':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The subgroup_slope_direction indicates Subplan_HD1 has a negative slope overall.'},
 {'id': 'line05_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The aggregate chart suggests the policy notice at week 72 reduced volatility across all subplans. Is '
              'this true for the high_deductible tier? (A) Yes (B) No (C) Cannot be determined (D) Only for '
              'Subplan_HD2. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds['_records'] if 'high_deductible' in str(r.get('risk_tier') or r.get('plan_tier') or '').lower()]\npre = [float(r.get('claims_rate') or 0) for r in rows if int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) <= 72]\npost = [float(r.get('claims_rate') or 0) for r in rows if int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) > 72]\ndef spread(v): return max(v) - min(v) if v else 0\nanswer = 'A' if pre and post and spread(post) < spread(pre) else 'B'",
  'solution_note': 'Trap: The aggregate appears calmer, but Subplan_HD1 in the high-deductible tier shows increased '
                   'oscillation amplitude after week 72.'},
 {'id': 'line05_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default view, Subplan_HD1 and Subplan_Premium appear similarly stable. When comparing '
              'denied_followup_rate in weeks 121-180, which statement is correct? (A) Both remain equally low (B) '
              'Subplan_HD1 is lower (C) Subplan_Premium is lower (D) Both are high. Answer with the option letter '
              'only.',
  'solution_code': "hd1_denial_mean = ds['multi_y_stats']['denied_followup_rate']['group_mean']['Subplan_HD1']\n"
                   'premium_denial_mean = '
                   "ds['multi_y_stats']['denied_followup_rate']['group_mean']['Subplan_Premium']\n"
                   'if premium_denial_mean < hd1_denial_mean:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Claims_rate stability masks denied_followup_rate divergence; Subplan_Premium has much lower '
                   'denial rates than Subplan_HD1 post-week 120.'},
 {'id': 'line05_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Does the aggregate claims_rate line accurately represent the behavior of Subplan_HD1? (A) Yes, it '
              "tracks closely (B) No, it hides Subplan_HD1's volatility (C) Only before week 72 (D) Only after week "
              '120. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds['_records'] if str(r.get('series_id') or r.get('subplan_id') or '') == 'Subplan_HD1']\nvalues = sorted((float(r.get('week') or r.get('week_index') or r.get('day_index') or 0), float(r.get('claims_rate') or 0)) for r in rows)\nchanges = [abs(values[i][1] - values[i - 1][1]) for i in range(1, len(values))]\nanswer = 'B' if changes and max(changes) > sum(changes) / len(changes) * 2 else 'A'",
  'solution_note': "Trap: The smooth aggregate line masks Subplan_HD1's sharp paycheck-cycle oscillations and "
                   'post-notice deterioration.'},
 {'id': 'line05_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on the initial chart view, one might conclude all subplans respond similarly to the policy '
              'notice. What interaction reveals this is false? (A) Zooming to weeks 1-72 (B) Filtering to premium tier '
              '(C) Filtering to high_deductible tier and viewing weeks 73-180 (D) Switching to risk_tier view. Answer '
              'with the option letter only.',
  'solution_code': "rows = [r for r in ds['_records'] if 'high_deductible' in str(r.get('risk_tier') or r.get('plan_tier') or '').lower() and int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) >= 73]\nby_plan = {}\nfor r in rows: by_plan.setdefault(str(r.get('series_id') or r.get('subplan_id') or ''), []).append(float(r.get('claims_rate') or 0))\nspreads = [max(v) - min(v) for v in by_plan.values() if v]\nanswer = 'C' if len(spreads) > 1 and max(spreads) > min(spreads) else 'A'",
  'solution_note': 'Trap: The initial view suggests uniform response, but isolating high_deductible tier post-notice '
                   "shows Subplan_HD1's volatility increase and rising denial rates."},
 {'id': 'line05_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the denied_followup_rate for Subplan_Premium at week 180? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('subplan_id')) == 'Subplan_Premium' and "
                   "int(r.get('week_index') or 0) == 180), None)\n"
                   "answer = round(float(row.get('denied_followup_rate') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line05_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'At week 72, what was the claims_rate for Subplan_HD1? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "row = next((r for r in ds.get('_records', []) if str(r.get('subplan_id')) == 'Subplan_HD1' and "
                   "int(r.get('week_index') or 0) == 72), None)\n"
                   "answer = round(float(row.get('claims_rate') or 0), 4) if row else 0.0",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'line05_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is Subplan_Std2 a better choice than Subplan_HD1 when considering both claims_rate and '
              'denied_followup_rate after week 120? (A) Yes (B) No (C) Only for claims_rate (D) Only for '
              'denied_followup_rate. Answer with the option letter only.',
  'solution_code': "std2_denial = ds['multi_y_stats']['denied_followup_rate']['group_mean']['Subplan_Std2']\n"
                   "hd1_denial = ds['multi_y_stats']['denied_followup_rate']['group_mean']['Subplan_HD1']\n"
                   "std2_claims = ds['group_mean_y']['Subplan_Std2']\n"
                   "hd1_claims = ds['group_mean_y']['Subplan_HD1']\n"
                   '# Std2 has higher claims_rate but much lower denial rate\n'
                   'if std2_denial < hd1_denial and std2_claims > hd1_claims:\n'
                   "    answer = 'A'  # Better overall due to lower risk\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Subplan_HD1 has lower claims_rate but much higher denied_followup_rate; Subplan_Std2 offers '
                   'better balance post-week 120.'},
 {'id': 'line05_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'The default viewport (weeks 1-90) suggests Subplan_HD1 is stable. Does expanding to weeks 121-180 '
              'confirm this stability? (A) Yes (B) No (C) It becomes more stable (D) Stability is unchanged. Answer '
              'with the option letter only.',
  'solution_code': "rows = [r for r in ds['_records'] if str(r.get('series_id') or r.get('subplan_id') or '') == 'Subplan_HD1']\nearly = [float(r.get('claims_rate') or 0) for r in rows if 1 <= int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) <= 90]\nlate = [float(r.get('claims_rate') or 0) for r in rows if 121 <= int(r.get('week') or r.get('week_index') or r.get('day_index') or 0) <= 180]\ndef spread(v): return max(v) - min(v) if v else 0\nanswer = 'A' if early and late and spread(late) <= spread(early) else 'B'",
  'solution_note': "Trap: The default viewport hides Subplan_HD1's post-week 120 deterioration in denied_followup_rate "
                   'and persistent volatility, revealed only when expanding the viewport.'}]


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

    x_field = str(fr.get("x_axis_field") or "week_index")
    group_field = str(fr.get("group_by_field") or "subplan_id")
    y_fields = fr.get("y_axis_fields") or ["claims_rate", "denied_followup_rate"]
    y_field = y_fields[0] if y_fields else "claims_rate"
    second_y = y_fields[1] if len(y_fields) > 1 else "denied_followup_rate"
    stage_dim = "risk_tier"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    q2_by_g: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
            q2_by_g.setdefault(g, []).append(float(r.get(second_y) or 0))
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

    q2_mean = {g: sum(v) / len(v) for g, v in q2_by_g.items()}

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
            second_y: {"group_mean": q2_mean},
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
        f"Line chart (line05): {n} records; metrics claims_rate / denied_followup_rate; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "line05_instance",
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

    metric_pick = rng.choice(METRIC_OPTIONS)
    cfg["active_controls"] = {"metric": metric_pick}
    cfg["metric_field"] = metric_pick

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
        description="line05: inject line05_template -> outputs/dataset",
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
