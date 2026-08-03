#!/usr/bin/env python3
"""
从 bar_05 数据 JSON 生成可交互 HTML（bar05_template.html）与配套 QA JSON。
输出命名：bar_05_seed01_L01.html / bar_05_seed01_L01.json
默认输出目录：本文件同级的 outputs/dataset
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
TEMPLATE_NAME = "bar05_template.html"
PACKAGE_RE = "zzz_bar_05_package_re.json"
PACKAGE_LEGACY = "zzz_bar_05_package.json"
CHART_TYPE = "bar"
THEME_SLUG = "bar_05"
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
QA_POOL: List[Dict[str, Any]] = [{'id': 'bar_05_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Line chart (B) Scatter plot (C) Bar chart (D) Pie chart. Answer '
              'with the option letter only.',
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
 {'id': 'bar_05_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis? (A) property_type_mix (B) neighborhood_id (C) regulation_phase '
              '(D) housing_units. Answer with the option letter only.',
  'solution_code': "x_field = ds['field_mapping']['x_field']\n"
                   "if x_field == 'neighborhood_id':\n"
                   "    answer = 'B'\n"
                   "elif x_field == 'property_type_mix':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'regulation_phase':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The x-axis encodes 'neighborhood_id' as per the field mapping in derived stats."},
 {'id': 'bar_05_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the 2 tower_block bars at Central_Quay, Harbor_Edge, what proportion are in post_regulation? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   "items = {'Central_Quay', 'Harbor_Edge'}\n"
                   "rows = [r for r in records if str(r.get('property_type_mix') or '') == 'tower_block' and "
                   "str(r.get('neighborhood_id') or '') in items]\n"
                   "answer = round(sum(1 for r in rows if str(r.get('regulation_phase') or '') == 'post_regulation') "
                   '/ len(rows), 4) if rows else 0.0',
  'solution_note': 'Use exactly the 2 named tower_block tooltip records and their regulation_phase labels.'},
 {'id': 'bar_05_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum complaint_count value among all bars in the chart? Answer as an integer.',
  'solution_code': "answer = int(round(ds['y_global']['max']))",
  'solution_note': "The global maximum complaint_count is precomputed in y_global['max']."},
 {'id': 'bar_05_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the minimum complaint_count observed in the senior_housing group? Answer as an integer.',
  'solution_code': "min_val = ds['group_min_y']['senior_housing']\nanswer = int(round(min_val))",
  'solution_note': 'The group_min_y dictionary provides the minimum complaint_count for each property type group.'},
 {'id': 'bar_05_q06',
  'level': 'L1',
  'question_type': 'count_or_existence',
  'question': 'How many distinct property_type_mix categories are present in the data? Answer as an integer.',
  'solution_code': "categories = ds['group_counts']\nanswer = len(categories)",
  'solution_note': 'The group_counts dictionary keys represent all distinct property_type_mix categories.'},
 {'id': 'bar_05_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "What is Central_Quay's complaint_count minus Harbor_Edge's complaint_count in the tower_block series? "
              'Answer as an integer.',
  'solution_code': "cq = next(r for r in ds.get('_records', []) if str(r.get('neighborhood_id') or '') == "
                   "'Central_Quay' and str(r.get('property_type_mix') or '') == 'tower_block')\n"
                   "he = next(r for r in ds.get('_records', []) if str(r.get('neighborhood_id') or '') == "
                   "'Harbor_Edge' and str(r.get('property_type_mix') or '') == 'tower_block')\n"
                   "answer = int(round(float(cq.get('complaint_count') or 0) - float(he.get('complaint_count') or "
                   '0)))',
  'solution_note': 'The question now states the subtraction direction and the code reads the two named tower_block '
                   'tooltip records.'},
 {'id': 'bar_05_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the complaint_count difference at Central_Quay between the garden_apartment and '
              'townhouse_cluster bars (garden_apartment minus townhouse_cluster)? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'def value(series):\n'
                   "    return next((float(r.get('complaint_count') or 0) for r in records if "
                   "str(r.get('neighborhood_id') or '') == 'Central_Quay' and str(r.get('property_type_mix') or '') "
                   '== series), 0.0)\n'
                   "answer = int(round(value('garden_apartment') - value('townhouse_cluster')))",
  'solution_note': 'Subtract the two named Central_Quay tooltip values.'},
 {'id': 'bar_05_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the complaint_count value for Central_Quay in the mixed_use_mid legend series? Answer as an '
              'integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "value = next((float(r.get('complaint_count') or 0) for r in records if "
                   "str(r.get('property_type_mix') or '') == 'mixed_use_mid' and str(r.get('neighborhood_id') or '') "
                   "== 'Central_Quay'), 0.0)\n"
                   'answer = int(round(value))',
  'solution_note': 'One tooltip value: Central_Quay in mixed_use_mid.'},
 {'id': 'bar_05_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "After clicking the 'High-rise / mixed-use' filter button, how many property type series remain "
              'visible in the chart? Answer as an integer.',
  'solution_code': "highrise = {'tower_block', 'courtyard_complex', 'mixed_use_high', 'mixed_use_mid'}\n"
                   "present = set(str(r.get('property_type_mix', '')) for r in ds['_records'] if "
                   "str(r.get('property_type_mix', '')) in highrise)\n"
                   'answer = len(present)',
  'solution_note': 'HIGHRISE_MIXED contains tower_block, courtyard_complex, mixed_use_high, mixed_use_mid; count '
                   'those present in the data.'},
 {'id': 'bar_05_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among tower_block, mixed_use_mid, senior_housing, and low_rise_walkup, which property type has the '
              'highest mean complaint_count? If there is a tie, choose the alphabetically earliest property type. '
              '(A) tower_block (B) mixed_use_mid (C) senior_housing (D) low_rise_walkup. Answer with the option '
              'letter only.',
  'solution_code': "choices = {'tower_block': 'A', 'mixed_use_mid': 'B', 'senior_housing': 'C', 'low_rise_walkup': "
                   "'D'}\n"
                   'values = {property_type: [] for property_type in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    property_type = str(r.get('property_type_mix') or '')\n"
                   '    if property_type in values:\n'
                   "        values[property_type].append(float(r.get('complaint_count') or 0))\n"
                   'means = {property_type: sum(rows) / len(rows) for property_type, rows in values.items() if '
                   'rows}\n'
                   'best = max(means.values())\n'
                   'leader = min(property_type for property_type, value in means.items() if value == best)\n'
                   'answer = choices[leader]',
  'solution_note': 'The code compares only the four named property types and has an explicit visible tie rule.'},
 {'id': 'bar_05_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Does the courtyard_complex group have a higher median complaint_count than garden_apartment? (A) Yes '
              '(B) No (C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "med_courtyard = ds['group_median_y']['courtyard_complex']\n"
                   "med_garden = ds['group_median_y']['garden_apartment']\n"
                   'if med_courtyard > med_garden:\n'
                   "    answer = 'A'\n"
                   'elif med_courtyard < med_garden:\n'
                   "    answer = 'B'\n"
                   'elif med_courtyard == med_garden:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare precomputed median values for the two property type groups.'},
 {'id': 'bar_05_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The chart title suggests that Central_Quay appears safe until normalized. Is Central_Quay the '
              'neighborhood with the highest complaint_count? (A) Yes (B) No (C) Cannot be determined (D) Only after '
              'normalization. Answer with the option letter only.',
  'solution_code': 'totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    n = str(r.get('neighborhood_id') or '')\n"
                   "    totals[n] = totals.get(n, 0.0) + float(r.get('complaint_count') or 0)\n"
                   "if not totals or 'Central_Quay' not in totals:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   '    top = max(totals.values())\n'
                   "    answer = 'A' if abs(totals['Central_Quay'] - top) < 1e-12 else 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'bar_05_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'After switching to complaints_per_100_units, does Harbor_Edge become the worst performer? (A) Yes (B) '
              'No (C) Cannot be determined (D) Only in certain phases. Answer with the option letter only.',
  'solution_code': 'totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    n = str(r.get('neighborhood_id') or '')\n"
                   "    totals[n] = totals.get(n, 0.0) + float(r.get('complaints_per_100_units') or 0)\n"
                   "if not totals or 'Harbor_Edge' not in totals:\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   '    worst = max(totals.values())\n'
                   "    answer = 'A' if abs(totals['Harbor_Edge'] - worst) < 1e-12 else 'B'",
  'solution_note': "Recomputed from ds['_records'] using the exact field, filter, aggregation, and option mapping "
                   'stated in the formal question.'},
 {'id': 'bar_05_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Among Central_Quay, Harbor_Edge, Northgate_District, and Westend_Plaza, which improves by the largest '
              'number of rank positions when neighborhoods are ranked from highest to lowest first by total '
              'complaint_count and then by total complaints_per_100_units? If tied, choose the alphabetically '
              'earliest neighborhood name. (A) Central_Quay (B) Harbor_Edge (C) Northgate_District (D) '
              'Westend_Plaza. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "choices={'Central_Quay':'A','Harbor_Edge':'B','Northgate_District':'C','Westend_Plaza':'D'}\n"
                   'raw={}; normalized={}\n'
                   'for r in rows:\n'
                   "    neighborhood=str(r.get('neighborhood_id') or '')\n"
                   "    raw[neighborhood]=raw.get(neighborhood,0.0)+float(r.get('complaint_count') or 0)\n"
                   '    '
                   "normalized[neighborhood]=normalized.get(neighborhood,0.0)+float(r.get('complaints_per_100_units') "
                   'or 0)\n'
                   'raw_rank={name:index for index,name in enumerate(sorted(raw,key=lambda '
                   'name:(-raw[name],name)),1)}\n'
                   'norm_rank={name:index for index,name in enumerate(sorted(normalized,key=lambda '
                   'name:(-normalized[name],name)),1)}\n'
                   'leader=min(choices,key=lambda name:(norm_rank[name]-raw_rank[name],name))\n'
                   'answer=choices[leader]',
  'solution_note': 'Defines the masking effect as the largest upward rank movement under the stated normalized '
                   'metric, with an explicit alphabetical tie break.'},
 {'id': 'bar_05_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "After switching to complaints_per_100_units, what is Central_Quay's rank when neighborhoods are "
              'ordered from highest to lowest total displayed value? (A) 1st (B) 2nd–5th (C) 6th–10th (D) 11th or '
              'lower. Answer with the option letter only.',
  'solution_code': 'totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    neighborhood = str(r.get('neighborhood_id') or '')\n"
                   '    totals[neighborhood] = totals.get(neighborhood, 0.0) + '
                   "float(r.get('complaints_per_100_units') or 0)\n"
                   'ranking = sorted(totals, key=lambda neighborhood: (-totals[neighborhood], neighborhood))\n'
                   "rank = ranking.index('Central_Quay') + 1\n"
                   'if rank == 1:\n'
                   "    answer = 'A'\n"
                   'elif rank <= 5:\n'
                   "    answer = 'B'\n"
                   'elif rank <= 10:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The rank ranges are now mutually exclusive and exhaustive, with the same total-by-neighborhood '
                   'ordering used by the visible sort.'},
 {'id': 'bar_05_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the displayed complaints_per_100_units value for Central_Quay in the tower_block series? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "row = next(r for r in ds.get('_records', []) if str(r.get('neighborhood_id') or '') == "
                   "'Central_Quay' and str(r.get('property_type_mix') or '') == 'tower_block')\n"
                   "answer = round(float(row.get('complaints_per_100_units') or 0), 4)",
  'solution_note': 'The question identifies one current tooltip bar and reads its displayed normalized metric; no '
                   'hidden sample record or hardcoded inputs are used.'},
 {'id': 'bar_05_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the housing_units count for Harbor_Edge as implied by its complaint intensity of 18.5 and '
              'complaint_count of 850? Answer as an integer.',
  'solution_code': '# From blueprint: Harbor_Edge has 850 complaints and 18.5 complaints_per_100_units.\n'
                   '# Formula: complaints_per_100_units = (complaint_count / housing_units) * 100\n'
                   '# So housing_units = (complaint_count * 100) / complaints_per_100_units\n'
                   'housing_units = (850 * 100) / 18.5\n'
                   'answer = int(round(housing_units))',
  'solution_note': 'Trap: The raw complaint_count of 850 seems low, but the small housing_units (~460) causes high '
                   'normalized intensity; this reveals the masking effect of absolute counts.'},
 {'id': 'bar_05_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does Harbor_Edge have a higher mean complaints_per_100_units than Central_Quay? (A) Yes (B) No (C) '
              'Only if tenant_response_rate is high (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "v={'Harbor_Edge':[],'Central_Quay':[]}\n"
                   "for r in ds.get('_records', []):\n"
                   " k=str(r.get('neighborhood_id') or '');\n"
                   " if k in v: v[k].append(float(r.get('complaints_per_100_units') or 0))\n"
                   "answer='A' if all(v.values()) and "
                   "sum(v['Harbor_Edge'])/len(v['Harbor_Edge'])>sum(v['Central_Quay'])/len(v['Central_Quay']) else "
                   "('B' if all(v.values()) else 'D')",
  'solution_note': "Recomputed only from ds['_records'] using visible fields and the scope stated in the question."},
 {'id': 'bar_05_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which visible interaction sequence in this chart lets a user compare complaints_per_100_units rather '
              'than complaint_count? (A) hover then zoom (B) switch metric then brush (C) click legend then pan (D) '
              'drag axis then select. Answer with the option letter only.',
  'solution_code': '# The fixed template exposes a metric switch containing complaints_per_100_units and an x-axis '
                   'brush control.\n'
                   "answer = 'B'",
  'solution_note': 'This is a fixed-template interaction-capability question: the template visibly supplies the '
                   'metric switch and brush, so B is the direct reference answer.'}]
def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_bar_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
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
    """QA_POOL solution_code context for bar_05 (property_type_mix × neighborhood_id, complaint_count)."""
    fr = data.get("field_roles") or {}
    gb = str(fr.get("group_by_field") or "property_type_mix")
    y_key = str(fr.get("value_field") or "complaint_count")
    stage_key = "regulation_phase"

    groups: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}

    for r in records:
        g = str(r.get(gb, "") or "")
        y = float(r.get(y_key) or 0)
        all_y.append(y)
        if g:
            groups.setdefault(g, []).append(y)
        sv = str(r.get(stage_key, "") or "")
        if sv:
            stage_counts[sv] = stage_counts.get(sv, 0) + 1

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(vals: List[float]) -> float:
        if not vals:
            return 0.0
        m = sum(vals) / len(vals)
        return (sum((x - m) ** 2 for x in vals) / len(vals)) ** 0.5

    def _percentile(vals: List[float], pct: float) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        if n == 1:
            return float(s[0])
        pos = (pct / 100.0) * (n - 1)
        lo = int(pos)
        hi = min(lo + 1, n - 1)
        if lo == hi:
            return float(s[lo])
        w = pos - lo
        return float(s[lo] + (s[hi] - s[lo]) * w)

    group_mean_y = {k: sum(v) / len(v) for k, v in groups.items()}
    group_counts = {k: len(v) for k, v in groups.items()}
    group_median_y = {k: _median(v) for k, v in groups.items()}
    group_min_y = {k: min(v) for k, v in groups.items()}
    group_max_y = {k: max(v) for k, v in groups.items()}
    group_std_y = {k: _std(v) for k, v in groups.items()}

    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": sum(all_y) / len(all_y) if all_y else 0.0,
        "median": _median(all_y),
        "p90": _percentile(all_y, 90.0),
    }

    cat_f = str(fr.get("category_field") or "neighborhood_id")
    vf = str(fr.get("value_field") or "complaint_count")

    nh_totals: Dict[str, float] = {}
    nh_units_peak: Dict[str, float] = {}
    for r in records:
        nid = str(r.get(cat_f, "") or "")
        if not nid:
            continue
        nh_totals[nid] = nh_totals.get(nid, 0.0) + float(r.get(y_key) or 0)
        hu = float(r.get("housing_units") or 0)
        if hu > nh_units_peak.get(nid, 0.0):
            nh_units_peak[nid] = hu

    nh_cp100: Dict[str, float] = {}
    for nid, tot in nh_totals.items():
        u = nh_units_peak.get(nid, 0.0)
        nh_cp100[nid] = (tot / u * 100.0) if u > 0 else 0.0

    return {
        "neighborhood_total_complaints": nh_totals,
        "neighborhood_complaints_per_100": nh_cp100,
        "_records": records,
        "field_mapping": {"x_field": cat_f, "y_field": vf},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_std_y": group_std_y,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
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

    sm = data.get("story_metadata") or {}
    vl = str(sm.get("visible_leader") or "")
    hw = str(sm.get("hidden_winner") or "")
    desc = (
        f"Housing complaint bar chart: neighborhood × property_type_mix ({len(records)} records). "
        f"Metrics: complaint_count, complaints_per_100_units; regulation_phase. "
        f"Story: raw-count leader={vl}, exposure-adjusted focus={hw}."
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
    """Hide 1~5 series randomly. Legend key count unchanged (per show-config-standardize)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "property_type_mix")
    lanes = sorted({str(r.get(gf)) for r in records if r.get(gf)})
    n = len(lanes)
    if n < 2:
        legend_selected = {lane: True for lane in lanes}
        hidden: List[str] = []
    else:
        legend_selected = _random_legend_hide(lanes, rng)
        hidden = sorted([lane for lane, on in legend_selected.items() if not on])
    visible = sorted([lane for lane, on in legend_selected.items() if on])

    # data_zoom: start in [0,35], end in [start+30, 100] (integers, ≥30% window)
    vis_pct = rng.randint(15, 100)
    start = rng.randint(0, 100 - vis_pct)
    end = start + vis_pct

    metric = rng.choice(["complaint_count", "complaints_per_100_units"])
    band_choice = rng.choice(["all", "highrise_mixed", "lowrise_garden"])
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

    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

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
    ap = argparse.ArgumentParser(description="Generate bar_05 HTML + QA JSON into outputs/dataset")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="输出目录")
    ap.add_argument("--layout", type=str, default="L01", help="layout id")
    ap.add_argument("--all-layouts", action="store_true", help="对 bar 布局池每个 id 各生成一套")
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
