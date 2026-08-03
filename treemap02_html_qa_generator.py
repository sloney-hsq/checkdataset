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

THEME_ID = "treemap_02"
CHART_TYPE = "treemap"
TEMPLATE_NAME = "treemap02_template.html"
PACKAGE_NAME = "zzz_treemap_02_package_re.json"
# Treemap: no ECharts dataZoom — do not emit data_zoom in show_config (SKILL rule 2 skip).
HAS_DATA_ZOOM = False
METRIC_FIELDS = ["shipped_units", "recovered_margin_loss"]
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

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道；A / _show 共享 deepcopy 后同一组 10 题
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'treemap_02_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to visualize the warehouse network data? (A) Bar chart (B) Line chart (C) '
              'Treemap (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'treemap')\n"
                   "if chart_type == 'treemap':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'treemap' in the package specification."},
 {'id': 'treemap_02_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'In the default view, what determines the area of each rectangle in the treemap? (A) loss_rate (B) '
              'recovered_margin_loss (C) shipped_units (D) temperature_breach_count. Answer with the option letter '
              'only.',
  'solution_code': "default_metric = (pkg.get('chart_config') or {}).get('default_metric', 'shipped_units')\n"
                   "if default_metric == 'shipped_units':\n"
                   "    answer = 'C'\n"
                   "elif default_metric == 'loss_rate':\n"
                   "    answer = 'A'\n"
                   "elif default_metric == 'recovered_margin_loss':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The default metric for area encoding is 'shipped_units' as per chart_config."},
 {'id': 'treemap_02_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum shipped_units value among leaf warehouses in Central Belt > ambient_storage? Answer '
              'as a decimal rounded to 2 places.',
  'solution_code': "records=ds.get('_records',[])\n"
                   "values=[float(r.get('shipped_units') or 0) for r in records if int(r.get('level_depth') or 0) >= 3 "
                   "and str(r.get('logistics_zone') or '') == 'central_belt' and str(r.get('warehouse_type') or '') == "
                   "'ambient_storage']\n"
                   'answer=round(max(values),2) if values else 0.0',
  'solution_note': 'Filters actual leaf warehouses by logistics_zone=central_belt and warehouse_type=ambient_storage.'},
 {'id': 'treemap_02_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum shipped_units among all individual warehouses (leaf nodes)? Answer as an integer '
              'rounded to the nearest whole number (e.g. 123456).',
  'solution_code': "max_value = ds['chart_specific']['leaf_value_stats']['max']\nanswer = round(max_value)",
  'solution_note': 'The leaf_value_stats contains the max shipped_units across all leaf records.'},
 {'id': 'treemap_02_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Are there any refrigerated leaf warehouses in Rural Spoke? (A) Yes (B) No. Answer with the option '
              'letter only.',
  'solution_code': "records=ds.get('_records',[])\n"
                   "answer='A' if any(int(r.get('level_depth') or 0)>=3 and str(r.get('logistics_zone') or '') == "
                   "'rural_spoke' and str(r.get('warehouse_type') or '') == 'refrigerated' for r in records) else 'B'",
  'solution_note': 'Uses the actual leaf, logistics_zone, and warehouse_type fields.'},
 {'id': 'treemap_02_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'How many logistics zones have a total shipped_units greater than 2,000,000? Answer as an integer (e.g. '
              '3).',
  'solution_code': "group_totals = ds['chart_specific']['group_totals']\n"
                   'count = sum(1 for total in group_totals.values() if total > 2000000)\n'
                   'answer = count',
  'solution_note': 'Count zones in group_totals exceeding 2 million shipped_units.'},
 {'id': 'treemap_02_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the absolute difference in total shipped_units between the North Corridor > ambient_storage '
              'branch and the Metro Hub > ambient_storage branch? Answer rounded to 2 decimal places.',
  'solution_code': 'def total(zone):\n'
                   "    return sum(float(r.get('shipped_units') or 0) for r in ds.get('_records', []) if "
                   "int(r.get('level_depth') or 0) >= 3 and str(r.get('logistics_zone') or '') == zone and "
                   "str(r.get('warehouse_type') or '') == 'ambient_storage')\n"
                   "answer = round(abs(total('north_corridor') - total('metro_hub')), 2)",
  'solution_note': 'Each named ambient_storage branch has 3-5 visible leaves, so the two branch totals use at most ten '
                   'tooltip values.'},
 {'id': 'treemap_02_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the maximum shipped_units value among leaf warehouses in Rural Spoke > ambient_storage? Answer '
              'rounded to 2 decimal places.',
  'solution_code': "records=ds.get('_records',[])\n"
                   "values=[float(r.get('shipped_units') or 0) for r in records if int(r.get('level_depth') or 0) >= 3 "
                   "and str(r.get('logistics_zone') or '') == 'rural_spoke' and str(r.get('warehouse_type') or '') == "
                   "'ambient_storage']\n"
                   'answer=round(max(values),2) if values else 0.0',
  'solution_note': 'Filters actual leaf warehouses by logistics_zone=rural_spoke and warehouse_type=ambient_storage.'},
 {'id': 'treemap_02_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many warehouses in the Central Belt zone have shipped_units above 500,000? Answer as an integer '
              '(e.g. 2).',
  'solution_code': "records = [r for r in ds.get('_records', []) if r.get('logistics_zone') == 'central_belt' and "
                   "int(r.get('level_depth') or 0) >= 3]\n"
                   "count = sum(1 for r in records if float(r.get('shipped_units', 0) or 0) > 500000)\n"
                   'answer = count',
  'solution_note': 'Filter Central Belt leaf records and count those exceeding 500k shipped_units.'},
 {'id': 'treemap_02_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the maximum shipped_units value among leaf warehouses in Central Belt > ambient_storage? Answer '
              'rounded to 2 decimal places.',
  'solution_code': "records=ds.get('_records',[])\n"
                   "values=[float(r.get('shipped_units') or 0) for r in records if int(r.get('level_depth') or 0) >= 3 "
                   "and str(r.get('logistics_zone') or '') == 'central_belt' and str(r.get('warehouse_type') or '') == "
                   "'ambient_storage']\n"
                   'answer=round(max(values),2) if values else 0.0',
  'solution_note': 'Filters actual leaf warehouses by logistics_zone=central_belt and warehouse_type=ambient_storage.'},
 {'id': 'treemap_02_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which logistics zone has the highest ratio of recovered_margin_loss to shipped_units, indicating '
              'highest risk per unit shipped? (A) Central Belt (B) North Corridor (C) Rural Spoke (D) Desert Outpost. '
              'Answer with the option letter only.',
  'solution_code': "zones = ['central_belt', 'north_corridor', 'rural_spoke', 'desert_outpost']\n"
                   "letters = {'central_belt': 'A', 'north_corridor': 'B', 'rural_spoke': 'C', 'desert_outpost': 'D'}\n"
                   "gt = ds['chart_specific']['group_totals']\n"
                   "gr = ds['chart_specific']['group_rml_totals']\n"
                   'best_zone = max(zones, key=lambda z: gr.get(z, 0) / gt[z] if gt.get(z) else 0.0)\n'
                   'answer = letters[best_zone]',
  'solution_note': 'Compare zone-level recovered_margin_loss / shipped_units from chart_specific aggregates.'},
 {'id': 'treemap_02_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'When the Area Metric control is set to recovered_margin_loss, which field determines treemap rectangle '
              'area? (A) shipped_units (B) recovered_margin_loss (C) loss_rate (D) temperature_breach_count. Answer '
              'with the option letter only.',
  'solution_code': "area_metric = 'recovered_margin_loss'\n"
                   "answer = {'shipped_units': 'A', 'recovered_margin_loss': 'B', 'loss_rate': 'C', "
                   "'temperature_breach_count': 'D'}[area_metric]",
  'solution_note': 'The question specifies the Area Metric control state; the template uses that selected metric as '
                   'rectangle area.'},
 {'id': 'treemap_02_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Among zones, does Central Belt have the lowest recovered_margin_loss per shipped_unit across leaf '
              'warehouses? This question defines loss-adjusted performance as recovered_margin_loss divided by '
              'shipped_units. (A) Yes (B) No (C) Cannot be determined (D) Only for ambient storage. Answer with the '
              'option letter only.',
  'solution_code': 'zones = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if int(r.get('level_depth') or 0) >= 3:\n"
                   "        zone = str(r.get('logistics_zone') or '')\n"
                   '        if zone:\n'
                   '            entry = zones.setdefault(zone, [0.0, 0.0])\n'
                   "            entry[0] += float(r.get('recovered_margin_loss') or 0)\n"
                   "            entry[1] += float(r.get('shipped_units') or 0)\n"
                   'risk = {zone: loss / shipped for zone, (loss, shipped) in zones.items() if shipped}\n'
                   "healthiest = min(risk, key=risk.get) if risk else ''\n"
                   "answer = 'A' if healthiest == 'central_belt' else ('B' if healthiest else 'C')",
  'solution_note': 'States the exact loss-adjusted performance metric already computed by the solution code.'},
 {'id': 'treemap_02_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the warehouse type that dominates by shipped_units also dominate by recovered_margin_loss? (A) Yes '
              '(B) No (C) Only in Central Belt (D) Depends on the zone. Answer with the option letter only.',
  'solution_code': 'shipped = {}\n'
                   'loss = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if int(r.get('level_depth') or 0) >= 3:\n"
                   "        warehouse_type = str(r.get('warehouse_type') or '')\n"
                   '        if warehouse_type:\n'
                   '            shipped[warehouse_type] = shipped.get(warehouse_type, 0.0) + '
                   "float(r.get('shipped_units') or 0)\n"
                   '            loss[warehouse_type] = loss.get(warehouse_type, 0.0) + '
                   "float(r.get('recovered_margin_loss') or 0)\n"
                   "shipped_leader = max(shipped, key=shipped.get) if shipped else ''\n"
                   "loss_leader = max(loss, key=loss.get) if loss else ''\n"
                   "answer = 'A' if shipped_leader and shipped_leader == loss_leader else ('B' if shipped_leader and "
                   "loss_leader else 'D')",
  'solution_note': 'Trap: ambient_storage dominates area but refrigerated dominates risk, showing a reversal.'},
 {'id': 'treemap_02_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Within Central Belt, do refrigerated leaf warehouses have both lower mean shipped_units and higher mean '
              'loss_rate than ambient_storage leaf warehouses? (A) Yes (B) No (C) One comparison cannot be made (D) '
              'Data unavailable. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if int(r.get('level_depth') or 0) >= 3 and "
                   "str(r.get('logistics_zone') or '') == 'central_belt']\n"
                   'def mean(kind, field):\n'
                   "    values = [float(r.get(field) or 0) for r in rows if str(r.get('warehouse_type') or '') == "
                   'kind]\n'
                   '    return sum(values) / len(values) if values else None\n'
                   "refrigerated_volume = mean('refrigerated', 'shipped_units')\n"
                   "ambient_volume = mean('ambient_storage', 'shipped_units')\n"
                   "refrigerated_loss = mean('refrigerated', 'loss_rate')\n"
                   "ambient_loss = mean('ambient_storage', 'loss_rate')\n"
                   'if None in (refrigerated_volume, ambient_volume, refrigerated_loss, ambient_loss):\n'
                   "    answer = 'D'\n"
                   'elif refrigerated_volume < ambient_volume and refrigerated_loss > ambient_loss:\n'
                   "    answer = 'A'\n"
                   'elif refrigerated_volume == ambient_volume or refrigerated_loss == ambient_loss:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Replaces a causal explanation with the two explicit, visible comparisons that describe the masking '
                   'pattern.'},
 {'id': 'treemap_02_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Does the largest zone by total shipped_units also have the highest recovered_margin_loss per '
              'shipped_unit among leaf warehouses? (A) No (B) Yes (C) Cannot be determined (D) Shipped_units '
              'correlates perfectly with risk. Answer with the option letter only.',
  'solution_code': 'zones={}\n'
                   "for r in ds.get('_records',[]):\n"
                   "    if int(r.get('level_depth') or 0)>=3:\n"
                   "        zone=str(r.get('logistics_zone') or '')\n"
                   '        if zone:\n'
                   "            total=zones.setdefault(zone,[0.0,0.0]); total[0]+=float(r.get('shipped_units') or 0); "
                   "total[1]+=float(r.get('recovered_margin_loss') or 0)\n"
                   'if not zones or any(total[0] == 0 for total in zones.values()):\n'
                   "    answer='C'\n"
                   'else:\n'
                   '    largest=max(zones,key=lambda zone:zones[zone][0])\n'
                   '    riskiest=max(zones,key=lambda zone:zones[zone][1]/zones[zone][0])\n'
                   "    answer='B' if largest==riskiest else 'A'",
  'solution_note': 'Defines risk concentration as recovered_margin_loss per shipped unit and gives the exact '
                   'comparison in the question.'},
 {'id': 'treemap_02_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the loss_rate of the leaf warehouse with the highest recovered_margin_loss? Answer as a decimal '
              'rounded to 4 places.',
  'solution_code': "leaves = [r for r in ds.get('_records', []) if int(r.get('level_depth') or 0) >= 3 and "
                   "r.get('recovered_margin_loss') is not None and r.get('loss_rate') is not None]\n"
                   "leader = max(leaves, key=lambda r: float(r.get('recovered_margin_loss') or 0)) if leaves else "
                   'None\n'
                   "answer = round(float(leader.get('loss_rate') or 0), 4) if leader else 0.0",
  'solution_note': 'Defines the selected leaf by the explicit recovered_margin_loss criterion before reporting its '
                   'loss_rate.'},
 {'id': 'treemap_02_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "How many temperature breaches occurred in the Central Belt's refrigerated warehouses? Answer as an "
              'integer (e.g. 45).',
  'solution_code': "records = [r for r in ds.get('_records', []) if r.get('logistics_zone') == 'central_belt' and "
                   "r.get('warehouse_type') == 'refrigerated' and int(r.get('level_depth') or 0) >= 3]\n"
                   "total_breaches = sum(int(r.get('temperature_breach_count') or 0) for r in records)\n"
                   'answer = total_breaches',
  'solution_note': 'Sum temperature_breach_count for all Central Belt refrigerated leaf records.'},
 {'id': 'treemap_02_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'When inspecting Rural Spoke in the treemap, which visible tooltip metric directly measures the rate of '
              'loss? (A) Shipped units (B) Recovered margin loss (C) Loss rate (D) Temperature breaches. Answer with '
              'the option letter only.',
  'solution_code': "records=ds.get('_records',[])\nanswer='C' if any('loss_rate' in r for r in records) else 'A'",
  'solution_note': 'loss_rate is the visible field whose name and tooltip meaning directly represent a rate of loss.'},
 {'id': 'treemap_02_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When switching from shipped_units to recovered_margin_loss, does the Central Belt zone remain the '
              'largest? (A) Yes (B) No (C) Only its refrigerated part grows (D) It disappears. Answer with the option '
              'letter only.',
  'solution_code': "gr = ds['chart_specific']['group_rml_totals']\n"
                   'if not gr:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   '    top_rml = max(gr, key=lambda z: gr[z])\n'
                   "    answer = 'A' if top_rml == 'central_belt' else 'B'",
  'solution_note': 'Yes if central_belt has the highest zone-level recovered_margin_loss among all zones.'}]

