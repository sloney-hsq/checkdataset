#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

THEME_ID = "calendar_03"
CHART_TYPE = "calendar"
RECOMMENDED_SEEDS = [101, 211, 307, 401, 503, 601, 709, 809, 907, 1009]
_THEME_DIR = Path(__file__).resolve().parent


def _theme_path(p: str | Path) -> Path:
    path = Path(p).expanduser()
    return path.resolve() if path.is_absolute() else (_THEME_DIR / path).resolve()


THEME_PACKAGE: Dict[str, Any] = json.loads(
    """
{
  "theme_package_id": "calendar_03",
  "chart_type": "calendar",
  "theme": {
    "theme_id": "calendar_03",
    "title": "Patch Release Days Mask Delayed Thursday-to-Saturday Complaint Recovery Failures",
    "scenario": "A fictional home robotics manufacturer, Nexus Automata, tracks daily customer complaint incidence across a two-year service calendar. Each date cell represents complaints per thousand active robot units. Patch releases occur on select Tuesdays and show visible spikes, suggesting release-day instability is the primary risk. However, the real structural problem is a delayed Thursday-to-Saturday complaint block that forms 2-4 days after certain Tuesday patches, especially when weekend support staffing drops. The calendar grid is essential because the meaningful pattern is a compact post-release recovery window crossing the workweek into the weekend, not the release date itself.",
    "analysis_tensions": [
      "visible patch-day spikes vs delayed multi-day recovery burden",
      "normal monthly complaint averages vs concentrated post-release fragility",
      "weekday support capacity vs weekend coverage gaps during recovery"
    ],
    "hidden_patterns": [
      "Patch release dates appear manageable on their own, but the real risk is a delayed Thursday-to-Saturday complaint block that forms when support coverage thins after release.",
      "Release months with modest overall averages can still be structurally fragile because a few compact recovery clusters carry most of the user pain.",
      "Firmware branch delta releases show stronger delayed effects than stable branch patches, hidden in aggregate monthly views."
    ],
    "interaction_justification": [
      "Interaction is needed to isolate release windows because the critical complaint days lag 2-4 days behind the obvious Tuesday event markers.",
      "Zooming into affected months and filtering by firmware cohort reveals compact cross-week recovery blocks that aggregate monthly summaries flatten into noise.",
      "Hover inspection exposes support coverage levels that explain why Thursday-to-Saturday cells remain elevated while Tuesday release cells recover faster."
    ],
    "data_fields": [
      "date: calendar position (datetime)",
      "complaints_per_thousand: primary cell metric (numeric)",
      "weekday_name: day of week label (categorical)",
      "patch_release_flag: Tuesday event indicator (boolean)",
      "firmware_branch: cohort field for grouping (categorical)",
      "support_coverage_level: staffing metric affecting recovery (numeric)",
      "recovery_window_flag: post-release period indicator (boolean)"
    ]
  },
  "theme_spec": {
    "theme_id": "calendar_03",
    "semantic_summary": {
      "observation_unit": "One calendar cell represents the complaint incidence rate (per thousand active units) for a single date.",
      "analytical_challenge": "Which dates carry the highest user risk: the visible patch release Tuesdays or the delayed Thursday-to-Saturday recovery blocks that follow?",
      "default_impression": "Tuesday patch release dates are the primary risk because they show the most visible spikes on the calendar.",
      "hidden_structure": "Thursday-to-Saturday cells 2-4 days after delta-branch patches carry higher cumulative complaint burden due to reduced weekend support coverage, even though individual Tuesday release cells appear more extreme."
    },
    "data_constraints": [
      {
        "field_name": "date",
        "field_type": "datetime",
        "constraint": "from 2023-01-01 to 2024-12-31"
      },
      {
        "field_name": "complaints_per_thousand",
        "field_type": "numeric",
        "constraint": "from 0 to 95"
      },
      {
        "field_name": "weekday_name",
        "field_type": "categorical",
        "constraint": "one of: 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'"
      },
      {
        "field_name": "patch_release_flag",
        "field_type": "boolean",
        "constraint": "true for approximately 48 Tuesday dates across 2 years"
      },
      {
        "field_name": "firmware_branch",
        "field_type": "categorical",
        "constraint": "one of: 'stable', 'delta', 'beta'"
      },
      {
        "field_name": "support_coverage_level",
        "field_type": "numeric",
        "constraint": "from 0.4 to 1.0"
      },
      {
        "field_name": "recovery_window_flag",
        "field_type": "boolean",
        "constraint": "true for Thursday-to-Saturday cells within 4 days after patch_release_flag=true"
      },
      {
        "field_name": "stage_code",
        "field_type": "categorical",
        "constraint": "one of: 'before_event_1', 'in_event_1', 'after_event_1'"
      }
    ],
    "sampling_policy": {
      "scenario_modes": [
        "baseline_calendar_cycle",
        "recurring_weekday_stress",
        "patch_displacement",
        "local_burst_cluster",
        "optional_event_perturbation"
      ],
      "mode_priors": {
        "baseline_calendar_cycle": 0.2,
        "recurring_weekday_stress": 0.25,
        "patch_displacement": 0.25,
        "local_burst_cluster": 0.2,
        "optional_event_perturbation": 0.1
      },
      "default_viewport": {
        "start": 1,
        "end": 90,
        "unit": "day",
        "reason": "shows first quarter with 6-8 patch releases but hides later months where Thursday-to-Saturday pattern becomes more pronounced"
      },
      "stage_fields": [
        {
          "field_name": "stage_code",
          "stages": [
            "before_event_1",
            "in_event_1",
            "after_event_1"
          ],
          "label_field": "stage_label"
        }
      ]
    },
    "data_pattern_blueprint": {
      "default_story": "Tuesday patch release dates appear as the primary risk because they show the most visible complaint spikes on the calendar, with delta-branch releases reaching 60-80 complaints per thousand.",
      "structural_pattern": "Thursday-to-Saturday cells occurring 2-4 days after delta-branch Tuesday patches carry higher cumulative complaint burden (often 45-70 per thousand sustained across 3 days) due to reduced weekend support coverage dropping to 0.4-0.6, even though individual Tuesday cells appear more extreme in isolation.",
      "entity_dynamics": [
        {
          "entity": "delta-branch Tuesday patches",
          "role": "apparent_leader",
          "initial_state": "shows highest single-day complaint spikes at 60-80 per thousand on release Tuesdays",
          "transition": "Tuesday cells recover quickly by Wednesday as weekday support remains at 0.85-1.0 coverage",
          "conditioned_outcome": "becomes less critical than the sustained Thursday-to-Saturday block when cumulative burden is calculated"
        },
        {
          "entity": "Thursday-to-Saturday recovery blocks",
          "role": "hidden_winner",
          "initial_state": "appears moderate at 45-70 per thousand, less extreme than Tuesday spikes",
          "transition": "remains elevated for 3 consecutive days due to support coverage dropping to 0.4-0.6 on weekends",
          "conditioned_outcome": "carries 2-3x the cumulative complaint burden compared to the single Tuesday release cell"
        },
        {
          "entity": "stable-branch patches",
          "role": "fragile_majority",
          "initial_state": "shows modest Tuesday spikes at 25-40 per thousand",
          "transition": "recovers fully by Wednesday with no significant Thursday-to-Saturday elevation",
          "conditioned_outcome": "confirms that delayed recovery is specific to delta-branch complexity, not patching itself"
        },
        {
          "entity": "weekend support coverage",
          "role": "risk_outlier",
          "initial_state": "appears as metadata without obvious analytical consequence",
          "transition": "drops from 0.85-1.0 on weekdays to 0.4-0.6 on Saturday-Sunday",
          "conditioned_outcome": "explains why Thursday-to-Saturday cells remain elevated while Tuesday cells recover faster"
        }
      ],
      "shock_dynamics": [
        {
          "shock": "delta-branch patch release",
          "timing_or_condition": "occurs on select Tuesdays, approximately 2 per month across 2023-2024",
          "effect_on_visible_leader": "creates visible Tuesday spike that draws attention away from delayed effects",
          "effect_on_hidden_structure": "triggers Thursday-to-Saturday complaint elevation that persists due to weekend support gaps"
        },
        {
          "shock": "support coverage drop",
          "timing_or_condition": "activates on Saturday-Sunday, affecting recovery windows that extend into weekend",
          "effect_on_visible_leader": "does not directly affect Tuesday release cells which recover before weekend",
          "effect_on_hidden_structure": "amplifies Thursday-to-Saturday complaint persistence, making recovery blocks the true risk"
        }
      ],
      "generator_guardrails": [
        "Do not let all patch releases show the same Thursday-to-Saturday pattern; stable-branch patches must recover fully by Wednesday.",
        "Force at least 12 delta-branch releases where Thursday-to-Saturday cumulative burden exceeds Tuesday spike.",
        "Ensure support coverage drops to 0.4-0.6 on weekends but remains 0.85-1.0 on weekdays.",
        "Make Thursday-to-Saturday elevation asymmetric: Thursday 45-55, Friday 55-65, Saturday 60-70, then recovery by Sunday."
      ]
    },
    "generation_mechanisms": [
      {
        "mechanism_name": "weekday_cycle",
        "description": "Weekend days (Saturday-Sunday) receive reduced support coverage multiplier of 0.5, causing slower complaint resolution and elevated cell values."
      },
      {
        "mechanism_name": "holiday_displacement",
        "description": "Patch release Tuesdays receive elevated complaint values simulating release-day shock, but recovery pattern depends on firmware branch."
      },
      {
        "mechanism_name": "local_burst_cluster",
        "description": "Thursday-to-Saturday window 2-4 days after delta-branch patches receives sustained elevated values forming a compact complaint cluster."
      },
      {
        "mechanism_name": "recurring_weak_day_pattern",
        "description": "Saturday cells show consistently higher complaint persistence when they fall within recovery windows due to minimum support coverage."
      }
    ],
    "confusion_patterns": [
      {
        "surface_claim": "Tuesday patch release dates are the highest-risk days for customer complaints.",
        "misleading_evidence": "Tuesday cells show the most extreme single-day spikes at 60-80 complaints per thousand, visually dominating the calendar.",
        "corrective_tool_sequence": [
          "hover_inspect",
          "brush",
          "filter"
        ],
        "resolution": "Thursday-to-Saturday blocks 2-4 days after delta-branch patches carry 2-3x the cumulative complaint burden (135-210 vs 60-80) due to sustained elevation across 3 days with reduced weekend support.",
        "involved_entities": [
          "delta-branch Tuesday patches",
          "Thursday-to-Saturday recovery blocks"
        ],
        "involved_fields": [
          "complaints_per_thousand",
          "support_coverage_level",
          "firmware_branch"
        ]
      },
      {
        "surface_claim": "Months with patch releases have uniformly higher complaint rates throughout.",
        "misleading_evidence": "Monthly averages appear elevated in release months, suggesting broad instability.",
        "corrective_tool_sequence": [
          "zoom",
          "hover_inspect"
        ],
        "resolution": "Only 3-5 specific Thursday-to-Saturday cells per release month carry the actual risk; the remaining 25-27 days show normal baseline complaint levels.",
        "involved_entities": [
          "release months",
          "Thursday-to-Saturday recovery blocks"
        ],
        "involved_fields": [
          "complaints_per_thousand",
          "date",
          "recovery_window_flag"
        ]
      }
    ],
    "supported_analysis_tasks": [
      "validate_first_impression",
      "detect_hidden_reversal",
      "identify_recurring_pattern",
      "detect_anomaly_cluster",
      "assess_calendar_awareness",
      "compare_periods",
      "detect_event_impact",
      "assess_recovery_structure"
    ],
    "series_configuration": {
      "date_field": "date",
      "value_field": "complaints_per_thousand"
    },
    "metric_pairs": {
      "default": {
        "metrics": [
          "complaints_per_thousand"
        ],
        "description": "raw complaint incidence per thousand active units"
      },
      "alternatives": [
        {
          "metrics": [
            "support_coverage_level"
          ],
          "switch_intent": "reveal staffing patterns that explain Thursday-to-Saturday persistence",
          "required_for_tasks": [
            "assess_recovery_structure"
          ]
        }
      ]
    },
    "layout_candidates": [
      {
        "layout_name": "full_calendar",
        "description": "complete 24-month calendar grid showing all dates with complaint intensity coloring",
        "is_default": true
      },
      {
        "layout_name": "month_focused",
        "description": "zoomed view showing one quarter at a time for detailed recovery window inspection",
        "is_default": false
      },
      {
        "layout_name": "event_highlighted",
        "description": "overlay highlighting patch release Tuesdays and their associated Thursday-to-Saturday recovery blocks",
        "is_default": false
      }
    ],
    "layout_sensitivity": {
      "full_calendar": "reveals recurring Thursday-to-Saturday pattern across multiple release cycles",
      "month_focused": "enables precise inspection of individual recovery windows and support coverage correlation",
      "event_highlighted": "makes the delayed effect relationship between Tuesday patches and Thursday-to-Saturday blocks explicit"
    },
    "interaction_configuration": {
      "primary_interaction": {
        "type": "filter",
        "reveals": "isolates delta-branch releases to show their distinctive Thursday-to-Saturday recovery pattern versus stable-branch",
        "tool_hint": "click_legend:toggle:firmware_branch:delta"
      },
      "secondary_interactions": [
        {
          "type": "zoom",
          "purpose": "focus on individual months to inspect Thursday-to-Saturday cell values and support coverage correlation",
          "tool_hint": "zoom_data:start_percent:0,end_percent:12"
        },
        {
          "type": "hover_inspect",
          "purpose": "reveal firmware branch, support coverage level, and recovery window flag for specific high-complaint cells",
          "tool_hint": "hover:component_type:series"
        },
        {
          "type": "brush",
          "purpose": "select Thursday-to-Saturday windows to compare cumulative burden against Tuesday release spikes",
          "tool_hint": "brush_data:brush_type:rect,range:Thursday-Saturday"
        }
      ]
    },
    "event_policy": {
      "requires_event": true,
      "emphasis": "event_centric"
    },
    "event_patterns": [
      {
        "event_type": "seasonal_disruption",
        "description": "delta-branch patch releases on Tuesdays trigger elevated complaint clusters that extend into Thursday-to-Saturday recovery windows",
        "target_field": "patch_release_flag",
        "target_values": [
          "true"
        ],
        "affected_fields": [
          "complaints_per_thousand",
          "recovery_window_flag"
        ],
        "enabled_in_modes": [
          "patch_displacement",
          "local_burst_cluster",
          "optional_event_perturbation"
        ],
        "strength": 0.6,
        "spread": 0.3,
        "targeting_rule": {
          "method": "rank_at_event_start",
          "rank_field": "complaints_per_thousand",
          "rank_range": [
            1,
            48
          ],
          "effect": "largest_increase"
        }
      },
      {
        "event_type": "streak_break",
        "description": "weekend support coverage drop breaks the recovery rhythm, causing Thursday-to-Saturday cells to remain elevated instead of returning to baseline",
        "target_field": "weekday_name",
        "target_values": [
          "Saturday",
          "Sunday"
        ],
        "affected_fields": [
          "support_coverage_level",
          "complaints_per_thousand"
        ],
        "enabled_in_modes": [
          "recurring_weekday_stress",
          "optional_event_perturbation"
        ],
        "strength": 0.5,
        "spread": 0.2
      }
    ],
    "analytical_anchors": [
      {
        "anchor_type": "rank_reversal",
        "description": "Tuesday patch release cells appear as highest-risk individually, but Thursday-to-Saturday blocks carry higher cumulative burden",
        "involved_entities": [
          "delta-branch Tuesday patches",
          "Thursday-to-Saturday recovery blocks"
        ],
        "approximate_location": "2-4 days after each delta-branch Tuesday patch; Thursday-Saturday cells show 45-70 complaints sustained across 3 days",
        "related_tasks": [
          "detect_hidden_reversal",
          "validate_first_impression"
        ]
      },
      {
        "anchor_type": "critical_window",
        "description": "Thursday-to-Saturday window is the critical risk period, not the Tuesday release date itself",
        "involved_entities": [
          "Thursday-to-Saturday recovery blocks",
          "weekend support coverage"
        ],
        "approximate_location": "days 3-5 after Tuesday patch releases; Saturday shows peak persistence at 60-70 complaints with 0.4-0.6 support coverage",
        "related_tasks": [
          "assess_recovery_structure",
          "detect_event_impact"
        ]
      },
      {
        "anchor_type": "masking_effect",
        "description": "Monthly averages mask the concentration of risk in 3-5 specific Thursday-to-Saturday cells per release month",
        "involved_entities": [
          "release months",
          "Thursday-to-Saturday recovery blocks"
        ],
        "approximate_location": "each month containing delta-branch patches; 3-5 cells carry 60%+ of monthly complaint burden",
        "related_tasks": [
          "assess_calendar_awareness",
          "detect_anomaly_cluster"
        ]
      }
    ],
    "tooltip_contract": {
      "always_show": [
        "date",
        "complaints_per_thousand",
        "weekday_name",
        "firmware_branch"
      ],
      "computed_fields": [
        {
          "name": "support_coverage_level",
          "type": "raw_value",
          "value_field": "support_coverage_level",
          "description": "support staffing level for this date"
        },
        {
          "name": "days_since_patch",
          "type": "diff_from_reference",
          "value_field": "date",
          "description": "number of days since the most recent patch release Tuesday"
        },
        {
          "name": "recovery_window_active",
          "type": "boolean_flag",
          "value_field": "recovery_window_flag",
          "description": "whether this date falls within a post-patch recovery window"
        },
        {
          "name": "vs_weekday_median",
          "type": "diff_from_group_median",
          "value_field": "complaints_per_thousand",
          "group_field": "weekday_name",
          "description": "difference from the median complaint rate for this weekday across all weeks"
        }
      ],
      "stage_labels": [
        "stage_label"
      ]
    }
  },
  "generator_enhancement_contract": {
    "generator_friendly_goal": "Guide data_generator.py to produce 10 stable seeds for calendar_03 theme, ensuring visible Tuesday spikes vs hidden Thursday-to-Saturday recovery burden diversity, answer variation on risk periods, and visual morphs in heatmap density.",
    "seed_protocol": {
      "seed_source": "cli_argument",
      "required_seed_count_per_theme": 10,
      "recommended_seed_list": [
        101,
        211,
        307,
        401,
        503,
        601,
        709,
        809,
        907,
        1009
      ],
      "effective_seed_rule": "Each seed must generate a distinct 24-month calendar pattern while preserving the core Tuesday-spike vs Thursday-Saturday-burden tension.",
      "cross_seed_invariants": [
        "Tuesday patch_release_flag must be true for approx 48 dates.",
        "support_coverage_level must drop to 0.4-0.6 on weekends.",
        "hidden_structure (Thu-Sat burden > Tuesday spike) must hold for at least 12 delta-branch releases."
      ],
      "cross_seed_mutables": [
        "Exact dates of patch releases.",
        "Magnitude of Tuesday spikes (60-80 range).",
        "Magnitude of Thu-Sat recovery burden (45-70 range).",
        "Which months show the strongest hidden pattern."
      ]
    },
    "derivation_rules": [
      "if weekday_name == 'Tuesday' and patch_release_flag == true: complaints_per_thousand = random(60, 80) else: baseline.",
      "if weekday_name in ['Thursday', 'Friday', 'Saturday'] and days_since_patch in [2, 3, 4] and firmware_branch == 'delta': complaints_per_thousand = random(45, 70).",
      "if weekday_name in ['Saturday', 'Sunday']: support_coverage_level = random(0.4, 0.6) else: support_coverage_level = random(0.85, 1.0).",
      "spike_day_flag = true if complaints_per_thousand > 55.",
      "low_activity_day_flag = true if complaints_per_thousand < 10.",
      "streak_flag = true if complaints_per_thousand > 40 for 3 consecutive days.",
      "anomaly_window_flag = true if recovery_window_flag == true and support_coverage_level < 0.7.",
      "burst_cluster_flag = true if streak_flag == true and weekday_name in ['Thursday', 'Friday', 'Saturday']."
    ],
    "relational_constraints": [
      "subgroup_relation: firmware_branch 'delta' must show stronger delayed effects than 'stable'.",
      "composition_effect: Weekend support drop (0.4-0.6) causes Thu-Sat persistence.",
      "threshold_effect: Cumulative Thu-Sat burden (sum of 3 days) > Single Tuesday spike.",
      "event_effect: Tuesday patch triggers Thu-Sat elevation only for delta branch.",
      "aggregate_vs_subgroup_reversal: Monthly average masks concentrated Thu-Sat risk.",
      "hidden_winner: Thursday-to-Saturday recovery blocks carry higher cumulative burden.",
      "tail_concentration: 3-5 cells per release month carry 60%+ of monthly complaint burden."
    ],
    "rank_constraints": [
      "default_leader: Tuesday patch release cells (visible spikes).",
      "hidden_winner: Thursday-to-Saturday cells 2-4 days after delta patches.",
      "subgroup_leader: Delta-branch patches show higher delayed risk than stable.",
      "event_flip: After cumulative aggregation, Thu-Sat block outranks Tuesday spike.",
      "default_impression_support: Tuesday cells have highest single-day values (60-80).",
      "hidden_structure_support: Thu-Sat cells have highest 3-day sum (135-210)."
    ],
    "subgroup_sampling_contract": [
      "sample firmware_branch with weights: {'stable': 0.5, 'delta': 0.4, 'beta': 0.1}.",
      "sample weekday_name ensuring 48 Tuesdays have patch_release_flag=true.",
      "sample support_coverage_level conditioned on weekday_name (weekend vs weekday).",
      "ensure at least 12 delta-branch releases trigger recovery_window_flag=true."
    ],
    "variation_axes": [
      "seasonality_profile: Vary which months have highest baseline complaints.",
      "burst_timing_profile: Vary lag between Tuesday patch and Thu-Sat peak (2 vs 3 vs 4 days).",
      "weekday_weekend_contrast_profile: Vary magnitude of support coverage drop (0.4 vs 0.6).",
      "sparse_dense_mix_profile: Vary density of baseline complaints between release windows.",
      "anomaly_visibility_profile: Vary how obvious the Thu-Sat pattern is in the full calendar view.",
      "local_cluster_profile: Vary size of Thu-Sat cluster (3 days vs 4 days)."
    ],
    "cross_seed_diversity": {
      "min_distinct_scenario_modes_across_10": 4,
      "min_distinct_visual_profiles_across_10": 5,
      "max_repeat_of_same_visual_profile": 2,
      "require_answer_changing_facts": true,
      "require_pattern_level_variation": true,
      "forbid_single_hidden_pattern_reuse_across_all_seeds": true
    },
    "across_seed_guardrails": [
      "Do not repeat same top-3 highest complaint months more than 2 times across 10 seeds.",
      "At least 4 seeds must change the answer-critical anchor (e.g. which month is most fragile).",
      "Do not allow all seeds to share the same dominant subgroup for hidden risk.",
      "Hidden structure (Thu-Sat burden) must hold, but cannot always manifest in the same month.",
      "Ensure at least 2 seeds show near-tie between Tuesday spike and Thu-Sat burden."
    ],
    "naming_consistency_contract": {
      "entity_naming_rule": "Use exact field names from data_constraints: complaints_per_thousand, firmware_branch, support_coverage_level, recovery_window_flag.",
      "no_alias_drift": "Do not introduce alternative names for Nexus Automata, delta-branch, or Thursday-to-Saturday block.",
      "core_narrative_alignment": "Maintain terminology: 'patch release', 'recovery window', 'support coverage'."
    },
    "answer_variation_contract": {
      "require_key_fact_changes": true,
      "variation_targets": [
        "Which month shows the strongest hidden Thu-Sat pattern.",
        "Whether stable-branch shows any delayed effect (usually no).",
        "Which specific Thursday-Saturday window is the peak risk.",
        "Whether weekend support drop is 0.4 or 0.6."
      ],
      "forbid_numeric_only_tweaks": "Changes must affect winner/subgroup/risk period, not just cell values."
    },
    "visual_diversity_contract": {
      "min_visual_morphs": 5,
      "required_morphs": [
        "single_month_burst",
        "repeating_weekly_rhythm",
        "sparse_noise_with_isolated_spikes",
        "mid_month_dense_band",
        "end_of_month_surge",
        "hidden_anomaly_in_single_week"
      ],
      "forbid_isomorphic_perturbation": "Not all charts should look like slight value adjustments of the same pattern."
    }
  }
}
    """
)

