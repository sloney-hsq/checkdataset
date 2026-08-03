#!/usr/bin/env python3
"""
从 box_01 数据 JSON 生成可交互 HTML（box01_template.html）与配套 QA JSON。

目录约定（与 box_06 一致）：
  - 输入：Box/box_01/outputs/data_json/*.json（建议 stem 为 box_01_seedNN）
  - 输出：Box/box_01/outputs/dataset/{stem}_{layout}.html|.json 及 _show 变体
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import html as html_module
import json
import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = SCRIPT_DIR / "outputs" / "data_json"
DEFAULT_OUT_DIR = SCRIPT_DIR / "outputs" / "dataset"
TEMPLATE_NAME = "box01_template.html"
PACKAGE_NAME = "zzz_box_01_package_re.json"
CHART_TYPE = "box"
THEME_SLUG = "box_01"
QA_SAMPLE_SIZE = 4

sys.path.insert(0, str(REPO_ROOT))
try:
    from layout_utils import get_layout_payload, get_layouts_for_chart
except ImportError:
    get_layout_payload = lambda lid, ct: {}  # type: ignore
    get_layouts_for_chart = lambda ct: [{"id": "L01"}]  # type: ignore

HAS_DATA_ZOOM = True
CONTROL_OPTIONS = {
    "phase": ["all", "pre_stress", "stress_event", "post_stress_early", "post_stress_late"],
    "metric": ["daily_return", "volume_quintile"],
}

QUINTILE_ORDER: Tuple[str, ...] = ("Q1", "Q2", "Q3", "Q4", "Q5")

# ---------------------------------------------------------------------------
# QA 题库 — 共 20 道，每份 HTML 随机抽 QA_SAMPLE_SIZE 道
# solution_code 在运行时由 eval_solution_code() 执行，上下文变量为 ds / pkg
# ---------------------------------------------------------------------------
QA_POOL: List[Dict[str, str]] = [{'id': 'box_01_q01',
  'level': 'L0',
  'question_type': 'chart_type_identification',
  'question': 'What type of chart is used to display the industrial sector distribution under stress? (A) Bar chart '
              '(B) Line chart (C) Box plot (D) Scatter plot. Answer with the option letter only.',
  'solution_code': "chart_type = pkg.get('chart_type', 'box')\n"
                   "if chart_type == 'box':\n"
                   "    answer = 'C'\n"
                   "elif chart_type == 'bar':\n"
                   "    answer = 'A'\n"
                   "elif chart_type == 'line':\n"
                   "    answer = 'B'\n"
                   "elif chart_type == 'scatter':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The chart type is explicitly defined as 'box' in the package specification."},
 {'id': 'box_01_q02',
  'level': 'L0',
  'question_type': 'encoding_channel_lookup',
  'question': 'Which field is encoded on the x-axis of the chart? (A) daily_return (B) stock_id (C) trading_day (D) '
              'volume_quintile. Answer with the option letter only.',
  'solution_code': "x_field = ds['raw_field_roles']['category']\n"
                   "if x_field == 'trading_day':\n"
                   "    answer = 'C'\n"
                   "elif x_field == 'daily_return':\n"
                   "    answer = 'A'\n"
                   "elif x_field == 'stock_id':\n"
                   "    answer = 'B'\n"
                   "elif x_field == 'volume_quintile':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'C'",
  'solution_note': "The x-axis encodes the 'trading_day' field as per the raw_field_roles in derived stats."},
 {'id': 'box_01_q03',
  'level': 'L1',
  'question_type': 'value_retrieval',
  'question': 'Which volume quintile has the largest visible daily_return maximum? (A) Q1 (B) Q2 (C) Q3 (D) Q4 (E) Q5. '
              'Answer with the option letter only.',
  'solution_code': "gm = ds.get('group_max_y') or {}\n"
                   "order = ['Q1', 'Q2', 'Q3', 'Q4', 'Q5']\n"
                   'best = max(order, key=lambda k: float(gm.get(k, 0.0)))\n'
                   "answer = {'Q1':'A','Q2':'B','Q3':'C','Q4':'D','Q5':'E'}[best]",
  'solution_note': 'Rank the five named visible quintile maxima.'},
 {'id': 'box_01_q04',
  'level': 'L1',
  'question_type': 'extremum_identification',
  'question': 'Which volume quintile group has the highest maximum daily_return? (A) Q1 (B) Q2 (C) Q4 (D) Q5. Answer '
              'with the option letter only.',
  'solution_code': "group_max = ds['group_max_y']\n"
                   'max_group = max(group_max, key=group_max.get)\n'
                   "if max_group == 'Q1':\n"
                   "    answer = 'A'\n"
                   "elif max_group == 'Q2':\n"
                   "    answer = 'B'\n"
                   "elif max_group == 'Q4':\n"
                   "    answer = 'C'\n"
                   "elif max_group == 'Q5':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'D'",
  'solution_note': 'Q5 has the highest maximum daily_return (7.812) among all quintile groups.'},
 {'id': 'box_01_q05',
  'level': 'L1',
  'question_type': 'proportion_calculation',
  'question': 'Among Q1 through Q5 only, which volume quintile has the highest median daily return? (A) Q1 (B) Q2 (C) '
              'Q3 (D) Q4 (E) Q5 (F) Cannot be determined (e.g. missing subgroup median).',
  'solution_code': "gm = ds.get('group_median_y') or {}\n"
                   "opts = ('Q1', 'Q2', 'Q3', 'Q4', 'Q5')\n"
                   'cands = {k: gm[k] for k in opts if k in gm and gm[k] is not None}\n'
                   'if len(cands) < len(opts):\n'
                   "    answer = 'F'\n"
                   'else:\n'
                   '    max_k = max(cands, key=cands.get)\n'
                   "    letter = {'Q1': 'A', 'Q2': 'B', 'Q3': 'C', 'Q4': 'D', 'Q5': 'E'}\n"
                   "    answer = letter.get(max_k, 'F')",
  'solution_note': 'Argmax of group_median_y over Q1–Q5 when all present; else F.'},
 {'id': 'box_01_q06',
  'level': 'L1',
  'question_type': 'rank_query',
  'question': 'When ranking volume quintile groups by mean daily_return in ascending order, which group appears '
              'second? (A) Q1 (B) Q2 (C) Q3 (D) Q4. Answer with the option letter only.',
  'solution_code': "rank_asc = ds['group_rank_by_mean_y_asc']\n"
                   "second_group = rank_asc[1] if len(rank_asc) > 1 else ''\n"
                   "if second_group == 'Q1':\n"
                   "    answer = 'A'\n"
                   "elif second_group == 'Q2':\n"
                   "    answer = 'B'\n"
                   "elif second_group == 'Q3':\n"
                   "    answer = 'C'\n"
                   "elif second_group == 'Q4':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'The ascending rank by mean daily_return is [Q1, Q2, Q3, Q4, Q5], so Q2 is second.'},
 {'id': 'box_01_q07',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Comparing Q1 and Q5 volume quintiles, which has the lower median daily_return? (A) Q1 (B) Q5 (C) They '
              'are equal (D) Cannot be determined. Answer with the option letter only.',
  'solution_code': "med_q1 = ds['group_median_y']['Q1']\n"
                   "med_q5 = ds['group_median_y']['Q5']\n"
                   'if med_q1 < med_q5:\n'
                   "    answer = 'A'\n"
                   'elif med_q5 < med_q1:\n'
                   "    answer = 'B'\n"
                   'elif med_q1 == med_q5:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': "Q1's median (-1.63) is lower than Q5's (2.021), requiring comparison of subgroup medians."},
 {'id': 'box_01_q08',
  'level': 'L2',
  'question_type': 'trend_direction',
  'question': 'Is the median daily_return in post_stress_early higher, lower, or equal to the median in stress_event? '
              '(A) Higher (B) Lower (C) Equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   'by={}\n'
                   "for x in ds.get('_records',[]): by.setdefault(str(x.get('market_phase') or "
                   "''),[]).append(float(x.get('daily_return') or 0))\n"
                   "if not by.get('stress_event') or not by.get('post_stress_early'): answer='D'\n"
                   'else:\n'
                   " a,b=med(by['post_stress_early']),med(by['stress_event']); answer='A' if a>b else ('B' if a<b else "
                   "'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_01_q09',
  'level': 'L2',
  'question_type': 'window_analysis',
  'question': 'On stress-event day D15 only, what is the mean daily_return for IND_01, IND_02, IND_03, IND_04, IND_05, '
              'IND_06, IND_07, and IND_08?',
  'solution_code': "stocks = {'IND_01', 'IND_02', 'IND_03', 'IND_04', 'IND_05', 'IND_06', 'IND_07', 'IND_08'}\n"
                   "vals = [float(r.get('daily_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('trading_day') or '') == 'D15' and str(r.get('stock_id') or '') in stocks]\n"
                   'answer = round(sum(vals) / len(vals), 4) if len(vals) == 8 else 0.0',
  'solution_note': 'One explicit day and eight explicit stocks; exactly eight tooltip values are averaged.'},
 {'id': 'box_01_q10',
  'level': 'L2',
  'question_type': 'outlier_identification',
  'question': 'Which volume quintile group has the lowest minimum daily_return? (A) Q1 (B) Q2 (C) Q3 (D) Q4. Answer '
              'with the option letter only.',
  'solution_code': "group_min = ds['group_min_y']\n"
                   'min_group = min(group_min, key=group_min.get)\n'
                   "if min_group == 'Q1':\n"
                   "    answer = 'A'\n"
                   "elif min_group == 'Q2':\n"
                   "    answer = 'B'\n"
                   "elif min_group == 'Q3':\n"
                   "    answer = 'C'\n"
                   "elif min_group == 'Q4':\n"
                   "    answer = 'D'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Q1 has the lowest minimum daily_return (-11.291) among the listed options.'},
 {'id': 'box_01_q11',
  'level': 'L2',
  'question_type': 'pattern_synthesis',
  'question': 'Based on the distribution patterns, which statement best describes the relationship between volume '
              'quintile and daily_return performance? (A) Higher volume quintiles consistently show higher returns (B) '
              'Lower volume quintiles outperform during stress (C) Volume quintile has no impact on returns (D) '
              'Performance varies randomly across quintiles. Answer with the option letter only.',
  'solution_code': "mean_q5 = ds['group_mean_y']['Q5']\n"
                   "mean_q1 = ds['group_mean_y']['Q1']\n"
                   'if mean_q5 > mean_q1:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Higher volume quintiles (Q5) have significantly higher mean returns than lower ones (Q1), showing '
                   'a consistent pattern.'},
 {'id': 'box_01_q12',
  'level': 'L2',
  'question_type': 'cross_entity_comparison',
  'question': 'Is the standard deviation of daily_return higher in Q1 or Q3? (A) Q1 (B) Q3 (C) They are equal (D) '
              'Cannot be determined. Answer with the option letter only.',
  'solution_code': "std_q1 = ds['group_std_y']['Q1']\n"
                   "std_q3 = ds['group_std_y']['Q3']\n"
                   'if std_q1 > std_q3:\n'
                   "    answer = 'A'\n"
                   'elif std_q3 > std_q1:\n'
                   "    answer = 'B'\n"
                   'elif std_q1 == std_q3:\n'
                   "    answer = 'C'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Q1 has a higher standard deviation (1.8768) than Q3 (1.1269), indicating greater variability.'},
 {'id': 'box_01_q13',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'Does post_stress_early have a lower median daily_return than D15? (A) Yes (B) No (C) They are equal (D) '
              'Data unavailable. Answer with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   "d15=[float(x.get('daily_return') or 0) for x in ds.get('_records',[]) if str(x.get('trading_day') "
                   "or '')=='D15']; post=[float(x.get('daily_return') or 0) for x in ds.get('_records',[]) if "
                   "str(x.get('market_phase') or '')=='post_stress_early']\n"
                   "if not d15 or not post: answer='D'\n"
                   'else:\n'
                   " a,b=med(post),med(d15); answer='A' if a<b else ('B' if a>b else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_01_q14',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'On D15, do the combined Q4-Q5 records have a higher median daily_return than the combined Q1-Q2 '
              'records? (A) Yes (B) No (C) Equal (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   "rows=ds.get('_records',[]); top=[float(x.get('daily_return') or 0) for x in rows if "
                   "str(x.get('trading_day') or '')=='D15' and str(x.get('volume_quintile') or '') in {'Q4','Q5'}]; "
                   "bot=[float(x.get('daily_return') or 0) for x in rows if str(x.get('trading_day') or '')=='D15' and "
                   "str(x.get('volume_quintile') or '') in {'Q1','Q2'}]\n"
                   "if not top or not bot: answer='D'\n"
                   'else:\n'
                   " a,b=med(top),med(bot); answer='A' if a>b else ('B' if a<b else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_01_q15',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': 'Does the aggregate view of D15 mask the fact that some stocks had positive returns? (A) Yes (B) No (C) '
              'Only negative returns exist (D) All returns are zero. Answer with the option letter only.',
  'solution_code': "d15_positive = any(r['daily_return'] > 0 for r in ds.get('_records', []) if r.get('trading_day') "
                   "== 'D15')\n"
                   'if d15_positive:\n'
                   "    answer = 'A'\n"
                   'else:\n'
                   "    answer = 'B'",
  'solution_note': 'Trap: The low median suggests universal losses, but D15 actually has positive outliers, masked by '
                   'the aggregate view.'},
 {'id': 'box_01_q16',
  'level': 'L3',
  'question_type': 'structural_trap',
  'question': 'The chart shows D15 with the lowest median. Does this imply all stocks performed poorly on D15? (A) Yes '
              '(B) No (C) Only high-volume stocks suffered (D) Performance was uniform. Answer with the option letter '
              'only.',
  'solution_code': "d15_returns = [r['daily_return'] for r in ds.get('_records', []) if r.get('trading_day') == "
                   "'D15']\n"
                   'any_positive = any(v > 0 for v in d15_returns)\n'
                   'if any_positive:\n'
                   "    answer = 'B'\n"
                   'else:\n'
                   "    answer = 'A'",
  'solution_note': 'Trap: The low median creates an illusion of universal poor performance, but some stocks actually '
                   'had positive returns on D15.'},
 {'id': 'box_01_q17',
  'level': 'L3',
  'question_type': 'multi_step_derivation',
  'question': 'With only Q5 stocks, is D15 the unique lowest-median trading day? (A) Yes (B) No (C) It ties for lowest '
              '(D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def med(v):\n'
                   ' s=sorted(v); n=len(s); return s[n//2] if n%2 else (s[n//2-1]+s[n//2])/2\n'
                   'by={}\n'
                   "for x in ds.get('_records',[]):\n"
                   " if str(x.get('volume_quintile') or '')=='Q5': by.setdefault(str(x.get('trading_day') or "
                   "''),[]).append(float(x.get('daily_return') or 0))\n"
                   "if 'D15' not in by or len(by)<2: answer='D'\n"
                   'else:\n'
                   ' vals={k:med(v) for k,v in by.items() if v}; low=min(vals.values()); leaders={k for k,v in '
                   "vals.items() if abs(v-low)<1e-12}; answer='A' if leaders=={'D15'} else ('C' if 'D15' in leaders "
                   "else 'B')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_01_q18',
  'level': 'L3',
  'question_type': 'claim_verification',
  'question': 'For trading day D15 in the Q5 series, what is the IQR of daily_return using the Q1 and Q3 values '
              'displayed in the boxplot tooltip? Answer rounded to 2 decimal places.',
  'solution_code': "vals = sorted(float(r.get('daily_return') or 0) for r in ds.get('_records', []) if "
                   "str(r.get('trading_day') or '') == 'D15' and str(r.get('volume_quintile') or '') == 'Q5')\n"
                   'def _pct(p):\n'
                   '    if not vals:\n'
                   '        return 0.0\n'
                   '    if len(vals) == 1:\n'
                   '        return vals[0]\n'
                   '    k = (len(vals) - 1) * p\n'
                   '    lo = int(k)\n'
                   '    hi = min(lo + 1, len(vals) - 1)\n'
                   '    return vals[lo] + (k - lo) * (vals[hi] - vals[lo])\n'
                   'q1_display = round(_pct(0.25), 2)\n'
                   'q3_display = round(_pct(0.75), 2)\n'
                   'answer = round(q3_display - q1_display, 2)',
  'solution_note': "D15 and Q5 are visible labels, and the IQR uses only the tooltip's displayed Q1 and Q3 values; no "
                   'outlier records or hidden narrative are needed.'},
 {'id': 'box_01_q19',
  'level': 'L3',
  'question_type': 'reversal_detection',
  'question': 'Compared with pre_stress, how does the pooled IQR of daily_return in post_stress_late change? (A) Lower '
              '(B) Equal (C) Higher (D) Data unavailable. Answer with the option letter only.',
  'solution_code': 'def iqr(v):\n'
                   ' s=sorted(v); n=len(s);\n'
                   ' if not n:return None\n'
                   ' def q(p):\n'
                   '  z=(n-1)*p; lo=int(z); hi=min(lo+1,n-1); return s[lo]+(z-lo)*(s[hi]-s[lo])\n'
                   ' return q(.75)-q(.25)\n'
                   "pre=[float(x.get('daily_return') or 0) for x in ds.get('_records',[]) if str(x.get('market_phase') "
                   "or '')=='pre_stress']; post=[float(x.get('daily_return') or 0) for x in ds.get('_records',[]) if "
                   "str(x.get('market_phase') or '')=='post_stress_late']\n"
                   "if not pre or not post: answer='D'\n"
                   'else:\n'
                   " a,b=iqr(post),iqr(pre); answer='A' if a<b else ('B' if abs(a-b)<1e-12 else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'},
 {'id': 'box_01_q20',
  'level': 'L3',
  'question_type': 'masking_effect_discovery',
  'question': "Is Q5's mean daily_return more than 1.0 higher than Q1's mean daily_return? (A) Yes (B) No (C) Equal to "
              '1.0 (D) Data unavailable. Answer with the option letter only.',
  'solution_code': "by={'Q1':[],'Q5':[]}\n"
                   "for x in ds.get('_records',[]):\n"
                   " q=str(x.get('volume_quintile') or '');\n"
                   " if q in by: by[q].append(float(x.get('daily_return') or 0))\n"
                   "if not by['Q1'] or not by['Q5']: answer='D'\n"
                   'else:\n'
                   " diff=sum(by['Q5'])/len(by['Q5'])-sum(by['Q1'])/len(by['Q1']); answer='A' if diff>1 else ('B' if "
                   "diff<1 else 'C')",
  'solution_note': 'Recomputed from the fields, scope, aggregation, and option definitions stated in the revised '
                   'question.'}]




def _deterministic_seed(stem: str) -> int:
    return int(hashlib.md5(stem.encode()).hexdigest()[:8], 16)


def _sorted_days(records: List[Dict[str, Any]], data: Dict[str, Any]) -> List[str]:
    cat_f = str((data.get("field_roles") or {}).get("category") or "trading_day")
    s = {str(r.get(cat_f)) for r in records if r.get(cat_f) is not None}

    def day_key(x: str) -> int:
        return int("".join(ch for ch in x if ch.isdigit()) or "0")

    return sorted(s, key=day_key)


def _value_from_record(r: Dict[str, Any], metric: str) -> Optional[float]:
    if metric == "volume_quintile":
        q = str(r.get("volume_quintile") or "")
        m = {"Q1": 1.0, "Q2": 2.0, "Q3": 3.0, "Q4": 4.0, "Q5": 5.0}
        if q in m:
            return m[q]
        try:
            return float(q)
        except (TypeError, ValueError):
            return None
    try:
        fv = float(r.get(metric))
    except (TypeError, ValueError):
        return None
    if fv != fv:
        return None
    return fv


def _extract_aggregate_series_ordered(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    value_key: str,
) -> List[str]:
    fr = data.get("field_roles") or {}
    cat_f = str(fr.get("category") or "trading_day")
    ser_f = str(fr.get("series") or "volume_quintile")
    ser_set: set = set()
    for r in records:
        v = _value_from_record(r, value_key)
        if v is None:
            continue
        c = r.get(cat_f)
        s = r.get(ser_f)
        if c is None or s is None:
            continue
        ser_set.add(str(s))
    return [b for b in QUINTILE_ORDER if b in ser_set]


def _series_names_from_records(
    records: List[Dict[str, Any]],
    data: Dict[str, Any],
    phase_mode: str,
    metric_mode: str,
    drill_day: Optional[str],
) -> List[str]:
    fr = data.get("field_roles") or {}
    cond_f = str(fr.get("condition") or "market_phase")
    if phase_mode != "all":
        filtered = [r for r in records if str(r.get(cond_f)) == phase_mode]
    else:
        filtered = list(records)
    if drill_day:
        return ["Volume quintile"] if metric_mode == "volume_quintile" else ["Daily return"]
    ordered = _extract_aggregate_series_ordered(filtered, data, metric_mode)
    if phase_mode == "all":
        return ordered
    return ordered


def _random_legend_hide(names: List[str], rng: random.Random) -> Dict[str, bool]:
    """Hide 1~5 series randomly. Legend item count unchanged (true = visible)."""
    if not names:
        return {}
    n = len(names)
    max_hide = min(5, max(1, n - 1))
    k_hide = rng.randint(1, max_hide)
    hidden = set(rng.sample(names, k_hide))
    return {nm: (nm not in hidden) for nm in names}


def build_show_config(stem: str, records: List[Dict[str, Any]], data: Dict[str, Any]) -> dict:
    rng = random.Random(_deterministic_seed(stem))
    cfg: dict = {}
    if HAS_DATA_ZOOM:
        vis_pct = rng.randint(15, 100)
        start = rng.randint(0, 100 - vis_pct)
        end = start + vis_pct
        cfg["data_zoom"] = {"start": start, "end": end, "visible_percent": vis_pct}
    active: Dict[str, str] = {}
    if CONTROL_OPTIONS:
        active = {attr: rng.choice(opts) for attr, opts in CONTROL_OPTIONS.items()}
        cfg["active_controls"] = active
    phase_m = active.get("phase", "all")
    metric_m = active.get("metric", "daily_return")
    cfg["metric_field"] = metric_m
    days = _sorted_days(records, data)
    drill: Optional[str] = None
    if days and rng.random() < 0.45:
        drill = str(rng.choice(days))
    cfg["drill_model"] = drill
    # Legend series names match box01_template (always Q1–Q5, same as computeLegendKeysForOption).
    series_names = list(QUINTILE_ORDER)
    cfg["legend_selected"] = _random_legend_hide(series_names, rng)
    return cfg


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
    mode = data.get("scenario_mode") or ""
    return f"Box plot ({THEME_SLUG}) — {mode}".strip(" —")


def pick_tagline(data: Dict[str, Any]) -> str:
    t = data.get("page_subtitle") or data.get("theme_tagline") or data.get("tagline")
    if t:
        return str(t).strip()
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    if not pkg_path.is_file():
        return ""
    pkg = load_json(pkg_path)
    sm = (pkg.get("theme_spec") or {}).get("semantic_summary") or {}
    if sm.get("analytical_challenge"):
        return str(sm["analytical_challenge"]).strip()
    tensions = (pkg.get("theme") or {}).get("analysis_tensions") or []
    if tensions:
        return str(tensions[0]).strip()
    return ""


def build_demo_payload(data: Dict[str, Any], records: List[Dict[str, Any]], layout_id: str) -> Dict[str, Any]:
    existing = data.get("layout")
    if isinstance(existing, dict) and existing:
        layout = existing
    else:
        layout = get_layout_payload(layout_id, CHART_TYPE) if layout_id else {}
    fr = data.get("field_roles") or {}
    return {
        "records": records,
        "payload": {"kind": "tabular", "records": records},
        "field_roles": fr,
        "layout": layout,
        "layout_id": layout_id,
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "instance_id": data.get("instance_id"),
        "scenario_mode": data.get("scenario_mode"),
        "applied_events": data.get("applied_events"),
        "story_metadata": data.get("story_metadata"),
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
    template: str,
    title: str,
    tagline: str,
    demo_payload: Dict[str, Any],
    tools_embed: str,
) -> str:
    data_json = json.dumps(demo_payload, ensure_ascii=False, separators=(",", ":"))
    out = template.replace("__TITLE__", html_module.escape(title))
    if tagline:
        out = out.replace("__TAGLINE__", html_module.escape(tagline))
    else:
        out = out.replace('<p class="page-tagline">__TAGLINE__</p>', "")
    out = out.replace("window.demoData = __DATA_JSON__;", f"window.demoData = {data_json};")
    out = out.replace("__ECHARTS_TOOLS_EMBED__", tools_embed)
    return out


def build_ds_context(data: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """构建 QA_POOL solution_code 所需的 ds 执行上下文。"""
    fr = data.get("field_roles") or {}
    group_field = str(fr.get("series") or fr.get("group_by_field") or "volume_quintile")
    value_field = str(fr.get("value") or fr.get("value_field") or "daily_return")
    cat_field = str(fr.get("category") or fr.get("category_field") or "trading_day")
    cond_field = str(fr.get("condition") or "market_phase")

    group_vals: Dict[str, List[float]] = {}
    all_y: List[float] = []
    stage_counts: Dict[str, int] = {}
    phase_vals: Dict[str, List[float]] = {}
    for r in records:
        g = str(r.get(group_field, ""))
        y = float(r.get(value_field) or 0)
        all_y.append(y)
        if g:
            group_vals.setdefault(g, []).append(y)
        phase = str(r.get(cond_field, ""))
        if phase:
            stage_counts[phase] = stage_counts.get(phase, 0) + 1
            phase_vals.setdefault(phase, []).append(y)

    def _median(v: List[float]) -> float:
        s = sorted(v)
        n = len(s)
        if n % 2 == 1:
            return float(s[n // 2])
        return (s[n // 2 - 1] + s[n // 2]) / 2.0

    def _std(v: List[float]) -> float:
        if len(v) < 2:
            return 0.0
        m = sum(v) / len(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))

    group_mean = {g: sum(v) / len(v) for g, v in group_vals.items()}
    rank_asc = sorted(group_mean, key=group_mean.get)
    phase_median_y = {p: _median(v) for p, v in phase_vals.items()}
    phase_mean_y = {p: sum(v) / len(v) for p, v in phase_vals.items() if v}
    phase_std_y = {p: _std(v) for p, v in phase_vals.items()}
    gmean = sum(all_y) / len(all_y) if all_y else 0.0
    gmed = _median(all_y) if all_y else 0.0

    stress_event_calendar_day: Optional[Any] = None
    for r in records:
        if str(r.get(cond_field, "")) == "stress_event":
            stress_event_calendar_day = r.get(cat_field)
            break

    def _percentile_sorted(vals: List[float], p: float) -> float:
        if not vals:
            return 0.0
        n = len(vals)
        if n == 1:
            return float(vals[0])
        s = sorted(vals)
        k = (n - 1) * (p / 100.0)
        f = int(k)
        c = min(f + 1, n - 1)
        return float(s[f] + (k - f) * (s[c] - s[f]))

    def _five_number_vals(vals: List[float]) -> Tuple[float, float, float, float, float]:
        if not vals:
            return (0.0, 0.0, 0.0, 0.0, 0.0)
        s = sorted(vals)
        return (
            s[0],
            _percentile_sorted(s, 25),
            _percentile_sorted(s, 50),
            _percentile_sorted(s, 75),
            s[-1],
        )

    def _count_upper_outliers(vals: List[float], fn: Tuple[float, float, float, float, float]) -> int:
        _, q1, _, q3, _ = fn
        iqr = q3 - q1
        if iqr <= 1e-9:
            return 0
        fence = q3 + 1.5 * iqr
        return sum(1 for v in vals if v > fence)

    stress_day_vals: List[float] = []
    if stress_event_calendar_day is not None:
        stress_day_vals = [
            float(r.get(value_field) or 0)
            for r in records
            if r.get(cat_field) == stress_event_calendar_day
        ]
    stress_day_upper_outlier_count = 0
    if stress_day_vals:
        stress_day_upper_outlier_count = _count_upper_outliers(stress_day_vals, _five_number_vals(stress_day_vals))

    return {
        "_records": records,
        "field_mapping": {"x_field": cat_field, "y_field": value_field},
        "y_global": {
            "max": max(all_y) if all_y else 0,
            "min": min(all_y) if all_y else 0,
            "mean": sum(all_y) / len(all_y) if all_y else 0,
            "median": _median(all_y) if all_y else 0,
        },
        "group_mean_y": group_mean,
        "group_counts": {g: len(v) for g, v in group_vals.items()},
        "group_median_y": {g: _median(v) for g, v in group_vals.items()},
        "group_min_y": {g: min(v) for g, v in group_vals.items()},
        "group_max_y": {g: max(v) for g, v in group_vals.items()},
        "group_std_y": {g: _std(v) for g, v in group_vals.items()},
        "group_rank_by_mean_y_asc": rank_asc,
        "stage_counts": stage_counts,
        "phase_median_y": phase_median_y,
        "phase_mean_y": phase_mean_y,
        "phase_std_y": phase_std_y,
        "multi_y_stats": {value_field: {"median": gmed, "mean": gmean}},
        "total_records": len(records),
        "story_metadata": data.get("story_metadata") or {},
        "applied_mechanisms": data.get("applied_mechanisms") or [],
        "raw_field_roles": fr,
        "chart_type": data.get("chart_type", CHART_TYPE),
        "theme_id": data.get("theme_id", THEME_SLUG),
        "stress_event_calendar_day": stress_event_calendar_day,
        "stress_day_upper_outlier_count": stress_day_upper_outlier_count,
    }


def eval_solution_code(solution_code: str, ds: Dict[str, Any], pkg: Dict[str, Any]) -> Any:
    """执行 solution_code 字符串，ds 和 pkg 作为上下文变量，返回 'answer' 变量值。"""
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
    """从 QA_POOL 随机抽取 n_sample 道题，执行 solution_code 得到答案。"""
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

    return {
        "theme_id": data.get("theme_id", THEME_SLUG),
        "chart_type": data.get("chart_type", CHART_TYPE),
        "title": title,
        "instance_id": data.get("instance_id"),
        "scenario_mode": data.get("scenario_mode"),
        "record_count": len(records),
        "qa_pairs": qa_pairs,
    }


def parse_seed_layout_stem(source_path: Path, layout_id: str) -> str:
    return f"{source_path.stem}_{layout_id}"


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
    tagline = pick_tagline(data)
    stem = parse_seed_layout_stem(data_path, layout_id)

    # --- A variant ---
    demo = build_demo_payload(data, records, layout_id)
    html_out = render_html(template, title, tagline, demo, tools_embed)
    html_path = out_dir / f"{stem}.html"

    # --- B variant (_show) ---
    show_cfg = build_show_config(stem, records, data)
    demo_show = copy.deepcopy(demo)
    demo_show["show_config"] = show_cfg
    html_show_out = render_html(template, title, tagline, demo_show, tools_embed)
    html_show_path = out_dir / f"{stem}_show.html"

    # --- QA JSONs（A / _show 共享同一组 10 题）---
    pkg_path = SCRIPT_DIR / PACKAGE_NAME
    pkg = load_json(pkg_path) if pkg_path.is_file() else {}
    bundle = build_qa_bundle_from_template(records, data, title, pkg, stem)
    bundle["show_config"] = show_cfg

    json_path = out_dir / f"{stem}.json"
    json_show_path = out_dir / f"{stem}_show.json"

    bundle_show = copy.deepcopy(bundle)
    bundle_show["id"] = str(bundle_show.get("instance_id") or bundle_show.get("theme_id", "")) + "_show"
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
    ap = argparse.ArgumentParser(description="Generate box_01 HTML + QA JSON (box01_template.html)")
    ap.add_argument("data_path", nargs="?", type=Path, help="单个数据 JSON（默认扫描 --data-dir）")
    ap.add_argument("--data-dir", type=Path, default=None, help=f"数据目录（默认 {DEFAULT_DATA_DIR}）")
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="HTML 与 QA JSON 输出目录（默认 outputs/dataset）",
    )
    ap.add_argument("--layout", type=str, default="L01", help="layout_utils 布局 id")
    ap.add_argument(
        "--all-layouts",
        action="store_true",
        help="对 box 布局池每个 id 各生成一套 HTML/JSON",
    )
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--list-layouts", action="store_true", help="打印 box 可用布局后退出")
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
        files = [p for p in files if p.is_file()]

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
