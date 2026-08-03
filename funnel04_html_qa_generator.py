#!/usr/bin/env python3
"""从 funnel_04 数据 JSON 生成 HTML（funnel04_template.html）与 QA JSON，含 _show 四文件输出。"""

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
TEMPLATE_NAME = "funnel04_template.html"
PACKAGE_RE = "zzz_funnel_04_package_re.json"
PACKAGE_LEGACY = "zzz_funnel_04_package.json"
CHART_TYPE = "funnel"
THEME_SLUG = "funnel_04"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道（A / _show 共享同一组）
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, Any]] = [{'id': 'funnel_04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Funnel chart (D) Scatter plot. Answer '
              'with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'funnel')\n"
                   "if chart_type == 'funnel':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'funnel' in the package specification."},
 {'id': 'funnel_04_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is used to group the data series in the funnel chart? (A) pipeline_stage (B) patient_count '
              '(C) channel (D) survival_rate. Answer with the option letter only.',
  'solution_code': "group_field = ds['raw_field_roles']['group']\n"
                   "if group_field == 'channel':\n"
                   "    answer = 'C'\n"
                   "elif group_field == 'pipeline_stage':\n"
                   "    answer = 'A'\n"
                   "elif group_field == 'patient_count':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The 'channel' field is specified as the grouping dimension in the raw_field_roles."},
 {'id': 'funnel_04_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': "What is the patient_count for the 'transfer' channel at the 'intake' stage? Answer as a decimal rounded "
              'to 4 places (e.g. 0.1234).',
  'solution_code': "count = ds['chart_specific']['group_stage_aggregates']['transfer']['intake']\n"
                   'answer = round(count, 4)',
  'solution_note': 'Direct lookup of the patient count for transfer channel at intake stage from precomputed '
                   'aggregates.'},
 {'id': 'funnel_04_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum patient_count value across all records? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "max_val = ds['y_global']['max']\nanswer = round(max_val, 4)",
  'solution_note': 'The global maximum patient count is precomputed in y_global statistics.'},
 {'id': 'funnel_04_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'For the emergency channel at the intake stage, what is the patient_count? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds['chart_specific']['group_stage_aggregates']['emergency']['intake']), 4)",
  'solution_note': 'Read the single emergency-channel funnel tooltip at intake.'},
 {'id': 'funnel_04_q06',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'For the referral channel, what is the patient_count at the registration_complete stage?',
  'solution_code': "gsa = ds['chart_specific']['group_stage_aggregates'].get('referral') or {}\n"
                   "count = float(gsa.get('registration_complete', 0.0))\n"
                   'answer = round(count, 4)',
  'solution_note': 'Direct lookup: referral channel at registration_complete stage.'},
 {'id': 'funnel_04_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "What is transfer's patient_count minus emergency's patient_count at intake? Answer as a decimal rounded "
              'to 4 places.',
  'solution_code': "transfer_intake = ds['chart_specific']['group_stage_aggregates']['transfer']['intake']\n"
                   "emergency_intake = ds['chart_specific']['group_stage_aggregates']['emergency']['intake']\n"
                   'answer = round(transfer_intake - emergency_intake, 4)',
  'solution_note': 'Uses the explicitly stated transfer-minus-emergency direction.'},
 {'id': 'funnel_04_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': "What is the sum of patient_count values for the 'screening_program' channel across stages 1 to 3 "
              '(intake, triage, screening)? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "stages = ['intake', 'triage', 'screening']\n"
                   "total = sum(ds['chart_specific']['group_stage_aggregates']['screening_program'][stage] for stage "
                   'in stages)\n'
                   'answer = round(total, 4)',
  'solution_note': 'Sum patient counts for first three stages of screening_program channel using precomputed stage '
                   'aggregates.'},
 {'id': 'funnel_04_q09',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the aggregate intake-to-triage conversion rate across all channels, calculated as total triage '
              'patient_count divided by total intake patient_count? Answer as a decimal rounded to 4 places.',
  'solution_code': 'intake = 0.0\n'
                   'triage = 0.0\n'
                   "for r in ds.get('_records', []):\n"
                   "    stage = str(r.get('pipeline_stage') or '')\n"
                   "    if stage == 'intake':\n"
                   "        intake += float(r.get('patient_count') or 0)\n"
                   "    elif stage == 'triage':\n"
                   "        triage += float(r.get('patient_count') or 0)\n"
                   'answer = round(triage / intake, 4) if intake else 0.0',
  'solution_note': 'Computes the stated aggregate ratio from patient_count records rather than relying on an '
                   'unspecified precomputed scope.'},
 {'id': 'funnel_04_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the survival_rate for the 'emergency' channel at the 'recovery_complete' stage? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('channel') == 'emergency' and r.get('pipeline_stage') == 'recovery_complete':\n"
                   "        answer = round(r['survival_rate'], 4)\n"
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Find survival rate by scanning records for emergency channel at final stage.'},
 {'id': 'funnel_04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Among emergency, referral, self_present, and transfer, which has the highest patient_count at intake? '
              '(A) emergency (B) referral (C) self_present (D) transfer. Answer with the option letter only.',
  'solution_code': "data=ds.get('chart_specific',{}).get('group_stage_aggregates',{})\n"
                   "choices={'emergency':'A','referral':'B','self_present':'C','transfer':'D'}\n"
                   'leader=max(choices,key=lambda '
                   "channel:(float(data.get(channel,{}).get('intake',float('-inf'))),channel))\n"
                   'answer=choices[leader]',
  'solution_note': 'Ranks only the four named channels, so screening_program cannot be silently mapped to referral.'},
 {'id': 'funnel_04_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "Does the 'referral' channel have a higher mean survival_rate than the 'emergency' channel? (A) Yes (B) "
              'No (C) Cannot be determined (D) They are equal. Answer with the option letter only.',
  'solution_code': "ref_surv = ds['multi_y_stats']['survival_rate']['group_mean']['referral']\n"
                   "emg_surv = ds['multi_y_stats']['survival_rate']['group_mean']['emergency']\n"
                   'if ref_surv > emg_surv:\n'
                   "    answer = 'A'\n"
                   'elif ref_surv < emg_surv:\n'
                   "    answer = 'B'\n"
                   'elif ref_surv == emg_surv:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': 'Compare precomputed mean survival rates between referral and emergency channels.'},
 {'id': 'funnel_04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Is the mean survival_rate at screening lower than the mean survival_rate across all other stages? (A) '
              'Yes (B) No (C) Cannot be determined (D) Only for some channels. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "screen=[float(r.get('survival_rate') or 0) for r in rows if str(r.get('pipeline_stage') or '') == "
                   "'screening']\n"
                   "other=[float(r.get('survival_rate') or 0) for r in rows if str(r.get('pipeline_stage') or '') != "
                   "'screening']\n"
                   'if not screen or not other:\n'
                   "    answer='C'\n"
                   'else:\n'
                   "    answer='A' if sum(screen)/len(screen) < sum(other)/len(other) else 'B'",
  'solution_note': 'Replaces an unsupported causal claim with a direct comparison of the visible survival-rate means.'},
 {'id': 'funnel_04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "In the patient_count view, 'transfer' has the highest volume. Does 'transfer' also have the highest "
              'mean survival_rate? (A) Yes (B) No (C) Cannot be determined (D) Only at early stages. Answer with the '
              'option letter only.',
  'solution_code': "surv_means = ds['multi_y_stats']['survival_rate']['group_mean']\n"
                   'best_surv = max(surv_means, key=surv_means.get)\n'
                   "if best_surv == 'transfer':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Transfer leads in volume but referral has the highest survival rate; volume leadership does '
                   'not imply outcome leadership.'},
 {'id': 'funnel_04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Among emergency, referral, self_present, and transfer, which has the highest mean survival_rate across '
              'all stages? (A) emergency (B) referral (C) self_present (D) transfer. Answer with the option letter '
              'only.',
  'solution_code': "means=ds.get('multi_y_stats',{}).get('survival_rate',{}).get('group_mean',{})\n"
                   "choices={'emergency':'A','referral':'B','self_present':'C','transfer':'D'}\n"
                   "leader=max(choices,key=lambda channel:(float(means.get(channel,float('-inf'))),channel))\n"
                   'answer=choices[leader]',
  'solution_note': 'Replaces unsupported causal benefit with a directly defined mean survival-rate ranking among the '
                   'listed channels.'},
 {'id': 'funnel_04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Is the mean survival_rate at screening higher than the mean survival_rate over all stages after '
              'screening? (A) Yes (B) No (C) They are equal (D) Cannot be determined. Answer with the option letter '
              'only.',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "screening_orders = [int(r.get('stage_order') or 0) for r in rows if str(r.get('pipeline_stage') or "
                   "'') == 'screening']\n"
                   'if not screening_orders:\n'
                   "    answer = 'D'\n"
                   'else:\n'
                   '    screening_order = screening_orders[0]\n'
                   "    screening = [float(r.get('survival_rate') or 0) for r in rows if int(r.get('stage_order') or "
                   '0) == screening_order]\n'
                   "    downstream = [float(r.get('survival_rate') or 0) for r in rows if int(r.get('stage_order') or "
                   '0) > screening_order]\n'
                   '    if not screening or not downstream:\n'
                   "        answer = 'D'\n"
                   '    else:\n'
                   '        a = sum(screening) / len(screening)\n'
                   '        b = sum(downstream) / len(downstream)\n'
                   "        answer = 'A' if a > b else ('B' if a < b else 'C')",
  'solution_note': 'Uses stage_order to restrict the comparison to stages after screening, excluding upstream stages.'},
 {'id': 'funnel_04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "What is referral's survival_rate minus emergency's survival_rate at recovery_complete? Answer as a "
              'decimal rounded to 4 places.',
  'solution_code': "records = ds.get('_records', [])\n"
                   'ref_surv = None\n'
                   'emg_surv = None\n'
                   'for r in records:\n'
                   "    if r['pipeline_stage'] == 'recovery_complete':\n"
                   "        if r['channel'] == 'referral':\n"
                   "            ref_surv = r['survival_rate']\n"
                   "        elif r['channel'] == 'emergency':\n"
                   "            emg_surv = r['survival_rate']\n"
                   'if ref_surv is not None and emg_surv is not None:\n'
                   '    diff = ref_surv - emg_surv\n'
                   '    answer = round(diff, 4)\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Defines the subtraction direction.'},
 {'id': 'funnel_04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the patient_count drop ratio at the screening stage (stage 3) relative to triage? Answer as a '
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "triage_total = ds['chart_specific']['stage_aggregates']['triage']\n"
                   "screening_total = ds['chart_specific']['stage_aggregates']['screening']\n"
                   'drop_ratio = (triage_total - screening_total) / triage_total\n'
                   'answer = round(drop_ratio, 4)',
  'solution_note': 'Trap: This large drop appears problematic in count view but is actually protective; the ratio '
                   'quantifies the apparent bottleneck severity.'},
 {'id': 'funnel_04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Is the 'emergency' channel the largest contributor to patient volume at intake? (A) Yes (B) No (C) "
              'Cannot be determined (D) Only after event 1. Answer with the option letter only.',
  'solution_code': 'intake_counts = {\n'
                   "    ch: ds['chart_specific']['group_stage_aggregates'][ch]['intake']\n"
                   "    for ch in ds['group_counts'].keys()\n"
                   '}\n'
                   'max_channel = max(intake_counts, key=intake_counts.get)\n'
                   "if max_channel == 'emergency':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: Transfer actually has the highest intake volume, contradicting the impression that emergency '
                   'dominates; emergency leads in some seeds but not this one.'},
 {'id': 'funnel_04_q20',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Among screening, detailed_diagnosis, procedure_day, and recovery_complete, which has the lowest mean '
              'survival_rate? (A) screening (B) detailed_diagnosis (C) procedure_day (D) recovery_complete. Answer '
              'with the option letter only.',
  'solution_code': "rows=ds.get('_records',[])\n"
                   "choices={'screening':'A','detailed_diagnosis':'B','procedure_day':'C','recovery_complete':'D'}\n"
                   "means={stage:[float(r.get('survival_rate') or 0) for r in rows if str(r.get('pipeline_stage') or "
                   "'') == stage] for stage in choices}\n"
                   'leader=min((stage for stage,values in means.items() if values),key=lambda '
                   'stage:(sum(means[stage])/len(means[stage]),stage),default=None)\n'
                   "answer=choices.get(leader,'D')",
  'solution_note': 'Replaces undefined critical-intervention language with a visible, explicitly scoped lowest-mean '
                   'comparison.'}]

