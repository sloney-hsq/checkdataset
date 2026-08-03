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

THEME_ID = "treemap03"
CHART_TYPE = "treemap"
TEMPLATE_NAME = "treemap03_template.html"
PACKAGE_NAME = "zzz_treemap_03_package_re.json"
THEME_NAME = "zzz_treemap_03_theme.json"
HAS_DATA_ZOOM = False  # treemap: no ECharts dataZoom; do not emit data_zoom in show_config
METRIC_FIELDS = ["used_capacity_tb", "recoverable_index"]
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
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道（与 treemap03_qa.json 同步）
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'treemap03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to visualize the storage mesh data? (A) Bar chart (B) Line chart (C) Treemap '
              '(D) Scatter plot. Answer with the option letter only.',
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
 {'id': 'treemap03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'In the default view, what data field determines the area of each rectangle? (A) access_density (B) '
              'recoverable_index (C) used_capacity_tb (D) repair_ticket_count. Answer with the option letter only.',
  'solution_code': "ts = pkg.get('theme_spec') or {}\n"
                   "scfg = ts.get('series_configuration') or {}\n"
                   "area_field = scfg.get('value_field', 'used_capacity_tb')\n"
                   "if area_field == 'used_capacity_tb':\n"
                   "    answer = 'C'\n"
                   "elif area_field == 'access_density':\n"
                   "    answer = 'A'\n"
                   "elif area_field == 'recoverable_index':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The default metric for rectangle area is 'used_capacity_tb' as per the series configuration."},
 {'id': 'treemap03_q03',
 'level': 'L1',
 'question_type': 'value_retrieval',
 'question': 'What is the maximum visible used capacity (in TB) of a storage-mesh treemap leaf? Answer as a decimal '
             'rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible leaf extreme.'},
 {'id': 'treemap03_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum used capacity (in TB) among all leaf-level blocks? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "leaves = [r for r in ds.get('_records', []) if int(r.get('level_depth', 0)) >= 3]\n"
                   "max_capacity = max([float(r.get('used_capacity_tb', 0)) for r in leaves]) if leaves else 0\n"
                   'answer = round(max_capacity, 4)',
  'solution_note': 'Leaf nodes (level_depth >= 3) represent individual blocks; the maximum used_capacity_tb among them '
                   'is retrieved.'},
 {'id': 'treemap03_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'How many distinct sector clusters (top-level groups, level_depth=1) are visible in this treemap? Answer '
              'as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "sectors = {str(r.get('sector_cluster') or '').strip() for r in records if int(r.get('level_depth', "
                   "0)) == 1 and str(r.get('sector_cluster') or '').strip()}\n"
                   'answer = len(sectors)',
  'solution_note': 'Count distinct sector_cluster values among level_depth=1 rows; visually countable as top-level '
                   'rectangles in the treemap.'},
 {'id': 'treemap03_q06',
 'level': 'L1',
 'question_type': 'rank_query',
 'question': 'What is the maximum visible used_capacity_tb among leaf blocks with level_depth at least 3? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "values = [float(r.get('used_capacity_tb') or 0) for r in records if int(r.get('level_depth') or 0) "
                  '>= 3]\n'
                  'answer = round(max(values), 4) if values else 0.0',
 'solution_note': 'Use the visible extreme in the explicitly named leaf-depth subset.'},
 {'id': 'treemap03_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the used capacity (in TB) of the largest leaf block named 'Auralith Span / Bulk Archive / B1'? "
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "target_name = 'Auralith Span / Bulk Archive / B1'\n"
                   "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('node_name') == target_name and int(r.get('level_depth', 0)) >= 3:\n"
                   "        answer = round(float(r.get('used_capacity_tb', 0)), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'The specific leaf block is identified by its node_name, and its used_capacity_tb is retrieved.'},
 {'id': 'treemap03_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the repair ticket count of the leaf block with the highest repair burden? Answer as an integer.',
  'solution_code': "leaves = [r for r in ds.get('_records', []) if int(r.get('level_depth', 0)) >= 3]\n"
                   "highest_repair = max(leaves, key=lambda r: int(r.get('repair_ticket_count', 0)))\n"
                   "answer = int(highest_repair.get('repair_ticket_count', 0))",
  'solution_note': 'The leaf with the maximum repair_ticket_count is found, and its count is returned as an integer.'},
 {'id': 'treemap03_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the difference in used capacity (in TB) between the Auralith_Span sector and the Frostmere_Grid '
              'sector? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "auralith_cap = ds['chart_specific']['group_totals']['Auralith_Span']\n"
                   "frostmere_cap = ds['chart_specific']['group_totals']['Frostmere_Grid']\n"
                   'diff = abs(auralith_cap - frostmere_cap)\n'
                   'answer = round(diff, 4)',
  'solution_note': 'The group totals for both sectors are subtracted to find the absolute difference in used '
                   'capacity.'},
 {'id': 'treemap03_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'How many storage bands are present in the Auralith_Span sector? Answer as an integer.',
  'solution_code': "sector_records = [r for r in ds.get('_records', []) if r.get('sector_cluster') == 'Auralith_Span' "
                   "and int(r.get('level_depth', 0)) == 2]\n"
                   'answer = len(sector_records)',
  'solution_note': 'Band-level records (level_depth=2) within Auralith_Span are counted to determine the number of '
                   'storage bands.'},
 {'id': 'treemap03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which storage band appears in both Auralith_Span and Frostmere_Grid sectors? (A) bulk_archive (B) '
              'live_cache (C) parity_mirror (D) echo_index. Answer with the option letter only.',
  'solution_code': 'auralith_bands = set()\n'
                   'frostmere_bands = set()\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('sector_cluster') == 'Auralith_Span' and int(r.get('level_depth', 0)) == 2:\n"
                   "        auralith_bands.add(r.get('storage_band'))\n"
                   "    elif r.get('sector_cluster') == 'Frostmere_Grid' and int(r.get('level_depth', 0)) == 2:\n"
                   "        frostmere_bands.add(r.get('storage_band'))\n"
                   'common = auralith_bands & frostmere_bands\n'
                   "if 'bulk_archive' in common:\n"
                   "    answer = 'A'\n"
                   "elif 'live_cache' in common:\n"
                   "    answer = 'B'\n"
                   "elif 'parity_mirror' in common:\n"
                   "    answer = 'C'\n"
                   "elif 'echo_index' in common:\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'The intersection of storage bands between the two sectors reveals that bulk_archive is common to '
                   'both.'},
 {'id': 'treemap03_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'After drilling down into Auralith_Span, which band has the lowest average access density? (A) '
              'bulk_archive (B) parity_mirror (C) relay_buffer (D) cold_stack. Answer with the option letter only.',
  'solution_code': "options = ['bulk_archive', 'parity_mirror', 'relay_buffer', 'cold_stack']\n"
                   'means = {}\n'
                   'for band in options:\n'
                   "    values = [float(r.get('access_density') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('sector_cluster')) == 'Auralith_Span' and str(r.get('storage_band')) == band and "
                   "int(r.get('level_depth') or 0) >= 3]\n"
                   '    if values:\n'
                   '        means[band] = sum(values) / len(values)\n'
                   "lowest = min(means, key=means.get) if means else ''\n"
                   "answer = {'bulk_archive': 'A', 'parity_mirror': 'B', 'relay_buffer': 'C', 'cold_stack': "
                   "'D'}.get(lowest, 'D')",
  'solution_note': "Among Auralith_Span's bands, bulk_archive has the lowest access density due to its fragile "
                   'nature.'},
 {'id': 'treemap03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest recoverable_index value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'recoverable_index'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed recoverable_index values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest recoverable_index value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'recoverable_index'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed recoverable_index values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap03_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest recoverable_index value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'recoverable_index'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed recoverable_index values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap03_q16',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest recoverable_index value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'recoverable_index'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed recoverable_index values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap03_q17',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': "What is the access density of the 'Auralith Span / Bulk Archive' band? Answer as a decimal rounded to 4 "
              'places (e.g. 0.1234).',
  'solution_code': "target_name = 'Auralith Span / Bulk Archive'\n"
                   "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('node_name') == target_name and int(r.get('level_depth', 0)) == 2:\n"
                   "        answer = round(float(r.get('access_density', 0)), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'The access density of this band is low, which is masked by its large area in the default view.'},
 {'id': 'treemap03_q18',
  'level': 'L3',
  'question_type': 'parent_leaf_reversal',
  'question': 'What is the recoverable index of the Frostmere_Grid sector? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "sector_records = [r for r in ds.get('_records', []) if r.get('sector_cluster') == 'Frostmere_Grid' "
                   "and int(r.get('level_depth', 0)) == 1]\n"
                   'if sector_records:\n'
                   "    recoverable = float(sector_records[0].get('recoverable_index', 0))\n"
                   '    answer = round(recoverable, 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': "Frostmere_Grid's high recoverable index contrasts with its modest appearance in the default "
                   'capacity-based view.'},
 {'id': 'treemap03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the sector with the highest used capacity also the one with the highest repair ticket count? (A) Yes '
              '(B) No (C) They are equal (D) Repair count is unrelated. Answer with the option letter only.',
  'solution_code': "capacity_leader = ds['chart_specific']['group_total_rank_desc'][0]\n"
                   '# Get repair counts by sector\n'
                   'sector_repairs = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if int(r.get('level_depth', 0)) == 1:\n"
                   "        sector = r.get('sector_cluster', '')\n"
                   "        repairs = int(r.get('repair_ticket_count', 0))\n"
                   '        sector_repairs[sector] = repairs\n'
                   "repair_leader = max(sector_repairs, key=sector_repairs.get) if sector_repairs else ''\n"
                   'if capacity_leader == repair_leader:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Auralith_Span leads in capacity and likely in repair tickets due to its fragile bulk_archive '
                   "band, making the answer 'Yes'."},
 {'id': 'treemap03_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "When comparing average access density, is Frostmere_Grid's live_cache band higher than Auralith_Span's "
              'bulk_archive band? (A) Yes (B) No (C) They are equal (D) Data unavailable. Answer with the option '
              'letter only.',
  'solution_code': "frostmere = [float(r.get('access_density') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('sector_cluster')) == 'Frostmere_Grid' and str(r.get('storage_band')) == 'live_cache' "
                   "and int(r.get('level_depth') or 0) >= 3]\n"
                   "auralith = [float(r.get('access_density') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('sector_cluster')) == 'Auralith_Span' and str(r.get('storage_band')) == 'bulk_archive' "
                   "and int(r.get('level_depth') or 0) >= 3]\n"
                   'if not frostmere or not auralith:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    frost_mean = sum(frostmere) / len(frostmere)\n'
                   '    auralith_mean = sum(auralith) / len(auralith)\n'
                   "    answer = 'A' if frost_mean > auralith_mean else ('B' if frost_mean < auralith_mean else 'C')",
  'solution_note': "Trap: The generator enforces that Frostmere's live_cache has higher average access density than "
                   "Auralith's bulk_archive, reversing the initial impression of health."}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def is_instance_json(path: Path) -> bool:
    return path.suffix.lower() == ".json" and path.name.lower() != "bundle_summary.json"


def load_chart_tools_embed() -> str:
    path = REPO_ROOT / "echarts_tools.json"
    if not path.is_file():
        return "[]"
    raw = path.read_text(encoding="utf-8").strip()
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


def build_hierarchy_root_from_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not records:
        return {"name": "Vault Root", "node_id": "ROOT", "children": []}

    rows_by_id: Dict[str, Dict[str, Any]] = {}
    children_by_parent: Dict[str, List[str]] = {}
    ordered_ids: List[str] = []

    for idx, row in enumerate(records):
        node_id = str(row.get("node_id") or f"anon-{idx}")
        parent_id = str(row.get("parent_id") or "")
        if node_id in rows_by_id:
            continue
        rows_by_id[node_id] = row
        ordered_ids.append(node_id)
        children_by_parent.setdefault(parent_id, []).append(node_id)

    root_id = "ROOT" if "ROOT" in rows_by_id else ""
    if not root_id:
        root_candidates = [node_id for node_id in ordered_ids if not str(rows_by_id[node_id].get("parent_id") or "")]
        root_id = root_candidates[0] if root_candidates else ordered_ids[0]

    visited: set[str] = set()

    def build_node(node_id: str) -> Dict[str, Any]:
        row = rows_by_id.get(node_id, {})
        visited.add(node_id)
        node = {
            "name": str(row.get("node_name") or row.get("name") or node_id),
            "node_id": node_id,
            "sector_cluster": str(row.get("sector_cluster") or ""),
            "storage_band": str(row.get("storage_band") or ""),
            "used_capacity_tb": float(row.get("used_capacity_tb") or 0.0),
            "access_density": float(row.get("access_density") or 0.0),
            "recoverable_index": float(row.get("recoverable_index") or 0.0),
            "repair_ticket_count": int(row.get("repair_ticket_count") or 0),
            "cycle_phase": str(row.get("cycle_phase") or ""),
            "value": [
                float(row.get("used_capacity_tb") or 0.0),
                float(row.get("access_density") or 0.0),
                float(row.get("recoverable_index") or 0.0),
            ],
            "children": [],
        }
        for child_id in children_by_parent.get(node_id, []):
            if child_id == node_id:
                continue
            if child_id not in rows_by_id:
                continue
            if child_id in visited:
                continue
            node["children"].append(build_node(child_id))
        return node

    root = build_node(root_id)
    for node_id in ordered_ids:
        if node_id in visited:
            continue
        root["children"].append(build_node(node_id))
    return root


def theme_payload() -> Dict[str, Any]:
    theme_path = SCRIPT_DIR / THEME_NAME
    if theme_path.is_file():
        try:
            return load_json(theme_path)
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def package_payload() -> Dict[str, Any]:
    package_path = SCRIPT_DIR / PACKAGE_NAME
    if package_path.is_file():
        try:
            return load_json(package_path)
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    theme = theme_payload()
    if theme.get("title"):
        return str(theme["title"])
    package = package_payload()
    if (package.get("theme") or {}).get("title"):
        return str(package["theme"]["title"])
    return THEME_ID


def pick_tagline(data: Dict[str, Any]) -> str:
    for key in ("page_subtitle", "theme_tagline", "tagline"):
        if data.get(key):
            return str(data[key]).strip()
    package = package_payload()
    summary = (package.get("theme_spec") or {}).get("semantic_summary") or {}
    if summary.get("analytical_challenge"):
        return str(summary["analytical_challenge"]).strip()
    tensions = (package.get("theme") or {}).get("analysis_tensions") or []
    return str(tensions[0]).strip() if tensions else ""


def pick_description(data: Dict[str, Any]) -> str:
    if data.get("description"):
        return str(data["description"])
    theme = theme_payload()
    if theme.get("scenario"):
        return str(theme["scenario"])
    return str(data.get("scenario_mode") or "")


def pick_chart_caption(data: Dict[str, Any]) -> str:
    theme = theme_payload()
    scenario = str(theme.get("scenario") or "").strip()
    if scenario:
        dot = scenario.find(". ")
        if dot != -1:
            return scenario[: dot + 1]
        return scenario[:220] + ("..." if len(scenario) > 220 else "")
    return "Area encodes capacity or recoverable value, color encodes access density, and drill-down exposes fragile branches."


def sector_options(records: List[Dict[str, Any]]) -> List[str]:
    values = sorted(
        {
            str(row.get("sector_cluster") or "")
            for row in records
            if str(row.get("sector_cluster") or "").strip()
        }
    )
    return ["all"] + [value for value in values if value]


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    del data
    rng = random.Random(_deterministic_seed(stem))
    sec_opts = sector_options(records)
    metric = rng.choice(METRIC_FIELDS)
    sector = rng.choice(sec_opts) if sec_opts else "all"
    if sector not in sec_opts:
        sector = "all"
    return {
        "active_controls": {"metric": metric, "sector": sector},
        "metric_field": metric,
    }


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    demo = dict(data)
    payload = dict(data.get("payload") or {})
    payload["kind"] = payload.get("kind") or "treemap_hierarchy"
    payload["records"] = records
    if not isinstance(payload.get("hierarchy_root"), dict) or not (payload.get("hierarchy_root") or {}).get("children"):
        payload["hierarchy_root"] = build_hierarchy_root_from_records(records)
    demo["records"] = records
    demo["payload"] = payload
    demo["layout"] = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo["chart_type"] = data.get("chart_type", CHART_TYPE)
    demo["theme_id"] = data.get("theme_id", THEME_ID)
    demo["chart_slug"] = data.get("chart_slug", THEME_ID)
    demo["chart_config"] = demo.get("chart_config") or {
        "metric_fields": METRIC_FIELDS,
        "default_metric": "used_capacity_tb",
        "supports_vertical_brush": False,
        "animation": False,
    }
    demo["chart_caption"] = pick_chart_caption(data)
    return demo


def render_html(template: str, title: str, tagline: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    html_out = template.replace("__TITLE__", html_module.escape(title))
    if tagline:
        html_out = html_out.replace("__TAGLINE__", html_module.escape(tagline))
    else:
        html_out = html_out.replace('<p class="tagline" id="chartTagline">__TAGLINE__</p>', "")
    html_out = html_out.replace("__CHART_CAPTION__", html_module.escape(str(demo_payload.get("chart_caption") or "")))
    html_out = html_out.replace(
        "window.demoData = __DATA_JSON__;",
        "window.demoData = " + json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":")) + ";",
    )
    html_out = html_out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return html_out



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文（treemap 层级 + sector 汇总）。"""
    fr = data.get("field_roles") or {}
    value_field = str(
        fr.get("value")
        or fr.get("value_field")
        or (fr.get("y_axis_fields") or [""])[0]
        or "used_capacity_tb"
    )
    all_y: List[float] = []
    for r in records:
        try:
            all_y.append(float(r.get(value_field) or 0))
        except (TypeError, ValueError):
            all_y.append(0.0)

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        mid = n // 2
        if n % 2:
            return float(s[mid])
        return (s[mid - 1] + s[mid]) / 2.0

    leaves = [r for r in records if int(r.get("level_depth") or 0) >= 3]
    leaf_count = len(leaves)
    group_totals: Dict[str, float] = {}
    group_totals_used_capacity_tb: Dict[str, float] = {}
    for r in records:
        if int(r.get("level_depth") or 0) == 1:
            sc = str(r.get("sector_cluster") or "")
            if sc:
                group_totals[sc] = float(r.get(value_field) or 0)
                group_totals_used_capacity_tb[sc] = float(r.get("used_capacity_tb") or 0)
    group_total_rank_desc = sorted(group_totals.keys(), key=lambda k: group_totals[k], reverse=True)
    group_total_rank_desc_used_capacity_tb = sorted(
        group_totals_used_capacity_tb.keys(), key=lambda k: group_totals_used_capacity_tb[k], reverse=True
    )

    cat_field = str(fr.get("group") or fr.get("category_field") or fr.get("x_axis_field") or "")

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": sum(all_y) / len(all_y) if all_y else 0.0,
            "median": _median(all_y),
        },
        "group_mean_y": {},
        "group_counts": {},
        "group_median_y": {},
        "group_min_y": {},
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_ID),
        "chart_specific": {
            "leaf_count": leaf_count,
            "group_totals": group_totals,
            "group_total_rank_desc": group_total_rank_desc,
            "group_totals_used_capacity_tb": group_totals_used_capacity_tb,
            "group_total_rank_desc_used_capacity_tb": group_total_rank_desc_used_capacity_tb,
        },
        "applied_mechanisms": data.get("applied_mechanisms") or [],
    }


def _normalize_solution_code(solution_code: Any) -> str:
    if isinstance(solution_code, tuple):
        return "".join(str(part) for part in solution_code)
    return str(solution_code)


def eval_solution_code(solution_code: Any, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    code = _normalize_solution_code(solution_code)
    ns: Dict[str, Any] = {"ds": ds, "pkg": pkg}
    try:
        exec(code, ns)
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

    src_name = str(data.get("_source_name") or "")
    instance_id = str(data.get("instance_id") or (Path(src_name).stem if src_name else THEME_ID))
    return {
        "id": instance_id,
        "instance_id": instance_id,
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
        "supported_interactions": ["hover", "click", "in_context_click"],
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

    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    title = pick_title(data)
    tagline = pick_tagline(data)
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)

    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"

    show_config = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_config
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_config

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("instance_id") or bundle_show.get("theme_id", "")) + "_show"
    bundle_show["variant"] = "show"
    json_show_path = out_dir / f"{stem}_show.json"

    targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]
    if not overwrite and any(path.exists() for path, _ in targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for path, content in targets:
        path.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def scan_data_files(data_path: Path | None, data_dir: Path) -> List[Path]:
    if data_path:
        if data_path.is_file() and is_instance_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(path for path in data_path.glob("*.json") if is_instance_json(path))
    if data_dir.is_dir():
        return sorted(path for path in data_dir.glob("*.json") if is_instance_json(path))
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate treemap03 dataset artifacts from template.")
    parser.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="data json directory")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="output dataset directory")
    parser.add_argument("--layout", type=str, default="L01", help="layout id")
    parser.add_argument("--all-layouts", action="store_true", help="emit all layouts for treemap")
    parser.add_argument("--overwrite", action="store_true", help="overwrite existing files")
    parser.add_argument("--list-layouts", action="store_true", help="print treemap layout ids and exit")
    args = parser.parse_args()

    if args.list_layouts:
        print(json.dumps([item["id"] for item in get_layouts_for_chart(CHART_TYPE)], ensure_ascii=False, indent=2))
        return 0

    template_path = SCRIPT_DIR / TEMPLATE_NAME
    if not template_path.is_file():
        print(f"[error] template missing: {template_path}", file=sys.stderr)
        return 1
    template = template_path.read_text(encoding="utf-8")
    tools_embed = load_chart_tools_embed()

    data_files = scan_data_files(args.data_path, args.data_dir)
    if not data_files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [item["id"] for item in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]
    ok = 0
    total_jobs = len(data_files) * len(layout_ids)
    for data_file in data_files:
        for layout_id in layout_ids:
            success, message = process_one(
                data_path=data_file.resolve(),
                out_dir=args.output_dir.resolve(),
                layout_id=layout_id,
                overwrite=args.overwrite,
                template=template,
                tools_embed=tools_embed,
            )
            if success:
                ok += 1
                print(f"[ok] {message}")
            else:
                print(f"[skip] {data_file.name} {layout_id}: {message}")

    print(json.dumps({"ok": ok, "total_jobs": total_jobs, "output_dir": str(args.output_dir)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
