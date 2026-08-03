#!/usr/bin/env python3
"""
从 box_02 数据 JSON 生成可交互 HTML（box02_template.html）与配套 QA JSON。

目录约定（与 box_06 一致）：
  - 输入：Box/box_02/outputs/data_json/*.json（建议 stem 为 box_02_seedNN）
  - 输出：Box/box_02/outputs/dataset/{stem}_{layout}.html|.json 及 _show 变体
"""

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
TEMPLATE_NAME = "box02_template.html"
PACKAGE_NAME = "zzz_box_02_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_02"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "phase": [
        "all",
        "pre_announcement",
        "announcement_day",
        "post_day_1",
        "post_day_2",
        "post_day_3",
    ],
    "metric": ["intraday_return", "volatility_tier"],
}

PHASE_ORDER: Tuple[str, ...] = (
    "pre_announcement",
    "announcement_day",
    "post_day_1",
    "post_day_2",
    "post_day_3",
)


# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------

QA_POOL: List[Dict[str, str]] = [{'id': 'box_02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the biotech announcement distribution risk data? (A) Bar chart '
              '(B) Line chart (C) Box plot (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'box')\n"
                   "if chart_type == 'box':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The chart type is explicitly defined as 'box' in the package specification."},
 {'id': 'box_02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) intraday_return (B) announcement_phase (C) '
              'candidate_name (D) volatility_tier. Answer with the option letter only.',
  'solution_code': "x_field = ds['field_mapping']['x_field']\n"
                   "if x_field == 'candidate_name':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'intraday_return':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'announcement_phase':\n"
                   "    answer = 'B'\n"
                   "elif x_field == 'volatility_tier':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The x-axis encodes 'candidate_name' as per the field mapping in derived stats."},
 {'id': 'box_02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Select the pre_announcement phase. What Median intraday return is displayed in the tooltip for '
              'candidate alpha-7? Answer to 2 decimal places.',
  'solution_code': 'import statistics\n'
                   "vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == 'alpha-7' and str(r.get('announcement_phase') or '') == "
                   "'pre_announcement']\n"
                   'answer = round(float(statistics.median(vals)), 2) if vals else 0.0',
  'solution_note': 'One visible box tooltip: alpha-7 under the pre_announcement phase shows this median directly.'},
 {'id': 'box_02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum intraday_return observed in the 'announcement_day' phase? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['announcement_day']\nanswer = round(max_val, 4)",
  'solution_note': 'The group_max_y dictionary provides the maximum value for each announcement phase.'},
 {'id': 'box_02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Select the pre_announcement phase. Among exactly these ten candidate tooltips—alpha-7, alpha-9, '
              'alpha-12, beta-3, beta-5, beta-8, beta-11, gamma-1, gamma-4, and gamma-12—what proportion have a '
              'positive displayed Median intraday return? Answer as a decimal.',
  'solution_code': 'import statistics\n'
                   "want = {'alpha-7', 'alpha-9', 'alpha-12', 'beta-3', 'beta-5', 'beta-8', 'beta-11', 'gamma-1', "
                   "'gamma-4', 'gamma-12'}\n"
                   'medians = []\n'
                   'for name in want:\n'
                   "    vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == name and str(r.get('announcement_phase') or '') == "
                   "'pre_announcement']\n"
                   '    if vals:\n'
                   '        medians.append(round(float(statistics.median(vals)), 2))\n'
                   'answer = round(sum(1 for v in medians if v > 0) / len(medians), 4) if len(medians) == 10 else 0.0',
  'solution_note': "Exactly ten named candidate boxes in one visible phase; each required value is that box tooltip's "
                   'displayed median.'},
 {'id': 'box_02_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'Select the announcement_day phase. What Min intraday return is displayed in the tooltip for candidate '
              'beta-3? Answer to 1 decimal place.',
  'solution_code': "vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == 'beta-3' and str(r.get('announcement_phase') or '') == "
                   "'announcement_day']\n"
                   'answer = round(min(vals), 1) if vals else 0.0',
  'solution_note': 'One visible beta-3 box tooltip in the announcement_day phase; the Min line is displayed to one '
                   'decimal place.'},
 {'id': 'box_02_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Select the pre_announcement phase. For candidate alpha-7, what is the displayed interquartile range, Q3 '
              'minus Q1, from its tooltip? Answer to 2 decimal places.',
  'solution_code': 'import math\n'
                   "vals = sorted(float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == 'alpha-7' and str(r.get('announcement_phase') or '') == "
                   "'pre_announcement')\n"
                   'def pct(p):\n'
                   '    if not vals:\n'
                   '        return 0.0\n'
                   '    i = (len(vals) - 1) * p\n'
                   '    lo, hi = math.floor(i), math.ceil(i)\n'
                   '    return vals[lo] if lo == hi else vals[lo] + (vals[hi] - vals[lo]) * (i - lo)\n'
                   'answer = round(round(pct(0.75), 2) - round(pct(0.25), 2), 2) if vals else 0.0',
  'solution_note': 'One visible alpha-7 box tooltip exposes Q1 and Q3; the answer uses their displayed two-decimal '
                   'values.'},
 {'id': 'box_02_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Select the post_day_1 phase. What Median intraday return is displayed in the tooltip for candidate '
              'gamma-12? Answer to 2 decimal places.',
  'solution_code': 'import statistics\n'
                   "vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == 'gamma-12' and str(r.get('announcement_phase') or '') == "
                   "'post_day_1']\n"
                   'answer = round(float(statistics.median(vals)), 2) if vals else 0.0',
  'solution_note': 'One visible gamma-12 box tooltip in the post_day_1 phase; the Median line is displayed to two '
                   'decimal places.'},
 {'id': 'box_02_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'Select the post_day_2 phase. What Min intraday return is displayed in the tooltip for candidate '
              'delta-9? Answer to 1 decimal place.',
  'solution_code': "vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == 'delta-9' and str(r.get('announcement_phase') or '') == "
                   "'post_day_2']\n"
                   'answer = round(min(vals), 1) if vals else 0.0',
  'solution_note': 'One visible delta-9 box tooltip in the post_day_2 phase; the Min line is displayed to one decimal '
                   'place.'},
 {'id': 'box_02_q10',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Select the pre_announcement phase. For exactly these ten candidate tooltips—alpha-7, alpha-9, alpha-12, '
              'beta-3, beta-5, beta-8, beta-11, gamma-1, gamma-4, and gamma-12—what is the population standard '
              'deviation of their displayed Median intraday returns? Answer to 2 decimal places.',
  'solution_code': 'import statistics\n'
                   "want = ['alpha-7', 'alpha-9', 'alpha-12', 'beta-3', 'beta-5', 'beta-8', 'beta-11', 'gamma-1', "
                   "'gamma-4', 'gamma-12']\n"
                   'medians = []\n'
                   'for name in want:\n'
                   "    vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == name and str(r.get('announcement_phase') or '') == "
                   "'pre_announcement']\n"
                   '    if vals:\n'
                   '        medians.append(round(float(statistics.median(vals)), 2))\n'
                   'answer = round(float(statistics.pstdev(medians)), 2) if len(medians) == 10 else 0.0',
  'solution_note': 'Exactly ten named candidate boxes in one visible phase; the calculation uses their '
                   'tooltip-displayed medians.'},
 {'id': 'box_02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Select the announcement_day phase. Which tooltip shows the higher Median intraday return? (A) alpha-7 '
              '(B) beta-3 (C) They are equal. Answer with the option letter only.',
  'solution_code': 'import statistics\n'
                   'def med(name):\n'
                   "    vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == name and str(r.get('announcement_phase') or '') == "
                   "'announcement_day']\n"
                   '    return round(float(statistics.median(vals)), 2) if vals else None\n'
                   "a, b = med('alpha-7'), med('beta-3')\n"
                   "answer = 'A' if a is not None and b is not None and a > b else ('B' if a is not None and b is not "
                   "None and a < b else 'C')",
  'solution_note': 'Two explicitly named announcement_day box tooltips; the comparison uses their displayed Median '
                   'lines.'},
 {'id': 'box_02_q12',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'For candidate alpha-7, is the displayed Median intraday return in announcement_day higher than in '
              'pre_announcement? (A) Yes (B) No (C) They are equal. Answer with the option letter only.',
  'solution_code': 'import statistics\n'
                   'def med(phase):\n'
                   "    vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == 'alpha-7' and str(r.get('announcement_phase') or '') == "
                   'phase]\n'
                   '    return round(float(statistics.median(vals)), 2) if vals else None\n'
                   "a, b = med('announcement_day'), med('pre_announcement')\n"
                   "answer = 'A' if a is not None and b is not None and a > b else ('B' if a is not None and b is not "
                   "None and a < b else 'C')",
  'solution_note': 'Two visible alpha-7 box tooltips, one for each explicitly named phase; no phase-level mean is '
                   'used.'},
 {'id': 'box_02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Select the pre_announcement phase. Is the displayed Min intraday return for alpha-7 lower than the '
              'displayed Min for gamma-12? (A) Yes (B) No (C) They are equal. Answer with the option letter only.',
  'solution_code': 'def mn(name):\n'
                   "    vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == name and str(r.get('announcement_phase') or '') == "
                   "'pre_announcement']\n"
                   '    return round(min(vals), 1) if vals else None\n'
                   "a, b = mn('alpha-7'), mn('gamma-12')\n"
                   "answer = 'A' if a is not None and b is not None and a < b else ('B' if a is not None and b is not "
                   "None and a > b else 'C')",
  'solution_note': 'Two named pre_announcement box tooltips; the Min line is visible for both candidates.'},
 {'id': 'box_02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Across all records, is beta-3's interquartile range (IQR) lower than gamma-12's? (A) Yes (B) No (C) "
              'Equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def iqr(v):\n'
                   ' s=sorted(v); n=len(s)\n'
                   ' if not n:return None\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   'by={}\n'
                   "for x in ds.get('_records',[]): by.setdefault(str(x.get('candidate_name') or "
                   "''),[]).append(float(x.get('intraday_return') or 0))\n"
                   "a,b=iqr(by.get('beta-3',[])),iqr(by.get('gamma-12',[]))\n"
                   "if a is None or b is None: answer='D'\n"
                   "else: answer='A' if a<b else ('B' if a>b else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Select the post_day_1 phase. Which tooltip shows the lowest Min intraday return? (A) alpha-7 (B) '
              'gamma-12 (C) delta-9 (D) A tie. Answer with the option letter only.',
  'solution_code': "names = ['alpha-7', 'gamma-12', 'delta-9']\n"
                   'vals = {}\n'
                   'for name in names:\n'
                   "    xs = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == name and str(r.get('announcement_phase') or '') == "
                   "'post_day_1']\n"
                   '    if xs:\n'
                   '        vals[name] = round(min(xs), 1)\n'
                   'if len(vals) != 3:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    lo = min(vals.values())\n'
                   '    winners = [n for n in names if vals[n] == lo]\n'
                   "    answer = {'alpha-7': 'A', 'gamma-12': 'B', 'delta-9': 'C'}[winners[0]] if len(winners) == 1 "
                   "else 'D'",
  'solution_note': 'Three explicitly named post_day_1 box tooltips; each supplies a visible Min value.'},
 {'id': 'box_02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Select the post_day_2 phase. What Max intraday return is displayed in the tooltip for beta-3? Answer to '
              '1 decimal place.',
  'solution_code': "vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == 'beta-3' and str(r.get('announcement_phase') or '') == "
                   "'post_day_2']\n"
                   'answer = round(max(vals), 1) if vals else 0.0',
  'solution_note': 'One visible beta-3 box tooltip in the post_day_2 phase; the Max line is displayed to one decimal '
                   'place.'},
 {'id': 'box_02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Select the pre_announcement phase. What is the absolute difference between the displayed Median '
              'intraday returns for alpha-7 and gamma-12? Answer to 2 decimal places.',
  'solution_code': 'import statistics\n'
                   'def med(name):\n'
                   "    vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == name and str(r.get('announcement_phase') or '') == "
                   "'pre_announcement']\n"
                   '    return round(float(statistics.median(vals)), 2) if vals else None\n'
                   "a, b = med('alpha-7'), med('gamma-12')\n"
                   'answer = round(abs(a - b), 2) if a is not None and b is not None else 0.0',
  'solution_note': 'Two explicitly named pre_announcement box tooltips; the calculation uses their displayed Median '
                   'values.'},
 {'id': 'box_02_q18',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "What is the minimum intraday_return observed in the 'post_day_1' phase? Answer as a decimal rounded to "
              '4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y']['post_day_1']\nanswer = round(min_val, 4)",
  'solution_note': 'Trap: this extreme negative value contributes to tail risk that is not obvious from median '
                   'position alone.'},
 {'id': 'box_02_q19',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Do the candidates with the highest median intraday_return and the lowest IQR have the same identity? '
              '(A) Yes (B) No (C) Either ranking ties for first (D) Data unavailable. Answer with the option letter '
              'only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   'def iqr(v):\n'
                   ' s=sorted(v); n=len(s)\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   'by={}\n'
                   "for x in ds.get('_records',[]): by.setdefault(str(x.get('candidate_name') or "
                   "''),[]).append(float(x.get('intraday_return') or 0))\n"
                   "if not by: answer='D'\n"
                   'else:\n'
                   ' m={k:med(v) for k,v in by.items() if v}; w={k:iqr(v) for k,v in by.items() if v}; '
                   'hi=max(m.values()); lo=min(w.values()); a={k for k,v in m.items() if abs(v-hi)<1e-12}; b={k for '
                   "k,v in w.items() if abs(v-lo)<1e-12}; answer='C' if len(a)>1 or len(b)>1 else ('A' if a==b else "
                   "'B')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_02_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Select the announcement_day phase. Is the displayed Max intraday return for alpha-7 higher than the '
              'displayed Max for beta-3? (A) Yes (B) No (C) They are equal. Answer with the option letter only.',
  'solution_code': 'def mx(name):\n'
                   "    vals = [float(r.get('intraday_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('candidate_name') or '') == name and str(r.get('announcement_phase') or '') == "
                   "'announcement_day']\n"
                   '    return round(max(vals), 1) if vals else None\n'
                   "a, b = mx('alpha-7'), mx('beta-3')\n"
                   "answer = 'A' if a is not None and b is not None and a > b else ('B' if a is not None and b is not "
                   "None and a < b else 'C')",
  'solution_note': 'Two explicitly named announcement_day box tooltips; the visible Max values are compared directly.'}]

