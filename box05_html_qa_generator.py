#!/usr/bin/env python3
"""
从 box_05 数据 JSON 生成可交互 HTML（box05_template.html）与配套 QA JSON。

目录约定：
  - 输入：Box/box_05/outputs/data_json/*.json
  - 输出：Box/box_05/outputs/dataset/*.html、*.json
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
TEMPLATE_NAME = "box05_template.html"
PACKAGE_NAME = "zzz_box_05_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_05"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "complexity": ["all", "routine", "moderate", "complex"],
    "metric": ["settlement_days", "volatile_regime"],
}

COMPLEXITY_ORDER: Tuple[str, ...] = ("routine", "moderate", "complex")

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'box_05_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed in the visualization? (A) Bar chart (B) Line chart (C) Box plot (D) '
              'Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'box')\n"
                   "if chart_type == 'box':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'box' in the package specification."},
 {'id': 'box_05_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) settlement_days (B) case_complexity (C) '
              'claims_team (D) document_count_band. Answer with the option letter only.',
  'solution_code': "x_field = ds['field_mapping']['x_field']\n"
                   "if x_field == 'claims_team':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'settlement_days':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'case_complexity':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'claims_team' as per the field mapping in derived stats."},
 {'id': 'box_05_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Which case complexity group has the highest median settlement days? (A) routine (B) moderate (C) '
              'complex (D) Two or more tie for highest.',
  'solution_code': "gm = ds.get('group_median_y') or {}\n"
                   "order = ('routine', 'moderate', 'complex')\n"
                   "letters = {'routine': 'A', 'moderate': 'B', 'complex': 'C'}\n"
                   'present = {k: float(gm[k]) for k in order if k in gm}\n'
                   'if not present:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    mx = max(present.values())\n'
                   '    tops = [k for k, v in present.items() if v == mx]\n'
                   "    answer = 'D' if len(tops) != 1 else letters.get(tops[0], 'D')",
  'solution_note': 'Argmax group_median_y; visual median line height; ties → D.'},
 {'id': 'box_05_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum visible settlement_days value in the moderate box-plot group? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('moderate', 0.0)), 4)",
  'solution_note': 'Read the maximum whisker/visible extreme for the named moderate group; this is an extremum '
                   'question.'},
 {'id': 'box_05_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum settlement_days value observed in the 'routine' case complexity group? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(ds['group_max_y']['routine'], 4)",
  'solution_note': "Use the precomputed maximum for the 'routine' group from group_max_y."},
 {'id': 'box_05_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what is the largest settlement_days value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'settlement_days'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed settlement_days values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'box_05_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which named box-plot group has the larger maximum settlement_days value: (A) complex (B) routine (C) '
              'They are equal. Answer with the option letter only.',
  'solution_code': "a = float(ds.get('group_max_y', {}).get('complex', 0.0))\n"
                   "b = float(ds.get('group_max_y', {}).get('routine', 0.0))\n"
                   "answer = 'A' if a > b else ('B' if b > a else 'C')",
  'solution_note': "Compare the two named groups' visible maximum whisker values."},
 {'id': 'box_05_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the interquartile range (IQR) of settlement_days for the 'moderate' case complexity group? "
              'Compute as Q3 - Q1 using the provided statistics. Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "values = [float(r.get('settlement_days') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('case_complexity')) == 'moderate']\n"
                   'def _pct(vals, p):\n'
                   '    s = sorted(vals)\n'
                   '    if not s:\n'
                   '        return 0.0\n'
                   '    if len(s) == 1:\n'
                   '        return s[0]\n'
                   '    k = (len(s) - 1) * p\n'
                   '    lo = int(k)\n'
                   '    hi = min(lo + 1, len(s) - 1)\n'
                   '    return s[lo] + (k - lo) * (s[hi] - s[lo])\n'
                   'answer = round(_pct(values, 0.75) - _pct(values, 0.25), 4)',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_05_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'For Team_Beta in the complex series, what is the IQR of settlement_days using the Q1 and Q3 values '
              'displayed in the boxplot tooltip? Answer rounded to 2 decimal places.',
  'solution_code': "vals = sorted(float(r.get('settlement_days') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('claims_team') or '') == 'Team_Beta' and str(r.get('case_complexity') or '') == "
                   "'complex')\n"
                   'def _pct(p):\n'
                   '    if not vals:\n'
                   '        return 0.0\n'
                   '    if len(vals) == 1:\n'
                   '        return vals[0]\n'
                   '    k = (len(vals) - 1) * p\n'
                   '    lo = int(k)\n'
                   '    hi = min(lo + 1, len(vals) - 1)\n'
                   '    return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   'q1_display = round(_pct(0.25), 2)\n'
                   'q3_display = round(_pct(0.75), 2)\n'
                   'answer = round(q3_display - q1_display, 2)',
  'solution_note': 'Team_Beta, complex, Q1, and Q3 are all visible in one boxplot tooltip; no global percentile or '
                   'record count is required.'},
 {'id': 'box_05_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the maximum visible settlement_days value in the complex box-plot group? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('complex', 0.0)), 4)",
  'solution_note': 'Read the maximum whisker/visible extreme for the named complex group; this is an extremum '
                   'question.'},
 {'id': 'box_05_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which case complexity group has the highest mean settlement_days? (A) routine (B) moderate (C) complex '
              '(D) All are equal. Answer with the option letter only.',
  'solution_code': "means = ds['group_mean_y']\n"
                   'best = max(means, key=means.get)\n'
                   "if best == 'complex':\n"
                   "    answer = 'C'\n"
                   "elif best == 'routine':\n"
                   "    answer = 'A'\n"
                   "elif best == 'moderate':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare precomputed group means to identify the highest.'},
 {'id': 'box_05_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Does the 'moderate' case complexity group have a lower median than the 'routine' group? (A) Yes (B) No "
              '(C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "median_moderate = ds['group_median_y']['moderate']\n"
                   "median_routine = ds['group_median_y']['routine']\n"
                   'if median_moderate < median_routine:\n'
                   "    answer = 'A'\n"
                   'elif median_moderate > median_routine:\n'
                   "    answer = 'B'\n"
                   'elif median_moderate == median_routine:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "Compare precomputed medians of 'moderate' and 'routine' groups directly."},
 {'id': 'box_05_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For Team_Beta, how does the median settlement_days for complex claims compare with routine claims? (A) '
              'Complex is lower (B) Complex is higher (C) Equal (D) Data unavailable. Answer with the option letter '
              'only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   "by={'routine':[],'complex':[]}\n"
                   "for x in ds.get('_records',[]):\n"
                   " if str(x.get('claims_team') or '')=='Team_Beta' and str(x.get('case_complexity') or '') in by: "
                   "by[str(x.get('case_complexity') or '')].append(float(x.get('settlement_days') or 0))\n"
                   "if not by['routine'] or not by['complex']: answer='D'\n"
                   'else:\n'
                   " a,b=med(by['complex']),med(by['routine']); answer='A' if a<b else ('B' if a>b else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_05_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Team_Beta is said to rank better than Team_Gamma overall on median settlement_days. Does the ranking '
              'reverse for complex claims? (A) Yes (B) No (C) Data unavailable (D) They tie on complex claims. Answer '
              'with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   "allv={'Team_Beta':[],'Team_Gamma':[]}; complexv={'Team_Beta':[],'Team_Gamma':[]}\n"
                   "for x in ds.get('_records',[]):\n"
                   " t=str(x.get('claims_team') or '');\n"
                   ' if t in allv:\n'
                   "  allv[t].append(float(x.get('settlement_days') or 0))\n"
                   "  if str(x.get('case_complexity') or '')=='complex': "
                   "complexv[t].append(float(x.get('settlement_days') or 0))\n"
                   "if not all(allv.values()) or not all(complexv.values()): answer='C'\n"
                   "elif med(complexv['Team_Beta'])==med(complexv['Team_Gamma']): answer='D'\n"
                   "elif med(allv['Team_Beta'])<med(allv['Team_Gamma']) and "
                   "med(complexv['Team_Beta'])>med(complexv['Team_Gamma']): answer='A'\n"
                   "else: answer='B'",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_05_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Which listed team has the largest difference between its median routine and median complex '
              'settlement_days? If tied, choose the alphabetically earliest team. (A) Team_Omega (B) Team_Alpha (C) '
              'Team_Beta (D) Team_Gamma (E) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   "choices={'Team_Omega':'A','Team_Alpha':'B','Team_Beta':'C','Team_Gamma':'D'}; "
                   "by={t:{'routine':[],'complex':[]} for t in choices}\n"
                   "for x in ds.get('_records',[]):\n"
                   " t=str(x.get('claims_team') or ''); c=str(x.get('case_complexity') or '');\n"
                   " if t in by and c in by[t]: by[t][c].append(float(x.get('settlement_days') or 0))\n"
                   "gaps={t:abs(med(v['routine'])-med(v['complex'])) for t,v in by.items() if v['routine'] and "
                   "v['complex']}\n"
                   "if len(gaps) != len(choices):\n"
                   " answer='E'\n"
                   "else:\n"
                   " leader=min(t for t,v in gaps.items() if v==max(gaps.values())); answer=choices[leader]",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_05_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which listed team has the smallest range of median settlement_days across routine, moderate, and '
              'complex claims? If tied, choose the alphabetically earliest team. (A) Team_Beta (B) Team_Omega (C) '
              'Team_Gamma (D) Team_Alpha (E) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   "choices={'Team_Beta':'A','Team_Omega':'B','Team_Gamma':'C','Team_Alpha':'D'}; by={t:{} for t in "
                   'choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   " t=str(x.get('claims_team') or ''); c=str(x.get('case_complexity') or '');\n"
                   " if t in by: by[t].setdefault(c,[]).append(float(x.get('settlement_days') or 0))\n"
                   'spread={t:max(med(v) for v in groups.values())-min(med(v) for v in groups.values()) for t,groups '
                   'in by.items() if len(groups)==3}\n'
                   "if len(spread) != len(choices):\n"
                   " answer='E'\n"
                   "else:\n"
                   " leader=min(t for t,v in spread.items() if v==min(spread.values())); answer=choices[leader]",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_05_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the maximum settlement_days value for Team_Beta's complex claims? Answer as an integer.",
  'solution_code': "values = [float(r.get('settlement_days') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('claims_team') or '') == 'Team_Beta' and str(r.get('case_complexity') or '') == "
                   "'complex']\n"
                   'answer = int(round(max(values))) if values else 0',
  'solution_note': 'Use the visible extreme for the named Team_Beta complex claim subset; this is an extremum '
                   'question.'},
 {'id': 'box_05_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the maximum settlement_days value for Team_Beta's routine claims? Answer as an integer.",
  'solution_code': "values = [float(r.get('settlement_days') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('claims_team') or '') == 'Team_Beta' and str(r.get('case_complexity') or '') == "
                   "'routine']\n"
                   'answer = int(round(max(values))) if values else 0',
  'solution_note': 'Use the visible extreme for the named Team_Beta routine claim subset; this is an extremum '
                   'question.'},
 {'id': 'box_05_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "For each case complexity, is Team_Omega's median settlement_days higher than the combined peer median? "
              '(A) Yes, for all complexities (B) No (C) Data unavailable (D) Equal for at least one complexity. Answer '
              'with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   'by={}\n'
                   "for x in ds.get('_records',[]):\n"
                   " c=str(x.get('case_complexity') or ''); by.setdefault(c,{'omega':[],'peer':[]}); (by[c]['omega'] "
                   "if str(x.get('claims_team') or '')=='Team_Omega' else "
                   "by[c]['peer']).append(float(x.get('settlement_days') or 0))\n"
                   "if not by or not all(v['omega'] and v['peer'] for v in by.values()): answer='C'\n"
                   'else:\n'
                   " diffs=[med(v['omega'])-med(v['peer']) for v in by.values()]\n"
                   " answer='A' if all(d>0 for d in diffs) else ('D' if any(abs(d)<1e-12 for d in diffs) else 'B')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_05_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which statement best describes the analytical challenge posed by the data? (A) Identifying the team '
              'with the lowest overall median (B) Finding teams with consistent reliability across complexities (C) '
              'Counting outliers in high-variance teams (D) Comparing document bands. Answer with the option letter '
              'only.',
  'solution_code': "challenge = ds['story_metadata']['analytical_challenge']\n"
                   "if 'consistent reliability' in challenge:\n"
                   "    answer = 'B'\n"
                   "elif 'lowest overall median' in challenge:\n"
                   "    answer = 'A'\n"
                   "elif 'outliers' in challenge:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: The real challenge is identifying consistent reliability (Team_Gamma), not just aggregate '
                   'medians (Team_Beta illusion).'}]




def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _sorted_teams_box05(records: List[Dict[str, Any]], data: Dict[str, Any]) -> List[str]:
    cat_f = str((data.get("field_roles") or {}).get("category") or "claims_team")
    return sorted({str(r.get(cat_f)) for r in records if r.get(cat_f) is not None})


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (true = visible)."""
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
    complexity_m = active.get("complexity", "all")
    metric_m = active.get("metric", "settlement_days")
    cfg["metric_field"] = metric_m
    teams = _sorted_teams_box05(records, data)
    drill: Optional[str] = None
    if teams and rng.random() < 0.45:
        drill = str(rng.choice(teams))
    cfg["drill_model"] = drill
    # Legend keys match template (COMPLEXITY_ORDER); key count must stay fixed at 3.
    cfg["legend_selected"] = _random_legend_hide(list(COMPLEXITY_ORDER), rng)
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


