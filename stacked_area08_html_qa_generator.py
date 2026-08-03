#!/usr/bin/env python3
"""stacked_area_08: data_json -> stackedarea08_template.html inject -> outputs/dataset (4 files per stem)."""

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
TEMPLATE_NAME = "stackedarea08_template.html"
CHART_TYPE = "stacked_area"
THEME_SLUG = "stacked_area_08"
THEME_JSON_NAME = "zzz_stacked_area_08_theme.json"
PACKAGE_RE = "zzz_stacked_area_08_package_re.json"
PACKAGE_LEGACY = "zzz_stacked_area_08_package.json"
QA_SAMPLE_SIZE = 4

GROUP_FIELD = "production_stream"
METRIC_OPTIONS = ["processed_units", "yield_adjusted_units"]
VIEW_OPTIONS = ["absolute_stacked", "normalized_share", "isolated_component"]

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, Any]] = [
    {
        'id': 'stacked_area_08_q01',
        'level': 'L0',
        'question_type': 'chart_type_identification',
        'question': 'What type of chart is displayed? (A) Line chart  (B) Stacked area chart  (C) Bar chart  (D) Scatter plot. Answer with the option letter only.',
        'solution_code': "chart_type = pkg['chart_type']\nif chart_type == 'stacked_area':\n    answer = 'B'\nelif chart_type == 'line':\n    answer = 'A'\nelif chart_type == 'bar':\n    answer = 'C'\nelif chart_type == 'scatter':\n    answer = 'D'\nelse:\n    answer = 'B'",
        'solution_note': "The chart type is explicitly defined as 'stacked_area' in the package specification.",
    },
    {
        'id': 'stacked_area_08_q02',
        'level': 'L0',
        'question_type': 'encoding_channel_lookup',
        'question': 'Which field is encoded on the x-axis? (A) production_stream  (B) processed_units  (C) time_index  (D) shift_regime. Answer with the option letter only.',
        'solution_code': "x_field = ds['raw_field_roles']['x_axis_field']\nif x_field == 'time_index':\n    answer = 'C'\nelif x_field == 'production_stream':\n    answer = 'A'\nelif x_field == 'processed_units':\n    answer = 'B'\nelif x_field == 'shift_regime':\n    answer = 'D'\nelse:\n    answer = 'C'",
        'solution_note': "The x-axis field is specified as 'time_index' in the raw_field_roles from the seed data.",
    },
    {
        'id': 'stacked_area_08_q03',
        'level': 'L1',
        'question_type': 'value_retrieval',
        'question': "What is the maximum processed_units value for the 'standard_run' stream? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "max_val = ds['group_max_y']['standard_run']\nanswer = round(max_val, 4)",
        'solution_note': 'The group_max_y statistic provides the maximum y-value (processed_units) for each production stream.',
    },
    {
        'id': 'stacked_area_08_q04',
        'level': 'L1',
        'question_type': 'proportion_calculation',
        'question': 'At time_index 90 in the processed_units view, which production_stream has the highest value? Answer with the exact series name.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('time_index') or 0)) == 90]\nanswer = min((str(r.get('production_stream')) for r in rows if float(r.get('processed_units') or 0) == max(float(x.get('processed_units') or 0) for x in rows)), default='') if rows else ''",
        'solution_note': 'The time_index 90 tooltip displays every production_stream and its processed_units value; ties are resolved lexicographically.',
    },
    {
        'id': 'stacked_area_08_q05',
        'level': 'L1',
        'question_type': 'extremum_identification',
        'question': 'What is the minimum processed_units value across all streams and hours? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "min_val = ds['y_global']['min']\nanswer = round(min_val, 4)",
        'solution_note': 'The y_global statistics include the global minimum of processed_units across all records.',
    },
    {
        'id': 'stacked_area_08_q06',
        'level': 'L1',
        'question_type': 'rank_query',
        'question': "For the 'rework_loop' production stream, what is the mean processed_units over time_index hours 1 through 8 inclusive? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "vals = [float(r.get('processed_units') or 0) for r in ds.get('_records', []) if str(r.get('production_stream') or '') == 'rework_loop' and 1 <= int(float(r.get('time_index') or 0)) <= 8]\nmean_value = sum(vals) / len(vals) if vals else 0.0\nanswer = round(mean_value, 4)",
        'solution_note': 'Use the eight rework_loop records for hours 1-8 and average processed_units.',
    },
    {
        'id': 'stacked_area_08_q07',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': "For the 'rework_loop' production stream, what is the mean processed_units over time_index hours 90 through 97 inclusive? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "vals = [float(r.get('processed_units') or 0) for r in ds.get('_records', []) if str(r.get('production_stream') or '') == 'rework_loop' and 90 <= int(float(r.get('time_index') or 0)) <= 97]\nmean_value = sum(vals) / len(vals) if vals else 0.0\nanswer = round(mean_value, 4)",
        'solution_note': 'Use the eight rework_loop records for hours 90-97 and average processed_units.',
    },
    {
        'id': 'stacked_area_08_q08',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': 'For the rework_loop series at time_index values 1 through 5 inclusive, what is the Pearson correlation coefficient between time_index and processed_units? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('production_stream') or '') == 'rework_loop' and 1 <= int(float(r.get('time_index') or 0)) <= 5]\nxs = [float(r.get('time_index') or 0) for r in rows]\nys = [float(r.get('processed_units') or 0) for r in rows]\nmx = sum(xs) / len(xs) if xs else 0.0\nmy = sum(ys) / len(ys) if ys else 0.0\nden = (sum((a - mx) ** 2 for a in xs) * sum((b - my)**2 for b in ys)) ** 0.5\nanswer = round(sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / den, 4) if den else 0.0",
        'solution_note': 'Use exactly the five visible time_index points 1 through 5 in the rework_loop series.',
    },
    {
        'id': 'stacked_area_08_q09',
        'level': 'L2',
        'question_type': 'trend_direction',
        'question': 'What is the maximum visible primary plotted value in this stacked-area chart? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
        'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.',
    },
    {
        'id': 'stacked_area_08_q10',
        'level': 'L2',
        'question_type': 'outlier_identification',
        'question': 'How many time_index values have processed_units below 1500 for standard_run? Answer as an integer.',
        'solution_code': "answer = sum(1 for r in ds.get('_records', []) if str(r.get('production_stream') or '') == 'standard_run' and float(r.get('processed_units') or 0) < 1500)",
        'solution_note': 'Count standard_run points whose tooltip processed_units value is below 1500.',
    },
    {
        'id': 'stacked_area_08_q11',
        'level': 'L2',
        'question_type': 'pattern_synthesis',
        'question': 'Which production stream shows the most consistent growth trend in processed_units over time? (A) calibration_batches  (B) quality_hold  (C) maintenance_window  (D) rush_orders. Answer with the option letter only.',
        'solution_code': "options = ['calibration_batches', 'quality_hold', 'maintenance_window', 'rush_orders']\ncorrelations = ds.get('subgroup_pearson_r') or {}\npositive = {stream: float(correlations[stream]) for stream in options if stream in correlations and float(correlations[stream]) > 0}\nleader = max(positive, key=positive.get) if positive else ''\nanswer = {'calibration_batches': 'A', 'quality_hold': 'B', 'maintenance_window': 'C', 'rush_orders': 'D'}.get(leader, 'D')",
        'solution_note': 'Identify streams with positive slope direction and select the one with the highest Pearson correlation coefficient.',
    },
    {
        'id': 'stacked_area_08_q12',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': 'At time_index 57 in the processed_units view, which stream has the larger value: manual_override or standard_run? (A) manual_override (B) standard_run (C) Equal (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('time_index') or 0)) == 57 and str(r.get('production_stream')) in {'manual_override', 'standard_run'}]\nvals = {str(r.get('production_stream')): float(r.get('processed_units') or 0) for r in rows}\nif 'manual_override' not in vals or 'standard_run' not in vals:\n    answer = 'D'\nelif vals['manual_override'] > vals['standard_run']:\n    answer = 'A'\nelif vals['manual_override'] < vals['standard_run']:\n    answer = 'B'\nelse:\n    answer = 'C'",
        'solution_note': 'The time_index 57 tooltip shows the two named production_stream values directly.',
    },
    {
        'id': 'stacked_area_08_q13',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': 'At time_index 1 and time_index 90, does standard_run have higher processed_units than rework_loop at both times? (A) Yes (B) No (C) They tie at one or both times (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "records = ds.get('_records', [])\nvalues = {(str(r.get('production_stream') or ''), int(float(r.get('time_index') or 0))): float(r.get('processed_units') or 0) for r in records if str(r.get('production_stream') or '') in {'standard_run', 'rework_loop'} and int(float(r.get('time_index') or 0)) in {1, 90}}\nkeys = [('standard_run', 1), ('rework_loop', 1), ('standard_run', 90), ('rework_loop', 90)]\nif not all(key in values for key in keys):\n    answer = 'D'\nelse:\n    comparisons = [values[('standard_run', t)] - values[('rework_loop', t)] for t in (1, 90)]\n    answer = 'C' if any(value == 0 for value in comparisons) else ('A' if all(value > 0 for value in comparisons) else 'B')",
        'solution_note': 'Compare the four visible processed_units values for standard_run and rework_loop at the two stated time indices.',
    },
    {
        'id': 'stacked_area_08_q14',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': "In the full time range, does 'rework_loop' ever surpass 'standard_run' in processed_units? (A) Yes  (B) No  (C) Only during day shifts  (D) Only in pre_patch phase. Answer with the option letter only.",
        'solution_code': "surpassed = False\nfor r1 in ds.get('_records', []):\n    if r1.get('production_stream') == 'standard_run':\n        hour = r1.get('time_index')\n        std_val = r1.get('processed_units', 0)\n        for r2 in ds.get('_records', []):\n            if r2.get('production_stream') == 'rework_loop' and r2.get('time_index') == hour:\n                rework_val = r2.get('processed_units', 0)\n                if rework_val > std_val:\n                    surpassed = True\n                    break\n        if surpassed:\n            break\nif surpassed:\n    answer = 'A'\nelse:\n    answer = 'B'",
        'solution_note': 'Trap: The aggregate view suggests standard_run dominance, but in night-shift hours (90-120), rework_loop exceeds it \u2014 a hidden reversal.',
    },
    {
        'id': 'stacked_area_08_q15',
        'level': 'L3',
        'question_type': 'masking_effect_discovery',
        'question': 'Switching to yield_adjusted_units, which stream shows the largest drop in mean output compared to processed_units? (A) standard_run  (B) rework_loop  (C) manual_override  (D) calibration_batches. Answer with the option letter only.',
        'solution_code': "processed = (ds.get('multi_y_stats') or {}).get('processed_units', {}).get('group_mean', {})\nadjusted = (ds.get('multi_y_stats') or {}).get('yield_adjusted_units', {}).get('group_mean', {})\noptions = ['standard_run', 'rework_loop', 'manual_override', 'calibration_batches']\ndrops = {stream: float(processed[stream]) - float(adjusted[stream]) for stream in options if stream in processed and stream in adjusted}\nleader = max(drops, key=drops.get) if drops else ''\nanswer = {'standard_run': 'A', 'rework_loop': 'B', 'manual_override': 'C', 'calibration_batches': 'D'}.get(leader, 'D')",
        'solution_note': 'Trap: While workaround streams have lower absolute yield, standard_run has the largest absolute drop due to its high volume, contradicting the assumption that workarounds are the main source of loss.',
    },
    {
        'id': 'stacked_area_08_q16',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': 'From time_index 51 onward, does standard_run processed_units remain within 10% of its mean while total processed_units at each time_index stays within 10% of its own mean? (A) Yes  (B) No  (C) Partially  (D) Cannot be determined. Answer with the option letter only.',
        'solution_code': "records = ds.get('_records', [])\npost_times = sorted({int(float(r.get('time_index') or 0)) for r in records if int(float(r.get('time_index') or 0)) >= 51})\nstandard = []\ntotals = []\nfor t in post_times:\n    point_rows = [r for r in records if int(float(r.get('time_index') or 0)) == t]\n    standard_value = next((float(r.get('processed_units') or 0) for r in point_rows if str(r.get('production_stream') or '') == 'standard_run'), None)\n    if standard_value is not None:\n        standard.append(standard_value)\n    totals.append(sum(float(r.get('processed_units') or 0) for r in point_rows))\ndef is_stable(values):\n    mean = sum(values) / len(values) if values else 0.0\n    return bool(values) and all(abs(value - mean) <= 0.10 * max(abs(mean), 1.0) for value in values)\nstandard_stable = is_stable(standard)\ntotal_stable = is_stable(totals)\nanswer = 'A' if standard_stable and total_stable else ('B' if total_stable else ('C' if standard_stable else 'D'))",
        'solution_note': 'Use the stated 10% tolerance to test the visible standard_run series and the visible total at each time_index from 51 onward.',
    },
    {
        'id': 'stacked_area_08_q17',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'What is the maximum visible primary plotted value in this stacked-area chart? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
        'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.',
    },
    {
        'id': 'stacked_area_08_q18',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'For the standard_run series at time_index 1 through 5, what is the ratio of the mean yield_adjusted_units to the mean processed_units? Use the two metric buttons to read the five values for each metric. Answer rounded to 2 decimal places.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('production_stream')) == 'standard_run' and 1 <= int(r.get('time_index') or 0) <= 5]\npu = [float(r.get('processed_units') or 0) for r in rows]\nyau = [float(r.get('yield_adjusted_units') or 0) for r in rows]\npu_m = sum(pu) / len(pu) if pu else 0.0\nyau_m = sum(yau) / len(yau) if yau else 0.0\nanswer = round(yau_m / pu_m, 2) if pu_m else 0.0\n",
        'solution_note': 'Exactly five processed_units and five yield_adjusted_units tooltip values for standard_run at time indices 1\u20135 (10 values total).',
    },
    {
        'id': 'stacked_area_08_q19',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "Does the 'night_shift' regime show higher total processed_units than 'day_shift' on average per hour? (A) Yes  (B) No  (C) Equal  (D) Cannot be determined. Answer with the option letter only.",
        'solution_code': "day_total = 0\nday_hours = set()\nnight_total = 0\nnight_hours = set()\nfor r in ds.get('_records', []):\n    regime = r.get('shift_regime')\n    hour = r.get('time_index')\n    pu = r.get('processed_units', 0)\n    if regime == 'day_shift':\n        day_total += pu\n        day_hours.add(hour)\n    elif regime == 'night_shift':\n        night_total += pu\n        night_hours.add(hour)\nday_avg = day_total / len(day_hours) if day_hours else 0\nnight_avg = night_total / len(night_hours) if night_hours else 0\nif night_avg > day_avg:\n    answer = 'A'\nelif night_avg < day_avg:\n    answer = 'B'\nelif night_avg == day_avg:\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': 'Trap: Night shifts have fewer hours but higher per-hour totals due to workaround boosts; however, the default view obscures this pattern.',
    },
    {
        'id': 'stacked_area_08_q20',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': 'At time_index 113 in the yield_adjusted_units view, is standard_run the top contributor? (A) Yes (B) No (C) It ties for first (D) Cannot determine. Answer with the option letter only.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if int(float(r.get('time_index') or 0)) == 113]\nif not rows:\n    answer = 'D'\nelse:\n    best = max(float(r.get('yield_adjusted_units') or 0) for r in rows)\n    leaders = [str(r.get('production_stream')) for r in rows if float(r.get('yield_adjusted_units') or 0) == best]\n    answer = 'C' if 'standard_run' in leaders and len(leaders) > 1 else ('A' if leaders == ['standard_run'] else 'B')",
        'solution_note': 'The yield_adjusted_units tooltip at the explicit time_index 113 provides all stream values needed for the ranking.',
    },
]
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


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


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
        f"Stacked area chart: {n} records; theme {THEME_SLUG}; "
        f"layout {data.get('_layout_id', '')}; mode {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or f"{THEME_SLUG}_instance",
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


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = dict(data.get("field_roles") or {})
    x_field = str(fr.get("x_axis_field") or "time_index")
    group_field = str(fr.get("group_by_field") or "series")
    y_fields = [str(x) for x in (fr.get("y_axis_fields") or ["followup_completion_rate"])]
    y_field = y_fields[0]
    groups = {}
    values = []
    for row in records:
        group = str(row.get(group_field) or "")
        value = float(row.get(y_field) or 0)
        values.append(value)
        if group:
            groups.setdefault(group, []).append(value)
    means = {group: sum(v) / len(v) for group, v in groups.items() if v}
    fr.setdefault("x_axis_field", x_field)
    fr.setdefault("group_by_field", group_field)
    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
        "total_records": len(records),
        "group_mean_y": means,
        "group_counts": {group: len(v) for group, v in groups.items()},
        "group_min_y": {group: min(v) for group, v in groups.items()},
        "group_max_y": {group: max(v) for group, v in groups.items()},
        "y_global": {"min": min(values) if values else 0, "max": max(values) if values else 0, "mean": sum(values) / len(values) if values else 0},
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", "stacked_area"),
        "theme_id": data.get("theme_id", "stacked_area_08"),
    }


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    if not names:
        return {}
    max_hide = min(5, max(1, len(names) - 1))
    hidden = set(rng.sample(names, rng.randint(1, max_hide)))
    return {name: name not in hidden for name in names}


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    m = rng.choice(METRIC_OPTIONS)
    v = rng.choice(VIEW_OPTIONS)
    cfg["active_controls"] = {"metric": m, "view": v}
    cfg["metric_field"] = m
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

    if not overwrite and any(Path(t).exists() for t, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        Path(fp).write_text(content, encoding="utf-8")

    return True, f"{stem} (4 files)"


def find_data_files(data_path: Optional[Path]) -> List[Path]:
    if data_path and data_path.exists():
        if data_path.is_file() and data_path.suffix.lower() == ".json" and _is_instance_data_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="stacked_area_08: inject template -> outputs/dataset")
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
