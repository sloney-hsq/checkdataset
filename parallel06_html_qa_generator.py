#!/usr/bin/env python3
"""
parallel06\uff1adata JSON -> parallel06_template.html \u5185\u8054\u811a\u672c\u6ce8\u5165 -> outputs/dataset\uff08HTML + QA JSON\uff0c\u542b _show \u53d8\u4f53\uff09\u3002
QA_POOL \u5d4c\u5165\u6a21\u5f0f\uff1a20 \u9053\u9898\u5e93\uff0c\u6bcf\u4efd HTML \u968f\u673a\u62bd 10 \u9053\uff0cexec(solution_code) \u52a8\u6001\u7b97\u7b54\u6848\u3002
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
TEMPLATE_NAME = "parallel06_template.html"
PACKAGE_NAME = "zzz_parallel_06_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel06"
QA_SAMPLE_SIZE = 4

# QA \u5f15\u7528\u7684\u6570\u503c\u8f74\uff1a\u4e0e dimension_fields \u6c42\u5e76\u96c6\u5199\u5165 multi_y_stats\uff0c\u907f\u514d\u7f3a\u5217\u65f6 group_mean \u4e3a\u7a7a
PARALLEL06_MULTI_Y_DIMS: Tuple[str, ...] = (
    "collateral_quality",
    "delinquency_90d",
)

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
QA_POOL: List[Dict[str, Any]] = [
    {
        'id': 'parallel06_q01',
        'level': 'L0',
        'question_type': 'chart_type_identification',
        'question': 'What type of chart is displayed? (A) Bar chart (B) Scatter plot (C) Parallel coordinates (D) Line chart. Answer with the option letter only.',
        'solution_code': "chart_type = pkg.get('chart_type', ds.get('chart_type', 'parallel'))\nif chart_type == 'parallel':\n    answer = 'C'\nelse:\n    answer = 'A'",
        'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification.",
    },
    {
        'id': 'parallel06_q02',
        'level': 'L0',
        'question_type': 'encoding_channel_lookup',
        'question': 'Which field is used to group or color the lines in the chart? (A) region_cluster (B) stage_code (C) underwriting_regime (D) branch_period_id. Answer with the option letter only.',
        'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\nif group_field == 'underwriting_regime':\n    answer = 'C'\nelif group_field == 'region_cluster':\n    answer = 'A'\nelif group_field == 'stage_code':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The raw_field_roles specifies 'underwriting_regime' as the group_by_field, which determines line grouping/coloring.",
    },
    {
        'id': 'parallel06_q03',
        'level': 'L1',
        'question_type': 'proportion_calculation',
        'question': 'On the approval_rate dimension, which underwriting regime reaches the highest maximum approval_rate among its records? (A) balanced_standard (B) conservative_tight (C) loosened_screening (D) resilient_partner.',
        'solution_code': "gm = ds.get('group_max_y') or {}\norder = [('balanced_standard', 'A'), ('conservative_tight', 'B'), ('loosened_screening', 'C'), ('resilient_partner', 'D')]\nsub = {k: gm[k] for k, _ in order if k in gm}\nif not sub:\n    answer = 'D'\nelse:\n    mx = max(sub.values())\n    best = sorted([k for k, v in sub.items() if v == mx])[0]\n    answer = next(ch for k, ch in order if k == best)",
        'solution_note': 'Argmax of per-regime maximum approval_rate (group_max_y); MCQ order fixed A\u2013D.',
    },
    {
        'id': 'parallel06_q04',
        'level': 'L1',
        'question_type': 'value_retrieval',
        'question': 'What is the largest booked_volume value shown in a data-point tooltip? Answer as an integer.',
        'solution_code': "values = [float(r.get('booked_volume') or 0) for r in ds.get('_records', []) if r.get('booked_volume') is not None]\nanswer = int(round(max(values))) if values else 0",
        'solution_note': 'Extremum over the tooltip-visible booked_volume axis; no dataset order.',
    },
    {
        'id': 'parallel06_q05',
        'level': 'L1',
        'question_type': 'extremum_identification',
        'question': "What is the maximum 'approval_rate' observed in the 'conservative_tight' regime? Answer as a decimal rounded to 2 places.",
        'solution_code': "max_ar = ds['group_max_y']['conservative_tight']\nanswer = round(max_ar, 2)",
        'solution_note': "Use the precomputed group-wise maximum for 'conservative_tight' on approval_rate.",
    },
    {
        'id': 'parallel06_q06',
        'level': 'L1',
        'question_type': 'count_or_existence',
        'question': "For branch_period_id RP_00001 at the tooltip-visible Stage 'During Rate Shock', what restructuring_rate is shown? Answer rounded to 2 decimal places.",
        'solution_code': "hit = next((r for r in ds.get('_records', []) if str(r.get('branch_period_id') or '') == 'RP_00001' and str(r.get('stage_code') or '') == 'in_rate_shock'), None)\nanswer = round(float(hit.get('restructuring_rate') or 0), 2) if hit else 0.0",
        'solution_note': 'The branch ID, stage, and restructuring_rate are all visible in one parallel-coordinate tooltip; instability_flag is not used.',
    },
    {
        'id': 'parallel06_q07',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
        'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.',
    },
    {
        'id': 'parallel06_q08',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
        'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.',
    },
    {
        'id': 'parallel06_q09',
        'level': 'L2',
        'question_type': 'outlier_identification',
        'question': "How many 'balanced_standard' records have 'restructuring_rate' above 12.0? Answer as an integer.",
        'solution_code': "records = ds.get('_records', [])\ncount = sum(1 for r in records if r['underwriting_regime'] == 'balanced_standard' and r['restructuring_rate'] > 12.0)\nanswer = count",
        'solution_note': 'Count balanced_standard records exceeding the restructuring_rate threshold of 12.0.',
    },
    {
        'id': 'parallel06_q10',
        'level': 'L2',
        'question_type': 'trend_direction',
        'question': 'For resilient_partner branches RP_00001-RP_00004, what is the average delinquency_90d change from before_rate_shock to in_rate_shock? (4 pairs, 8 points total.)',
        'solution_code': "v=[]\nfor i in range(1,5):\n b=[r for r in ds.get('_records',[]) if str(r.get('branch_period_id'))==f'RP_{i:05d}' and r.get('stage_code')=='before_rate_shock'][0]\n e=[r for r in ds.get('_records',[]) if str(r.get('branch_period_id'))==f'RP_{i:05d}' and r.get('stage_code')=='in_rate_shock'][0]\n v.append(float(e['delinquency_90d'])-float(b['delinquency_90d']))\nanswer=round(sum(v)/len(v),2) if v else 0.0",
        'solution_note': 'Four fixed branch pairs, eight raw values.',
    },
    {
        'id': 'parallel06_q11',
        'level': 'L2',
        'question_type': 'pattern_synthesis',
        'question': "After brushing to select only records with 'approval_rate' > 85 and 'booked_volume' > 6,000,000, which regime dominates this subset? (A) conservative_tight (B) balanced_standard (C) resilient_partner (D) loosened_screening. Answer with the option letter only.",
        'solution_code': "records = ds.get('_records', [])\nfiltered = [r for r in records if r['approval_rate'] > 85 and r['booked_volume'] > 6000000]\nif not filtered:\n    answer = 'D'  # fallback\nelse:\n    regime_counts = {}\n    for r in filtered:\n        reg = r['underwriting_regime']\n        regime_counts[reg] = regime_counts.get(reg, 0) + 1\n    dominant = max(regime_counts, key=regime_counts.get)\n    if dominant == 'loosened_screening':\n        answer = 'D'\n    elif dominant == 'resilient_partner':\n        answer = 'C'\n    elif dominant == 'balanced_standard':\n        answer = 'B'\n    else:\n        answer = 'A'",
        'solution_note': 'Filter high-growth records and find the most frequent regime; loosened_screening dominates by design.',
    },
    {
        'id': 'parallel06_q12',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': "When comparing regimes on 'collateral_quality', which statement is true after filtering to high 'approval_rate' (>80)? (A) conservative_tight has the highest mean (B) resilient_partner has the highest mean (C) loosened_screening has the highest mean (D) balanced_standard has the highest mean. Answer with the option letter only.",
        'solution_code': "records = ds.get('_records', [])\nhigh_ar = [r for r in records if r['approval_rate'] > 80]\nregimes = ['resilient_partner', 'loosened_screening', 'balanced_standard', 'conservative_tight']\nmeans = {}\nfor reg in regimes:\n    vals = [r['collateral_quality'] for r in high_ar if r['underwriting_regime'] == reg]\n    if vals:\n        means[reg] = sum(vals) / len(vals)\n    else:\n        means[reg] = -1\nbest_regime = max(means, key=means.get)\nif best_regime == 'resilient_partner':\n    answer = 'B'\nelif best_regime == 'loosened_screening':\n    answer = 'C'\nelif best_regime == 'balanced_standard':\n    answer = 'D'\nelse:\n    answer = 'A'",
        'solution_note': 'Among high-approval records, resilient_partner maintains superior collateral_quality despite lower volume.',
    },
    {
        'id': 'parallel06_q13',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "The aggregate view suggests that higher 'approval_rate' correlates with better overall portfolio health. Is this claim valid when examining risk dimensions like 'collateral_quality'? (A) Yes (B) No (C) Cannot be determined (D) Only for some regimes. Answer with the option letter only.",
        'solution_code': "rows=ds.get('_records',[]); x=[float(r.get('approval_rate') or 0) for r in rows]; y=[float(r.get('collateral_quality') or 0) for r in rows]; mx=sum(x)/len(x) if x else 0; my=sum(y)/len(y) if y else 0; n=sum((a-mx)*(b-my) for a,b in zip(x,y)); d=(sum((a-mx)**2 for a in x)*sum((b-my)**2 for b in y))**.5\nanswer='A' if d and n/d>0 else 'B'",
        'solution_note': 'Trap: Aggregate view shows loosened_screening leading on approval_rate but collapsing on collateral_quality; the correlation reverses when risk axes are considered.',
    },
    {
        'id': 'parallel06_q14',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': 'Comparing the visible collateral_quality values for loosened_screening and resilient_partner, does loosened_screening lead on collateral_quality? (A) Yes (B) No (C) Only before rate shock (D) They tie. Answer with the option letter only.',
        'solution_code': "from statistics import mean\nls = [float(r.get('collateral_quality') or 0) for r in ds.get('_records', []) if str(r.get('underwriting_regime') or '') == 'loosened_screening' and r.get('collateral_quality') is not None]\nrp = [float(r.get('collateral_quality') or 0) for r in ds.get('_records', []) if str(r.get('underwriting_regime') or '') == 'resilient_partner' and r.get('collateral_quality') is not None]\nif not ls or not rp:\n    answer = 'B'\nelse:\n    ls_mean, rp_mean = mean(ls), mean(rp)\n    answer = 'A' if ls_mean > rp_mean else ('D' if ls_mean == rp_mean else 'B')",
        'solution_note': 'Both named regimes and collateral_quality are visible in the current parallel-coordinate chart and tooltip; no narrative leader is used.',
    },
    {
        'id': 'parallel06_q15',
        'level': 'L3',
        'question_type': 'masking_effect_discovery',
        'question': "Brushing high 'approval_rate' and 'booked_volume' reveals a hidden split. Which regime exhibits strong performance on both growth and risk dimensions in this subset? (A) loosened_screening (B) conservative_tight (C) resilient_partner (D) balanced_standard. Answer with the option letter only.",
        'solution_code': "rows=[r for r in ds.get('_records',[]) if float(r.get('approval_rate') or 0)>80 and float(r.get('booked_volume') or 0)>5000000]; opts={'A':'loosened_screening','B':'conservative_tight','C':'resilient_partner','D':'balanced_standard'}\ndef score(s):\n g=[r for r in rows if r.get('underwriting_regime')==s]; return sum(float(r.get('collateral_quality') or 0)-10*float(r.get('restructuring_rate') or 0) for r in g)/len(g) if g else float('-inf')\nanswer=max(opts,key=lambda x:score(opts[x]))",
        'solution_note': 'Trap: The dense bundle masks that only resilient_partner maintains high collateral_quality and low restructuring_rate in the high-growth subset.',
    },
    {
        'id': 'parallel06_q16',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': "Based on the initial unfiltered view, one might conclude that high-volume portfolios are uniformly robust. What interaction is necessary to disprove this? (A) Zoom into the 'average_margin' axis (B) Brush high 'approval_rate' and 'booked_volume' (C) Toggle the 'region_cluster' legend (D) Hover on the median line. Answer with the option letter only.",
        'solution_code': "rows=[r for r in ds.get('_records',[]) if float(r.get('approval_rate') or 0)>80 and float(r.get('booked_volume') or 0)>5000000]\nanswer='B' if len({r.get('underwriting_regime') for r in rows})>1 else 'A'",
        'solution_note': "Trap: Only brushing the top performers exposes the cross-axis tradeoff and regime split; other interactions won't reveal the masking effect.",
    },
    {
        'id': 'parallel06_q17',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': "Among records with 'approval_rate' > 80, what fraction belong to regimes that maintain 'collateral_quality' above 85? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "records = ds.get('_records', [])\nhigh_ar = [r for r in records if r['approval_rate'] > 80]\ntotal_high = len(high_ar)\ngood_cq = sum(1 for r in high_ar if r['collateral_quality'] > 85)\nanswer = round(good_cq / total_high, 4) if total_high > 0 else 0.0",
        'solution_note': 'Trap: Most high-approval records are loosened_screening with poor collateral; only resilient_partner meets the quality threshold, making the fraction small.',
    },
    {
        'id': 'parallel06_q18',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'During in_rate_shock, what is the mean restructuring_rate for LS_00001-LS_00004 minus RP_00001-RP_00004? (8 points total.)',
        'solution_code': "a=[float(r['restructuring_rate']) for r in ds.get('_records',[]) if str(r.get('branch_period_id')) in {f'LS_{i:05d}' for i in range(1,5)} and r.get('stage_code')=='in_rate_shock']\nb=[float(r['restructuring_rate']) for r in ds.get('_records',[]) if str(r.get('branch_period_id')) in {f'RP_{i:05d}' for i in range(1,5)} and r.get('stage_code')=='in_rate_shock']\nanswer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),2)",
        'solution_note': 'Four fixed in-shock values per regime.',
    },
    {
        'id': 'parallel06_q19',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "The title mentions 'Hidden Loss Trajectories.' Does the 'resilient_partner' regime exhibit such trajectories? (A) Yes (B) No (C) Only in certain regions (D) It depends on the stage. Answer with the option letter only.",
        'solution_code': "rows=ds.get('_records',[]); a=[r for r in rows if r.get('underwriting_regime')=='resilient_partner']; b=[r for r in rows if r.get('underwriting_regime')!='resilient_partner']\ndef avg(g,k): return sum(float(r.get(k) or 0) for r in g)/len(g) if g else 0\nanswer='B' if avg(a,'restructuring_rate')<avg(b,'restructuring_rate') and avg(a,'collateral_quality')>avg(b,'collateral_quality') else 'A'",
        'solution_note': "Trap: 'Hidden Loss Trajectories' refer to loosened_screening's fragility; resilient_partner shows stable, low-risk paths throughout all stages.",
    },
    {
        'id': 'parallel06_q20',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': "Overall, 'loosened_screening' has the highest mean 'approval_rate'. Is it also the best performer on 'delinquency_90d'? (A) Yes (B) No (C) Only before rate shock (D) It is average. Answer with the option letter only.",
        'solution_code': "ls_mean_delinq = ds['multi_y_stats']['delinquency_90d']['group_mean']['loosened_screening']\nbest_regime = ds['multi_y_stats']['delinquency_90d']['group_rank_asc'][0]  # lowest delinquency\nif best_regime == 'loosened_screening':\n    answer = 'A'\nelse:\n    answer = 'B'",
        'solution_note': 'Trap: loosened_screening leads on approval_rate but has the worst (highest) delinquency_90d, ranking last among regimes.',
    },
]


# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

DEFAULT_SERIES_NAMES = ["balanced_standard", "conservative_tight", "loosened_screening", "resilient_partner"]

# show-config-standardize\uff1a\u4e0e template \u4e2d data-stage \u53ef\u9009\u503c\u4e00\u81f4
CONTROL_OPTIONS: Dict[str, List[str]] = {
    "stage": ["all", "before_rate_shock", "in_rate_shock", "after_rate_shock"],
}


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


def series_names_from_records(records: List[Dict[str, Any]], group_field: str) -> List[str]:
    """Legend \u7cfb\u5217\u540d\u4e0e\u6570\u636e\u4e00\u81f4\uff08show-config-standardize\uff1alegend_selected key \u6570 = \u5b9e\u9645\u7cfb\u5217\u6570\uff09\u3002"""
    s: set[str] = set()
    for r in records:
        g = r.get(group_field)
        if g is not None and str(g).strip():
            s.add(str(g))
    return sorted(s)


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
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, series_names: List[str]) -> Dict[str, Any]:
    """_show \u53d8\u4f53 show_config\uff08show-config-standardize\uff09\uff1alegend 1~4 \u9690\u85cf\uff1b\u65e0 data_zoom\uff1bactive_controls \u968f\u673a\u70b9\u4eae\u3002"""
    names = series_names if series_names else list(DEFAULT_SERIES_NAMES)
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    cfg["legend_selected"] = _random_legend_hide(names, rng)
    cfg["visible_series"] = sorted(s for s, v in cfg["legend_selected"].items() if v)
    cfg["hidden_series"] = sorted(s for s, v in cfg["legend_selected"].items() if not v)
    cfg["active_controls"] = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
    return cfg


# ---------------------------------------------------------------------------
# QA_POOL \u8fd0\u884c\u65f6\u652f\u6491
# ---------------------------------------------------------------------------


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """\u6784\u5efa QA_POOL solution_code \u6240\u9700\u7684 ds \u6267\u884c\u4e0a\u4e0b\u6587\u3002"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or fr.get("series") or "")
    dim_fields: List[str] = fr.get("dimension_fields") or []
    multi_dims = sorted(set(dim_fields) | set(PARALLEL06_MULTI_Y_DIMS))

    group_counts: Dict[str, int] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if g:
            group_counts[g] = group_counts.get(g, 0) + 1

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
        multi_y_stats[dim] = {
            "group_mean": gm,
            "group_rank_asc": rank_asc,
            "std": _std(av) if av else 0.0,
            "min": min(av) if av else 0.0,
            "mean": sum(av) / len(av) if av else 0.0,
        }

    group_max_y: Dict[str, float] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        ar = r.get("approval_rate")
        if g and ar is not None:
            fv = float(ar)
            group_max_y[g] = max(group_max_y.get(g, float("-inf")), fv)

    flag_counts = {
        "instability_flag": sum(1 for r in records if r.get("instability_flag") is True),
    }

    return {
        "_records": records,
        "field_mapping": {
            "x_field": group_field,
            "y_field": dim_fields[0] if dim_fields else "",
        },
        "y_global": {},
        "group_counts": group_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "multi_y_stats": multi_y_stats,
        "metric_directions": data.get("metric_directions") or {},
        "group_max_y": group_max_y,
        "flag_counts": flag_counts,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """\u6267\u884c solution_code\uff0cds/pkg \u4f5c\u4e3a\u4e0a\u4e0b\u6587\uff0c\u8fd4\u56de answer \u53d8\u91cf\u503c\u3002"""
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
    """\u4ece QA_POOL \u968f\u673a\u62bd n_sample \u9053\u9898\uff0cexec solution_code \u5f97\u5230\u7b54\u6848\u3002"""
    ds = build_ds_context(data, records)
    rng = random.Random(_deterministic_seed(stem))
    _pool_rank = {e["id"]: i for i, e in enumerate(QA_POOL)}
    sampled = sorted(
        rng.sample(QA_POOL, min(n_sample, len(QA_POOL))),
        key=lambda q: _pool_rank[q["id"]],
    )

    sm = data.get("story_metadata") or {}
    _vlr = str(sm.get("visible_leader_regime") or "")
    _hsl = str(sm.get("hidden_safe_leader") or "")

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        raw_q = q["question"]
        rendered_q = raw_q.replace("{visible_leader_regime}", _vlr).replace("{hidden_safe_leader}", _hsl)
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

    n = len(records)
    gf = str((data.get("field_roles") or {}).get("group_by_field") or "underwriting_regime")
    regimes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    dims = (data.get("field_roles") or {}).get("dimension_fields") or []
    dim_txt = ", ".join(str(d) for d in dims) if dims else "parallel axes"
    desc = (
        f"Parallel coordinates: {n} branch-period rows across stages; dimensions: {dim_txt}. "
        f"Lines colored by {gf} ({', '.join(regimes)}); stage_code separates before / during / after rate shock."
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

    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or "underwriting_regime")
    series_for_legend = series_names_from_records(records, group_field)

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, series_for_legend)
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
    ap = argparse.ArgumentParser(description="parallel06: data JSON -> HTML + QA (template inject)")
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