def pick_tagline(data: Dict[str, Any]) -> str:
    t = data.get("page_subtitle") or data.get("theme_tagline") or data.get("tagline")
    if t:
        return str(t).strip()
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return ""
    pkg = load_json(pkg_path)
    sm = (pkg.get("theme_spec") or {}).get("semantic_summary") or {}
    if sm.get("analytical_challenge"):
        return str(sm["analytical_challenge"]).strip()
    tensions = (pkg.get("theme") or {}).get("analysis_tensions") or []
    if tensions:
        return str(tensions[0]).strip()
    return ""


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    """与 Bar/batch_render_bar_html.build_demo_payload 一致：合并 data 顶层（除 payload/records/layout），再写入 records 与当前 layout。"""
    out = {k: v for k, v in data.items() if k not in ("payload", "records", "layout")}
    fr = data.get("field_roles") or {}
    if layout_id:
        layout = dict(get_layout_payload(layout_id, CHART_TYPE))
        layout["layout_id"] = layout_id
    else:
        existing = data.get("layout")
        if isinstance(existing, dict) and existing:
            layout = dict(existing)
        else:
            layout = {}
    out["records"] = records
    out["payload"] = {"kind": "tabular", "records": records}
    out["field_roles"] = fr
    out["layout"] = layout
    out["layout_id"] = layout_id if layout_id else (layout.get("layout_id") if isinstance(layout, dict) else None)
    out["theme_id"] = data.get("theme_id", THEME_SLUG)
    out["chart_type"] = data.get("chart_type", CHART_TYPE)
    out["chart_slug"] = data.get("chart_slug", THEME_SLUG)
    out["instance_id"] = data.get("instance_id")
    out["seed_id"] = data.get("seed_id")
    out["scenario_mode"] = data.get("scenario_mode")
    out["story_metadata"] = data.get("story_metadata")
    out["variation_profile"] = data.get("variation_profile")
    out["configuration"] = data.get("configuration")
    return out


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
    tagline: str,
    demo_payload: Dict[str, Any],
    tools_embed: str,
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    if tagline:
        out = out.replace("__TAGLINE__", html_module.escape(tagline))
    else:
        out = out.replace('<p class="page-tagline">__TAGLINE__</p>', "")
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    te = tools_embed.strip() if isinstance(tools_embed, str) else tools_embed
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">[]</script>',
        f'<script type="application/json" id="echarts-tools-embed">{te}</script>',
    )
    out = out.replace("__ECHARTS_TOOLS_EMBED__", te)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("series") or fr.get("group_by_field") or "")
    value_field = str(
        fr.get("value") or fr.get("value_field") or (fr.get("y_axis_fields") or [""])[0] or ""
    )
    cat_field = str(fr.get("category") or fr.get("category_field") or fr.get("x_axis_field") or "")
    cond_field = str(fr.get("condition") or "")
    if not group_field:
        group_field = "case_complexity"
    if not value_field:
        value_field = "settlement_days"
    if not cat_field:
        cat_field = "claims_team"
    if not cond_field:
        cond_field = "case_complexity"

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    document_count_band_counts: Dict[str, int] = {}
    team_all_vals: Dict[str, List[float]] = {}
    team_comp_vals: Dict[str, Dict[str, List[float]]] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(value_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        band = str(r.get("document_count_band", ""))
        if band:
            document_count_band_counts[band] = document_count_band_counts.get(band, 0) + 1
        team = str(r.get(cat_field, "") or "")
        comp = str(r.get(group_field, "") or "")
        if team:
            team_all_vals.setdefault(team, []).append(y)
        if team and comp:
            team_comp_vals.setdefault(team, {}).setdefault(comp, []).append(y)

    def _median(v: List[float]) -> float:
        s = sorted(v)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    def _percentile(vals: List[float], p: float) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        if n == 1:
            return float(s[0])
        k = (n - 1) * p / 100.0
        flo = int(math.floor(k))
        cei = int(math.ceil(k))
        if flo == cei:
            return float(s[flo])
        return float(s[flo] + (s[cei] - s[flo]) * (k - flo))

    group_mean = {g: (sum(v) / len(v) if v else 0.0) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    rank_desc = list(reversed(rank_asc))

    team_median_by_complexity: Dict[str, Dict[str, float]] = {}
    team_median_span: Dict[str, float] = {}
    for tm, comp_map in team_comp_vals.items():
        med_row: Dict[str, float] = {}
        for ck, vals in comp_map.items():
            if vals:
                med_row[ck] = _median(vals)
        team_median_by_complexity[tm] = med_row
        meds_ord = [med_row.get(c) for c in COMPLEXITY_ORDER]
        meds_f = [m for m in meds_ord if m is not None]
        team_median_span[tm] = (max(meds_f) - min(meds_f)) if len(meds_f) >= 2 else 0.0

    team_median_y = {t: _median(v) for t, v in team_all_vals.items() if v}
    team_median_y_complex: Dict[str, float] = {}
    for tm, comp_map in team_comp_vals.items():
        vc = comp_map.get("complex") or []
        if vc:
            team_median_y_complex[tm] = _median(vc)

    teams_full_complexity_profile: List[str] = []
    teams_routine_complex_profile: List[str] = []
    for tm, med_row in team_median_by_complexity.items():
        if all(med_row.get(c) is not None for c in COMPLEXITY_ORDER):
            teams_full_complexity_profile.append(tm)
        if med_row.get("routine") is not None and med_row.get("complex") is not None:
            teams_routine_complex_profile.append(tm)

    story_md: Dict[str, Any] = dict(data.get("story_metadata") or {})
    if not str(story_md.get("analytical_challenge") or "").strip():
        pkg_path = SCRIPT_DIR / PACKAGE_NAME
        if pkg_path.is_file():
            try:
                pkg_sm = (load_json(pkg_path).get("theme_spec") or {}).get("semantic_summary") or {}
                ac = pkg_sm.get("analytical_challenge")
                if ac:
                    story_md.setdefault("analytical_challenge", str(ac).strip())
            except (OSError, json.JSONDecodeError, TypeError, AttributeError):
                pass

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": sum(all_y) / len(all_y) if all_y else 0,
            "median": _median(all_y) if all_y else 0,
            "p90": _percentile(all_y, 90.0),
        },
        "group_mean_y": group_mean,
        "group_counts": {g: len(v) for g, v in group_vals.items()},
        "group_median_y": {g: _median(v) for g, v in group_vals.items()},
        "group_min_y": {g: (min(v) if v else 0.0) for g, v in group_vals.items()},
        "group_max_y": {g: (max(v) if v else 0.0) for g, v in group_vals.items()},
        "group_std_y": {g: _std(v) for g, v in group_vals.items()},
        "group_iqr_y": {
            g: (_percentile(v, 75.0) - _percentile(v, 25.0)) for g, v in group_vals.items()
        },
        "group_rank_by_mean_y_asc": rank_asc,
        "group_rank_by_mean_y_desc": rank_desc,
        "stage_counts": stage_counts,
        "document_count_band_counts": document_count_band_counts,
        "total_records": len(records),
        "team_median_by_complexity": team_median_by_complexity,
        "team_median_y": team_median_y,
        "team_median_y_complex": team_median_y_complex,
        "team_median_span": team_median_span,
        "teams_full_complexity_profile": teams_full_complexity_profile,
        "teams_routine_complex_profile": teams_routine_complex_profile,
        "story_metadata": story_md,
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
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
    tagline = pick_tagline(data)
    stem = parse_seed_layout_stem(data_path, layout_id)

    # --- A variant ---
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）---
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    if not pkg.get("chart_type"):
        pkg = {**pkg, "chart_type": data.get("chart_type", CHART_TYPE)}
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
    ap = argparse.ArgumentParser(description="Generate box_05 HTML + QA JSON (box05_template.html)")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="HTML 与 QA JSON 输出目录（默认 outputs/dataset）",
    )
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils 布局 id")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="对 box 布局池每个 id 各生成一套 HTML/JSON",
    )
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 box 可用布局后退出")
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
            {"ok": ok, "total_jobs": total_jobs, "files": len(files), "layouts": layout_ids, "output_dir": str(args.output_dir)},
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
