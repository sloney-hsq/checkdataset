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

THEME_ID = "sankey_01"
CHART_TYPE = "sankey"
TEMPLATE_NAME = "sankey01_template.html"
PACKAGE_RE = "zzz_sankey_01_package_re.json"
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
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'sankey_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Sankey diagram (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'sankey')\n"
                   "if chart_type == 'sankey':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'sankey' in the package specification."},
 {'id': 'sankey_01_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'What is the title of the chart? (A) Patient Flow Through Regional Care Network (B) Largest Intake Route '
              'Hides the Weakest Treatment Completion Yield (C) Efficiency Comparison of Referral Channels (D) Hidden '
              'Leakage in Fast-Track Treatment. Answer with the option letter only.',
  'solution_code': "title = ds.get('title', '')\n"
                   "if 'Largest Intake Route Hides the Weakest Treatment Completion Yield' in title:\n"
                   "    answer = 'B'\n"
                   "elif 'Patient Flow' in title:\n"
                   "    answer = 'A'\n"
                   "elif 'Efficiency Comparison' in title:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The exact title is provided in the seed context and matches option B.'},
 {'id': 'sankey_01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What is the flow_volume of the link from source_node 'H-REF-01' to target_node 'ND2-01-101'? Answer as "
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('source_node') == 'H-REF-01' and r.get('target_node') == 'ND2-01-101':\n"
                   "        answer = round(float(r.get('flow_volume', 0)), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': "Direct lookup of a specific link's flow_volume from the records."},
 {'id': 'sankey_01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum flow_volume among all records? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 4)",
  'solution_note': 'The global maximum flow_volume is precomputed in derived stats.'},
 {'id': 'sankey_01_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'Are any links labeled hospital_referral? (A) Yes (B) No. Answer with the option letter only.',
 'solution_code': "answer = 'A' if int(ds.get('stage_counts', {}).get('hospital_referral', 0)) > 0 else 'B'",
 'solution_note': 'Check whether the named referral-channel label occurs.'},
 {'id': 'sankey_01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_01_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is total outflow of H-REF-01 minus total outflow of CS-REF-02? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "h_out = ds['chart_specific']['node_outflow'].get('H-REF-01', 0)\n"
                   "cs_out = ds['chart_specific']['node_outflow'].get('CS-REF-02', 0)\n"
                   'diff = h_out - cs_out\n'
                   'answer = round(diff, 4)',
  'solution_note': 'Compare precomputed outflows of two primary referral nodes.'},
 {'id': 'sankey_01_q08',
 'level': 'L2',
 'question_type': 'window_analysis',
 'question': 'What is the maximum visible flow_volume on a link in stage_id 2? Answer as a decimal rounded to 4 places '
             '(e.g. 0.1234).',
 'solution_code': "records = ds.get('_records', [])\n"
                  "values = [float(r.get('flow_volume') or 0) for r in records if str(r.get('stage_id') or '') == "
                  "'2']\n"
                  'answer = round(max(values), 4) if values else 0.0',
 'solution_note': 'Use the visible extreme among links in the named stage.'},
 {'id': 'sankey_01_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many records have flow_volume greater than 50000? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "count = sum(1 for r in records if float(r.get('flow_volume', 0)) > 50000)\n"
                   'answer = count',
  'solution_note': 'Count records exceeding 50000 in flow_volume; interaction cost is low since only extreme values '
                   'are few.'},
 {'id': 'sankey_01_q10',
 'level': 'L2',
 'question_type': 'pattern_synthesis',
 'question': 'What is the maximum visible flow_volume for the moderate_risk severity cohort? Answer as a decimal '
             'rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('moderate_risk', 0.0)), 4)",
 'solution_note': "Use the named cohort's visible extreme."},
 {'id': 'sankey_01_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'When comparing severity cohorts by mean flow_volume, which cohort has the highest value? (A) low_risk '
              '(B) moderate_risk (C) high_risk (D) critical_risk. Answer with the option letter only.',
  'solution_code': "rank_desc = ds['group_rank_by_mean_y_desc']\n"
                   "top = rank_desc[0] if rank_desc else ''\n"
                   "if top == 'low_risk':\n"
                   "    answer = 'A'\n"
                   "elif top == 'moderate_risk':\n"
                   "    answer = 'B'\n"
                   "elif top == 'high_risk':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Identify the cohort with highest mean flow_volume using precomputed ranking.'},
 {'id': 'sankey_01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which node has the highest total outflow? (A) H-REF-01 (B) CS-REF-02 (C) FT-TREAT-03 (D) RELAPSE-05. '
              'Answer with the option letter only.',
  'solution_code': "top_node = ds['chart_specific']['top_outflow_node']\n"
                   "if top_node == 'H-REF-01':\n"
                   "    answer = 'A'\n"
                   "elif top_node == 'CS-REF-02':\n"
                   "    answer = 'B'\n"
                   "elif top_node == 'FT-TREAT-03':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Use precomputed top outflow node from chart-specific stats.'},
 {'id': 'sankey_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_01_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on the default view (stages 1-3), which referral channel appears most effective? (A) '
              'hospital_referral (B) community_screening (C) self_referral (D) emergency_intake. Answer with the '
              'option letter only.',
  'solution_code': "channels = ['hospital_referral', 'community_screening', 'self_referral', 'emergency_intake']\n"
                   'totals = {channel: 0.0 for channel in channels}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('stage_id')) not in {'1', '2', '3'}:\n"
                   '        continue\n'
                   "    channel = str(r.get('referral_channel') or '')\n"
                   '    if channel in totals:\n'
                   "        totals[channel] += float(r.get('flow_volume') or 0)\n"
                   'leader = max(totals, key=totals.get)\n'
                   "answer = {'hospital_referral': 'A', 'community_screening': 'B', 'self_referral': 'C', "
                   "'emergency_intake': 'D'}[leader]",
  'solution_note': 'Trap: the default view hides stages 4-6 where outcomes diverge; hospital_referral appears best '
                   'initially but is worst in completion.'},
 {'id': 'sankey_01_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': "When filtering to the 'moderate_risk' cohort, which referral channel shows higher path_efficiency? (A) "
              'hospital_referral (B) community_screening (C) Both equal (D) Neither has data. Answer with the option '
              'letter only.',
  'solution_code': "channels = ['hospital_referral', 'community_screening']\n"
                   'values = {channel: [] for channel in channels}\n'
                   "for r in ds.get('_records', []):\n"
                   "    channel = str(r.get('referral_channel') or '')\n"
                   "    if str(r.get('severity_cohort')) == 'moderate_risk' and channel in values and "
                   "r.get('path_efficiency') is not None:\n"
                   "        values[channel].append(float(r['path_efficiency']))\n"
                   'means = {channel: sum(items) / len(items) for channel, items in values.items() if items}\n'
                   'if len(means) < 2:\n'
                   "    answer = 'D'\n"
                   "elif means['hospital_referral'] > means['community_screening']:\n"
                   "    answer = 'A'\n"
                   "elif means['community_screening'] > means['hospital_referral']:\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C' ",
  'solution_note': 'Trap: aggregate view masks the fact that community_screening is superior for the largest subgroup '
                   '(moderate_risk).'},
 {'id': 'sankey_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the path_efficiency value for links originating from 'H-REF-01'? Answer as a decimal rounded to "
              '4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "eff_vals = [float(r.get('path_efficiency', 0)) for r in records if r.get('source_node') == "
                   "'H-REF-01']\n"
                   '# All such links have same efficiency per generator logic\n'
                   'if eff_vals:\n'
                   '    answer = round(eff_vals[0], 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'All H-REF-01 links share path_efficiency=0.32 as per generator code; trap is that this low '
                   'efficiency contradicts its visual dominance.'},
 {'id': 'sankey_01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the path_efficiency value for links originating from 'CS-REF-02'? Answer as a decimal rounded "
              'to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "eff_vals = [float(r.get('path_efficiency', 0)) for r in records if r.get('source_node') == "
                   "'CS-REF-02']\n"
                   'if eff_vals:\n'
                   '    answer = round(eff_vals[0], 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'All CS-REF-02 links share path_efficiency=0.74; this high efficiency makes it the hidden winner '
                   'despite smaller volume.'},
 {'id': 'sankey_01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does FT-TREAT-03 receive more than half of the hospital-referral outflow from H-REF-01? (A) Yes (B) No (C) It receives more than half of community flow (D) The hospital-referral outflow is evenly split. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('source_node')) == 'H-REF-01']\n"
                   "total = sum(float(r.get('flow_volume') or 0) for r in rows)\n"
                   "to_bottleneck = sum(float(r.get('flow_volume') or 0) for r in rows if str(r.get('target_node')) == "
                   "'FT-TREAT-03')\n"
                   'share = to_bottleneck / total if total else 0.0\n'
                   "answer = 'A' if share > 0.5 else ('D' if total else 'B')",
  'solution_note': "Trap: FT-TREAT-03 appears as a major treatment node, but it's actually a failure point causing "
                   'high relapse for the dominant route.'},
 {'id': 'sankey_01_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest flow_volume value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_volume'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_volume values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_package_payload() -> Dict[str, Any]:
    p = SCRIPT_DIR / PACKAGE_RE
    if p.is_file():
        return load_json(p)
    return {"chart_type": CHART_TYPE}


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def is_instance_json(path: Path) -> bool:
    return path.suffix.lower() == ".json" and path.name.lower() != "bundle_summary.json"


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
    theme_path = SCRIPT_DIR / "zzz_sankey_01_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("title"):
                return str(theme["title"])
        except (OSError, json.JSONDecodeError):
            pass
    return THEME_ID


_REMOVED_SCENARIO_LEAD = (
    "A fictional regional care network tracks patients from referral channel to intake clinic, "
    "treatment track, discharge status, and six-month follow-up. "
)


def _strip_removed_scenario_lead(text: str) -> str:
    t = str(text or "").strip()
    if t.startswith(_REMOVED_SCENARIO_LEAD):
        return t[len(_REMOVED_SCENARIO_LEAD) :].lstrip()
    return t


def pick_description(data: Dict[str, Any]) -> str:
    if data.get("description"):
        return _strip_removed_scenario_lead(str(data["description"]))
    theme_path = SCRIPT_DIR / "zzz_sankey_01_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("scenario"):
                return _strip_removed_scenario_lead(str(theme["scenario"]))
        except (OSError, json.JSONDecodeError):
            pass
    return str(data.get("scenario_mode") or "")


def pick_chart_caption(data: Dict[str, Any]) -> str:
    theme_path = SCRIPT_DIR / "zzz_sankey_01_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            s = _strip_removed_scenario_lead(str(theme.get("scenario") or "")).strip()
            if s:
                dot = s.find(". ")
                if dot != -1:
                    return s[: dot + 1]
                if len(s) > 220:
                    return s[:217] + "…"
                return s
        except (OSError, json.JSONDecodeError):
            pass
    return "Flow · referral channel · metric · stage window"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo = dict(data)
    demo["records"] = records
    payload = dict(data.get("payload") or {})
    payload["kind"] = "tabular"
    payload["records"] = records
    demo["payload"] = payload
    demo["layout"] = layout
    demo["chart_type"] = data.get("chart_type", CHART_TYPE)
    demo["theme_id"] = data.get("theme_id", THEME_ID)
    demo["chart_slug"] = data.get("chart_slug", THEME_ID)
    if "chart_config" not in demo:
        demo["chart_config"] = {
            "metric_fields": ["flow_volume", "path_efficiency", "loss_metric"],
            "default_metric": "flow_volume",
            "supports_vertical_brush": False,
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


def _median_floats(xs: List[float]) -> float:
    s = sorted(xs)
    n = len(s)
    if not n:
        return 0.0
    m = n // 2
    return float(s[m]) if n % 2 else (s[m - 1] + s[m]) / 2.0


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    src_k = str(fr.get("source") or "source_node")
    tgt_k = str(fr.get("target") or "target_node")
    val_k = str(fr.get("value") or "flow_volume")
    grp_k = str(fr.get("group") or fr.get("group_by_field") or "severity_cohort")

    vals = [float(r.get(val_k, 0) or 0) for r in records]
    n_all = len(vals)
    y_global = {
        "max": max(vals) if vals else 0.0,
        "min": min(vals) if vals else 0.0,
        "mean": sum(vals) / n_all if n_all else 0.0,
        "median": _median_floats(vals),
    }

    by_group: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(grp_k) or "")
        if g:
            by_group.setdefault(g, []).append(float(r.get(val_k, 0) or 0))
    group_mean_y = {k: sum(v) / len(v) for k, v in by_group.items()}
    group_median_y = {k: _median_floats(v) for k, v in by_group.items()}
    group_counts = {k: len(v) for k, v in by_group.items()}
    group_min_y = {k: min(v) for k, v in by_group.items()}
    group_rank_by_mean_y_desc = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k], reverse=True)

    stage_counts: Dict[str, int] = {}
    for r in records:
        ch = str(r.get("referral_channel") or "")
        stage_counts[ch] = stage_counts.get(ch, 0) + 1

    node_outflow: Dict[str, float] = {}
    for r in records:
        snode = str(r.get(src_k) or "")
        node_outflow[snode] = node_outflow.get(snode, 0.0) + float(r.get(val_k, 0) or 0)
    top_outflow_node = max(node_outflow, key=lambda k: node_outflow[k]) if node_outflow else ""

    # build_ds_context keys (for QA solution_code): title, _records, field_mapping,
    # y_global {max,min,mean,median}, group_mean_y, group_median_y, group_counts,
    # group_min_y, group_rank_by_mean_y_desc, stage_counts (counts records per
    # referral_channel — legacy name), total_records, story_metadata, raw_field_roles,
    # chart_type, theme_id, applied_mechanisms, chart_specific {node_outflow, top_outflow_node}.

    return {
        "title": pick_title(data),
        "_records": records,
        "field_mapping": {
            "source_field": src_k,
            "target_field": tgt_k,
            "value_field": val_k,
            "x_field": src_k,
            "y_field": val_k,
        },
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_median_y": group_median_y,
        "group_counts": group_counts,
        "group_min_y": group_min_y,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "raw_field_roles": fr,
        "chart_type": str(data.get("chart_type") or CHART_TYPE),
        "theme_id": str(data.get("theme_id") or THEME_ID),
        "applied_mechanisms": list(data.get("applied_mechanisms") or []),
        "chart_specific": {
            "node_outflow": node_outflow,
            "top_outflow_node": top_outflow_node,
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
        "supported_interactions": ["hover", "click", "in_context_click"],
        "qa_pairs": qa_pairs,
    }



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def _unique_preserve_order(items: List[str]) -> List[str]:
    seen: set = set()
    out: List[str] = []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _metric_fields_for_demo(data: Dict[str, Any]) -> List[str]:
    """Match sankey01_template.html: unique((chart_config.metric_fields || ['flow_volume']).concat(...))."""
    cc = data.get("chart_config") or {}
    base = list(cc.get("metric_fields") or ["flow_volume"])
    merged = base + ["flow_volume", "path_efficiency", "loss_metric"]
    return _unique_preserve_order([str(m) for m in merged if m is not None])


def _severity_options_for_demo(records: List[Dict[str, Any]]) -> List[str]:
    """Match template: unique(['all'].concat(record severity_cohort values))."""
    out: List[str] = ["all"]
    seen: set = {"all"}
    for r in records:
        sv = str(r.get("severity_cohort") or "").strip()
        if sv and sv not in seen:
            seen.add(sv)
            out.append(sv)
    return out


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    metric_opts = _metric_fields_for_demo(data)
    if not metric_opts:
        metric_opts = ["flow_volume", "path_efficiency", "loss_metric"]
    severity_opts = _severity_options_for_demo(records)
    if not severity_opts:
        severity_opts = ["all"]
    active: Dict[str, str] = {
        "metric": rng.choice(metric_opts),
        "severity": rng.choice(severity_opts),
    }
    return {"active_controls": active, "metric_field": active["metric"]}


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
    stem = f"{data_path.stem}_{layout_id}"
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

    pkg = resolve_package_payload()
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
    parser = argparse.ArgumentParser()
    parser.add_argument("data_path", nargs="?", type=Path)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--layout", type=str, default="L01")
    parser.add_argument("--all-layouts", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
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
