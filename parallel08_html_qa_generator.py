#!/usr/bin/env python3
"""
parallel08：data JSON -> parallel08_template.html 内联脚本注入 -> outputs/dataset（HTML + QA JSON，含 _show 变体）。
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
TEMPLATE_NAME = "parallel08_template.html"
PACKAGE_NAME = "zzz_parallel_08_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel08"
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
QA_POOL: List[Dict[str, str]] = [{'id': 'parallel08_q01',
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
 {'id': 'parallel08_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'How are different treatment protocols visually distinguished in the chart? (A) By position along the '
              'x-axis  (B) By color encoding  (C) By line thickness  (D) By marker shape. Answer with the option '
              'letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group_by_field']\n"
                   "if group_field == 'treatment_protocol':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'In parallel coordinates, categorical groups like treatment_protocol are typically encoded by '
                   'color.'},
 {'id': 'parallel08_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the mean yield_index over the first six table rows (skip rows where yield_index is missing)?',
  'solution_code': 'ys = []\n'
                   "for r in ds.get('_records', [])[:6]:\n"
                   "    if r.get('yield_index') is None:\n"
                   '        continue\n'
                   "    ys.append(float(r['yield_index']))\n"
                   'answer = round(sum(ys) / len(ys), 4) if ys else 0.0',
  'solution_note': 'Mean over up to six named row positions (first six rows) fits the 6–8 point rule; uses embedded '
                   'table order.'},
 {'id': 'parallel08_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum yield_index value observed in the alpha treatment group? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "max_val = ds['group_max_y']['alpha']\nanswer = round(max_val, 4)",
  'solution_note': 'The group_max_y dictionary contains the maximum yield_index for each treatment group.'},
 {'id': 'parallel08_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among the first 10 table rows, does the alphabetically smallest group label appear strictly more than '
              'half the time? (A) Yes (B) No.',
  'solution_code': "gf = str((ds.get('raw_field_roles') or {}).get('group_by_field') or 'treatment_protocol')\n"
                   "labels = sorted({str(r.get(gf)) for r in ds.get('_records', []) if gf and r.get(gf) is not None "
                   'and str(r.get(gf)).strip()})\n'
                   "g0 = labels[0] if labels else ''\n"
                   "recs = ds.get('_records', [])[:10]\n"
                   'if not recs or not g0:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   '    hit = sum(1 for r in recs if str(r.get(gf)) == g0)\n'
                   "    answer = 'A' if hit > len(recs) / 2 else 'B'",
  'solution_note': 'Visual-friendly MCQ: majority check for smallest label in first 10 rows.'},
 {'id': 'parallel08_q06',
 'level': 'L1',
 'question_type': 'rank_query',
 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel08_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'During before_water_cut, what is the mean heat_tolerance for gamma PT_G_0001-0004 minus alpha '
              'PT_A_0001-0004? (8 points total.)',
  'solution_code': "a=[float(r['heat_tolerance']) for r in ds.get('_records',[]) if str(r.get('plot_treatment_id')) in "
                   "{f'PT_G_{i:04d}' for i in range(1,5)} and r.get('stage_code')=='before_water_cut']\n"
                   "b=[float(r['heat_tolerance']) for r in ds.get('_records',[]) if str(r.get('plot_treatment_id')) in "
                   "{f'PT_A_{i:04d}' for i in range(1,5)} and r.get('stage_code')=='before_water_cut']\n"
                   'answer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)',
  'solution_note': 'Four fixed plots per treatment.'},
 {'id': 'parallel08_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'How many records have irrigation_range between 40 and 60 inclusive? Answer as an integer.',
  'solution_code': "records = ds.get('_records', [])\n"
                   "count = sum(1 for r in records if 40 <= r['irrigation_range'] <= 60)\n"
                   'answer = count',
  'solution_note': 'We count records where irrigation_range falls within the critical 40-60 window mentioned in the '
                   'story metadata.'},
 {'id': 'parallel08_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the minimum harvest_variability value observed in the gamma treatment group? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_val = min(r['harvest_variability'] for r in ds.get('_records', []) if r['treatment_protocol'] "
                   "== 'gamma')\n"
                   'answer = round(min_val, 4)',
  'solution_note': 'Gamma is known to have low harvest_variability; we find the minimum value among its records.'},
 {'id': 'parallel08_q10',
 'level': 'L2',
 'question_type': 'pattern_synthesis',
 'question': 'What is the maximum visible primary plotted value in this parallel-coordinates chart? Answer as a '
             'decimal rounded to 4 places (e.g. 0.1234).',
 'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
 'solution_note': 'Read the visible primary-metric extreme; this is an extremum question.'},
 {'id': 'parallel08_q11',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'When comparing root_depth and nutrient_uptake, which treatment shows the strongest positive association '
              'in the aggregate view? (A) alpha  (B) beta  (C) gamma  (D) delta. Answer with the option letter only.',
  'solution_code': "root_rank = ds['multi_y_stats']['root_depth']['group_rank_asc']\n"
                   "nutrient_rank = ds['multi_y_stats']['nutrient_uptake']['group_rank_asc']\n"
                   '# Both metrics higher is better, so top rank is last in asc list\n'
                   "if root_rank[-1] == 'alpha' and nutrient_rank[-1] == 'alpha':\n"
                   "    answer = 'A'\n"
                   "elif root_rank[-1] == 'beta' and nutrient_rank[-1] == 'beta':\n"
                   "    answer = 'B'\n"
                   "elif root_rank[-1] == 'gamma' and nutrient_rank[-1] == 'gamma':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Alpha leads both root_depth and nutrient_uptake in the aggregate view, showing the strongest '
                   'positive association.'},
 {'id': 'parallel08_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which soil class has the highest count of records? (A) sandy_loam  (B) clay_loam  (C) silt_loam  (D) '
              'loamy_sand. Answer with the option letter only.',
  'solution_code': "stage_counts = ds['stage_counts']\n"
                   'max_soil = max(stage_counts, key=stage_counts.get)\n'
                   "if max_soil == 'clay_loam':\n"
                   "    answer = 'B'\n"
                   "elif max_soil == 'sandy_loam':\n"
                   "    answer = 'A'\n"
                   "elif max_soil == 'silt_loam':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'The stage_counts dictionary shows clay_loam has the highest record count (126).'},
 {'id': 'parallel08_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest heat_tolerance value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'heat_tolerance'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed heat_tolerance values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel08_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the treatment that ranks first in yield_index also rank first in drought_resistance_score in the '
              'full dataset? (A) Yes  (B) No  (C) They are the same treatment  (D) Rankings are identical. Answer with '
              'the option letter only.',
  'solution_code': "yield_rank_desc = ds['group_rank_by_mean_y_desc']\n"
                   "drought_stats = ds['multi_y_stats']['drought_resistance_score']\n"
                   "drought_rank_asc = drought_stats['group_rank_asc']\n"
                   '# yield_rank_desc[0] is top yield, drought_rank_asc[-1] is top drought\n'
                   'if yield_rank_desc[0] == drought_rank_asc[-1]:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Alpha ranks first in yield_index but gamma ranks first in drought_resistance_score, showing '
                   'a reversal.'},
 {'id': 'parallel08_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'In the default chart view, what is the largest heat_tolerance value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'heat_tolerance'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed heat_tolerance values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel08_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which statement is true about harvest_variability? (A) Alpha has the lowest mean harvest_variability '
              'overall  (B) Gamma has the highest mean harvest_variability in clay_loam  (C) Gamma has the lowest mean '
              'harvest_variability overall  (D) All treatments have similar harvest_variability. Answer with the '
              'option letter only.',
  'solution_code': "hv_stats = ds['multi_y_stats']['harvest_variability']\n"
                   "gamma_mean = hv_stats['group_mean']['gamma']\n"
                   "alpha_mean = hv_stats['group_mean']['alpha']\n"
                   '# Gamma has the lowest mean harvest_variability overall\n'
                   "if gamma_mean < alpha_mean and gamma_mean == min(hv_stats['group_mean'].values()):\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: Alpha appears strong in aggregate but actually has the highest (worst) harvest_variability, '
                   'while gamma has the lowest (best).'},
 {'id': 'parallel08_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest heat_tolerance value shown in a data-point tooltip? '
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'heat_tolerance'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed heat_tolerance values; no metadata, '
                   'hidden flag, internal ID, or implicit ordering is used.'},
 {'id': 'parallel08_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the mean yield_index for gamma plots PT_G_0001 through PT_G_0008 during before_water_cut (8 '
              'points)?',
  'solution_code': "v=[float(r['yield_index']) for r in ds.get('_records',[]) if str(r.get('plot_treatment_id')) in "
                   "{f'PT_G_{i:04d}' for i in range(1,9)} and r.get('stage_code')=='before_water_cut']\n"
                   'answer=round(sum(v)/len(v),4) if v else 0.0',
  'solution_note': 'Eight fixed gamma plot-stage values.'},
 {'id': 'parallel08_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the visible_leader_treatment (alpha) also the leader in lodging_resistance? (A) Yes  (B) No  (C) It '
              'ties with gamma  (D) It depends on the stage. Answer with the option letter only.',
  'solution_code': "means = (ds.get('multi_y_stats') or {}).get('lodging_resistance', {}).get('group_mean', {})\n"
                   "if not means or 'alpha' not in means:\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   '    maximum = max(means.values())\n'
                   '    leaders = [group for group, value in means.items() if abs(value - maximum) < 1e-12]\n'
                   "    answer = 'A' if leaders == ['alpha'] else ('C' if 'alpha' in leaders and 'gamma' in leaders "
                   "else 'B')",
  'solution_note': 'Trap: Alpha is the visible leader in yield but has the lowest (worst) lodging_resistance, while '
                   'gamma leads in this metric.'},
 {'id': 'parallel08_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which treatment has the highest mean water_use? (A) alpha  (B) beta  (C) delta  (D) epsilon. Answer '
              'with the option letter only.',
  'solution_code': "water_stats = ds['multi_y_stats']['water_use']\n"
                   "group_means = water_stats['group_mean']\n"
                   'top_treatment = max(group_means, key=group_means.get)\n'
                   "if top_treatment == 'delta':\n"
                   "    answer = 'C'\n"
                   "elif top_treatment == 'alpha':\n"
                   "    answer = 'A'\n"
                   "elif top_treatment == 'beta':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Trap: Although alpha appears efficient in some dimensions, delta actually has the highest (worst) '
                   'water_use, contradicting initial impressions.'}]


# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

DEFAULT_SERIES_NAMES = ["alpha", "beta", "gamma", "delta", "epsilon"]
# QA_POOL 与 package 约定的数值轴；与 dimension_fields 求并集写入 multi_y_stats，避免字段列表缺失时 KeyError
PARALLEL08_MULTI_Y_DIMS: Tuple[str, ...] = (
    "yield_index",
    "water_use",
    "disease_pressure",
    "root_depth",
    "nutrient_uptake",
    "heat_tolerance",
    "harvest_variability",
    "irrigation_range",
    "drought_resistance_score",
    "lodging_resistance",
)
STAGES = ["all", "before_water_cut", "during_water_cut", "after_water_cut"]
CANDIDATES = ["off", "on"]
# Parallel 无 dataZoom：build_show_config 不得写入 data_zoom（show-config-standardize）
CONTROL_OPTIONS: Dict[str, List[str]] = {
    "stage": STAGES,
    "candidate": CANDIDATES,
}

# Substrings / labels that parallel08_template.html `in_context_click` can match (toolbar + clear brush).
IN_CONTEXT_CLICK_NAMES = [
    "all stages",
    "before water cut",
    "during water cut",
    "after water cut",
    "all lines",
    "hidden resilience",
    "profile highlight only",
    "clear brush",
]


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
    group_field = str(fr.get("group_by_field") or "")
    deduced: List[str] = []
    if group_field:
        deduced = sorted({str(r.get(group_field)) for r in records if r.get(group_field)})
    raw_models = data.get("series_models")
    if raw_models is None:
        raw_models = data.get("series_regimes")
    series_models: List[str] = []
    if isinstance(raw_models, list) and raw_models:
        seen = set(deduced)
        series_models = [str(x) for x in raw_models if str(x) in seen]
        for name in deduced:
            if name not in series_models:
                series_models.append(name)
    else:
        series_models = deduced
    out["series_models"] = series_models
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
    out = out.replace(
        '<script type="application/json" id="echarts-tools-embed">__ECHARTS_TOOLS_EMBED__</script>',
        f'<script type="application/json" id="echarts-tools-embed">{tools_embed}</script>',
    )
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
    names = series_names if series_names else list(DEFAULT_SERIES_NAMES)
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    cfg["legend_selected"] = _random_legend_hide(names, rng)
    cfg["visible_series"] = sorted(s for s, v in cfg["legend_selected"].items() if v)
    cfg["hidden_series"] = sorted(s for s, v in cfg["legend_selected"].items() if not v)
    cfg["active_controls"] = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
    k_ic = rng.randint(1, min(3, len(IN_CONTEXT_CLICK_NAMES)))
    cfg["in_context_click_targets"] = rng.sample(IN_CONTEXT_CLICK_NAMES, k_ic)
    cfg["in_context_click_primary"] = cfg["in_context_click_targets"][0]
    return cfg


# ---------------------------------------------------------------------------
# QA_POOL 运行时支撑
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("group_by_field") or fr.get("series") or "")
    dim_fields: List[str] = list(fr.get("dimension_fields") or [])
    primary = dim_fields[0] if dim_fields else "yield_index"
    multi_dims = sorted(set(dim_fields) | set(PARALLEL08_MULTI_Y_DIMS))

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

    yvals = [float(r[primary]) for r in records if r.get(primary) is not None]
    y_sorted = sorted(yvals)
    n = len(y_sorted)
    median_y = (y_sorted[n // 2] + y_sorted[(n - 1) // 2]) / 2 if n else 0.0
    x_global = {
        "mean": sum(yvals) / len(yvals) if yvals else 0.0,
        "max": max(yvals) if yvals else 0.0,
        "min": min(yvals) if yvals else 0.0,
        "median": median_y,
    }

    gv_primary: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        if not g or r.get(primary) is None:
            continue
        gv_primary.setdefault(g, []).append(float(r[primary]))

    group_mean_y = {g: sum(vs) / len(vs) for g, vs in gv_primary.items()}
    group_max_y = {g: max(vs) for g, vs in gv_primary.items()}
    group_median_y: Dict[str, float] = {}
    for g, vs in gv_primary.items():
        sv = sorted(vs)
        m = len(sv)
        mid = m // 2
        group_median_y[g] = (sv[mid] + sv[mid - 1]) / 2 if m % 2 == 0 else float(sv[mid])
    group_std_y = {g: _std(vs) for g, vs in gv_primary.items()}
    group_rank_by_mean_y_desc = sorted(group_mean_y, key=group_mean_y.get, reverse=True)

    stage_counts: Dict[str, int] = {}
    for r in records:
        s = str(r.get("soil_class", ""))
        if s:
            stage_counts[s] = stage_counts.get(s, 0) + 1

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
        }

    return {
        "_records": records,
        "field_mapping": {
            "x_field": group_field,
            "y_field": primary,
        },
        "x_global": x_global,
        "y_global": {},
        "group_mean_y": group_mean_y,
        "group_max_y": group_max_y,
        "group_median_y": group_median_y,
        "group_std_y": group_std_y,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
        "group_counts": group_counts,
        "stage_counts": stage_counts,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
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

    sm = data.get("story_metadata") or {}
    _vlt = str(sm.get("visible_leader_treatment") or "")
    _hwt = str(sm.get("hidden_winner_treatment") or "")

    qa_pairs: List[Dict[str, Any]] = []
    for q in sampled:
        answer = eval_solution_code(q["solution_code"], ds, pkg)
        raw_q = q["question"]
        rendered_q = raw_q.replace("{visible_leader_treatment}", _vlt).replace("{hidden_winner_treatment}", _hwt)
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
    fr = data.get("field_roles") or {}
    gf = str(fr.get("group_by_field") or "")
    dims = fr.get("dimension_fields") or []
    models = sorted({str(r.get(gf)) for r in records if gf and r.get(gf)})
    desc = (
        f"Parallel coordinates: {n} rows; dimensions include {', '.join(dims)}. "
        f"Groups: {gf} ({', '.join(models)}); soil_class; stage_code."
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
    gf = str(fr.get("group_by_field") or "treatment_protocol")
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
    ap = argparse.ArgumentParser(description="parallel08: data JSON -> HTML + QA (template inject)")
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