def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _zone_options(records: List[Dict[str, Any]]) -> List[str]:
    zones = sorted(
        {
            str(r.get("logistics_zone") or "")
            for r in records
            if int(r.get("level_depth") or 0) == 1 and str(r.get("logistics_zone") or "").strip()
        }
    )
    return ["all"] + zones


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    del data
    rng = random.Random(_deterministic_seed(stem))
    metric = rng.choice(METRIC_FIELDS)
    config: Dict[str, Any] = {
        "active_controls": {
            "metric": metric,
            "division": rng.choice(_zone_options(records)),
        },
        "metric_field": metric,
    }
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        config["data_zoom"] = {"start": start, "end": end}
    return config


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def is_instance_json(path: Path) -> bool:
    return path.suffix.lower() == ".json" and path.name.lower() != "bundle_summary.json"


def load_echarts_tools_embed() -> str:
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
    records = payload.get("records")
    if isinstance(records, list):
        return records
    records = data.get("records")
    return records if isinstance(records, list) else []


def extract_hierarchy_root(data: Dict[str, Any]) -> Dict[str, Any]:
    payload = data.get("payload") or {}
    root = payload.get("hierarchy_root")
    if isinstance(root, dict) and root.get("children"):
        return root
    top = data.get("hierarchy_root")
    if isinstance(top, dict) and top.get("children"):
        return top
    return {}


