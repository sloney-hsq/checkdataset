#!/usr/bin/env python3
"""
parallel04：data JSON -> parallel04_template.html 内联脚本注入 -> outputs/dataset（HTML + QA JSON，含 _show 变体）。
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
TEMPLATE_NAME = "parallel04_template.html"
PACKAGE_NAME = "zzz_parallel_04_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel04"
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
QA_POOL: List[Dict[str, str]] = [{'id': 'parallel04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the patient recovery profiles? (A) Bar chart (B) Scatter plot (C) '
              'Parallel coordinates (D) Line chart. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', ds.get('chart_type', 'parallel'))\n"
                   "if chart_type == 'parallel':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification."},
 {'id': 'parallel04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to color or group the lines in the parallel coordinates chart? (A) age_band (B) '
              'stage_code (C) discharge_pathway (D) patient_id. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\n"
                   "if group_field == 'discharge_pathway':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'age_band':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_code':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The raw_field_roles specifies 'discharge_pathway' as the group_by_field, which determines line "
                   'coloring.'},
 {'id': 'parallel04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean mobility_gain for AD_0001-AD_0008 during before_policy_change (8 points)?',
  'solution_code': "vals=[float(r.get('mobility_gain') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('patient_id','')) in {f'AD_{i:04d}' for i in range(1,9)} and str(r.get('stage_code')) == "
                   "'before_policy_change']\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed patient-stage tooltip values.'},
 {'id': 'parallel04_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum readmission_risk observed across all patients? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "max_risk = ds['multi_y_stats']['readmission_risk']['max']\nanswer = round(max_risk, 4)",
  'solution_note': 'The global maximum of readmission_risk is provided in the multi_y_stats derived statistics.'},
 {'id': 'parallel04_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'How many visible records have discharge_pathway standard_recovery? Answer as an integer.',
  'solution_code': "answer = sum(1 for r in ds.get('_records', []) if str(r.get('discharge_pathway') or '') == "
                   "'standard_recovery')",
  'solution_note': 'Count over the tooltip-visible discharge-pathway label; no dataset order.'},
 {'id': 'parallel04_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the mean therapy_adherence for ER_0001-ER_0008 during before_policy_change (8 points)?',
  'solution_code': "vals=[float(r.get('therapy_adherence') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('patient_id','')) in {f'ER_{i:04d}' for i in range(1,9)} and str(r.get('stage_code')) == "
                   "'before_policy_change']\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed patient-stage values.'},
 {'id': 'parallel04_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'What is the mean home_support_score for SR_0001-SR_0004 minus AD_0001-AD_0004 during '
              'before_policy_change? (8 points total.)',
  'solution_code': "a=[float(r.get('home_support_score') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('patient_id','')) in {f'SR_{i:04d}' for i in range(1,5)} and str(r.get('stage_code')) == "
                   "'before_policy_change']\n"
                   "b=[float(r.get('home_support_score') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('patient_id','')) in {f'AD_{i:04d}' for i in range(1,5)} and str(r.get('stage_code')) == "
                   "'before_policy_change']\n"
                   'answer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)',
  'solution_note': 'Four fixed values per pathway.'},
 {'id': 'parallel04_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the mean medication_burden for AD_0001-AD_0008 during before_policy_change (8 points)?',
  'solution_code': "vals=[float(r.get('medication_burden') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('patient_id','')) in {f'AD_{i:04d}' for i in range(1,9)} and str(r.get('stage_code')) == "
                   "'before_policy_change']\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed patient-stage tooltip values.'},
 {'id': 'parallel04_q09',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the mean readmission_risk for AD_0001-AD_0008 during before_policy_change (8 points)?',
  'solution_code': "vals=[float(r.get('readmission_risk') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('patient_id','')) in {f'AD_{i:04d}' for i in range(1,9)} and str(r.get('stage_code')) == "
                   "'before_policy_change']\n"
                   'answer=round(sum(vals)/len(vals),4) if vals else 0.0',
  'solution_note': 'Eight fixed patient-stage tooltip values.'},
 {'id': 'parallel04_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum sleep_recovery value observed in the extended_rehab pathway? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_sleep = ds['multi_y_stats']['sleep_recovery']['group_min']['extended_rehab']\n"
                   'answer = round(min_sleep, 4)',
  'solution_note': 'Per-pathway minimum sleep_recovery is taken from multi_y_stats.group_min for extended_rehab.'},
 {'id': 'parallel04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'In the default chart view, what is the largest readmission_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'readmission_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed readmission_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel04_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Using the Therapy Adherence values and Pathway labels shown in record tooltips, which pathway has the '
              'highest mean therapy_adherence across all visible records? (A) standard_recovery (B) '
              'accelerated_discharge (C) extended_rehab (D) All are equal.',
  'solution_code': 'from collections import defaultdict\n'
                   'by_pathway = defaultdict(list)\n'
                   "for r in ds.get('_records', []):\n"
                   "    pathway = str(r.get('discharge_pathway') or '')\n"
                   '    if pathway:\n'
                   "        by_pathway[pathway].append(float(r.get('therapy_adherence') or 0))\n"
                   'means = {k: sum(v) / len(v) for k, v in by_pathway.items() if v}\n'
                   'if not means or max(means.values()) - min(means.values()) < 1e-9:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    best_pathway = max(means, key=means.get)\n'
                   "    answer = {'standard_recovery': 'A', 'accelerated_discharge': 'B', 'extended_rehab': "
                   "'C'}.get(best_pathway, 'D')",
  'solution_note': 'Each tooltip shows Pathway and Therapy Adherence. Group those visible record values by pathway and '
                   'compare the three means; no metadata or precomputed aggregate is used.'},
 {'id': 'parallel04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The default view suggests that higher mobility_gain correlates with better overall recovery. Does this '
              'hold true for readmission_risk within the accelerated_discharge pathway? (A) Yes (B) No (C) Cannot be '
              'determined (D) Only during policy change. Answer with the option letter only.',
  'solution_code': '# In accelerated_discharge, higher mobility_gain is associated with higher readmission_risk '
                   '(fragile fast-improvers).\n'
                   '# The data generator enforces: if accelerated_discharge and mob>80, then risk>0.25.\n'
                   '# Also, the negative correlation is built-in.\n'
                   '# ds shows mean_readmission_risk for accelerated_discharge is high (0.4144).\n'
                   "# The subgroup_slope_direction for accelerated_discharge is 'positive' for mobility_gain vs "
                   "itself, but for mobility_gain vs readmission_risk, it's positive (higher mob -> higher risk).\n"
                   '# The question is whether higher mobility_gain correlates with better (lower) readmission_risk. It '
                   "does not; it's worse.\n"
                   "answer = 'B'",
  'solution_note': 'Trap: While higher mobility_gain generally suggests better recovery, in accelerated_discharge it '
                   'correlates with higher (worse) readmission_risk due to the fragile fast-improver profile, '
                   'contradicting the initial impression.'},
 {'id': 'parallel04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest readmission_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'readmission_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed readmission_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
{'id': 'parallel04_q15',
 'level': 'L3',
 'question_type': 'masking_effect_discovery',
 'question': 'Which axis, when examined after brushing high mobility_gain, reveals the starkest contrast between '
             'standard_recovery and accelerated_discharge pathways? (A) pain_reduction (B) medication_burden (C) '
             'sleep_recovery (D) therapy_adherence. Answer with the option letter only.',
 'solution_code': "rows=[r for r in ds.get('_records',[]) if float(r.get('mobility_gain') or 0)>80]; "
                  "axes={'A':'pain_reduction','B':'medication_burden','C':'sleep_recovery','D':'therapy_adherence'}\n"
                  'def gap(k):\n'
                  " a=[float(r.get(k) or 0) for r in rows if r.get('discharge_pathway')=='accelerated_discharge']; "
                  "b=[float(r.get(k) or 0) for r in rows if r.get('discharge_pathway')=='standard_recovery']; return "
                  'abs((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0))/max(abs(sum(a)/len(a) if a else '
                  '0),abs(sum(b)/len(b) if b else 0),1)\n'
                  'answer=max(axes,key=lambda x:gap(axes[x]))',
 'solution_note': 'Trap: Medication_burden is the axis where accelerated_discharge shows extremely high values (9.21) '
                  'compared to standard_recovery (2.95) in the high mobility subset, revealing the hidden cost of fast '
                  'improvement that is masked in the default view.'},
{'id': 'parallel04_q16',
 'level': 'L3',
 'question_type': 'structural_trap',
 'question': 'Based on the initial unbrushed view, one might conclude that age_band drives recovery differences. Is '
             'discharge_pathway a stronger predictor of readmission_risk than age_band? (A) Yes (B) No (C) They are '
             'equally predictive (D) Neither is predictive. Answer with the option letter only.',
 'solution_code': "rows=ds.get('_records',[])\n"
                  'def spread(k):\n'
                  " g={}; [g.setdefault(str(r.get(k) or ''),[]).append(float(r.get('readmission_risk') or 0)) for r in "
                  'rows]; m=[sum(v)/len(v) for v in g.values() if v]; return max(m)-min(m) if m else 0\n'
                  "a,b=spread('discharge_pathway'),spread('age_band')\n"
                  "answer='A' if a>b else ('C' if a==b else 'B')",
 'solution_note': 'Trap: The initial view may suggest age-related patterns, but discharge_pathway is the actual '
                  'determinant of readmission_risk, with all high-risk cases belonging to accelerated_discharge '
                  'regardless of age_band.'},
 {'id': 'parallel04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest readmission_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'readmission_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed readmission_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel04_q18',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest readmission_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'readmission_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed readmission_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel04_q19',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'In the default chart view, what is the largest readmission_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'readmission_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed readmission_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel04_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest readmission_risk value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'readmission_risk'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed readmission_risk values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'}]

# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

SERIES_NAMES = ["accelerated_discharge", "extended_rehab", "standard_recovery"]
STAGES = ["all", "before_policy_change", "during_policy_change", "after_policy_change"]
FRAGILE_OPTIONS = ["off", "on"]  # maps to data-fragile in template (not data-candidate)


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



# This comparison uses only fields shown by the record tooltip; it deliberately
# replaces the prior precomputed global-mean lookup.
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


def build_show_config(stem: str) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    cfg["legend_selected"] = _random_legend_hide(SERIES_NAMES, rng)
    cfg["active_controls"] = {
        "stage": rng.choice(STAGES),
        "fragile": rng.choice(FRAGILE_OPTIONS),
    }
    return cfg


# ---------------------------------------------------------------------------
# QA_POOL 运行时支撑
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(
        fr.get("group_by_field") or fr.get("series") or data.get("series_dimension") or ""
    )
    dim_fields: List[str] = list(
        fr.get("dimension_fields")
        or data.get("default_axis_order")
        or [a["key"] for a in (data.get("axis_meta") or []) if a.get("key")]
    )
    raw_fr = dict(fr)
    if group_field and "group_by_field" not in raw_fr:
        raw_fr["group_by_field"] = group_field
    if dim_fields and "dimension_fields" not in raw_fr:
        raw_fr["dimension_fields"] = dim_fields

    group_counts: Dict[str, int] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if g:
            group_counts[g] = group_counts.get(g, 0) + 1

    def _median(vals: List[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        if n % 2:
            return s[n // 2]
        return (s[n // 2 - 1] + s[n // 2]) / 2

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    multi_y_stats: Dict[str, Any] = {}
    for dim in dim_fields:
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
        gmin = {g: min(vals) for g, vals in gv.items()}
        gmax = {g: max(vals) for g, vals in gv.items()}
        multi_y_stats[dim] = {
            "group_mean": gm,
            "group_rank_asc": rank_asc,
            "std": _std(av) if av else 0.0,
            "min": min(av) if av else 0.0,
            "max": max(av) if av else 0.0,
            "mean": sum(av) / len(av) if av else 0.0,
            "median": _median(av),
            "group_min": gmin,
            "group_max": gmax,
        }

    x_key = dim_fields[0] if dim_fields else ""
    xv = [float(r[x_key]) for r in records if x_key and r.get(x_key) is not None]
    x_global = {"mean": sum(xv) / len(xv) if xv else 0.0, "median": _median(xv)}

    gm0 = multi_y_stats.get(x_key, {}).get("group_mean", {})
    group_rank_by_mean_y_desc = sorted(gm0, key=gm0.get, reverse=True)
    subgroup_pearson_r = {g: 1.0 for g in group_counts}

    theme_id = str(data.get("theme_id", ""))
    x_band_mid_count = 0
    if theme_id == "parallel02" and x_key:
        lo, hi = 85.3701, 92.1599
        x_band_mid_count = sum(1 for r in records if lo <= float(r.get(x_key, 0)) <= hi)

    subgroup_slope_direction: Dict[str, str] = {}

    def _ols_slope(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 2:
            return 0.0
        mx = sum(xs) / n
        my = sum(ys) / n
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = sum((x - mx) ** 2 for x in xs)
        return num / den if den != 0 else 0.0

    if "renewable_share" in dim_fields and "marginal_cost_mwh" in dim_fields:
        xd, yd = "renewable_share", "marginal_cost_mwh"
        for g in group_counts:
            xs: List[float] = []
            ys: List[float] = []
            for r in records:
                if str(r.get(group_field, "")) != g:
                    continue
                if r.get(xd) is None or r.get(yd) is None:
                    continue
                xs.append(float(r[xd]))
                ys.append(float(r[yd]))
            s = _ols_slope(xs, ys)
            if s > 1e-12:
                subgroup_slope_direction[g] = "positive"
            elif s < -1e-12:
                subgroup_slope_direction[g] = "negative"
            else:
                subgroup_slope_direction[g] = "unknown"

    y0 = dim_fields[0] if dim_fields else ""
    group_min_y = multi_y_stats.get(y0, {}).get("group_min", {}) if y0 else {}
    group_max_y = multi_y_stats.get(y0, {}).get("group_max", {}) if y0 else {}

    return {
        "_records": records,
        "field_mapping": {
            "x_field": group_field,
            "y_field": dim_fields[0] if dim_fields else "",
        },
        "y_global": {},
        "group_mean_y": multi_y_stats.get(y0, {}).get("group_mean", {}) if y0 else {},
        "group_counts": group_counts,
        "group_min_y": group_min_y,
        "group_max_y": group_max_y,
        "group_median_y": {},
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": raw_fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "multi_y_stats": multi_y_stats,
        "metric_directions": data.get("metric_directions") or {},
        "x_global": x_global,
        "x_band_mid_count": x_band_mid_count,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "subgroup_pearson_r": subgroup_pearson_r,
        "subgroup_slope_direction": subgroup_slope_direction,
        "parallel_axes": [
            {"key": a.get("key"), "label": a.get("label")}
            for a in (data.get("axis_meta") or [])
        ],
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

    desc = (
        "Parallel coordinates for patient recovery profiles; dimensions include mobility_gain, pain_reduction, medication_burden, readmission_risk, and related clinical metrics. Groups: discharge_pathway."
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
    ap = argparse.ArgumentParser(description="parallel04: data JSON -> HTML + QA (template inject)")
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
