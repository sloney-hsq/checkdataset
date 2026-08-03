#!/usr/bin/env python3
"""
从 bar 数据 JSON 生成可交互 HTML（bar08_template.html）与配套 QA JSON。
输出命名对齐 AAA_Demo_Large/scatter：bar_08_seed01_L01.html / bar_08_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
数据条数与 bar_08_data_generator / package（默认 zzz_bar_08_package_re.json）的 default_seed_count（10 条 seed）一致。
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
TEMPLATE_NAME = "bar08_template.html"
PACKAGE_RE = "zzz_bar_08_package_re.json"
PACKAGE_LEGACY = "zzz_bar_08_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_08"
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
QA_POOL: List[Dict[str, Any]] = [{'id': 'bar_08_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed in the visualization? (A) Line chart (B) Scatter plot (C) Bar chart (D) '
              'Pie chart. Answer with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'bar':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'bar' in the package specification."},
 {'id': 'bar_08_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) applicant_channel (B) approved_loans (C) '
              'branch_name (D) fraud_flags_per_1000_approvals. Answer with the option letter only.',
  'solution_code': "x_field = ds['field_mapping']['x_field']\n"
                   "if x_field == 'branch_name':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'applicant_channel':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'approved_loans':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'branch_name' as per the field mapping in derived stats."},
 {'id': 'bar_08_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'How many applicant-channel series appear in the chart legend (one per channel)? (A) 6 (B) 7 (C) 8 (D) '
              '9. Answer with the option letter only.',
  'solution_code': "n = len(ds.get('group_mean_y') or {})\n"
                   'if n <= 6:\n'
                   "    answer = 'A'\n"
                   'elif n == 7:\n'
                   "    answer = 'B'\n"
                   'elif n == 8:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Eight channels in package; group_mean_y has one entry per channel series.'},
 {'id': 'bar_08_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'With the Approved loans metric active, for the legend series labeled agent assisted only, what is the '
              'mean of the bar values at these six branches on the category axis: Branch_A, Branch_B, Branch_C, '
              'Branch_D, Branch_E, and Branch_F?',
  'solution_code': 'import statistics\n'
                   "val_f = 'approved_loans'\n"
                   "chan = 'agent_assisted'\n"
                   "branches = ['Branch_A', 'Branch_B', 'Branch_C', 'Branch_D', 'Branch_E', 'Branch_F']\n"
                   'vals = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('applicant_channel')) == chan and str(r.get('branch_name')) in branches:\n"
                   '        vals.append(float(r.get(val_f) or 0))\n'
                   'answer = round(statistics.mean(vals), 4) if vals else 0.0',
  'solution_note': 'Mean of approved_loans for agent_assisted at the six named branches only.'},
 {'id': 'bar_08_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': "What is the maximum approved_loans value observed in the 'agent_assisted' channel? Answer as an "
              'integer.',
  'solution_code': "max_val = ds['group_max_y']['agent_assisted']\nanswer = int(round(max_val))",
  'solution_note': 'The group_max_y statistic provides the maximum approved_loans per channel.'},
 {'id': 'bar_08_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': "What is the rank of 'web_self' channel by mean approved_loans in ascending order (1 = lowest)? Answer "
              'as an integer.',
  'solution_code': "rank = ds['group_rank_by_mean_y_asc']['web_self']\nanswer = int(rank)",
  'solution_note': "The ascending rank list shows 'web_self' is first, so rank is 1."},
 {'id': 'bar_08_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'After switching the metric to fraud_flags_per_1000_approvals, what is the value for Branch_EastMarket '
              'in the assisted_digital channel? Assume it is among the top-2 highest. Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': 'records = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('branch_name') == 'Branch_EastMarket' and r.get('applicant_channel') == "
                   "'assisted_digital':\n"
                   '        records.append(r)\n'
                   'if records:\n'
                   "    val = records[0].get('fraud_flags_per_1000_approvals', 0)\n"
                   '    answer = round(float(val), 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Retrieve the fraud rate for the specific branch-channel combination from raw records.'},
 {'id': 'bar_08_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the approved_loans value for Branch_A in the mobile_app legend series? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('approved_loans') or 0) for r in records if "
                   "str(r.get('applicant_channel') or '') == 'mobile_app' and str(r.get('branch_name') or '') == "
                   "'Branch_A'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Branch_A in mobile_app.'},
 {'id': 'bar_08_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "In the 'walk_in' channel, what is the minimum approved_loans value? Answer as an integer.",
  'solution_code': "min_val = ds['group_min_y']['walk_in']\nanswer = int(round(min_val))",
  'solution_note': 'The group_min_y statistic gives the smallest approved_loans in each channel.'},
 {'id': 'bar_08_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the approved_loans value for Branch_A in the partner_referral legend series? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('approved_loans') or 0) for r in records if "
                   "str(r.get('applicant_channel') or '') == 'partner_referral' and str(r.get('branch_name') or '') == "
                   "'Branch_A'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Branch_A in partner_referral.'},
 {'id': 'bar_08_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among partner_referral, walk_in, mobile_app, and agent_assisted, which applicant channel has the '
              'highest mean approved_loans? (A) partner_referral (B) walk_in (C) mobile_app (D) agent_assisted. Answer '
              'with the option letter only.',
  'solution_code': "choices={'partner_referral':'A','walk_in':'B','mobile_app':'C','agent_assisted':'D'}\n"
                   'values={k:[] for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('applicant_channel') or '')\n"
                   "    if k in values: values[k].append(float(x.get('approved_loans') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in values.items() if v}\n'
                   'answer=choices[max(means,key=means.get)]',
  'solution_note': 'Compare only the four named channels.'},
 {'id': 'bar_08_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Does the 'kiosk' channel have a higher mean approved_loans than the 'assisted_digital' channel? (A) Yes "
              '(B) No (C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "kiosk_mean = ds['group_mean_y']['kiosk']\n"
                   "digital_mean = ds['group_mean_y']['assisted_digital']\n"
                   'if kiosk_mean > digital_mean:\n'
                   "    answer = 'A'\n"
                   'elif kiosk_mean < digital_mean:\n'
                   "    answer = 'B'\n"
                   'elif kiosk_mean == digital_mean:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Directly compare the precomputed mean values for the two channels.'},
 {'id': 'bar_08_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Based on the default view (approved_loans), Branch_EastMarket appears to be a top performer. Does this '
              'remain true when evaluating by fraud risk in the assisted_digital channel? (A) Yes (B) No (C) Cannot be '
              'determined (D) Only in pre_vendor phase. Answer with the option letter only.',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('applicant_channel')) == "
                   "'assisted_digital']\n"
                   "risks = {str(r.get('branch_name')): float(r.get('fraud_flags_per_1000_approvals') or 0) for r in "
                   'rows}\n'
                   "if 'Branch_EastMarket' not in risks or not risks:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'A' if abs(risks['Branch_EastMarket'] - min(risks.values())) < 1e-12 else 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'bar_08_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "For either of the two branches with highest total approved_loans, is any channel's "
              "fraud_flags_per_1000_approvals strictly above that branch's mean channel fraud rate? (A) Yes (B) No (C) "
              'Data is insufficient (D) All channel rates are equal. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   'totals={}\n'
                   "for x in rows: totals[str(x.get('branch_name') or '')]=totals.get(str(x.get('branch_name') or "
                   "''),0)+float(x.get('approved_loans') or 0)\n"
                   'top=sorted(totals,key=lambda k:(-totals[k],k))[:2]\n'
                   "if len(top)!=2: answer='C'\n"
                   'else:\n'
                   '    comparisons=[]\n'
                   '    for branch in top:\n'
                   "        vals=[float(x.get('fraud_flags_per_1000_approvals') or 0) for x in rows if "
                   "str(x.get('branch_name') or '')==branch]\n"
                   '        if not vals: comparisons=[]; break\n'
                   '        comparisons.append(max(vals)-sum(vals)/len(vals))\n'
                   "    if not comparisons: answer='C'\n"
                   "    elif any(v>1e-12 for v in comparisons): answer='A'\n"
                   "    elif all(abs(v)<1e-12 for v in comparisons): answer='D'\n"
                   "    else: answer='B'",
  'solution_note': 'The former vague concentration claim is replaced by the exact stated within-branch comparison.'},
 {'id': 'bar_08_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Which listed branch has the lowest mean fraud_flags_per_1000_approvals across all applicant channels? '
              'If tied, choose the alphabetically earliest branch. (A) Branch_Riverside (B) Branch_Northgate (C) '
              'Branch_Central (D) Branch_EastMarket. Answer with the option letter only.',
  'solution_code': "choices={'Branch_Riverside':'A','Branch_Northgate':'B','Branch_Central':'C','Branch_EastMarket':'D'}\n"
                   'values={k:[] for k in choices}\n'
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('branch_name') or '')\n"
                   "    if k in values: values[k].append(float(x.get('fraud_flags_per_1000_approvals') or 0))\n"
                   'means={k:sum(v)/len(v) for k,v in values.items() if v}\n'
                   'low=min(means.values()); leader=min(k for k,v in means.items() if abs(v-low)<1e-12)\n'
                   'answer=choices[leader]',
  'solution_note': 'The question now uses all applicant channels, matching the shared QA bundle for normal and show '
                   'variants.'},
 {'id': 'bar_08_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Among walk_in, mobile_app, assisted_digital, and web_self, which applicant channel has the highest '
              'observed fraud_flags_per_1000_approvals value? (A) walk_in (B) mobile_app (C) assisted_digital (D) '
              'web_self. Answer with the option letter only.',
  'solution_code': "choices={'walk_in':'A','mobile_app':'B','assisted_digital':'C','web_self':'D'}\n"
                   "maxima={k:float('-inf') for k in choices}\n"
                   "for x in ds.get('_records',[]):\n"
                   "    k=str(x.get('applicant_channel') or '')\n"
                   "    if k in maxima: maxima[k]=max(maxima[k],float(x.get('fraud_flags_per_1000_approvals') or 0))\n"
                   'answer=choices[max(maxima,key=maxima.get)]',
  'solution_note': 'The hidden narrative is removed; the answer comes from a visible metric and named channels.'},
 {'id': 'bar_08_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the fraud_flags_per_1000_approvals value for Branch_Central in the assisted_digital channel? '
              '(It should be below 20.) Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'records = []\n'
                   "for r in ds.get('_records', []):\n"
                   "    if r.get('branch_name') == 'Branch_Central' and r.get('applicant_channel') == "
                   "'assisted_digital':\n"
                   '        records.append(r)\n'
                   'if records:\n'
                   "    val = records[0].get('fraud_flags_per_1000_approvals', 0)\n"
                   '    answer = round(float(val), 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Trap: While Branch_EastMarket spikes in fraud, Branch_Central maintains low risk (<20) in the same '
                   'channel — the hidden winner contrast.'},
 {'id': 'bar_08_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'How many vendor phases are present in the data? Answer as an integer.',
  'solution_code': "phases = ds['stage_counts']\nanswer = len(phases)",
  'solution_note': 'Trap: The timeline includes three phases (pre_vendor, vendor_launch, post_vendor), and the fraud '
                   'spike occurs only post-vendor for specific branches.'},
 {'id': 'bar_08_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'At Branch_EastMarket, which set of applicant channels ties for the highest observed '
              'fraud_flags_per_1000_approvals? (A) A set other than the two named below (B) Only assisted_digital (C) '
              'Only walk_in and phone_in (D) Data unavailable. Answer with the option letter only.',
  'solution_code': "rates={str(x.get('applicant_channel') or ''):float(x.get('fraud_flags_per_1000_approvals') or 0) "
                   "for x in ds.get('_records',[]) if str(x.get('branch_name') or '')=='Branch_EastMarket'}\n"
                   "if not rates: answer='D'\n"
                   'else:\n'
                   '    peak=max(rates.values()); leaders={k for k,v in rates.items() if abs(v-peak)<1e-12}\n'
                   "    answer='B' if leaders=={'assisted_digital'} else ('C' if leaders=={'walk_in','phone_in'} else "
                   "'A')",
  'solution_note': 'This asks the visible maximum set rather than using an undefined fraud-issue threshold.'},
 {'id': 'bar_08_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Switching from approved_loans to fraud_flags_per_1000_approvals causes which reversal? (A) '
              'Branch_Central becomes highest volume (B) Branch_EastMarket shifts from top performer to highest risk '
              '(C) All branches show increased fraud (D) No ranking change occurs. Answer with the option letter only.',
  'solution_code': 'volume, risk = {}, {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    branch = str(r.get('branch_name') or '')\n"
                   "    volume[branch] = volume.get(branch, 0.0) + float(r.get('approved_loans') or 0)\n"
                   "    risk[branch] = max(risk.get(branch, float('-inf')), "
                   "float(r.get('fraud_flags_per_1000_approvals') or 0))\n"
                   "volume_top = sorted(volume, key=lambda k: (-volume[k], k))[0] if volume else ''\n"
                   "risk_top = sorted(risk, key=lambda k: (-risk[k], k))[0] if risk else ''\n"
                   "answer = 'B' if volume_top == 'Branch_EastMarket' and risk_top == 'Branch_EastMarket' else 'D'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    """与 bar_08_data_generator 一致：优先 *_package_re.json，否则旧文件名。"""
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
    """bar_08_seed01.json + L01 -> bar_08_seed01_L01（与 scatter_seed01_L01 同构）。"""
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
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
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
    sorted_groups = sorted(group_mean_y.keys(), key=lambda x: group_mean_y[x])
    group_rank_by_mean_y_asc = {g: i + 1 for i, g in enumerate(sorted_groups)}

    phase_keys = sorted({k for r in records for k in r if isinstance(k, str) and k.endswith("_phase")})
    stage_field = ("vendor_phase" if "vendor_phase" in phase_keys else phase_keys[0]) if phase_keys else "vendor_phase"
    stage_counts: Dict[str, int] = {}
    for r in records:
        ph = str(r.get(stage_field) or "")
        if ph:
            stage_counts[ph] = stage_counts.get(ph, 0) + 1

    y_max = max(all_y) if all_y else 0.0
    y_min = min(all_y) if all_y else 0.0
    y_mean = sum(all_y) / len(all_y) if all_y else 0.0
    y_median = _median_f(all_y)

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
        "group_rank_by_mean_y_asc": group_rank_by_mean_y_asc,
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
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")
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
            "drag_node",
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend key count unchanged (same as series count)."""
    if not names:
        return {}
    n = len(names)
    if n < 2:
        return {nm: True for nm in names}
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
    legend_selected = _random_legend_hide(lanes, rng)
    hidden = sorted([lane for lane, on in legend_selected.items() if not on])
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    # Bar 主题含 x 轴 slider/inside dataZoom — 有则输出整数 start/end
    start = rng.randint(0, 35)
    end = min(100, rng.randint(start + 30, 100))
    vis_pct = max(0, int(end) - int(start))

    metrics = list(fr.get("metrics") or [])
    if not metrics:
        metrics = ["approved_loans", "fraud_flags_per_1000_approvals"]
    metric = rng.choice(metrics)
    band_choice = rng.choice(["all", "assisted_only", "excluding_assisted"])
    sort_choice = rng.choice(["class", "value_desc"])

    return {
        "legend_selected": legend_selected,
        "visible_series": visible,
        "hidden_series": hidden,
        "data_zoom": {"start": start, "end": end, "visible_percent": vis_pct},
        "metric_field": metric,
        "active_controls": {
            "metric": metric,
            "bands": band_choice,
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
    ap = argparse.ArgumentParser(description="Generate bar_08 HTML + QA JSON into outputs/dataset")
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
