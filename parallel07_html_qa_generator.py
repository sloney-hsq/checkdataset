#!/usr/bin/env python3
"""
parallel_07：data JSON -> parallel07_template.html 内联脚本注入 -> outputs/dataset（HTML + QA JSON，含 _show 变体）。
QA_POOL 嵌入模式：20 道题库，每份 HTML 随机抽 10 道，exec(solution_code) 动态算答案。
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "parallel07_template.html"
PACKAGE_NAME = "zzz_parallel_07_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel_07"
QA_SAMPLE_SIZE = 4

STAGES = ["all", "before_incident", "during_incident", "after_incident"]
CANDIDATES = ["off", "on"]

# QA_POOL 引用的数值轴：与 dimension_fields 求并集写入 multi_y_stats，避免字段列表缺失时 KeyError
PARALLEL_07_MULTI_Y_DIMS: Tuple[str, ...] = (
    "ad_yield",
    "complaint_ratio",
    "repeat_view_rate",
    "subscription_lift",
)

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'parallel_07_q01', 'level': 'L0', 'question_type': 'chart_type_identification', 'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Parallel coordinates  (D) Scatter plot. Answer with the option letter only.', 'solution_code': "chart_type = pkg.get('chart_type', ds.get('chart_type', 'parallel'))\nif chart_type == 'parallel':\n    answer = 'C'\nelif chart_type == 'bar':\n    answer = 'A'\nelif chart_type == 'line':\n    answer = 'B'\nelse:\n    answer = 'D'", 'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification."}, {'id': 'parallel_07_q02', 'level': 'L0', 'question_type': 'encoding_channel_lookup', 'question': 'Which field is used to group or color the lines in the parallel coordinates? (A) content_genre  (B) stage_code  (C) promotion_strategy  (D) campaign_id. Answer with the option letter only.', 'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\nif group_field == 'promotion_strategy':\n    answer = 'C'\nelif group_field == 'content_genre':\n    answer = 'A'\nelif group_field == 'stage_code':\n    answer = 'B'\nelse:\n    answer = 'D'", 'solution_note': "The raw_field_roles specifies 'promotion_strategy' as the group_by_field for coloring lines."}, {'id': 'parallel_07_q03', 'level': 'L1', 'question_type': 'proportion_calculation', 'question': 'Which promotion_strategy has the most records (largest row count per strategy)? (A) organic_push  (B) influencer_collab  (C) provocative_thumbnail  (D) email_blast or another strategy not listed in A–C.', 'solution_code': "gc = ds.get('group_counts') or {}\nif not gc:\n    answer = 'D'\nelse:\n    mv = max(gc.values())\n    tops = [k for k, v in gc.items() if v == mv]\n    if len(tops) > 1:\n        answer = 'D'\n    else:\n        top = tops[0]\n        if top == 'organic_push':\n            answer = 'A'\n        elif top == 'influencer_collab':\n            answer = 'B'\n        elif top == 'provocative_thumbnail':\n            answer = 'C'\n        else:\n            answer = 'D'", 'solution_note': 'Unique argmax of group_counts → A/B/C for three named strategies; ties or other top strategy → D.'}, {'id': 'parallel_07_q04', 'level': 'L1', 'question_type': 'value_retrieval', 'question': 'Sort records with non-null ad_yield by the tooltip-visible pair (campaign_id, displayed Stage label) and use the first 8 records. What is their mean ad_yield? Answer rounded to 2 decimal places.', 'solution_code': "rows = sorted((r for r in ds.get('_records', []) if r.get('ad_yield') is not None and r.get('campaign_id') and r.get('stage_label')), key=lambda r: (str(r.get('campaign_id')), str(r.get('stage_label'))))[:8]\nvals = [float(r['ad_yield']) for r in rows]\nanswer = round(sum(vals) / len(vals), 2) if vals else 0.0", 'solution_note': 'The eight-record window is defined by campaign_id and displayed Stage label, both visible in the tooltip, rather than payload order.'}, {'id': 'parallel_07_q05', 'level': 'L1', 'question_type': 'extremum_identification', 'question': "What is the minimum 'complaint_ratio' observed among all 'organic_push' records? Answer as a decimal rounded to 4 places (e.g. 0.1234).", 'solution_code': "gf = ds['raw_field_roles']['group_by_field']\norganic = [r for r in ds.get('_records', []) if str(r.get(gf)) == 'organic_push']\nif organic:\n    min_val = min(float(r['complaint_ratio']) for r in organic)\nelse:\n    min_val = 0.0\nanswer = round(min_val, 4)", 'solution_note': "Filter all records by 'organic_push' strategy and find the minimum complaint_ratio value."}, {'id': 'parallel_07_q06', 'level': 'L1', 'question_type': 'count_or_existence', 'question': 'In the default chart view, what is the largest complaint_ratio value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'complaint_ratio'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed complaint_ratio values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'parallel_07_q07', 'level': 'L2', 'question_type': 'window_analysis', 'question': "After brushing to select only campaigns with 'ad_yield' above 3.5, how many of those belong to the 'provocative_thumbnail' strategy? Answer as an integer.", 'solution_code': "high_ad_yield_records = [r for r in ds.get('_records', []) if r.get('ad_yield', 0) > 3.5]\nprovocative_count = sum(1 for r in high_ad_yield_records if r.get('promotion_strategy') == 'provocative_thumbnail')\nanswer = provocative_count", 'solution_note': "Filter records with ad_yield > 3.5 and count those using the 'provocative_thumbnail' strategy."}, {'id': 'parallel_07_q08', 'level': 'L2', 'question_type': 'outlier_identification', 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)", 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'}, {'id': 'parallel_07_q09', 'level': 'L2', 'question_type': 'cross_entity_comparison', 'question': 'Using the first four organic_push and first four provocative_thumbnail campaigns in sorted campaign_id order during before_incident, what is the mean repeat_view_rate difference (organic minus provocative)? (8 points total.)', 'solution_code': "def f(g):\n v=[]\n for r in sorted(ds.get('_records',[]),key=lambda x:str(x.get('campaign_id',''))):\n  if str(r.get('promotion_strategy'))==g and r.get('stage_code')=='before_incident':\n   v.append(float(r.get('repeat_view_rate') or 0))\n   if len(v)==4: break\n return v\na,b=f('organic_push'),f('provocative_thumbnail')\nanswer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)", 'solution_note': 'Four fixed sorted campaigns per strategy.'}, {'id': 'parallel_07_q10', 'level': 'L2', 'question_type': 'trend_direction', 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)", 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'}, {'id': 'parallel_07_q11', 'level': 'L2', 'question_type': 'pattern_synthesis', 'question': "Among campaigns with 'ad_yield' above 3.0, which listed promotion strategy has the highest mean 'complaint_ratio'? (A) organic_push (B) influencer_collab (C) provocative_thumbnail (D) cross_platform_boost. Answer with the option letter only.", 'solution_code': "rows = [r for r in ds.get('_records', []) if float(r.get('ad_yield') or 0) > 3.0]\nchoices = {'A': 'organic_push', 'B': 'influencer_collab', 'C': 'provocative_thumbnail', 'D': 'cross_platform_boost'}\nmeans = {}\nfor letter, name in choices.items():\n    values = [float(r.get('complaint_ratio') or 0) for r in rows if r.get('promotion_strategy') == name]\n    if values:\n        means[letter] = sum(values) / len(values)\nanswer = min((letter for letter, value in means.items() if value == max(means.values())), default='D')", 'solution_note': 'Filter by the stated ad_yield threshold, then select the largest mean complaint_ratio among the four named strategies; ties use the earliest option letter.'}, {'id': 'parallel_07_q12', 'level': 'L2', 'question_type': 'window_analysis', 'question': 'After filtering to during_incident, which listed promotion strategy has the highest mean complaint_ratio? If tied, choose the alphabetically earliest listed strategy. (A) email_blast (B) provocative_thumbnail (C) influencer_collab (D) homepage_feature. Answer with the option letter only.', 'solution_code': "choices = ['email_blast', 'provocative_thumbnail', 'influencer_collab', 'homepage_feature']\nvalues = {name: [] for name in choices}\nfor r in ds.get('_records', []):\n    name = str(r.get('promotion_strategy') or '')\n    if name in values and str(r.get('stage_code') or '') == 'during_incident' and r.get('complaint_ratio') is not None:\n        values[name].append(float(r['complaint_ratio']))\nmeans = {name: sum(items) / len(items) for name, items in values.items() if items}\nleader = max(means, key=lambda name: (means[name], tuple(-ord(c) for c in name))) if means else ''\nanswer = {'email_blast':'A','provocative_thumbnail':'B','influencer_collab':'C','homepage_feature':'D'}.get(leader, 'D')", 'solution_note': 'The argmax is restricted to the four listed strategies, with a stated tie rule.'}, {'id': 'parallel_07_q13', 'level': 'L3', 'question_type': 'claim_verification', 'question': 'In the default chart view, what is the largest complaint_ratio value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'complaint_ratio'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed complaint_ratio values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'parallel_07_q14', 'level': 'L3', 'question_type': 'reversal_detection', 'question': 'Do the strategy sets tied for highest mean ad_yield and lowest mean complaint_ratio have exactly one identical member? (A) Yes (B) No (C) Data are insufficient (D) At least one metric has a tie for first. Answer with the option letter only.', 'solution_code': "ad = ds['multi_y_stats']['ad_yield']['group_mean']\ncomplaint = ds['multi_y_stats']['complaint_ratio']['group_mean']\nnames = sorted(set(ad) & set(complaint))\nif not names:\n    answer = 'C'\nelse:\n    best_ad, best_complaint = max(float(ad[n]) for n in names), min(float(complaint[n]) for n in names)\n    ad_leaders = {n for n in names if float(ad[n]) == best_ad}\n    complaint_leaders = {n for n in names if float(complaint[n]) == best_complaint}\n    if len(ad_leaders) != 1 or len(complaint_leaders) != 1:\n        answer = 'D'\n    else:\n        answer = 'A' if ad_leaders == complaint_leaders else 'B'", 'solution_note': 'The previous duplicate Yes/same-strategy options are replaced by mutually exclusive unique-leader, tie, and unavailable cases.'}, {'id': 'parallel_07_q15', 'level': 'L3', 'question_type': 'masking_effect_discovery', 'question': "Among campaigns with 'ad_yield' above 3.5, which listed promotion strategy has the highest mean 'moderation_flags'? (A) organic_push (B) influencer_collab (C) provocative_thumbnail (D) cross_platform_boost. Answer with the option letter only.", 'solution_code': "rows = [r for r in ds.get('_records', []) if float(r.get('ad_yield') or 0) > 3.5]\nchoices = {'A': 'organic_push', 'B': 'influencer_collab', 'C': 'provocative_thumbnail', 'D': 'cross_platform_boost'}\nmeans = {}\nfor letter, name in choices.items():\n    values = [float(r.get('moderation_flags') or 0) for r in rows if r.get('promotion_strategy') == name]\n    if values:\n        means[letter] = sum(values) / len(values)\nanswer = min((letter for letter, value in means.items() if value == max(means.values())), default='D')", 'solution_note': 'Filter by the stated ad_yield threshold, then select the largest mean moderation_flags among the four named strategies; ties use the earliest option letter.'}, {'id': 'parallel_07_q16', 'level': 'L3', 'question_type': 'structural_trap', 'question': "Which listed promotion strategy has the highest mean 'ad_yield'? (A) organic_push (B) influencer_collab (C) provocative_thumbnail (D) cross_platform_boost. Answer with the option letter only.", 'solution_code': "means = (ds.get('multi_y_stats') or {}).get('ad_yield', {}).get('group_mean', {})\nchoices = {'A': 'organic_push', 'B': 'influencer_collab', 'C': 'provocative_thumbnail', 'D': 'cross_platform_boost'}\npresent = {letter: float(means[name]) for letter, name in choices.items() if name in means}\nanswer = min((letter for letter, value in present.items() if value == max(present.values())), default='D')", 'solution_note': 'Compare mean ad_yield for the four named strategies; ties use the earliest option letter.'}, {'id': 'parallel_07_q17', 'level': 'L3', 'question_type': 'multi_step_derivation', 'question': 'In the default chart view, what is the largest complaint_ratio value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "metric = 'complaint_ratio'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0", 'solution_note': 'Hover the visible data points and compare their displayed complaint_ratio values; no metadata, hidden flag, internal ID, or implicit ordering is used.'}, {'id': 'parallel_07_q18', 'level': 'L3', 'question_type': 'multi_step_derivation', 'question': 'Among records with ad_yield above 3.3, what fraction have complaint_ratio above 2.5? Answer as a decimal rounded to 4 places (e.g. 0.1234).', 'solution_code': "high_ad = [r for r in ds.get('_records', []) if r.get('ad_yield') is not None and float(r['ad_yield']) > 3.3]\nanswer = round(sum(1 for r in high_ad if r.get('complaint_ratio') is not None and float(r['complaint_ratio']) > 2.5) / len(high_ad), 4) if high_ad else 0.0", 'solution_note': "The stated fixed ad_yield threshold, rather than an undefined 'top 10%', defines the numerator and denominator."}, {'id': 'parallel_07_q19', 'level': 'L3', 'question_type': 'claim_verification', 'question': 'Using the visible ad_yield and complaint_ratio dimensions, is organic_push both above the overall ad_yield average and below the overall complaint_ratio average? (A) Yes (B) No (C) Only below the complaint_ratio average (D) Only above the ad_yield average. Answer with the option letter only.', 'solution_code': "from statistics import mean\nrecords = ds.get('_records', [])\norganic = [r for r in records if str(r.get('promotion_strategy') or '') == 'organic_push']\nad_values = [float(r.get('ad_yield') or 0) for r in records if r.get('ad_yield') is not None]\ncomplaint_values = [float(r.get('complaint_ratio') or 0) for r in records if r.get('complaint_ratio') is not None]\norganic_ad = [float(r.get('ad_yield') or 0) for r in organic if r.get('ad_yield') is not None]\norganic_complaint = [float(r.get('complaint_ratio') or 0) for r in organic if r.get('complaint_ratio') is not None]\nif not organic_ad or not organic_complaint or not ad_values or not complaint_values:\n    answer = 'B'\nelse:\n    above_ad = mean(organic_ad) > mean(ad_values)\n    below_complaint = mean(organic_complaint) < mean(complaint_values)\n    answer = 'A' if above_ad and below_complaint else ('C' if below_complaint else ('D' if above_ad else 'B'))", 'solution_note': 'The strategy and both displayed dimensions are named directly; no hidden safe-strategy narrative is used.'}, {'id': 'parallel_07_q20', 'level': 'L3', 'question_type': 'structural_trap', 'question': "Which listed promotion strategy has the most records that are in both the global top quartile of 'ad_yield' and the global top quartile of 'complaint_ratio'? (A) organic_push (B) influencer_collab (C) provocative_thumbnail (D) email_blast. Answer with the option letter only.", 'solution_code': "records = ds.get('_records', [])\ndef pct(values, p):\n    values = sorted(values)\n    if not values:\n        return None\n    pos = (len(values) - 1) * p\n    lo, hi = int(pos), min(int(pos) + 1, len(values) - 1)\n    return values[lo] + (values[hi] - values[lo]) * (pos - lo)\nad_cut = pct([float(r.get('ad_yield') or 0) for r in records], 0.75)\ncomplaint_cut = pct([float(r.get('complaint_ratio') or 0) for r in records], 0.75)\nchoices = {'A': 'organic_push', 'B': 'influencer_collab', 'C': 'provocative_thumbnail', 'D': 'email_blast'}\ncounts = {letter: sum(1 for r in records if r.get('promotion_strategy') == name and float(r.get('ad_yield') or 0) >= ad_cut and float(r.get('complaint_ratio') or 0) >= complaint_cut) for letter, name in choices.items()} if ad_cut is not None and complaint_cut is not None else {}\nanswer = min((letter for letter, value in counts.items() if value == max(counts.values())), default='D')", 'solution_note': 'Use the global 75th-percentile cutoffs for both visible metrics, count matching records for each named strategy, and use the earliest option letter for a tie.'}]

# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _is_instance_data_json(p: Path) -> bool:
    return p.suffix.lower() == ".json" and p.name.lower() != "bundle_summary.json"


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
            th = load_json(pkg_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    mode = data.get("scenario_mode") or ""
    sid = data.get("seed_id") or ""
    parts = [f"Parallel ({THEME_SLUG})", mode, sid]
    return " - ".join(p for p in parts if p).strip()


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(
    data: Dict[str, Any],
    records: List[Dict[str, Any]],
    layout_id: str,
) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    out = {k: v for k, v in data.items() if k != "payload"}
    out["records"] = records
    out["payload"] = {"kind": "tabular", "records": records}
    out["field_roles"] = fr
    out["layout"] = layout
    out["story_metadata"] = data.get("story_metadata")
    out["variation_profile"] = data.get("variation_profile")
    out["theme_id"] = data.get("theme_id", THEME_SLUG)
    out["chart_type"] = data.get("chart_type", CHART_TYPE)
    out["chart_slug"] = data.get("chart_slug", THEME_SLUG)
    out["instance_id"] = data.get("instance_id")
    out["seed_id"] = data.get("seed_id")
    out["scenario_mode"] = data.get("scenario_mode")
    gf = str(fr.get("group_by_field") or "")
    models = sorted({str(r.get(gf)) for r in records if gf and r.get(gf)})
    if models:
        out["series_models"] = models
    return out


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


def render_html(
    template: str,
    title: str,
    demo_payload: Dict[str, Any],
    tools_embed: str,
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend key count unchanged (skill show-config-standardize)."""
    if not names:
        return {}
    n = len(names)
    if n <= 1:
        return {nm: True for nm in names}
    max_hide = min(4, n - 1)
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, series_names: List[str]) -> Dict[str, Any]:
    """Parallel: legend_selected + active_controls only; no data_zoom (this chart has no dataZoom)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    if not series_names:
        return cfg
    cfg["legend_selected"] = _random_legend_hide(series_names, rng)
    cfg["visible_series"] = sorted(s for s, v in cfg["legend_selected"].items() if v)
    cfg["hidden_series"] = sorted(s for s, v in cfg["legend_selected"].items() if not v)
    cfg["active_controls"] = {"stage": rng.choice(STAGES), "candidate": rng.choice(CANDIDATES)}
    return cfg


# ---------------------------------------------------------------------------
# QA_POOL 运行时支撑
# ---------------------------------------------------------------------------


def _p90_linear(vals: List[float]) -> float:
    if not vals:
        return 0.0
    v = sorted(vals)
    n = len(v)
    k = (n - 1) * 0.9
    f = int(k)
    c = min(f + 1, n - 1)
    return v[f] + (k - f) * (v[c] - v[f])


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or fr.get("series") or "")
    dim_fields: List[str] = list(fr.get("dimension_fields") or [])
    multi_dims = sorted(set(dim_fields) | set(PARALLEL_07_MULTI_Y_DIMS))

    group_counts: Dict[str, int] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if g:
            group_counts[g] = group_counts.get(g, 0) + 1

    stage_counts: Dict[str, int] = {}
    for r in records:
        s = str(r.get("stage_code") or "")
        if s:
            stage_counts[s] = stage_counts.get(s, 0) + 1

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    multi_y_stats: Dict[str, Any] = {}
    for dim in multi_dims:
        gv: Dict[str, List[float]] = {}
        av: List[float] = []
        for r in records:
            g = str(r.get(group_field, ""))
            v = r.get(dim)
            if v is None or g == "":
                continue
            fv = float(v)
            av.append(fv)
            gv.setdefault(g, []).append(fv)
        gm = {g: sum(vals) / len(vals) for g, vals in gv.items()}
        rank_asc = sorted(gm, key=gm.get)  # type: ignore[arg-type]
        mean_global = sum(av) / len(av) if av else 0.0
        multi_y_stats[dim] = {
            "group_mean": gm,
            "group_rank_asc": rank_asc,
            "std": _std(av) if av else 0.0,
            "min": min(av) if av else 0.0,
            "mean": mean_global,
            "p90": _p90_linear(av),
        }

    return {
        "_records": records,
        "field_mapping": {
            "x_field": group_field,
            "y_field": dim_fields[0] if dim_fields else "",
        },
        "y_global": {},
        "group_counts": group_counts,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "multi_y_stats": multi_y_stats,
        "metric_directions": data.get("metric_directions") or {},
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code，ds/pkg 作为上下文，返回 answer 变量值。"""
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
    """从 QA_POOL 随机抽 n_sample 道题，exec solution_code 得到答案。"""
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
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "promotion_strategy")
    dims = fr.get("dimension_fields") or []
    models = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    desc = (
        f"Parallel coordinates: {n} rows; dimensions include {', '.join(str(d) for d in dims)}. "
        f"Groups: {gf} ({', '.join(models)}); stages: stage_code."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "parallel",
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
            "brush_data",
            "in_context_click",
            "drag_node",
        ],
        "qa_pairs": qa_pairs,
        "notes": "Tabular data under outputs/data_json; HTML/QA for benchmark.",
    }