def save_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def parse_numeric_range(text: str, fallback_low: float, fallback_high: float) -> Tuple[float, float]:
    parts = text.replace("from", "").replace("to", ",").split(",")
    nums: List[float] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        try:
            nums.append(float(part))
        except ValueError:
            continue
    if len(nums) >= 2:
        return nums[0], nums[1]
    return fallback_low, fallback_high


def parse_date_range(text: str) -> Tuple[datetime, datetime]:
    text = text.strip().replace("from", "").replace("to", ",")
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) >= 2:
        return datetime.strptime(parts[0], "%Y-%m-%d"), datetime.strptime(parts[1], "%Y-%m-%d")
    return datetime(2023, 1, 1), datetime(2024, 12, 31)


def categories_from_constraint(text: str) -> List[str]:
    out: List[str] = []
    chunks = text.split("'")
    for idx, chunk in enumerate(chunks):
        if idx % 2 == 1 and chunk.strip():
            out.append(chunk.strip())
    if out:
        return out
    if "true or false" in text:
        return ["true", "false"]
    return []


def build_constraints(package: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for item in package.get("theme_spec", {}).get("data_constraints", []):
        name = item.get("field_name")
        if name:
            out[str(name)] = item
    return out


def pick_scenario_mode(package: Dict[str, Any], rng: random.Random) -> str:
    policy = package.get("theme_spec", {}).get("sampling_policy", {})
    priors = policy.get("mode_priors", {})
    if priors:
        keys = list(priors.keys())
        weights = [float(priors[k]) for k in keys]
        return rng.choices(keys, weights=weights, k=1)[0]
    modes = policy.get("scenario_modes", [])
    return str(modes[0]) if modes else "baseline_calendar_cycle"


def event_window(date_value: datetime, starts: List[datetime]) -> str:
    for idx, start in enumerate(starts, start=1):
        if date_value < start:
            return f"before_event_{idx}"
        if start <= date_value <= start + timedelta(days=2):
            return f"in_event_{idx}"
        if start < date_value <= start + timedelta(days=7):
            return f"after_event_{idx}"
    return "no_event"


def stage_value_for_ratio(stages: List[str], ratio: float) -> str:
    if not stages:
        return ""
    pos = min(int(ratio * len(stages)), len(stages) - 1)
    return stages[pos]


def generate_records(package: Dict[str, Any], rng: random.Random) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    constraints = build_constraints(package)
    config = package.get("theme_spec", {}).get("series_configuration", {})
    date_field = config.get("date_field", "date")
    value_field = config.get("value_field", "value")
    group_field = config.get("group_by_field")
    date_low, date_high = parse_date_range(constraints[date_field]["constraint"])
    value_low, value_high = parse_numeric_range(constraints[value_field]["constraint"], 0.0, 100.0)
    groups = categories_from_constraint(constraints.get(str(group_field), {}).get("constraint", "")) if group_field else [""]
    if not groups:
        groups = [""]

    starts = [
        datetime(2023, 3, 20) + timedelta(days=rng.randint(-2, 2)),
        datetime(2023, 6, 11) + timedelta(days=rng.randint(-2, 2)),
        datetime(2023, 9, 13) + timedelta(days=rng.randint(-2, 2)),
        datetime(2024, 3, 18) + timedelta(days=rng.randint(-2, 2)),
        datetime(2024, 6, 10) + timedelta(days=rng.randint(-2, 2)),
        datetime(2024, 9, 12) + timedelta(days=rng.randint(-2, 2)),
    ]
    focus_weekday = "Monday"
    focus_group = groups[0]
    for g in groups:
        if "cortex" in g.lower():
            focus_group = g
            break

    dates: List[datetime] = []
    cursor = date_low
    while cursor <= date_high:
        dates.append(cursor)
        cursor += timedelta(days=1)

    stage_defs = package.get("theme_spec", {}).get("sampling_policy", {}).get("stage_fields", [])
    numeric_ranges: Dict[str, Tuple[float, float]] = {}
    for name, item in constraints.items():
        if name in {date_field, value_field, group_field}:
            continue
        if item.get("field_type") == "numeric":
            numeric_ranges[name] = parse_numeric_range(item.get("constraint", ""), 0.0, 100.0)

    records: List[Dict[str, Any]] = []
    for idx, date_value in enumerate(dates):
        ratio = idx / max(len(dates) - 1, 1)
        seasonal = math.sin(ratio * 2 * math.pi)
        window = event_window(date_value, starts)
        weekday = date_value.strftime("%A")
        after_flag = window.startswith("after_event_")
        in_flag = window.startswith("in_event_")
        for g_idx, group in enumerate(groups):
            bias = (g_idx - (len(groups) - 1) / 2.0) * 0.03
            if weekday == focus_weekday:
                bias -= 0.12
            if weekday == focus_weekday and after_flag:
                bias -= 0.16
            if group == focus_group:
                bias -= 0.05
            if group == focus_group and weekday == focus_weekday:
                bias -= 0.08
            if in_flag:
                bias += 0.04
            base = value_low + (value_high - value_low) * (0.68 + 0.16 * seasonal)
            value = clamp(base + bias * (value_high - value_low) + rng.uniform(-2.0, 2.0), value_low, value_high)

            row: Dict[str, Any] = {
                date_field: date_value.strftime("%Y-%m-%d"),
                value_field: round(value, 2),
            }
            for name, item in constraints.items():
                if name in row:
                    continue
                lname = name.lower()
                if name == group_field:
                    row[name] = group
                elif "weekday" in lname:
                    row[name] = weekday
                elif lname.endswith("_flag"):
                    if "holiday" in lname:
                        row[name] = date_value.month in {1, 7, 12} and date_value.day in {1, 2, 24, 25}
                    elif "weekend" in lname:
                        row[name] = weekday in {"Saturday", "Sunday"}
                    else:
                        row[name] = bool(in_flag or (after_flag and weekday == focus_weekday and group == focus_group))
                elif "window" in lname:
                    row[name] = window
                elif name in numeric_ranges:
                    low, high = numeric_ranges[name]
                    aux = low + (high - low) * (0.42 + 0.35 * seasonal)
                    if weekday == focus_weekday and after_flag:
                        aux += (high - low) * 0.2
                    row[name] = round(clamp(aux + rng.uniform(-0.08, 0.08) * (high - low), low, high), 2)
                else:
                    assigned = False
                    for stage_def in stage_defs:
                        stages = list(stage_def.get("stages", []))
                        if name == stage_def.get("field_name"):
                            row[name] = stage_value_for_ratio(stages, ratio)
                            assigned = True
                        elif name == stage_def.get("label_field"):
                            row[name] = stage_value_for_ratio(stages, ratio).replace("_", " ").title()
                            assigned = True
                    if assigned:
                        continue
                    cats = categories_from_constraint(item.get("constraint", ""))
                    row[name] = cats[(idx + g_idx) % len(cats)] if cats else ""
            records.append(row)

    story = {
        "focus_weekday": focus_weekday,
        "focus_group": focus_group,
        "event_count": len(starts),
        "default_viewport": package.get("theme_spec", {}).get("sampling_policy", {}).get("default_viewport"),
    }
    return records, story


def build_payload(package: Dict[str, Any], records: List[Dict[str, Any]], seed_id: str, derived_seed: int, scenario_mode: str, instance_id: str, story: Dict[str, Any]) -> Dict[str, Any]:
    config = package.get("theme_spec", {}).get("series_configuration", {})
    value_field = config.get("value_field", "value")
    group_field = config.get("group_by_field")
    return {
        "instance_id": instance_id,
        "theme_id": THEME_ID,
        "chart_type": CHART_TYPE,
        "chart_slug": THEME_ID,
        "title": package.get("theme", {}).get("title") or THEME_ID,
        "scenario_mode": scenario_mode,
        "seed_id": seed_id,
        "derived_seed": derived_seed,
        "variation_profile": {"seed_protocol": seed_id, "scenario_mode": scenario_mode},
        "applied_mechanisms": [m.get("mechanism_name") for m in package.get("theme_spec", {}).get("generation_mechanisms", []) if m.get("mechanism_name")],
        "applied_events": [s.get("shock") for s in package.get("theme_spec", {}).get("data_pattern_blueprint", {}).get("shock_dynamics", []) if s.get("shock")],
        "field_roles": {"date": config.get("date_field", "date"), "value": value_field, "group": group_field},
        "story_metadata": story,
        "payload": {"kind": "tabular", "records": records},
        "default_viewport": package.get("theme_spec", {}).get("sampling_policy", {}).get("default_viewport"),
        "theme_package_id": package.get("theme_package_id"),
    }


def seed_filename(theme_slug: str, seed_id: str, ordinal: int) -> str:
    m = re.match(r"^seed_?(\d+)$", str(seed_id), re.I)
    if m:
        return f"{theme_slug}_seed{int(m.group(1)):02d}.json"
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", str(seed_id)).strip("_")
    return f"{theme_slug}_{safe or f'seed{ordinal:02d}'}.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate calendar_03 data JSON.")
    parser.add_argument("--output", default="")
    parser.add_argument("--seed", type=int, default=RECOMMENDED_SEEDS[0])
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--instance-index", type=int, default=0)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--seed-plan", action="store_true")
    args = parser.parse_args()

    package = THEME_PACKAGE
    base = int(args.seed) if args.seed is not None else int(RECOMMENDED_SEEDS[0])

    if args.seed_plan:
        n_runs = len(RECOMMENDED_SEEDS)
        seed_values = list(RECOMMENDED_SEEDS)
    else:
        n_runs = max(1, int(args.count))
        seed_values = [
            RECOMMENDED_SEEDS[k] if k < len(RECOMMENDED_SEEDS) else base + k * 131 for k in range(n_runs)
        ]

    raw_out = _theme_path(args.output) if args.output else None
    if raw_out is None:
        out_dir = _THEME_DIR / "outputs" / "data_json"
        force_single_name = None
    elif raw_out.suffix.lower() == ".json":
        out_dir = raw_out.parent
        force_single_name = raw_out.name if n_runs == 1 else None
    else:
        out_dir = raw_out
        force_single_name = None

    out_dir.mkdir(parents=True, exist_ok=True)
    wrote = 0
    for i in range(n_runs):
        seed_value = seed_values[i]
        seed_id = f"seed{i + 1:02d}"
        fname = force_single_name or seed_filename(THEME_ID, f"seed_{i + 1:02d}", i + 1)
        out_file = out_dir / fname
        if out_file.exists() and not args.overwrite:
            continue
        derived_seed = seed_value + int(args.instance_index) * 1009
        rng = random.Random(derived_seed)
        scenario_mode = pick_scenario_mode(package, rng)
        records, story = generate_records(package, rng)
        payload = build_payload(package, records, seed_id, derived_seed, scenario_mode, out_file.stem, story)
        save_json(out_file, payload)
        wrote += 1

    print(f"[ok] wrote {wrote} data file(s) for {THEME_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