def _to_float(v: Any, fallback: float) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return fallback


def rebuild_hierarchy_root(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Build payload.hierarchy_root from flat records when the source JSON omits it
    (e.g. legacy exports with only payload.records).
    """
    if not records:
        return {}

    nodes: Dict[str, Dict[str, Any]] = {}
    parent_of: Dict[str, str] = {}
    order: List[str] = []
    depth_map: Dict[str, int] = {}

    for r in records:
        nid = str(r.get("node_id") or "").strip()
        if not nid or nid in nodes:
            continue

        depth = int(r.get("level_depth") or 0)
        depth_map[nid] = depth
        node: Dict[str, Any] = {
            "name": str(r.get("node_name") or r.get("warehouse_id") or nid),
            "node_id": nid,
            "logistics_zone": r.get("logistics_zone"),
            "warehouse_type": r.get("warehouse_type"),
            "value": [
                _to_float(r.get("shipped_units"), 0.0),
                _to_float(r.get("loss_rate"), 0.0),
                _to_float(r.get("recovered_margin_loss"), 0.0),
            ],
            "recovered_margin_loss": _to_float(r.get("recovered_margin_loss"), 0.0),
            "loss_rate": _to_float(r.get("loss_rate"), 0.0),
            "temperature_breach_count": int(r.get("temperature_breach_count") or 0),
            "children": [],
        }
        if depth >= 3:
            node["warehouse_id"] = str(r.get("warehouse_id") or "").strip() or nid
            if r.get("stage_code"):
                node["stage_code"] = r.get("stage_code")
            if r.get("stage_label"):
                node["stage_label"] = r.get("stage_label")

        nodes[nid] = node
        parent_of[nid] = str(r.get("parent_id") or "").strip()
        order.append(nid)

    if not nodes:
        return {}

    roots: List[str] = []
    for nid in order:
        pid = parent_of.get(nid, "")
        if pid and pid in nodes and pid != nid:
            nodes[pid]["children"].append(nodes[nid])
        else:
            roots.append(nid)

    root_id = "ROOT" if "ROOT" in nodes else ""
    if not root_id:
        for cand in roots:
            if depth_map.get(cand) == 0:
                root_id = cand
                break
    if not root_id and roots:
        root_id = roots[0]
    if not root_id:
        root_id = order[0]

    def _cleanup(node: Dict[str, Any]) -> None:
        kids = node.get("children") or []
        for ch in kids:
            _cleanup(ch)
        if not kids:
            node.pop("children", None)

    root = nodes[root_id]
    _cleanup(root)
    return root if isinstance(root, dict) and (root.get("children") or []) else {}


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        try:
            pkg = load_json(pkg_path)
            title = (pkg.get("theme") or {}).get("title")
            if title:
                return str(title)
        except (OSError, json.JSONDecodeError):
            pass
    return THEME_ID


def pick_tagline(data: Dict[str, Any]) -> str:
    tagline = data.get("page_subtitle") or data.get("theme_tagline") or data.get("tagline")
    if tagline:
        return str(tagline).strip()
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return ""
    try:
        pkg = load_json(pkg_path)
        summary = (pkg.get("theme_spec") or {}).get("semantic_summary") or {}
        if summary.get("analytical_challenge"):
            return str(summary["analytical_challenge"]).strip()
        tensions = (pkg.get("theme") or {}).get("analysis_tensions") or []
        if tensions:
            return str(tensions[0]).strip()
    except (OSError, json.JSONDecodeError):
        pass
    return ""


def pick_description(data: Dict[str, Any]) -> str:
    if data.get("description"):
        return str(data["description"])
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        try:
            pkg = load_json(pkg_path)
            scenario = str((pkg.get("theme") or {}).get("scenario") or "").strip()
            if scenario:
                return scenario
        except (OSError, json.JSONDecodeError):
            pass
    return str(data.get("scenario_mode") or "")


def pick_chart_caption(data: Dict[str, Any]) -> str:
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        try:
            pkg = load_json(pkg_path)
            scenario = str((pkg.get("theme") or {}).get("scenario") or "").strip()
            if scenario:
                first_sentence = scenario.split(". ")[0].strip()
                if first_sentence:
                    return first_sentence if first_sentence.endswith(".") else first_sentence + "."
        except (OSError, json.JSONDecodeError):
            pass
    return "Area switches between shipped units and recovered margin loss; color encodes loss rate."


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo = dict(data)
    payload = dict(data.get("payload") or {})
    payload["kind"] = payload.get("kind") or "treemap_hierarchy"
    payload["records"] = records
    hr = payload.get("hierarchy_root")
    if not isinstance(hr, dict) or not hr.get("children"):
        ext = extract_hierarchy_root(data)
        if isinstance(ext, dict) and ext.get("children"):
            payload["hierarchy_root"] = ext
        else:
            rebuilt = rebuild_hierarchy_root(records)
            if isinstance(rebuilt, dict) and rebuilt.get("children"):
                payload["hierarchy_root"] = rebuilt
    demo["payload"] = payload
    demo["layout"] = layout
    demo["chart_type"] = data.get("chart_type", CHART_TYPE)
    demo["theme_id"] = data.get("theme_id", THEME_ID)
    demo["chart_slug"] = data.get("chart_slug", THEME_ID)
    if "chart_config" not in demo:
        demo["chart_config"] = {
            "metric_fields": METRIC_FIELDS,
            "default_metric": "shipped_units",
            "color_field": "loss_rate",
            "visual_dimension": {"shipped_units": 0, "loss_rate": 1, "recovered_margin_loss": 2},
            "animation": False,
        }
    demo["chart_caption"] = pick_chart_caption(data)
    return demo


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
        out = out.replace('<p class="subtitle" id="chartTagline">__TAGLINE__</p>', "")
    out = out.replace("__CHART_CAPTION__", html_module.escape(str(demo_payload.get("chart_caption") or "")))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def _median_float(vals: List[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    vf = str(fr.get("value") or fr.get("value_field") or "shipped_units")
    gf = str(fr.get("group") or fr.get("group_by_field") or "logistics_zone")

    leaves = [r for r in records if int(r.get("level_depth") or 0) >= 3]
    zone_rows = [r for r in records if int(r.get("level_depth") or 0) == 1]

    group_totals: Dict[str, float] = {}
    group_rml_totals: Dict[str, float] = {}
    for r in zone_rows:
        zk = str(r.get("logistics_zone") or "")
        if zk:
            group_totals[zk] = float(r.get(vf) or 0)
            group_rml_totals[zk] = float(r.get("recovered_margin_loss") or 0)

    leaf_vals = [float(r.get(vf) or 0) for r in leaves]
    leaf_value_stats = {
        "max": max(leaf_vals) if leaf_vals else 0.0,
        "min": min(leaf_vals) if leaf_vals else 0.0,
    }

    shipped_units_by_zone: Dict[str, float] = {}
    for r in leaves:
        zk = str(r.get("logistics_zone") or "")
        if not zk:
            continue
        shipped_units_by_zone[zk] = shipped_units_by_zone.get(zk, 0.0) + float(r.get("shipped_units") or 0)

    by_zone: Dict[str, List[float]] = {}
    for r in leaves:
        z = str(r.get(gf) or "")
        if not z:
            continue
        by_zone.setdefault(z, []).append(float(r.get(vf) or 0))

    group_mean_y = {z: sum(vs) / len(vs) for z, vs in by_zone.items()}
    group_counts = {z: len(vs) for z, vs in by_zone.items()}
    group_median_y = {z: _median_float(vs) for z, vs in by_zone.items()}
    group_min_y = {z: min(vs) if vs else 0.0 for z, vs in by_zone.items()}

    stage_counts: Dict[str, int] = {}
    for r in leaves:
        wt = str(r.get("warehouse_type") or "")
        if wt:
            stage_counts[wt] = stage_counts.get(wt, 0) + 1

    n_leaf = len(leaf_vals)
    y_global = {
        "max": max(leaf_vals) if leaf_vals else 0,
        "min": min(leaf_vals) if leaf_vals else 0,
        "mean": float(sum(leaf_vals) / n_leaf) if n_leaf else 0.0,
        "median": _median_float(leaf_vals),
    }

    x_field = gf
    y_field = vf

    return {
        "_records": records,
        "field_mapping": {"x_field": x_field, "y_field": y_field},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_ID),
        "stage_counts": stage_counts,
        "chart_specific": {
            "group_totals": group_totals,
            "group_rml_totals": group_rml_totals,
            "leaf_value_stats": leaf_value_stats,
            "shipped_units_by_zone": shipped_units_by_zone,
        },
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg}
    try:
        exec(solution_code, ns)
        return ns.get("answer", "")
    except Exception as exc:
        return f"ERROR: {exc}"


def resolve_pkg(data: Dict[str, Any], demo: Dict[str, Any]) -> Dict[str, Any]:
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg: Dict[str, Any] = {}
    if pkg_path.is_file():
        try:
            pkg = dict(load_json(pkg_path))
        except (OSError, json.JSONDecodeError):
            pkg = {}
    pkg.setdefault("chart_type", str(data.get("chart_type") or CHART_TYPE))
    cc = demo.get("chart_config")
    if isinstance(cc, dict):
        pkg.setdefault("chart_config", cc)
    else:
        pkg.setdefault(
            "chart_config",
            {
                "metric_fields": METRIC_FIELDS,
                "default_metric": "shipped_units",
                "color_field": "loss_rate",
                "visual_dimension": {"shipped_units": 0, "loss_rate": 1, "recovered_margin_loss": 2},
                "animation": False,
            },
        )
    return pkg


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
        "id": data.get("instance_id") or Path(data.get("_source_name", "001")).stem,
        "instance_id": data.get("instance_id") or "",
        "title": title,
        "description": pick_description(data),
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_ID),
        "seed_id": data.get("seed_id", ""),
        "chart_instance": {
            "data_file": Path(str(data.get("_source_name") or "")).name,
            "layout_id": data.get("_layout_id", ""),
            "scenario_mode": data.get("scenario_mode", ""),
        },
        "supported_interactions": [
            "hover",
            "click",
            "in_context_click",
            "drillDown",
            "switch_metric",
            "filter_zone",
        ],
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
        return False, f"no records in {data_path.name}"

    title = pick_title(data)
    tagline = pick_tagline(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    hr = (demo.get("payload") or {}).get("hierarchy_root")
    if not isinstance(hr, dict) or not hr.get("children"):
        return False, f"missing hierarchy_root in {data_path.name}"

    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"

    pkg = resolve_pkg(data, demo)
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle_out = {k: v for k, v in bundle.items() if not str(k).startswith("_debug")}

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_a = dict(bundle_out)
    bundle_a["show_config"] = show_cfg

    bundle_b = copy.deepcopy(bundle_a)
    bundle_b["id"] = str(bundle_b.get("instance_id") or bundle_b.get("theme_id", "")) + "_show"
    bundle_b["variant"] = "show"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle_a, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_b, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(Path(target).exists() for target, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for file_path, content in all_targets:
        Path(file_path).write_text(content, encoding="utf-8")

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
    parser = argparse.ArgumentParser(description="Generate treemap_02 dataset artifacts from template.")
    parser.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="data json directory")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="output dataset directory")
    parser.add_argument("--layout", type=str, default="L01", help="layout id")
    parser.add_argument("--all-layouts", action="store_true", help="emit all layouts for treemap")
    parser.add_argument("--overwrite", action="store_true", help="overwrite existing files")
    parser.add_argument("--list-layouts", action="store_true", help="print treemap layout ids and exit")
    args = parser.parse_args()

    if args.list_layouts:
        layouts = get_layouts_for_chart(CHART_TYPE)
        print(json.dumps([x["id"] for x in layouts], ensure_ascii=False, indent=2))
        return 0

    template_path = SCRIPT_DIR / TEMPLATE_NAME
    if not template_path.is_file():
        print(f"[error] template missing: {template_path}", file=sys.stderr)
        return 1
    template = template_path.read_text(encoding="utf-8")
    tools_embed = load_echarts_tools_embed()

    data_files = scan_data_files(args.data_path, args.data_dir)
    if not data_files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    ok = 0
    total_jobs = len(data_files) * len(layout_ids)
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

    print(
        json.dumps(
            {"ok": ok, "total_jobs": total_jobs, "output_dir": str(args.output_dir)},
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