# ---------------------------------------------------------------------------
# process_one / main
# ---------------------------------------------------------------------------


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
    gf = str(fr.get("group_by_field") or "")
    series_names = sorted({str(r.get(gf)) for r in records if gf and r.get(gf)})
    show_cfg = build_show_config(stem, series_names)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = bundle_show.get("id", "") + "_show"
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


def find_data_files(data_path: Path) -> List[Path]:
    if data_path and data_path.exists():
        if data_path.is_file() and data_path.suffix.lower() == ".json":
            return [data_path] if _is_instance_data_json(data_path) else []
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if _is_instance_data_json(p))
    if DEFAULT_DATA_DIR.is_dir():
        return sorted(p for p in DEFAULT_DATA_DIR.glob("*.json") if _is_instance_data_json(p))
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description="parallel_07: data JSON -> HTML + QA (template inject)")
    ap.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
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
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed\d+\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != 10:
            print(
                f"[warn] seed json count {len(seed_files)} (expected 10 for full plan)",
                file=sys.stderr,
            )

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    out_dir = args.output_dir
    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    print(f"[data] {files[0].parent}")
    print(f"[out]  {out_dir.resolve()}")
    print("-" * 60)

    ok = 0
    total = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(
                p.resolve(), out_dir.resolve(), lid, args.overwrite, template, tools_embed
            )
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(out_dir)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
