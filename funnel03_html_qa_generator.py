#!/usr/bin/env python3
"""从 funnel03 数据 JSON 生成 HTML（funnel03_template.html）与 QA JSON，含 _show 四文件输出。"""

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
TEMPLATE_NAME = "funnel03_template.html"
PACKAGE_RE = "zzz_funnel_03_package_re.json"
PACKAGE_LEGACY = "zzz_funnel_03_package.json"
CHART_TYPE = "funnel"
THEME_SLUG = "funnel03"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore



QA_POOL: List[Dict[str, Any]] = [{'id': 'funnel03_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Funnel chart  (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg['chart_type']\n"
                   "if chart_type == 'funnel':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'funnel' in the package specification."},
 {'id': 'funnel03_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to group the data series in the funnel? (A) pipeline_stage  (B) stage_order  (C) '
              'cohort_group  (D) churn_rate. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group']\n"
                   "if group_field == 'cohort_group':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'pipeline_stage':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'stage_order':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The grouping field is specified as 'cohort_group' in the raw_field_roles from derived stats."},
 {'id': 'funnel03_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What is the conversion_count for the 'activation_focused' cohort at the 'subscription_started' stage? "
              'Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': 'value = '
                   "ds['chart_specific']['group_stage_aggregates']['activation_focused']['subscription_started']\n"
                   'answer = round(value, 4)',
  'solution_note': 'Direct lookup of the conversion count for a specific cohort and stage from precomputed '
                   'aggregates.'},
 {'id': 'funnel03_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum conversion_count across all records? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 4)",
  'solution_note': 'The global maximum conversion count is provided in the derived statistics.'},
 {'id': 'funnel03_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For the paid_urgent cohort at stage_order 1, what is the conversion_count? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\nanswer = round(next((float(r['conversion_count']) for r in records if r.get('cohort_group') == 'paid_urgent' and int(r.get('stage_order', 0)) == 1), 0.0), 4)",
  'solution_note': 'Read the single paid_urgent funnel tooltip at stage_order 1.'},
 {'id': 'funnel03_q06',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'For the paid_urgent cohort only, what is the mean conversion_count across stage_order 1 through 8?',
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('cohort_group') or '') == 'paid_urgent' and "
                   "1 <= int(r.get('stage_order') or 0) <= 8]\n"
                   "rows = sorted(rows, key=lambda r: int(r.get('stage_order') or 0))\n"
                   "vals = [float(r.get('conversion_count') or 0) for r in rows]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0',
  'solution_note': 'One named cohort and eight explicitly numbered funnel stages; exactly eight tooltip values are '
                   'averaged.'},
 {'id': 'funnel03_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "At the 'active_use_week_12' stage, how many more users does the 'direct_cautious' cohort retain "
              "compared to the 'skipped_activation' cohort? Answer as an integer (e.g. 1234).",
  'solution_code': "dc_val = ds['chart_specific']['group_stage_aggregates']['direct_cautious']['active_use_week_12']\n"
                   'sa_val = '
                   "ds['chart_specific']['group_stage_aggregates']['skipped_activation']['active_use_week_12']\n"
                   'diff = dc_val - sa_val\n'
                   'answer = round(diff)',
  'solution_note': 'Compare final-stage retention between two cohorts using precomputed stage aggregates.'},
 {'id': 'funnel03_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the sum of conversion_count values for the 'fast_converters' cohort across stages 10 to 12 "
              "('billing_connected' to 'active_use_week_2')? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "stages = ['billing_connected', 'active_use_week_1', 'active_use_week_2']\n"
                   "fc_data = ds['chart_specific']['group_stage_aggregates']['fast_converters']\n"
                   'total = sum(fc_data[stage] for stage in stages)\n'
                   'answer = round(total, 4)',
  'solution_note': 'Sum conversion counts over a specific window of stages for a given cohort.'},
 {'id': 'funnel03_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': "What is the churn_rate for the 'activation_focused' cohort at the 'active_use_week_12' stage? Answer as "
              'a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r['cohort_group'] == 'activation_focused' and r['pipeline_stage'] == 'active_use_week_12':\n"
                   "        answer = round(r['churn_rate'], 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Extract churn rate for a specific cohort and stage by scanning records.'},
 {'id': 'funnel03_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the minimum conversion_count among all cohorts at the 'active_use_week_12' stage? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "stage = 'active_use_week_12'\n"
                   'min_val = min(\n'
                   "    ds['chart_specific']['group_stage_aggregates'][cohort][stage]\n"
                   "    for cohort in ds['group_counts'].keys()\n"
                   ')\n'
                   'answer = round(min_val, 4)',
  'solution_note': 'Find the smallest value at the final stage across all cohorts.'},
 {'id': 'funnel03_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': "Which cohort shows the highest conversion_count at the 'trial_signup' stage? (A) fast_converters  (B) "
              'activation_focused  (C) skipped_activation  (D) direct_cautious. Answer with the option letter only.',
  'solution_code': "stage = 'trial_signup'\n"
                   "gsa = ds['chart_specific']['group_stage_aggregates']\n"
                   'best = max(gsa.keys(), key=lambda c: gsa[c][stage])\n'
                   "if best == 'fast_converters':\n"
                   "    answer = 'A'\n"
                   "elif best == 'activation_focused':\n"
                   "    answer = 'B'\n"
                   "elif best == 'skipped_activation':\n"
                   "    answer = 'C'\n"
                   "elif best == 'direct_cautious':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Identify the leading cohort at the initial stage by comparing precomputed aggregates.'},
 {'id': 'funnel03_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "At the 'feature_activation' stage, which cohort has the lowest conversion_count? (A) paid_urgent  (B) "
              'referral_balanced  (C) organic_slow  (D) activation_focused. Answer with the option letter only.',
  'solution_code': "stage = 'feature_activation'\n"
                   "gsa = ds['chart_specific']['group_stage_aggregates']\n"
                   'worst = min(gsa.keys(), key=lambda c: gsa[c][stage])\n'
                   "if worst == 'paid_urgent':\n"
                   "    answer = 'A'\n"
                   "elif worst == 'referral_balanced':\n"
                   "    answer = 'B'\n"
                   "elif worst == 'organic_slow':\n"
                   "    answer = 'C'\n"
                   "elif worst == 'activation_focused':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Determine the cohort with the smallest value at a mid-funnel stage.'},
 {'id': 'funnel03_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "The initial funnel view suggests that 'fast_converters' is the best-performing cohort. Is this claim "
              "valid when considering long-term retention through 'active_use_week_12'? (A) Yes  (B) No  (C) Cannot be "
              'determined  (D) Depends on conditions. Answer with the option letter only.',
  'solution_code': 'fc_final = '
                   "ds['chart_specific']['group_stage_aggregates']['fast_converters']['active_use_week_12']\n"
                   'af_final = '
                   "ds['chart_specific']['group_stage_aggregates']['activation_focused']['active_use_week_12']\n"
                   'if af_final > fc_final:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': "Trap: while 'fast_converters' leads early, 'activation_focused' surpasses it in final retention, "
                   'contradicting the initial impression.'},
 {'id': 'funnel03_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Does the cohort ranking by conversion_count reverse between stage 9 ('subscription_started') and stage "
              "17 ('active_use_week_12') for 'fast_converters' versus 'activation_focused'? (A) Yes  (B) No  (C) "
              'Cannot be determined  (D) Only partially. Answer with the option letter only.',
  'solution_code': "stage9 = 'subscription_started'\n"
                   "stage17 = 'active_use_week_12'\n"
                   "gsa = ds['chart_specific']['group_stage_aggregates']\n"
                   "fc9 = gsa['fast_converters'][stage9]\n"
                   "af9 = gsa['activation_focused'][stage9]\n"
                   "fc17 = gsa['fast_converters'][stage17]\n"
                   "af17 = gsa['activation_focused'][stage17]\n"
                   '\n'
                   '# At stage9, fast_converters > activation_focused\n'
                   '# At stage17, activation_focused > fast_converters?\n'
                   'if fc9 > af9 and af17 > fc17:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Trap: the rank order reverses due to higher late-stage churn in 'fast_converters', a classic "
                   "Simpson's paradox scenario."},
 {'id': 'funnel03_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'The aggregate funnel appears healthy through stage 10. Which cohort is primarily responsible for '
              'masking severe late-stage churn? (A) fast_converters  (B) activation_focused  (C) skipped_activation  '
              '(D) organic_slow. Answer with the option letter only.',
  'solution_code': "sm = ds['story_metadata']\n"
                   "high_churn = sm['high_churn_risk']\n"
                   "if high_churn == 'skipped_activation':\n"
                   "    answer = 'C'\n"
                   "elif high_churn == 'fast_converters':\n"
                   "    answer = 'A'\n"
                   "elif high_churn == 'activation_focused':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "Trap: 'skipped_activation' maintains decent volume early but collapses late, hiding its fragility "
                   'in aggregate views.'},
 {'id': 'funnel03_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': "At the visible 'active_use_week_12' stage, which of these cohorts has the highest conversion_count? (A) "
              'fast_converters  (B) activation_focused  (C) skipped_activation  (D) direct_cautious. Answer with the '
              'option letter only.',
  'solution_code': "stage = 'active_use_week_12'\n"
                   "candidates = [('fast_converters', 'A'), ('activation_focused', 'B'), ('skipped_activation', 'C'), "
                   "('direct_cautious', 'D')]\n"
                   "values = {name: max((float(r.get('conversion_count') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('cohort_group') or '') == name and str(r.get('pipeline_stage') or '') == stage), "
                   "default=float('-inf')) for name, _ in candidates}\n"
                   'answer = max(candidates, key=lambda pair: values[pair[0]])[1]',
  'solution_note': 'Compare the four named, tooltip-visible cohort values at the explicitly named final stage; no '
                   'story metadata is used.'},
 {'id': 'funnel03_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the difference in churn_rate between 'skipped_activation' and 'activation_focused' at the "
              "'active_use_week_12' stage? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': "records = ds.get('_records', [])\n"
                   'sa_churn = None\n'
                   'af_churn = None\n'
                   'for r in records:\n'
                   "    if r['pipeline_stage'] == 'active_use_week_12':\n"
                   "        if r['cohort_group'] == 'skipped_activation':\n"
                   "            sa_churn = r['churn_rate']\n"
                   "        elif r['cohort_group'] == 'activation_focused':\n"
                   "            af_churn = r['churn_rate']\n"
                   'if sa_churn is not None and af_churn is not None:\n'
                   '    diff = sa_churn - af_churn\n'
                   '    answer = round(diff, 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': "Trap: the large churn gap reveals why 'skipped_activation' fails long-term despite strong early "
                   'numbers.'},
 {'id': 'funnel03_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is the ratio of 'activation_focused' to 'fast_converters' conversion_count at the "
              "'active_use_week_12' stage? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
  'solution_code': 'af_val = '
                   "ds['chart_specific']['group_stage_aggregates']['activation_focused']['active_use_week_12']\n"
                   "fc_val = ds['chart_specific']['group_stage_aggregates']['fast_converters']['active_use_week_12']\n"
                   'ratio = af_val / fc_val if fc_val > 0 else 0\n'
                   'answer = round(ratio, 4)',
  'solution_note': "Trap: the ratio exceeds 1.0, proving 'activation_focused' outperforms 'fast_converters' in "
                   'retention despite lower initial conversion.'},
 {'id': 'funnel03_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is the 'skipped_activation' cohort's churn_rate at 'active_use_week_12' higher than the global average "
              'churn_rate? (A) Yes  (B) No  (C) Equal  (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "global_avg = ds['multi_y_stats']['churn_rate']['mean']\n"
                   "records = ds.get('_records', [])\n"
                   'sa_churn = None\n'
                   'for r in records:\n'
                   "    if r['cohort_group'] == 'skipped_activation' and r['pipeline_stage'] == 'active_use_week_12':\n"
                   "        sa_churn = r['churn_rate']\n"
                   '        break\n'
                   'if sa_churn is not None and sa_churn > global_avg:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Trap: 'skipped_activation' has extremely high churn (0.6052) far above the global average "
                   '(~0.2018), exposing hidden risk.'},
 {'id': 'funnel03_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'When comparing mean conversion_count across all stages, which cohort ranks highest? (A) '
              'fast_converters  (B) skipped_activation  (C) direct_cautious  (D) activation_focused. Answer with the '
              'option letter only.',
  'solution_code': "rank_desc = ds['group_rank_by_mean_y_desc']\n"
                   "top = rank_desc[0] if rank_desc else ''\n"
                   "if top == 'fast_converters':\n"
                   "    answer = 'A'\n"
                   "elif top == 'skipped_activation':\n"
                   "    answer = 'B'\n"
                   "elif top == 'direct_cautious':\n"
                   "    answer = 'C'\n"
                   "elif top == 'activation_focused':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': "Trap: although 'activation_focused' wins at the end, 'fast_converters' has the highest overall "
                   'mean due to strong early performance.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_default_funnel_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    return SCRIPT_DIR / PACKAGE_LEGACY


def package_expected_seed_count() -> int:
    pkg_path = resolve_default_funnel_package_path()
    if not pkg_path.is_file():
        return 10
    try:
        raw = load_json(pkg_path)
        ss = (raw.get("theme_spec") or {}).get("seed_strategy") or {}
        n = int(ss.get("default_seed_count") or 0)
        if n > 0:
            return max(1, n)
        ge = raw.get("generator_enhancement_contract") or {}
        sp = ge.get("seed_protocol") or {}
        return max(1, int(sp.get("required_seed_count_per_theme") or 10))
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
    pkg_path = resolve_default_funnel_package_path()
    if pkg_path.is_file():
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    return f"Funnel ({THEME_SLUG})"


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
        "layout_id": layout_id,
        "chart_config": data.get("chart_config") or {},
        "story_metadata": data.get("story_metadata"),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "seed_id": data.get("seed_id"),
        "scenario_mode": data.get("scenario_mode"),
        "title": data.get("title"),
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
    group_f = str(fr.get("group") or fr.get("group_by_field") or "cohort_group")
    stage_f = str(fr.get("stage") or fr.get("category_field") or "pipeline_stage")
    cfg = data.get("chart_config") or {}
    metric_opts = [str(m) for m in (cfg.get("metric_fields") or []) if m]
    val_f = str(fr.get("value") or (metric_opts[0] if metric_opts else "conversion_count"))

    all_y: List[float] = []
    by_cohort: Dict[str, List[float]] = {}
    for r in records:
        y = float(r.get(val_f) or 0.0)
        all_y.append(y)
        g = str(r.get(group_f) or "")
        if g:
            by_cohort.setdefault(g, []).append(y)

    def _median(vals: List[float]) -> float:
        s = sorted(vals)
        n = len(s)
        if n == 0:
            return 0.0
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    n_all = len(all_y)
    y_global = {
        "max": max(all_y) if all_y else 0.0,
        "min": min(all_y) if all_y else 0.0,
        "mean": float(sum(all_y) / n_all) if n_all else 0.0,
        "median": _median(all_y),
    }
    group_mean_y = {k: sum(v) / len(v) for k, v in by_cohort.items()}
    group_counts = {k: len(v) for k, v in by_cohort.items()}
    group_median_y = {k: _median(v) for k, v in by_cohort.items()}
    group_min_y = {k: min(v) for k, v in by_cohort.items()}

    stage_counts: Dict[str, int] = {}
    for r in records:
        sc = r.get("stage_code")
        key = str(sc if sc is not None else "")
        stage_counts[key] = stage_counts.get(key, 0) + 1

    gsa: Dict[str, Dict[str, float]] = {}
    for r in records:
        g = str(r.get(group_f) or "")
        st = str(r.get(stage_f) or "")
        if g and st:
            if g not in gsa:
                gsa[g] = {}
            gsa[g][st] = float(r.get(val_f) or 0.0)

    churn_vals = [float(r.get("churn_rate") or 0.0) for r in records]
    multi_y_stats = {"churn_rate": {"mean": float(sum(churn_vals) / len(churn_vals)) if churn_vals else 0.0}}

    sorted_desc = sorted(group_mean_y.keys(), key=lambda c: group_mean_y[c], reverse=True)
    group_rank_by_mean_y_desc = sorted_desc

    return {
        "_records": records,
        "field_mapping": {"x_field": stage_f, "y_field": val_f},
        "y_global": y_global,
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "stage_counts": stage_counts,
        "chart_specific": {"group_stage_aggregates": gsa},
        "multi_y_stats": multi_y_stats,
        "group_rank_by_mean_y_desc": group_rank_by_mean_y_desc,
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

    fr = data.get("field_roles") or {}
    group_f = str(fr.get("group") or "cohort_group")
    stage_f = str(fr.get("stage") or "pipeline_stage")
    n_cohort = len({str(r.get(group_f)) for r in records if r.get(group_f)})
    n_stage = len({str(r.get(stage_f)) for r in records if r.get(stage_f)})

    desc = (
        f"Funnel chart: {n_cohort} cohorts × {n_stage} stages on {stage_f}; primary value {fr.get('value', 'conversion_count')!s}. "
        "Metric switcher among configured metric fields; legend toggles stage visibility. "
        "Toolbox vertical brush (lineY) with Clear; funnel snapped to grid. No dataZoom. "
        "_show: show_config may set legend_selected (stages), metric_field, active_controls.metric."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Funnel",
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
            "getChartState",
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def _ordered_stage_names(records: List[Dict[str, Any]], stage_field: str) -> List[str]:
    seen: Dict[str, bool] = {}
    out: List[str] = []
    for r in sorted(records, key=lambda x: int(x.get("stage_order") or 0)):
        st = str(r.get(stage_field) or "").strip()
        if st and st not in seen:
            seen[st] = True
            out.append(st)
    return out


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~4 stages randomly (legend items are stages). Key count unchanged."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(4, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    out: Dict[str, Any] = {}
    fr = data.get("field_roles") or {}
    stage_f = str(fr.get("stage") or "pipeline_stage")
    stages = _ordered_stage_names(records, stage_f)
    if stages:
        out["legend_selected"] = _random_legend_hide(stages, rng)
    cfg = data.get("chart_config") or {}
    metric_opts = cfg.get("metric_fields") or fr.get("metrics") or []
    if not metric_opts:
        metric_opts = [str(fr.get("value") or "value")]
    metric_opts = [str(m) for m in metric_opts if m]
    if metric_opts:
        m = str(rng.choice(metric_opts))
        out["metric_field"] = m
        out["active_controls"] = {"metric": m}
    return out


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
    html_path = out_dir / f"{stem}.html"
    json_path = out_dir / f"{stem}.json"
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)

    pkg_path = resolve_default_funnel_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]
    if not overwrite and any(path.exists() for path, _ in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for path, content in all_targets:
        path.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description=f"Generate {THEME_SLUG} HTML + QA JSON")
    ap.add_argument("data_path", nargs="?", type=Path)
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
        files = [args.data_path.resolve()]
    else:
        if not data_dir.is_dir():
            print(f"[error] data dir missing: {data_dir}", file=sys.stderr)
            return 1
        files = sorted(data_dir.glob("*.json"))
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed(\\d+)\\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        if seed_files and len(seed_files) != package_expected_seed_count():
            print(
                f"[warn] seed JSON files {len(seed_files)} vs expected {package_expected_seed_count()}",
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
            {
                "ok": ok,
                "total_jobs": total_jobs,
                "files": len(files),
                "layouts": layout_ids,
                "output_dir": str(args.output_dir),
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
