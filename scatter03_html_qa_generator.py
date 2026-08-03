#!/usr/bin/env python3
"""
scatter03：数据 JSON → scatter03_template.html 注入 → outputs/dataset（HTML + QA JSON）
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "scatter03_template.html"
THEME_JSON_NAME = "zzz_scatter_03_theme.json"
CHART_TYPE = "scatter"
THEME_SLUG = "scatter03"

QA_SAMPLE_SIZE = 4

# === show_config 随机化常量 ===
GROUP_FIELD = "clay_blend"
METRIC_OPTIONS: List[str] = ["cooling_time_minutes", "crack_rate", "crack_rate_vs_blend_median"]
BAND_OPTIONS: List[str] = ["all", "critical"]
EXTRA_CONTROLS: Dict[str, List[str]] = {}

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore


# Keep the generated QA pool aligned with the bounded canonical source entries.
_BOUNDED_SCATTER_03 = {
    "scatter03_q03": ("Among kaolin_base batches, sort records by record_id and use the first 8 records only. What is their mean cooling_time_minutes?", "records = sorted([r for r in ds.get('_records', []) if str(r.get('clay_blend') or '') == 'kaolin_base'], key=lambda r: str(r.get('record_id') or ''))[:8]\nanswer = round(sum(float(r.get('cooling_time_minutes') or 0) for r in records) / len(records), 4) if records else 0.0", "The named blend and explicit first-eight slice are tooltip-bounded."),
    "scatter03_q08": ("For kaolin_base and silica_rich separately, sort records by record_id and take the first 4 of each. What is the mean cooling_time_minutes difference (kaolin_base minus silica_rich)?", "records = ds.get('_records', [])\na = sorted([r for r in records if str(r.get('clay_blend') or '') == 'kaolin_base'], key=lambda r: str(r.get('record_id') or ''))[:4]\nb = sorted([r for r in records if str(r.get('clay_blend') or '') == 'silica_rich'], key=lambda r: str(r.get('record_id') or ''))[:4]\nma = sum(float(r.get('cooling_time_minutes') or 0) for r in a) / len(a) if a else 0.0\nmb = sum(float(r.get('cooling_time_minutes') or 0) for r in b) / len(b) if b else 0.0\nanswer = round(ma - mb, 4)", "Four records per named blend keep the total tooltip budget at eight."),
    "scatter03_q17": ("Among silica_rich batches with humidity_stage 'in_critical_band', sort records by record_id and use the first 8 records only. What is their mean crack_rate?", "records = [r for r in ds.get('_records', []) if str(r.get('clay_blend') or '') == 'silica_rich' and str(r.get('humidity_stage') or '') == 'in_critical_band']\nrecords.sort(key=lambda r: str(r.get('record_id') or ''))\nrecords = records[:8]\nanswer = round(sum(float(r.get('crack_rate') or 0) for r in records) / len(records), 4) if records else 0.0", "The visible named blend/stage filter is explicitly restricted to eight records."),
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
    theme_path = SCRIPT_DIR / THEME_JSON_NAME
    if theme_path.is_file():
        try:
            th = load_json(theme_path)
            if th.get("title"):
                return str(th["title"])
        except (OSError, json.JSONDecodeError):
            pass
    return f"Scatter ({THEME_SLUG})"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "story_metadata": data.get("story_metadata"),
        "configuration": data.get("configuration"),
        "variation_profile": data.get("variation_profile"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "chart_slug": data.get("chart_slug", THEME_SLUG),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "default_metric": data.get("default_metric", "cooling_time_minutes"),
        "alternative_metrics": data.get("alternative_metrics", []),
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
        return "[]"


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


QA_POOL: List[Dict[str, str]] = [{'id': 'scatter03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Scatter plot (D) Histogram. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'scatter' in the package specification."},
 {'id': 'scatter03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded by the size of the points? (A) crack_rate (B) batch_size (C) '
              'cooling_time_minutes (D) chamber_humidity. Answer with the option letter only.',
  'solution_code': "size_field = ds['raw_field_roles']['size_field']\n"
                   "if size_field == 'batch_size':\n"
                   "    answer = 'B'\n"
                   "elif size_field == 'crack_rate':\n"
                   "    answer = 'A'\n"
                   "elif size_field == 'cooling_time_minutes':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The size encoding is mapped to 'batch_size' in the raw_field_roles from the seed data."},
 {'id': 'scatter03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Among kaolin_base batches, sort records by record_id and use the first 8 records only. What is their '
              'mean cooling_time_minutes?',
  'solution_code': "records = sorted([r for r in ds.get('_records', []) if str(r.get('clay_blend') or '') == "
                   "'kaolin_base'], key=lambda r: str(r.get('record_id') or ''))[:8]\n"
                   "answer = round(sum(float(r.get('cooling_time_minutes') or 0) for r in records) / len(records), 4) "
                   'if records else 0.0',
  'solution_note': 'The named blend and explicit first-eight slice are tooltip-bounded.'},
 {'id': 'scatter03_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum cooling time in minutes observed for the silica_rich clay blend? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_cooling_silica = ds['group_max_y']['silica_rich']\nanswer = round(max_cooling_silica, 4)",
  'solution_note': 'The group_max_y dictionary provides the maximum cooling time per clay blend.'},
 {'id': 'scatter03_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'What is the largest number of batches (points) belonging to any single clay blend? Answer as an '
              'integer.',
  'solution_code': "gc = ds.get('group_counts') or {}\nanswer = int(max(gc.values())) if gc else 0\n",
  'solution_note': 'Max group_counts (largest batch count per blend); record proportions are not chart-visible; max '
                   'count is a bounded aggregate.'},
 {'id': 'scatter03_q06',
 'level': 'L1',
 'question_type': 'rank_query',
 'question': 'What is the maximum visible plotted y-value for the grog_heavy subgroup? Answer as a decimal rounded to '
             '4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('grog_heavy', 0.0)), 4)",
 'solution_note': "Use the named grog_heavy subgroup's visible extreme."},
 {'id': 'scatter03_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'How many records fall within the critical humidity band [27.19, 32.23]? Answer as an integer.',
  'solution_code': "records_in_band = [r for r in ds.get('_records', []) if 27.19 <= float(r.get('chamber_humidity') "
                   'or 0) <= 32.23]\n'
                   'answer = len(records_in_band)',
  'solution_note': 'Count current records whose chamber_humidity lies in the stated inclusive interval.'},
 {'id': 'scatter03_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'For kaolin_base and silica_rich separately, sort records by record_id and take the first 4 of each. '
              'What is the mean cooling_time_minutes difference (kaolin_base minus silica_rich)?',
  'solution_code': "records = ds.get('_records', [])\n"
                   "a = sorted([r for r in records if str(r.get('clay_blend') or '') == 'kaolin_base'], key=lambda r: "
                   "str(r.get('record_id') or ''))[:4]\n"
                   "b = sorted([r for r in records if str(r.get('clay_blend') or '') == 'silica_rich'], key=lambda r: "
                   "str(r.get('record_id') or ''))[:4]\n"
                   "ma = sum(float(r.get('cooling_time_minutes') or 0) for r in a) / len(a) if a else 0.0\n"
                   "mb = sum(float(r.get('cooling_time_minutes') or 0) for r in b) / len(b) if b else 0.0\n"
                   'answer = round(ma - mb, 4)',
  'solution_note': 'Four records per named blend keep the total tooltip budget at eight.'},
 {'id': 'scatter03_q09',
 'level': 'L2',
 'question_type': 'trend_direction',
 'question': 'Is the Pearson correlation coefficient between chamber_humidity and cooling_time_minutes for the '
             'feldspar_mix blend? positive, negative, or exactly zero? (A) Positive (B) Negative (C) Zero. Answer with '
             'the option letter only.',
 'solution_code': "r_feldspar = ds['subgroup_pearson_r']['feldspar_mix']\n"
                  'answer = round(r_feldspar, 4)\n'
                  'correlation = float(answer)\n'
                  'if correlation > 0:\n'
                  "    answer = 'A'\n"
                  'elif correlation < 0:\n'
                  "    answer = 'B'\n"
                  'else:\n'
                  "    answer = 'C'",
 'solution_note': 'Use the visible points in the named series/filter stated in the question, compute its Pearson r, '
                  'then compare it with zero; no exact coefficient is requested.'},
 {'id': 'scatter03_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'How many clay blends have a standard deviation of cooling time greater than 26 minutes? Answer as an '
              'integer.',
  'solution_code': 'count = 0\n'
                   "for blend, std_val in ds['group_std_y'].items():\n"
                   '    if std_val > 26:\n'
                   '        count += 1\n'
                   'answer = count',
  'solution_note': 'Iterate over group_std_y to count blends with cooling time std dev exceeding 26.'},
 {'id': 'scatter03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which clay blend shows the most consistent negative relationship between humidity and cooling time '
              'across all humidity ranges? (A) silica_rich (B) kaolin_base (C) grog_heavy (D) ball_clay_std. Answer '
              'with the option letter only.',
  'solution_code': "options = ['silica_rich', 'kaolin_base', 'grog_heavy', 'ball_clay_std']\n"
                   "correlations = ds.get('subgroup_pearson_r') or {}\n"
                   'negative = {blend: float(correlations[blend]) for blend in options if blend in correlations and '
                   'float(correlations[blend]) < 0}\n'
                   "best = min(negative, key=negative.get) if negative else ''\n"
                   "answer = {'silica_rich': 'A', 'kaolin_base': 'B', 'grog_heavy': 'C', 'ball_clay_std': "
                   "'D'}.get(best, 'D')",
  'solution_note': 'Compare the subgroup correlations for the listed blends and select the strongest negative '
                   'relationship.'},
 {'id': 'scatter03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'When comparing the median cooling times of all blends, which blend has the lowest median? (A) '
              'silica_rich (B) feldspar_mix (C) porcelain_lite (D) ball_clay_std. Answer with the option letter only.',
  'solution_code': "medians = ds['group_median_y']\n"
                   'best_blend = min(medians, key=medians.get)\n'
                   "if best_blend == 'silica_rich':\n"
                   "    answer = 'A'\n"
                   "elif best_blend == 'feldspar_mix':\n"
                   "    answer = 'B'\n"
                   "elif best_blend == 'porcelain_lite':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Find the blend with the minimum median cooling time from group_median_y.'},
 {'id': 'scatter03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The title states that a stable cooling trend hides a short humidity band where scrap spikes. Does the '
              'default view (cooling_time vs humidity) show this scrap spike? (A) Yes (B) No (C) Cannot be determined '
              '(D) Only after switching metrics. Answer with the option letter only.',
  'solution_code': "roles=ds.get('raw_field_roles') or {}; y=str(roles.get('y_field') or (ds.get('field_mapping') or {}).get('y_field') or '')\nanswer='B' if y=='cooling_time_minutes' else ('A' if y=='crack_rate' else 'C')",
  'solution_note': 'Trap: The default view shows cooling_time, not crack_rate; the scrap (crack) spike is invisible '
                   'until switching y-axis to crack_rate.'},
 {'id': 'scatter03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'The aggregate data shows a strong negative correlation between humidity and cooling time. Does the '
              'silica_rich blend follow this same negative trend within the critical humidity band [27.19, 32.23]? (A) '
              'Yes (B) No (C) Cannot be determined (D) Only outside the band. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('clay_blend')) == 'silica_rich' and 27.19 "
                   "<= float(r.get('chamber_humidity') or 0) <= 32.23]\n"
                   "xs = [float(r['chamber_humidity']) for r in rows]\n"
                   "ys = [float(r['cooling_time']) for r in rows]\n"
                   'n = len(xs)\n'
                   'mx = sum(xs) / n if n else 0.0\n'
                   'my = sum(ys) / n if n else 0.0\n'
                   'num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\n'
                   'den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\n'
                   'corr = num / den if den else 0.0\n'
                   "answer = 'A' if corr < 0 else ('B' if n >= 2 else 'C')",
  'solution_note': "Trap: Although silica_rich's overall correlation is negative, within the critical band it reverses "
                   'to positive — a local failure masked by global trend.'},
 {'id': 'scatter03_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Based on the initial scatter plot of cooling time vs humidity, which clay blend appears most efficient '
              '(lowest cooling time) on average? (A) kaolin_base (B) feldspar_mix (C) silica_rich (D) grog_heavy. '
              'Answer with the option letter only.',
  'solution_code': "rank_asc = ds['group_rank_by_mean_y_asc']\n"
                   'top_blend = rank_asc[0]  # feldspar_mix has lowest mean\n'
                   "if top_blend == 'feldspar_mix':\n"
                   "    answer = 'B'\n"
                   "elif top_blend == 'silica_rich':\n"
                   "    answer = 'C'\n"
                   "elif top_blend == 'kaolin_base':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: feldspar_mix has the lowest mean cooling time globally, but this masks its poor performance '
                   "in risk (crack_rate) which isn't visible initially."},
 {'id': 'scatter03_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'If a manager concludes that higher humidity always reduces cooling time based on the full chart, is '
              'this conclusion valid for all operating conditions? (A) Yes (B) No (C) Only for silica_rich (D) Only '
              'outside critical band. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\ndef corr(g):\n x=[float(r.get('chamber_humidity') or 0) for r in g]; y=[float(r.get('cooling_time_minutes') or 0) for r in g]; mx=sum(x)/len(x) if x else 0; my=sum(y)/len(y) if y else 0; d=(sum((a-mx)**2 for a in x)*sum((b-my)**2 for b in y))**.5; return sum((a-mx)*(b-my) for a,b in zip(x,y))/d if d else 0\nband=[r for r in rows if r.get('clay_blend')=='silica_rich' and 38<=float(r.get('chamber_humidity') or 0)<=55]\nanswer='B' if corr(rows)<0 and corr(band)>0 else 'A'",
  'solution_note': 'Trap: The conclusion fails within the critical humidity band for silica_rich, where higher '
                   "humidity increases cooling time — a Simpson's paradox scenario."},
 {'id': 'scatter03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "Among silica_rich batches with humidity_stage 'in_critical_band', sort records by record_id and use the "
              'first 8 records only. What is their mean crack_rate?',
  'solution_code': "records = [r for r in ds.get('_records', []) if str(r.get('clay_blend') or '') == 'silica_rich' "
                   "and str(r.get('humidity_stage') or '') == 'in_critical_band']\n"
                   "records.sort(key=lambda r: str(r.get('record_id') or ''))\n"
                   'records = records[:8]\n'
                   "answer = round(sum(float(r.get('crack_rate') or 0) for r in records) / len(records), 4) if records "
                   'else 0.0',
  'solution_note': 'The visible named blend/stage filter is explicitly restricted to eight records.'},
 {'id': 'scatter03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What percentage of the total humidity range (52-8=44 units) does the critical band occupy? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'band_width = 32.23 - 27.19\ntotal_range = 52.0 - 8.0\nanswer = round(band_width / total_range, 4)',
  'solution_note': 'Divide the stated critical-band width by the stated total humidity range.'},
 {'id': 'scatter03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The package states that non-silica_rich blends have crack rates below 8% in the critical band. Is this '
              'claim supported by the data? (A) Yes (B) No (C) Cannot verify (D) Only for some blends. Answer with the '
              'option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('clay_blend')) != 'silica_rich' and 27.19 "
                   "<= float(r.get('chamber_humidity') or 0) <= 32.23]\n"
                   'if not rows:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    under = [float(r.get('crack_rate') or 0) < 8.0 for r in rows]\n"
                   "    answer = 'A' if all(under) else ('D' if any(under) else 'B')",
  'solution_note': 'Trap: The validation logic in the generator ensures non-silica_rich crack rates in-band stay below '
                   '8%, so the claim holds despite the aggregate illusion.'},
 {'id': 'scatter03_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'After switching the y-axis to crack_rate, which clay blend becomes the highest-risk performer in the '
              'critical humidity band? (A) kaolin_base (B) feldspar_mix (C) silica_rich (D) grog_heavy. Answer with '
              'the option letter only.',
  'solution_code': "options = ['kaolin_base', 'feldspar_mix', 'silica_rich', 'grog_heavy']\n"
                   'means = {}\n'
                   'for blend in options:\n'
                   "    values = [float(r.get('crack_rate') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('clay_blend')) == blend and 27.19 <= float(r.get('chamber_humidity') or 0) <= 32.23]\n"
                   '    if values:\n'
                   '        means[blend] = sum(values) / len(values)\n'
                   "worst = max(means, key=means.get) if means else ''\n"
                   "answer = {'kaolin_base': 'A', 'feldspar_mix': 'B', 'silica_rich': 'C', 'grog_heavy': "
                   "'D'}.get(worst, 'D')",
  'solution_note': 'Trap: Initially silica_rich appears efficient in cooling time, but after switching to crack_rate, '
                   'it emerges as the highest-risk blend in the critical band.'}]

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    xf = str(fr.get("x_field") or "chamber_humidity")
    yf = str(fr.get("y_field") or "cooling_time_minutes")
    gf = str(fr.get("group_by_field") or "clay_blend")

    group_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals.setdefault(g, []).append(float(r.get(yf) or 0))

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

    all_y = [float(r.get(yf) or 0) for r in records]
    group_mean_y = {g: sum(v) / len(v) for g, v in group_vals.items()}
    group_max_y = {g: max(v) for g, v in group_vals.items()}
    group_min_y = {g: min(v) for g, v in group_vals.items()}
    group_counts = {g: len(v) for g, v in group_vals.items()}
    group_median_y = {g: statistics.median(v) for g, v in group_vals.items()}
    group_std_y = {g: (statistics.pstdev(v) if len(v) > 1 else 0.0) for g, v in group_vals.items()}

    subgroup_pearson_r: Dict[str, float] = {}
    for g in group_vals:
        xs = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys = [float(r.get(yf) or 0) for r in records if str(r.get(gf)) == g]
        subgroup_pearson_r[g] = round(_pearson_r(xs, ys), 4)

    # 显式按 cooling_time_minutes 聚合：题目问冷却时间时与 y_field（可能切到 crack_rate 等）解耦
    group_vals_cooling: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(gf, ""))
        if not g:
            continue
        group_vals_cooling.setdefault(g, []).append(float(r.get("cooling_time_minutes") or 0))

    all_cooling = [float(r.get("cooling_time_minutes") or 0) for r in records]
    cooling_global_mean = statistics.fmean(all_cooling) if all_cooling else 0.0
    group_mean_cooling = {g: sum(v) / len(v) for g, v in group_vals_cooling.items()}
    group_max_cooling = {g: max(v) for g, v in group_vals_cooling.items()}
    group_median_cooling = {g: statistics.median(v) for g, v in group_vals_cooling.items()}
    group_std_cooling = {g: (statistics.pstdev(v) if len(v) > 1 else 0.0) for g, v in group_vals_cooling.items()}

    subgroup_pearson_humidity_cooling: Dict[str, float] = {}
    for g in group_vals_cooling:
        xs_c = [float(r.get(xf) or 0) for r in records if str(r.get(gf)) == g]
        ys_c = [float(r.get("cooling_time_minutes") or 0) for r in records if str(r.get(gf)) == g]
        subgroup_pearson_humidity_cooling[g] = round(_pearson_r(xs_c, ys_c), 4)

    all_x_h = [float(r.get(xf) or 0) for r in records]
    humidity_span = (max(all_x_h) - min(all_x_h)) if len(all_x_h) >= 2 else 0.0

    # 关键湿度带内：batch 数最多的 blend 的 humidity–cooling 相关、非 silica 的 crack_rate 上限（q14 / q19）
    story_meta = data.get("story_metadata") or {}
    critical_band = story_meta.get("critical_band_humidity")
    top_count_blend_in_band_pearson_humidity_cooling = 0.0
    non_silica_max_crack_rate_in_critical_band = 0.0
    critical_band_distinct_blend_count = 0
    fragile_blend_in_critical_band = ""
    max_mean_crack_rate_in_critical_band = 0.0
    if isinstance(critical_band, (list, tuple)) and len(critical_band) >= 2:
        blo, bhi = float(critical_band[0]), float(critical_band[1])
        top_blend = max(group_counts, key=group_counts.get) if group_counts else ""
        xs_tb: List[float] = []
        ys_tb: List[float] = []
        for r in records:
            if not top_blend or str(r.get(gf)) != top_blend:
                continue
            h = float(r.get(xf) or 0)
            if blo <= h <= bhi:
                xs_tb.append(h)
                ys_tb.append(float(r.get("cooling_time_minutes") or 0))
        top_count_blend_in_band_pearson_humidity_cooling = round(_pearson_r(xs_tb, ys_tb), 4)
        for r in records:
            if str(r.get(gf)) == "silica_rich":
                continue
            h = float(r.get(xf) or 0)
            if blo <= h <= bhi:
                cr = float(r.get("crack_rate") or 0)
                non_silica_max_crack_rate_in_critical_band = max(
                    non_silica_max_crack_rate_in_critical_band, cr
                )
        seen_in_band: set[str] = set()
        band_crack_sum: Dict[str, float] = defaultdict(float)
        band_crack_cnt: Dict[str, int] = defaultdict(int)
        for r in records:
            h = float(r.get(xf) or 0)
            if not (blo <= h <= bhi):
                continue
            gband = str(r.get(gf, ""))
            if not gband:
                continue
            seen_in_band.add(gband)
            crb = float(r.get("crack_rate") or 0)
            band_crack_sum[gband] += crb
            band_crack_cnt[gband] += 1
        critical_band_distinct_blend_count = len(seen_in_band)
        avgs_in_band = {
            g: band_crack_sum[g] / band_crack_cnt[g] for g in band_crack_sum if band_crack_cnt[g]
        }
        fragile_blend_in_critical_band = (
            max(avgs_in_band, key=avgs_in_band.get) if avgs_in_band else str(story_meta.get("fragile_blend") or "")
        )
        max_mean_crack_rate_in_critical_band = (
            max(avgs_in_band.values()) if avgs_in_band else 0.0
        )

    sorted_by_mean = sorted(group_mean_y.keys(), key=lambda k: group_mean_y[k])
    y_mean = statistics.fmean(all_y) if all_y else 0.0
    y_min = min(all_y) if all_y else 0.0
    y_max = max(all_y) if all_y else 0.0
    y_median = statistics.median(all_y) if all_y else 0.0

    return {
        "_records": records,
        "raw_field_roles": fr,
        "field_mapping": {"x_field": xf, "y_field": yf},
        "y_global": {"mean": y_mean, "min": y_min, "max": y_max, "median": y_median},
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_min_y": group_min_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_std_y": group_std_y,
        "subgroup_pearson_r": subgroup_pearson_r,
        "cooling_global_mean": cooling_global_mean,
        "group_mean_cooling": group_mean_cooling,
        "group_max_cooling": group_max_cooling,
        "group_median_cooling": group_median_cooling,
        "group_std_cooling": group_std_cooling,
        "subgroup_pearson_humidity_cooling": subgroup_pearson_humidity_cooling,
        "top_count_blend_in_band_pearson_humidity_cooling": top_count_blend_in_band_pearson_humidity_cooling,
        "non_silica_max_crack_rate_in_critical_band": non_silica_max_crack_rate_in_critical_band,
        "max_mean_crack_rate_in_critical_band": max_mean_crack_rate_in_critical_band,
        "humidity_span": humidity_span,
        "critical_band_distinct_blend_count": critical_band_distinct_blend_count,
        "fragile_blend_in_critical_band": fragile_blend_in_critical_band,
        "group_rank_by_mean_y_asc": sorted_by_mean,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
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

    n = len(records)
    nf = len({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    desc = (
        f"Scatter: {n} kiln batches across {nf} clay blends. "
        f"Axes: chamber_humidity vs cooling_time_minutes; batch_size encodes symbol size. "
        f"Scenario mode: {data.get('scenario_mode', '')}."
    )

    return {
        "id": data.get("instance_id") or "scatter03_instance",
        "title": title,
        "description": desc,
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_SLUG),
        "seed_id": data.get("seed_id"),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode"),
        },
        "supported_interactions": ["hover", "click", "zoom_data", "brush_data", "in_context_click"],
        "qa_pairs": qa_pairs,
        "notes": "Tabular source: outputs/data_json; dataset folder is for HTML/QA evaluation.",
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build a randomised initial-display config (deterministic per stem)."""
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}

    # 1) Legend：隐藏 1~5 个系列（key 数 = 系列数）
    series_names = sorted({str(r.get(GROUP_FIELD)) for r in records if r.get(GROUP_FIELD)})
    if series_names:
        cfg["legend_selected"] = _random_legend_hide(series_names, rng)

    # 2) dataZoom：各轴随机可见比例 + 平移窗口
    x_vis = rng.randint(15, 100)
    x_start = rng.randint(0, 100 - x_vis)
    x_end = x_start + x_vis
    y_vis = rng.randint(15, 100)
    y_start = rng.randint(0, 100 - y_vis)
    y_end = y_start + y_vis
    cfg["data_zoom"] = {
        "x_start": x_start,
        "x_end": x_end,
        "x_visible_percent": x_vis,
        "y_start": y_start,
        "y_end": y_end,
        "y_visible_percent": y_vis,
    }


    # 3) 控件状态 + metric_field（与 active_controls.metric 一致）
    active: Dict[str, str] = {}
    if METRIC_OPTIONS:
        active["metric"] = rng.choice(METRIC_OPTIONS)
    if BAND_OPTIONS:
        active["band"] = rng.choice(BAND_OPTIONS)
    for attr, options in EXTRA_CONTROLS.items():
        active[attr] = rng.choice(options)
    if active:
        cfg["active_controls"] = active
    if active.get("metric"):
        cfg["metric_field"] = active["metric"]

    return cfg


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

    # --- A variant (original) ---
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）；pkg 仅含实例 JSON 的 chart_type（与 QA_POOL q01 一致）---
    pkg: Dict[str, Any] = {"chart_type": data.get("chart_type", CHART_TYPE)}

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


def find_data_files(data_path: Optional[Path]) -> List[Path]:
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
        description="scatter03：inject scatter03_template → outputs/dataset",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("data_path", nargs="?", type=Path, help="Single data JSON or directory")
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


if __name__ == "__main__":
    raise SystemExit(main())
