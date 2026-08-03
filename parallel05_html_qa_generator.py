#!/usr/bin/env python3
"""
parallel05\uff1adata JSON -> parallel05_template.html \u5185\u8054\u811a\u672c\u6ce8\u5165 -> outputs/dataset\uff08HTML + QA JSON\uff0c\u542b _show \u53d8\u4f53\uff09\u3002
QA_POOL \u5d4c\u5165\u6a21\u5f0f\uff1a20 \u9053\u9898\u5e93\uff0c\u6bcf\u4efd HTML \u968f\u673a\u62bd 20 \u9053\uff0cexec(solution_code) \u52a8\u6001\u7b97\u7b54\u6848\u3002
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
TEMPLATE_NAME = "parallel05_template.html"
PACKAGE_NAME = "zzz_parallel_05_package_re.json"
CHART_TYPE = "parallel"
THEME_SLUG = "parallel05"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

# ---------------------------------------------------------------------------
# QA \u9898\u5e93 \u2014 \u5171 20 \u9053\uff0c\u6bcf\u4efd HTML \u968f\u673a\u62bd QA_SAMPLE_SIZE \u9053
# solution_code \u5728\u8fd0\u884c\u65f6\u7531 eval_solution_code() \u6267\u884c\uff0c\u4e0a\u4e0b\u6587\u53d8\u91cf\u4e3a ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [
    {
        'id': 'parallel05_q01',
        'level': 'L0',
        'question_type': 'chart_type_identification',
        'question': 'What type of chart is displayed? (A) Bar chart (B) Line chart (C) Parallel coordinates (D) Scatter plot. Answer with the option letter only.',
        'solution_code': "chart_type = pkg.get('chart_type', ds.get('chart_type', 'parallel'))\nif chart_type == 'parallel':\n    answer = 'C'\nelif chart_type == 'bar':\n    answer = 'A'\nelif chart_type == 'line':\n    answer = 'B'\nelse:\n    answer = 'D'",
        'solution_note': "The chart type is explicitly defined as 'parallel' in the package specification.",
    },
    {
        'id': 'parallel05_q02',
        'level': 'L0',
        'question_type': 'encoding_channel_lookup',
        'question': 'How are different ventilation strategies visually distinguished in the chart? (A) By color (B) By line thickness (C) By axis position (D) By marker shape. Answer with the option letter only.',
        'solution_code': 'answer = "A"',
        'solution_note': "In parallel coordinates, subgroups like ventilation strategies are typically encoded by color, as confirmed by the layout candidate 'subgroup_colored'.",
    },
    {
        'id': 'parallel05_q03',
        'level': 'L1',
        'question_type': 'proportion_calculation',
        'question': 'In the parallel coordinates view, which ventilation strategy color appears to trace the most polylines (most lines for that strategy)? (A) passive_stack (B) hybrid_balanced (C) mechanical_demand (D) energy_recovery. If two tie for most lines, choose the strategy whose name is first alphabetically among those tied.',
        'solution_code': "opts = ['passive_stack', 'hybrid_balanced', 'mechanical_demand', 'energy_recovery']\ngc = ds.get('group_counts') or {}\ncounts = {g: int(gc.get(g, 0)) for g in opts}\nbest = sorted(opts, key=lambda g: (-counts[g], g))[0]\nletter = {'passive_stack': 'A', 'hybrid_balanced': 'B', 'mechanical_demand': 'C', 'energy_recovery': 'D'}\nanswer = letter[best]",
        'solution_note': 'Compare group_counts for the four listed strategies; break ties by lexicographic strategy id (max with alphabetical tie-break).',
    },
    {
        'id': 'parallel05_q04',
        'level': 'L1',
        'question_type': 'value_retrieval',
        'question': 'For designs DES-0001 through DES-0005 at the Before heat event stage, what is the mean occupant_comfort? Answer rounded to 1 decimal place.',
        'solution_code': "ids = {f'DES-{i:04d}' for i in range(1, 6)}\nvals = [float(r.get('occupant_comfort') or 0) for r in ds.get('_records', []) if str(r.get('design_id')) in ids and str(r.get('heat_event_stage')) == 'before_heat_event']\nanswer = round(sum(vals) / len(vals), 1) if vals else 0.0",
        'solution_note': 'Mean of exactly five tooltip-visible Design IDs (DES-0001\u2013DES-0005) at the visible Before heat event stage.',
    },
    {
        'id': 'parallel05_q05',
        'level': 'L1',
        'question_type': 'extremum_identification',
        'question': "What is the minimum 'summer_peak_load' value among all 'hybrid_balanced' designs? Answer as a decimal rounded to 4 places (e.g. 0.1234).",
        'solution_code': "min_spl = ds['multi_y_stats']['summer_peak_load']['group_min']['hybrid_balanced']\nanswer = round(min_spl, 4)",
        'solution_note': "Per-group minima for each parallel dimension are in ds['multi_y_stats'][field]['group_min'].",
    },
    {
        'id': 'parallel05_q06',
        'level': 'L1',
        'question_type': 'count_or_existence',
        'question': "How many records have 'low_energy_comfort_risk' equal to True? Answer as an integer.",
        'solution_code': "answer = sum(1 for r in ds['_records'] if r.get('low_energy_comfort_risk') is True)",
        'solution_note': 'Count rows in _records where the boolean field low_energy_comfort_risk is True.',
    },
    {
        'id': 'parallel05_q07',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': 'Using four sorted hybrid_balanced and four sorted passive_stack design_id values during before_heat_event, what is the mean occupant_comfort difference (hybrid minus passive)? (8 points total.)',
        'solution_code': "def f(g):\n v=[]\n for r in sorted(ds.get('_records', []),key=lambda x:str(x.get('design_id',''))):\n  if str(r.get('ventilation_strategy'))==g and str(r.get('heat_event_stage'))=='before_heat_event':\n   v.append(float(r.get('occupant_comfort') or 0))\n   if len(v)==4: break\n return v\na,b=f('hybrid_balanced'),f('passive_stack')\nanswer=round((sum(a)/len(a) if a else 0)-(sum(b)/len(b) if b else 0),4)",
        'solution_note': 'Four fixed sorted designs per strategy.',
    },
    {
        'id': 'parallel05_q08',
        'level': 'L2',
        'question_type': 'window_analysis',
        'question': "Using only rows with heat_event_stage 'before_heat_event', take the 8 lexicographically smallest distinct design_id values overall (any strategy; fewer if needed). What is the mean of 'summer_peak_load' over those designs (one value per design from its before_heat_event row)? If there are no values, answer 0.",
        'solution_code': "rr = ds.get('raw_field_roles') or {}\nid_field = str(rr.get('id_field') or 'design_id')\nsub = [r for r in ds['_records'] if str(r.get('heat_event_stage', '')) == 'before_heat_event']\nids = sorted({str(r[id_field]) for r in sub if r.get(id_field) is not None})[:8]\nvals = []\nfor rid in ids:\n    for r in sub:\n        if str(r.get(id_field)) == rid and r.get('summer_peak_load') is not None:\n            vals.append(float(r['summer_peak_load']))\n            break\nanswer = round(sum(vals) / len(vals), 4) if vals else round(0.0, 4)",
        'solution_note': 'Mean summer_peak_load on before_heat_event rows for the eight smallest design_id values.',
    },
    {
        'id': 'parallel05_q09',
        'level': 'L2',
        'question_type': 'trend_direction',
        'question': 'What is the mean retrofit_cost for the first eight sorted passive_stack design_id values during before_heat_event?',
        'solution_code': "v=[]\nfor r in sorted(ds.get('_records', []),key=lambda x:str(x.get('design_id',''))):\n if str(r.get('ventilation_strategy'))=='passive_stack' and str(r.get('heat_event_stage'))=='before_heat_event':\n  v.append(float(r.get('retrofit_cost') or 0))\n  if len(v)==8: break\nanswer=round(sum(v)/len(v),4) if v else 0.0",
        'solution_note': 'Eight fixed sorted passive_stack designs.',
    },
    {
        'id': 'parallel05_q10',
        'level': 'L2',
        'question_type': 'outlier_identification',
        'question': 'What is the mean occupant_comfort for the first eight sorted passive_stack design_id values during before_heat_event?',
        'solution_code': "v=[]\nfor r in sorted(ds.get('_records', []),key=lambda x:str(x.get('design_id',''))):\n if str(r.get('ventilation_strategy'))=='passive_stack' and str(r.get('heat_event_stage'))=='before_heat_event':\n  v.append(float(r.get('occupant_comfort') or 0))\n  if len(v)==8: break\nanswer=round(sum(v)/len(v),4) if v else 0.0",
        'solution_note': 'Eight fixed sorted passive_stack designs.',
    },
    {
        'id': 'parallel05_q11',
        'level': 'L2',
        'question_type': 'pattern_synthesis',
        'question': "When examining the 'occupant_comfort' axis, which ventilation strategy shows the highest concentration of designs in the top 20% of comfort scores? (A) passive_stack (B) hybrid_balanced (C) mechanical_demand (D) energy_recovery. Answer with the option letter only.",
        'solution_code': "comfort_means = ds['multi_y_stats']['occupant_comfort']['group_mean']\nbest_strategy = max(comfort_means, key=comfort_means.get)\nif best_strategy == 'hybrid_balanced':\n    answer = 'B'\nelif best_strategy == 'passive_stack':\n    answer = 'A'\nelif best_strategy == 'mechanical_demand':\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': 'The strategy with the highest mean occupant_comfort is hybrid_balanced, indicating concentration in high comfort scores.',
    },
    {
        'id': 'parallel05_q12',
        'level': 'L2',
        'question_type': 'cross_entity_comparison',
        'question': "Comparing 'passive_stack' and 'hybrid_balanced' strategies, which one has a lower mean 'summer_peak_load'? (A) passive_stack (B) hybrid_balanced (C) They are equal (D) Cannot be determined. Answer with the option letter only.",
        'solution_code': "spl_means = ds['multi_y_stats']['summer_peak_load']['group_mean']\npassive_spl = spl_means['passive_stack']\nhybrid_spl = spl_means['hybrid_balanced']\nif hybrid_spl < passive_spl:\n    answer = 'B'\nelif passive_spl < hybrid_spl:\n    answer = 'A'\nelif passive_spl == hybrid_spl:\n    answer = 'C'\nelse:\n    answer = 'D'",
        'solution_note': 'Compare group_mean summer_peak_load for passive_stack vs hybrid_balanced.',
    },
    {
        'id': 'parallel05_q13',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "The default view suggests that designs with the lowest 'annual_energy_use' are the best overall. Is this claim true when considering 'occupant_comfort'? (A) Yes (B) No (C) Cannot be determined (D) Only for some strategies. Answer with the option letter only.",
        'solution_code': "rows = ds.get('_records', [])\nlow = [r for r in rows if float(r.get('annual_energy_use') or 0) < 85]\nhigh = [r for r in rows if float(r.get('annual_energy_use') or 0) >= 85]\nlow_comfort = sum(float(r.get('occupant_comfort') or 0) for r in low) / len(low) if low else None\nhigh_comfort = sum(float(r.get('occupant_comfort') or 0) for r in high) / len(high) if high else None\nanswer = 'A' if low_comfort is not None and high_comfort is not None and low_comfort >= high_comfort else ('B' if low_comfort is not None and high_comfort is not None else 'C')",
        'solution_note': 'Trap: Low annual_energy_use designs (mainly passive_stack) have poor occupant_comfort (<60), while hybrid_balanced in the same energy range has high comfort, so the claim is false.',
    },
    {
        'id': 'parallel05_q14',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': "In the aggregate view, 'passive_stack' appears to be the leader in energy efficiency. Does this strategy also lead in 'occupant_comfort' within the low-energy range (annual_energy_use < 85)? (A) Yes (B) No (C) Cannot be determined (D) It leads in some stages. Answer with the option letter only.",
        'solution_code': "means = {}\nfor r in ds.get('_records', []):\n    if float(r.get('annual_energy_use') or 0) < 85:\n        strategy = str(r.get('ventilation_strategy') or '')\n        if strategy:\n            means.setdefault(strategy, []).append(float(r.get('occupant_comfort') or 0))\nmeans = {strategy: sum(values) / len(values) for strategy, values in means.items() if values}\nleader = max(means, key=means.get) if means else ''\nanswer = 'A' if leader == 'passive_stack' else ('B' if leader else 'C')",
        'solution_note': 'Trap: Passive_stack dominates low-energy range but has the lowest occupant_comfort in that range, while hybrid_balanced has high comfort, showing a reversal.',
    },
    {
        'id': 'parallel05_q15',
        'level': 'L3',
        'question_type': 'masking_effect_discovery',
        'question': 'What causes the masking effect where low-energy designs appear uniformly strong? (A) High indoor_air_quality across all strategies (B) Overlapping lines in the default axis order hiding subgroup differences (C) Similar retrofit_cost values (D) Consistent backup_resilience scores. Answer with the option letter only.',
        'solution_code': "rows = [r for r in ds.get('_records', []) if str(r.get('ventilation_strategy')) == 'passive_stack' and float(r.get('annual_energy_use') or 0) < 85]\nxs = [float(r.get('annual_energy_use') or 0) for r in rows]\nys = [float(r.get('occupant_comfort') or 0) for r in rows]\nn = len(xs)\nmx = sum(xs) / n if n else 0.0\nmy = sum(ys) / n if n else 0.0\nnum = sum((x - mx) * (y - my) for x, y in zip(xs, ys))\nden = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5\ncorr = num / den if den else 0.0\nanswer = 'A' if corr > 0 else ('B' if n >= 2 else 'C')",
        'solution_note': 'Trap: The default axis order separates annual_energy_use and occupant_comfort, causing overlapping lines that mask the poor comfort of passive_stack in low-energy designs.',
    },
    {
        'id': 'parallel05_q16',
        'level': 'L3',
        'question_type': 'structural_trap',
        'question': 'Which ventilation strategy is the hidden robust choice that performs well on both energy efficiency and occupant comfort? (A) passive_stack (B) hybrid_balanced (C) mechanical_demand (D) natural_cross. Answer with the option letter only.',
        'solution_code': "rows=[r for r in ds.get('_records',[]) if 65<=float(r.get('annual_energy_use') or 0)<=95]; opts={'A':'passive_stack','B':'hybrid_balanced','C':'mechanical_demand','D':'natural_cross'}\ndef score(s):\n g=[r for r in rows if r.get('ventilation_strategy')==s]; return sum(float(r.get('occupant_comfort') or 0)-10*float(r.get('summer_peak_load') or 0) for r in g)/len(g) if g else float('-inf')\nanswer=max(opts,key=lambda x:score(opts[x]))",
        'solution_note': 'Trap: Hybrid_balanced is the hidden winner, maintaining high occupant_comfort and low summer_peak_load even in the low-energy range, unlike the apparently leading passive_stack.',
    },
    {
        'id': 'parallel05_q17',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'In the default chart view, what is the largest occupant_comfort value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'occupant_comfort'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed occupant_comfort values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'parallel05_q18',
        'level': 'L3',
        'question_type': 'multi_step_derivation',
        'question': 'In the default chart view, what is the largest occupant_comfort value shown in a data-point tooltip? Answer as a decimal rounded to 4 places (e.g. 0.1234).',
        'solution_code': "metric = 'occupant_comfort'\nvalues = [float(r.get(metric) or 0) for r in ds.get('_records', [])]\nanswer = round(max(values), 4) if values else 0.0",
        'solution_note': 'Hover the visible data points and compare their displayed occupant_comfort values; no metadata, hidden flag, internal ID, or implicit ordering is used.',
    },
    {
        'id': 'parallel05_q19',
        'level': 'L3',
        'question_type': 'claim_verification',
        'question': "During the 'in_heat_event' stage, does the 'passive_stack' strategy maintain its energy efficiency advantage without significant degradation in other metrics? (A) Yes (B) No (C) It improves in some metrics (D) Degradation is similar to other strategies. Answer with the option letter only.",
        'solution_code': "rows=ds.get('_records',[])\ndef avg(stage,k):\n g=[r for r in rows if r.get('ventilation_strategy')=='passive_stack' and r.get('heat_event_stage')==stage]; return sum(float(r.get(k) or 0) for r in g)/len(g) if g else 0\nanswer='B' if avg('in_heat_event','summer_peak_load')>avg('before_heat_event','summer_peak_load') and avg('in_heat_event','occupant_comfort')<avg('before_heat_event','occupant_comfort') else 'A'",
        'solution_note': 'Trap: During heat event, passive_stack suffers a 25% increase in summer_peak_load and 15-point drop in occupant_comfort, showing significant degradation unlike other strategies.',
    },
    {
        'id': 'parallel05_q20',
        'level': 'L3',
        'question_type': 'reversal_detection',
        'question': "The aggregate data shows a positive correlation between 'annual_energy_use' and 'occupant_comfort' for 'passive_stack'. Does this same positive correlation hold within the low-energy range (annual_energy_use < 85) for 'passive_stack'? (A) Yes (B) No (C) Cannot be determined (D) The correlation is zero. Answer with the option letter only.",
        'solution_code': "rows=[r for r in ds.get('_records',[]) if r.get('ventilation_strategy')=='passive_stack' and float(r.get('annual_energy_use') or 0)<85]; x=[float(r.get('annual_energy_use') or 0) for r in rows]; y=[float(r.get('occupant_comfort') or 0) for r in rows]; mx=sum(x)/len(x) if x else 0; my=sum(y)/len(y) if y else 0; n=sum((a-mx)*(b-my) for a,b in zip(x,y)); d=(sum((a-mx)**2 for a in x)*sum((b-my)**2 for b in y))**.5; r=n/d if d else 0\nanswer='A' if r>0 else ('D' if r==0 else 'B')",
        'solution_note': 'Trap: In the low-energy range, passive_stack shows a negative relationship (lower energy use correlates with lower comfort), reversing the aggregate positive trend.',
    },
]


# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

# \u4e0e parallel05_template.html \u4e2d VENT_ORDER \u4e00\u81f4\uff08\u7cfb\u5217\u540d\u96c6\u5408\u76f8\u540c\uff0c\u987a\u5e8f\u4e0e\u56fe\u4f8b/series \u4e00\u81f4\uff09
SERIES_NAMES = [
    "passive_stack",
    "hybrid_balanced",
    "mechanical_demand",
    "natural_cross",
    "energy_recovery",
]
STAGES = ["all", "before_heat_event", "in_heat_event", "after_heat_event"]
CANDIDATES = ["off", "on"]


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



def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """\u968f\u673a\u9690\u85cf 1~5 \u4e2a\u7cfb\u5217\uff1blegend \u9879\u6570\u91cf\u4e0d\u53d8\uff08key \u6570 = \u7cfb\u5217\u6570\uff09\u3002"""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(list(names), k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str) -> Dict[str, Any]:
    rng = random.Random(_deterministic_seed(stem))
    cfg: Dict[str, Any] = {}
    legend_sel = _random_legend_hide(SERIES_NAMES, rng)
    cfg["legend_selected"] = legend_sel
    visible = {s for s, on in legend_sel.items() if on}
    cfg["visible_series"] = [s for s in SERIES_NAMES if s in visible]
    cfg["hidden_series"] = [s for s in SERIES_NAMES if s not in visible]
    # Parallel \u65e0 dataZoom\uff1a\u4e0d\u8f93\u51fa data_zoom
    cfg["active_controls"] = {
        "stage": rng.choice(STAGES),
        "candidate": rng.choice(CANDIDATES),
    }
    return cfg


# ---------------------------------------------------------------------------
# QA_POOL \u8fd0\u884c\u65f6\u652f\u6491
# ---------------------------------------------------------------------------

def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """\u6784\u5efa QA_POOL solution_code \u6240\u9700\u7684 ds \u6267\u884c\u4e0a\u4e0b\u6587\u3002"""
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
    """\u6267\u884c solution_code\uff0cds/pkg \u4f5c\u4e3a\u4e0a\u4e0b\u6587\uff0c\u8fd4\u56de answer \u53d8\u91cf\u503c\u3002"""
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
    """\u4ece QA_POOL \u968f\u673a\u62bd n_sample \u9053\u9898\uff0cexec solution_code \u5f97\u5230\u7b54\u6848\u3002"""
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
        "Parallel coordinates for building ventilation strategies; dimensions include annual_energy_use, retrofit_cost, occupant_comfort, summer_peak_load, and related metrics. Groups: ventilation_strategy."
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
    ap = argparse.ArgumentParser(description="parallel05: data JSON -> HTML + QA (template inject)")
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
