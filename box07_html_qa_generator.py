#!/usr/bin/env python3
"""
从 box_07 数据 JSON 生成可交互 HTML（box07_template.html）与配套 QA JSON。

目录约定：
  - 输入数据：Box/box_07/outputs/data_json/*.json
  - 输出：Box/box_07/outputs/dataset/*.html、*.json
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
TEMPLATE_NAME = "box07_template.html"
PACKAGE_NAME = "zzz_box_07_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_07"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "scope": ["all", "older_sealed_only", "excluding_older_sealed"],
    "metric": ["energy_savings_pct", "negative_savings_flag"],
}
ENVELOPE_ORDER: Tuple[str, ...] = ("modern_insulated", "older_sealed", "mixed_heritage", "new_construction")
DRILL_SERIES_ORDER = list(ENVELOPE_ORDER)
DEFAULT_SERIES_FIELD = "envelope_type"

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------

QA_POOL: List[Dict[str, str]] = [{'id': 'box_07_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the energy savings distribution across retrofit packages? (A) '
              'Bar chart (B) Line chart (C) Box plot (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'box':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'box' in the package specification."},
 {'id': 'box_07_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) energy_savings_pct (B) envelope_type (C) '
              'retrofit_package (D) building_id. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['category']\n"
                   "if x_field == 'retrofit_package':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'energy_savings_pct':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'envelope_type':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes the 'retrofit_package' field as per the raw_field_roles mapping."},
 {'id': 'box_07_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Which box-plot group has the largest visible maximum value? Answer with the group name.',
  'solution_code': "gm = ds.get('group_max_y') or {}\n"
                   "answer = sorted(gm, key=lambda k: (-float(gm[k]), str(k)))[0] if gm else ''",
  'solution_note': 'Rank the visible maximum whiskers; this is an extremum/ranking question.'},
 {'id': 'box_07_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum energy savings percentage observed in the older_sealed envelope group? Answer as '
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = ds['group_min_y']['older_sealed']\nanswer = round(min_val, 4)",
  'solution_note': "The group-specific minimum for 'older_sealed' is precomputed in group_min_y."},
 {'id': 'box_07_q05',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what Median is shown in the tooltip for Package_A in the older_sealed '
              'series? Answer as displayed.',
  'solution_code': "vals = sorted(float(r.get('energy_savings_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('retrofit_package')) == 'Package_A' and str(r.get('envelope_type')) == "
                   "'older_sealed')\n"
                   'n = len(vals)\n'
                   'median = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2 if n else 0.0\n'
                   'answer = round(median, 2)',
  'solution_note': 'The default boxplot tooltip identifies Package_A and older_sealed and displays their Median to '
                   'two decimal places.'},
 {'id': 'box_07_q06',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Does the envelope group with the highest median energy savings also have the widest span (max minus '
              'min) among envelope groups? (A) Yes (B) No (C) Cannot determine.',
  'solution_code': "gm = ds.get('group_median_y') or {}\n"
                   "gmax = ds.get('group_max_y') or {}\n"
                   "gmin = ds.get('group_min_y') or {}\n"
                   'if not gm or not gmax or not gmin:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    mm = max(gm.values())\n'
                   '    top_med = min([k for k, v in gm.items() if v == mm])\n'
                   '    spans = {g: float(gmax[g]) - float(gmin[g]) for g in gmax if g in gmin}\n'
                   '    if not spans:\n'
                   "        answer = 'C'\n"
                   '    else:\n'
                   '        ms = max(spans.values())\n'
                   '        top_span = min([g for g, s in spans.items() if s == ms])\n'
                   "        answer = 'A' if top_med == top_span else 'B'",
  'solution_note': 'Compare argmax median vs argmax (max−min) on same envelope keys.'},
 {'id': 'box_07_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the interquartile range (IQR) width for Package_E's energy savings distribution? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = [float(r.get('energy_savings_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('retrofit_package')) == 'Package_E']\n"
                   'def _pct(v, p):\n'
                   '    s = sorted(v)\n'
                   '    if not s: return 0.0\n'
                   '    if len(s) == 1: return s[0]\n'
                   '    k = (len(s) - 1) * p\n'
                   '    lo, hi = int(k), min(int(k) + 1, len(s) - 1)\n'
                   '    return s[lo] + (k - lo) * (s[hi] - s[lo])\n'
                   'answer = round(_pct(vals, 0.75) - _pct(vals, 0.25), 4)',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_07_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what Max is shown in the tooltip for Package_E in the older_sealed series? '
              'Answer as displayed.',
  'solution_code': "vals = [float(r.get('energy_savings_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('retrofit_package')) == 'Package_E' and str(r.get('envelope_type')) == "
                   "'older_sealed']\n"
                   'answer = round(max(vals), 2) if vals else 0.0',
  'solution_note': 'The default boxplot tooltip identifies Package_E and older_sealed and displays their Max to two '
                   'decimal places.'},
 {'id': 'box_07_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the median energy savings percentage for Package_E when restricted to older_sealed buildings? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "vals = sorted(float(r.get('energy_savings_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('retrofit_package')) == 'Package_E' and str(r.get('envelope_type')) == "
                   "'older_sealed')\n"
                   'n = len(vals)\n'
                   'answer = round(vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2, 4) if n else '
                   '0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_07_q10',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which named subset has the larger visible maximum value: (A) Package_E (B) Package_C (C) They are '
              'equal. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def maximum(name):\n'
                   "    values = [float(r.get('energy_savings_pct') or 0) for r in records if "
                   "str(r.get('retrofit_package') or '') == name]\n"
                   '    return max(values) if values else 0.0\n'
                   "a, b = maximum('Package_E'), maximum('Package_C')\n"
                   "answer = 'A' if a > b else ('B' if b > a else 'C')",
  'solution_note': 'Compare visible extremes for the two named subsets, rather than requesting an exact distribution '
                   'statistic.'},
 {'id': 'box_07_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which envelope type has the lowest mean energy savings percentage? (A) modern_insulated (B) '
              'older_sealed (C) mixed_heritage (D) new_construction. Answer with the option letter only.',
  'solution_code': "means = ds['group_mean_y']\n"
                   'lowest = min(means, key=means.get)\n'
                   "if lowest == 'older_sealed':\n"
                   "    answer = 'B'\n"
                   "elif lowest == 'modern_insulated':\n"
                   "    answer = 'A'\n"
                   "elif lowest == 'mixed_heritage':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare precomputed group means to find the lowest; older_sealed has the smallest mean.'},
 {'id': 'box_07_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Which envelope type contains the absolute minimum energy savings value across all data? (A) '
              'modern_insulated (B) older_sealed (C) mixed_heritage (D) new_construction. Answer with the option '
              'letter only.',
  'solution_code': "mins = ds['group_min_y']\n"
                   'global_min_env = min(mins, key=mins.get)\n'
                   "if global_min_env == 'older_sealed':\n"
                   "    answer = 'B'\n"
                   "elif global_min_env == 'modern_insulated':\n"
                   "    answer = 'A'\n"
                   "elif global_min_env == 'mixed_heritage':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The global minimum occurs in older_sealed, as its group_min_y is -15.0, lower than others.'},
 {'id': 'box_07_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The aggregate view suggests Package_E is the best performer due to its highest median. Is Package_E '
              'also the best performer in the older_sealed envelope subgroup? (A) Yes (B) No (C) Cannot be '
              'determined (D) Only if outliers are ignored. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds['_records'] if str(r.get('envelope_type') or '') == 'older_sealed']\n"
                   'by_package = {}\n'
                   'for r in rows:\n'
                   "    by_package.setdefault(str(r.get('retrofit_package') or ''), "
                   "[]).append(float(r.get('energy_savings_pct') or 0))\n"
                   'def median(v):\n'
                   '    v = sorted(v); n = len(v); return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2\n'
                   "leader = max(by_package, key=lambda k: median(by_package[k])) if by_package else ''\n"
                   "answer = 'A' if leader == 'Package_E' else 'B'",
  'solution_note': 'Compute the visible older_sealed energy-savings median for each retrofit package.'},
 {'id': 'box_07_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does Package_C have a tighter (smaller) IQR than Package_E in the aggregate view? (A) Yes (B) No (C) '
              'They are equal (D) IQR is not defined for these packages. Answer with the option letter only.',
  'solution_code': 'def _iqr(package):\n'
                   "    vals = sorted(float(r.get('energy_savings_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('retrofit_package')) == package)\n"
                   '    if not vals: return None\n'
                   '    def _q(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _q(0.75) - _q(0.25)\n'
                   "c, e = _iqr('Package_C'), _iqr('Package_E')\n"
                   'if c is None or e is None:\n'
                   "    answer = 'D'\n"
                   'elif c < e:\n'
                   "    answer = 'A'\n"
                   'elif abs(c - e) < 1e-12:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_07_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest energy savings value shown in a boxplot tooltip? '
              'Answer as displayed.',
  'solution_code': "values = [float(r.get('energy_savings_pct') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 2) if values else 0.0',
  'solution_note': 'Compare the visible Max values in boxplot tooltips; no hidden envelope-type attribution is '
                   'required.'},
 {'id': 'box_07_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Does Package_E have a smaller IQR of energy_savings_pct in older_sealed buildings than across all '
              'building types? (A) Yes (B) No (C) They are equal (D) Data unavailable. Answer with the option letter '
              'only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _iqr(envelope=None):\n'
                   "    vals = [float(r.get('energy_savings_pct') or 0) for r in rows if "
                   "str(r.get('retrofit_package') or '') == 'Package_E' and (envelope is None or "
                   "str(r.get('envelope_type') or '') == envelope)]\n"
                   'def _iqr(vals):\n'
                   '    vals = sorted(vals)\n'
                   '    if not vals:\n'
                   '        return None\n'
                   '    def _pct(p):\n'
                   '        k = (len(vals) - 1) * p\n'
                   '        lo, hi = int(k), min(int(k) + 1, len(vals) - 1)\n'
                   '        return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   '    return _pct(0.75) - _pct(0.25)\n'
                   "older, aggregate = _iqr('older_sealed'), _iqr()\n"
                   'if older is None or aggregate is None:\n'
                   "    answer = 'D'\n"
                   'elif older < aggregate:\n'
                   "    answer = 'A'\n"
                   'elif older > aggregate:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Defines reliability as the displayed IQR and compares the named subgroup with the aggregate '
                   'Package_E distribution.'},
 {'id': 'box_07_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What fraction of Package_E's negative savings cases occur in older_sealed buildings? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "negative = [r for r in ds.get('_records', []) if str(r.get('retrofit_package')) == 'Package_E' "
                   "and float(r.get('energy_savings_pct') or 0) < 0]\n"
                   "older = sum(1 for r in negative if str(r.get('envelope_type')) == 'older_sealed')\n"
                   'answer = round(older / len(negative), 4) if negative else 0.0',
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'box_07_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Which named subset has the larger visible maximum value: (A) Package_E (B) Package_C (C) They are '
              'equal. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def maximum(name):\n'
                   "    values = [float(r.get('energy_savings_pct') or 0) for r in records if "
                   "str(r.get('retrofit_package') or '') == name]\n"
                   '    return max(values) if values else 0.0\n'
                   "a, b = maximum('Package_E'), maximum('Package_C')\n"
                   "answer = 'A' if a > b else ('B' if b > a else 'C')",
  'solution_note': 'Compare visible extremes for the two named subsets, rather than requesting an exact distribution '
                   'statistic.'},
 {'id': 'box_07_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is the scenario mode 'optional_event_perturbation' active in this dataset? (A) Yes (B) No (C) Cannot "
              'be determined from metadata (D) Only during certain months. Answer with the option letter only.',
  'solution_code': "mode = ds['scenario_mode']\n"
                   "if mode == 'optional_event_perturbation':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: the event causes additional negative outliers for Package_E in older_sealed during months '
                   '12-15, worsening the tail risk not visible in aggregate.'},
 {'id': 'box_07_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the aggregate view, Package_E has a higher median than Package_C. In the older_sealed subgroup, '
              'which package has the higher median? (A) Package_E (B) Package_C (C) They are equal (D) Neither has a '
              'defined median. Answer with the option letter only.',
  'solution_code': 'def _median(package):\n'
                   "    vals = sorted(float(r.get('energy_savings_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('retrofit_package')) == package and str(r.get('envelope_type')) == 'older_sealed')\n"
                   '    n = len(vals)\n'
                   '    return (vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2) if n else None\n'
                   "e, c = _median('Package_E'), _median('Package_C')\n"
                   "answer = 'A' if e is not None and c is not None and e > c else ('B' if e is not None and c is "
                   "not None and c > e else ('C' if e is not None and c is not None else 'D'))",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'}]



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _filter_records_scope(records: List[Dict[str, Any]], scope_mode: str) -> List[Dict[str, Any]]:
    if scope_mode == "all":
        return list(records)
    if scope_mode == "older_sealed_only":
        return [r for r in records if str(r.get("envelope_type")) == "older_sealed"]
    return [r for r in records if str(r.get("envelope_type")) != "older_sealed"]


def _value_from_record(r: Dict[str, Any], metric: str) -> Optional[float]:
    if metric == "negative_savings_flag":
        v = r.get("negative_savings_flag")
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        try:
            return 1.0 if float(v) else 0.0
        except (TypeError, ValueError):
            return None
    try:
        fv = float(r.get(metric))
    except (TypeError, ValueError):
        return None
    if fv != fv:
        return None
    return fv


def _extract_aggregate_series_ordered(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    value_key: str,
) -> List[str]:
    fr = data.get("field_roles") or {}
    cat_f = str(fr.get("category") or "retrofit_package")
    ser_f = str(fr.get("series") or DEFAULT_SERIES_FIELD)
    ser_set: set = set()
    for r in records:
        v = _value_from_record(r, value_key)
        if v is None:
            continue
        c = r.get(cat_f)
        s = r.get(ser_f)
        if c is None or s is None:
            continue
        ser_set.add(str(s))
    return [b for b in ENVELOPE_ORDER if b in ser_set]


def _series_names_from_records(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    scope_mode: str,
    metric_mode: str,
) -> List[str]:
    filtered = _filter_records_scope(records, scope_mode)
    return _extract_aggregate_series_ordered(filtered, data, metric_mode)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend key count unchanged; True = visible."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> dict:
    """Build a randomised initial-display config for _show variant (deterministic per stem)."""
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
        if active.get("metric") is not None:
            cfg["metric_field"] = active["metric"]
    scope_m = active.get("scope", "all")
    metric_m = active.get("metric", "energy_savings_pct")
    agg_names = _series_names_from_records(records, data, scope_m, metric_m)
    if agg_names:
        cfg["legend_selected_aggregate"] = _random_legend_hide(agg_names, rng)
    drill_names = list(DRILL_SERIES_ORDER)
    if drill_names:
        cfg["legend_selected_drill"] = _random_legend_hide(drill_names, rng)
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
        "applied_mechanisms": data.get("applied_mechanisms"),
        "title": data.get("title", ""),
        "page_subtitle": data.get("page_subtitle", ""),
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
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("series") or fr.get("group_by_field") or DEFAULT_SERIES_FIELD)
    value_field = str(fr.get("value") or fr.get("value_field") or "energy_savings_pct")
    cat_field = str(fr.get("category") or fr.get("category_field") or "retrofit_package")
    cond_field = str(fr.get("condition") or DEFAULT_SERIES_FIELD)

    group_vals: Dict[str, List[float]] = {}
    package_vals: Dict[str, List[float]] = {}
    older_sealed_pkg_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    flag_counts: Dict[str, int] = {"negative_savings_flag": 0}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(value_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        pk = str(r.get(cat_field, ""))
        if pk:
            package_vals.setdefault(pk, []).append(y)
            if g == "older_sealed":
                older_sealed_pkg_vals.setdefault(pk, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
        if r.get("negative_savings_flag") is True:
            flag_counts["negative_savings_flag"] = flag_counts.get("negative_savings_flag", 0) + 1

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

    def _iqr_width(v: List[float]) -> float:
        if not v:
            return 0.0
        s = sorted(v)
        n = len(s)
        if n == 1:
            return 0.0

        def _quantile(p: float) -> float:
            idx = (n - 1) * p
            lo = int(math.floor(idx))
            hi = int(math.ceil(idx))
            if lo == hi:
                return float(s[lo])
            return float(s[lo] + (s[hi] - s[lo]) * (idx - lo))

        return _quantile(0.75) - _quantile(0.25)

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    package_median_all = {p: _median(v) for p, v in package_vals.items() if v}
    package_iqr_y = {p: _iqr_width(v) for p, v in package_vals.items() if v}
    older_sealed_median_by_package = {p: _median(v) for p, v in older_sealed_pkg_vals.items() if v}

    top_median_package: Optional[str] = None
    second_median_package: Optional[str] = None
    if package_median_all:
        med_order = sorted(package_median_all.keys(), key=lambda k: (-package_median_all[k], str(k)))
        top_median_package = med_order[0]
        second_median_package = med_order[1] if len(med_order) > 1 else med_order[0]

    narrowest_iqr_package: Optional[str] = None
    if package_iqr_y:
        narrowest_iqr_package = sorted(package_iqr_y.keys(), key=lambda k: (package_iqr_y[k], str(k)))[0]

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "raw_field_roles": fr,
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
        "stage_counts": stage_counts,
        "flag_counts": flag_counts,
        "total_records": len(records),
        "package_median_all": package_median_all,
        "package_iqr_y": package_iqr_y,
        "top_median_package": top_median_package,
        "second_median_package": second_median_package,
        "narrowest_iqr_package": narrowest_iqr_package,
        "older_sealed_median_by_package": older_sealed_median_by_package,
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "scenario_mode": data.get("scenario_mode"),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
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

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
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
    ap = argparse.ArgumentParser(
        description=(
            "Generate box_07 HTML + QA JSON from box07_template.html. "
            "Outputs embed echarts_tools.json spec; chart supports hover, click, dataZoom, "
            "logical brush (lineX via x-axis index range), in-context toolbar buttons; "
            "not drag_node."
        )
    )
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
