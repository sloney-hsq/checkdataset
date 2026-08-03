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

THEME_ID = "treemap04"
CHART_TYPE = "treemap"
TEMPLATE_NAME = "treemap04_template.html"
PACKAGE_NAME = "zzz_treemap_04_package_re.json"
MODE_LABELS = ["2043 Plan", "2042 Baseline", "Growth"]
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
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道；solution_code 上下文 ds / pkg
# ---------------------------------------------------------------------------

QA_POOL: List[Dict[str, str]] = [{'id': 'treemap04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Treemap (D) Scatter plot. Answer with '
              'the option letter only.',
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
 {'id': 'treemap04_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum growth_pct value among all records? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "max_growth = ds['multi_y_stats']['growth_pct']['max']\nanswer = round(max_growth, 4)",
  'solution_note': 'The maximum growth percentage is precomputed in multi_y_stats for growth_pct.'},
 {'id': 'treemap04_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any treemap records at the cell hierarchy level? (A) Yes (B) No. Answer with the option letter only.',
 'solution_code': "answer = 'A' if int(ds.get('stage_counts', {}).get('cell', 0)) > 0 else 'B'",
 'solution_note': 'Check the named visible hierarchy level.'},
 {'id': 'treemap04_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "What is the difference in allocation_2043 between 'Aurora Transit Grid' and 'Canopy Water Mesh'? Answer "
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'aurora_alloc = 0\n'
                   'canopy_alloc = 0\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('hierarchy_level') == 'division':\n"
                   "        if r.get('node_name') == 'Aurora Transit Grid':\n"
                   "            aurora_alloc = r['allocation_2043']\n"
                   "        elif r.get('node_name') == 'Canopy Water Mesh':\n"
                   "            canopy_alloc = r['allocation_2043']\n"
                   'diff = aurora_alloc - canopy_alloc\n'
                   'answer = round(diff, 4)',
  'solution_note': 'Retrieve allocation_2043 for both divisions and compute their difference.'},
 {'id': 'treemap04_q08',
 'level': 'L2',
 'question_type': 'window_analysis',
 'question': 'What is the maximum allocation_2043 among program-level records under Helio Health Array? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "values = [float(r.get('allocation_2043') or 0) for r in records if str(r.get('hierarchy_level') or "
                  "'') == 'program' and str(r.get('parent_name') or '') == 'Helio Health Array']\n"
                  'answer = round(max(values), 4) if values else 0.0',
 'solution_note': 'Use the visible extreme in the named treemap branch.'},
 {'id': 'treemap04_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q10',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'How many divisions have negative growth_pct? Answer as an integer.',
  'solution_code': 'count = 0\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('hierarchy_level') == 'division' and r.get('growth_pct', 0) < 0:\n"
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Count divisions with negative growth_pct by iterating through division-level records.'},
 {'id': 'treemap04_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "Is the root node's growth_pct equal to the average of all division growth_pct values? (A) Yes (B) No "
              '(C) Only if weights are equal (D) Cannot be computed. Answer with the option letter only.',
  'solution_code': "root_values = [float(r.get('growth_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('hierarchy_level')) == 'root']\n"
                   "division_values = [float(r.get('growth_pct') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('hierarchy_level')) == 'division']\n"
                   'if not root_values or not division_values:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    average = sum(division_values) / len(division_values)\n'
                   "    answer = 'A' if abs(root_values[0] - average) < 1e-9 else 'B' ",
  'solution_note': 'Trap: Root growth is a weighted average based on allocations, not a simple mean of division '
                   'growths.'},
 {'id': 'treemap04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest allocation_2043 value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'allocation_2043'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed allocation_2043 values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'All divisions with negative growth_pct are smaller than the median division size in 2043. Is this true? '
              '(A) Yes (B) No (C) Cannot be determined (D) Only for baseline mode. Answer with the option letter only.',
  'solution_code': "div_allocs = sorted(float(r.get('allocation_2043') or 0) for r in ds.get('_records', []) if "
                   "r.get('hierarchy_level') == 'division')\n"
                   'n = len(div_allocs)\n'
                   'if n == 0:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   '    median_2043 = div_allocs[n // 2] if n % 2 else (div_allocs[n // 2 - 1] + div_allocs[n // 2]) / '
                   '2.0\n'
                   '    negative_divisions = []\n'
                   "    for r in ds.get('_records', []):\n"
                   "        if r.get('hierarchy_level') == 'division' and float(r.get('growth_pct') or 0) < 0:\n"
                   "            negative_divisions.append(float(r.get('allocation_2043') or 0))\n"
                   '    if not negative_divisions:\n'
                   "        answer = 'A'\n"
                   '    else:\n'
                   '        all_smaller = all(alloc < median_2043 for alloc in negative_divisions)\n'
                   "        answer = 'A' if all_smaller else 'B'",
  'solution_note': 'Trap: A large division like Verdant Habitat Ring may have negative growth but still be above '
                   'median size.'},
 {'id': 'treemap04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Does the program with the highest allocation_2043 in 'Aurora Transit Grid' also have the highest "
              'growth_pct within that division? (A) Yes (B) No (C) Cannot be determined (D) They are equal. Answer '
              'with the option letter only.',
  'solution_code': 'aurora_programs = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('division_name') == 'Aurora Transit Grid' and r.get('hierarchy_level') == 'program':\n"
                   '        aurora_programs.append(r)\n'
                   'if not aurora_programs:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    max_alloc_prog = max(aurora_programs, key=lambda x: x['allocation_2043'])\n"
                   "    max_growth_prog = max(aurora_programs, key=lambda x: x['growth_pct'])\n"
                   "    answer = 'A' if max_alloc_prog['node_name'] == max_growth_prog['node_name'] else 'B'",
  'solution_note': 'Trap: Magrail Flow has highest allocation in Aurora but may not have the highest growth within the '
                   'division.'}]

def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def is_instance_json(path: Path) -> bool:
    return path.suffix.lower() == ".json" and path.name.lower() != "bundle_summary.json"


def load_package() -> Dict[str, Any]:
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return {}
    try:
        return load_json(pkg_path)
    except (OSError, json.JSONDecodeError):
        return {}


def load_echarts_tools_embed() -> str:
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


def extract_hierarchy_root(data: Dict[str, Any]) -> Dict[str, Any]:
    payload = data.get("payload") or {}
    root = payload.get("hierarchy_root")
    return root if isinstance(root, dict) else {}


def rebuild_hierarchy_root(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not records:
        return {}

    nodes: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for row in records:
        node_id = str(row.get("node_id") or "").strip()
        if not node_id:
            continue
        allocation_2043 = float(row.get("allocation_2043") or 0.0)
        allocation_2042 = float(row.get("allocation_2042") or 0.0)
        growth_pct = float(row.get("growth_pct") or 0.0)
        per_capita = float(row.get("credits_per_capita_2043") or 0.0)
        absolute_delta = float(row.get("absolute_delta") or (allocation_2043 - allocation_2042))
        nodes[node_id] = {
            "name": str(row.get("node_name") or row.get("name") or ""),
            "node_id": node_id,
            "parent_id": str(row.get("parent_id") or ""),
            "hierarchy_level": str(row.get("hierarchy_level") or ""),
            "allocation_2043": allocation_2043,
            "allocation_2042": allocation_2042,
            "growth_pct": growth_pct,
            "credits_per_capita_2043": per_capita,
            "absolute_delta": absolute_delta,
            "value": [allocation_2043, allocation_2042, growth_pct, per_capita],
            "children": [],
        }
        order.append(node_id)

    root: Dict[str, Any] = {}
    for node_id in order:
        node = nodes[node_id]
        parent_id = str(node.get("parent_id") or "")
        parent = nodes.get(parent_id)
        if parent and parent_id != node_id:
            parent.setdefault("children", []).append(node)
            continue
        if not root or node_id == "ROOT" or str(node.get("hierarchy_level") or "") == "root":
            root = node
    return root


def pick_title(data: Dict[str, Any], package: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    return str((package.get("theme") or {}).get("title") or THEME_ID)


def pick_tagline(data: Dict[str, Any], package: Dict[str, Any]) -> str:
    if data.get("page_subtitle"):
        return str(data["page_subtitle"]).strip()
    semantic = (package.get("theme_spec") or {}).get("semantic_summary") or {}
    return str(semantic.get("analytical_challenge") or "").strip()


def pick_description(data: Dict[str, Any], package: Dict[str, Any]) -> str:
    if data.get("description"):
        return str(data["description"])
    return str((package.get("theme") or {}).get("scenario") or data.get("scenario_mode") or "")


def pick_chart_caption(data: Dict[str, Any]) -> str:
    totals = ((data.get("payload") or {}).get("title_totals") or {})
    year_a = totals.get("current_year", 2043)
    year_b = totals.get("prior_year", 2042)
    total_a = float(totals.get("total_2043") or 0.0) / 1_000_000_000_000.0
    total_b = float(totals.get("total_2042") or 0.0) / 1_000_000_000_000.0
    return (
        f"Area switches between {year_a} and {year_b} credits; growth mode keeps the hierarchy but colors by change. "
        f"Totals: {total_a:.2f}T vs {total_b:.2f}T credits."
    )


def build_show_config(stem: str) -> Dict[str, Any]:
    """Treemap: no legend_selected / no data_zoom (SKILL); only active_controls for view mode."""
    rng = random.Random(_deterministic_seed(stem))
    mode = rng.choice(MODE_LABELS)
    return {"active_controls": {"mode": mode}}


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo = dict(data)
    payload = dict(data.get("payload") or {})
    payload["kind"] = payload.get("kind") or "treemap_hierarchy"
    payload["records"] = records
    if "hierarchy_root" not in payload or not isinstance(payload.get("hierarchy_root"), dict):
        payload["hierarchy_root"] = extract_hierarchy_root(data) or rebuild_hierarchy_root(records)
    demo["payload"] = payload
    demo["records"] = records
    demo["layout"] = layout
    demo["chart_type"] = data.get("chart_type", CHART_TYPE)
    demo["theme_id"] = data.get("theme_id", THEME_ID)
    demo["chart_slug"] = data.get("chart_slug", THEME_ID)
    demo["chart_caption"] = pick_chart_caption(data)
    if "chart_config" not in demo:
        demo["chart_config"] = {
            "mode_labels": MODE_LABELS,
            "default_mode": MODE_LABELS[0],
            "supports_vertical_brush": False,
            "animation": False,
        }
    return demo


def render_html(template: str, title: str, tagline: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    output = template.replace("__TITLE__", html_module.escape(title))
    if tagline:
        output = output.replace("__TAGLINE__", html_module.escape(tagline))
    else:
        output = output.replace('<p class="tagline" id="chartTagline">__TAGLINE__</p>', "")
    output = output.replace("__CHART_CAPTION__", html_module.escape(str(demo_payload.get("chart_caption") or "")))
    output = output.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    output = output.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return output



def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    story = data.get("story_metadata") or {}
    payload = data.get("payload") or {}
    title_totals = payload.get("title_totals") if isinstance(payload.get("title_totals"), dict) else {}

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if not n:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def stats_for_field(field: str) -> Dict[str, float]:
        vals = [float(r.get(field) or 0) for r in records]
        if not vals:
            return {"max": 0.0, "min": 0.0, "mean": 0.0, "median": 0.0}
        return {
            "max": max(vals),
            "min": min(vals),
            "mean": sum(vals) / len(vals),
            "median": _median(vals),
        }

    stage_counts: Dict[str, int] = {}
    for r in records:
        hl = str(r.get("hierarchy_level") or "")
        stage_counts[hl] = stage_counts.get(hl, 0) + 1

    y_field = str(fr.get("value_current") or "allocation_2043")
    all_y = [float(r.get(y_field) or 0) for r in records]
    n_all = len(all_y)

    return {
        "_records": records,
        "chart_config": data.get("chart_config") if isinstance(data.get("chart_config"), dict) else {},
        "field_mapping": {"x_field": str(fr.get("id") or "node_id"), "y_field": y_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": float(sum(all_y) / n_all) if n_all else 0.0,
            "median": _median(all_y),
        },
        "group_mean_y": {},
        "group_counts": {},
        "group_median_y": {},
        "group_min_y": {},
        "total_records": len(records),
        "story_metadata": story,
        "title_totals": title_totals,
        "raw_field_roles": fr,
        "chart_type": str(data.get("chart_type") or CHART_TYPE),
        "theme_id": str(data.get("theme_id") or THEME_ID),
        "stage_counts": stage_counts,
        "multi_y_stats": {
            "growth_pct": stats_for_field("growth_pct"),
            "allocation_2043": stats_for_field("allocation_2043"),
            "allocation_2042": stats_for_field("allocation_2042"),
        },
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

    instance_id = str(data.get("instance_id") or Path(str(data.get("_source_name", "x.json"))).stem)
    return {
        "id": instance_id,
        "instance_id": instance_id,
        "title": title,
        "description": pick_description(data, pkg),
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_ID),
        "seed_id": data.get("seed_id", ""),
        "chart_instance": {
            "data_file": str(data.get("_source_name", "")),
            "layout_id": str(data.get("_layout_id", "")),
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
    package: Dict[str, Any],
) -> Tuple[bool, str]:
    data = load_json(data_path)
    records = extract_records(data)
    if not records:
        return False, f"no records in {data_path.name}"

    title = pick_title(data, package)
    tagline = pick_tagline(data, package)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"

    bundle = build_qa_bundle_from_template(records, data, title, package, stem)
    bundle_out = {k: v for k, v in bundle.items() if not str(k).startswith("_debug")}

    show_cfg = build_show_config(stem)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    bundle_a = dict(bundle_out)
    bundle_a["show_config"] = show_cfg

    bundle_b = copy.deepcopy(bundle_a)
    bundle_b["id"] = str(bundle_b.get("instance_id") or bundle_b.get("theme_id", "")) + "_show"
    bundle_b["variant"] = "show"
    json_show_path = out_dir / f"{stem}_show.json"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle_a, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_b, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(path.exists() for path, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for path, content in all_targets:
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
    parser = argparse.ArgumentParser(description="Generate treemap04 HTML and QA artifacts from template.")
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
        print(json.dumps([entry["id"] for entry in layouts], ensure_ascii=False, indent=2))
        return 0

    template_path = SCRIPT_DIR / TEMPLATE_NAME
    if not template_path.is_file():
        print(f"[error] template missing: {template_path}", file=sys.stderr)
        return 1

    template = template_path.read_text(encoding="utf-8")
    tools_embed = load_echarts_tools_embed()
    package = load_package()
    data_files = scan_data_files(args.data_path, args.data_dir)
    if not data_files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [entry["id"] for entry in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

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
                package=package,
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
