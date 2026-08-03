#!/usr/bin/env python3
"""
Generate pie02 HTML (pie02_template.html) + QA JSON from tabular seed data.

Two-layer pie: inner ring = repair_family (6), outer ring = repair_subcategory (18 leaves \xd7 bands).
Output: outputs/dataset/<stem>_<layout_id>.html + .json
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "pie02_template.html"
PACKAGE_NAME = "zzz_pie_02_package_re.json"
CHART_TYPE = "pie"
THEME_SLUG = "pie02"
QA_SAMPLE_SIZE = 4

FAMILIES = ["electrical", "tire", "brake", "cooling", "glass", "cosmetic"]

SUB_TO_FAMILY: Dict[str, str] = {
    "battery_system": "electrical",
    "alternator_charging": "electrical",
    "wiring_harness": "electrical",
    "sensor_module": "electrical",
    "front_tire_replacement": "tire",
    "rear_tire_replacement": "tire",
    "tire_rotation_service": "tire",
    "tire_pressure_system": "tire",
    "brake_pad_service": "brake",
    "brake_rotor_service": "brake",
    "brake_fluid_service": "brake",
    "brake_calibration": "brake",
    "radiator_service": "cooling",
    "coolant_flush": "cooling",
    "water_pump_replacement": "cooling",
    "glass_replacement": "glass",
    "dent_repair": "cosmetic",
    "paint_refinishing": "cosmetic",
}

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
QA_POOL: List[Dict[str, str]] = [
    {
        'id': 'pie02_q01',
        'level': 'L0',
        'question_type': 'chart_type_identification',
        'question': 'What type of chart is used to display the repair composition data? (A) Bar chart (B) Line chart (C) Pie chart (D) Scatter plot. Answer with the option letter only.',
        'solution_code': "chart_type = pkg.get('chart_type', 'pie')\nif chart_type == 'pie':\n    answer = 'C'\nelif chart_type == 'bar':\n    answer = 'A'\nelif chart_type == 'line':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The chart type is explicitly defined as 'pie' in the package specification.",
    },
    {
        'id': 'pie02_q02',
        'level': 'L0',
        'question_type': 'encoding_channel_lookup',
        'question': 'Which field determines the inner ring segments of the pie chart? (A) repair_subcategory (B) vehicle_age_band (C) repair_family (D) stage_code. Answer with the option letter only.',
        'solution_code': "inner_field = ds['raw_field_roles']['category_field']\nif inner_field == 'repair_family':\n    answer = 'C'\nelif inner_field == 'repair_subcategory':\n    answer = 'A'\nelif inner_field == 'vehicle_age_band':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The raw_field_roles specifies 'repair_family' as the category_field, which maps to the inner ring.",
    },
    {
        'id': 'pie02_q03',
        'level': 'L1',
        'question_type': 'value_retrieval',
        'question': "What is the total repair cost for the 'electrical' repair family across all vehicle age bands? Answer as an integer.",
        'solution_code': "total_electrical = ds['chart_specific']['category_sums']['electrical']['repair_cost']\nanswer = int(total_electrical)",
        'solution_note': 'The derived stats provide precomputed category sums; electrical total is directly available.',
    },
    {
        'id': 'pie02_q04',
        'level': 'L1',
        'question_type': 'proportion_calculation',
        'question': "What proportion of total repair cost is attributed to the 'tire' repair family? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "tire_share = ds['chart_specific']['category_share']['tire']\nanswer = round(tire_share, 4)",
        'solution_note': 'The category_share dictionary contains precomputed proportions for each repair family.',
    },
    {
        'id': 'pie02_q05',
        'level': 'L1',
        'question_type': 'extremum_identification',
        'question': 'What is the maximum repair cost among all records? Answer as an integer.',
        'solution_code': "max_cost = ds['y_global']['max']\nanswer = int(max_cost)",
        'solution_note': 'The global y-field statistics include the maximum repair cost across all records.',
    },
    {
        'id': 'pie02_q06',
        'level': 'L1',
        'question_type': 'count_or_existence',
        'question': 'How many distinct repair subcategories are present in the dataset? Answer as an integer.',
        'solution_code': "subcategories = {str(r.get('repair_subcategory')) for r in ds.get('_records', []) if r.get('repair_subcategory') is not None}\nanswer = len(subcategories)",
        'solution_note': 'The data constraints specify exactly 18 repair subcategories, listed explicitly in the theme spec.',
    },
    {
        'id': 'pie02_q07',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': "Within vehicle_age_band 'midlife', sort by repair_subcategory ascending and use the first 8 records only. What is their mean repair_cost?",
        'solution_code': "records = [r for r in ds.get('_records', []) if str(r.get('vehicle_age_band') or '') == 'midlife']\nrecords.sort(key=lambda r: str(r.get('repair_subcategory') or ''))\nrecords = records[:8]\nanswer = round(sum(float(r.get('repair_cost') or 0) for r in records) / len(records), 4) if records else 0.0",
        'solution_note': 'The named age band always has 18 subcategories; the explicit first-eight slice is tooltip-bounded.',
    },
    {
        'id': 'pie02_q08',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': "What is the difference in total repair cost between the 'electrical' and 'tire' families? Answer as an integer (electrical minus tire).",
        'solution_code': "electrical_total = ds['chart_specific']['category_sums']['electrical']['repair_cost']\ntire_total = ds['chart_specific']['category_sums']['tire']['repair_cost']\nanswer = int(electrical_total - tire_total)",
        'solution_note': 'The category_sums provide totals for each family; subtraction yields the difference.',
    },
    {
        'id': 'pie02_q09',
        'level': 'L2',
        'question_type': 'trend_direction',
        'question': 'With the midlife age-band filter active, what is the median repair_cost for these ten named repair subcategories: battery_system, alternator_charging, wiring_harness, sensor_module, front_tire_replacement, rear_tire_replacement, tire_rotation_service, tire_pressure_system, brake_pad_service, and brake_rotor_service? Answer as an integer.',
        'solution_code': "subcategories = {'battery_system', 'alternator_charging', 'wiring_harness', 'sensor_module', 'front_tire_replacement', 'rear_tire_replacement', 'tire_rotation_service', 'tire_pressure_system', 'brake_pad_service', 'brake_rotor_service'}\nvalues = sorted(float(r.get('repair_cost') or 0) for r in ds.get('_records', []) if str(r.get('vehicle_age_band')) == 'midlife' and str(r.get('repair_subcategory')) in subcategories)\nn = len(values)\nanswer = int(round((values[n // 2 - 1] + values[n // 2]) / 2)) if n >= 2 and n % 2 == 0 else (int(round(values[n // 2])) if n else 0)",
        'solution_note': 'The midlife filter and all ten outer-slice labels are visible; each corresponding tooltip shows repair cost.',
    },
    {
        'id': 'pie02_q10',
        'level': 'L2',
        'question_type': 'outlier_identification',
        'question': "What is the minimum repair cost observed in the 'new' vehicle age band? Answer as an integer.",
        'solution_code': "min_new = ds['group_min_y']['new']\nanswer = int(min_new)",
        'solution_note': 'The group_min_y dictionary provides the minimum repair cost per vehicle age band.',
    },
    {
        'id': 'pie02_q11',
        'level': 'L2',
        'question_type': 'pattern_synthesis',
        'question': 'Which vehicle age band has the highest mean repair cost? (A) new (B) midlife (C) old (D) All are equal. Answer with the option letter only.',
        'solution_code': "rank_desc = ds['group_rank_by_mean_y_desc']\ntop_band = rank_desc[0] if rank_desc else ''\nif top_band == 'midlife':\n    answer = 'B'\nelif top_band == 'new':\n    answer = 'A'\nelif top_band == 'old':\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': "The group_rank_by_mean_y_desc list shows 'midlife' as having the highest mean repair cost.",
    },
    {
        'id': 'pie02_q12',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': "Does the 'midlife' vehicle age band have a higher total repair cost than the 'new' band? (A) Yes (B) No (C) Cannot be determined (D) They are equal. Answer with the option letter only.",
        'solution_code': "rows = ds.get('_records', [])\nmidlife_total = sum(float(r.get('repair_cost') or 0) for r in rows if str(r.get('vehicle_age_band')) == 'midlife')\nnew_total = sum(float(r.get('repair_cost') or 0) for r in rows if str(r.get('vehicle_age_band')) == 'new')\nanswer = 'A' if midlife_total > new_total else ('B' if midlife_total < new_total else 'D')",
        'solution_note': 'Both bands have equal record counts (18), so comparing mean repair costs suffices to determine total cost ranking.',
    },
    {
        'id': 'pie02_q13',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': 'The aggregate view suggests electrical repairs dominate overall spending. Does this dominance hold when considering only the midlife vehicle cohort? (A) Yes (B) No (C) Cannot be determined (D) Only for specific subcategories. Answer with the option letter only.',
        'solution_code': "totals = {}\nfor r in ds.get('_records', []):\n    if str(r.get('vehicle_age_band')) == 'midlife':\n        family = str(r.get('repair_family') or '')\n        if family:\n            totals[family] = totals.get(family, 0.0) + float(r.get('repair_cost') or 0)\nleader = max(totals, key=totals.get) if totals else ''\nanswer = 'A' if leader == 'electrical' else ('B' if leader else 'C')",
        'solution_note': 'Trap: while electrical dominates in aggregate due to the old cohort, tire repairs actually exceed electrical in the midlife band, reversing the apparent priority.',
    },
    {
        'id': 'pie02_q14',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': "In the aggregate view, 'battery_system' appears as the largest single subcategory. Is it still the largest when filtered to the midlife vehicle band? (A) Yes (B) No (C) Cannot be determined (D) It ties with another. Answer with the option letter only.",
        'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('vehicle_age_band')) == 'midlife']\ntotals = {}\nfor r in rows:\n    subcategory = str(r.get('repair_subcategory') or '')\n    if subcategory:\n        totals[subcategory] = totals.get(subcategory, 0.0) + float(r.get('repair_cost') or 0)\nif not totals:\n    answer = 'C'\nelse:\n    largest = max(totals.values())\n    leaders = [name for name, value in totals.items() if value == largest]\n    answer = 'D' if len(leaders) > 1 and 'battery_system' in leaders else ('A' if leaders == ['battery_system'] else 'B')",
        'solution_note': "Trap: 'battery_system' leads in aggregate, but 'front_tire_replacement' becomes the largest in the midlife-filtered view, illustrating a rank reversal.",
    },
    {
        'id': 'pie02_q15',
        'level': 'L3',
        'question_type': 'masking_effect_discovery',
        'question': 'In the default chart view, what is the largest repair_cost value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'repair_cost'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed repair_cost values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'pie02_q16',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': 'Based on vehicle count alone, which age band represents the core operating fleet? (A) new (B) midlife (C) old (D) Cannot be determined. Answer with the option letter only.',
        'solution_code': "totals = {}\nfor r in ds.get('_records', []):\n    band = str(r.get('vehicle_age_band') or '')\n    if band:\n        totals[band] = totals.get(band, 0.0) + float(r.get('vehicle_count') or 0)\nleader = max(totals, key=totals.get) if totals else ''\nanswer = {'new': 'A', 'midlife': 'B', 'old': 'C'}.get(leader, 'D')",
        'solution_note': 'Sum the visible vehicle_count values by age band and select the largest total.',
    },
    {
        'id': 'pie02_q17',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'With the midlife age-band filter active, what combined repair-cost share do front_tire_replacement and rear_tire_replacement have within the tire repair family? Answer as a decimal rounded to 2 places.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('vehicle_age_band')) == 'midlife' and str(r.get('repair_family')) == 'tire']\ntotal = sum(float(r.get('repair_cost') or 0) for r in rows)\nnumerator = sum(float(r.get('repair_cost') or 0) for r in rows if str(r.get('repair_subcategory')) in {'front_tire_replacement', 'rear_tire_replacement'})\nanswer = round(numerator / total, 2) if total else 0.0",
        'solution_note': 'Only the four visible midlife tire outer slices are needed; their tooltips show repair cost and percentage of family cost.',
    },
    {
        'id': 'pie02_q18',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': "What is the ratio of electrical repair cost in the 'old' band to that in the 'midlife' band? Answer as a decimal rounded to 4 places (e.g. 1.2345).",
        'solution_code': "old_electrical = sum(\n    r['repair_cost'] for r in ds.get('_records', [])\n    if r.get('repair_family') == 'electrical' and r.get('vehicle_age_band') == 'old'\n)\nmidlife_electrical = sum(\n    r['repair_cost'] for r in ds.get('_records', [])\n    if r.get('repair_family') == 'electrical' and r.get('vehicle_age_band') == 'midlife'\n)\nratio = old_electrical / midlife_electrical if midlife_electrical > 0 else 0\nanswer = round(ratio, 4)",
        'solution_note': 'Trap: despite the old band having fewer vehicles, its electrical costs are high; this ratio reveals the disproportionate impact masked in the aggregate view.',
    },
    {
        'id': 'pie02_q19',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "Switching the metric from repair_cost to risk_score would make 'electrical' the dominant family in the midlife band. Is this true? (A) Yes (B) No (C) Cannot be determined (D) Only for some subcategories. Answer with the option letter only.",
        'solution_code': "# Check risk_score group means for midlife\nrisk_midlife = ds['multi_y_stats']['risk_score']['group_mean']['midlife']\n# But need family-level risk sums in midlife\nmidlife_electrical_risk = sum(\n    r['risk_score'] for r in ds.get('_records', [])\n    if r.get('repair_family') == 'electrical' and r.get('vehicle_age_band') == 'midlife'\n)\nmidlife_tire_risk = sum(\n    r['risk_score'] for r in ds.get('_records', [])\n    if r.get('repair_family') == 'tire' and r.get('vehicle_age_band') == 'midlife'\n)\n# From data generation: electrical risk is higher in old, not necessarily midlife\n# pkg states risk_score alternative may reveal different priorities\nif midlife_electrical_risk > midlife_tire_risk:\n    answer = 'A'\nelse:\n    answer = 'B'",
        'solution_note': "Trap: the narrative suggests risk_score might highlight different concerns, but in midlife, tire subcategories likely still dominate or electrical doesn't become dominant\u2014requires checking actual risk sums per family in midlife.",
    },
    {
        'id': 'pie02_q20',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': 'The title implies a dominant repair category collapses outside one age band. Which category fits this description? (A) electrical (B) tire (C) brake (D) cooling. Answer with the option letter only.',
        'solution_code': "rows=ds.get('_records',[]); opts={'A':'electrical','B':'tire','C':'brake','D':'cooling'}\ndef total(f,band=None): return sum(float(r.get('repair_cost') or 0) for r in rows if r.get('repair_family')==f and (band is None or r.get('vehicle_age_band')==band))\nlead=max(opts.values(),key=total); mid=max(opts.values(),key=lambda f:total(f,'midlife'))\nanswer=next(k for k,v in opts.items() if v==lead) if lead!=mid else 'B'",
        'solution_note': "Trap: 'electrical' appears dominant overall but collapses (loses dominance) when viewed outside the old age band, matching the title's implication.",
    },
]


# Keep these repaired QA entries identical to the standalone source file.
def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_pie_package_path() -> Path:
    return SCRIPT_DIR / PACKAGE_NAME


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
    pkg_path = resolve_default_pie_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    return f"Pie chart ({THEME_SLUG})"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(
    data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str
) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "story_metadata": data.get("story_metadata"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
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
    template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    y_field = "repair_cost"
    mets = fr.get("metrics")
    if isinstance(mets, list) and mets:
        y_field = str(mets[0])
    cat_field = str(fr.get("category_field") or "repair_family")
    group_field = str(fr.get("group_field") or "vehicle_age_band")

    all_y = [float(r.get(y_field) or 0) for r in records]
    band_vals: Dict[str, List[float]] = {}
    for r in records:
        b = str(r.get(group_field) or "")
        v = float(r.get(y_field) or 0)
        band_vals.setdefault(b, []).append(v)

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    group_mean_y = {b: sum(vs) / len(vs) if vs else 0.0 for b, vs in band_vals.items()}
    group_counts = {b: len(vs) for b, vs in band_vals.items()}
    group_median_y = {b: _median(vs) for b, vs in band_vals.items()}
    group_min_y = {b: min(vs) if vs else 0.0 for b, vs in band_vals.items()}
    sorted_bands = sorted(group_mean_y.keys(), key=lambda x: group_mean_y[x], reverse=True)
    group_rank_by_mean_y_desc = sorted_bands

    category_sums: Dict[str, Dict[str, float]] = {}
    for r in records:
        fam = str(r.get("repair_family") or "")
        cost = float(r.get("repair_cost") or 0)
        if fam not in category_sums:
            category_sums[fam] = {"repair_cost": 0.0}
        category_sums[fam]["repair_cost"] += cost
    total_cat = sum(category_sums[f]["repair_cost"] for f in category_sums)
    category_share = {
        f: (category_sums[f]["repair_cost"] / total_cat if total_cat else 0.0) for f in category_sums
    }

    risk_by_band: Dict[str, List[float]] = {}
    for r in records:
        b = str(r.get(group_field) or "")
        risk_by_band.setdefault(b, []).append(float(r.get("risk_score") or 0))
    group_mean_risk = {b: sum(vs) / len(vs) if vs else 0.0 for b, vs in risk_by_band.items()}

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0
    median_all = _median(all_y) if all_y else 0.0

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": y_field},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": median_all,
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_specific": {
            "category_sums": category_sums,
            "category_share": category_share,
        },
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "multi_y_stats": {"risk_score": {"group_mean": group_mean_risk}},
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

    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")
    nf = len({str(r.get("repair_family")) for r in records if r.get("repair_family")})
    ns = len({str(r.get("repair_subcategory")) for r in records if r.get("repair_subcategory")})
    nb = len({str(r.get("vehicle_age_band")) for r in records if r.get("vehicle_age_band")})

    desc = (
        f"Two-layer pie chart (solid inner pie, outer ring). Inner: {nf} repair_family slices. "
        f"Outer: {ns} repair_subcategory slices \xd7 {nb} vehicle age bands. "
        f"Tooltip shows share within family and share of grand total. "
        f"Story: visible_leader={vl}, hidden_winner={hw}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Pie",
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
            "in_context_click",
            "getChartState",
        ],
        "qa_pairs": qa_pairs,
    }



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    legend_sel = _random_legend_hide(FAMILIES, rng)
    cfg["legend_selected"] = legend_sel
    cfg["visible_series"] = sorted([k for k, v in legend_sel.items() if v])
    cfg["hidden_series"] = sorted([k for k, v in legend_sel.items() if not v])
    active: Dict[str, str] = {
        "metric": rng.choice(["repair_cost", "risk_score"]),
        "focus": rng.choice(["", "new", "midlife", "old"]),
    }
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
        return False, f"no records in {data_path}"

    title = pick_title(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = resolve_default_pie_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    for qp in bundle["qa_pairs"]:
        ans = str(qp.get("answer", ""))
        if ans.startswith("ERROR"):
            return False, f"solution error {qp.get('id')}: {ans}"

    if len(bundle["qa_pairs"]) != QA_SAMPLE_SIZE:
        return False, f"expected {QA_SAMPLE_SIZE} qa_pairs, got {len(bundle['qa_pairs'])}"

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
    return True, f"{stem} (4 files, qa_pairs={QA_SAMPLE_SIZE})"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate pie02 HTML + QA JSON")
    ap.add_argument("data_path", nargs="?", type=Path)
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

    data_dir = args.data_dir or DEFAULT_DATA_DIR
    files: List[Path] = []
    if args.data_path:
        files = [args.data_path.resolve()]
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(data_dir.glob("*.json"))

    if not files:
        print("[error] no data json files found", file=sys.stderr)
        return 1

    layout_ids = (
        [x["id"] for x in get_layouts_for_chart(CHART_TYPE)]
        if args.all_layouts
        else [args.layout]
    )

    ok = 0
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p, args.output_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}", file=sys.stderr)

    print(
        json.dumps(
            {
                "ok": ok,
                "files": len(files),
                "layouts": layout_ids,
                "qa_pairs": QA_SAMPLE_SIZE,
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
