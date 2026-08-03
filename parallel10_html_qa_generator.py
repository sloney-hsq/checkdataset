#!/usr/bin/env python3
"""
parallel10：data JSON -> parallel10_template.html 内联脚本注入 -> outputs/dataset（HTML + QA JSON，含 _show 变体）。
QA_POOL 嵌入模式（qa-pool-embed-pattern）：20 道题以常量嵌在本文件；每份 HTML 随机抽 10 道，exec(solution_code) 动态算答案。
题库与 parallel10_qa.json 应对齐；改题目请以 json 为稿本后重新嵌入或运行维护脚本更新 QA_POOL。

从仓库根目录（与 Parallel/batch_render_parallel_html.py 一致）:
  python Parallel/parallel10/parallel10_html_qa_generator.py --overwrite
  python Parallel/parallel10/parallel10_html_qa_generator.py --all-layouts --overwrite
默认只处理 outputs/data_json 下 parallel10_seedNN.json，与 batch 扫描规则一致。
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
TEMPLATE_NAME = "parallel10_template.html"
PACKAGE_NAME = "zzz_parallel_10_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel10"
QA_SAMPLE_SIZE = 4

# 与 parallel10_data_generator 合同模型列表一致（本文件不 import generator，避免运行期耦合）
MODELS = ["throughput_locked", "resilience_partner", "hybrid_buffer", "spot_market"]

# QA_POOL 引用的数值轴：与 dimension_fields 求并集写入 multi_y_stats，避免缺列时 KeyError
PARALLEL10_MULTI_Y_DIMS: Tuple[str, ...] = (
    "on_time_rate",
    "fill_rate",
    "cold_chain_integrity",
    "emergency_restock_capacity",
    "unit_cost",
    "spoilage_rate",
)

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道（与 parallel10_qa.json 对齐）
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [{'id': 'parallel10_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Parallel coordinates (D) Scatter '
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
 {'id': 'parallel10_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to group the lines in the parallel coordinates chart? (A) supplier_id (B) '
              'stage_code (C) contract_model (D) candidate_low_cost_high_fill. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\n"
                   "if group_field == 'contract_model':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'supplier_id':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_code':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The grouping field is specified as 'contract_model' in the raw_field_roles from the seed data."},
 {'id': 'parallel10_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Sort records by the tooltip-visible pair (supplier_id, displayed Stage label) and use the first 8 '
              'records. What is their mean on_time_rate? Answer rounded to 2 decimal places.',
  'solution_code': "rows = sorted((r for r in ds.get('_records', []) if r.get('supplier_id') and r.get('stage_label') "
                   "and r.get('on_time_rate') is not None), key=lambda r: (str(r.get('supplier_id')), "
                   "str(r.get('stage_label'))))[:8]\n"
                   "vals = [float(r['on_time_rate']) for r in rows]\n"
                   'answer = round(sum(vals) / len(vals), 2) if vals else 0.0',
  'solution_note': 'The eight-row window is reproducibly defined by two tooltip-visible fields rather than hidden '
                   'dataset order.'},
 {'id': 'parallel10_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum fill_rate observed globally? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_value = ds['multi_y_stats']['fill_rate']['max']\nanswer = round(max_value, 4)",
  'solution_note': 'The maximum fill_rate is precomputed in the multi_y_stats for the fill_rate dimension.'},
 {'id': 'parallel10_q05',
 'level': 'L1',
 'question_type': 'proportion_calculation',
 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel10_q06',
 'level': 'L1',
 'question_type': 'rank_query',
 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel10_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'During before_event_1, what is the mean emergency_restock_capacity for SM_001-SM_004 minus '
              'TL_001-TL_004? (8 points total.)',
  'solution_code': "a=[float(r['emergency_restock_capacity']) for r in ds.get('_records',[]) if "
                   "str(r.get('supplier_id')) in {f'SM_{i:03d}' for i in range(1,5)} and "
                   "r.get('stage_code')=='before_event_1']\n"
                   "b=[float(r['emergency_restock_capacity']) for r in ds.get('_records',[]) if "
                   "str(r.get('supplier_id')) in {f'TL_{i:03d}' for i in range(1,5)} and "
                   "r.get('stage_code')=='before_event_1']\n"
                   'answer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)',
  'solution_note': 'Four fixed suppliers per model.'},
 {'id': 'parallel10_q08',
 'level': 'L2',
 'question_type': 'window_analysis',
 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel10_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum spoilage_rate observed globally? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "min_value = ds['multi_y_stats']['spoilage_rate']['min']\nanswer = round(min_value, 4)",
  'solution_note': 'The global minimum spoilage_rate is precomputed in the derived stats.'},
 {'id': 'parallel10_q10',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient between on_time_rate and fill_rate globally? positive, negative, '
             'or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with the option letter only.',
 'solution_code': "r = ds['pearson_on_time_fill_rate']\n"
                  'answer = round(r, 4)\n'
                  'correlation = float(answer)\n'
                  'if correlation > 0:\n'
                  "    answer = 'A'\n"
                  'elif correlation < 0:\n'
                  "    answer = 'B'\n"
                  'else:\n'
                  "    answer = 'C'",
 'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                  'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'parallel10_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': "After reordering axes to place 'emergency_restock_capacity' first, which contract model shows the "
              'weakest performance on this axis? (A) throughput_locked (B) resilience_partner (C) hybrid_buffer (D) '
              'spot_market. Answer with the option letter only.',
  'solution_code': "erc_means = ds['multi_y_stats']['emergency_restock_capacity']['group_mean']\n"
                   'weakest = min(erc_means, key=erc_means.get)\n'
                   "if weakest == 'throughput_locked':\n"
                   "    answer = 'A'\n"
                   "elif weakest == 'resilience_partner':\n"
                   "    answer = 'B'\n"
                   "elif weakest == 'hybrid_buffer':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Throughput_locked has the lowest mean emergency restock capacity, which becomes evident when this '
                   'axis is prioritized.'},
 {'id': 'parallel10_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Comparing 'throughput_locked' and 'resilience_partner', which has a higher group mean on_time_rate? (A) "
              'throughput_locked (B) resilience_partner (C) They are equal (D) Cannot be determined. Answer with the '
              'option letter only.',
  'solution_code': "tl_mean = ds['group_mean_y']['throughput_locked']\n"
                   "rp_mean = ds['group_mean_y']['resilience_partner']\n"
                   'if tl_mean > rp_mean:\n'
                   "    answer = 'A'\n"
                   'elif rp_mean > tl_mean:\n'
                   "    answer = 'B'\n"
                   'elif tl_mean == rp_mean:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Throughput_locked has a significantly higher mean on_time_rate than resilience_partner, visible '
                   'after grouping.'},
 {'id': 'parallel10_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "The initial axis order suggests 'throughput_locked' is the best overall model. Is this true when "
              'considering cold_chain_integrity? (A) Yes (B) No (C) Only during events (D) Depends on the stage. '
              'Answer with the option letter only.',
  'solution_code': "tl_cci = ds['multi_y_stats']['cold_chain_integrity']['group_mean']['throughput_locked']\n"
                   "best_cci_model = max(ds['multi_y_stats']['cold_chain_integrity']['group_mean'], "
                   "key=ds['multi_y_stats']['cold_chain_integrity']['group_mean'].get)\n"
                   "if best_cci_model == 'throughput_locked':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: throughput_locked appears best initially due to high on-time and fill rates, but it has the '
                   'worst cold_chain_integrity among all models.'},
 {'id': 'parallel10_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Globally, lower unit_cost correlates with higher spoilage_rate. Does this inverse relationship hold '
              "within the 'spot_market' group? (A) Yes (B) No (C) Cannot be determined (D) Only before events. Answer "
              'with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('contract_model')) == 'spot_market' and "
                   "r.get('unit_cost') is not None and r.get('spoilage_rate') is not None]\n"
                   "xs = [float(r['unit_cost']) for r in rows]\n"
                   "ys = [float(r['spoilage_rate']) for r in rows]\n"
                   'n = len(xs)\n'
                   'mx = sum(xs) / n if n else 0.0\n'
                   'my = sum(ys) / n if n else 0.0\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\n'
                   'corr = num / den if den else 0.0\n'
                   "answer = 'A' if corr < 0 else ('B' if n >= 2 else 'C')",
  'solution_note': 'Trap: Globally, cheaper suppliers have higher spoilage, but spot_market—the most expensive—has the '
                   'lowest spoilage, reversing the trend.'},
 {'id': 'parallel10_q15',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Based on the default axis order, which model appears strongest in the first three dimensions '
              '(on_time_rate, fill_rate, unit_cost)? (A) throughput_locked (B) resilience_partner (C) hybrid_buffer '
              '(D) spot_market. Answer with the option letter only.',
  'solution_code': "models = ['throughput_locked', 'resilience_partner', 'hybrid_buffer', 'spot_market']\n"
                   "stats = ds.get('multi_y_stats') or {}\n"
                   "on_time = stats.get('on_time_rate', {}).get('group_mean', {})\n"
                   "fill = stats.get('fill_rate', {}).get('group_mean', {})\n"
                   "cost = stats.get('unit_cost', {}).get('group_mean', {})\n"
                   'def scaled(values, key, higher=True):\n'
                   '    present = [float(values[m]) for m in models if m in values]\n'
                   '    if not present or max(present) == min(present):\n'
                   '        return 0.0\n'
                   '    value = (float(values[key]) - min(present)) / (max(present) - min(present))\n'
                   '    return value if higher else 1.0 - value\n'
                   'scores = {m: scaled(on_time, m) + scaled(fill, m) + scaled(cost, m, False) for m in models if m in '
                   'on_time and m in fill and m in cost}\n'
                   "best = max(scores, key=scores.get) if scores else ''\n"
                   "answer = {'throughput_locked': 'A', 'resilience_partner': 'B', 'hybrid_buffer': 'C', "
                   "'spot_market': 'D'}.get(best, 'D')",
  'solution_note': 'Trap: Throughput_locked leads in the first three axes, creating an illusion of overall '
                   'superiority, but fails in resilience dimensions.'},
 {'id': 'parallel10_q16',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest fill_rate value shown in a data-point tooltip? Answer as '
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'fill_rate'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed fill_rate values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel10_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'For TL_001-TL_004, what is mean cold_chain_integrity during in_event_1 minus before_event_1? (4 pairs, '
              '8 points total.)',
  'solution_code': "a=[float(r['cold_chain_integrity']) for r in ds.get('_records',[]) if str(r.get('supplier_id')) in "
                   "{f'TL_{i:03d}' for i in range(1,5)} and r.get('stage_code')=='in_event_1']\n"
                   "b=[float(r['cold_chain_integrity']) for r in ds.get('_records',[]) if str(r.get('supplier_id')) in "
                   "{f'TL_{i:03d}' for i in range(1,5)} and r.get('stage_code')=='before_event_1']\n"
                   'answer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)',
  'solution_note': 'Four fixed supplier pairs, eight values.'},
 {'id': 'parallel10_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "At the tooltip-visible Stage 'Before Event 1', among suppliers TL_001-TL_004 and SM_001-SM_004, what "
              'proportion belong to the throughput_locked contract model? Answer rounded to 4 decimal places.',
  'solution_code': "ids = {f'TL_{i:03d}' for i in range(1, 5)} | {f'SM_{i:03d}' for i in range(1, 5)}\n"
                   "rows = [r for r in ds.get('_records', []) if str(r.get('supplier_id') or '') in ids and "
                   "str(r.get('stage_code') or '') == 'before_event_1']\n"
                   "answer = round(sum(1 for r in rows if str(r.get('contract_model') or '') == 'throughput_locked') / "
                   'len(rows), 4) if rows else 0.0',
  'solution_note': 'The scope is eight explicitly named supplier/stage tooltips; no payload order or precomputed '
                   'first-eight statistic is used.'},
 {'id': 'parallel10_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is 'spot_market' the contract model with the highest emergency_restock_capacity? (A) Yes (B) No (C) "
              'Only after events (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "erc_means = ds['multi_y_stats']['emergency_restock_capacity']['group_mean']\n"
                   'best_model = max(erc_means, key=erc_means.get)\n'
                   "if best_model == 'spot_market':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Spot_market indeed has the highest emergency restock capacity, which contradicts the initial '
                   'impression from the default axis order.'},
 {'id': 'parallel10_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "The global ranking by on_time_rate places 'throughput_locked' first. Does this ranking hold for "
              'spoilage_rate (where lower is better)? (A) Yes (B) No (C) Only for some stages (D) Rankings are '
              'identical. Answer with the option letter only.',
  'solution_code': "on_time_rank = ds['group_rank_by_mean_y_desc'][0]  # throughput_locked\n"
                   "spoilage_rank_asc = ds['multi_y_stats']['spoilage_rate']['group_rank_asc']\n"
                   'best_spoilage = spoilage_rank_asc[0]  # spot_market\n'
                   'if on_time_rank == best_spoilage:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Throughput_locked ranks first in on_time_rate but last in spoilage_rate (worst), showing a '
                   'complete reversal in performance ranking.'}]

# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

STAGES = ["all", "before_event_1", "in_event_1", "after_event_1"]
CANDIDATES = ["off", "on"]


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
    out["axis_meta"] = data.get("axis_meta")
    out["default_axis_order"] = data.get("default_axis_order")
    out["metric_directions"] = data.get("metric_directions")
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


def series_names_from_records(records: List[Dict[str, Any]], group_field: str) -> List[str]:
    s: set[str] = set()
    for r in records:
        g = r.get(group_field)
        if g is not None and str(g).strip():
            s.add(str(g))
    return sorted(s)


def build_show_config(stem: str, series_names: List[str]) -> Dict[str, Any]:
    names = series_names if series_names else list(MODELS)
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}  # Parallel：无 dataZoom，不写入 data_zoom
    cfg["legend_selected"] = _random_legend_hide(names, rng)
    cfg["visible_series"] = sorted(s for s, v in cfg["legend_selected"].items() if v)
    cfg["hidden_series"] = sorted(s for s, v in cfg["legend_selected"].items() if not v)
    ac: Dict[str, Any] = {"stage": rng.choice(STAGES)}
    if CANDIDATES:
        ac["candidate"] = rng.choice(CANDIDATES)
    cfg["active_controls"] = ac
    return cfg


def _percentile(vals: List[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    if len(s) == 1:
        return float(s[0])
    k = (len(s) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(s[int(k)])
    return float(s[f] + (k - f) * (s[c] - s[f]))


def _pearson(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2 or len(ys) != n:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    denx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    deny = math.sqrt(sum((y - my) ** 2 for y in ys))
    if denx < 1e-12 or deny < 1e-12:
        return 0.0
    return num / (denx * deny)


def _effective_field_roles(data: Dict[str, Any]) -> Dict[str, Any]:
    """补全缺失的 field_roles（旧版 data JSON 可能仅有 default_axis_order）。"""
    fr = dict(data.get("field_roles") or {})
    if not fr.get("group_by_field"):
        fr["group_by_field"] = "contract_model"
    if not fr.get("dimension_fields"):
        dao = data.get("default_axis_order")
        if isinstance(dao, list) and dao:
            fr["dimension_fields"] = [str(x) for x in dao]
    if not fr.get("event_stage_field"):
        fr["event_stage_field"] = "stage_code"
    return fr


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = _effective_field_roles(data)
    group_field = str(fr.get("group_by_field") or fr.get("series") or "contract_model")
    dim_fields: List[str] = list(fr.get("dimension_fields") or [])
    multi_dims = sorted(set(dim_fields) | set(PARALLEL10_MULTI_Y_DIMS))
    stage_field = str(fr.get("event_stage_field") or "stage_code")

    story_metadata: Dict[str, Any] = dict(data.get("story_metadata") or {})
    anc = data.get("anchors")
    if isinstance(anc, dict):
        for k, v in anc.items():
            story_metadata.setdefault(k, v)

    group_counts: Dict[str, int] = {}
    stage_counts: Dict[str, int] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if g:
            group_counts[g] = group_counts.get(g, 0) + 1
        st = str(r.get(stage_field, ""))
        if st:
            stage_counts[st] = stage_counts.get(st, 0) + 1

    total = len(records)

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    def _median(v: List[float]) -> float:
        if not v:
            return 0.0
        s = sorted(v)
        n = len(s)
        mid = n // 2
        if n % 2:
            return float(s[mid])
        return (s[mid - 1] + s[mid]) / 2.0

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
        group_std_map = {g: _std(vals) for g, vals in gv.items()}
        gmean = sum(av) / len(av) if av else 0.0
        multi_y_stats[dim] = {
            "group_mean": gm,
            "group_rank_asc": rank_asc,
            "group_std": group_std_map,
            "mean": gmean,
            "median": _median(av),
            "min": min(av) if av else 0.0,
            "max": max(av) if av else 0.0,
            "std": _std(av) if av else 0.0,
            "p90": _percentile(av, 0.90),
        }

    # Q12 / Q20 明确针对 on_time_rate 的组均值与排名，不依赖 dimension_fields 顺序
    rank_y_key = "on_time_rate"
    if rank_y_key not in multi_y_stats and dim_fields:
        rank_y_key = str(dim_fields[0])
    group_mean_y: Dict[str, float] = {}
    if rank_y_key in multi_y_stats:
        group_mean_y = dict(multi_y_stats[rank_y_key].get("group_mean") or {})
    group_rank_by_mean_y_desc: List[str] = sorted(
        group_mean_y.keys(), key=lambda gg: group_mean_y[gg], reverse=True
    )

    group_share = {m: (group_counts.get(m, 0) / total) if total else 0.0 for m in MODELS}

    xs_ot: List[float] = []
    ys_fr: List[float] = []
    for r in records:
        if r.get("on_time_rate") is None or r.get("fill_rate") is None:
            continue
        xs_ot.append(float(r["on_time_rate"]))
        ys_fr.append(float(r["fill_rate"]))
    pearson_on_time_fill_rate = _pearson(xs_ot, ys_fr)

    pearson_unit_cost_spoilage_by_group: Dict[str, float] = {}
    for m in MODELS:
        xs_uc: List[float] = []
        ys_sp: List[float] = []
        for r in records:
            if str(r.get(group_field, "")) != m:
                continue
            if r.get("unit_cost") is None or r.get("spoilage_rate") is None:
                continue
            xs_uc.append(float(r["unit_cost"]))
            ys_sp.append(float(r["spoilage_rate"]))
        pearson_unit_cost_spoilage_by_group[m] = _pearson(xs_uc, ys_sp)

    x_mean_on_time = float(multi_y_stats.get("on_time_rate", {}).get("mean", 0.0))
    _ot = multi_y_stats.get("on_time_rate", {})
    y_global = {
        "mean": float(_ot.get("mean", 0.0)),
        "median": float(_ot.get("median", 0.0)),
        "min": float(_ot.get("min", 0.0)),
        "max": float(_ot.get("max", 0.0)),
    }

    gv_rank: Dict[str, List[float]] = {}
    for r in records:
        gk = str(r.get(group_field, ""))
        vv = r.get(rank_y_key)
        if not gk or vv is None:
            continue
        gv_rank.setdefault(gk, []).append(float(vv))
    group_median_y = {g: _median(vs) for g, vs in gv_rank.items()}
    group_min_y = {g: min(vs) if vs else 0.0 for g, vs in gv_rank.items()}

    # QA interaction budget: mean/median/sum/proportion/correlation scoped to 6–8 points (first-N window)
    rec_first8 = records[:8]
    ot8 = [float(r["on_time_rate"]) for r in rec_first8 if r.get("on_time_rate") is not None]
    scoped_mean_on_time_rate_first8 = (sum(ot8) / len(ot8)) if ot8 else 0.0
    cci8 = [
        float(r["cold_chain_integrity"])
        for r in rec_first8
        if r.get("cold_chain_integrity") is not None
    ]
    scoped_median_cold_chain_integrity_first8 = _median(cci8)
    # Q10: first 6 records in load order that have both metrics (paired points for Pearson).
    xs6: List[float] = []
    ys6: List[float] = []
    for r in records:
        if r.get("on_time_rate") is None or r.get("fill_rate") is None:
            continue
        xs6.append(float(r["on_time_rate"]))
        ys6.append(float(r["fill_rate"]))
        if len(xs6) >= 6:
            break
    if len(xs6) < 2:
        scoped_pearson_on_time_fill_rate_first6 = None
    else:
        scoped_pearson_on_time_fill_rate_first6 = _pearson(xs6, ys6)
    n8 = len(rec_first8)
    if n8:
        in_ev_8 = sum(1 for r in rec_first8 if str(r.get(stage_field, "")) == "in_event_1")
        scoped_stage_share_in_event_1_first8 = in_ev_8 / n8
        tl_8 = sum(1 for r in rec_first8 if str(r.get(group_field, "")) == "throughput_locked")
        scoped_group_share_throughput_locked_first8 = tl_8 / n8
    else:
        scoped_stage_share_in_event_1_first8 = 0.0
        scoped_group_share_throughput_locked_first8 = 0.0

    ctr_flag_first8: Dict[str, int] = {}
    for r in rec_first8:
        if not r.get("candidate_low_cost_high_fill"):
            continue
        g = str(r.get(group_field, ""))
        if g:
            ctr_flag_first8[g] = ctr_flag_first8.get(g, 0) + 1
    if ctr_flag_first8:
        best_ct = max(ctr_flag_first8.values())
        tied = [m for m in MODELS if ctr_flag_first8.get(m, 0) == best_ct]
        scoped_majority_candidate_flag_contract_first8 = min(
            tied, key=lambda mm: MODELS.index(mm) if mm in MODELS else 99
        )
    else:
        scoped_majority_candidate_flag_contract_first8 = str(
            story_metadata.get("dominant_candidate_model") or ""
        ) or MODELS[-1]

    return {
        "_records": records,
        "field_mapping": {
            "x_field": group_field,
            "y_field": rank_y_key,
        },
        "x_global": {"mean": x_mean_on_time},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_share": group_share,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "group_counts": group_counts,
        "stage_counts": stage_counts,
        "total_records": total,
        "story_metadata": story_metadata,
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "multi_y_stats": multi_y_stats,
        "metric_directions": data.get("metric_directions") or {},
        "pearson_on_time_fill_rate": pearson_on_time_fill_rate,
        "pearson_unit_cost_spoilage_by_group": pearson_unit_cost_spoilage_by_group,
        "scoped_mean_on_time_rate_first8": scoped_mean_on_time_rate_first8,
        "scoped_median_cold_chain_integrity_first8": scoped_median_cold_chain_integrity_first8,
        "scoped_pearson_on_time_fill_rate_first6": scoped_pearson_on_time_fill_rate_first6,
        "scoped_stage_share_in_event_1_first8": scoped_stage_share_in_event_1_first8,
        "scoped_group_share_throughput_locked_first8": scoped_group_share_throughput_locked_first8,
        "scoped_majority_candidate_flag_contract_first8": scoped_majority_candidate_flag_contract_first8,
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

    fr = _effective_field_roles(data)
    gf = str(fr.get("group_by_field") or "contract_model")
    dims = fr.get("dimension_fields") or []
    models = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    dim_preview = ", ".join(str(d) for d in dims[:6]) + ("..." if len(dims) > 6 else "")
    stage_field = str(fr.get("event_stage_field") or "stage_code")
    desc = (
        f"Parallel coordinates: {len(records)} rows; dimensions include {dim_preview}. "
        f"Groups: {gf} ({', '.join(models)}); {stage_field} for temporal filtering."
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
    gf = str(fr.get("group_by_field") or fr.get("series") or "contract_model")
    s_names = series_names_from_records(records, gf)

    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, s_names)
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
    ap = argparse.ArgumentParser(description="parallel10: data JSON -> HTML + QA (template inject)")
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
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed\d+\.json$", re.I)
        all_json = sorted(p for p in data_dir.glob("*.json") if _is_instance_data_json(p))
        seed_files = [p for p in all_json if pat.match(p.name)]
        # 与 Parallel/batch_render_parallel_html.py 一致：优先只跑 seed 命名实例，避免误处理其它 JSON
        files = seed_files if seed_files else all_json
        if not seed_files and all_json:
            print(
                f"[warn] no {THEME_SLUG}_seedNN.json in {data_dir}; processing all {len(all_json)} json file(s)",
                file=sys.stderr,
            )
        if seed_files and len(seed_files) != 10:
            print(
                f"[warn] seed json count {len(seed_files)} (expected 10 for full seed-plan)",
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
