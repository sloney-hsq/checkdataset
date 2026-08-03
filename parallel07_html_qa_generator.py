#!/usr/bin/env python3
"""
parallel07：data JSON -> parallel07_template.html 内联脚本注入 -> outputs/dataset（HTML + QA JSON，含 _show 变体）。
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
THEME_SLUG = "parallel07"
QA_SAMPLE_SIZE = 4

STAGES = ["all", "before_incident", "during_incident", "after_incident"]
CANDIDATES = ["off", "on"]

# QA_POOL 引用的数值轴：与 dimension_fields 求并集写入 multi_y_stats，避免字段列表缺失时 KeyError
PARALLEL07_MULTI_Y_DIMS: Tuple[str, ...] = (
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
QA_POOL: List[Dict[str, str]] = [{'id': 'parallel07_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Parallel coordinates  (D) Scatter '
              'plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', ds.get('chart_type', 'parallel'))\n"
                   "if chart_type == 'parallel':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification."},
 {'id': 'parallel07_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to group or color the lines in the parallel coordinates? (A) content_genre  (B) '
              'stage_code  (C) promotion_strategy  (D) campaign_id. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\n"
                   "if group_field == 'promotion_strategy':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'content_genre':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_code':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The raw_field_roles specifies 'promotion_strategy' as the group_by_field for coloring lines."},
 {'id': 'parallel07_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Which promotion_strategy has the most records (largest row count per strategy)? (A) organic_push  (B) '
              'influencer_collab  (C) provocative_thumbnail  (D) email_blast or another strategy not listed in A–C.',
  'solution_code': "gc = ds.get('group_counts') or {}\n"
                   'if not gc:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    mv = max(gc.values())\n'
                   '    tops = [k for k, v in gc.items() if v == mv]\n'
                   '    if len(tops) > 1:\n'
                   "        answer = 'D'\n"
                   '    else:\n'
                   '        top = tops[0]\n'
                   "        if top == 'organic_push':\n"
                   "            answer = 'A'\n"
                   "        elif top == 'influencer_collab':\n"
                   "            answer = 'B'\n"
                   "        elif top == 'provocative_thumbnail':\n"
                   "            answer = 'C'\n"
                   '        else:\n'
                   "            answer = 'D'",
  'solution_note': 'Unique argmax of group_counts → A/B/C for three named strategies; ties or other top strategy → D.'},
 {'id': 'parallel07_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Sort records with non-null ad_yield by the tooltip-visible pair (campaign_id, displayed Stage label) '
              'and use the first 8 records. What is their mean ad_yield? Answer rounded to 2 decimal places.',
  'solution_code': "rows = sorted((r for r in ds.get('_records', []) if r.get('ad_yield') is not None and "
                   "r.get('campaign_id') and r.get('stage_label')), key=lambda r: (str(r.get('campaign_id')), "
                   "str(r.get('stage_label'))))[:8]\n"
                   "vals = [float(r['ad_yield']) for r in rows]\n"
                   'answer = round(sum(vals) / len(vals), 2) if vals else 0.0',
  'solution_note': 'The eight-record window is defined by campaign_id and displayed Stage label, both visible in the '
                   'tooltip, rather than payload order.'},
 {'id': 'parallel07_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the minimum 'complaint_ratio' observed among all 'organic_push' records? Answer as a decimal "
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "gf = ds['raw_field_roles']['group_by_field']\n"
                   "organic = [r for r in ds.get('_records', []) if str(r.get(gf)) == 'organic_push']\n"
                   'if organic:\n'
                   "    min_val = min(float(r['complaint_ratio']) for r in organic)\n"
                   'else:\n'
                   '    min_val = 0.0\n'
                   'answer = round(min_val, 4)',
  'solution_note': "Filter all records by 'organic_push' strategy and find the minimum complaint_ratio value."},
 {'id': 'parallel07_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'In the default chart view, what is the largest complaint_ratio value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaint_ratio'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaint_ratio values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel07_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "After brushing to select only campaigns with 'ad_yield' above 3.5, how many of those belong to the "
              "'provocative_thumbnail' strategy? Answer as an integer.",
  'solution_code': "high_ad_yield_records = [r for r in ds.get('_records', []) if r.get('ad_yield', 0) > 3.5]\n"
                   "provocative_count = sum(1 for r in high_ad_yield_records if r.get('promotion_strategy') == "
                   "'provocative_thumbnail')\n"
                   'answer = provocative_count',
  'solution_note': "Filter records with ad_yield > 3.5 and count those using the 'provocative_thumbnail' strategy."},
 {'id': 'parallel07_q08',
 'level': 'L2',
 'question_type': 'outlier_identification',
 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel07_q09',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Using the first four organic_push and first four provocative_thumbnail campaigns in sorted campaign_id '
              'order during before_incident, what is the mean repeat_view_rate difference (organic minus provocative)? '
              '(8 points total.)',
  'solution_code': 'def f(g):\n'
                   ' v=[]\n'
                   " for r in sorted(ds.get('_records',[]),key=lambda x:str(x.get('campaign_id',''))):\n"
                   "  if str(r.get('promotion_strategy'))==g and r.get('stage_code')=='before_incident':\n"
                   "   v.append(float(r.get('repeat_view_rate') or 0))\n"
                   '   if len(v)==4: break\n'
                   ' return v\n'
                   "a,b=f('organic_push'),f('provocative_thumbnail')\n"
                   'answer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)',
  'solution_note': 'Four fixed sorted campaigns per strategy.'},
 {'id': 'parallel07_q10',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel07_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': "When inspecting campaigns with high 'ad_yield' (above 3.0), which strategy consistently shows elevated "
              "'complaint_ratio' and 'moderation_flags'? (A) organic_push  (B) influencer_collab  (C) "
              'provocative_thumbnail  (D) cross_platform_boost. Answer with the option letter only.',
  'solution_code': "options = ['organic_push', 'influencer_collab', 'provocative_thumbnail', 'cross_platform_boost']\n"
                   "rows = [r for r in ds.get('_records', []) if float(r.get('ad_yield') or 0) > 3.0]\n"
                   'means = {}\n'
                   'for strategy in options:\n'
                   "    subset = [r for r in rows if str(r.get('promotion_strategy')) == strategy]\n"
                   '    if subset:\n'
                   "        means[strategy] = (sum(float(r.get('complaint_ratio') or 0) for r in subset) / "
                   "len(subset), sum(float(r.get('moderation_flags') or 0) for r in subset) / len(subset))\n"
                   'if not means:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    comp_values = [value[0] for value in means.values()]\n'
                   '    flag_values = [value[1] for value in means.values()]\n'
                   '    def score(strategy):\n'
                   '        comp, flags = means[strategy]\n'
                   '        comp_score = (comp - min(comp_values)) / (max(comp_values) - min(comp_values)) if '
                   'max(comp_values) > min(comp_values) else 0.0\n'
                   '        flag_score = (flags - min(flag_values)) / (max(flag_values) - min(flag_values)) if '
                   'max(flag_values) > min(flag_values) else 0.0\n'
                   '        return comp_score + flag_score\n'
                   '    leader = max(means, key=score)\n'
                   "    answer = {'organic_push': 'A', 'influencer_collab': 'B', 'provocative_thumbnail': 'C', "
                   "'cross_platform_boost': 'D'}[leader]",
  'solution_note': "Among high ad_yield campaigns, 'provocative_thumbnail' shows the highest combined complaint_ratio "
                   'and moderation_flags.'},
 {'id': 'parallel07_q12',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "After filtering to show only the 'during_incident' stage, which promotion strategy has the highest mean "
              "'complaint_ratio'? (A) email_blast  (B) provocative_thumbnail  (C) influencer_collab  (D) "
              'homepage_feature. Answer with the option letter only.',
  'solution_code': "during_records = [r for r in ds.get('_records', []) if r.get('stage_code') == 'during_incident']\n"
                   'strat_means = {}\n'
                   'for r in during_records:\n'
                   "    strat = r['promotion_strategy']\n"
                   '    if strat not in strat_means:\n'
                   '        strat_means[strat] = []\n'
                   "    strat_means[strat].append(r['complaint_ratio'])\n"
                   '\n'
                   'strat_avg = {s: sum(v)/len(v) for s, v in strat_means.items()}\n'
                   'top_strat = max(strat_avg, key=strat_avg.get)\n'
                   '\n'
                   "if top_strat == 'provocative_thumbnail':\n"
                   "    answer = 'B'\n"
                   "elif top_strat == 'email_blast':\n"
                   "    answer = 'A'\n"
                   "elif top_strat == 'influencer_collab':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "During the incident stage, 'provocative_thumbnail' exhibits the highest average complaint_ratio "
                   'due to the reputational incident effect.'},
 {'id': 'parallel07_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest complaint_ratio value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaint_ratio'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaint_ratio values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel07_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Does the strategy with the highest mean 'ad_yield' also have the lowest mean 'complaint_ratio'? (A) "
              'Yes  (B) No  (C) They are the same strategy  (D) Data is insufficient. Answer with the option letter '
              'only.',
  'solution_code': "ad_means = ds['multi_y_stats']['ad_yield']['group_mean']\n"
                   "complaint_means = ds['multi_y_stats']['complaint_ratio']['group_mean']\n"
                   '\n'
                   'best_ad = max(ad_means, key=ad_means.get)\n'
                   'best_complaint = min(complaint_means, key=complaint_means.get)  # lower is better\n'
                   '\n'
                   'if best_ad == best_complaint:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Trap: 'provocative_thumbnail' has highest ad_yield but worst (highest) complaint_ratio, while "
                   "'organic_push' has lowest complaint_ratio."},
 {'id': 'parallel07_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': "In the unfiltered view, trust-safety risks appear evenly distributed. After brushing high 'ad_yield' "
              "campaigns, where is the risk concentrated? (A) Across all genres  (B) In 'organic_push' strategy  (C) "
              "In 'provocative_thumbnail' strategy  (D) Only in 'gaming' genre. Answer with the option letter only.",
  'solution_code': "high_ad = [r for r in ds.get('_records', []) if r.get('ad_yield', 0) > 3.5]\n"
                   'if not high_ad:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   '    # Count by strategy\n'
                   '    strat_count = {}\n'
                   '    for r in high_ad:\n'
                   "        s = r['promotion_strategy']\n"
                   '        strat_count[s] = strat_count.get(s, 0) + 1\n'
                   '    dominant = max(strat_count, key=strat_count.get)\n'
                   "    if dominant == 'provocative_thumbnail':\n"
                   "        answer = 'C'\n"
                   '    else:\n'
                   "        answer = 'A'",
  'solution_note': "Trap: The dense overlap masks that high ad_yield risk is concentrated in 'provocative_thumbnail', "
                   'not spread across genres or strategies.'},
 {'id': 'parallel07_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on commercial metrics alone (ad_yield and subscription_lift), which strategy appears optimal? (A) '
              'organic_push  (B) influencer_collab  (C) provocative_thumbnail  (D) cross_platform_boost. Answer with '
              'the option letter only.',
  'solution_code': "options = ['organic_push', 'influencer_collab', 'provocative_thumbnail', 'cross_platform_boost']\n"
                   "ad = (ds.get('multi_y_stats') or {}).get('ad_yield', {}).get('group_mean', {})\n"
                   "subscription = (ds.get('multi_y_stats') or {}).get('subscription_lift', {}).get('group_mean', {})\n"
                   'def scale(values, strategy):\n'
                   '    available = [float(values[item]) for item in options if item in values]\n'
                   '    return (float(values[strategy]) - min(available)) / (max(available) - min(available)) if '
                   'available and max(available) > min(available) else 0.0\n'
                   'scores = {strategy: scale(ad, strategy) + scale(subscription, strategy) for strategy in options if '
                   'strategy in ad and strategy in subscription}\n'
                   "leader = max(scores, key=scores.get) if scores else ''\n"
                   "answer = {'organic_push': 'A', 'influencer_collab': 'B', 'provocative_thumbnail': 'C', "
                   "'cross_platform_boost': 'D'}.get(leader, 'D')",
  'solution_note': "Trap: 'provocative_thumbnail' appears best on commercial metrics but carries hidden trust-safety "
                   'risks revealed only after interaction.'},
 {'id': 'parallel07_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest complaint_ratio value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'complaint_ratio'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed complaint_ratio values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel07_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "Among records with 'ad_yield' in the top 10% globally (above 3.3), what fraction have 'complaint_ratio' "
              'above 2.5? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "high_ad = [r for r in ds.get('_records', []) if float(r.get('ad_yield') or 0) > 3.3]\n"
                   "answer = round(sum(1 for r in high_ad if float(r.get('complaint_ratio') or 0) > 2.5) / "
                   'len(high_ad), 4) if high_ad else 0.0',
  'solution_note': 'Trap: The top ad_yield campaigns include a significant fraction with high complaint_ratio, '
                   'contradicting the safe appearance in the default view.'},
 {'id': 'parallel07_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Using the visible ad_yield and complaint_ratio dimensions, is organic_push both above the overall '
              'ad_yield average and below the overall complaint_ratio average? (A) Yes (B) No (C) Only below the '
              'complaint_ratio average (D) Only above the ad_yield average. Answer with the option letter only.',
  'solution_code': 'from statistics import mean\n'
                   "records = ds.get('_records', [])\n"
                   "organic = [r for r in records if str(r.get('promotion_strategy') or '') == 'organic_push']\n"
                   "ad_values = [float(r.get('ad_yield') or 0) for r in records if r.get('ad_yield') is not None]\n"
                   "complaint_values = [float(r.get('complaint_ratio') or 0) for r in records if "
                   "r.get('complaint_ratio') is not None]\n"
                   "organic_ad = [float(r.get('ad_yield') or 0) for r in organic if r.get('ad_yield') is not None]\n"
                   "organic_complaint = [float(r.get('complaint_ratio') or 0) for r in organic if "
                   "r.get('complaint_ratio') is not None]\n"
                   'if not organic_ad or not organic_complaint or not ad_values or not complaint_values:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   '    above_ad = mean(organic_ad) > mean(ad_values)\n'
                   '    below_complaint = mean(organic_complaint) < mean(complaint_values)\n'
                   "    answer = 'A' if above_ad and below_complaint else ('C' if below_complaint else ('D' if "
                   "above_ad else 'B'))",
  'solution_note': 'The strategy and both displayed dimensions are named directly; no hidden safe-strategy narrative '
                   'is used.'},
 {'id': 'parallel07_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "Which strategy dominates the top quartile of 'ad_yield' but simultaneously occupies the bottom quartile "
              "of safety (highest 'complaint_ratio')? (A) organic_push  (B) influencer_collab  (C) "
              'provocative_thumbnail  (D) email_blast. Answer with the option letter only.',
  'solution_code': "ad_ranks = ds['multi_y_stats']['ad_yield']['group_rank_asc']  # worst to best\n"
                   "complaint_ranks = ds['multi_y_stats']['complaint_ratio']['group_rank_asc']  # best (lowest) to "
                   'worst (highest)\n'
                   '\n'
                   '# Top quartile in ad_yield: best performers, so last in asc list\n'
                   '# Bottom quartile in safety (complaint_ratio): worst performers, so last in complaint_ranks\n'
                   '\n'
                   '# For ad_yield, top strategy is last in ad_ranks\n'
                   '# For complaint_ratio, worst strategy is last in complaint_ranks\n'
                   '\n'
                   'best_ad = ad_ranks[-1]\n'
                   'worst_complaint = complaint_ranks[-1]\n'
                   '\n'
                   "if best_ad == worst_complaint == 'provocative_thumbnail':\n"
                   "    answer = 'C'\n"
                   "elif best_ad == worst_complaint == 'organic_push':\n"
                   "    answer = 'A'\n"
                   "elif best_ad == worst_complaint == 'influencer_collab':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "Trap: 'provocative_thumbnail' leads in ad_yield but is worst in complaint_ratio, embodying the "
                   'commercial-risk tradeoff hidden in the default view.'}]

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
    multi_dims = sorted(set(dim_fields) | set(PARALLEL07_MULTI_Y_DIMS))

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
    ap = argparse.ArgumentParser(description="parallel07: data JSON -> HTML + QA (template inject)")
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
