#!/usr/bin/env python3
"""stacked_area_02: data_json -> stackedarea02_template.html inject -> outputs/dataset (HTML + QA, four files per stem)."""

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
TEMPLATE_NAME = "stackedarea02_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area_02"
THEME_JSON_NAME = "zzz_stacked_area_02_theme.json"
PACKAGE_RE = "zzz_stacked_area_02_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_02_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "referral_channel"
METRIC_OPTIONS: List[str] = ["visit_count", "share_value", "followup_rate"]
VIEW_OPTIONS: List[str] = ["absolute_stacked", "normalized_share", "phase_focused"]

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
QA_POOL: List[Dict[str, Any]] = [{'id': 'stacked_area_02_q01', 'level': 'L0', 'question_type': 'chart_type_identification', 'question': 'What type of chart is displayed? (A) Line chart (B) Stacked area chart (C) Bar chart (D) Scatter plot. Answer with the option letter only.', 'solution_code': "chart_type = pkg.get('chart_type', 'stacked_area')\nif chart_type == 'stacked_area':\n    answer = 'B'\nelif chart_type == 'line':\n    answer = 'A'\nelif chart_type == 'bar':\n    answer = 'C'\nelse:\n    answer = 'D'", 'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification."}, {'id': 'stacked_area_02_q02', 'level': 'L0', 'question_type': 'encoding_channel_lookup', 'question': 'Which field is encoded on the x-axis? (A) referral_channel (B) visit_count (C) week_index (D) program_phase. Answer with the option letter only.', 'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\nif x_field == 'week_index':\n    answer = 'C'\nelif x_field == 'referral_channel':\n    answer = 'A'\nelif x_field == 'visit_count':\n    answer = 'B'\nelse:\n    answer = 'D'", 'solution_note': "The x-axis field is specified as 'week_index' in the raw_field_roles from the seed data."}, {'id': 'stacked_area_02_q03', 'level': 'L1', 'question_type': 'value_retrieval', 'question': 'What is the maximum visit_count observed for the mobile_clinic channel across all weeks? Answer as an integer rounded to the nearest whole number (e.g. 449).', 'solution_code': "max_val = ds['group_max_y']['mobile_clinic']\nanswer = round(max_val)", 'solution_note': 'The group_max_y statistic provides the maximum visit_count per channel; for mobile_clinic it is 449.28, rounded to 449.'}, {'id': 'stacked_area_02_q04', 'level': 'L1', 'question_type': 'proportion_calculation', 'question': 'For employer_screening and school_outreach in weeks 49 through 53 inclusive (ten visible observations), what proportion are in the policy_transition program phase?', 'solution_code': "channels = {'employer_screening', 'school_outreach'}\nsubset = [r for r in ds.get('_records', []) if str(r.get('referral_channel') or '') in channels and 49 <= int(r.get('week_index') or 0) <= 53]\nanswer = round(sum(1 for r in subset if str(r.get('program_phase') or '') == 'policy_transition') / len(subset), 4) if subset else 0.0", 'solution_note': 'Two visible series across five labelled weeks yield exactly ten observations; each axis tooltip shows program_phase.'}, {'id': 'stacked_area_02_q05', 'level': 'L1', 'question_type': 'extremum_identification', 'question': 'What is the minimum visit_count observed for the crisis_walkin channel across all weeks? Answer as an integer rounded to the nearest whole number (e.g. 1498).', 'solution_code': "min_val = ds['group_min_y']['crisis_walkin']\nanswer = round(min_val)", 'solution_note': 'The group_min_y statistic gives the minimum visit_count for crisis_walkin as 1497.63, rounded to 1498.'}, {'id': 'stacked_area_02_q06', 'level': 'L1', 'question_type': 'count_or_existence', 'question': 'From weeks 60 through 80, how many distinct weeks are labelled during_policy_change in the axis tooltip? Answer as an integer.', 'solution_code': "weeks = {int(r.get('week_index') or 0) for r in ds.get('_records', []) if 60 <= int(r.get('week_index') or 0) <= 80 and str(r.get('benefit_policy_stage_label') or '') == 'during_policy_change'}\nanswer = len(weeks)", 'solution_note': 'The visible axis tooltip shows week_index and benefit_policy_stage_label; this no longer relies on hidden event_flag.'}, {'id': 'stacked_area_02_q07', 'level': 'L2', 'question_type': 'window_analysis', 'question': 'For the self_booked series in weeks 1 through 9, what is the median visit_count? Answer rounded to 2 decimal places.', 'solution_code': "vals = sorted(float(r.get('visit_count') or 0) for r in ds.get('_records', []) if str(r.get('referral_channel') or '') == 'self_booked' and 1 <= int(r.get('week_index') or 0) <= 9)\nanswer = round(vals[len(vals) // 2], 2) if vals else 0.0", 'solution_note': 'The nine labelled weeks provide an odd-sized, tooltip-visible median window.'}, {'id': 'stacked_area_02_q08', 'level': 'L2', 'question_type': 'trend_direction', 'question': 'For the school_outreach series in weeks 1 through 5, what is the Pearson correlation between week_index and visit_count? Answer rounded to 4 decimal places.', 'solution_code': "subset = [r for r in ds.get('_records', []) if str(r.get('referral_channel') or '') == 'school_outreach' and 1 <= int(r.get('week_index') or 0) <= 5]\nxs = [float(r.get('week_index') or 0) for r in subset]\nys = [float(r.get('visit_count') or 0) for r in subset]\nn = len(xs)\nmx = sum(xs) / n if n else 0.0\nmy = sum(ys) / n if n else 0.0\nnum = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\ndx = sum((x - mx) ** 2 for x in xs) ** 0.5\ndy = sum((y - my) ** 2 for y in ys) ** 0.5\nanswer = round(num / (dx * dy), 4) if dx and dy else 0.0", 'solution_note': 'Five visible week/value pairs supply exactly ten numerical inputs.'}, {'id': 'stacked_area_02_q09', 'level': 'L2', 'question_type': 'outlier_identification', 'question': 'For the teletriage series in weeks 1 through 10, what is the population standard deviation of visit_count? Answer rounded to 2 decimal places.', 'solution_code': "vals = [float(r.get('visit_count') or 0) for r in ds.get('_records', []) if str(r.get('referral_channel') or '') == 'teletriage' and 1 <= int(r.get('week_index') or 0) <= 10]\nn = len(vals)\nmean = sum(vals) / n if n else 0.0\nanswer = round((sum((v - mean) ** 2 for v in vals) / n) ** 0.5, 2) if n else 0.0", 'solution_note': 'The ten named week values are all shown by the axis tooltip; population SD is stated explicitly.'}, {'id': 'stacked_area_02_q10', 'level': 'L2', 'question_type': 'cross_entity_comparison', 'question': 'What is the maximum visible primary plotted value in this stacked-area chart? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)", 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'}, {'id': 'stacked_area_02_q11', 'level': 'L2', 'question_type': 'pattern_synthesis', 'question': 'Which channel shows the most consistent upward trend in visit_count over time based on its Pearson correlation with week_index? (A) employer_screening (B) school_outreach (C) self_booked (D) crisis_walkin. Answer with the option letter only.', 'solution_code': "correlations = ds['subgroup_pearson_r']\nopts = ['employer_screening', 'school_outreach', 'self_booked', 'crisis_walkin']\npositive = {k: correlations[k] for k in opts if correlations.get(k, 0) > 0}\nbest = max(positive, key=positive.get)\nif best == 'employer_screening':\n    answer = 'A'\nelif best == 'school_outreach':\n    answer = 'B'\nelif best == 'self_booked':\n    answer = 'C'\nelse:\n    answer = 'D'", 'solution_note': 'Among the listed channels with positive trend, school_outreach has the highest Pearson correlation.'}, {'id': 'stacked_area_02_q12', 'level': 'L2', 'question_type': 'window_analysis', 'question': 'In the default chart view, what is the largest visit_count value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'visit_count'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed visit_count values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'stacked_area_02_q13', 'level': 'L3', 'question_type': 'claim_verification', 'question': 'Across all referral channels, does crisis_walkin have the lowest mean followup_rate? (A) Yes (B) No (C) Cannot be determined (D) Depends on definition. Answer with the option letter only.', 'solution_code': "means = {}\nfor r in ds.get('_records', []):\n    channel = str(r.get('referral_channel') or '')\n    if channel and r.get('followup_rate') is not None:\n        means.setdefault(channel, []).append(float(r['followup_rate']))\nmeans = {channel: sum(values) / len(values) for channel, values in means.items() if values}\nif not means:\n    answer = 'C'\nelse:\n    lowest = min(means.values())\n    leaders = {channel for channel, value in means.items() if value == lowest}\n    answer = 'A' if leaders == {'crisis_walkin'} else 'B'", 'solution_note': 'The comparison population is explicitly all referral channels, and an exact tie is not misreported as a unique crisis_walkin result.'}, {'id': 'stacked_area_02_q14', 'level': 'L3', 'question_type': 'reversal_detection', 'question': 'In the baseline period (weeks 1-50), employer_screening is the dominant channel. Does it remain dominant in the post_policy period (weeks 101-156)? (A) Yes (B) No (C) Cannot be determined (D) Only in share_value. Answer with the option letter only.', 'solution_code': "channels = {str(r.get('referral_channel') or '') for r in ds.get('_records', []) if r.get('referral_channel')}\ndef leader(lo, hi):\n    totals = {channel: 0.0 for channel in channels}\n    for r in ds.get('_records', []):\n        week = int(r.get('week_index') or 0)\n        channel = str(r.get('referral_channel') or '')\n        if lo <= week <= hi and channel in totals:\n            totals[channel] += float(r.get('visit_count') or 0)\n    return max(totals, key=totals.get) if totals else ''\nbaseline_leader = leader(1, 50)\npost_leader = leader(101, 156)\nanswer = 'A' if baseline_leader == post_leader == 'employer_screening' else ('B' if baseline_leader == 'employer_screening' and post_leader else 'C')", 'solution_note': 'Trap: Employer_screening leads initially, but crisis_walkin overtakes it after week 100, reversing dominance despite the aggregate growth suggesting stability.'}, {'id': 'stacked_area_02_q15', 'level': 'L3', 'question_type': 'masking_effect_discovery', 'question': 'Does school_outreach have a lower visit_count at week 156 than at week 1? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option letter only.', 'solution_code': "records = ds.get('_records', [])\nvalues = {int(float(r.get('week_index') or 0)): float(r.get('visit_count') or 0) for r in records if str(r.get('referral_channel') or '') == 'school_outreach' and int(float(r.get('week_index') or 0)) in {1, 156}}\na, b = values.get(1), values.get(156)\nanswer = 'D' if a is None or b is None else ('A' if b < a else ('B' if b > a else 'C'))", 'solution_note': 'Compare the two visible school_outreach visit_count values at weeks 1 and 156.'}, {'id': 'stacked_area_02_q16', 'level': 'L3', 'question_type': 'structural_trap', 'question': 'Using the least-squares slope over all weeks, does the combined weekly share of employer_screening and school_outreach have a negative trend? (A) True (B) False (C) Cannot be determined (D) Increases then decreases. Answer with the option letter only.', 'solution_code': "records = ds.get('_records', [])\nweeks = sorted({int(r.get('week_index') or 0) for r in records})\npoints = []\nfor week in weeks:\n    rows = [r for r in records if int(r.get('week_index') or 0) == week and r.get('visit_count') is not None]\n    total = sum(float(r['visit_count']) for r in rows)\n    if total:\n        preventive = sum(float(r['visit_count']) for r in rows if str(r.get('referral_channel') or '') in {'employer_screening', 'school_outreach'})\n        points.append((week, preventive / total))\nif len(points) < 2:\n    answer = 'C'\nelse:\n    xs, ys = [p[0] for p in points], [p[1] for p in points]\n    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)\n    den = sum((x - mx) ** 2 for x in xs)\n    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else None\n    answer = 'A' if slope is not None and slope < 0 else 'B'", 'solution_note': 'Trend is explicitly the least-squares slope across the complete weekly-share sequence, not a comparison of two pooled windows.'}, {'id': 'stacked_area_02_q17', 'level': 'L3', 'question_type': 'multi_step_derivation', 'question': 'In the default chart view, what is the largest visit_count value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'visit_count'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed visit_count values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'stacked_area_02_q18', 'level': 'L3', 'question_type': 'multi_step_derivation', 'question': 'For the crisis_walkin series in weeks 1 through 5, what is the Pearson correlation between week_index and visit_count? Answer rounded to 4 decimal places.', 'solution_code': "subset = [r for r in ds.get('_records', []) if str(r.get('referral_channel') or '') == 'crisis_walkin' and 1 <= int(r.get('week_index') or 0) <= 5]\nxs = [float(r.get('week_index') or 0) for r in subset]\nys = [float(r.get('visit_count') or 0) for r in subset]\nn = len(xs)\nmx = sum(xs) / n if n else 0.0\nmy = sum(ys) / n if n else 0.0\nnum = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\ndx = sum((x - mx) ** 2 for x in xs) ** 0.5\ndy = sum((y - my) ** 2 for y in ys) ** 0.5\nanswer = round(num / (dx * dy), 4) if dx and dy else 0.0", 'solution_note': 'This replaces the full-dataset aggregate with five visible week/value pairs.'}, {'id': 'stacked_area_02_q19', 'level': 'L3', 'question_type': 'claim_verification', 'question': 'The policy change during weeks 65-78 improved access uniformly across all channels, as total visits peaked then. Is this accurate? (A) Yes (B) No (C) Only for crisis channels (D) Temporary improvement. Answer with the option letter only.', 'solution_code': "records = ds.get('_records', [])\nchannels = {str(r.get('referral_channel') or '') for r in records if r.get('referral_channel')}\ndef mean(channel, lo, hi):\n    values = [float(r.get('visit_count') or 0) for r in records if str(r.get('referral_channel')) == channel and lo <= int(r.get('week_index') or 0) <= hi]\n    return sum(values) / len(values) if values else None\nchanges = []\nfor channel in channels:\n    baseline = mean(channel, 50, 64)\n    event = mean(channel, 65, 78)\n    if baseline is not None and event is not None:\n        changes.append(event - baseline)\nanswer = 'A' if changes and all(change > 0 for change in changes) else ('B' if changes else 'C')", 'solution_note': 'Trap: The peak in total visits during the policy window is misleading; it reflects a surge in crisis_walkin offsetting declines in scheduled channels, not uniform improvement.'}, {'id': 'stacked_area_02_q20', 'level': 'L3', 'question_type': 'reversal_detection', 'question': "From week 1 to week 5, is school_outreach's absolute change in followup_rate smaller than crisis_walkin's? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option letter only.", 'solution_code': "records = ds.get('_records', [])\nvalues = {(str(r.get('referral_channel') or ''), int(float(r.get('week_index') or 0))): float(r.get('followup_rate') or 0) for r in records if str(r.get('referral_channel') or '') in {'school_outreach', 'crisis_walkin'} and int(float(r.get('week_index') or 0)) in {1, 5}}\nkeys = [('school_outreach', 1), ('school_outreach', 5), ('crisis_walkin', 1), ('crisis_walkin', 5)]\nif not all(key in values for key in keys):\n    answer = 'D'\nelse:\n    school_change = abs(values[('school_outreach', 5)] - values[('school_outreach', 1)])\n    crisis_change = abs(values[('crisis_walkin', 5)] - values[('crisis_walkin', 1)])\n    answer = 'A' if school_change < crisis_change else ('B' if school_change > crisis_change else 'C')", 'solution_note': 'Compare the four visible followup_rate values for the two named channels at weeks 1 and 5.'}]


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
    if data.get("title"):
        return str(data["title"])
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    sid = str(data.get("seed_id") or "")
    return f"Stacked Area ({THEME_SLUG}) {sid}".strip()


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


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


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _infer_stage_field(records: List[Dict[str, Any]], fr: Dict[str, Any]) -> str:
    hinted = str(fr.get("stage_field") or fr.get("condition") or fr.get("phase_field") or "")
    if hinted and records and hinted in records[0]:
        return hinted
    for key in ("program_phase", "phase_label", "benefit_policy_stage"):
        if records and key in records[0]:
            return key
    return "program_phase"


def _as_week_int(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        if isinstance(val, (int, float)):
            return int(val)
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return None


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "week_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or GROUP_FIELD)
    y_fields = fr.get("y_axis_fields") or []
    y_field = str(y_fields[0] if y_fields else fr.get("y_axis_field") or "visit_count")

    stage_field = _infer_stage_field(records, fr)

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    flag_counts: Dict[str, int] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        stage = str(r.get(stage_field, "") or "")
        if stage:
            stage_counts[stage] = stage_counts.get(stage, 0) + 1
        if "event_flag" in r and r.get("event_flag"):
            flag_counts["event_flag"] = flag_counts.get("event_flag", 0) + 1

    flag_counts.setdefault("event_flag", 0)
    all_group_keys = sorted(k for k in group_vals if k)

    def _has_weeks_in_range(lo: int, hi: int) -> bool:
        for r in records:
            wi = _as_week_int(r.get(x_field))
            if wi is not None and lo <= wi <= hi:
                return True
        return False

    weeks_event: set[Any] = set()
    for r in records:
        if r.get("event_flag"):
            v = r.get(x_field)
            if v is not None:
                weeks_event.add(v)
    weeks_with_event_flag_true = len(weeks_event)

    week_totals: Dict[Any, float] = {}
    for r in records:
        wk = r.get(x_field)
        y = float(r.get(y_field) or 0)
        week_totals[wk] = week_totals.get(wk, 0.0) + y

    def _median(v: List[float]) -> float:
        s = sorted(v)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std_pop(v: List[float]) -> float:
        if not v:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))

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

    sorted_chans_mean = sorted((g for g in group_mean if g), key=lambda g: group_mean[g])
    bottom4_dyn = (
        frozenset(sorted_chans_mean[:4]) if len(sorted_chans_mean) >= 4 else frozenset(sorted_chans_mean)
    )
    def _weekly_sum_channel(chan: str, week: int) -> float:
        return sum(
            float(r.get(y_field) or 0)
            for r in records
            if str(r.get(group_field, "") or "") == chan and _as_week_int(r.get(x_field)) == week
        )

    bottom_four_lt_8pct_weeks_1_8 = 0
    for wk, tot in week_totals.items():
        wi = _as_week_int(wk)
        if wi is None or not (1 <= wi <= 8):
            continue
        if tot <= 0:
            continue
        b = sum(
            float(r.get(y_field) or 0)
            for r in records
            if r.get(x_field) == wk and str(r.get(group_field, "") or "") in bottom4_dyn
        )
        if b / tot < 0.08:
            bottom_four_lt_8pct_weeks_1_8 += 1

    subgroup_pearson_r: Dict[str, float] = {}
    subgroup_pearson_r_raw: Dict[str, float] = {}
    for g in group_vals:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r[y_field]) for r in records if str(r.get(group_field)) == g]
        pr = _pearson_r(xs, ys)
        subgroup_pearson_r_raw[g] = pr
        subgroup_pearson_r[g] = round(pr, 4)

    all_xs = [float(r[x_field]) for r in records]
    all_ys = [float(r[y_field]) for r in records]
    aggregate_xy_r = round(_pearson_r(all_xs, all_ys), 4)

    grp_max_y = {g: max(v) for g, v in group_vals.items() if v}

    top_mean_ch = sorted(group_mean, key=lambda g: (-group_mean[g], g))[0] if group_mean else ""
    q07_weekly_sums = (
        [_weekly_sum_channel(top_mean_ch, w) for w in range(1, 7)] if top_mean_ch else []
    )
    mean_top_mean_ch_weeks_1_6 = (
        round(sum(q07_weekly_sums) / len(q07_weekly_sums), 4) if q07_weekly_sums else 0.0
    )

    low_mean_ch = sorted(group_mean, key=lambda g: (group_mean[g], g))[0] if group_mean else ""
    q08_xs = [float(w) for w in range(1, 7)]
    q08_ys = (
        [_weekly_sum_channel(low_mean_ch, w) for w in range(1, 7)] if low_mean_ch else [0.0] * 6
    )
    pearson_low_mean_ch_weeks_1_6 = round(_pearson_r(q08_xs, q08_ys), 4)

    if grp_max_y:
        _mx_weekly = max(grp_max_y.values())
        hi_max_ch = min(g for g in grp_max_y if abs(grp_max_y[g] - _mx_weekly) < 1e-9)
    else:
        hi_max_ch = ""
    q09_scoped_vals = (
        [_weekly_sum_channel(hi_max_ch, w) for w in range(1, 7)] if hi_max_ch else []
    )
    std_hi_max_ch_weeks_1_6 = round(_std_pop(q09_scoped_vals), 4)

    spread_channel_weekly_maxima = (
        round(max(grp_max_y.values()) - min(grp_max_y.values())) if grp_max_y else 0
    )

    ranked_by_mean = sorted(group_mean.keys(), key=lambda g: (-group_mean[g], g)) if group_mean else []
    quartet_m = ranked_by_mean[:4]
    if quartet_m:
        best_p = sorted(
            quartet_m,
            key=lambda g: (-subgroup_pearson_r_raw.get(g, float("-inf")), g),
        )[0]
        pos = quartet_m.index(best_p)
        q11_mean_rank_pearson_letter = ["D", "C", "B", "A"][pos] if pos < 4 else "B"
    else:
        q11_mean_rank_pearson_letter = "C"

    wk_tot_x: List[float] = []
    wk_tot_y: List[float] = []
    for w in range(1, 7):
        tw = sum(
            float(r.get(y_field) or 0)
            for r in records
            if _as_week_int(r.get(x_field)) == w
        )
        wk_tot_x.append(float(w))
        wk_tot_y.append(tw)
    aggregate_stack_total_pearson_weeks_1_6 = round(_pearson_r(wk_tot_x, wk_tot_y), 4)

    def _sum_y_by_channel_week_range(lo: int, hi: int) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for r in records:
            wi = _as_week_int(r.get(x_field))
            if wi is None or not (lo <= wi <= hi):
                continue
            g = str(r.get(group_field, "") or "")
            if not g:
                continue
            out[g] = out.get(g, 0.0) + float(r.get(y_field) or 0)
        return out

    policy_window_sums = _sum_y_by_channel_week_range(65, 78)
    q12_slots_sorted = sorted(all_group_keys)[:4]
    if len(q12_slots_sorted) < 4:
        q12_policy_window_alphabetical_slot_letter = "C"
    else:
        q12_window_max = max((policy_window_sums.get(k, 0.0) for k in q12_slots_sorted), default=0.0)
        q12_tied_at_max = [
            k
            for k in q12_slots_sorted
            if abs(policy_window_sums.get(k, 0.0) - q12_window_max) < 1e-9
        ]
        best_q12 = sorted(q12_tied_at_max)[0] if q12_tied_at_max else q12_slots_sorted[0]
        q12_policy_window_alphabetical_slot_letter = chr(ord("A") + q12_slots_sorted.index(best_q12))

    early_sums = _sum_y_by_channel_week_range(1, 50)
    late_sums = _sum_y_by_channel_week_range(101, 156)
    if all_group_keys and early_sums and late_sums:
        e_top = max(early_sums.values()) if early_sums else 0.0
        l_top = max(late_sums.values()) if late_sums else 0.0
        e_dom = sorted(
            [g for g in all_group_keys if abs(early_sums.get(g, 0.0) - e_top) < 1e-6],
            key=lambda g: (-early_sums.get(g, 0.0), g),
        )[0]
        l_dom = sorted(
            [g for g in all_group_keys if abs(late_sums.get(g, 0.0) - l_top) < 1e-6],
            key=lambda g: (-late_sums.get(g, 0.0), g),
        )[0]
        e_ntie = sum(1 for g in all_group_keys if abs(early_sums.get(g, 0.0) - e_top) < 1e-6)
        l_ntie = sum(1 for g in all_group_keys if abs(late_sums.get(g, 0.0) - l_top) < 1e-6)
        if e_ntie > 1 or l_ntie > 1:
            q14_baseline_late_dominant_letter = "D"
        elif e_dom == l_dom:
            q14_baseline_late_dominant_letter = "A"
        else:
            q14_baseline_late_dominant_letter = "B"
    else:
        q14_baseline_late_dominant_letter = "C"

    channels_with_vals = [g for g, v in group_vals.items() if v]
    all_channels_positive_visit_trend = bool(channels_with_vals) and all(
        subgroup_pearson_r_raw.get(g, 0.0) > 0.0 for g in channels_with_vals
    )
    if not channels_with_vals:
        q15_all_positive_trend_letter = "C"
    elif all_channels_positive_visit_trend:
        q15_all_positive_trend_letter = "A"
    elif all(abs(subgroup_pearson_r_raw.get(g, 0.0)) < 1e-15 for g in channels_with_vals):
        q15_all_positive_trend_letter = "D"
    else:
        q15_all_positive_trend_letter = "B"

    top2_mean_chans = sorted(group_mean.keys(), key=lambda g: (-group_mean[g], g))[
        : min(2, len(group_mean))
    ]
    pair_sum_by_week: Dict[Any, float] = {}
    for r in records:
        wk = r.get(x_field)
        g = str(r.get(group_field, "") or "")
        if g in top2_mean_chans:
            pair_sum_by_week[wk] = pair_sum_by_week.get(wk, 0.0) + float(r.get(y_field) or 0)

    week_keys_for_share = sorted(
        (wk for wk in week_totals if week_totals.get(wk, 0) > 0),
        key=lambda w: (_as_week_int(w) if _as_week_int(w) is not None else 10**9),
    )
    share_xs: List[float] = []
    share_ys: List[float] = []
    for wk in week_keys_for_share:
        tot_w = week_totals.get(wk, 0.0)
        if tot_w <= 0:
            continue
        wx = _as_week_int(wk)
        if wx is None:
            continue
        share_xs.append(float(wx))
        share_ys.append(pair_sum_by_week.get(wk, 0.0) / tot_w)
    if len(share_xs) >= 2 and len(share_xs) == len(share_ys):
        combined_preventive_share_week_r = round(_pearson_r(share_xs, share_ys), 4)
    else:
        combined_preventive_share_week_r = 0.0
    q16_combined_preventive_share_decreasing = combined_preventive_share_week_r < 0.0
    if len(share_xs) < 2:
        q16_share_trend_letter = "C"
    elif q16_combined_preventive_share_decreasing:
        q16_share_trend_letter = "A"
    elif abs(combined_preventive_share_week_r) < 1e-12:
        q16_share_trend_letter = "D"
    else:
        q16_share_trend_letter = "B"

    followup_vals: Dict[str, List[float]] = {}
    for r in records:
        if "followup_rate" not in r:
            continue
        g = str(r.get(group_field, "") or "")
        if not g:
            continue
        try:
            followup_vals.setdefault(g, []).append(float(r.get("followup_rate") or 0))
        except (TypeError, ValueError):
            continue
    group_mean_followup_rate = {g: sum(v) / len(v) for g, v in followup_vals.items() if v}
    group_std_followup_rate = {g: _std_pop(v) for g, v in followup_vals.items() if v}

    gm_y = group_mean
    gf_m = group_mean_followup_rate
    common_keys = sorted(set(gm_y.keys()) & set(gf_m.keys()) - {""})
    if len(common_keys) < 2:
        q13_low_vis_low_fu_letter = "C"
    else:
        low_v_ch = min(common_keys, key=lambda g: (gm_y[g], g))
        low_f_ch = min(common_keys, key=lambda g: (gf_m[g], g))
        min_vis = gm_y[low_v_ch]
        min_fu = gf_m[low_f_ch]
        vis_ties = sum(1 for g in common_keys if abs(gm_y[g] - min_vis) < 1e-9)
        fu_ties = sum(1 for g in common_keys if abs(gf_m[g] - min_fu) < 1e-9)
        if vis_ties > 1 or fu_ties > 1:
            q13_low_vis_low_fu_letter = "D"
        elif low_v_ch == low_f_ch:
            q13_low_vis_low_fu_letter = "A"
        else:
            q13_low_vis_low_fu_letter = "B"

    pre_policy_sums = _sum_y_by_channel_week_range(51, 64)
    during_policy_sums = _sum_y_by_channel_week_range(65, 78)
    chans_nonempty = [g for g in group_vals if g]
    if chans_nonempty and during_policy_sums:
        uniform_access_improve_policy_window = all(
            during_policy_sums.get(g, 0.0) > pre_policy_sums.get(g, 0.0) for g in chans_nonempty
        )
    else:
        uniform_access_improve_policy_window = False

    q19_windows_ok = _has_weeks_in_range(51, 64) and _has_weeks_in_range(65, 78)
    if not chans_nonempty or not q19_windows_ok:
        q19_uniform_access_letter = "C"
    else:
        improved_ct = sum(
            1
            for g in chans_nonempty
            if during_policy_sums.get(g, 0.0) > pre_policy_sums.get(g, 0.0)
        )
        if improved_ct == len(chans_nonempty):
            q19_uniform_access_letter = "A"
        elif improved_ct == 0:
            q19_uniform_access_letter = "D"
        else:
            q19_uniform_access_letter = "B"

    gs_std = {k: v for k, v in group_std_followup_rate.items() if v is not None}
    if len(gs_std) < 2:
        q20_followup_std_uniqueness_letter = "C"
    else:
        min_std = min(gs_std.values())
        n_at_min = sum(1 for v in gs_std.values() if abs(v - min_std) < 1e-12)
        if n_at_min == len(gs_std):
            q20_followup_std_uniqueness_letter = "D"
        elif n_at_min == 1:
            q20_followup_std_uniqueness_letter = "A"
        else:
            q20_followup_std_uniqueness_letter = "B"

    raw_field_roles: Dict[str, Any] = dict(fr)
    raw_field_roles["x_axis_field"] = x_field
    raw_field_roles["group_by_field"] = group_field

    multi_y: Dict[str, Any] = {
        y_field: {
            "group_mean": dict(group_mean),
        }
    }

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
        "group_std_y": {g: _std_pop(v) for g, v in group_vals.items()},
        "group_rank_by_mean_y_asc": rank_asc,
        "group_rank_by_mean_y_desc": rank_desc,
        "stage_counts": stage_counts,
        "flag_counts": flag_counts,
        "weeks_with_event_flag_true": weeks_with_event_flag_true,
        "bottom_four_lt_8pct_weeks_1_8": bottom_four_lt_8pct_weeks_1_8,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "subgroup_pearson_r": subgroup_pearson_r,
        "aggregate_xy_r": aggregate_xy_r,
        "aggregate_stack_total_pearson_weeks_1_6": aggregate_stack_total_pearson_weeks_1_6,
        "mean_top_mean_ch_weeks_1_6": mean_top_mean_ch_weeks_1_6,
        "pearson_low_mean_ch_weeks_1_6": pearson_low_mean_ch_weeks_1_6,
        "std_hi_max_ch_weeks_1_6": std_hi_max_ch_weeks_1_6,
        "spread_channel_weekly_maxima": spread_channel_weekly_maxima,
        "q11_mean_rank_pearson_letter": q11_mean_rank_pearson_letter,
        "multi_y_stats": multi_y,
        "group_mean_followup_rate": group_mean_followup_rate,
        "group_std_followup_rate": group_std_followup_rate,
        "q12_policy_window_alphabetical_slot_letter": q12_policy_window_alphabetical_slot_letter,
        "q14_baseline_late_dominant_letter": q14_baseline_late_dominant_letter,
        "all_channels_positive_visit_trend": all_channels_positive_visit_trend,
        "q15_all_positive_trend_letter": q15_all_positive_trend_letter,
        "q16_combined_preventive_share_decreasing": q16_combined_preventive_share_decreasing,
        "combined_preventive_share_week_r": combined_preventive_share_week_r,
        "q16_share_trend_letter": q16_share_trend_letter,
        "q13_low_vis_low_fu_letter": q13_low_vis_low_fu_letter,
        "uniform_access_improve_policy_window": uniform_access_improve_policy_window,
        "q19_uniform_access_letter": q19_uniform_access_letter,
        "q20_followup_std_uniqueness_letter": q20_followup_std_uniqueness_letter,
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

    n = len(records)
    desc = (
        f"Stacked area: {n} records; metric visit_count / share_value / followup_rate; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}. "
        "Tools: hover, click, zoom_data (slider+inside), brush_data (lineX on week_index), "
        "in_context_click (metric/view buttons); drag_node not supported."
    )

    return {
        "id": data.get("instance_id") or "stacked_area_02_instance",
        "title": title,
        "description": desc,
        "chart_type": "StackedArea",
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


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend dict key count unchanged (= len(names))."""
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

    # Stacked area_02 has x-axis slider + inside dataZoom
    dz_vis_pct = rng.randint(15, 100)
    dz_start = rng.randint(0, 100 - dz_vis_pct)
    dz_end = dz_start + dz_vis_pct
    cfg["data_zoom"] = {"start": dz_start, "end": dz_end, "visible_percent": dz_vis_pct}

    active: Dict[str, str] = {"metric": rng.choice(METRIC_OPTIONS), "view": rng.choice(VIEW_OPTIONS)}
    cfg["active_controls"] = active
    cfg["metric_field"] = active["metric"]

    return cfg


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
        return False, f"no records in {data_path.name}"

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

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        fp.write_text(content, encoding="utf-8")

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
    ap = argparse.ArgumentParser(description="stacked_area_02 data JSON -> HTML + QA (four files per layout)")
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--layout", type=str, default="L01")
    ap.add_argument("--all-layouts", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    tmpl_path = SCRIPT_DIR / TEMPLATE_NAME
    if not tmpl_path.is_file():
        print(f"[error] template missing: {tmpl_path}", file=sys.stderr)
        return 1
    template = tmpl_path.read_text(encoding="utf-8")
    tools_embed = load_echarts_tools_embed()

    files: List[Path] = []
    if args.data_path:
        files = find_data_files(args.data_path.resolve())
    else:
        data_dir = args.data_dir or DEFAULT_DATA_DIR
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(p for p in data_dir.glob("*.json") if _is_instance_data_json(p))
    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]
    out_dir = args.output_dir.resolve()
    print(f"[data] {files[0].parent}")
    print(f"[out]  {out_dir}")
    print("-" * 60)
    ok = 0
    total = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p.resolve(), out_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")
    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
