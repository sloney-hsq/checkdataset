#!/usr/bin/env python3
"""
从 bar 数据 JSON 生成可交互 HTML（bar10_template.html）与配套 QA JSON。
输出命名对齐 AAA_Demo_Large/scatter：bar_10_seed01_L01.html / bar_10_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
数据条数与 bar_10_data_generator / package（默认 zzz_bar_10_package_re.json）的 default_seed_count（10 条 seed）一致。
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
TEMPLATE_NAME = "bar10_template.html"
PACKAGE_RE = "zzz_bar_10_package_re.json"
PACKAGE_LEGACY = "zzz_bar_10_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_10"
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
# 题目与 bar10_qa.json 同步
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'bar_10_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Bar chart (C) Scatter plot (D) Pie chart. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'bar':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'bar' in the package specification."},
 {'id': 'bar_10_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the y-axis? (A) student_pathway (B) placement_channel (C) offer_count (D) '
              'ninety_day_retention_rate. Answer with the option letter only.',
  'solution_code': "y_field = ds['field_mapping']['y_field']\n"
                   "if y_field == 'offer_count':\n"
                   "    answer = 'C'\n"
                   "elif y_field == 'student_pathway':\n"
                   "    answer = 'A'\n"
                   "elif y_field == 'placement_channel':\n"
                   "    answer = 'B'\n"
                   "elif y_field == 'ninety_day_retention_rate':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The y-axis encodes 'offer_count' as per the field mapping derived from the seed data."},
 {'id': 'bar_10_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the total number of records in the dataset? Answer as an integer.',
  'solution_code': "answer = ds['total_records']",
  'solution_note': 'The total record count is directly provided in the derived stats.'},
 {'id': 'bar_10_q04',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the 6 conv_devops bars at Channel_A, Channel_B, Channel_C, Channel_D, Channel_E, Channel_F, what '
              'proportion are in post_migration according to platform_phase? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "items={'Channel_A','Channel_B','Channel_C','Channel_D','Channel_E','Channel_F'}\n"
                   "rows=[x for x in ds.get('_records',[]) if str(x.get('student_pathway') or '')=='conv_devops' and "
                   "str(x.get('placement_channel') or '') in items]\n"
                   "answer=round(sum(1 for x in rows if str(x.get('platform_phase') or "
                   "'')=='post_migration')/len(rows),4) if rows else 0.0",
  'solution_note': 'Use the actual platform_phase field displayed by the template.'},
 {'id': 'bar_10_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum offer_count value across all records? Answer as an integer.',
  'solution_code': "answer = int(ds['y_global']['max'])",
  'solution_note': 'The global maximum of offer_count is precomputed in y_global stats.'},
 {'id': 'bar_10_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many distinct student pathways are present in the data? Answer as an integer.',
  'solution_code': "answer = len(ds['group_counts'])",
  'solution_note': 'The number of distinct student pathways equals the number of keys in group_counts.'},
 {'id': 'bar_10_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "In the conv_devops pathway, what is Channel_A's ninety_day_retention_rate? Answer as a decimal rounded "
              'to 4 places (e.g. 0.1234).',
  'solution_code': "records = [r for r in ds.get('_records', []) if r.get('student_pathway') == 'conv_devops' and "
                   "r.get('placement_channel') == 'Channel_A']\n"
                   "rate = records[0]['ninety_day_retention_rate'] if records else 0\n"
                   'answer = round(rate, 4)',
  'solution_note': 'Retrieve the retention rate for Channel_A in the conv_devops subgroup.'},
 {'id': 'bar_10_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'For the **cert frontend** legend series only, what is the mean **Offer count** at these categories: '
              '**Channel_A**, **Channel_B**, **Channel_C**, **Channel_D**, **Channel_E**, **Channel_F**?',
  'solution_code': "chans = ['Channel_A', 'Channel_B', 'Channel_C', 'Channel_D', 'Channel_E', 'Channel_F']\n"
                   'vals = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('student_pathway')) != 'cert_frontend':\n"
                   '        continue\n'
                   "    if str(r.get('placement_channel')) not in chans:\n"
                   '        continue\n'
                   '    try:\n'
                   "        vals.append(float(r.get('offer_count')))\n"
                   '    except (TypeError, ValueError):\n'
                   '        pass\n'
                   'answer = round(sum(vals) / len(vals), 4) if vals else 0.0',
  'solution_note': 'Mean offer_count for cert_frontend over exactly six named channels (bounded reads).'},
 {'id': 'bar_10_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum offer_count in the cert_data pathway? Answer as an integer.',
  'solution_code': "answer = int(ds['group_min_y'].get('cert_data', 0))",
  'solution_note': 'The minimum offer_count for cert_data is stored in group_min_y.'},
 {'id': 'bar_10_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the offer_count value for Channel_A in the conv_security legend series? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('offer_count') or 0) for r in records if str(r.get('student_pathway') or "
                   "'') == 'conv_security' and str(r.get('placement_channel') or '') == 'Channel_A'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Channel_A in conv_security.'},
 {'id': 'bar_10_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among cert_frontend, conv_ux, conv_security, and conv_devops, which student pathway has the highest '
              'mean offer_count? (A) cert_frontend (B) conv_ux (C) conv_security (D) conv_devops. Answer with the '
              'option letter only.',
  'solution_code': "choices={'cert_frontend':'A','conv_ux':'B','conv_security':'C','conv_devops':'D'}\n"
                   'values={k:[] for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('student_pathway') or '')\n"
                   "    if k in values: values[k].append(float(x.get('offer_count') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in values.items() if v}\n'
                   'answer=choices[max(means,key=means.get)]',
  'solution_note': 'Compare only the four named pathways.'},
 {'id': 'bar_10_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Does Channel_B have a higher ninety_day_retention_rate than Channel_A in the conv_devops pathway? (A) '
              'Yes (B) No (C) Cannot be determined (D) Only in pre_migration. Answer with the option letter only.',
  'solution_code': "records_a = [r for r in ds.get('_records', []) if r.get('student_pathway') == 'conv_devops' and "
                   "r.get('placement_channel') == 'Channel_A']\n"
                   "records_b = [r for r in ds.get('_records', []) if r.get('student_pathway') == 'conv_devops' and "
                   "r.get('placement_channel') == 'Channel_B']\n"
                   "rate_a = records_a[0]['ninety_day_retention_rate'] if records_a else 0\n"
                   "rate_b = records_b[0]['ninety_day_retention_rate'] if records_b else 0\n"
                   'if rate_b > rate_a:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Compare retention rates of Channel_A and Channel_B within the conv_devops subgroup.'},
 {'id': 'bar_10_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default offer_count view, does Channel_A have the highest total offer_count across pathways? (A) '
              'Yes (B) No (C) It ties for first (D) Data is insufficient. Answer with the option letter only.',
  'solution_code': 'totals={}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('placement_channel') or ''); totals[k]=totals.get(k,0)+float(x.get('offer_count') "
                   'or 0)\n'
                   "if not totals or 'Channel_A' not in totals: answer='D'\n"
                   'else:\n'
                   '    top=max(totals.values()); leaders={k for k,v in totals.items() if abs(v-top)<1e-12}\n'
                   "    answer='A' if leaders=={'Channel_A'} else ('C' if 'Channel_A' in leaders else 'B')",
  'solution_note': "The undefined overall-performance concept is replaced by the default metric's exact total."},
 {'id': 'bar_10_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When switching to ninety_day_retention_rate, does Channel_A remain the top channel in the cert_data '
              'pathway? (A) Yes (B) No (C) Cannot be determined (D) Only in post_migration. Answer with the option '
              'letter only.',
  'solution_code': "rows = [r for r in ds['_records'] if str(r.get('student_pathway') or '') == 'cert_data']\n"
                   "rates = {str(r.get('placement_channel') or r.get('channel') or ''): "
                   "float(r.get('ninety_day_retention_rate') or 0) for r in rows}\n"
                   "leader = max(rates, key=rates.get) if rates else ''\n"
                   "answer = 'A' if leader == 'Channel_A' else 'B'",
  'solution_note': 'Compare the visible ninety_day_retention_rate values for the cert_data pathway.'},
 {'id': 'bar_10_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'At Channel_A, do certificate pathways have a greater total offer_count than conversion pathways and do '
              'conversion pathways have a lower mean ninety_day_retention_rate than conversion records at all other '
              'channels combined? (A) Yes (B) No (C) Data is insufficient (D) The two conversion retention means are '
              'equal. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "cert=[x for x in rows if str(x.get('student_pathway') or '').startswith('cert_') and "
                   "str(x.get('placement_channel') or '')=='Channel_A']\n"
                   "conv=[x for x in rows if str(x.get('student_pathway') or '').startswith('conv_') and "
                   "str(x.get('placement_channel') or '')=='Channel_A']\n"
                   "peer=[x for x in rows if str(x.get('student_pathway') or '').startswith('conv_') and "
                   "str(x.get('placement_channel') or '')!='Channel_A']\n"
                   "if not cert or not conv or not peer: answer='C'\n"
                   'else:\n'
                   "    cert_offers=sum(float(x.get('offer_count') or 0) for x in cert); "
                   "conv_offers=sum(float(x.get('offer_count') or 0) for x in conv)\n"
                   "    own=sum(float(x.get('ninety_day_retention_rate') or 0) for x in conv)/len(conv); "
                   "other=sum(float(x.get('ninety_day_retention_rate') or 0) for x in peer)/len(peer)\n"
                   "    if abs(own-other)<1e-12: answer='D'\n"
                   "    elif cert_offers>conv_offers and own<other: answer='A'\n"
                   "    else: answer='B'",
  'solution_note': 'Both stated dimensions and their comparison baselines are now defined.'},
 {'id': 'bar_10_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the conv_security legend series, which placement channel has the higher ninety_day_retention_rate: '
              'Channel_A or Channel_B? (A) Channel_A (B) Channel_B (C) They are equal (D) Data unavailable. Answer '
              'with the option letter only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   'def _rate(channel):\n'
                   "    hit = next((r for r in rows if str(r.get('student_pathway')) == 'conv_security' and "
                   "str(r.get('placement_channel')) == channel), None)\n"
                   "    return round(float(hit.get('ninety_day_retention_rate')) * 100, 2) if hit and "
                   "hit.get('ninety_day_retention_rate') is not None else None\n"
                   "a = _rate('Channel_A')\n"
                   "b = _rate('Channel_B')\n"
                   'if a is None or b is None:\n'
                   "    answer = 'D'\n"
                   'elif a > b:\n'
                   "    answer = 'A'\n"
                   'elif b > a:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare the two retention values shown by the named conv_security bars after selecting '
                   'ninety_day_retention_rate; no hidden winner metadata is used.'},
 {'id': 'bar_10_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is Channel_B's ninety_day_retention_rate in the conv_devops pathway? Answer as a decimal rounded "
              'to 4 places (e.g. 0.1234).',
  'solution_code': "records = [r for r in ds.get('_records', []) if r.get('student_pathway') == 'conv_devops' and "
                   "r.get('placement_channel') == 'Channel_B']\n"
                   "rate = records[0]['ninety_day_retention_rate'] if records else 0\n"
                   'answer = round(rate, 4)',
  'solution_note': 'Trap: Requires isolating Channel_B in conv_devops to reveal its superior retention over Channel_A, '
                   'contradicting the volume-based ranking.'},
 {'id': 'bar_10_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the difference in ninety_day_retention_rate between Channel_B and Channel_A in the conv_ux '
              'pathway? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records_a = [r for r in ds.get('_records', []) if r.get('student_pathway') == 'conv_ux' and "
                   "r.get('placement_channel') == 'Channel_A']\n"
                   "records_b = [r for r in ds.get('_records', []) if r.get('student_pathway') == 'conv_ux' and "
                   "r.get('placement_channel') == 'Channel_B']\n"
                   "rate_a = records_a[0]['ninety_day_retention_rate'] if records_a else 0\n"
                   "rate_b = records_b[0]['ninety_day_retention_rate'] if records_b else 0\n"
                   'diff = rate_b - rate_a\n'
                   'answer = round(diff, 4)',
  'solution_note': 'Trap: The aggregate view hides that Channel_B outperforms Channel_A in retention for conv_ux, '
                   'requiring subgroup inspection.'},
 {'id': 'bar_10_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For Channel_A conversion pathways, is mean ninety_day_retention_rate higher in post_migration than '
              'pre_migration? (A) Yes (B) No (C) They are equal (D) Data is insufficient. Answer with the option '
              'letter only.',
  'solution_code': "rows=[x for x in ds.get('_records',[]) if str(x.get('student_pathway') or '').startswith('conv_') "
                   "and str(x.get('placement_channel') or '')=='Channel_A']\n"
                   "pre=[float(x.get('ninety_day_retention_rate') or 0) for x in rows if str(x.get('platform_phase') "
                   "or '')=='pre_migration']\n"
                   "post=[float(x.get('ninety_day_retention_rate') or 0) for x in rows if str(x.get('platform_phase') "
                   "or '')=='post_migration']\n"
                   "if not pre or not post: answer='D'\n"
                   'else:\n'
                   '    pre_mean=sum(pre)/len(pre); post_mean=sum(post)/len(post)\n'
                   "    answer='A' if post_mean>pre_mean else ('B' if post_mean<pre_mean else 'C')",
  'solution_note': 'The phase comparison and aggregation are explicit and the answer classes are mutually exclusive.'},
 {'id': 'bar_10_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In how many student pathways does Channel_B outperform Channel_A on ninety_day_retention_rate? Answer '
              'as an integer.',
  'solution_code': 'count = 0\n'
                   "for p in ds['group_counts'].keys():\n"
                   "    rec_a = next((r for r in ds.get('_records', []) if r.get('student_pathway') == p and "
                   "r.get('placement_channel') == 'Channel_A'), None)\n"
                   "    rec_b = next((r for r in ds.get('_records', []) if r.get('student_pathway') == p and "
                   "r.get('placement_channel') == 'Channel_B'), None)\n"
                   "    if rec_a and rec_b and float(rec_b['ninety_day_retention_rate']) > "
                   "float(rec_a['ninety_day_retention_rate']):\n"
                   '        count += 1\n'
                   'answer = int(count)',
  'solution_note': 'Counts pathways where Channel_B strictly exceeds Channel_A on ninety_day_retention_rate; value '
                   'depends on seed data.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    """与 bar_10_data_generator 一致：优先 *_package_re.json，否则旧文件名。"""
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
    """与 package theme_spec.seed_strategy.default_seed_count 对齐。"""
    pkg_path = resolve_default_bar_package_path()
    if not pkg_path.is_file():
        return 10
    try:
        raw = load_json(pkg_path)
        ss = (raw.get("theme_spec") or {}).get("seed_strategy") or {}
        return max(1, int(ss.get("default_seed_count") or 10))
    except (TypeError, ValueError):
        return 10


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
    pkg_path = resolve_default_bar_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    mode = data.get("scenario_mode") or ""
    return f"Bar chart ({THEME_SLUG}) — {mode}".strip(" —")


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    """bar_10_seed01.json + L01 -> bar_10_seed01_L01（与 scatter_seed01_L01 同构）。"""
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
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
    }


def load_echarts_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "{}"
    raw = p.read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
        if isinstance(obj, list) or (isinstance(obj, dict) and "tools" in obj):
            return raw.strip()
    except json.JSONDecodeError:
        pass
    return "{}"


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">__ECHARTS_TOOLS_EMBED__</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    grp = str(fr.get("group_by_field") or "")
    val_field = str(fr.get("value_field") or "")
    cat_field = str(fr.get("category_field") or "")

    def _num(v: Any) -> float:
        if v is None:
            return 0.0
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    def _median_f(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _pstdev(vals: List[float]) -> float:
        n = len(vals)
        if n < 2:
            return 0.0
        m = sum(vals) / n
        return (sum((x - m) ** 2 for x in vals) / n) ** 0.5

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    for r in records:
        gkey = str(r.get(grp) or "")
        yv = _num(r.get(val_field))
        all_y.append(yv)
        if gkey:
            group_vals.setdefault(gkey, []).append(yv)

    group_mean_y = {k: sum(v) / len(v) for k, v in group_vals.items()}
    group_counts = {k: len(v) for k, v in group_vals.items()}
    group_median_y = {k: _median_f(v) for k, v in group_vals.items()}
    group_min_y = {k: min(v) if v else 0.0 for k, v in group_vals.items()}
    group_max_y = {k: max(v) if v else 0.0 for k, v in group_vals.items()}
    group_std_y = {k: _pstdev(v) for k, v in group_vals.items()}

    stage_counts: Dict[str, int] = {}
    for r in records:
        ph = str(r.get("platform_phase") or "")
        if ph:
            stage_counts[ph] = stage_counts.get(ph, 0) + 1

    y_max = max(all_y) if all_y else 0.0
    y_min = min(all_y) if all_y else 0.0
    y_mean = sum(all_y) / len(all_y) if all_y else 0.0
    y_median = _median_f(all_y)
    asc = sorted(group_mean_y.keys(), key=lambda x: group_mean_y[x])
    desc = list(reversed(asc))

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": val_field},
        "y_global": {"max": y_max, "min": y_min, "mean": y_mean, "median": y_median},
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "group_rank_by_mean_y_asc": asc,
        "group_rank_by_mean_y_desc": desc,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "stage_counts": stage_counts,
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。
    使用单一命名空间 dict 避免生成器表达式在 locals 中找不到变量的问题。
    """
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
    """从 QA_POOL 随机抽取 n_sample 道题，执行 solution_code 得到答案，构建 QA bundle。
    stem 决定随机种子，保证同一 stem 每次抽样结果一致。
    """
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

    fr = data.get("field_roles") or {}
    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or sm.get("visible_leader_class") or "")
    hw = str(sm.get("hidden_winner") or sm.get("hidden_efficiency_winner") or "")
    cat_f = str(fr.get("category_field") or "")
    grp_f = str(fr.get("group_by_field") or "")
    cats = sorted({str(r.get(cat_f)) for r in records if r.get(cat_f)})
    groups = sorted({str(r.get(grp_f)) for r in records if r.get(grp_f)})
    metrics = fr.get("metrics") or []

    desc = (
        f"Grouped bar chart ({THEME_SLUG}): {len(cats)} categories × {len(groups)} groups. "
        f"Metrics: {', '.join(str(m) for m in metrics)}. "
        f"Story roles: visible_leader={vl}, hidden_winner={hw}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Bar",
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
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (show-config-standardize)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    """B 变体：按 stem 确定性随机——legend 1~4 隐藏、dataZoom、active_controls。"""
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    n = len(lanes)
    if n < 2:
        legend_selected = {lane: True for lane in lanes}
        hidden: List[str] = []
    else:
        legend_selected = _random_legend_hide(lanes, rng)
        hidden = sorted([lane for lane, on in legend_selected.items() if not on])
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    start = rng.randint(0, 35)
    end = min(100, rng.randint(start + 30, 100))
    vis_pct = max(0, int(end) - int(start))

    metrics = list(fr.get("metrics") or [])
    for m in ["retained_hires_90d"]:
        if m not in metrics:
            metrics.append(m)
    if not metrics:
        metrics = ["value"]
    metric = rng.choice(metrics)
    band_choice = rng.choice(["all", "certificate", "conversion"])
    sort_choice = rng.choice(["class", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": start, "end": end, "visible_percent": vis_pct},
        "metric_field": metric,
        "active_controls": {
            "metric": metric,
            "pathways": band_choice,
            "sort": sort_choice,
        },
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

    # --- A variant (original) ---
    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）---
    pkg_path = resolve_default_bar_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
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

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        fp.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate bar_10 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="输出目录")
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils 布局 id，如 L01（与 --all-layouts 互斥时优先全部）")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="对 bar 布局池（layout_utils CHART_TEMPLATE_POOL['bar']）每个 id 各生成一套 HTML/JSON",
    )
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 bar 可用布局后退出")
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
        files = [args.data_path.resolve()]
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(data_dir.glob("*.json"))
        exp_seeds = package_expected_seed_count()
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed(\d+)\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != exp_seeds:
            print(
                f"[warn] {THEME_SLUG} seed 数据文件 {len(seed_files)} 个，与 package default_seed_count={exp_seeds} 不一致",
                file=sys.stderr,
            )

    if not files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    ok = 0
    total_jobs = len(files) * len(layout_ids)
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p, args.output_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print(
        json.dumps(
            {"ok": ok, "total_jobs": total_jobs, "files": len(files), "layouts": layout_ids, "output_dir": str(args.output_dir)},
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
