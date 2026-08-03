#!/usr/bin/env python3
"""
parallel_01：data JSON -> parallel01_template.html 内联脚本注入 -> outputs/dataset（HTML + QA JSON，含 _show 变体）。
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
TEMPLATE_NAME = "parallel01_template.html"
PACKAGE_NAME = "zzz_parallel_01_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel_01"
QA_SAMPLE_SIZE = 4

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
QA_POOL: List[Dict[str, Any]] = [{'id': 'parallel_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Scatter plot  (C) Parallel coordinates  (D) Line '
              'chart. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'parallel')\n"
                   "if chart_type == 'parallel':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification."},
 {'id': 'parallel_01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to group or color the lines in the parallel coordinates chart? (A) supplier_id  '
              '(B) stage_code  (C) contract_model  (D) risk_exposure_band. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\n"
                   "if group_field == 'contract_model':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'supplier_id':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_code':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The raw_field_roles specifies 'contract_model' as the group_by_field, which determines line "
                   'coloring.'},
 {'id': 'parallel_01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'How many visible resilience_partner records have cold_chain_integrity below 65? Answer as an integer.',
  'solution_code': "answer = sum(1 for r in ds.get('_records', []) if str(r.get('contract_model') or '') == "
                   "'resilience_partner' and r.get('cold_chain_integrity') is not None and "
                   "float(r.get('cold_chain_integrity')) < 65)",
  'solution_note': 'Count over the tooltip-visible contract-model label and axis value; no file order.'},
 {'id': 'parallel_01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum spoilage_rate observed across all records? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "max_value = ds['multi_y_stats']['spoilage_rate']['max']\nanswer = round(max_value, 4)",
  'solution_note': 'Uses the global maximum spoilage_rate from the derived statistics.'},
 {'id': 'parallel_01_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Do at least two visible records share the same contract model? (A) Yes (B) No. Answer with the option '
              'letter only.',
  'solution_code': 'from collections import Counter\n'
                   "counts = Counter(str(r.get('contract_model') or '') for r in ds.get('_records', []) if "
                   "r.get('contract_model') is not None)\n"
                   "answer = 'A' if any(n >= 2 for n in counts.values()) else 'B'",
  'solution_note': 'Uses only the visible Contract model tooltip label; no file order.'},
 {'id': 'parallel_01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
  'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel_01_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Let G1 and G2 be the first two distinct group labels when sorted alphabetically. What is the mean '
              'unit cost of up to four earliest non-null rows for G1 minus that for G2 (zero if either side is '
              'empty)?',
  'solution_code': "gf = str((ds.get('raw_field_roles') or {}).get('group_by_field') or (ds.get('raw_field_roles') "
                   "or {}).get('series') or 'contract_model')\n"
                   "labels = sorted({str(r.get(gf) or '') for r in ds.get('_records', []) if r.get(gf)})\n"
                   'if len(labels) < 2:\n'
                   '    answer = round(0.0, 4)\n'
                   'else:\n'
                   '    g1, g2 = labels[0], labels[1]\n'
                   '\n'
                   '    def _first_n_unit_costs(model, n):\n'
                   '        vs = []\n'
                   "        for r in ds.get('_records', []):\n"
                   "            if str(r.get(gf) or '') != model:\n"
                   '                continue\n'
                   "            v = r.get('unit_cost')\n"
                   '            if v is None:\n'
                   '                continue\n'
                   '            vs.append(float(v))\n'
                   '            if len(vs) >= n:\n'
                   '                break\n'
                   '        return vs\n'
                   '    a_vs = _first_n_unit_costs(g1, 4)\n'
                   '    b_vs = _first_n_unit_costs(g2, 4)\n'
                   '    a_mean = sum(a_vs) / len(a_vs) if a_vs else 0.0\n'
                   '    b_mean = sum(b_vs) / len(b_vs) if b_vs else 0.0\n'
                   '    answer = round(a_mean - b_mean, 4) if a_vs and b_vs else round(0.0, 4)',
  'solution_note': 'Alphabetically first two group labels; difference of means on up to four earliest non-null unit '
                   'costs per label.'},
 {'id': 'parallel_01_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the mean spoilage_rate for resilience_partner suppliers RP_001 through RP_008 during '
              'before_event_1 (8 points)?',
  'solution_code': "vals=[float(r.get('spoilage_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('supplier_id','')) in {f'RP_{i:03d}' for i in range(1,9)} and str(r.get('stage_code')) "
                   "== 'before_event_1']\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed resilience_partner supplier-stage values.'},
 {'id': 'parallel_01_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Is the Pearson correlation coefficient between on_time_rate and fill_rate across all records? '
              'positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the option '
              'letter only.',
  'solution_code': "r_value = ds['aggregate_xy_r']\n"
                   'answer = round(r_value, 4)\n'
                   'correlation = float(answer)\n'
                   'if correlation > 0:\n'
                   "    answer = 'A'\n"
                   'elif correlation < 0:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                   'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'parallel_01_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many records have cold_chain_integrity below 65? Answer as an integer.',
  'solution_code': "count = sum(1 for r in ds.get('_records', []) if float(r['cold_chain_integrity']) < 65)\n"
                   'answer = count',
  'solution_note': 'Counts the number of records with cold_chain_integrity values under the specified threshold.'},
 {'id': 'parallel_01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'In the default chart view, what is the largest cold_chain_integrity value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'cold_chain_integrity'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed cold_chain_integrity values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel_01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'In the default chart view, what is the largest cold_chain_integrity value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'cold_chain_integrity'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed cold_chain_integrity values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The initial view suggests that low unit_cost correlates with overall supplier quality. Is this claim '
              'valid when considering cold_chain_integrity? (A) Yes  (B) No  (C) Cannot be determined  (D) Only for '
              'some models. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if r.get('unit_cost') is not None and "
                   "r.get('cold_chain_integrity') is not None]\n"
                   "xs = [float(r['unit_cost']) for r in rows]\n"
                   "ys = [float(r['cold_chain_integrity']) for r in rows]\n"
                   'n = len(xs)\n'
                   'mx = sum(xs) / n if n else 0.0\n'
                   'my = sum(ys) / n if n else 0.0\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\n'
                   'corr = num / den if den else 0.0\n'
                   "answer = 'A' if corr < 0 else 'B' ",
  'solution_note': 'Trap: The initial impression is misleading because low-cost suppliers (throughput_locked) have '
                   'poor cold_chain_integrity, revealing a hidden trade-off.'},
 {'id': 'parallel_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Sorting suppliers by unit_cost (lowest first) makes throughput_locked appear best. Does sorting by '
              'cold_chain_integrity (highest first) preserve this ranking? (A) Yes  (B) No  (C) Partially  (D) '
              'Depends on stage. Answer with the option letter only.',
  'solution_code': "unit_cost_rank = ds['multi_y_stats']['unit_cost']['group_rank_asc'][0]  # throughput_locked\n"
                   "cold_rank = ds['multi_y_stats']['cold_chain_integrity']['group_rank_asc'][-1]  # "
                   'resilience_partner is best\n'
                   'if unit_cost_rank != cold_rank:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: Unit cost ranks throughput_locked first, but cold_chain_integrity ranks resilience_partner '
                   'first — a complete reversal.'},
 {'id': 'parallel_01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Does resilience_partner have a higher mean cold_chain_integrity than spot_market across their visible '
              'records? (A) Yes (B) No (C) Equal (D) Cannot determine. Answer with the option letter only.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "resilience = [float(r.get('cold_chain_integrity') or 0) for r in records if "
                   "str(r.get('contract_model') or '') == 'resilience_partner']\n"
                   "spot = [float(r.get('cold_chain_integrity') or 0) for r in records if "
                   "str(r.get('contract_model') or '') == 'spot_market']\n"
                   'r_mean = sum(resilience) / len(resilience) if resilience else None\n'
                   's_mean = sum(spot) / len(spot) if spot else None\n'
                   "answer = 'D' if r_mean is None or s_mean is None else ('A' if r_mean > s_mean else ('B' if "
                   "r_mean < s_mean else 'C'))",
  'solution_note': 'Compute the two visible contract-model means on the cold_chain_integrity axis.'},
 {'id': 'parallel_01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which listed contract model has the lowest mean cold_chain_integrity? (A) throughput_locked (B) '
              'resilience_partner (C) balanced_standard (D) Cannot be determined. Answer with the option letter '
              'only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "choices={'throughput_locked':'A','resilience_partner':'B','balanced_standard':'C'}\n"
                   "means={model:[float(r.get('cold_chain_integrity') or 0) for r in rows if "
                   "str(r.get('contract_model') or '')==model] for model in choices}\n"
                   'leader=min((model for model,values in means.items() if values),key=lambda '
                   'model:(sum(means[model])/len(means[model]),model),default=None)\n'
                   "answer=choices.get(leader,'D')",
  'solution_note': 'Replaces the undefined systemic-concentration claim with a direct mean cold-chain-integrity '
                   'comparison.'},
 {'id': 'parallel_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many visible throughput_locked records in the in_event_1 stage have spoilage_rate above 0? Answer '
              'as an integer.',
  'solution_code': "answer = sum(1 for r in ds.get('_records', []) if str(r.get('contract_model') or '') == "
                   "'throughput_locked' and str(r.get('stage_code') or '') == 'in_event_1' and "
                   "r.get('spoilage_rate') is not None and float(r.get('spoilage_rate')) > 0)",
  'solution_note': 'Count over tooltip-visible contract model, stage, and spoilage rate; no file order.'},
 {'id': 'parallel_01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest cold_chain_integrity value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'cold_chain_integrity'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed cold_chain_integrity values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel_01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Within throughput_locked records, is the Pearson correlation between on_time_rate and '
              'cold_chain_integrity negative? (A) Yes (B) No (C) Data insufficient (D) Exactly zero. Answer with the '
              'option letter only.',
  'solution_code': "rows=[r for r in ds.get('_records',[]) if str(r.get('contract_model') or "
                   "'')=='throughput_locked' and r.get('on_time_rate') is not None and r.get('cold_chain_integrity') "
                   'is not None]\n'
                   "xs=[float(r['on_time_rate']) for r in rows]; ys=[float(r['cold_chain_integrity']) for r in "
                   'rows]\n'
                   'def _corr(xs, ys):\n'
                   '    n=len(xs)\n'
                   '    if n < 2:\n'
                   '        return None\n'
                   '    mx,my=sum(xs)/n,sum(ys)/n\n'
                   '    den=(sum((x-mx)**2 for x in xs)*sum((y-my)**2 for y in ys))**0.5\n'
                   '    return sum((x-mx)*(y-my) for x,y in zip(xs,ys))/den if den else None\n'
                   'r=_corr(xs,ys)\n'
                   "answer='C' if r is None else ('A' if r<0 else ('B' if r>0 else 'D'))",
  'solution_note': 'Makes the claimed inverse relationship and its option mapping explicit.'},
 {'id': 'parallel_01_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest cold_chain_integrity value shown in a data-point '
              'tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'cold_chain_integrity'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed cold_chain_integrity values; no '
                   'metadata, hidden flag, internal ID, or implicit ordering is used.'}]


# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

SERIES_NAMES = ["throughput_locked", "resilience_partner", "hybrid_buffer", "spot_market"]
STAGES = ["all", "before_event_1", "in_event_1", "after_event_1"]
CANDIDATES = ["off", "on"]


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend dict keys unchanged (= len(names))."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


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


def build_show_config(stem: str) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    cfg["legend_selected"] = _random_legend_hide(SERIES_NAMES, rng)
    # Parallel: no dataZoom — do not emit data_zoom.
    cfg["active_controls"] = {
        "stage": rng.choice(STAGES),
        "candidate": rng.choice(CANDIDATES),
    }
    return cfg


# ---------------------------------------------------------------------------
# QA_POOL 运行时支撑
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or fr.get("series") or "contract_model")
    dim_fields: List[str] = fr.get("dimension_fields") or []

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

    def _pearson_r(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 2 or len(ys) != n:
            return 0.0
        mx, my = sum(xs) / n, sum(ys) / n
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
        dy = math.sqrt(sum((y - my) ** 2 for y in ys))
        if dx * dy == 0:
            return 0.0
        return num / (dx * dy)

    # Ensure QA-referenced dimensions exist even if dimension_fields omits them
    _qa_dims = [
        "cold_chain_integrity",
        "spoilage_rate",
        "unit_cost",
        "emergency_restock_capacity",
        "fill_rate",
        "on_time_rate",
    ]
    dim_fields_merged: List[str] = list(dict.fromkeys([d for d in (dim_fields or []) if d] + _qa_dims))

    multi_y_stats: Dict[str, Any] = {}
    for dim in dim_fields_merged:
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
            "max": max(av) if av else 0.0,
        }

    ot_fl_xs: List[float] = []
    ot_fl_ys: List[float] = []
    for r in records:
        ot_v = r.get("on_time_rate")
        fl_v = r.get("fill_rate")
        if ot_v is None or fl_v is None:
            continue
        ot_fl_xs.append(float(ot_v))
        ot_fl_ys.append(float(fl_v))
    aggregate_xy_r = round(_pearson_r(ot_fl_xs, ot_fl_ys), 4)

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
        "aggregate_xy_r": aggregate_xy_r,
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
    models = sorted({str(r.get("contract_model")) for r in records if r.get("contract_model")})
    desc = (
        f"Parallel coordinates: {n} rows; dimensions include on_time_rate, fill_rate, unit_cost, "
        f"spoilage_rate, cold_chain_integrity, claim_resolution_time, emergency_restock_capacity. "
        f"Groups: contract_model ({', '.join(models)}); stages: stage_code."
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
            "zoom_data",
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

    show_cfg = build_show_config(stem)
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
    ap = argparse.ArgumentParser(description="parallel_01: data JSON -> HTML + QA (template inject)")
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
