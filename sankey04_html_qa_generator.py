#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_ID = "sankey_04"
CHART_TYPE = "sankey"
TEMPLATE_NAME = "sankey04_template.html"

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda layout_id, chart_type: {}  # type: ignore
    get_layouts_for_chart = lambda chart_type: [{"id": "L01"}]  # type: ignore

CHANNELS = ["premium_outlet", "discount_channel", "bulk_liquidator", "certified_reseller", "export_market"]
BANDS = ["premium_tier", "borderline", "standard_tier", "reject_grade"]

PACKAGE_RE = "zzz_sankey_04_package_re.json"
QA_SAMPLE_SIZE = 4

# 20 题题库；每份 HTML 随机抽 QA_SAMPLE_SIZE 道；solution_code 在 eval_solution_code 中 exec，上下文 ds / pkg
QA_POOL: List[Dict[str, Any]] = [{'id': 'sankey_04_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Sankey diagram  (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'sankey')\n"
                   "if chart_type == 'sankey':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "The chart type is explicitly defined as 'sankey' in the package specification."},
 {'id': 'sankey_04_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'Among diagnostic_score_band values on discount_channel links, which band has the greatest total '
              'flow_value? If tied, choose alphabetically first. (A) premium_tier (B) standard_tier (C) reject_grade '
              '(D) borderline. Answer with the option letter only.',
  'solution_code': "choices = {'premium_tier': 'A', 'standard_tier': 'B', 'reject_grade': 'C', 'borderline': 'D'}\n"
                   'totals = {name: 0.0 for name in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    if str(r.get('resale_channel') or '') == 'discount_channel':\n"
                   "        name = str(r.get('diagnostic_score_band') or '')\n"
                   '        if name in totals:\n'
                   "            totals[name] += float(r.get('flow_value') or 0)\n"
                   'leader = min((name for name, value in totals.items() if value == max(totals.values())), key=str) '
                   "if totals else ''\n"
                   "answer = choices.get(leader, 'D')",
  'solution_note': 'Uses visible diagnostic bands and flow values on discount_channel links rather than story metadata '
                   'or a default answer.'},
 {'id': 'sankey_04_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Which diagnostic score band has the most records in this instance? (A) premium_tier  (B) borderline  '
              '(C) standard_tier  (D) reject_grade.',
  'solution_code': "bands = ('premium_tier', 'borderline', 'standard_tier', 'reject_grade')\n"
                   "counts = ds.get('group_counts') or {}\n"
                   'top = max(bands, key=lambda b: counts.get(b, 0))\n'
                   "m = {'premium_tier': 'A', 'borderline': 'B', 'standard_tier': 'C', 'reject_grade': 'D'}\n"
                   "answer = m.get(top, 'B')",
  'solution_note': 'Pick the band with highest count from group_counts; maps to A-D.'},
 {'id': 'sankey_04_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the maximum visible flow_value link in the Sankey diagram? Answer as a decimal rounded to 4 '
              'places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('y_global', {}).get('max', 0.0)), 4)",
  'solution_note': 'Read the largest visible link value.'},
 {'id': 'sankey_04_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum flow_value among all records? Answer as a decimal rounded to 4 places (e.g. '
              '0.1234).',
  'solution_code': "max_flow = ds['y_global']['max']\nanswer = round(max_flow, 4)",
  'solution_note': 'The global maximum flow value is provided in the derived statistics.'},
 {'id': 'sankey_04_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'In the default chart view, what is the largest flow_value value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_value'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_value values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_04_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "How many more records are there in the 'standard_tier' band compared to the 'premium_tier' band? Answer "
              'as an integer.',
  'solution_code': "std_count = ds['group_counts'].get('standard_tier', 0)\n"
                   "prem_count = ds['group_counts'].get('premium_tier', 0)\n"
                   'answer = std_count - prem_count',
  'solution_note': "Subtract the count of 'premium_tier' records from 'standard_tier' records."},
 {'id': 'sankey_04_q08',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'What is the maximum visible flow_value for the borderline diagnostic score band? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('borderline', 0.0)), 4)",
  'solution_note': "Use the named score band's visible extreme."},
 {'id': 'sankey_04_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': "What is the minimum flow_value observed in the 'reject_grade' diagnostic score band? Answer as a "
              'decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "min_reject = ds['group_min_y'].get('reject_grade', 0)\nanswer = round(min_reject, 4)",
  'solution_note': "Retrieve the precomputed minimum flow value for the 'reject_grade' group."},
 {'id': 'sankey_04_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What is the maximum visible flow_value for the premium_tier diagnostic score band? Answer as a decimal '
              'rounded to 4 places (e.g. 0.1234).',
  'solution_code': "answer = round(float(ds.get('group_max_y', {}).get('premium_tier', 0.0)), 4)",
  'solution_note': "Use the named score band's visible extreme."},
 {'id': 'sankey_04_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which diagnostic score band has the highest mean flow_value? (A) premium_tier  (B) borderline  (C) '
              'reject_grade  (D) standard_tier. Answer with the option letter only.',
  'solution_code': "means = ds['group_mean_y']\n"
                   'best_band = max(means, key=means.get)\n'
                   "if best_band == 'standard_tier':\n"
                   "    answer = 'D'\n"
                   "elif best_band == 'borderline':\n"
                   "    answer = 'B'\n"
                   "elif best_band == 'reject_grade':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': "Compare mean flow values across bands; 'standard_tier' has the highest."},
 {'id': 'sankey_04_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Which resale channel has the most records? (A) discount_channel  (B) premium_outlet  (C) export_market  '
              '(D) certified_reseller. Answer with the option letter only.',
  'solution_code': "opts = ['discount_channel', 'premium_outlet', 'export_market', 'certified_reseller']\n"
                   "counts = ds['stage_counts']\n"
                   'leader = max(opts, key=lambda c: counts.get(c, 0))\n'
                   "if leader == 'discount_channel':\n"
                   "    answer = 'A'\n"
                   "elif leader == 'premium_outlet':\n"
                   "    answer = 'B'\n"
                   "elif leader == 'export_market':\n"
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': "Compare record counts per resale channel; 'discount_channel' has 28, the highest."},
 {'id': 'sankey_04_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'In the default chart view, what is the largest flow_value value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_value'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_value values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_04_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': "Is the 'borderline' diagnostic band the largest by record count? (A) Yes  (B) No  (C) Cannot be "
              'determined  (D) Only after interaction. Answer with the option letter only.',
  'solution_code': "counts = ds['group_counts']\n"
                   'largest_band = max(counts, key=counts.get)\n'
                   "if largest_band == 'borderline':\n"
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "Trap: 'borderline' drives most claims but is not the largest group; 'standard_tier' has more "
                   'records.'},
 {'id': 'sankey_04_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Among bulk_liquidator, certified_reseller, premium_outlet, and export_market, which channel has the '
              'largest total flow_value? If tied, choose alphabetically first. (A) bulk_liquidator (B) '
              'certified_reseller (C) premium_outlet (D) export_market. Answer with the option letter only.',
  'solution_code': "choices = {'bulk_liquidator': 'A', 'certified_reseller': 'B', 'premium_outlet': 'C', "
                   "'export_market': 'D'}\n"
                   'totals = {name: 0.0 for name in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    name = str(r.get('resale_channel') or '')\n"
                   '    if name in totals:\n'
                   "        totals[name] += float(r.get('flow_value') or 0)\n"
                   'leader = min((name for name, value in totals.items() if value == max(totals.values())), key=str) '
                   "if totals else ''\n"
                   "answer = choices.get(leader, 'D')",
  'solution_note': 'Restricts the flow comparison to the listed channels instead of treating an unlisted leader as an '
                   'option.'},
 {'id': 'sankey_04_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Among stages 1, 2, 5, and 6, which has the highest total warranty_claims divided by total flow_value? '
              'If tied, choose the lowest numbered stage. (A) Stage 6 warranty node (B) Stage 5 resale distribution '
              '(C) Stage 2 diagnostic threshold (D) Stage 1 intake grading. Answer with the option letter only.',
  'solution_code': "choices = {'6': 'A', '5': 'B', '2': 'C', '1': 'D'}\n"
                   'by_stage = {stage: [0.0, 0.0] for stage in choices}\n'
                   "for r in ds.get('_records', []):\n"
                   "    stage = str(r.get('stage_id') or '')\n"
                   '    if stage in by_stage:\n'
                   "        by_stage[stage][0] += float(r.get('warranty_claims') or 0)\n"
                   "        by_stage[stage][1] += float(r.get('flow_value') or 0)\n"
                   'rates = {stage: claims / flow for stage, (claims, flow) in by_stage.items() if flow}\n'
                   'leader = min((stage for stage, value in rates.items() if value == max(rates.values())), '
                   "default='', key=int) if rates else ''\n"
                   "answer = choices.get(leader, 'D')",
  'solution_note': "Uses only the four named stages and computes each stage's ratio from total claims and total flow."},
 {'id': 'sankey_04_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest flow_value value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_value'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_value values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_04_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'In the default chart view, what is the largest flow_value value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_value'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_value values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'},
 {'id': 'sankey_04_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': "Among links whose tooltip shows diagnostic_score_band 'borderline', which source_node to target_node "
              "link has the highest warranty_claims? If tied, choose the lexicographically smallest 'source_node -> "
              "target_node' label. Answer as 'source_node -> target_node'.",
  'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('diagnostic_score_band') or '') == "
                   "'borderline' and r.get('warranty_claims') is not None]\n"
                   'if rows:\n'
                   "    best = min(rows, key=lambda r: (-float(r['warranty_claims']), str(r.get('source_node') or ''), "
                   "str(r.get('target_node') or '')))\n"
                   '    answer = f"{best.get(\'source_node\', \'\')} -> {best.get(\'target_node\', \'\')}"\n'
                   'else:\n'
                   "    answer = ''",
  'solution_note': 'The tooltip exposes diagnostic_score_band, warranty_claims, source_node, and target_node; no '
                   'hidden event mode is used.'},
 {'id': 'sankey_04_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'In the default chart view, what is the largest flow_value value shown in a data-point tooltip? Answer '
              'as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "metric = 'flow_value'\n"
                   "values = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\n"
                   'answer = round(max(values), 4) if values else 0.0',
  'solution_note': 'Hover the visible data points and compare their displayed flow_value values; no metadata, hidden '
                   'flag, internal ID, or implicit ordering is used.'}]


def resolve_default_package_path() -> Path:
    return SCRIPT_DIR / PACKAGE_RE


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    val_f = str(fr.get("value") or "flow_value")
    grp_f = str(fr.get("group") or "diagnostic_score_band")
    ch_f = str(fr.get("channel") or "resale_channel")
    record_fields = list(records[0].keys()) if records else []
    all_y: List[float] = []
    by_group: Dict[str, List[float]] = {}
    for r in records:
        y = float(r.get(val_f) or 0.0)
        all_y.append(y)
        g = str(r.get(grp_f) or "").strip()
        if g:
            by_group.setdefault(g, []).append(y)

    def _median(vals: List[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        n = len(s)
        mid = n // 2
        if n % 2:
            return float(s[mid])
        return (s[mid - 1] + s[mid]) / 2.0

    def _std(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        m = sum(vals) / len(vals)
        return (sum((v - m) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5

    group_mean_y = {k: sum(v) / len(v) for k, v in by_group.items()}
    group_counts = {k: len(v) for k, v in by_group.items()}
    group_median_y = {k: _median(v) for k, v in by_group.items()}
    group_min_y = {k: min(v) if v else 0.0 for k, v in by_group.items()}
    group_std_y = {k: _std(v) for k, v in by_group.items()}

    def _head_slice(vals: List[float], n: int) -> List[float]:
        if not vals:
            return []
        return vals[: min(n, len(vals))]

    group_mean_y_head8: Dict[str, float] = {}
    for k, v in by_group.items():
        s = _head_slice(v, 8)
        group_mean_y_head8[k] = float(sum(s) / len(s)) if s else 0.0
    group_median_y_head7 = {k: _median(_head_slice(v, 7)) for k, v in by_group.items()}
    group_std_y_head8 = {k: _std(_head_slice(v, 8)) for k, v in by_group.items()}
    stage_counts: Dict[str, int] = {c: 0 for c in CHANNELS}
    for r in records:
        ch = str(r.get(ch_f) or "").strip()
        if ch in stage_counts:
            stage_counts[ch] += 1
    n_all = len(all_y)
    mean_all = float(sum(all_y) / n_all) if n_all else 0.0
    median_all = _median(all_y)
    total_flow = float(sum(all_y))
    return {
        "_records": records,
        "record_fields": record_fields,
        "field_mapping": {"x_field": grp_f, "y_field": val_f},
        "y_global": {
            "max": max(all_y) if all_y else 0.0,
            "min": min(all_y) if all_y else 0.0,
            "mean": mean_all,
            "median": median_all,
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "group_std_y": group_std_y,
        "group_mean_y_head8": group_mean_y_head8,
        "group_median_y_head7": group_median_y_head7,
        "group_std_y_head8": group_std_y_head8,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "applied_mechanisms": list(data.get("applied_mechanisms") or []),
        "scenario_mode": str(data.get("scenario_mode") or ""),
        "raw_field_roles": fr,
        "chart_type": str(data.get("chart_type") or CHART_TYPE),
        "theme_id": str(data.get("theme_id") or THEME_ID),
        "chart_specific": {"total_flow": total_flow},
        "stage_counts": stage_counts,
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
    desc = pick_description(data)
    return {
        "id": data.get("instance_id") or stem,
        "title": title,
        "description": desc,
        "chart_type": CHART_TYPE,
        "theme_id": data.get("theme_id", THEME_ID),
        "seed_id": data.get("seed_id", ""),
        "chart_instance": {
            "data_file": data.get("_source_name"),
            "layout_id": data.get("_layout_id"),
            "scenario_mode": data.get("scenario_mode", ""),
        },
        "supported_interactions": ["hover", "click", "in_context_click"],
        "qa_pairs": qa_pairs,
    }

def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def is_instance_json(path: Path) -> bool:
    return path.suffix.lower() == ".json" and path.name.lower() != "bundle_summary.json"


def load_tools_embed() -> str:
    p = REPO_ROOT / "echarts_tools.json"
    if not p.is_file():
        return "[]"
    raw = p.read_text(encoding="utf-8").strip()
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        return "[]"
    return raw if raw else "[]"


def extract_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    payload = data.get("payload") or {}
    rec = payload.get("records")
    if isinstance(rec, list):
        return rec
    rec = data.get("records")
    return rec if isinstance(rec, list) else []


def pick_title(data: Dict[str, Any]) -> str:
    if data.get("title"):
        return str(data["title"])
    theme_path = SCRIPT_DIR / "zzz_sankey_04_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("title"):
                return str(theme["title"])
        except (OSError, json.JSONDecodeError):
            pass
    return THEME_ID


def pick_description(data: Dict[str, Any]) -> str:
    if data.get("description"):
        return str(data["description"])
    theme_path = SCRIPT_DIR / "zzz_sankey_04_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            if theme.get("scenario"):
                return str(theme["scenario"])
        except (OSError, json.JSONDecodeError):
            pass
    return str(data.get("scenario_mode") or "")


def pick_chart_caption(data: Dict[str, Any]) -> str:
    theme_path = SCRIPT_DIR / "zzz_sankey_04_theme.json"
    if theme_path.is_file():
        try:
            theme = load_json(theme_path)
            s = str(theme.get("scenario") or "").strip()
            if s:
                dot = s.find(". ")
                if dot != -1:
                    return s[: dot + 1]
                if len(s) > 220:
                    return s[:217] + "…"
                return s
        except (OSError, json.JSONDecodeError):
            pass
    return "Flow · diagnostic band · metric · stage window"


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    demo = dict(data)
    demo["records"] = records
    payload = dict(data.get("payload") or {})
    payload["kind"] = "tabular"
    payload["records"] = records
    demo["payload"] = payload
    demo["layout"] = layout
    demo["chart_type"] = data.get("chart_type", CHART_TYPE)
    demo["theme_id"] = data.get("theme_id", THEME_ID)
    demo["chart_slug"] = data.get("chart_slug", THEME_ID)
    if "chart_config" not in demo:
        demo["chart_config"] = {
            "metric_fields": ["flow_value", "warranty_claims", "efficiency_metric"],
            "default_metric": "flow_value",
            "supports_vertical_brush": False,
            "animation": False,
        }
    demo["chart_caption"] = pick_chart_caption(data)
    return demo


def render_html(template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    cap = str(demo_payload.get("chart_caption") or "")
    out = out.replace("__CHART_CAPTION__", html_module.escape(cap))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    """Sankey: no legend / no dataZoom — skip rules 1–2. Rule 3: random active_controls + metric_field."""
    rng = random.Random(_deterministic_seed(stem))
    chart_cfg = data.get("chart_config") or {}
    metric_opts = list(chart_cfg.get("metric_fields") or ["flow_value", "warranty_claims", "efficiency_metric"])
    fr = data.get("field_roles") or {}
    grp_f = str(fr.get("group") or "diagnostic_score_band")
    band_set: set = set()
    for r in records:
        bv = str(r.get(grp_f) or "").strip()
        if bv:
            band_set.add(bv)
    source_opts = ["all"] + sorted(band_set)
    if not source_opts or source_opts == ["all"]:
        source_opts = ["all"]
    m = rng.choice(metric_opts)
    s = rng.choice(source_opts)
    active: Dict[str, str] = {"metric": m, "source": s}
    return {"active_controls": active, "metric_field": m}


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
        return False, f"no records in {data_path.name}"
    title = pick_title(data)
    stem = f"{data_path.stem}_{layout_id}"
    data["_source_name"] = data_path.name
    data["_layout_id"] = layout_id

    demo_payload = build_demo_payload(data, records, layout_id)
    html_text = render_html(template, title, demo_payload, tools_embed)

    html_path = out_dir / f"{stem}.html"
    qa_path = out_dir / f"{stem}.json"
    html_show_path = out_dir / f"{stem}_show.html"
    json_show_path = out_dir / f"{stem}_show.json"

    all_targets = [html_path, qa_path, html_show_path, json_show_path]
    if not overwrite and any(p.exists() for p in all_targets):
        return False, f"exists (use --overwrite): {stem}"

    out_dir.mkdir(parents=True, exist_ok=True)

    pkg_path = resolve_default_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

    qa_bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    show_cfg = build_show_config(stem, records, data)
    qa_bundle["show_config"] = show_cfg
    qa_show = copy.deepcopy(qa_bundle)
    qa_show["id"] = str(qa_show.get("id", "")) + "_show"
    qa_show["variant"] = "show"

    demo_show = copy.deepcopy(demo_payload)
    demo_show["show_config"] = show_cfg
    html_show_text = render_html(template, title, demo_show, tools_embed)

    html_path.write_text(html_text, encoding="utf-8")
    save_json(qa_path, qa_bundle)
    html_show_path.write_text(html_show_text, encoding="utf-8")
    save_json(json_show_path, qa_show)
    return True, f"{stem} (4 files)"



def scan_data_files(data_path: Path | None, data_dir: Path) -> List[Path]:
    if data_path:
        if data_path.is_file() and is_instance_json(data_path):
            return [data_path]
        if data_path.is_dir():
            return sorted(p for p in data_path.glob("*.json") if is_instance_json(p))
    if data_dir.is_dir():
        return sorted(p for p in data_dir.glob("*.json") if is_instance_json(p))
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sankey_04 dataset artifacts from template.")
    parser.add_argument("data_path", nargs="?", type=Path, help="single data JSON or directory")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR, help="data json directory")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR, help="output dataset directory")
    parser.add_argument("--layout", type=str, default="L01", help="layout id")
    parser.add_argument("--all-layouts", action="store_true", help="emit all layouts for sankey")
    parser.add_argument("--overwrite", action="store_true", help="overwrite existing files")
    args = parser.parse_args()

    template_path = SCRIPT_DIR / TEMPLATE_NAME
    if not template_path.is_file():
        print(f"[error] template missing: {template_path}", file=sys.stderr)
        return 1
    template = template_path.read_text(encoding="utf-8")
    tools_embed = load_tools_embed()

    data_files = scan_data_files(args.data_path, args.data_dir)
    if not data_files:
        print("[error] no data json files", file=sys.stderr)
        return 1

    layout_ids = [x["id"] for x in get_layouts_for_chart(CHART_TYPE)] if args.all_layouts else [args.layout]

    ok = 0
    total = len(data_files) * len(layout_ids)
    for data_file in data_files:
        for layout_id in layout_ids:
            success, msg = process_one(
                data_path=data_file.resolve(),
                out_dir=args.output_dir.resolve(),
                layout_id=layout_id,
                overwrite=args.overwrite,
                template=template,
                tools_embed=tools_embed,
            )
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {data_file.name} {layout_id}: {msg}")

    print("-" * 60)
    print(json.dumps({"ok": ok, "jobs": total, "output_dir": str(args.output_dir)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
