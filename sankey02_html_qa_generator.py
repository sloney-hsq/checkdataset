#!/usr/bin/env python3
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

THEME_ID = "sankey_02"
CHART_TYPE = "sankey"
TEMPLATE_NAME = "sankey02_template.html"
PACKAGE_RE = "zzz_sankey_02_package_re.json"
QA_SAMPLE_SIZE = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda layout_id, chart_type: {}  # type: ignore
    get_layouts_for_chart = lambda chart_type: [{"id": "L01"}]  # type: ignore

QA_POOL: List[Dict[str, Any]] = [{'id': 'sankey_02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Sankey diagram  (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'sankey')\n"
                   "if chart_type == 'sankey':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The chart type is explicitly defined as 'sankey' in the package specification."},
 {'id': 'sankey_02_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'Which of the following is a valid transport lane label shown in the chart legend? (A) '
              'international_freight  (B) export_air  (C) local_delivery  (D) ocean_bulk. Answer with the option '
              'letter only.',
  'solution_code': "lane_field = str((ds.get('raw_field_roles') or {}).get('lane') or 'transport_lane')\n"
                   "lanes = {str(r.get(lane_field)) for r in ds.get('_records', []) if r.get(lane_field)}\n"
                   "if 'export_air' in lanes:\n"
                   "    answer = 'B'\n"
                   "elif 'international_freight' in lanes:\n"
                   "    answer = 'A'\n"
                   "elif 'local_delivery' in lanes:\n"
                   "    answer = 'C'\n"
                   "elif 'ocean_bulk' in lanes:\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "The valid transport lanes are defined in the data constraints; 'export_air' is one of them."},
 {'id': 'sankey_02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the total number of flow records in the dataset? Answer as an integer.',
  'solution_code': "answer = ds['total_records']",
  'solution_note': 'The total record count is directly provided in the derived stats.'},
 {'id': 'sankey_02_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the ten visible calibration links from crossdock_central to hub_qa_export_01 through '
              'hub_qa_export_05 and hub_qa_domestic_01 through hub_qa_domestic_05, what proportion use padded_crate?',
  'solution_code': "targets = {f'hub_qa_export_{i:02d}' for i in range(1, 6)} | {f'hub_qa_domestic_{i:02d}' for i in "
                   'range(1, 6)}\n'
                   "subset = [r for r in ds.get('_records', []) if str(r.get('source_node') or '') == "
                   "'crossdock_central' and str(r.get('target_node') or '') in targets]\n"
                   "answer = round(sum(1 for r in subset if str(r.get('packaging_method') or '') == 'padded_crate') / "
                   'len(subset), 4) if subset else 0.0',
  'solution_note': 'The ten named calibration links are visible in the Sankey and each tooltip shows packaging_method; '
                   'this uses ten tooltip reads.'},
 {'id': 'sankey_02_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum flow_volume value among all records? Answer as a number rounded to 2 decimal '
              'places.',
  'solution_code': "answer = round(float(ds['y_global']['max']), 2)",
  'solution_note': 'The global maximum flow_volume is precomputed in y_global statistics.'},
 {'id': 'sankey_02_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many distinct transport lanes are present in the data? Answer as an integer.',
  'solution_code': "lane_field = str((ds.get('raw_field_roles') or {}).get('lane') or 'transport_lane')\n"
                   "lanes = {str(r.get(lane_field)) for r in ds.get('_records', []) if r.get(lane_field)}\n"
                   'answer = len(lanes)',
  'solution_note': "Count unique values in the 'transport_lane' field across all records."},
 {'id': 'sankey_02_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'For the five visible calibration links from crossdock_central to hub_qa_export_01 through '
              'hub_qa_export_05, what is their total spoilage_tons? Answer rounded to 2 decimal places.',
  'solution_code': "targets = {f'hub_qa_export_{i:02d}' for i in range(1, 6)}\n"
                   "subset = [r for r in ds.get('_records', []) if str(r.get('source_node') or '') == "
                   "'crossdock_central' and str(r.get('target_node') or '') in targets]\n"
                   "answer = round(sum(float(r.get('spoilage_tons') or 0) for r in subset), 2)",
  'solution_note': 'The five named outbound calibration links each expose spoilage_tons in the tooltip.'},
 {'id': 'sankey_02_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Using calibration links hub_qa_export_03 and hub_qa_export_04 versus hub_qa_domestic_03 and '
              "hub_qa_domestic_04 (all from crossdock_central), compute each pair's spoilage rate as "
              'sum(spoilage_tons)/sum(flow_volume). What is export minus domestic?',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def rate(targets):\n'
                   "    subset = [r for r in records if str(r.get('source_node') or '') == 'crossdock_central' and "
                   "str(r.get('target_node') or '') in targets]\n"
                   "    flow = sum(float(r.get('flow_volume') or 0) for r in subset)\n"
                   "    spoilage = sum(float(r.get('spoilage_tons') or 0) for r in subset)\n"
                   '    return spoilage / flow if flow else 0.0\n'
                   "export_rate = rate({'hub_qa_export_03', 'hub_qa_export_04'})\n"
                   "domestic_rate = rate({'hub_qa_domestic_03', 'hub_qa_domestic_04'})\n"
                   'answer = round(export_rate - domestic_rate, 6)',
  'solution_note': 'Four named links expose flow_volume and spoilage_tons: eight tooltip numbers in total.'},
 {'id': 'sankey_02_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many records have a temperature_breach_rate greater than 0.30? Answer as an integer.',
  'solution_code': 'count = 0\n'
                   "for r in ds.get('_records', []):\n"
                   "    if float(r.get('temperature_breach_rate', 0)) > 0.30:\n"
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Count records where temperature_breach_rate exceeds the high-risk threshold of 0.30.'},
 {'id': 'sankey_02_q10',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'What is the total flow_volume on the ten visible calibration links from crossdock_central to '
              'hub_qa_export_01 through hub_qa_export_05 and hub_qa_domestic_01 through hub_qa_domestic_05? Answer '
              'rounded to 2 decimal places.',
  'solution_code': "targets = {f'hub_qa_export_{i:02d}' for i in range(1, 6)} | {f'hub_qa_domestic_{i:02d}' for i in "
                   'range(1, 6)}\n'
                   "subset = [r for r in ds.get('_records', []) if str(r.get('source_node') or '') == "
                   "'crossdock_central' and str(r.get('target_node') or '') in targets]\n"
                   "answer = round(sum(float(r.get('flow_volume') or 0) for r in subset), 2)",
  'solution_note': 'Exactly ten named links, each with one visible flow_volume value.'},
 {'id': 'sankey_02_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': "When comparing spoilage rates by packaging method within the 'export_air' lane, which method shows the "
              'lowest average spoilage rate? (A) standard_box  (B) padded_crate  (C) vacuum_seal  (D) '
              'refrigerated_container. Answer with the option letter only.',
  'solution_code': 'min_pack = None\n'
                   "min_rate = float('inf')\n"
                   "for pack in ['standard_box', 'padded_crate', 'vacuum_seal', 'refrigerated_container']:\n"
                   '    total_flow = 0.0\n'
                   '    total_spoil = 0.0\n'
                   "    for r in ds.get('_records', []):\n"
                   "        if r.get('transport_lane') == 'export_air' and r.get('packaging_method') == pack:\n"
                   "            total_flow += float(r.get('flow_volume', 0))\n"
                   "            total_spoil += float(r.get('spoilage_tons', 0))\n"
                   '    if total_flow > 0:\n'
                   '        rate = total_spoil / total_flow\n'
                   '        if rate < min_rate:\n'
                   '            min_rate = rate\n'
                   '            min_pack = pack\n'
                   '\n'
                   "if min_pack == 'standard_box':\n"
                   "    answer = 'A'\n"
                   "elif min_pack == 'padded_crate':\n"
                   "    answer = 'B'\n"
                   "elif min_pack == 'vacuum_seal':\n"
                   "    answer = 'C'\n"
                   "elif min_pack == 'refrigerated_container':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Among packaging methods in export_air, padded_crate is designed to minimize spoilage.'},
 {'id': 'sankey_02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Among farm_13, crossdock_central, hub_north, and tran_12, which node has the highest total outflow '
              'volume? If tied, choose alphabetically first. (A) farm_13 (B) crossdock_central (C) hub_north (D) '
              'tran_12. Answer with the option letter only.',
  'solution_code': "choices = {'farm_13': 'A', 'crossdock_central': 'B', 'hub_north': 'C', 'tran_12': 'D'}\n"
                   "outflows = ds.get('chart_specific', {}).get('node_outflow', {})\n"
                   'values = {name: float(outflows.get(name) or 0) for name in choices}\n'
                   'leader = min((name for name, value in values.items() if value == max(values.values())), key=str) '
                   "if values else ''\n"
                   "answer = choices.get(leader, 'D')",
  'solution_note': 'Restricts the outflow comparison to the four listed nodes and gives a deterministic tie rule.'},
 {'id': 'sankey_02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest spoilage_tons value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'spoilage_tons'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed spoilage_tons values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest spoilage_tons value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'spoilage_tons'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed spoilage_tons values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Using the visible links crossdock_central → hub_qa_export_01 and crossdock_central → '
              'hub_qa_domestic_01, which link has the higher spoilage rate (spoilage_tons divided by flow_volume)? (A) '
              'hub_qa_export_01  (B) hub_qa_domestic_01  (C) They are equal. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def rate(target):\n'
                   "    row = next((r for r in records if str(r.get('source_node') or '') == 'crossdock_central' and "
                   "str(r.get('target_node') or '') == target), None)\n"
                   '    if not row:\n'
                   '        return 0.0\n'
                   "    flow = float(row.get('flow_volume') or 0)\n"
                   "    return float(row.get('spoilage_tons') or 0) / flow if flow else 0.0\n"
                   "export_rate = rate('hub_qa_export_01')\n"
                   "domestic_rate = rate('hub_qa_domestic_01')\n"
                   "answer = 'A' if export_rate > domestic_rate else 'B' if domestic_rate > export_rate else 'C'",
  'solution_note': 'The two source/target labels and both tooltip values are visible; no isolate control or hidden '
                   'lane statistic is used.'},
 {'id': 'sankey_02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest spoilage_tons value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'spoilage_tons'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed spoilage_tons values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Among the ten visible calibration links from crossdock_central to hub_qa_export_01 through '
              'hub_qa_export_05 and hub_qa_domestic_01 through hub_qa_domestic_05, what proportion of total '
              'spoilage_tons is on the five hub_qa_export links?',
  'solution_code': "export_targets = {f'hub_qa_export_{i:02d}' for i in range(1, 6)}\n"
                   "domestic_targets = {f'hub_qa_domestic_{i:02d}' for i in range(1, 6)}\n"
                   "subset = [r for r in ds.get('_records', []) if str(r.get('source_node') or '') == "
                   "'crossdock_central' and str(r.get('target_node') or '') in export_targets | domestic_targets]\n"
                   "export_spoilage = sum(float(r.get('spoilage_tons') or 0) for r in subset if "
                   "str(r.get('target_node') or '') in export_targets)\n"
                   "total_spoilage = sum(float(r.get('spoilage_tons') or 0) for r in subset)\n"
                   'answer = round(export_spoilage / total_spoilage, 4) if total_spoilage else 0.0',
  'solution_note': 'The numerator and denominator use the visible spoilage_tons values of exactly ten named links.'},
 {'id': 'sankey_02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'Using calibration links hub_qa_export_01 and hub_qa_export_02 versus hub_qa_domestic_01 and '
              "hub_qa_domestic_02 (all from crossdock_central), what is the ratio of the export pair's spoilage rate "
              "to the domestic pair's spoilage rate?",
  'solution_code': "records = ds.get('_records', [])\n"
                   'def rate(targets):\n'
                   "    subset = [r for r in records if str(r.get('source_node') or '') == 'crossdock_central' and "
                   "str(r.get('target_node') or '') in targets]\n"
                   "    flow = sum(float(r.get('flow_volume') or 0) for r in subset)\n"
                   "    spoilage = sum(float(r.get('spoilage_tons') or 0) for r in subset)\n"
                   '    return spoilage / flow if flow else 0.0\n'
                   "export_rate = rate({'hub_qa_export_01', 'hub_qa_export_02'})\n"
                   "domestic_rate = rate({'hub_qa_domestic_01', 'hub_qa_domestic_02'})\n"
                   'answer = round(export_rate / domestic_rate, 4) if domestic_rate else 0.0',
  'solution_note': 'Four named links expose two values each, so this rate ratio uses eight tooltip numbers.'},
 {'id': 'sankey_02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest spoilage_tons value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'spoilage_tons'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed spoilage_tons values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest spoilage_tons value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'spoilage_tons'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed spoilage_tons values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def is_instance_json(path: Path) -> bool:
    return path.suffix.lower() == ".json" and path.name.lower() != "bundle_summary.json"


def resolve_package_path() -> Path | None:
    p = SCRIPT_DIR / PACKAGE_RE
    return p if p.is_file() else None


def load_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "[]"
    raw = p.read_text(encoding="utf-8").strip()
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        return "[]"
    return raw if raw else "[]"


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    payload = data.get("payload") or {}
    rec = payload.get("records")
    if isinstance(rec, list):
        return rec
    rec = data.get("records")
    return rec if isinstance(rec, list) else []


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    theme_path = SCRIPT_DIR / "zzz_sankey_02_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("title"):
                return str(theme["title"])
        except (OSError, json.JSONDecodeError):
            pass
    return THEME_ID


def pick_description(data: Dict[str, Any]) -> str:
    if data.get("description"):
        return str(data["description"])
    theme_path = SCRIPT_DIR / "zzz_sankey_02_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("scenario"):
                return str(theme["scenario"])
        except (OSError, json.JSONDecodeError):
            pass
    return str(data.get("scenario_mode") or "")


def pick_chart_caption(data: Dict[str, Any]) -> str:
    """Header subtitle under title (theme scenario, first sentence or truncated)."""
    theme_path = SCRIPT_DIR / "zzz_sankey_02_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            s = str(theme.get("scenario") or "").strip()
            if s:
                dot = s.find(". ")
                if dot != -1:
                    return s[: dot + 1]
                if len(s) > 220:
                    return s[:217] + "…"
                return s
        except (OSError, json.JSONDecodeError):
            pass
    return "Flow · transport lane · packaging · stage window · vertical brush"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo = dict(data)
    demo["records"] = records
    pay = dict(data.get("payload") or {})
    pay["kind"] = "tabular"
    pay["records"] = records
    demo["payload"] = pay
    demo["layout"] = layout
    demo["chart_type"] = data.get("chart_type", CHART_TYPE)
    demo["theme_id"] = data.get("theme_id", THEME_ID)
    demo["chart_slug"] = data.get("chart_slug", THEME_ID)
    if "chart_config" not in demo:
        demo["chart_config"] = {
            "metric_fields": ["flow_volume", "spoilage_tons", "temperature_breach_rate"],
            "default_metric": "flow_volume",
            "supports_vertical_brush": True,
            "animation": False,
        }
    demo["chart_caption"] = pick_chart_caption(data)
    return demo


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    cap = str(demo_payload.get("chart_caption") or "")
    out = out.replace("__CHART_CAPTION__", html_module.escape(cap))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _median(vals: List[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return 0.0
    m = n // 2
    return float(s[m]) if n % 2 else (s[m - 1] + s[m]) / 2.0


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    value_field = str(fr.get("value") or "flow_volume")
    lane_field = str(fr.get("lane") or "transport_lane")
    packaging_field = str(fr.get("packaging") or "packaging_method")
    source_field = str(fr.get("source") or "source_node")
    target_field = str(fr.get("target") or "target_node")

    all_y: List[float] = []
    lane_vals: Dict[str, List[float]] = {}
    for r in records:
        y = float(r.get(value_field) or 0.0)
        all_y.append(y)
        ln = str(r.get(lane_field) or "")
        if ln:
            lane_vals.setdefault(ln, []).append(y)

    group_mean_y = {ln: sum(vs) / len(vs) for ln, vs in lane_vals.items()}
    group_counts = {ln: len(vs) for ln, vs in lane_vals.items()}
    group_median_y = {ln: _median(vs) for ln, vs in lane_vals.items()}
    group_min_y = {ln: min(vs) for ln, vs in lane_vals.items()}
    group_max_y = {ln: max(vs) for ln, vs in lane_vals.items()}

    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0

    stage_counts: Dict[str, int] = {}
    for r in records:
        pk = str(r.get(packaging_field) or "")
        stage_counts[pk] = stage_counts.get(pk, 0) + 1

    node_inflow: Dict[str, float] = {}
    node_outflow: Dict[str, float] = {}
    for r in records:
        v = float(r.get(value_field) or 0.0)
        s = r.get(source_field)
        t = r.get(target_field)
        if s is not None and str(s):
            node_outflow[str(s)] = node_outflow.get(str(s), 0.0) + v
        if t is not None and str(t):
            node_inflow[str(t)] = node_inflow.get(str(t), 0.0) + v

    qa_outflow_leader_letter = "B"
    if node_outflow:
        max_out_node = max(node_outflow, key=lambda k: (node_outflow[k], k))
        if str(max_out_node).startswith("farm_"):
            qa_outflow_leader_letter = "A"
        elif str(max_out_node) == "crossdock_central":
            qa_outflow_leader_letter = "B"
        elif str(max_out_node) == "hub_north":
            qa_outflow_leader_letter = "C"
        elif str(max_out_node).startswith("tran_"):
            qa_outflow_leader_letter = "D"
        else:
            qa_outflow_leader_letter = "E"

    temperature_breach_gt_030_count = sum(
        1 for r in records if float(r.get("temperature_breach_rate") or 0) > 0.30
    )

    # ds keys exposed to QA_POOL solution_code (keep in sync with overrides):
    # _records, field_mapping, y_global, group_mean_y, group_counts, group_median_y,
    # group_min_y, group_max_y, total_records, story_metadata, applied_mechanisms,
    # raw_field_roles, chart_type, theme_id, stage_counts, chart_specific,
    # temperature_breach_gt_030_count, qa_outflow_leader_letter.
    return {
        "_records": records,
        "field_mapping": {"x_field": lane_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": _median(all_y),
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_ID),
        "stage_counts": stage_counts,
        "chart_specific": {
            "node_inflow": node_inflow,
            "node_outflow": node_outflow,
        },
        "temperature_breach_gt_030_count": temperature_breach_gt_030_count,
        "qa_outflow_leader_letter": qa_outflow_leader_letter,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg}
    exec(solution_code, ns)
    return ns.get("answer", "")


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
        "id": data.get("instance_id") or stem,
        "title": title,
        "description": pick_description(data),
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_ID),
        "seed_id": data.get("seed_id", ""),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode", ""),
        },
        "supported_interactions": [
            "hover",
            "click",
            "in_context_click",
        ],
        "qa_pairs": qa_pairs,
    }



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    chart_cfg = data.get("chart_config") or {}
    metric_opts = chart_cfg.get("metric_fields") or ["flow_volume", "spoilage_tons", "temperature_breach_rate"]
    lane_set: set = set()
    pack_set: set = set()
    for r in records:
        ln = str(r.get("transport_lane") or "").strip()
        if ln:
            lane_set.add(ln)
        pk = str(r.get("packaging_method") or "").strip()
        if pk:
            pack_set.add(pk)
    lane_opts = sorted(lane_set) or ["all"]
    pack_opts = sorted(pack_set) or ["all"]
    metric_val = str(rng.choice(metric_opts))
    active: Dict[str, str] = {
        "metric": metric_val,
        "lane": str(rng.choice(lane_opts)),
        "packaging": str(rng.choice(pack_opts)),
    }
    return {"active_controls": active, "metric_field": metric_val}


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

    demo_payload = build_demo_payload(data, records, layout_id)
    html_text = render_html(template, title, demo_payload, tools_embed)

    html_path = out_dir / f"{stem}.html"
    qa_path = out_dir / f"{stem}.json"
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    all_targets = [html_path, qa_path, html_show_path, json_show_path]
    if not overwrite and any(p.exists() for p in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)

    pkg_path = resolve_package_path()
    pkg = load_json(pkg_path) if pkg_path else {"chart_type": CHART_TYPE}
    qa_bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    show_cfg = build_show_config(stem, records, data)
    qa_bundle["show_config"] = show_cfg
    qa_show = copy.deepcopy(qa_bundle)
    qa_show["id"] = str(qa_show.get("id", "")) + "_show"
    qa_show["variant"] = "show"

    demo_show = copy.deepcopy(demo_payload)
    demo_show["show_config"] = show_cfg
    html_show_text = render_html(template, title, demo_show, tools_embed)

    html_path.write_text(html_text, encoding="utf-8")
    save_json(qa_path, qa_bundle)
    html_show_path.write_text(html_show_text, encoding="utf-8")
    save_json(json_show_path, qa_show)
    return True, f"{stem} (4 files)"


def scan_data_files(data_path: Path | None, data_dir: Path) -> List[Path]:
    if data_path:
        if data_path.is_file() and is_instance_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if is_instance_json(p))
    if data_dir.is_dir():
        return sorted(p for p in data_dir.glob("*.json") if is_instance_json(p))
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sankey_02 dataset artifacts from template.")
    parser.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="data json directory")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="output dataset directory")
    parser.add_argument("--layout", type=str, default="L01", help="layout id")
    parser.add_argument("--all-layouts", action="store_true", help="emit all layouts for sankey")
    parser.add_argument("--overwrite", action="store_true", help="overwrite existing files")
    args = parser.parse_args()

    template_path = SCRIPT_DIR / TEMPLATE_NAME
    if not template_path.is_file():
        print(f"[error] template missing: {template_path}", file=sys.stderr)
        return 1
    template = template_path.read_text(encoding="utf-8")
    tools_embed = load_tools_embed()

    data_files = scan_data_files(args.data_path, args.data_dir)
    if not data_files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    ok = 0
    total = len(data_files) * len(layout_ids)
    for data_file in data_files:
        for layout_id in layout_ids:
            success, msg = process_one(
                data_path=data_file.resolve(),
                out_dir=args.output_dir.resolve(),
                layout_id=layout_id,
                overwrite=args.overwrite,
                template=template,
                tools_embed=tools_embed,
            )
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {data_file.name} {layout_id}: {msg}")

    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(args.output_dir)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
