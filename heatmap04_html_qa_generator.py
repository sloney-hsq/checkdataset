#!/usr/bin/env python3
"""
heatmap_04：数据 JSON -> heatmap04_template.html 注入 -> outputs/dataset（HTML + QA JSON）
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "heatmap04_template.html"
PACKAGE_NAME = "zzz_heatmap_04_package_re.json"
THEME_JSON_NAME = "zzz_heatmap_04_theme.json"
CHART_TYPE = "heatmap"
THEME_SLUG = "heatmap_04"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


QA_POOL: List[Dict[str, Any]] = [{'id': 'heatmap_04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Heatmap (D) Scatter plot. Answer with '
              'the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'heatmap')\n"
                   "if chart_type == 'heatmap':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'heatmap' in the package specification."},
 {'id': 'heatmap_04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field determines the color intensity of each cell in the default view? (A) view_count (B) '
              'escalations_per_10k_views (C) escalation_count (D) content_topic. Answer with the option letter only.',
  'solution_code': "value_field = (ds.get('raw_field_roles') or {}).get('value')\n"
                   "if value_field == 'escalation_count':\n"
                   "    answer = 'C'\n"
                   "elif value_field == 'view_count':\n"
                   "    answer = 'A'\n"
                   "elif value_field == 'escalations_per_10k_views':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The default color encoding uses 'escalation_count' as specified in raw_field_roles."},
 {'id': 'heatmap_04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What is the escalation_count for the 'youth_gaming' content topic and 'campus_loop' audience segment? "
              'Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('content_topic') == 'youth_gaming' and r.get('audience_segment') == 'campus_loop':\n"
                   "        answer = int(r.get('escalation_count') or 0)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0',
  'solution_note': 'Direct lookup of the raw escalation count for the visually dominant cell.'},
 {'id': 'heatmap_04_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the two cells youth_gaming x campus_loop and wellness_misinfo x late_night_commuter, what '
              "proportion show recommendation model 'Post Bundle' in their tooltips? Answer as a decimal rounded to 4 "
              'places.',
  'solution_code': "cells = {('youth_gaming', 'campus_loop'), ('wellness_misinfo', 'late_night_commuter')}\n"
                   "rows = [r for r in ds.get('_records', []) if (str(r.get('content_topic') or ''), "
                   "str(r.get('audience_segment') or '')) in cells]\n"
                   "answer = round(sum(1 for r in rows if str(r.get('recommendation_model') or '') == 'post_bundle') / "
                   'len(rows), 4) if rows else 0.0',
  'solution_note': 'The two named cells and recommendation_model are all shown in the current tooltip; only two '
                   'tooltip records are required.'},
 {'id': 'heatmap_04_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum value of escalations_per_10k_views across all records? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "vals = [float(r.get('escalations_per_10k_views') or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(vals), 4) if vals else 0.0',
  'solution_note': 'Find the highest normalized risk rate in the dataset.'},
 {'id': 'heatmap_04_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many distinct content topics are present in the dataset? Answer as an integer.',
  'solution_code': "topics = {str(r.get('content_topic')) for r in ds.get('_records', []) if r.get('content_topic')}\n"
                   'answer = len(topics)',
  'solution_note': 'Count unique content topics from the record list.'},
 {'id': 'heatmap_04_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "After switching to the escalations_per_10k_views metric, what is the value for the 'wellness_misinfo' "
              "topic and 'late_night_commuter' segment? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('content_topic') == 'wellness_misinfo' and r.get('audience_segment') == "
                   "'late_night_commuter':\n"
                   "        answer = round(float(r.get('escalations_per_10k_views') or 0), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0',
  'solution_note': 'Retrieve the normalized risk rate for the hidden hotspot after metric switch.'},
 {'id': 'heatmap_04_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is youth_gaming x campus_loop escalation_count minus wellness_misinfo x late_night_commuter '
              'escalation_count? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'yg_cl = 0\n'
                   'wm_lnc = 0\n'
                   'for r in records:\n'
                   "    if r.get('content_topic') == 'youth_gaming' and r.get('audience_segment') == 'campus_loop':\n"
                   "        yg_cl = int(r.get('escalation_count') or 0)\n"
                   "    elif r.get('content_topic') == 'wellness_misinfo' and r.get('audience_segment') == "
                   "'late_night_commuter':\n"
                   "        wm_lnc = int(r.get('escalation_count') or 0)\n"
                   'answer = yg_cl - wm_lnc',
  'solution_note': 'Defines the subtraction direction.'},
 {'id': 'heatmap_04_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the maximum visible escalations_per_10k_views value for the finance_scams topic? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "values = [float(r.get('escalations_per_10k_views') or 0) for r in records if "
                   "str(r.get('content_topic') or '') == 'finance_scams']\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Use the visible extreme for the named finance_scams topic.'},
 {'id': 'heatmap_04_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many records have escalations_per_10k_views greater than 35? Answer as an integer.',
  'solution_code': "count = sum(1 for r in ds.get('_records', []) if float(r.get('escalations_per_10k_views') or 0) > "
                   '35)\n'
                   'answer = count',
  'solution_note': 'Count cells exceeding the actionable risk threshold of 35 per 10k views.'},
 {'id': 'heatmap_04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'In the default chart view, what is the largest escalation_count value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'escalation_count'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed escalation_count values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'heatmap_04_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'Among youth_gaming, wellness_misinfo, finance_scams, and political_content, which topic has the largest '
              'individual-cell escalation_count when viewing after_bundle? If tied, choose alphabetically first. (A) '
              'youth_gaming (B) wellness_misinfo (C) finance_scams (D) political_content. Answer with the option '
              'letter only.',
  'solution_code': "choices = {'youth_gaming': 'A', 'wellness_misinfo': 'B', 'finance_scams': 'C', "
                   "'political_content': 'D'}\n"
                   'values = {topic: [] for topic in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    topic = str(r.get('content_topic') or '')\n"
                   "    if r.get('stage_code') == 'after_bundle' and topic in values:\n"
                   "        values[topic].append(float(r.get('escalation_count') or 0))\n"
                   'maxima = {topic: max(items) for topic, items in values.items() if items}\n'
                   'leader = min((topic for topic, value in maxima.items() if value == max(maxima.values())), '
                   "default='', key=str) if maxima else ''\n"
                   "answer = choices.get(leader, 'D')",
  'solution_note': 'Restricts the individual-cell maximum comparison to the listed topics and resolves ties '
                   'alphabetically.'},
 {'id': 'heatmap_04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest escalation_count value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'escalation_count'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed escalation_count values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'heatmap_04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Is the ranking of 'youth_gaming x campus_loop' higher than 'wellness_misinfo x late_night_commuter' "
              'when sorted by escalations_per_10k_views? (A) Yes (B) No (C) They are equal (D) Cannot compare. Answer '
              'with the option letter only.',
  'solution_code': 'yg_rate = 0.0\n'
                   'wm_rate = 0.0\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('content_topic') == 'youth_gaming' and r.get('audience_segment') == 'campus_loop':\n"
                   "        yg_rate = float(r.get('escalations_per_10k_views') or 0)\n"
                   "    elif r.get('content_topic') == 'wellness_misinfo' and r.get('audience_segment') == "
                   "'late_night_commuter':\n"
                   "        wm_rate = float(r.get('escalations_per_10k_views') or 0)\n"
                   'if yg_rate > wm_rate:\n'
                   "    answer = 'A'\n"
                   'elif yg_rate < wm_rate:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Trap: Raw counts suggest youth_gaming is worse, but its normalized rate (6-8) is far lower than '
                   'wellness_misinfo (35-47).'},
 {'id': 'heatmap_04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': "What causes the 'youth_gaming x campus_loop' block to appear as the highest risk in the default view? "
              '(A) High conditional risk per view (B) Massive view volume inflating raw counts (C) Low view count '
              'amplifying severity (D) Recommendation model bias. Answer with the option letter only.',
  'solution_code': "a=ds.get('_records',[]); c=next((x for x in a if x.get('content_topic')=='youth_gaming' and "
                   "x.get('audience_segment')=='campus_loop'),None); raw=max(a,key=lambda "
                   "x:float(x.get('escalation_count')or 0)) if a else None; norm=max(a,key=lambda "
                   "x:float(x.get('escalations_per_10k_views')or 0)) if a else None; answer='B' if c is raw and "
                   "float(c.get('escalations_per_10k_views')or 0)<float(norm.get('escalations_per_10k_views')or 0) "
                   "else 'A'",
  'solution_note': 'Confirms raw-count leadership but lower normalized risk than the normalized hotspot.'},
 {'id': 'heatmap_04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'At the wellness_misinfo x late_night_commuter cell, which additional rate is shown in the tooltip '
              'besides the main heatmap value? (A) Escalations per 10k views (B) Subscription conversion rate (C) '
              'Moderator salary rate (D) Creator retention rate. Answer with the option letter only.',
  'solution_code': "cell = next((r for r in ds['_records'] if str(r.get('content_topic') or '') == 'wellness_misinfo' "
                   "and str(r.get('audience_segment') or '') == 'late_night_commuter'), None)\n"
                   "answer = 'A' if cell is not None and cell.get('escalations_per_10k_views') is not None else 'D'",
  'solution_note': 'The named visible cell exposes escalations_per_10k_views in its record and tooltip.'},
 {'id': 'heatmap_04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the view_count for the 'youth_gaming' topic and 'campus_loop' segment? Answer as an integer.",
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('content_topic') == 'youth_gaming' and r.get('audience_segment') == 'campus_loop':\n"
                   "        answer = int(r.get('view_count') or 0)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0',
  'solution_note': 'Trap: This high view count explains why raw escalations are inflated despite low per-view risk.'},
 {'id': 'heatmap_04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the ratio of escalation_count to view_count (per view) for 'wellness_misinfo x "
              "late_night_commuter', scaled to per 10k views? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('content_topic') == 'wellness_misinfo' and r.get('audience_segment') == "
                   "'late_night_commuter':\n"
                   '        # Already provided as escalations_per_10k_views\n'
                   "        answer = round(float(r.get('escalations_per_10k_views') or 0), 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0',
  'solution_note': 'Trap: This value is high (35-47), revealing true risk masked in raw counts; the field is '
                   'precomputed.'},
 {'id': 'heatmap_04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For the youth_gaming x campus_loop cell, is escalations_per_10k_views greater than 100? (A) Yes (B) No '
              '(C) Equal to 100 (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('content_topic') or '') == 'youth_gaming' "
                   "and str(r.get('audience_segment') or '') == 'campus_loop']\n"
                   'if not rows:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    value = float(rows[0].get('escalations_per_10k_views') or 0)\n"
                   "    answer = 'A' if value > 100 else ('B' if value < 100 else 'C')",
  'solution_note': 'Read the visible normalized-risk value for the named heatmap cell.'},
 {'id': 'heatmap_04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Which interaction is necessary to discover that wellness_misinfo x late_night_commuter is the true risk '
              'hotspot? (A) Zoom into youth_gaming rows (B) Switch metric to escalations_per_10k_views (C) Filter to '
              'before_bundle stage (D) Reorder columns alphabetically. Answer with the option letter only.',
  'solution_code': "rows = ds['_records']\n"
                   "raw = max(rows, key=lambda r: float(r.get('escalation_count') or 0)) if rows else {}\n"
                   "normalized = max(rows, key=lambda r: float(r.get('escalations_per_10k_views') or 0)) if rows else "
                   '{}\n'
                   "answer = 'B' if raw and normalized and (str(raw.get('content_topic') or ''), "
                   "str(raw.get('audience_segment') or '')) != (str(normalized.get('content_topic') or ''), "
                   "str(normalized.get('audience_segment') or '')) else 'A'",
  'solution_note': 'Compare the raw-count and normalized-rate leaders; the different leaders require the visible '
                   'metric switch.'}]
def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


def package_expected_seed_count() -> int:
    if not DEFAULT_DATA_DIR.is_dir():
        return 10
    files = [p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p)]
    return max(10, len(files)) if files else 10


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
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if pkg_path.is_file():
        try:
            pkg = load_json(pkg_path)
            th = pkg.get("theme") or {}
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    mode = data.get("scenario_mode") or ""
    sid = data.get("seed_id") or ""
    parts = [f"Heatmap ({THEME_SLUG})", mode, sid]
    return " - ".join(p for p in parts if p).strip()


def pick_tagline(data: Dict[str, Any]) -> str:
    t = data.get("page_subtitle") or data.get("theme_tagline") or data.get("tagline")
    if t:
        return str(t).strip()
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return ""
    try:
        pkg = load_json(pkg_path)
        sm = (pkg.get("theme_spec") or {}).get("semantic_summary") or {}
        if sm.get("analytical_challenge"):
            return str(sm["analytical_challenge"]).strip()
        tensions = (pkg.get("theme") or {}).get("analysis_tensions") or []
        if tensions:
            return str(tensions[0]).strip()
    except (OSError, json.JSONDecodeError):
        pass
    return ""



def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct
    cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    cc = data.get("chart_config") or {}
    default_metrics = ["escalation_count", "escalations_per_10k_views"]
    default_filter = "stage_code"
    metrics = list(cc.get("metric_fields") or default_metrics)
    fk = str(cc.get("filter_field") or default_filter)
    vals = sorted({str(r.get(fk) or "") for r in records if r.get(fk) is not None and str(r.get(fk)) != ""})
    stage_fallback = ["before_bundle", "after_bundle", "post_bundle"]
    cohort_opts = ["all"] + (vals if vals else stage_fallback)
    m = rng.choice(metrics) if metrics else "escalation_count"
    cfg["active_controls"] = {
        "metric": m,
        "filter_cohort": rng.choice(cohort_opts),
    }
    cfg["metric_field"] = m
    return cfg


def weighted_row_mean(records: List[Dict[str, Any]], team: str, field: str) -> float:
    num = 0.0
    den = 0.0
    for r in records:
        if r.get("tutor_team") != team:
            continue
        w = float(r.get("session_volume") or 0)
        v = float(r.get(field) or 0)
        num += v * w
        den += w
    return num / den if den > 0 else 0.0


def weekend_indices() -> set:
    return {i for i in range(1, 13)}


def weekend_weighted_mean(records: List[Dict[str, Any]], team: str, field: str) -> float:
    wk = weekend_indices()
    num = 0.0
    den = 0.0
    for r in records:
        if r.get("tutor_team") != team:
            continue
        si = int(r.get("slot_index") or 0)
        if si not in wk:
            continue
        w = float(r.get("session_volume") or 0)
        v = float(r.get(field) or 0)
        num += v * w
        den += w
    return num / den if den > 0 else 0.0


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    existing = data.get("layout")
    if isinstance(existing, dict) and existing:
        layout = existing
    else:
        layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    cc = data.get("chart_config") or {
        "metric_fields": ["escalation_count", "escalations_per_10k_views"],
        "filter_field": "stage_code",
    }
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "chart_config": cc,
        "layout": layout,
        "layout_id": layout_id,
        "story_metadata": data.get("story_metadata"),
        "variation_profile": data.get("variation_profile"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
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
        pass
    return "[]"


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
        out = out.replace(
            '<p class="chart-subtitle page-tagline">__TAGLINE__</p>\n        ',
            "",
        )
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    x_field = str(fr.get("x") or fr.get("category_field") or fr.get("x_axis_field") or "audience_segment")
    y_field = str(fr.get("y") or fr.get("category_field") or "content_topic")
    value_field = str(fr.get("value") or fr.get("value_field") or "escalation_count")

    all_vals = [float(r.get(value_field) or 0) for r in records]

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0 if n else 0.0

    n_all = len(all_vals)
    y_global = {
        "max": max(all_vals) if all_vals else 0.0,
        "min": min(all_vals) if all_vals else 0.0,
        "mean": sum(all_vals) / n_all if n_all else 0.0,
        "median": _median(all_vals),
    }

    by_row: Dict[str, List[float]] = {}
    for r in records:
        row_key = str(r.get(y_field) or "")
        v = float(r.get(value_field) or 0)
        if row_key:
            by_row.setdefault(row_key, []).append(v)

    group_mean_y = {k: sum(vs) / len(vs) for k, vs in by_row.items()}
    group_counts = {k: len(vs) for k, vs in by_row.items()}
    group_median_y = {k: _median(vs) for k, vs in by_row.items()}
    group_min_y = {k: min(vs) if vs else 0.0 for k, vs in by_row.items()}

    recommendation_model_counts: Dict[str, int] = {}
    for r in records:
        m = str(r.get("recommendation_model") or "")
        recommendation_model_counts[m] = recommendation_model_counts.get(m, 0) + 1

    stage_code_counts: Dict[str, int] = {}
    for r in records:
        sc = str(r.get("stage_code") or "")
        stage_code_counts[sc] = stage_code_counts.get(sc, 0) + 1

    # Column-wise banding strength: per audience segment (x), spread of cell values across topics (y).
    col_to_vals: Dict[str, List[float]] = {}
    for r in records:
        cx = str(r.get(x_field) or "").strip()
        row_key = str(r.get(y_field) or "").strip()
        if not cx or not row_key:
            continue
        col_to_vals.setdefault(cx, []).append(float(r.get(value_field) or 0))
    col_spread: Dict[str, float] = {}
    for ck, vals in col_to_vals.items():
        col_spread[ck] = (max(vals) - min(vals)) if vals else 0.0
    if col_spread:
        mx_spread = max(col_spread.values())
        strongest_column_banding_segment = sorted(
            k for k, v in col_spread.items() if v == mx_spread
        )[0]
    else:
        strongest_column_banding_segment = ""

    return {
        "_records": records,
        "field_mapping": {"x_field": x_field, "y_field": y_field, "value_field": value_field},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "recommendation_model_counts": recommendation_model_counts,
        "stage_code_counts": stage_code_counts,
        "strongest_column_banding_segment": strongest_column_banding_segment,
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

    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    nr = str(sm.get("normalized_risk") or "")

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        raw_q = q["question"]
        try:
            rendered_q = raw_q.format(visible_leader=vl, normalized_risk=nr)
        except (KeyError, ValueError):
            rendered_q = raw_q
        qa_pairs.append(
            {
                "id": q["id"],
                "level": q.get("level", "L1"),
                "question_type": q.get("question_type", ""),
                "question": rendered_q,
                "answer": str(answer) if answer is not None else "",
                "solution_note": q.get("solution_note", ""),
            }
        )

    fr = data.get("field_roles") or {}
    y_field = str(fr.get("y") or "content_topic")
    x_field = str(fr.get("x") or "audience_segment")
    topics = sorted({str(r.get(y_field)) for r in records if r.get(y_field)})
    auds = sorted({str(r.get(x_field)) for r in records if r.get(x_field)})
    desc = (
        f"Heatmap: {len(topics)} topics x {len(auds)} segments. "
        f"Story: {sm.get('visible_leader', '')} vs {sm.get('normalized_risk', '')}."
    )

    return {
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": "heatmap",
        "title": title,
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "record_count": len(records),
        "description": desc,
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": ["hover", "click", "zoom_data", "brush_data", "in_context_click"],
        "qa_pairs": qa_pairs,
    }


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
    tagline = pick_tagline(data)
    stem = parse_seed_layout_stem(data_path, layout_id)
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("instance_id") or bundle_show.get("theme_id", "")) + "_show"
    bundle_show["variant"] = "show"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(Path(fp).exists() for fp, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        Path(fp).write_text(content, encoding="utf-8")

    return True, f"{stem} (4 files)"


def find_data_files(data_path: Path | None) -> List[Path]:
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
        description="heatmap_01: data JSON -> template -> outputs/dataset",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON (default: scan outputs/data_json)")
    ap.add_argument("--data-dir", type=Path, default=None, help="data directory")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="output directory")
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils id")
    ap.add_argument("--all-layouts", action="store_true", help="emit every layout in heatmap pool")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="print layout ids and exit")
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
        exp = package_expected_seed_count()
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed\d+\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != exp:
            print(
                f"[warn] {THEME_SLUG} seed files {len(seed_files)} vs expected {exp}",
                file=sys.stderr,
            )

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
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