def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _sorted_candidates(records: List[Dict[str, Any]], data: Dict[str, Any]) -> List[str]:
    cat_f = str((data.get("field_roles") or {}).get("category") or "candidate_name")
    return sorted({str(r.get(cat_f)) for r in records if r.get(cat_f) is not None})


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (full dict)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> dict:
    rng = random.Random(_deterministic_seed(stem))
    cfg: dict = {}
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    active: Dict[str, str] = {}
    if CONTROL_OPTIONS:
        active = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
        cfg["active_controls"] = active
    metric_m = active.get("metric", "intraday_return")
    cfg["metric_field"] = metric_m
    cands = _sorted_candidates(records, data)
    drill: Optional[str] = None
    if cands and rng.random() < 0.45:
        drill = str(rng.choice(cands))
    cfg["drill_model"] = drill
    # Template legend series names are always PHASE_ORDER (see box02_template buildOption).
    legend_series = list(PHASE_ORDER)
    cfg["legend_selected"] = _random_legend_hide(legend_series, rng)
    return cfg


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    mode = data.get("scenario_mode") or ""
    return f"Box plot ({THEME_SLUG}) — {mode}".strip(" —")


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    existing = data.get("layout")
    if isinstance(existing, dict) and existing:
        layout = existing
    else:
        layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "layout_id": layout_id,
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "scenario_mode": data.get("scenario_mode"),
        "applied_events": data.get("applied_events"),
        "story_metadata": data.get("story_metadata"),
    }


