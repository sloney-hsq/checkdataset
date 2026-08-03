#!/usr/bin/env python3
"""stacked_area_01: data_json -> template inject -> outputs/dataset (HTML + QA, four files incl. _show)."""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "stacked_area_01_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area_01"
THEME_JSON_NAME = "zzz_stacked_area_01_theme.json"
PACKAGE_RE = "zzz_stacked_area_01_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_01_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "generation_source"
METRIC_OPTIONS: List[str] = ["megawatt_hours", "share_value", "reserve_margin"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "phase_focused"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA \u9898\u5e93 \u2014 \u5171 20 \u9053\uff0c\u6bcf\u4efd HTML \u968f\u673a\u62bd QA_SAMPLE_SIZE \u9053
# solution_code \u5728\u8fd0\u884c\u65f6\u7531 eval_solution_code() \u6267\u884c\uff0c\u4e0a\u4e0b\u6587\u53d8\u91cf\u4e3a ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [
    {
        'id': 'stacked_area_01_q01',
        'level': 'L0',
        'question_type': 'chart_type_identification',
        'question': 'What type of chart is displayed? (A) Line chart (B) Bar chart (C) Stacked area chart (D) Scatter plot. Answer with the option letter only.',
        'solution_code': "chart_type = pkg['chart_type']\nif chart_type == 'stacked_area':\n    answer = 'C'\nelif chart_type == 'line':\n    answer = 'A'\nelif chart_type == 'bar':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification.",
    },
    {
        'id': 'stacked_area_01_q02',
        'level': 'L0',
        'question_type': 'encoding_channel_lookup',
        'question': 'Which field is encoded on the x-axis? (A) generation_source (B) megawatt_hours (C) day_index (D) share_value. Answer with the option letter only.',
        'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\nif x_field == 'day_index':\n    answer = 'C'\nelif x_field == 'generation_source':\n    answer = 'A'\nelif x_field == 'megawatt_hours':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The x-axis field is specified as 'day_index' in the raw_field_roles from the seed data.",
    },
    {
        'id': 'stacked_area_01_q03',
        'level': 'L1',
        'question_type': 'value_retrieval',
        'question': 'For coal_baseload on day_index 1 through 8, what is the mean megawatt_hours?',
        'solution_code': "rows = [r for r in ds.get('_records', []) if r.get('generation_source') == 'coal_baseload' and 1 <= int(float(r.get('day_index') or 0)) <= 8]\nvalues = [float(r.get('megawatt_hours') or 0) for r in sorted(rows, key=lambda r: int(float(r.get('day_index') or 0)))[:8]]\nanswer = round(sum(values) / len(values) if values else 0.0, 4)",
        'solution_note': 'Mean megawatt_hours from the eight coal_baseload raw tooltip records for day_index 1 through 8.',
    },
    {
        'id': 'stacked_area_01_q04',
        'level': 'L1',
        'question_type': 'extremum_identification',
        'question': 'What is the maximum megawatt_hours value recorded for any source on any day? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 4)",
        'solution_note': 'Uses the global maximum megawatt_hours value from derived stats.',
    },
    {
        'id': 'stacked_area_01_q05',
        'level': 'L1',
        'question_type': 'proportion_calculation',
        'question': 'Is the total stacked height (sum of megawatt_hours across all series) at day_index 10 greater than at day_index 20? (A) Yes (B) No (C) Equal (D) Cannot determine',
        'solution_code': "gf = str(ds['raw_field_roles'].get('group_by_field') or 'generation_source')\nxf = str(ds['raw_field_roles'].get('x_axis_field') or 'day_index')\n\ndef _sum_day(d: int) -> float:\n    s = 0.0\n    for r in (ds.get('_records') or []):\n        if 'megawatt_hours' not in r:\n            continue\n        di = int(float(r.get(xf) or r.get('day_index') or 0))\n        if di == d:\n            s += float(r.get('megawatt_hours') or 0)\n    return s\n\na, b = _sum_day(10), _sum_day(20)\nif a == 0.0 and b == 0.0:\n    answer = 'D'\nelif a > b:\n    answer = 'A'\nelif a < b:\n    answer = 'B'\nelse:\n    answer = 'C'",
        'solution_note': 'Compare summed megawatt_hours across all series at two x positions; D if both totals are zero.',
    },
    {
        'id': 'stacked_area_01_q06',
        'level': 'L1',
        'question_type': 'rank_query',
        'question': 'What is the rank of hydro_reserve by mean megawatt_hours among all sources, where rank 1 is highest? Answer as an integer.',
        'solution_code': "rank_list = ds['group_rank_by_mean_y_desc']\nrank = rank_list.index('hydro_reserve') + 1\nanswer = rank",
        'solution_note': "Finds hydro_reserve's position in the descending mean megawatt_hours ranking list.",
    },
    {
        'id': 'stacked_area_01_q07',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': 'For hydro_reserve from day_index 300 through 307 inclusive, what is the mean share_value? Answer to four decimal places.',
        'solution_code': "values = [round(float(r.get('share_value') or 0), 2) for r in ds.get('_records', []) if r.get('generation_source') == 'hydro_reserve' and 300 <= int(float(r.get('day_index') or 0)) <= 307]\nanswer = round(sum(values) / len(values) if values else 0.0, 4)",
        'solution_note': 'Mean of the eight hydro_reserve share_value values, each rounded to the two decimals displayed by the tooltip, at day_index 300 through 307.',
    },
    {
        'id': 'stacked_area_01_q08',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': 'For day_index 300 through 303 inclusive, add the share_value values for gas_peaker and imported_power each day. What is the mean of those four daily combined shares? Answer to four decimal places.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if r.get('generation_source') in {'gas_peaker', 'imported_power'} and 300 <= int(float(r.get('day_index') or 0)) <= 303]\ncombined = [sum(round(float(r.get('share_value') or 0), 2) for r in rows if int(float(r.get('day_index') or 0)) == day) for day in range(300, 304)]\nanswer = round(sum(combined) / len(combined) if combined else 0.0, 4)",
        'solution_note': 'Uses eight visible tooltip values, rounded to their displayed two decimals: gas_peaker and imported_power share_value for day_index 300 through 303.',
    },
    {
        'id': 'stacked_area_01_q09',
        'level': 'L2',
        'question_type': 'trend_direction',
        'question': 'For the hydro_reserve series at day_index values 1 through 5 inclusive, what is the Pearson correlation coefficient between day_index and megawatt_hours? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "records = ds.get('_records', [])\nfr = ds.get('raw_field_roles') or {}\ngroup_field = fr.get('group_by_field') or fr.get('group') or ''\nrows = [r for r in records if (not group_field or str(r.get(group_field) or '') == 'hydro_reserve') and 1 <= int(float(r.get('day_index') or 0)) <= 5]\nxs = [float(r.get('day_index') or 0) for r in rows]\nys = [float(r.get('megawatt_hours') or 0) for r in rows]\nmx = sum(xs) / len(xs) if xs else 0.0\nmy = sum(ys) / len(ys) if ys else 0.0\nden = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5\nanswer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0",
        'solution_note': 'Use exactly the five named day_index points 1?5 in the hydro_reserve series.',
    },
    {
        'id': 'stacked_area_01_q10',
        'level': 'L2',
        'question_type': 'outlier_identification',
        'question': 'In the default chart view, what is the largest megawatt_hours value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'megawatt_hours'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed megawatt_hours values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'stacked_area_01_q11',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': 'During the drought window (days 300-420), which source has the highest mean megawatt_hours? (A) coal_baseload (B) hydro_reserve (C) gas_peaker (D) imported_power. Answer with the option letter only.',
        'solution_code': "options = ['coal_baseload', 'hydro_reserve', 'gas_peaker', 'imported_power']\nmeans = {}\nfor source in options:\n    values = [float(r.get('megawatt_hours') or 0) for r in ds.get('_records', []) if str(r.get('generation_source')) == source and 300 <= int(r.get('day_index') or 0) <= 420]\n    if values:\n        means[source] = sum(values) / len(values)\nleader = max(means, key=means.get) if means else ''\nanswer = {'coal_baseload': 'A', 'hydro_reserve': 'B', 'gas_peaker': 'C', 'imported_power': 'D'}.get(leader, 'D')",
        'solution_note': 'Although hydro drops during drought, coal_baseload remains the highest contributor as it is less affected by drought conditions.',
    },
    {
        'id': 'stacked_area_01_q12',
        'level': 'L2',
        'question_type': 'pattern_synthesis',
        'question': 'Which source shows the most negative correlation between day_index and megawatt_hours? (A) solar (B) wind (C) hydro_reserve (D) coal_baseload. Answer with the option letter only.',
        'solution_code': "corrs = ds['subgroup_pearson_r']\nmost_negative = min(corrs, key=corrs.get)\nif most_negative == 'hydro_reserve':\n    answer = 'C'\nelif most_negative == 'coal_baseload':\n    answer = 'D'\nelif most_negative == 'solar':\n    answer = 'A'\nelse:\n    answer = 'B'",
        'solution_note': 'Identifies the source with the smallest (most negative) Pearson correlation coefficient over time.',
    },
    {
        'id': 'stacked_area_01_q13',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "The title states 'Stable Grid Load Concealing a Risky Fuel Mix Flip'. Does the absolute megawatt_hours view alone confirm this risky flip? (A) Yes (B) No (C) Cannot be determined (D) Only partially. Answer with the option letter only.",
        'solution_code': "rows=ds.get('_records',[])\ndef total(d): return sum(float(r.get('megawatt_hours') or 0) for r in rows if int(float(r.get('day_index') or 0))==d)\ndef share(d):\n t=total(d); h=sum(float(r.get('megawatt_hours') or 0) for r in rows if int(float(r.get('day_index') or 0))==d and r.get('generation_source')=='hydro_reserve'); return h/t if t else 0\nanswer='B' if abs(total(300)-total(420))/max(total(300),1)<.2 and share(420)<share(300) else 'A'",
        'solution_note': 'Trap: the absolute view shows stability, masking the underlying risky composition shift that requires normalized view to reveal.',
    },
    {
        'id': 'stacked_area_01_q14',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': 'In the default absolute view, hydro_reserve appears dominant throughout. Does hydro_reserve maintain a top-2 rank during the drought window (days 300-420)? (A) Yes (B) No (C) Only early in drought (D) Cannot be determined. Answer with the option letter only.',
        'solution_code': "sources = {str(r.get('generation_source') or '') for r in ds.get('_records', []) if r.get('generation_source')}\nmeans = {}\nfor source in sources:\n    values = [float(r.get('megawatt_hours') or 0) for r in ds.get('_records', []) if str(r.get('generation_source')) == source and 300 <= int(r.get('day_index') or 0) <= 420]\n    if values:\n        means[source] = sum(values) / len(values)\nranked = sorted(means, key=lambda source: (-means[source], source))\nrank = ranked.index('hydro_reserve') + 1 if 'hydro_reserve' in ranked else 0\nanswer = 'A' if rank in {1, 2} else ('B' if rank else 'D')",
        'solution_note': 'Trap: hydro_reserve appears dominant in the full view, but actually drops to rank 5 or lower during drought, a reversal hidden by the aggregate stability.',
    },
    {
        'id': 'stacked_area_01_q15',
        'level': 'L3',
        'question_type': 'masking_effect_discovery',
        'question': 'In the default chart view, what is the largest megawatt_hours value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'megawatt_hours'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed megawatt_hours values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'stacked_area_01_q16',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': "Which mechanism explains why the grid appears stable despite hydro_reserve's decline? (A) Solar spikes compensate fully (B) Coal increases output (C) Gas and imported power compensate (D) Battery storage scales up. Answer with the option letter only.",
        'solution_code': "records = ds.get('_records', [])\ndef mean(source, lo, hi):\n    values = [float(r.get('megawatt_hours') or 0) for r in records if str(r.get('generation_source')) == source and lo <= int(r.get('day_index') or 0) <= hi]\n    return sum(values) / len(values) if values else 0.0\nsources = ['solar', 'coal_baseload', 'gas_peaker', 'imported_power', 'battery_storage']\nchanges = {source: mean(source, 300, 420) - mean(source, 180, 299) for source in sources}\ngas_import = changes['gas_peaker'] + changes['imported_power']\nanswer = 'C' if gas_import > max(changes['solar'], changes['coal_baseload'], changes['battery_storage']) else ('A' if changes['solar'] == max(changes.values()) else ('B' if changes['coal_baseload'] == max(changes.values()) else 'D'))",
        'solution_note': 'Trap: the stability is due to emergency sources (gas and imported power) compensating, not renewable or storage scaling, which creates fragility.',
    },
    {
        'id': 'stacked_area_01_q17',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'For hydro_reserve, what is the mean share_value over day_index 296 through 299 minus the mean over day_index 300 through 303? Answer to four decimal places.',
        'solution_code': "records = ds.get('_records', [])\nbefore = [round(float(r.get('share_value') or 0), 2) for r in records if r.get('generation_source') == 'hydro_reserve' and 296 <= int(float(r.get('day_index') or 0)) <= 299]\nduring = [round(float(r.get('share_value') or 0), 2) for r in records if r.get('generation_source') == 'hydro_reserve' and 300 <= int(float(r.get('day_index') or 0)) <= 303]\nbefore_mean = sum(before) / len(before) if before else 0.0\nduring_mean = sum(during) / len(during) if during else 0.0\nanswer = round(before_mean - during_mean, 4)",
        'solution_note': 'Uses eight hydro_reserve share_value tooltip values, each rounded to the displayed two decimals, across two explicit four-day windows.',
    },
    {
        'id': 'stacked_area_01_q18',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'For day_index 298-299 and 300-301, add gas_peaker and imported_power share_value on each day. What is the mean for days 300-301 minus the mean for days 298-299? Answer to four decimal places.',
        'solution_code': "records = ds.get('_records', [])\ndef combined(days):\n    return [sum(round(float(r.get('share_value') or 0), 2) for r in records if r.get('generation_source') in {'gas_peaker', 'imported_power'} and int(float(r.get('day_index') or 0)) == day) for day in days]\nbefore = combined([298, 299])\nduring = combined([300, 301])\nbefore_mean = sum(before) / len(before) if before else 0.0\nduring_mean = sum(during) / len(during) if during else 0.0\nanswer = round(during_mean - before_mean, 4)",
        'solution_note': 'Uses eight visible share_value tooltip values, each rounded to the displayed two decimals, across the two explicit two-day windows.',
    },
    {
        'id': 'stacked_area_01_q19',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': 'The default viewport (days 1-360) includes part of the drought window (300-360). Does this partial inclusion make the composition shift obvious? (A) Yes (B) No (C) Only if zoomed (D) Depends on normalization. Answer with the option letter only.',
        'solution_code': "rows=ds.get('_records',[])\ndef total(d): return sum(float(r.get('megawatt_hours') or 0) for r in rows if int(float(r.get('day_index') or 0))==d)\ndef share(d):\n t=total(d); h=sum(float(r.get('megawatt_hours') or 0) for r in rows if int(float(r.get('day_index') or 0))==d and r.get('generation_source')=='hydro_reserve'); return h/t if t else 0\nanswer='B' if abs(total(300)-total(360))/max(total(300),1)<.2 and share(360)<share(300) else 'C'",
        'solution_note': "Trap: even with partial drought inclusion, the absolute view's stability and incomplete window conceal the full severity of the composition shift.",
    },
    {
        'id': 'stacked_area_01_q20',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': 'In the wet season (days 1-180), hydro_reserve is a top-2 contributor. During drought, which source overtakes hydro_reserve to become a top-2 contributor? (A) solar (B) wind (C) gas_peaker (D) battery_storage. Answer with the option letter only.',
        'solution_code': "sources = {str(r.get('generation_source') or '') for r in ds.get('_records', []) if r.get('generation_source')}\nmeans = {}\nfor source in sources:\n    values = [float(r.get('megawatt_hours') or 0) for r in ds.get('_records', []) if str(r.get('generation_source')) == source and 300 <= int(r.get('day_index') or 0) <= 420]\n    if values:\n        means[source] = sum(values) / len(values)\ntop_two = sorted(means, key=lambda source: (-means[source], source))[:2]\nchoices = ['solar', 'wind', 'gas_peaker', 'battery_storage']\novertaker = next((source for source in choices if source in top_two), '')\nanswer = {'solar': 'A', 'wind': 'B', 'gas_peaker': 'C', 'battery_storage': 'D'}.get(overtaker, 'D')",
        'solution_note': "Trap: hydro_reserve's dominance reverses during drought, with gas_peaker emerging as a top contributor, a handoff hidden in the aggregate view.",
    },
]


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
    sid = str(data.get("seed_id") or "")
    return f"Stacked Area ({THEME_SLUG}) {sid}".strip()


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": data.get("field_roles") or {},
        "layout": layout,
        "layout_id": layout_id,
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


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """\u6784\u5efa QA_POOL solution_code \u6240\u9700\u7684 ds \u6267\u884c\u4e0a\u4e0b\u6587\u3002"""
    fr = data.get("field_roles") or {}

    x_field = str(fr.get("x_axis_field") or fr.get("category_field") or fr.get("x_field") or "day_index")
    group_field = str(fr.get("group_by_field") or fr.get("series") or "generation_source")
    y_fields = fr.get("y_axis_fields") or ["megawatt_hours", "share_value"]
    y_field = y_fields[0] if y_fields else "megawatt_hours"

    _stage_candidates = ("season_regime", "phase_label", "drought_phase_label")
    stage_field = next((c for c in _stage_candidates if records and c in records[0]), "season_regime")

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    share_by_group: Dict[str, List[float]] = {}
    reserve_by_group: Dict[str, List[float]] = {}

    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(y_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        st = str(r.get(stage_field, ""))
        if st:
            stage_counts[st] = stage_counts.get(st, 0) + 1
        if g and "share_value" in r:
            share_by_group.setdefault(g, []).append(float(r.get("share_value") or 0))
        if g and "reserve_margin" in r:
            reserve_by_group.setdefault(g, []).append(float(r.get("reserve_margin") or 0))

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
    for g in group_vals:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g]
        ys = [float(r[y_field]) for r in records if str(r.get(group_field)) == g]
        subgroup_pearson_r[g] = round(_pearson_r(xs, ys), 4)

    group_vals_mwh: Dict[str, List[float]] = {}
    all_mwh: List[float] = []
    for r in records:
        if "megawatt_hours" not in r:
            continue
        v = float(r.get("megawatt_hours") or 0)
        all_mwh.append(v)
        g = str(r.get(group_field, ""))
        if g:
            group_vals_mwh.setdefault(g, []).append(v)
    group_mean_mwh = {g: sum(v) / len(v) for g, v in group_vals_mwh.items()}
    rank_desc_mwh = sorted(group_mean_mwh, key=group_mean_mwh.get, reverse=True)

    subgroup_pearson_r_mwh: Dict[str, float] = {}
    for g in group_vals_mwh:
        xs = [float(r[x_field]) for r in records if str(r.get(group_field)) == g and "megawatt_hours" in r]
        ys = [float(r.get("megawatt_hours") or 0) for r in records if str(r.get(group_field)) == g and "megawatt_hours" in r]
        subgroup_pearson_r_mwh[g] = round(_pearson_r(xs, ys), 4)

    multi_y_stats: Dict[str, Any] = {}
    if share_by_group:
        share_all = [float(r.get("share_value") or 0) for r in records]
        share_mean = {g: sum(v) / len(v) for g, v in share_by_group.items()}
        share_rank_asc = sorted(share_mean, key=share_mean.get)
        multi_y_stats["share_value"] = {
            "group_mean": share_mean,
            "group_rank_asc": share_rank_asc,
            "max": max(share_all) if share_all else 0.0,
        }
    if reserve_by_group:
        reserve_all = [float(r.get("reserve_margin") or 0) for r in records if "reserve_margin" in r]
        rm_mean = {g: sum(v) / len(v) for g, v in reserve_by_group.items()}
        rm_rank_asc = sorted(rm_mean, key=rm_mean.get)
        multi_y_stats["reserve_margin"] = {
            "group_mean": rm_mean,
            "group_rank_asc": rm_rank_asc,
            "min": min(reserve_all) if reserve_all else 0.0,
            "max": max(reserve_all) if reserve_all else 0.0,
        }

    raw_field_roles: Dict[str, Any] = dict(fr)
    # Always expose resolved axis/group names (fr may contain empty strings that bypass setdefault).
    raw_field_roles["x_axis_field"] = x_field
    raw_field_roles["group_by_field"] = group_field

    def _phase_lbl(rec: Dict[str, Any]) -> str:
        return str(rec.get("drought_phase_label", "") or rec.get("phase_label", "") or "")

    def _hydro_mean_share_phase(phase: str) -> float:
        vals: List[float] = []
        for r in records:
            if _phase_lbl(r) != phase:
                continue
            if str(r.get(group_field, "")) != "hydro_reserve":
                continue
            if "share_value" not in r:
                continue
            vals.append(float(r.get("share_value") or 0))
        return sum(vals) / len(vals) if vals else 0.0

    def _x_bucket(r: Dict[str, Any]) -> int:
        v = r.get(x_field)
        if v is None or (isinstance(v, str) and not str(v).strip()):
            v = r.get("day_index")
        try:
            return int(float(v or 0))
        except (TypeError, ValueError):
            return 0

    def _gas_import_combined_daily_mean_phase(phase: str) -> Tuple[float, int]:
        by_day: Dict[int, Dict[str, float]] = defaultdict(dict)
        for r in records:
            if _phase_lbl(r) != phase:
                continue
            if "share_value" not in r:
                continue
            g = str(r.get(group_field, ""))
            if g not in ("gas_peaker", "imported_power"):
                continue
            d = _x_bucket(r)
            by_day[d][g] = float(r.get("share_value") or 0)
        combined: List[float] = []
        for m in by_day.values():
            if "gas_peaker" in m and "imported_power" in m:
                combined.append(m["gas_peaker"] + m["imported_power"])
        n = len(combined)
        return (sum(combined) / n if n else 0.0, n)

    _gas_b = _gas_import_combined_daily_mean_phase("before_drought")
    _gas_d = _gas_import_combined_daily_mean_phase("in_drought")

    drought_share_stats = {
        "hydro_mean_share_before_drought": _hydro_mean_share_phase("before_drought"),
        "hydro_mean_share_in_drought": _hydro_mean_share_phase("in_drought"),
        "gas_import_combined_mean_before_drought": _gas_b[0],
        "gas_import_combined_mean_in_drought": _gas_d[0],
        "gas_import_combined_n_days_before_drought": _gas_b[1],
        "gas_import_combined_n_days_in_drought": _gas_d[1],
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
        "group_std_y": {g: _std(v) for g, v in group_vals.items()},
        "group_rank_by_mean_y_asc": rank_asc,
        "group_rank_by_mean_y_desc": rank_desc,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_pearson_r_mwh": subgroup_pearson_r_mwh,
        "group_mean_megawatt_hours": group_mean_mwh,
        "group_rank_by_mean_megawatt_hours_desc": rank_desc_mwh,
        "megawatt_hours_global": {
            "max": max(all_mwh) if all_mwh else 0.0,
            "min": min(all_mwh) if all_mwh else 0.0,
            "mean": sum(all_mwh) / len(all_mwh) if all_mwh else 0.0,
            "median": _median(all_mwh) if all_mwh else 0.0,
        },
        "multi_y_stats": multi_y_stats,
        "drought_share_stats": drought_share_stats,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """\u6267\u884c solution_code \u5b57\u7b26\u4e32\uff0cds \u548c pkg \u4f5c\u4e3a\u4e0a\u4e0b\u6587\u53d8\u91cf\uff0c\u8fd4\u56de 'answer' \u53d8\u91cf\u503c\u3002"""
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg, "math": math}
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
    """\u4ece QA_POOL \u968f\u673a\u62bd\u53d6 n_sample \u9053\u9898\uff0c\u6267\u884c solution_code \u5f97\u5230\u7b54\u6848\u3002"""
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
        f"Stacked area: {n} records; metrics megawatt_hours / share_value / reserve_margin; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}. "
        f"Interactions: hover, click, zoom_data (slider+inside), brush_data (lineX/clear), "
        f"in_context_click (metric/view controls); drag_node not supported."
    )

    return {
        "id": data.get("instance_id") or "stacked_area_01_instance",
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


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (all names as keys)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(
    stem: str,
    records: List[Dict[str, Any]],
    group_field: str,
    metric_options: List[str],
) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    series_names = sorted({str(r.get(group_field)) for r in records if r.get(group_field)})
    if series_names:
        legend_sel = _random_legend_hide(series_names, rng)
        cfg["legend_selected"] = legend_sel
        cfg["visible_series"] = sorted(n for n, v in legend_sel.items() if v)
        cfg["hidden_series"] = sorted(n for n, v in legend_sel.items() if not v)

    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}

    active: Dict[str, str] = {}
    if metric_options:
        active["metric"] = rng.choice(metric_options)
    if VIEW_OPTIONS:
        active["view"] = rng.choice(VIEW_OPTIONS)
    if active:
        cfg["active_controls"] = active
        if active.get("metric") is not None:
            cfg["metric_field"] = active["metric"]

    return cfg


def _metric_options_from_data(data: Dict[str, Any], records: List[Dict[str, Any]]) -> List[str]:
    fr = data.get("field_roles") or {}
    yf = fr.get("y_axis_fields")
    base: List[str] = []
    if isinstance(yf, list) and yf:
        base = [str(x) for x in yf]
    else:
        base = list(METRIC_OPTIONS)
    if records and "reserve_margin" in records[0] and "reserve_margin" not in base:
        base = base + ["reserve_margin"]
    seen: set = set()
    out: List[str] = []
    for m in base:
        if m not in seen:
            seen.add(m)
            out.append(m)
    return out if out else list(METRIC_OPTIONS)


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

    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or GROUP_FIELD)
    metric_opts = _metric_options_from_data(data, records)

    show_cfg = build_show_config(stem, records, group_field, metric_opts)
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

    for qp in bundle.get("qa_pairs", []):
        ans = str(qp.get("answer", ""))
        if ans.startswith("ERROR"):
            return False, f"QA eval error {qp.get('id')}: {ans}"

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
        description="stacked_area_01: inject template -> outputs/dataset",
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


if __name__ == "__main__":
    raise SystemExit(main())
