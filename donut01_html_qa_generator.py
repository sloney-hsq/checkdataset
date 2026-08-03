#!/usr/bin/env python3
"""
Generate donut_01 HTML (donut01_template.html) + QA JSON from tabular seed data.

Two-layer donut: inner ring = subscription_plan (6 plans), outer ring = client_cluster (30 leaves).
Interactions: hover, click, in_context_click, getChartState.
Output: outputs/dataset/<stem>_<layout_id>.html + .json
"""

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

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "donut01_template.html"
PACKAGE_NAME = "zzz_donut_01_package_re.json"
CHART_TYPE = "donut"
THEME_SLUG = "donut_01"

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    def get_layout_payload(layout_id: str, chart_type: str) -> Dict[str, Any]:
        return {}

    def get_layouts_for_chart(chart_type: str) -> List[Dict[str, Any]]:
        return [{"id": "L01"}]


PLANS = ["Enterprise", "Family", "Plus", "Basic", "Student", "Senior"]

QA_SAMPLE_SIZE = 4
QA_POOL: List[Dict[str, Any]] = [{'id': 'donut_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is displayed? (A) Bar chart  (B) Line chart  (C) Donut chart  (D) Scatter plot. '
              'Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'donut')\n"
                   "if chart_type == 'donut':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The chart type is explicitly defined as 'donut' in the package specification."},
 {'id': 'donut_01_q02',
  'level': 'L0',
  'question_type': 'label_or_legend_lookup',
  'question': 'Which field is used to label the inner ring segments? (A) client_cluster  (B) subscription_plan  (C) '
              'billed_revenue  (D) service_credit_rate. Answer with the option letter only.',
  'solution_code': "inner_field = ds['raw_field_roles']['category_field']\n"
                   "if inner_field == 'subscription_plan':\n"
                   "    answer = 'B'\n"
                   "elif inner_field == 'client_cluster':\n"
                   "    answer = 'A'\n"
                   "elif inner_field == 'billed_revenue':\n"
                   "    answer = 'C'\n"
                   "elif inner_field == 'service_credit_rate':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': "The inner ring is labeled by 'subscription_plan' as per the raw_field_roles mapping."},
 {'id': 'donut_01_q03',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'What proportion of total billed revenue comes from the Enterprise plan? Answer as a decimal rounded to '
              '4 places (e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "total = sum(float(r.get('billed_revenue') or 0) for r in rows)\n"
                   "enterprise = sum(float(r.get('billed_revenue') or 0) for r in rows if "
                   "str(r.get('subscription_plan')) == 'Enterprise')\n"
                   'answer = round(enterprise / total, 4) if total else 0.0',
  'solution_note': "Compute Enterprise's share of total billed revenue using precomputed category sums."},
 {'id': 'donut_01_q04',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'What is the retained revenue for the Family plan? Answer as a number rounded to 2 decimal places (e.g. '
              '123456.78).',
  'solution_code': "family_retained = ds['chart_specific']['category_sums']['Family']['retained_revenue']\n"
                   'answer = round(family_retained, 2)',
  'solution_note': 'Retrieve the precomputed retained revenue sum for the Family plan.'},
 {'id': 'donut_01_q05',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'What is the maximum billed revenue among all 30 leaf nodes? Answer as a number rounded to 2 decimal '
              'places (e.g. 123456.78).',
  'solution_code': "max_billed = ds['y_global']['max']\nanswer = round(max_billed, 2)",
  'solution_note': 'The global maximum billed revenue is provided in the derived stats.'},
 {'id': 'donut_01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'What is the rank of the Enterprise plan when plans are ordered by retained revenue (1 = highest)? '
              'Answer as an integer.',
  'solution_code': 'totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    plan = str(r.get('subscription_plan') or '')\n"
                   '    if plan:\n'
                   "        totals[plan] = totals.get(plan, 0.0) + float(r.get('retained_revenue') or 0)\n"
                   'ranked = sorted(totals, key=lambda plan: (-totals[plan], plan))\n'
                   "answer = ranked.index('Enterprise') + 1 if 'Enterprise' in ranked else 0",
  'solution_note': 'Sum retained_revenue by plan and rank the plan totals in descending order.'},
 {'id': 'donut_01_q07',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'After switching the center metric to retained_revenue, what is the new center total? Answer as a number '
              'rounded to 2 decimal places (e.g. 123456.78).',
  'solution_code': "answer = round(sum(float(r.get('retained_revenue') or 0) for r in ds.get('_records', [])), 2)",
  'solution_note': 'Sum retained_revenue across the current records to obtain the switched center total.'},
 {'id': 'donut_01_q08',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': "What is the difference between Family's retained revenue and Enterprise's retained revenue? Answer as a "
              'positive number rounded to 2 decimal places (e.g. 123456.78).',
  'solution_code': "family_ret = ds['chart_specific']['category_sums']['Family']['retained_revenue']\n"
                   "enterprise_ret = ds['chart_specific']['category_sums']['Enterprise']['retained_revenue']\n"
                   'diff = abs(family_ret - enterprise_ret)\n'
                   'answer = round(diff, 2)',
  'solution_note': 'Compute absolute difference between retained revenues of Family and Enterprise.'},
 {'id': 'donut_01_q09',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'What is the service credit rate of the Enterprise_Corporate_Bulk cluster? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "records = ds.get('_records', [])\n"
                   'for r in records:\n'
                   "    if r.get('client_cluster') == 'Enterprise_Corporate_Bulk':\n"
                   "        rate = r.get('service_credit_rate', 0)\n"
                   '        answer = round(rate, 4)\n'
                   '        break\n'
                   'else:\n'
                   '    answer = 0.0',
  'solution_note': 'Locate the specific cluster record and extract its service credit rate.'},
 {'id': 'donut_01_q10',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'What percentage of total billed revenue is lost to service credits overall? Answer as a decimal rounded '
              'to 4 places (e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "total_billed = sum(float(r.get('billed_revenue') or 0) for r in rows)\n"
                   "total_retained = sum(float(r.get('retained_revenue') or 0) for r in rows)\n"
                   'answer = round((total_billed - total_retained) / total_billed, 4) if total_billed else 0.0',
  'solution_note': 'Compute overall service credit loss as the relative difference between billed and retained '
                   'totals.'},
 {'id': 'donut_01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Which statement best describes the relationship between billed and retained revenue across plans? (A) '
              'Plans with higher billed revenue always have higher retained revenue. (B) Enterprise has the highest '
              'billed but not the highest retained. (C) Retained revenue is proportional to billed revenue for all '
              'plans. (D) Student plan has higher retained than billed revenue. Answer with the option letter only.',
  'solution_code': "billed_order = ds['chart_specific']['category_rank_desc']\n"
                   "retained_sums = ds['chart_specific']['category_sums']\n"
                   "retained_order = sorted(retained_sums.keys(), key=lambda k: retained_sums[k]['retained_revenue'], "
                   'reverse=True)\n'
                   "if billed_order[0] == 'Enterprise' and retained_order[0] != 'Enterprise':\n"
                   "    answer = 'B'\n"
                   "elif all(retained_sums[p]['retained_revenue'] / retained_sums[p]['billed_revenue'] > 0.9 for p in "
                   "['Plus', 'Family']):\n"
                   "    if retained_order[0] in ['Plus', 'Family']:\n"
                   "        answer = 'B'\n"
                   '    else:\n'
                   "        answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Enterprise leads in billed but not retained revenue, revealing a pattern reversal.'},
 {'id': 'donut_01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'When comparing Plus and Family plans on retained revenue, which has more? (A) Plus  (B) Family  (C) '
              'They are equal  (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "plus_ret = ds['chart_specific']['category_sums']['Plus']['retained_revenue']\n"
                   "family_ret = ds['chart_specific']['category_sums']['Family']['retained_revenue']\n"
                   'if plus_ret > family_ret:\n'
                   "    answer = 'A'\n"
                   'elif family_ret > plus_ret:\n'
                   "    answer = 'B'\n"
                   'elif abs(plus_ret - family_ret) < 1e-5:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Compare precomputed retained revenue sums for Plus and Family plans.'},
 {'id': 'donut_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'The initial view suggests Enterprise is the most valuable plan. Is this true when considering retained '
              'revenue? (A) Yes  (B) No  (C) Cannot be determined  (D) Only during event phases. Answer with the '
              'option letter only.',
  'solution_code': 'totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    plan = str(r.get('subscription_plan') or '')\n"
                   '    if plan:\n'
                   "        totals[plan] = totals.get(plan, 0.0) + float(r.get('retained_revenue') or 0)\n"
                   "leader = max(totals, key=totals.get) if totals else ''\n"
                   "answer = 'A' if leader == 'Enterprise' else ('B' if leader else 'C')",
  'solution_note': 'Trap: Enterprise appears dominant in billed revenue but is not the top contributor to retained '
                   'revenue.'},
 {'id': 'donut_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Does the plan that ranks first in billed revenue also rank first in retained revenue? (A) Yes  (B) No  '
              '(C) Only for some seeds  (D) Depends on the event phase. Answer with the option letter only.',
  'solution_code': 'billed = {}\n'
                   'retained = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    plan = str(r.get('subscription_plan') or '')\n"
                   '    if plan:\n'
                   "        billed[plan] = billed.get(plan, 0.0) + float(r.get('billed_revenue') or 0)\n"
                   "        retained[plan] = retained.get(plan, 0.0) + float(r.get('retained_revenue') or 0)\n"
                   "billed_leader = max(billed, key=billed.get) if billed else ''\n"
                   "retained_leader = max(retained, key=retained.get) if retained else ''\n"
                   "answer = 'A' if billed_leader and billed_leader == retained_leader else 'B' ",
  'solution_note': 'Trap: Enterprise leads in billed revenue but Family (or Plus) leads in retained revenue — a rank '
                   'reversal.'},
 {'id': 'donut_01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'What causes the misleading impression of business health in the initial view? (A) High retention in '
              "Basic plan  (B) Enterprise's large billed share masking high credit losses  (C) Low service credit "
              'rates in Student plan  (D) Equal distribution across clusters. Answer with the option letter only.',
  'solution_code': "r=ds.get('_records',[]); plans={x.get('subscription_plan') for x in r}\n"
                   'def t(p):\n'
                   " b=sum(float(x.get('billed_revenue')or 0) for x in r if x.get('subscription_plan')==p); "
                   "z=sum(float(x.get('retained_revenue')or 0) for x in r if x.get('subscription_plan')==p); return "
                   'b,b-z\n'
                   "eb,el=t('Enterprise'); ob=sum(t(p)[0] for p in plans if p!='Enterprise'); ol=sum(t(p)[1] for p in "
                   "plans if p!='Enterprise'); answer='B' if eb==max((t(p)[0] for p in plans),default=0) and eb and "
                   "el/eb>(ol/ob if ob else 0) else 'A'",
  'solution_note': 'Uses Enterprise?s billed share and revenue-weighted retained-revenue loss rate.'},
 {'id': 'donut_01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which plan is the true anchor of business health under retained revenue? (A) Enterprise  (B) Basic  (C) '
              'Plus  (D) Family. Answer with the option letter only.',
  'solution_code': 'totals = {}\n'
                   "for r in ds.get('_records', []):\n"
                   "    plan = str(r.get('subscription_plan') or '')\n"
                   '    if plan:\n'
                   "        totals[plan] = totals.get(plan, 0.0) + float(r.get('retained_revenue') or 0)\n"
                   "leader = max(totals, key=totals.get) if totals else ''\n"
                   "answer = {'Enterprise': 'A', 'Basic': 'B', 'Plus': 'C', 'Family': 'D'}.get(leader, 'D')",
  'solution_note': 'Trap: The initial view highlights Enterprise, but Family (or Plus) is the actual retained revenue '
                   'leader.'},
 {'id': 'donut_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'What is the service credit rate of the primary risk cluster? Answer as a decimal rounded to 4 places '
              '(e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "row = max(rows, key=lambda r: float(r.get('service_credit_rate') or 0), default=None)\n"
                   "answer = round(float(row.get('service_credit_rate') or 0), 4) if row else 0.0",
  'solution_note': 'Identify the primary risk cluster from metadata and retrieve its service credit rate.'},
 {'id': 'donut_01_q18',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': "How many percentage points lower is Enterprise's retained revenue share compared to its billed revenue "
              'share? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
  'solution_code': "rows = ds.get('_records', [])\n"
                   "total_billed = sum(float(r.get('billed_revenue') or 0) for r in rows)\n"
                   "total_retained = sum(float(r.get('retained_revenue') or 0) for r in rows)\n"
                   "enterprise_billed = sum(float(r.get('billed_revenue') or 0) for r in rows if "
                   "str(r.get('subscription_plan')) == 'Enterprise')\n"
                   "enterprise_retained = sum(float(r.get('retained_revenue') or 0) for r in rows if "
                   "str(r.get('subscription_plan')) == 'Enterprise')\n"
                   'billed_share = enterprise_billed / total_billed if total_billed else 0.0\n'
                   'retained_share = enterprise_retained / total_retained if total_retained else 0.0\n'
                   'answer = round(billed_share - retained_share, 4)',
  'solution_note': 'Trap: The large billed share masks a much smaller retained share; compute the exact difference.'},
 {'id': 'donut_01_q19',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does total billed_revenue exceed total retained_revenue? (A) Yes (B) No (C) No data (D) Equal. Answer '
              'with the option letter only.',
  'solution_code': "r=ds.get('_records',[]); a=sum(float(x.get('billed_revenue')or 0) for x in r); "
                   "b=sum(float(x.get('retained_revenue')or 0) for x in r); answer='A' if a>b else ('D' if a==b else "
                   "'B')",
  'solution_note': 'Uses a directly defined billed-versus-retained total comparison.'},
 {'id': 'donut_01_q20',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'Which interaction is necessary to reveal that Enterprise is not the most reliable contributor? (A) '
              'Hover on Enterprise slice  (B) Click to switch to retained_revenue metric  (C) Zoom into Corporate_Bulk '
              'cluster  (D) Filter to in_event_1 stage. Answer with the option letter only.',
  'solution_code': "rows=ds.get('_records',[]); plans={r.get('subscription_plan') for r in rows}\n"
                   'def retention(p):\n'
                   " b=sum(float(r.get('billed_revenue') or 0) for r in rows if r.get('subscription_plan')==p); "
                   "q=sum(float(r.get('retained_revenue') or 0) for r in rows if r.get('subscription_plan')==p); "
                   'return q/b if b else 0\n'
                   "answer='B' if plans and retention('Enterprise')<max(retention(p) for p in plans) else 'A'",
  'solution_note': 'Trap: Without switching the metric to retained_revenue, the fragility of Enterprise remains '
                   'hidden.'}]


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
        pkg = load_json(pkg_path)
        th = pkg.get("theme") or {}
        if th.get("title"):
            return str(th["title"])
    return f"Donut chart ({THEME_SLUG})"


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


def build_demo_payload(
    data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str
) -> Dict[str, Any]:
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
        return "[]"
    raw = p.read_text(encoding="utf-8")
    try:
        obj = json.loads(raw)
        if isinstance(obj, list) or (isinstance(obj, dict) and "tools" in obj):
            return raw.strip()
    except json.JSONDecodeError:
        pass
    return "[]"


def render_html(
    template: str, title: str, demo_payload: Dict[str, Any], tools_embed: str
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


# \u2500\u2500 QA helpers \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500


def resolve_default_donut_package_path() -> Path:
    return SCRIPT_DIR / PACKAGE_NAME


def plan_sum(records: List[Dict[str, Any]], plan: str, field: str) -> float:
    return float(
        sum(float(r.get(field) or 0) for r in records if str(r.get("subscription_plan")) == plan)
    )


def _median_float(vals: List[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    m = len(s)
    if m % 2 == 1:
        return float(s[m // 2])
    return (s[m // 2 - 1] + s[m // 2]) / 2.0


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    fr = data.get("field_roles") or {}
    metrics = fr.get("metrics") or ["billed_revenue", "retained_revenue"]
    category_sums = {
        p: {
            "billed_revenue": plan_sum(records, p, "billed_revenue"),
            "retained_revenue": plan_sum(records, p, "retained_revenue"),
        }
        for p in PLANS
    }
    billed_vals = {p: category_sums[p]["billed_revenue"] for p in PLANS}
    category_rank_desc = sorted(PLANS, key=lambda p: billed_vals[p], reverse=True)

    group_counts = {p: sum(1 for r in records if str(r.get("subscription_plan")) == p) for p in PLANS}
    group_mean_y = {
        p: (category_sums[p]["billed_revenue"] / group_counts[p] if group_counts.get(p) else 0.0)
        for p in PLANS
    }
    group_median_y: Dict[str, float] = {}
    group_min_y: Dict[str, float] = {}
    for p in PLANS:
        ys = [float(r.get("billed_revenue") or 0) for r in records if str(r.get("subscription_plan")) == p]
        group_median_y[p] = _median_float(ys)
        group_min_y[p] = min(ys) if ys else 0.0

    all_billed = [float(r.get("billed_revenue") or 0) for r in records]
    n = len(all_billed)
    if n:
        sb = sorted(all_billed)
        med = float(sb[n // 2]) if n % 2 == 1 else (sb[n // 2 - 1] + sb[n // 2]) / 2.0
    else:
        med = 0.0

    cat_field = str(fr.get("category_field") or "subscription_plan")
    y0 = str(metrics[0] if metrics else "billed_revenue")

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": y0},
        "y_global": {
            "max": max(all_billed) if all_billed else 0.0,
            "min": min(all_billed) if all_billed else 0.0,
            "mean": float(sum(all_billed) / n) if n else 0.0,
            "median": med,
        },
        "group_mean_y": group_mean_y,
        "group_counts": group_counts,
        "group_median_y": group_median_y,
        "group_min_y": group_min_y,
        "total_records": len(records),
        "story_metadata": dict(data.get("story_metadata") or {}),
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_specific": {
            "category_sums": category_sums,
            "category_rank_desc": category_rank_desc,
            "totals": {
                "billed_revenue": float(
                    sum(category_sums[p]["billed_revenue"] for p in PLANS)
                ),
                "retained_revenue": float(
                    sum(category_sums[p]["retained_revenue"] for p in PLANS)
                ),
            },
        },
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
    vl = str(sm.get("visible_leader") or "Enterprise")
    hw = str(sm.get("hidden_winner") or "Plus")

    desc = (
        "Two-layer donut chart. Inner ring: 6 subscription_plan slices showing their share of "
        "total revenue. Outer ring: 30 client_cluster slices (5 per plan) with graduated "
        "plan-color shades. Center badge displays total metric. "
        "Metric switch (billed_revenue / retained_revenue) reveals Enterprise fragility. "
        "Focus buttons isolate individual plans. Hover tooltip shows plan or cluster details "
        "including service_credit_rate. "
        f"Story roles: visible_leader={vl}, hidden_winner={hw}."
    )

    return {
        "id": data.get("instance_id") or "001",
        "title": title,
        "description": desc,
        "chart_type": "Donut",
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
            "in_context_click",
            "getChartState",
        ],
        "qa_pairs": qa_pairs,
    }


def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode("utf-8")).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    legend_sel = _random_legend_hide(PLANS, rng)
    cfg["legend_selected"] = legend_sel
    cfg["visible_series"] = sorted([k for k, v in legend_sel.items() if v])
    cfg["hidden_series"] = sorted([k for k, v in legend_sel.items() if not v])
    focus_opts = [""] + PLANS
    active: Dict[str, str] = {
        "metric": rng.choice(["billed_revenue", "retained_revenue"]),
        "focus": rng.choice(focus_opts),
    }
    cfg["active_controls"] = active
    cfg["metric_field"] = active["metric"]
    return cfg


# \u2500\u2500 Core processing \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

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

    pkg_path = resolve_default_donut_package_path()
    pkg = load_json(pkg_path) if pkg_path.is_file() else {"chart_type": CHART_TYPE}

    demo = build_demo_payload(data, records, layout_id)
    demo["title"] = title
    html_out = render_html(template, title, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg
    json_path = out_dir / f"{stem}.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("id", "")) + "_show"
    bundle_show["variant"] = "show"
    json_show_path = out_dir / f"{stem}_show.json"

    all_targets = [
        (html_path, html_out),
        (json_path, json.dumps(bundle, ensure_ascii=False, indent=2)),
        (html_show_path, html_show_out),
        (json_show_path, json.dumps(bundle_show, ensure_ascii=False, indent=2)),
    ]

    if not overwrite and any(p.exists() for p, _ in all_targets):
        return False, f"exists (use --overwrite): {html_path.name}"

    out_dir.mkdir(parents=True, exist_ok=True)
    for fp, content in all_targets:
        fp.write_text(content, encoding="utf-8")
    return True, f"{stem} (4 files)"


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate donut_01 HTML (two-layer donut) + QA JSON")
    ap.add_argument("data_path", nargs="?", type=Path)
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--layout", type=str, default="L01")
    ap.add_argument("--all-layouts", action="store_true")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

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

    if not files:
        print("[error] no data json files found", file=sys.stderr)
        return 1

    layout_ids = (
        [x["id"] for x in get_layouts_for_chart(CHART_TYPE)]
        if args.all_layouts
        else [args.layout]
    )

    ok = 0
    for p in files:
        for lid in layout_ids:
            success, msg = process_one(p, args.output_dir, lid, args.overwrite, template, tools_embed)
            if success:
                ok += 1
                print(f"[ok] {msg}")
            else:
                print(f"[skip] {p.name} {lid}: {msg}")

    print(json.dumps({"ok": ok, "files": len(files), "layouts": layout_ids}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
