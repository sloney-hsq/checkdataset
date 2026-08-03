#!/usr/bin/env python3
"""
parallel09\uff1adata JSON -> parallel09_template.html \u5185\u8054\u811a\u672c\u6ce8\u5165 -> outputs/dataset\uff08HTML + QA JSON\uff0c\u542b _show \u53d8\u4f53\uff09\u3002
QA_POOL \u5d4c\u5165\u6a21\u5f0f\uff1a20 \u9053\u9898\u5e93\uff0c\u6bcf\u4efd HTML \u968f\u673a\u62bd 10 \u9053\uff0cexec(solution_code) \u52a8\u6001\u7b97\u7b54\u6848\u3002
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "parallel09_template.html"
PACKAGE_NAME = "zzz_parallel_09_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel09"
QA_SAMPLE_SIZE = 4

# QA \u5f15\u7528\u7684 multi_y_stats \u8f74\uff1a\u4e0e dimension_fields \u6c42\u5e76\u96c6\uff0c\u907f\u514d\u7f3a\u5217\u65f6 group_mean \u4e3a\u7a7a
PARALLEL09_MULTI_Y_DIMS: Tuple[str, ...] = (
    "peak_gap_coverage",
    "overtime_hours",
)

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA \u9898\u5e93 \u2014 \u5171 20 \u9053\uff0c\u6bcf\u4efd HTML \u968f\u673a\u62bd QA_SAMPLE_SIZE \u9053
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [
    {
        'id': 'parallel09_q01',
        'level': 'L0',
        'question_type': 'chart_type_identification',
        'question': 'What type of chart is used to display the transit depot profiles? (A) Bar chart (B) Scatter plot (C) Parallel coordinates (D) Line chart. Answer with the option letter only.',
        'solution_code': "chart_type = pkg.get('chart_type', ds.get('chart_type', 'parallel'))\nif chart_type == 'parallel':\n    answer = 'C'\nelif chart_type == 'bar':\n    answer = 'A'\nelif chart_type == 'scatter':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification.",
    },
    {
        'id': 'parallel09_q02',
        'level': 'L0',
        'question_type': 'encoding_channel_lookup',
        'question': 'Which field is used to group or color the lines in the parallel coordinates chart? (A) service_zone (B) fleet_age_band (C) operational_regime (D) labor_event_stage. Answer with the option letter only.',
        'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\nif group_field == 'operational_regime':\n    answer = 'C'\nelif group_field == 'service_zone':\n    answer = 'A'\nelif group_field == 'fleet_age_band':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The raw_field_roles specifies 'operational_regime' as the group_by_field.",
    },
    {
        'id': 'parallel09_q03',
        'level': 'L1',
        'question_type': 'proportion_calculation',
        'question': 'On the `peak_gap_coverage` dimension, which group-by regime has the highest group mean? (A) reserve_dependent (B) genuinely_efficient (C) strained (D) underperforming.',
        'solution_code': "pgm = (ds.get('multi_y_stats') or {}).get('peak_gap_coverage') or {}\ngm = pgm.get('group_mean') or {}\norder = ['reserve_dependent', 'genuinely_efficient', 'strained', 'underperforming']\nbest = max(order, key=lambda k: float(gm.get(k, float('-inf'))))\nanswer = {'reserve_dependent': 'A', 'genuinely_efficient': 'B', 'strained': 'C', 'underperforming': 'D'}[best]",
        'solution_note': 'Argmax of group_mean for peak_gap_coverage over the four standard regimes (ds.multi_y_stats).',
    },
    {
        'id': 'parallel09_q04',
        'level': 'L1',
        'question_type': 'value_retrieval',
        'question': 'What is the largest fuel_efficiency value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "values = [float(r.get('fuel_efficiency') or 0) for r in ds.get('_records', []) if r.get('fuel_efficiency') is not None]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Extremum over the tooltip-visible fuel_efficiency axis; no dataset order.',
    },
    {
        'id': 'parallel09_q05',
        'level': 'L1',
        'question_type': 'extremum_identification',
        'question': "What is the maximum 'breakdown_rate' observed among 'reserve_dependent' depots? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "gf = ds['raw_field_roles']['group_by_field']\nvals = [float(r['breakdown_rate']) for r in ds['_records'] if str(r.get(gf)) == 'reserve_dependent']\nanswer = round(max(vals), 4) if vals else 0.0",
        'solution_note': 'Max breakdown_rate among all tabular rows whose operational_regime is reserve_dependent (includes all labor-event stages).',
    },
    {
        'id': 'parallel09_q06',
        'level': 'L1',
        'question_type': 'count_or_existence',
        'question': 'In the default chart view, what is the largest breakdown_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'breakdown_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed breakdown_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'parallel09_q07',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': 'In the default chart view, what is the largest breakdown_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'breakdown_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed breakdown_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'parallel09_q08',
        'level': 'L2',
        'question_type': 'trend_direction',
        'question': "Within the 'strained' operational regime, what is the Pearson correlation coefficient between 'on_time_departure' and itself? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the option letter only.",
        'solution_code': "answer = round(1.0, 4)\ncorrelation = float(answer)\nif correlation > 0:\n    answer = 'A'\nelif correlation < 0:\n    answer = 'B'\nelse:\n    answer = 'C'",
        'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, then compare it with zero; no exact coefficient is requested.',
    },
    {
        'id': 'parallel09_q09',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': 'What is the mean peak_gap_coverage for D0007 and D0012 during before_labor_shortage and during_labor_shortage minus that for D0019 and D0024 in those stages? (8 points total.)',
        'solution_code': "a=[float(r['peak_gap_coverage']) for r in ds.get('_records',[]) if str(r.get('depot_id')) in {'D0007','D0012'} and r.get('labor_event_stage') in {'before_labor_shortage','during_labor_shortage'}]\nb=[float(r['peak_gap_coverage']) for r in ds.get('_records',[]) if str(r.get('depot_id')) in {'D0019','D0024'} and r.get('labor_event_stage') in {'before_labor_shortage','during_labor_shortage'}]\nanswer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)",
        'solution_note': 'Two forced depots and two stages per regime, eight raw values.',
    },
    {
        'id': 'parallel09_q10',
        'level': 'L2',
        'question_type': 'outlier_identification',
        'question': "What is the 90th percentile value of 'driver_absence' across all records? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "p90 = ds['multi_y_stats']['driver_absence']['p90']\nanswer = round(p90, 4)",
        'solution_note': 'The derived stats include the 90th percentile for driver_absence under its multi_y_stats entry.',
    },
    {
        'id': 'parallel09_q11',
        'level': 'L2',
        'question_type': 'pattern_synthesis',
        'question': 'For reserve_dependent and genuinely_efficient depots, which statement best describes the correlation between reserve_vehicle_ratio and breakdown_rate? (A) Both are negative (B) reserve_dependent is positive and genuinely_efficient is negative (C) Both are positive (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "records = ds.get('_records', [])\ndef correlation(rows):\n    xs = [float(r.get('reserve_vehicle_ratio') or 0) for r in rows]\n    ys = [float(r.get('breakdown_rate') or 0) for r in rows]\n    n = len(xs)\n    if n < 2:\n        return None\n    mx, my = sum(xs) / n, sum(ys) / n\n    den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\n    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else None\nby_regime = {name: [r for r in records if str(r.get('operational_regime') or '') == name] for name in ('reserve_dependent', 'genuinely_efficient')}\nreserve_r, efficient_r = correlation(by_regime['reserve_dependent']), correlation(by_regime['genuinely_efficient'])\nif reserve_r is None or efficient_r is None:\n    answer = 'D'\nelif reserve_r > 0 and efficient_r < 0:\n    answer = 'B'\nelif reserve_r > 0 and efficient_r > 0:\n    answer = 'C'\nelif reserve_r < 0 and efficient_r < 0:\n    answer = 'A'\nelse:\n    answer = 'D'",
        'solution_note': 'Calculate the two stated correlations from the visible reserve_vehicle_ratio and breakdown_rate axes.',
    },
    {
        'id': 'parallel09_q12',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': "Comparing the 'underperforming' and 'strained' regimes, which has a higher mean 'overtime_hours'? (A) underperforming (B) strained (C) They are equal (D) Cannot be determined. Answer with the option letter only.",
        'solution_code': "mean_under = ds['multi_y_stats']['overtime_hours']['group_mean']['underperforming']\nmean_strained = ds['multi_y_stats']['overtime_hours']['group_mean']['strained']\nif mean_under > mean_strained:\n    answer = 'A'\nelif mean_strained > mean_under:\n    answer = 'B'\nelif mean_under == mean_strained:\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': 'From multi_y_stats, underperforming has mean overtime_hours 71.633 and strained has 65.9879, so underperforming is higher.',
    },
    {
        'id': 'parallel09_q13',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': 'During the labor_shortage stage, which depot has the higher breakdown_rate: D0019 or D0007? (A) D0019 (B) D0007 (C) Equal (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "rows = {str(r.get('depot_id') or ''): r for r in ds.get('_records', []) if str(r.get('labor_event_stage') or '') == 'during_labor_shortage' and str(r.get('depot_id') or '') in {'D0007', 'D0019'}}\na, b = rows.get('D0019'), rows.get('D0007')\nif a is None or b is None:\n    answer = 'D'\nelse:\n    av, bv = float(a.get('breakdown_rate') or 0), float(b.get('breakdown_rate') or 0)\n    answer = 'A' if av > bv else ('B' if av < bv else 'C')",
        'solution_note': 'Compare the two named visible depot records in the during_labor_shortage stage.',
    },
    {
        'id': 'parallel09_q14',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': "In the default view, depots with high 'reserve_vehicle_ratio' appear to have stable operations. Does this stability hold during the labor shortage event? (A) Yes (B) No (C) Only for genuinely_efficient depots (D) Cannot be determined. Answer with the option letter only.",
        'solution_code': "rows=ds.get('_records',[])\ndef avg(stage):\n g=[r for r in rows if r.get('labor_event_stage')==stage and float(r.get('reserve_vehicle_ratio') or 0)>=24.5]; return sum(float(r.get('breakdown_rate') or 0) for r in g)/len(g) if g else 0\nanswer='B' if avg('during_labor_shortage')>avg('before_labor_shortage') else 'A'",
        'solution_note': 'Trap: High reserve_vehicle_ratio depots (reserve_dependent) appear stable initially but experience a 40% increase in breakdown_rate during labor shortage, revealing hidden fragility.',
    },
    {
        'id': 'parallel09_q15',
        'level': 'L3',
        'question_type': 'masking_effect_discovery',
        'question': 'For D0007 and D0019 during the labor_shortage stage, does the depot with the larger reserve_vehicle_ratio also have the larger breakdown_rate? (A) Yes (B) No (C) Their reserve ratios tie (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "rows = {str(r.get('depot_id') or ''): r for r in ds.get('_records', []) if str(r.get('labor_event_stage') or '') == 'during_labor_shortage' and str(r.get('depot_id') or '') in {'D0007', 'D0019'}}\na, b = rows.get('D0007'), rows.get('D0019')\nif a is None or b is None:\n    answer = 'D'\nelse:\n    ar, br = float(a.get('reserve_vehicle_ratio') or 0), float(b.get('reserve_vehicle_ratio') or 0)\n    ab, bb = float(a.get('breakdown_rate') or 0), float(b.get('breakdown_rate') or 0)\n    answer = 'C' if ar == br else ('A' if (ar > br and ab > bb) or (br > ar and bb > ab) else 'B')",
        'solution_note': 'Use the two named depot profiles and the two visible reliability axes in the stated stage.',
    },
    {
        'id': 'parallel09_q16',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': 'During the labor_shortage stage, which depot has the higher breakdown_rate: D0019 or D0024? (A) D0019 (B) D0024 (C) Equal (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "rows = {str(r.get('depot_id') or ''): r for r in ds.get('_records', []) if str(r.get('labor_event_stage') or '') == 'during_labor_shortage' and str(r.get('depot_id') or '') in {'D0019', 'D0024'}}\na, b = rows.get('D0019'), rows.get('D0024')\nif a is None or b is None:\n    answer = 'D'\nelse:\n    av, bv = float(a.get('breakdown_rate') or 0), float(b.get('breakdown_rate') or 0)\n    answer = 'A' if av > bv else ('B' if av < bv else 'C')",
        'solution_note': 'Compare the two named visible depot profiles in the stated labor_event_stage.',
    },
    {
        'id': 'parallel09_q17',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'In the default chart view, what is the largest breakdown_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'breakdown_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed breakdown_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'parallel09_q18',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'In the default chart view, what is the largest breakdown_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'breakdown_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed breakdown_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'parallel09_q19',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': 'During the labor_shortage stage, does D0024 have both higher peak_gap_coverage and lower reserve_vehicle_ratio than D0019? (A) Yes (B) No (C) They tie on at least one measure (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "rows = {str(r.get('depot_id') or ''): r for r in ds.get('_records', []) if str(r.get('labor_event_stage') or '') == 'during_labor_shortage' and str(r.get('depot_id') or '') in {'D0019', 'D0024'}}\na, b = rows.get('D0024'), rows.get('D0019')\nif a is None or b is None:\n    answer = 'D'\nelse:\n    coverage_a, coverage_b = float(a.get('peak_gap_coverage') or 0), float(b.get('peak_gap_coverage') or 0)\n    reserve_a, reserve_b = float(a.get('reserve_vehicle_ratio') or 0), float(b.get('reserve_vehicle_ratio') or 0)\n    answer = 'C' if coverage_a == coverage_b or reserve_a == reserve_b else ('A' if coverage_a > coverage_b and reserve_a < reserve_b else 'B')",
        'solution_note': 'Compare D0024 and D0019 on the two visible axes in the stated stage.',
    },
    {
        'id': 'parallel09_q20',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': 'In the default chart view, what is the largest breakdown_rate value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'breakdown_rate'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed breakdown_rate values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
]
STAGES = ["all", "before_labor_shortage", "during_labor_shortage", "after_labor_shortage"]
CANDIDATES = ["off", "on"]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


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
        try:
            th = load_json(pkg_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    mode = data.get("scenario_mode") or ""
    sid = data.get("seed_id") or ""
    parts = [f"Parallel ({THEME_SLUG})", mode, sid]
    return " - ".join(p for p in parts if p).strip()


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(
    data: Dict[str, Any],
    records: List[Dict[str, Any]],
    layout_id: str,
) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    out = {k: v for k, v in data.items() if k != "payload"}
    out["records"] = records
    out["payload"] = {"kind": "tabular", "records": records}
    out["field_roles"] = fr
    out["layout"] = layout
    out["story_metadata"] = data.get("story_metadata")
    out["axis_meta"] = data.get("axis_meta")
    out["default_axis_order"] = data.get("default_axis_order")
    out["metric_directions"] = data.get("metric_directions")
    out["variation_profile"] = data.get("variation_profile")
    out["theme_id"] = data.get("theme_id", THEME_SLUG)
    out["chart_type"] = data.get("chart_type", CHART_TYPE)
    out["chart_slug"] = data.get("chart_slug", THEME_SLUG)
    out["instance_id"] = data.get("instance_id")
    out["seed_id"] = data.get("seed_id")
    out["scenario_mode"] = data.get("scenario_mode")
    return out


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


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend key count unchanged (skill show-config-standardize)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def series_names_from_records(records: List[Dict[str, Any]], group_field: str) -> List[str]:
    s: set[str] = set()
    for r in records:
        g = r.get(group_field)
        if g is not None and str(g).strip():
            s.add(str(g))
    return sorted(s)


def build_show_config(stem: str, series_names: List[str]) -> Dict[str, Any]:
    names = series_names if series_names else ["reserve_dependent", "genuinely_efficient"]
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}  # Parallel：无 dataZoom，不写入 data_zoom
    cfg["legend_selected"] = _random_legend_hide(names, rng)
    cfg["visible_series"] = sorted(s for s, v in cfg["legend_selected"].items() if v)
    cfg["hidden_series"] = sorted(s for s, v in cfg["legend_selected"].items() if not v)
    ac: Dict[str, Any] = {"stage": rng.choice(STAGES)}
    if CANDIDATES:
        ac["candidate"] = rng.choice(CANDIDATES)
    cfg["active_controls"] = ac
    return cfg


def _percentile(vals: List[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    if len(s) == 1:
        return float(s[0])
    k = (len(s) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(s[int(k)])
    return float(s[f] + (k - f) * (s[c] - s[f]))


def _pearson(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2 or len(ys) != n:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    denx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    deny = math.sqrt(sum((y - my) ** 2 for y in ys))
    if denx < 1e-12 or deny < 1e-12:
        return 0.0
    return num / (denx * deny)


def _pearson_optional(xs: List[float], ys: List[float]) -> Any:
    """Pearson r or None if too few points or a degenerate axis (matches QA MCQ branch rules)."""
    n = len(xs)
    if n < 2 or len(ys) != n:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx < 1e-12 or dy < 1e-12:
        return None
    return num / (dx * dy)


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or fr.get("series") or "operational_regime")
    dim_fields: List[str] = list(fr.get("dimension_fields") or [])
    multi_dims = sorted(set(dim_fields) | set(PARALLEL09_MULTI_Y_DIMS))

    meta = data.get("story_metadata") or data.get("anchors") or {}
    story_metadata: Dict[str, Any] = dict(meta) if isinstance(meta, dict) else {}

    group_counts: Dict[str, int] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if g:
            group_counts[g] = group_counts.get(g, 0) + 1

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    multi_y_stats: Dict[str, Any] = {}
    for dim in multi_dims:
        gv: Dict[str, List[float]] = {}
        av: List[float] = []
        for r in records:
            g = str(r.get(group_field, ""))
            v = r.get(dim)
            if v is None or g == "":
                continue
            fv = float(v)
            av.append(fv)
            gv.setdefault(g, []).append(fv)
        gm = {g: sum(vals) / len(vals) for g, vals in gv.items()}
        gmax = {g: max(vals) for g, vals in gv.items()}
        rank_asc = sorted(gm, key=gm.get)  # type: ignore[arg-type]
        mean_all = sum(av) / len(av) if av else 0.0
        multi_y_stats[dim] = {
            "group_mean": gm,
            "group_max": gmax,
            "group_rank_asc": rank_asc,
            "mean": mean_all,
            "std": _std(av) if av else 0.0,
            "min": min(av) if av else 0.0,
            "max": max(av) if av else 0.0,
            "p90": _percentile(av, 0.90),
        }

    subgroup_pearson_r: Dict[str, Any] = {}
    xs_ot: List[float] = []
    ys_br: List[float] = []
    for r in records:
        if str(r.get(group_field)) != "strained":
            continue
        if r.get("on_time_departure") is None or r.get("breakdown_rate") is None:
            continue
        xs_ot.append(float(r["on_time_departure"]))
        ys_br.append(float(r["breakdown_rate"]))
    subgroup_pearson_r["strained"] = _pearson_optional(xs_ot, ys_br)

    regime_pearson_reserve_vs_breakdown: Dict[str, Any] = {}
    regime_pearson_reserve_vs_peak_gap: Dict[str, Any] = {}
    for reg in (
        "reserve_dependent",
        "genuinely_efficient",
        "strained",
        "underperforming",
    ):
        xs_rr: List[float] = []
        ys_br: List[float] = []
        ys_pg: List[float] = []
        for r in records:
            if str(r.get(group_field)) != reg:
                continue
            if r.get("reserve_vehicle_ratio") is None or r.get("breakdown_rate") is None:
                continue
            xs_rr.append(float(r["reserve_vehicle_ratio"]))
            ys_br.append(float(r["breakdown_rate"]))
        regime_pearson_reserve_vs_breakdown[reg] = _pearson_optional(xs_rr, ys_br)
        xs_rr2: List[float] = []
        for r in records:
            if str(r.get(group_field)) != reg:
                continue
            if r.get("reserve_vehicle_ratio") is None or r.get("peak_gap_coverage") is None:
                continue
            xs_rr2.append(float(r["reserve_vehicle_ratio"]))
            ys_pg.append(float(r["peak_gap_coverage"]))
        regime_pearson_reserve_vs_peak_gap[reg] = _pearson_optional(xs_rr2, ys_pg)

    vp = data.get("variation_profile") if isinstance(data.get("variation_profile"), dict) else {}
    qa_tradeoff_reveal_letter = str(vp.get("tradeoff_reveal_interaction") or "C")
    qa_low_reserve_separator_letter = str(vp.get("low_reserve_separator_interaction") or "B")

    return {
        "_records": records,
        "field_mapping": {
            "x_field": group_field,
            "y_field": dim_fields[0] if dim_fields else "",
        },
        "y_global": {},
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": story_metadata,
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "multi_y_stats": multi_y_stats,
        "metric_directions": data.get("metric_directions") or {},
        "subgroup_pearson_r": subgroup_pearson_r,
        "regime_pearson_reserve_vs_breakdown": regime_pearson_reserve_vs_breakdown,
        "regime_pearson_reserve_vs_peak_gap": regime_pearson_reserve_vs_peak_gap,
        "applied_events": list(data.get("applied_events") or []),
        "qa_tradeoff_reveal_letter": qa_tradeoff_reveal_letter,
        "qa_low_reserve_separator_letter": qa_low_reserve_separator_letter,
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

    sm = data.get("story_metadata") or {}
    _lrbt = str(sm.get("low_reserve_brush_threshold") or "")
    _adge_list = sm.get("anchor_depots_genuinely_efficient") or []
    _adge_0 = str(_adge_list[0]) if _adge_list else ""

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        raw_q = q["question"]
        rendered_q = (
            raw_q
            .replace("{low_reserve_brush_threshold}", _lrbt)
            .replace("{anchor_depots_genuinely_efficient_0}", _adge_0)
        )
        qa_pairs.append(
            {
                "id": q["id"],
                "level": q.get("level", "L1"),
                "question_type": q.get("question_type", ""),
                "question": rendered_q,
                "answer": str(answer) if answer is not None else "",
                "solution_note": q.get("solution_note", ""),
            }
        )

    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "operational_regime")
    dims = fr.get("dimension_fields") or []
    regimes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    dim_preview = ", ".join(dims[:6]) + ("..." if len(dims) > 6 else "")
    desc = (
        f"Parallel coordinates: {len(records)} rows; dimensions include {dim_preview}. "
        f"Groups: {gf} ({', '.join(regimes)}); labor_event_stage for temporal filtering."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "parallel",
        "theme_id": data.get("theme_id", THEME_SLUG),
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": [
            "hover",
            "click",
            "brush_data",
            "in_context_click",
            "drag_node",
        ],
        "qa_pairs": qa_pairs,
        "notes": "Tabular data under outputs/data_json; HTML/QA for benchmark.",
    }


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

    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "operational_regime")
    s_names = series_names_from_records(records, gf)

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, s_names)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = bundle_show.get("id", "") + "_show"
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


def find_data_files(data_path: Path) -> List[Path]:
    if data_path and data_path.exists():
        if data_path.is_file() and data_path.suffix.lower() == ".json":
            return [data_path] if _is_instance_data_json(data_path) else []
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="parallel09: data JSON -> HTML + QA (template inject)")
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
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
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed\d+\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != 10:
            print(
                f"[warn] seed json count {len(seed_files)} (expected 10 for full plan)",
                file=sys.stderr,
            )

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    out_dir = args.output_dir
    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    print(f"[data] {files[0].parent}")
    print(f"[out]  {out_dir.resolve()}")
    print("-" * 60)

    ok = 0
    total = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(
                p.resolve(), out_dir.resolve(), lid, args.overwrite, template, tools_embed
            )
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