def load_echarts_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "[]"
    raw = p.read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
        if isinstance(obj, list) or (isinstance(obj, dict) and "tools" in obj):
            return raw.strip()
    except json.JSONDecodeError:
        pass
    return "[]"


def render_html(
    template: str,
    title: str,
    demo_payload: Dict[str, Any],
    tools_embed: str,
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("series") or fr.get("group_by_field") or "announcement_phase")
    value_field = str(fr.get("value") or fr.get("value_field") or "intraday_return")
    cat_field = str(fr.get("category") or fr.get("category_field") or "candidate_name")
    cond_field = str(fr.get("condition") or "announcement_phase")

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    volatility_tier_counts: Dict[str, int] = {}
    phase_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        try:
            y = float(r.get(value_field) or 0)
        except (TypeError, ValueError):
            y = 0.0
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
            phase_vals.setdefault(phase, []).append(y)
        vt = str(r.get("volatility_tier", ""))
        if vt:
            volatility_tier_counts[vt] = volatility_tier_counts.get(vt, 0) + 1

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

    def _percentile_linear(xs: List[float], p: float) -> float:
        if not xs:
            return 0.0
        s = sorted(xs)
        n = len(s)
        if n == 1:
            return float(s[0])
        k = (n - 1) * p / 100.0
        f = int(math.floor(k))
        c = int(math.ceil(k))
        if f == c:
            return float(s[f])
        return float(s[f] + (s[c] - s[f]) * (k - f))

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    flag_counts = {
        "outlier_flag": sum(1 for r in records if r.get("outlier_flag") is True),
        "extreme_flag": sum(1 for r in records if r.get("extreme_flag") is True),
    }

    cat_vals: Dict[str, List[float]] = {}
    for r in records:
        ck = str(r.get(cat_field, ""))
        if not ck:
            continue
        try:
            cy = float(r.get(value_field) or 0)
        except (TypeError, ValueError):
            cy = 0.0
        cat_vals.setdefault(ck, []).append(cy)

    def _iqr_linear(v: List[float]) -> float:
        if len(v) < 4:
            return 0.0
        return _percentile_linear(v, 75.0) - _percentile_linear(v, 25.0)

    category_median_y = {c: _median(v) for c, v in cat_vals.items()}
    category_iqr_y = {c: _iqr_linear(v) for c, v in cat_vals.items()}
    category_outlier_flag_count = {
        c: sum(
            1
            for r in records
            if str(r.get(cat_field, "")) == c and r.get("outlier_flag") is True
        )
        for c in cat_vals.keys()
    }

    def _kendall_tau_from_ranks(rx: List[int], ry: List[int]) -> float:
        n = len(rx)
        conc = disc = 0
        for i in range(n):
            for j in range(i + 1, n):
                sx = rx[i] - rx[j]
                sy = ry[i] - ry[j]
                if sx == 0 or sy == 0:
                    continue
                if sx * sy > 0:
                    conc += 1
                else:
                    disc += 1
        tot = conc + disc
        return (conc - disc) / tot if tot else 0.0

    cands_sorted = sorted(category_median_y.keys())
    qa_med_iqr_rank_kendall = 0.0
    qa_med_iqr_rank_kendall_top3 = 0.0
    if len(cands_sorted) >= 2:
        rank_med = {}
        for idx, c in enumerate(
            sorted(cands_sorted, key=lambda x: (-category_median_y[x], x))
        ):
            rank_med[c] = idx + 1
        rank_iqr_narrow = {}
        for idx, c in enumerate(sorted(cands_sorted, key=lambda x: (category_iqr_y[x], x))):
            rank_iqr_narrow[c] = idx + 1
        rv_med = [rank_med[c] for c in cands_sorted]
        rv_iqr = [rank_iqr_narrow[c] for c in cands_sorted]
        qa_med_iqr_rank_kendall = _kendall_tau_from_ranks(rv_med, rv_iqr)
    if len(cands_sorted) >= 3:
        top3 = sorted(cands_sorted, key=lambda x: (-category_median_y[x], x))[:3]
        top3_alpha = sorted(top3)
        rank_med3: Dict[str, int] = {}
        for idx, c in enumerate(sorted(top3, key=lambda x: (-category_median_y[x], x))):
            rank_med3[c] = idx + 1
        rank_iqr3: Dict[str, int] = {}
        for idx, c in enumerate(sorted(top3, key=lambda x: (category_iqr_y[x], x))):
            rank_iqr3[c] = idx + 1
        rv_m3 = [rank_med3[c] for c in top3_alpha]
        rv_i3 = [rank_iqr3[c] for c in top3_alpha]
        qa_med_iqr_rank_kendall_top3 = _kendall_tau_from_ranks(rv_m3, rv_i3)
    gmean = sum(all_y) / len(all_y) if all_y else 0.0
    gmed = _median(all_y) if all_y else 0.0
    phase_median_y = {ph: _median(v) for ph, v in phase_vals.items()}
    phase_std_y = {ph: _std(v) for ph, v in phase_vals.items()}

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": gmean,
            "median": gmed,
            "p10": _percentile_linear(all_y, 10.0),
            "p90": _percentile_linear(all_y, 90.0),
        },
        "group_mean_y": group_mean,
        "group_counts": {g: len(v) for g, v in group_vals.items()},
        "group_median_y": {g: _median(v) for g, v in group_vals.items()},
        "group_min_y": {g: min(v) for g, v in group_vals.items()},
        "group_max_y": {g: max(v) for g, v in group_vals.items()},
        "group_std_y": {g: _std(v) for g, v in group_vals.items()},
        "group_rank_by_mean_y_asc": rank_asc,
        "stage_counts": stage_counts,
        "phase_median_y": phase_median_y,
        "phase_std_y": phase_std_y,
        "volatility_tier_counts": volatility_tier_counts,
        "flag_counts": flag_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "multi_y_stats": {value_field: {"median": gmed, "mean": gmean}},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "category_median_y": category_median_y,
        "category_iqr_y": category_iqr_y,
        "category_outlier_flag_count": category_outlier_flag_count,
        "qa_med_iqr_rank_kendall": qa_med_iqr_rank_kendall,
        "qa_med_iqr_rank_kendall_top3": qa_med_iqr_rank_kendall_top3,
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

    return {
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "title": title,
        "instance_id": data.get("instance_id"),
        "scenario_mode": data.get("scenario_mode"),
        "record_count": len(records),
        "qa_pairs": qa_pairs,
    }


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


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

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("instance_id") or bundle_show.get("theme_id", "")) + "_show"
    bundle_show["variant"] = "show"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        fp.write_text(content, encoding="utf-8")

    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate box_02 HTML + QA JSON (box02_template.html)")
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON (default: scan --data-dir)")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"data directory (default {DEFAULT_DATA_DIR})")
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="HTML and QA JSON output directory (default outputs/dataset)",
    )
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils layout id")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="emit one HTML/JSON set per box layout id",
    )
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="print box layout ids and exit")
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
        files = [args.data_path.resolve()]
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(data_dir.glob("*.json"))
        files = [p for p in files if p.is_file()]

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    ok = 0
    total_jobs = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p, args.output_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print(
        json.dumps(
            {
                "ok": ok,
                "total_jobs": total_jobs,
                "files": len(files),
                "layouts": layout_ids,
                "output_dir": str(args.output_dir),
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