def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_funnel_package_path() -> Path:
    re_p = SCRIPT_DIR / PACKAGE_RE
    if re_p.is_file():
        return re_p
    leg = SCRIPT_DIR / PACKAGE_LEGACY
    if leg.is_file():
        return leg
    return re_p


def package_expected_seed_count() -> int:
    pkg_path = resolve_funnel_package_path()
    if not pkg_path.is_file():
        return 10
    try:
        raw = load_json(pkg_path)
        ts = raw.get("theme_spec") or {}
        sp = ts.get("seed_protocol") or {}
        n = int(sp.get("required_seed_count_per_theme") or 0)
        if n > 0:
            return n
        ss = ts.get("seed_strategy") or {}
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
    pkg_path = resolve_funnel_package_path()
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


def _ordered_stage_names(records: List[Dict[str, Any]], stage_field: str) -> List[str]:
    seen: Dict[str, bool] = {}
    out: List[str] = []
    for r in sorted(records, key=lambda x: int(x.get("stage_order") or 0)):
        st = str(r.get(stage_field) or "").strip()
        if st and st not in seen:
            seen[st] = True
            out.append(st)
    return out


def _median(vals: List[float]) -> float:
    s = sorted(vals)
    n = len(s)
    if n % 2 == 1:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds（funnel：group=cohort，stage=漏斗阶段，value=主指标）。"""
    fr = data.get("field_roles") or {}
    group_f = str(fr.get("group") or "channel")
    stage_f = str(fr.get("stage") or "pipeline_stage")
    value_f = str(fr.get("value") or "patient_count")
    cfg = data.get("chart_config") or {}
    metrics = [str(m) for m in (cfg.get("metric_fields") or fr.get("metrics") or [value_f]) if m]

    stages = _ordered_stage_names(records, stage_f)

    group_stage_aggregates: Dict[str, Dict[str, float]] = {}
    for r in records:
        ch = str(r.get(group_f) or "").strip()
        st = str(r.get(stage_f) or "").strip()
        if ch and st:
            group_stage_aggregates.setdefault(ch, {})[st] = float(r.get(value_f) or 0.0)

    stage_totals: Dict[str, float] = {st: 0.0 for st in stages}
    for r in records:
        st = str(r.get(stage_f) or "").strip()
        if st in stage_totals:
            stage_totals[st] += float(r.get(value_f) or 0.0)

    conversion_rates: Dict[str, float] = {}
    for i in range(1, len(stages)):
        st = stages[i]
        prev = stages[i - 1]
        denom = stage_totals.get(prev) or 0.0
        num = stage_totals.get(st) or 0.0
        conversion_rates[st] = (num / denom) if denom else 0.0

    stage_mean_survival: Dict[str, float] = {}
    for st in stages:
        vals = [
            float(r["survival_rate"])
            for r in records
            if str(r.get(stage_f) or "").strip() == st and r.get("survival_rate") is not None
        ]
        stage_mean_survival[st] = (sum(vals) / len(vals)) if vals else 0.0

    # q09：题目明确为 intake → triage，与 stages 相邻顺序无关
    if "intake" in stage_totals and "triage" in stage_totals:
        _den = float(stage_totals.get("intake") or 0.0)
        _num = float(stage_totals.get("triage") or 0.0)
        conversion_rates["triage"] = (_num / _den) if _den else 0.0

    group_counts: Dict[str, int] = {}
    for r in records:
        ch = str(r.get(group_f) or "").strip()
        if ch:
            group_counts[ch] = group_counts.get(ch, 0) + 1

    all_y = [float(r.get(value_f) or 0.0) for r in records]
    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0

    group_mean_y: Dict[str, float] = {}
    for ch, cnt in group_counts.items():
        ys = [float(r.get(value_f) or 0.0) for r in records if str(r.get(group_f) or "").strip() == ch]
        group_mean_y[ch] = sum(ys) / cnt if cnt else 0.0

    multi_y_stats: Dict[str, Dict[str, Dict[str, float]]] = {}
    for m in metrics:
        by_sum: Dict[str, float] = {}
        by_cnt: Dict[str, int] = {}
        for r in records:
            ch = str(r.get(group_f) or "").strip()
            if not ch or r.get(m) is None:
                continue
            v = float(r[m])
            by_sum[ch] = by_sum.get(ch, 0.0) + v
            by_cnt[ch] = by_cnt.get(ch, 0) + 1
        group_mean = {ch: by_sum[ch] / by_cnt[ch] for ch in by_sum}
        multi_y_stats[m] = {"group_mean": group_mean}

    # survival_rate 可能被题目引用但不在 metric_fields 中；只要记录里有该列就补 group_mean
    if "survival_rate" not in multi_y_stats and any(
        r.get("survival_rate") is not None for r in records
    ):
        by_sum_s: Dict[str, float] = {}
        by_cnt_s: Dict[str, int] = {}
        for r in records:
            ch = str(r.get(group_f) or "").strip()
            if not ch or r.get("survival_rate") is None:
                continue
            v = float(r["survival_rate"])
            by_sum_s[ch] = by_sum_s.get(ch, 0.0) + v
            by_cnt_s[ch] = by_cnt_s.get(ch, 0) + 1
        group_mean_s = {ch: by_sum_s[ch] / by_cnt_s[ch] for ch in by_sum_s}
        multi_y_stats["survival_rate"] = {"group_mean": group_mean_s}

    return {
        "_records": records,
        "field_mapping": {"x_field": stage_f, "y_field": value_f},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": _median(all_y) if all_y else 0.0,
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": {},
        "group_min_y": {},
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_specific": {
            "group_stage_aggregates": group_stage_aggregates,
            "stage_aggregates": stage_totals,
            "conversion_rates": conversion_rates,
            "stage_mean_survival": stage_mean_survival,
        },
        "multi_y_stats": multi_y_stats,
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
    group_f = str(fr.get("group") or "group")
    stage_f = str(fr.get("stage") or "pipeline_stage")

    desc = (
        f"Funnel chart: cohorts by {group_f}, stages on {stage_f}. "
        "Metric switcher toolbar selects among configured metric fields. "
        "Legend toggles stage visibility (legend items are stages); plain legend (no paging). "
        "Toolbox vertical brush (lineY) with Clear; funnel geometry snapped to grid (XY) region. "
        "No dataZoom, no chart drag or pan. "
        "_show: show_config may set legend_selected (stages), metric_field, and active_controls.metric."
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
    html_out = render_html(template, title, demo, tools_embed)

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)

    pkg_path = resolve_funnel_package_path()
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
        pat = re.compile(rf"^{re.escape(THEME_SLUG)}_seed(\d+)\.json$", re.I)
        seed_files = [p for p in files if pat.match(p.name)]
        exp = package_expected_seed_count()
        if seed_files and len(seed_files) != exp:
            print(
                f"[warn] seed JSON files {len(seed_files)} vs expected {exp}",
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

    print(json.dumps({"ok": ok, "total_jobs": total_jobs, "files": len(files), "layouts": layout_ids}, ensure_ascii=False))
    return 0 if ok else 1




# The standalone *qa.json is the formal source.  Keep the effective runtime pool
# aligned after every legacy/local override so regeneration cannot restore stale
# questions, solution code, or notes.
if __name__ == "__main__":
    raise SystemExit(main())
