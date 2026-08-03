#!/usr/bin/env python3
"""
treemap01_html_qa_generator.py

Generates HTML + QA JSON artifacts for the treemap01 health network dataset.

For each data JSON × layout combination, produces four files:
  {stem}_{layout}.html       — primary chart HTML
  {stem}_{layout}.json       — primary QA bundle
  {stem}_{layout}_show.html  — show-variant HTML (random active controls)
  {stem}_{layout}_show.json  — show-variant QA bundle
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

THEME_ID      = "treemap01"
CHART_TYPE    = "treemap"
TEMPLATE_NAME = "treemap01_template.html"
PACKAGE_NAME  = "zzz_treemap_01_package_re.json"
HAS_DATA_ZOOM = False   # treemap uses zoomToNode, not data_zoom
METRIC_FIELDS = ["patient_volume", "continuity_score", "missed_followup_rate"]
QA_SAMPLE_SIZE = 4

REPO_ROOT      = Path(__file__).resolve().parents[2]
SCRIPT_DIR     = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR  = SCRIPT_DIR / "outputs" / "dataset"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    def get_layout_payload(layout_id: str, chart_type: str) -> Dict:    # type: ignore
        return {}
    def get_layouts_for_chart(chart_type: str) -> List[Dict]:           # type: ignore
        return [{"id": "L01"}]



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _region_options(records: List[Dict[str, Any]]) -> List[str]:
    regions = sorted({
        str(r.get("service_region") or "")
        for r in records
        if r.get("hierarchy_level") == "region" and str(r.get("service_region") or "").strip()
    })
    return ["all"] + regions


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Treemap: no ECharts legend → skip rule 1 (no legend_selected).
    No dataZoom → skip rule 2 (no data_zoom).
    Rule 3: random metric + region from real control options.
    """
    rng = random.Random(_deterministic_seed(stem))
    reg_opts = _region_options(records)
    metric = rng.choice(METRIC_FIELDS)
    region = rng.choice(reg_opts) if reg_opts else "all"
    return {
        "active_controls": {"metric": metric, "region": region},
        "metric_field": metric,
    }


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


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
    rec = payload.get("records")
    if isinstance(rec, list):
        return rec
    rec = data.get("records")
    return rec if isinstance(rec, list) else []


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
    Build an ECharts treemap hierarchy_root from flat records when source JSON
    does not include payload.hierarchy_root.
    """
    if not records:
        return {}

    nodes: Dict[str, Dict[str, Any]] = {}
    parent_of: Dict[str, str] = {}
    order: List[str] = []

    for r in records:
        nid = str(r.get("node_id") or "").strip()
        if not nid or nid in nodes:
            continue

        level = str(r.get("hierarchy_level") or "").strip()
        node: Dict[str, Any] = {
            "name": str(r.get("node_name") or r.get("clinic_id") or nid),
            "node_id": nid,
            "service_region": r.get("service_region"),
            "care_program": r.get("care_program"),
            "clinic_id": r.get("clinic_id"),
            "hierarchy_level": level,
            "value": [
                _to_float(r.get("patient_volume"), 0.0),
                _to_float(r.get("continuity_score"), 0.5),
                _to_float(r.get("missed_followup_rate"), 0.3),
            ],
            "children": [],
        }
        if level == "clinic":
            node["missed_followup_rate"] = _to_float(r.get("missed_followup_rate"), 0.3)
            node["staffing_gap_flag"] = bool(r.get("staffing_gap_flag"))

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
        for nid in roots:
            if str(nodes[nid].get("hierarchy_level") or "") == "root":
                root_id = nid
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
            t   = (pkg.get("theme") or {}).get("title")
            if t:
                return str(t)
        except (OSError, json.JSONDecodeError):
            pass
    return THEME_ID


def pick_tagline(data: Dict[str, Any]) -> str:
    t = data.get("page_subtitle") or data.get("theme_tagline") or data.get("tagline")
    if t:
        return str(t).strip()
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return ""
    try:
        pkg = load_json(pkg_path)
        sm  = (pkg.get("theme_spec") or {}).get("semantic_summary") or {}
        if sm.get("analytical_challenge"):
            return str(sm["analytical_challenge"]).strip()
        tensions = (pkg.get("theme") or {}).get("analysis_tensions") or []
        if tensions:
            return str(tensions[0]).strip()
    except (OSError, json.JSONDecodeError):
        pass
    return ""


def pick_chart_caption(data: Dict[str, Any]) -> str:
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        try:
            pkg = load_json(pkg_path)
            scenario = str((pkg.get("theme") or {}).get("scenario") or "").strip()
            if scenario:
                dot = scenario.find(". ")
                return scenario[: dot + 1] if dot != -1 else scenario[:220]
        except (OSError, json.JSONDecodeError):
            pass
    return "Treemap · patient volume area · continuity score color · drill-down"


def pick_description(data: Dict[str, Any]) -> str:
    if data.get("description"):
        return str(data["description"])
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        try:
            pkg = load_json(pkg_path)
            s   = str((pkg.get("theme") or {}).get("scenario") or "").strip()
            if s:
                return s
        except (OSError, json.JSONDecodeError):
            pass
    return str(data.get("scenario_mode") or "")


def build_demo_payload(
    data: Dict[str, Any],
    records: List[Dict[str, Any]],
    layout_id: str,
) -> Dict[str, Any]:
    layout   = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo     = dict(data)
    payload  = dict(data.get("payload") or {})
    payload["kind"]           = payload.get("kind") or "treemap_hierarchy"
    payload["records"]        = records
    # Treemap template requires payload.hierarchy_root with children; null / missing / empty must backfill.
    hr = payload.get("hierarchy_root")
    if not isinstance(hr, dict) or not hr.get("children"):
        ext = extract_hierarchy_root(data)
        if isinstance(ext, dict) and ext.get("children"):
            payload["hierarchy_root"] = ext
        else:
            rebuilt = rebuild_hierarchy_root(records)
            if isinstance(rebuilt, dict) and rebuilt.get("children"):
                payload["hierarchy_root"] = rebuilt
    demo["payload"]      = payload
    demo["layout"]       = layout
    demo["chart_type"]   = data.get("chart_type", CHART_TYPE)
    demo["theme_id"]     = data.get("theme_id", THEME_ID)
    demo["chart_slug"]   = data.get("chart_slug", THEME_ID)
    if "chart_config" not in demo:
        demo["chart_config"] = {
            "metric_fields":   METRIC_FIELDS,
            "default_metric":  "patient_volume",
            "color_metrics":   ["continuity_score", "missed_followup_rate"],
            "visual_dimension": {
                "patient_volume":       0,
                "continuity_score":     1,
                "missed_followup_rate": 2,
            },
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
    # tagline element removed from template; clean up any stray placeholder
    out = out.replace("__TAGLINE__", "")
    cap = str(demo_payload.get("chart_caption") or "")
    out = out.replace("__CHART_CAPTION__", html_module.escape(cap))
    out = out.replace("window.demoData = __DATA_JSON__;",
                      f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


# ---------------------------------------------------------------------------
# QA 题库 — 20 道，每份随机抽 QA_SAMPLE_SIZE 道（solution_code 运行时 exec）
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [{'id': 'treemap01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Treemap  (D) Scatter plot. Answer '
              'with the option letter only.',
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
 {'id': 'treemap01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'In the default view, what determines the area of each rectangle? (A) continuity_score  (B) '
              'missed_followup_rate  (C) patient_volume  (D) clinic_id. Answer with the option letter only.',
  'solution_code': "cfg = pkg.get('chart_config') or {}\n"
                   "default_metric = cfg.get('default_metric', 'patient_volume')\n"
                   "if default_metric == 'patient_volume':\n"
                   "    answer = 'C'\n"
                   "elif default_metric == 'continuity_score':\n"
                   "    answer = 'A'\n"
                   "elif default_metric == 'missed_followup_rate':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The default metric for area encoding is 'patient_volume' as specified in chart_config."},
 {'id': 'treemap01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the patient_volume of the North Reach region? Answer as an integer.',
  'solution_code': "region_records = [r for r in ds.get('_records', []) if r.get('hierarchy_level') == 'region' and "
                   "r.get('service_region') == 'North Reach']\n"
                   "volume = region_records[0]['patient_volume'] if region_records else 0\n"
                   'answer = int(volume)',
  'solution_note': 'Retrieve the patient_volume value from the North Reach region record.'},
 {'id': 'treemap01_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'In the default chart view, what is the largest patient_volume value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'patient_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed patient_volume values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap01_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum patient_volume among all clinics in the North Reach region? Answer as an integer.',
  'solution_code': "clinics = [r for r in ds.get('_records', []) if r.get('hierarchy_level') == 'clinic' and "
                   "r.get('service_region') == 'North Reach']\n"
                   "min_vol = min((r['patient_volume'] for r in clinics), default=0)\n"
                   'answer = int(min_vol)',
  'solution_note': 'Find the smallest patient_volume value among clinics belonging to North Reach.'},
 {'id': 'treemap01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'In the default chart view, what is the largest patient_volume value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'patient_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed patient_volume values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap01_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "After drilling into North Reach's primary_care program, what is the patient_volume of clinic R-102? "
              'Answer as an integer.',
  'solution_code': "clinics = [r for r in ds.get('_records', []) if r.get('hierarchy_level') == 'clinic' and "
                   "r.get('clinic_id') == 'R-102']\n"
                   "volume = clinics[0]['patient_volume'] if clinics else 0\n"
                   'answer = int(volume)',
  'solution_note': 'Retrieve the patient_volume for the specific rural clinic R-102 within North Reach.'},
 {'id': 'treemap01_q08',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'In the default chart view, what is the largest patient_volume value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'patient_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed patient_volume values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'treemap01_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'How many clinics in North Reach have continuity_score below 0.35? Answer as an integer.',
  'solution_code': "clinics = [r for r in ds.get('_records', []) if r.get('hierarchy_level') == 'clinic' and "
                   "r.get('service_region') == 'North Reach']\n"
                   "count = sum(1 for r in clinics if r['continuity_score'] < 0.35)\n"
                   'answer = int(count)',
  'solution_note': 'Count the rural clinics in North Reach that fall below the 0.35 continuity threshold.'},
 {'id': 'treemap01_q10',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': "Is the highest continuity_score greater than the lowest within North Reach's primary_care program? (A) "
             'Yes (B) No (C) They are equal. Answer with the option letter only.',
 'solution_code': "records = ds.get('_records', [])\n"
                  "values = [float(r.get('continuity_score') or 0) for r in records if str(r.get('region') or '') == "
                  "'North Reach' and str(r.get('program') or '') == 'primary_care']\n"
                  'hi, lo = (max(values), min(values)) if values else (0.0, 0.0)\n'
                  "answer = 'A' if hi > lo else ('B' if hi < lo else 'C')",
 'solution_note': 'Compare the two visible extremes in the named drilled branch.'},
 {'id': 'treemap01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which care program in North Reach contains clinics with the widest range of continuity_score? (A) '
              'emergency_services  (B) primary_care  (C) specialty_clinic  (D) chronic_management. Answer with the '
              'option letter only.',
  'solution_code': 'programs = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('hierarchy_level') == 'clinic' and r.get('service_region') == 'North Reach':\n"
                   "        prog = r.get('care_program')\n"
                   '        if prog not in programs:\n'
                   '            programs[prog] = []\n'
                   "        programs[prog].append(r['continuity_score'])\n"
                   '\n'
                   'max_range = -1\n'
                   'best_prog = None\n'
                   'for prog, scores in programs.items():\n'
                   '    if len(scores) > 1:\n'
                   '        rng = max(scores) - min(scores)\n'
                   '        if rng > max_range:\n'
                   '            max_range = rng\n'
                   '            best_prog = prog\n'
                   '\n'
                   "if best_prog == 'primary_care':\n"
                   "    answer = 'B'\n"
                   "elif best_prog == 'emergency_services':\n"
                   "    answer = 'A'\n"
                   "elif best_prog == 'specialty_clinic':\n"
                   "    answer = 'C'\n"
                   "elif best_prog == 'chronic_management':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Identify the program with the largest continuity score range; primary_care has the widest due to '
                   'urban-rural disparity.'},
 {'id': 'treemap01_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'After switching the color metric to continuity_score, which region appears most at risk (lowest '
              'scores)? (A) South Valley  (B) Urban Core  (C) North Reach  (D) Central Metro. Answer with the option '
              'letter only.',
  'solution_code': "clinics = [r for r in ds.get('_records', []) if r.get('hierarchy_level') == 'clinic']\n"
                   'by_reg = {}\n'
                   'for r in clinics:\n'
                   "    reg = str(r.get('service_region') or '')\n"
                   '    if reg:\n'
                   "        by_reg.setdefault(reg, []).append(float(r.get('continuity_score') or 0))\n"
                   "candidates = ['South Valley', 'Urban Core', 'North Reach', 'Central Metro']\n"
                   'means = {}\n'
                   'for reg in candidates:\n'
                   '    vals = by_reg.get(reg, [])\n'
                   '    if vals:\n'
                   '        means[reg] = sum(vals) / len(vals)\n'
                   "worst = min(means, key=lambda k: means[k]) if means else ''\n"
                   "opt = {'South Valley': 'A', 'Urban Core': 'B', 'North Reach': 'C', 'Central Metro': 'D'}\n"
                   "answer = opt.get(worst, 'C')",
  'solution_note': 'North Reach ranks last by mean continuity_score, so it appears most at risk when colored by this '
                   'metric.'},
 {'id': 'treemap01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The default treemap suggests North Reach is the strongest region. Is it also the most operationally '
              'resilient based on clinic-level continuity? (A) Yes  (B) No  (C) Cannot be determined  (D) Only for '
              'urban clinics. Answer with the option letter only.',
  'solution_code': 'by_region = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('hierarchy_level')) == 'clinic':\n"
                   "        region = str(r.get('service_region') or '')\n"
                   '        if region:\n'
                   "            by_region.setdefault(region, []).append(float(r.get('continuity_score') or 0))\n"
                   'means = {region: sum(values) / len(values) for region, values in by_region.items() if values}\n'
                   "leader = max(means, key=means.get) if means else ''\n"
                   "answer = 'A' if leader == 'North Reach' else ('B' if leader else 'C')",
  'solution_note': 'Trap: aggregate volume dominance masks poor clinic-level continuity; North Reach is actually the '
                   'least resilient.'},
 {'id': 'treemap01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the region with the highest patient_volume also have the highest mean continuity_score? (A) Yes  '
              '(B) No  (C) They are the same region  (D) Continuity is not measured. Answer with the option letter '
              'only.',
  'solution_code': 'volume = {}\n'
                   'continuity = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('hierarchy_level')) == 'clinic':\n"
                   "        region = str(r.get('service_region') or '')\n"
                   '        if region:\n'
                   "            volume[region] = volume.get(region, 0.0) + float(r.get('patient_volume') or 0)\n"
                   "            continuity.setdefault(region, []).append(float(r.get('continuity_score') or 0))\n"
                   'means = {region: sum(values) / len(values) for region, values in continuity.items() if values}\n'
                   "volume_leader = max(volume, key=volume.get) if volume else ''\n"
                   "continuity_leader = max(means, key=means.get) if means else ''\n"
                   "answer = 'A' if volume_leader and volume_leader == continuity_leader else ('B' if volume_leader "
                   "and continuity_leader else 'D')",
  'solution_note': "Trap: Simpson's paradox — the top region by volume is bottom by quality metric."},
 {'id': 'treemap01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'What causes North Reach to appear strong in the default view despite containing failing clinics? (A) '
              'High missed_followup_rate  (B) Dominant urban clinics masking rural failures  (C) Low patient_volume '
              'overall  (D) Uniform continuity across programs. Answer with the option letter only.',
  'solution_code': "rows=[r for r in ds.get('_records',[]) if r.get('hierarchy_level')=='clinic' and r.get('service_region')=='North Reach']; urban=[r for r in rows if str(r.get('clinic_id') or '').startswith('U-')]; rural=[r for r in rows if str(r.get('clinic_id') or '').startswith('R-')]; uv=sum(float(r.get('patient_volume') or 0) for r in urban); rv=sum(float(r.get('patient_volume') or 0) for r in rural); rc=sum(float(r.get('continuity_score') or 0) for r in rural)/len(rural) if rural else 1\nanswer='B' if uv>rv and rc<.5 else 'A'",
  'solution_note': 'Trap: visual dominance of high-volume urban clinics hides low-volume, low-continuity rural '
                   'clinics.'},
 {'id': 'treemap01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "Which statement is true about North Reach's primary_care program? (A) All clinics have similar "
              "continuity  (B) It has the highest average continuity  (C) It contains the network's worst clinics  (D) "
              'It serves the fewest patients. Answer with the option letter only.',
  'solution_code': "clinics = [r for r in ds.get('_records', []) if str(r.get('hierarchy_level')) == 'clinic']\n"
                   "target = [r for r in clinics if str(r.get('service_region')) == 'North Reach' and "
                   "str(r.get('care_program')) == 'primary_care']\n"
                   'if not target:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    target_scores = [float(r.get('continuity_score') or 0) for r in target]\n"
                   "    global_min = min(float(r.get('continuity_score') or 0) for r in clinics) if clinics else 0.0\n"
                   '    target_mean = sum(target_scores) / len(target_scores)\n'
                   '    program_means = {}\n'
                   '    for r in clinics:\n'
                   "        program = str(r.get('care_program') or '')\n"
                   '        if program:\n'
                   "            program_means.setdefault(program, []).append(float(r.get('continuity_score') or 0))\n"
                   '    program_means = {program: sum(values) / len(values) for program, values in '
                   'program_means.items() if values}\n'
                   "    answer = 'C' if min(target_scores) == global_min else ('B' if target_mean == "
                   "max(program_means.values()) else ('A' if max(target_scores) - min(target_scores) < 1e-9 else 'D'))",
  'solution_note': 'Trap: the dominant program contains the most fragile clinics, contradicting initial impression.'},
 {'id': 'treemap01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'After selecting the Missed Followup metric and drilling to North Reach > Primary Care, which clinic has '
              'the lower missed_followup_rate: U-201 or U-202? (A) U-201 (B) U-202 (C) They are equal (D) Data '
              'unavailable. Answer with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _rate(clinic):\n'
                   "    hit = next((r for r in rows if str(r.get('clinic_id') or '') == clinic), None)\n"
                   "    return round(float(hit.get('missed_followup_rate')) * 100, 1) if hit and "
                   "hit.get('missed_followup_rate') is not None else None\n"
                   "a = _rate('U-201')\n"
                   "b = _rate('U-202')\n"
                   'if a is None or b is None:\n'
                   "    answer = 'D'\n"
                   'elif a < b:\n'
                   "    answer = 'A'\n"
                   'elif b < a:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'The clinic names and missed_followup_rate are visible in the treemap tooltip; the hidden '
                   'staffing_gap_flag is not used.'},
 {'id': 'treemap01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the total patient_volume of all rural clinics (R-101 to R-104) in North Reach? Answer as an '
              'integer.',
  'solution_code': "rural_ids = ['R-101', 'R-102', 'R-103', 'R-104']\n"
                   "clinics = [r for r in ds.get('_records', []) if r.get('clinic_id') in rural_ids]\n"
                   "total = sum(r['patient_volume'] for r in clinics)\n"
                   'answer = int(total)',
  'solution_note': 'Sum the patient volumes of the four specified rural clinics.'},
 {'id': 'treemap01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is South Valley more operationally resilient than North Reach based on mean continuity_score? (A) Yes  '
              '(B) No  (C) They are equal  (D) Resilience is not defined. Answer with the option letter only.',
  'solution_code': 'by_region = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('hierarchy_level')) == 'clinic':\n"
                   "        region = str(r.get('service_region') or '')\n"
                   '        if region:\n'
                   "            by_region.setdefault(region, []).append(float(r.get('continuity_score') or 0))\n"
                   "south = by_region.get('South Valley', [])\n"
                   "north = by_region.get('North Reach', [])\n"
                   'if not south or not north:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    south_mean = sum(south) / len(south)\n'
                   '    north_mean = sum(north) / len(north)\n'
                   "    answer = 'A' if south_mean > north_mean else ('B' if south_mean < north_mean else 'C')",
  'solution_note': 'Trap: despite lower volume than North Reach, South Valley has higher continuity and is more '
                   'resilient.'},
 {'id': 'treemap01_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "Which metric switch would most dramatically change the interpretation of North Reach's performance? (A) "
              'patient_volume to missed_followup_burden  (B) patient_volume to continuity_score  (C) clinic_id to '
              'care_program  (D) service_region to event_stage. Answer with the option letter only.',
  'solution_code': "rows=[r for r in ds.get('_records',[]) if r.get('hierarchy_level')=='clinic']; north=[r for r in rows if r.get('service_region')=='North Reach']\ndef avg(g): return sum(float(r.get('continuity_score') or 0) for r in g)/len(g) if g else 0\nanswer='B' if north and avg(north)<avg(rows) else 'A'",
  'solution_note': 'Trap: area shows strength, but color by continuity exposes weakness — the key reversal mechanism.'}]
def resolve_package() -> Dict[str, Any]:
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        return load_json(pkg_path)
    return {"chart_type": CHART_TYPE, "chart_config": {"default_metric": "patient_volume"}}


def _network_total_patient_volume(records: List[Dict[str, Any]]) -> float:
    root = next((r for r in records if r.get("hierarchy_level") == "root"), None)
    if root is not None:
        return float(root.get("patient_volume") or 0)
    regions = [r for r in records if r.get("hierarchy_level") == "region"]
    return sum(float(r.get("patient_volume") or 0) for r in regions)


def _regions_sorted_by_volume_desc(records: List[Dict[str, Any]]) -> List[Tuple[str, float]]:
    regions = [r for r in records if r.get("hierarchy_level") == "region"]
    vols = [(str(r.get("service_region") or "").strip(), float(r.get("patient_volume") or 0)) for r in regions]
    return sorted([(n, v) for n, v in vols if n], key=lambda x: (-x[1], x[0]))


def _volume_leader_region(records: List[Dict[str, Any]]) -> str:
    ordered = _regions_sorted_by_volume_desc(records)
    return ordered[0][0] if ordered else ""


def _second_volume_region(records: List[Dict[str, Any]]) -> str:
    ordered = _regions_sorted_by_volume_desc(records)
    return ordered[1][0] if len(ordered) >= 2 else ""


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    value_field = str(fr.get("value") or "patient_volume")
    group_field = str(fr.get("group") or "service_region")
    gap_count = sum(1 for r in records if r.get("staffing_gap_flag") is True)
    vol_leader = _volume_leader_region(records)
    return {
        "_records": records,
        "field_mapping": {"x_field": group_field, "y_field": value_field},
        "story_metadata": dict(data.get("story_metadata") or {}),
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_ID),
        "total_records": len(records),
        "flag_counts": {"staffing_gap_flag": gap_count},
        "network_total_patient_volume": _network_total_patient_volume(records),
        "volume_leader_region": vol_leader,
        "second_volume_region": _second_volume_region(records),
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
    desc = pick_description(data)
    inst = str(data.get("instance_id") or "")
    if not inst:
        src = str(data.get("_source_name") or "")
        inst = Path(src).stem if src else THEME_ID
    return {
        "id": inst,
        "instance_id": inst,
        "title": title,
        "description": desc,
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
            "drillDown",
            "switch_metric",
            "filter_region",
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
    data    = load_json(data_path)
    records = extract_records(data)
    if not records:
        return False, f"no records in {data_path.name}"

    title   = pick_title(data)
    tagline = pick_tagline(data)
    demo    = build_demo_payload(data, records, layout_id)
    hr = (demo.get("payload") or {}).get("hierarchy_root")
    if not isinstance(hr, dict) or not hr.get("children"):
        return False, f"missing hierarchy_root in {data_path.name}"

    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    pkg = resolve_package()
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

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


def scan_data_files(data_path: Any, data_dir: Path) -> List[Path]:
    if data_path:
        dp = Path(data_path)
        if dp.is_file() and is_instance_json(dp):
            return [dp]
        if dp.is_dir():
            return sorted(p for p in dp.glob("*.json") if is_instance_json(p))
    if data_dir.is_dir():
        return sorted(p for p in data_dir.glob("*.json") if is_instance_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Generate treemap01 dataset HTML + QA artifacts.")
    ap.add_argument("data_path", nargs="?", type=Path,
                    help="single data JSON or directory")
    ap.add_argument("--data-dir",    type=Path, default=DEFAULT_DATA_DIR,
                    help="data json directory")
    ap.add_argument("--output-dir",  type=Path, default=DEFAULT_OUT_DIR,
                    help="output dataset directory")
    ap.add_argument("--layout",      type=str, default="L01",
                    help="layout id")
    ap.add_argument("--all-layouts", action="store_true",
                    help="emit all layouts")
    ap.add_argument("--overwrite",   action="store_true",
                    help="overwrite existing files")
    ap.add_argument("--list-layouts",action="store_true",
                    help="print layout ids and exit")
    args = ap.parse_args()

    if args.list_layouts:
        layouts = get_layouts_for_chart(CHART_TYPE)
        print(json.dumps([x["id"] for x in layouts], ensure_ascii=False, indent=2))
        return 0

    tpl_path = SCRIPT_DIR / TEMPLATE_NAME
    if not tpl_path.is_file():
        print(f"[error] template missing: {tpl_path}", file=sys.stderr)
        return 1
    template    = tpl_path.read_text(encoding="utf-8")
    tools_embed = load_echarts_tools_embed()

    data_files = scan_data_files(args.data_path, args.data_dir)
    if not data_files:
        print("[error] no data json files found", file=sys.stderr)
        return 1

    layout_ids  = ([x["id"] for x in get_layouts_for_chart(CHART_TYPE)]
                   if args.all_layouts else [args.layout])

    ok = 0
    total_jobs = len(data_files) * len(layout_ids)
    for data_file in data_files:
        for layout_id in layout_ids:
            success, msg = process_one(
                data_path   = data_file.resolve(),
                out_dir     = args.output_dir.resolve(),
                layout_id   = layout_id,
                overwrite   = args.overwrite,
                template    = template,
                tools_embed = tools_embed,
            )
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {data_file.name} {layout_id}: {msg}")

    print(json.dumps({
        "ok":         ok,
        "total_jobs": total_jobs,
        "output_dir": str(args.output_dir),
    }, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
