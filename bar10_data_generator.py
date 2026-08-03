#!/usr/bin/env python3
"""
bar_10：读取 zzz_bar_10_package_re.json（或 _package.json），
可选 --count 物化最小 tabular seed，并向 outputs/data_json 下各 seed 注入 theme.title。
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

THEME_ID = "bar_10"
SCRIPT_PATH = Path(__file__).resolve()
_JSON_SEP = (",", ":")


def resolve_package_path(theme_dir: Path, theme_id: str) -> Path:
    re_p = theme_dir / f"zzz_{theme_id}_package_re.json"
    if re_p.is_file():
        return re_p
    leg = theme_dir / f"zzz_{theme_id}_package.json"
    if leg.is_file():
        return leg
    raise FileNotFoundError(
        f"未找到 package：{re_p.name} 或 {leg.name}（目录 {theme_dir}）"
    )


def load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def theme_title_from_package(package: Dict[str, Any]) -> str:
    th = package.get("theme") or {}
    t = th.get("title")
    if not t:
        raise ValueError("package 中缺少 theme.title")
    return str(t).strip()


def write_seed_json_compact(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=_JSON_SEP) + "\n"
    path.write_text(text, encoding="utf-8")


def inject_title_into_seed(
    path: Path,
    title: str,
    *,
    dry_run: bool = False,
    force: bool = False,
) -> str:
    data = load_json(path)
    old = data.get("title")
    if old == title and not force:
        return "unchanged"
    data["title"] = title
    if dry_run:
        return "updated"
    write_seed_json_compact(path, data)
    return "updated"


def parse_numeric_range_text(constraint: str) -> Optional[Tuple[float, float]]:
    m = re.search(r"from\s+([-+]?[\d.]+)\s+to\s+([-+]?[\d.]+)", constraint, re.I)
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def parse_one_of(constraint: str) -> Optional[List[str]]:
    m = re.search(r"one\s+of:\s*(.+)", constraint, re.I)
    if not m:
        return None
    raw = m.group(1).strip().rstrip(".")
    vals = re.findall(r"'([^']+)'", raw)
    return vals if vals else None


def _col_to_num(s: str) -> int:
    n = 0
    for c in s:
        if not ("A" <= c <= "Z"):
            raise ValueError(f"bad column suffix: {s}")
        n = n * 26 + (ord(c) - ord("A") + 1)
    return n


def _num_to_col(n: int) -> str:
    if n < 1:
        raise ValueError("column index must be >= 1")
    parts: List[str] = []
    while n:
        n, r = divmod(n - 1, 26)
        parts.append(chr(ord("A") + r))
    return "".join(reversed(parts))


def _expand_upper_letter_suffix_range(prefix: str, a: str, b: str) -> List[str]:
    na, nb = _col_to_num(a), _col_to_num(b)
    if na > nb:
        na, nb = nb, na
    return [prefix + _num_to_col(i) for i in range(na, nb + 1)]


def expand_quoted_through(first: str, last: str) -> List[str]:
    if first == last:
        return [first]
    i = 0
    n = min(len(first), len(last))
    while i < n and first[i] == last[i]:
        i += 1
    prefix, sa, sb = first[:i], first[i:], last[i:]
    if len(sa) == 1 and len(sb) == 1 and sa.isalpha() and sb.isalpha():
        oa, ob = ord(sa), ord(sb)
        lo, hi = (oa, ob) if oa <= ob else (ob, oa)
        return [prefix + chr(k) for k in range(lo, hi + 1)]
    if re.fullmatch(r"[A-Z]+", sa) and re.fullmatch(r"[A-Z]+", sb):
        try:
            return _expand_upper_letter_suffix_range(prefix, sa, sb)
        except ValueError:
            pass
    return [first, last]


def parse_categorical_values(constraint: str) -> List[str]:
    o = parse_one_of(constraint)
    if o:
        return list(o)
    tail = constraint.split(":", 1)[1] if ":" in constraint else constraint
    segments = re.split(r",\s*(?=')", tail)
    out: List[str] = []
    for seg in segments:
        seg = seg.strip().rstrip(",")
        if not seg:
            continue
        m = re.search(r"'([^']+)'\s+through\s+'([^']+)'", seg)
        if m:
            out.extend(expand_quoted_through(m.group(1), m.group(2)))
        else:
            for q in re.findall(r"'([^']+)'", seg):
                out.append(q)
    seen = set()
    uniq: List[str] = []
    for x in out:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq


def build_field_roles(theme_spec: Dict[str, Any]) -> Dict[str, Any]:
    sc = theme_spec.get("series_configuration") or {}
    mp = theme_spec.get("metric_pairs") or {}
    metrics: List[str] = []

    def add_m(x: Any) -> None:
        if x and str(x) not in metrics:
            metrics.append(str(x))

    add_m(sc.get("value_field"))
    for m in (mp.get("default") or {}).get("metrics") or []:
        add_m(m)
    for alt in mp.get("alternatives") or []:
        for m in alt.get("metrics") or []:
            add_m(m)
    return {
        "category_field": sc.get("category_field"),
        "value_field": sc.get("value_field"),
        "group_by_field": sc.get("group_by_field"),
        "metrics": metrics,
    }


def story_metadata_from_blueprint(package: Dict[str, Any]) -> Dict[str, Any]:
    bp = (package.get("theme_spec") or {}).get("data_pattern_blueprint") or {}
    dyn = bp.get("entity_dynamics") or []
    apparent: Optional[str] = None
    hidden: Optional[str] = None
    for e in dyn:
        if not isinstance(e, dict):
            continue
        role = str(e.get("role") or "").lower()
        ent = str(e.get("entity") or "")
        if not ent:
            continue
        if "apparent" in role and "leader" in role and apparent is None:
            apparent = ent
        if "hidden" in role and "winner" in role and hidden is None:
            hidden = ent
    sm: Dict[str, Any] = {}
    if apparent:
        sm["visible_leader"] = apparent
        sm["visible_leader_class"] = apparent
    if hidden:
        sm["hidden_winner"] = hidden
        sm["hidden_efficiency_winner"] = hidden
    return sm


def reconcile_derived_fields(row: Dict[str, Any]) -> None:
    if (
        "food_sales" in row
        and "occupied_seats" in row
        and "food_sales_per_occupied_seat" in row
    ):
        osit = max(float(row["occupied_seats"]), 1.0)
        row["food_sales_per_occupied_seat"] = round(float(row["food_sales"]) / osit, 4)
    if (
        "complaint_count" in row
        and "housing_units" in row
        and "complaints_per_100_units" in row
    ):
        hu = max(float(row["housing_units"]), 1.0)
        row["complaints_per_100_units"] = round(float(row["complaint_count"]) / hu * 100.0, 4)
    if (
        "approved_loans" in row
        and "approval_denominator" in row
        and "fraud_flags_per_1000_approvals" in row
    ):
        den = max(float(row["approval_denominator"]), 1.0)
        row["fraud_flags_per_1000_approvals"] = round(
            float(row.get("fraud_flag_count") or 0) / den * 1000.0, 4
        )


def build_minimal_records(package: Dict[str, Any], rng: random.Random) -> List[Dict[str, Any]]:
    ts = package.get("theme_spec") or {}
    sc = ts.get("series_configuration") or {}
    cat_f = sc.get("category_field")
    grp_f = sc.get("group_by_field")
    if not cat_f or not grp_f:
        raise ValueError("theme_spec.series_configuration 缺少 category_field 或 group_by_field")
    constraints = [c for c in (ts.get("data_constraints") or []) if isinstance(c, dict)]
    by_name: Dict[str, Dict[str, Any]] = {}
    for c in constraints:
        fn = c.get("field_name")
        if fn:
            by_name[str(fn)] = c
    if cat_f not in by_name or grp_f not in by_name:
        raise ValueError(f"data_constraints 缺少 {cat_f} 或 {grp_f}")
    cat_vals = parse_categorical_values(str(by_name[cat_f].get("constraint") or ""))
    grp_vals = parse_categorical_values(str(by_name[grp_f].get("constraint") or ""))
    if not cat_vals or not grp_vals:
        raise ValueError(f"无法解析类目取值: {cat_f}={len(cat_vals)}, {grp_f}={len(grp_vals)}")

    records: List[Dict[str, Any]] = []
    for c in cat_vals:
        for g in grp_vals:
            row: Dict[str, Any] = {str(cat_f): c, str(grp_f): g}
            for fc in constraints:
                fn = str(fc.get("field_name") or "")
                if not fn or fn in row:
                    continue
                ft = str(fc.get("field_type") or "").lower()
                ct = str(fc.get("constraint") or "")
                if ft == "numeric":
                    lo_hi = parse_numeric_range_text(ct)
                    if lo_hi:
                        lo, hi = lo_hi
                        v = lo + (hi - lo) * rng.random()
                        span = hi - lo
                        if hi <= 1.0 and lo >= 0.0 and span <= 1.5:
                            row[fn] = round(v, 4)
                        elif abs(hi) < 350 and span < 120:
                            row[fn] = round(v, 2)
                        else:
                            row[fn] = int(round(v))
                    else:
                        row[fn] = 0
                elif ft == "categorical":
                    opts = parse_categorical_values(ct)
                    row[fn] = opts[rng.randrange(len(opts))] if opts else ""
                else:
                    row[fn] = None
            reconcile_derived_fields(row)
            records.append(row)
    return records


def build_seed_document(
    package: Dict[str, Any],
    theme_id: str,
    seed_index: int,
    rng: random.Random,
    *,
    title: str,
) -> Dict[str, Any]:
    ts = package.get("theme_spec") or {}
    slug = str(package.get("theme_package_id") or theme_id)
    sp = ts.get("sampling_policy") or {}
    modes = list(sp.get("scenario_modes") or ["baseline_ranking"])
    scenario_mode = modes[(seed_index - 1) % len(modes)]
    records = build_minimal_records(package, rng)
    sm = story_metadata_from_blueprint(package)
    return {
        "instance_id": f"synth_{slug}_{seed_index:04d}",
        "theme_id": theme_id,
        "chart_type": str(package.get("chart_type") or "bar"),
        "chart_slug": slug,
        "scenario_mode": scenario_mode,
        "seed_id": f"seed_{seed_index:02d}",
        "derived_seed": 20260320 + seed_index * 7919,
        "variation_profile": {},
        "applied_mechanisms": [],
        "applied_events": [],
        "field_roles": build_field_roles(ts),
        "story_metadata": sm,
        "title": title,
        "payload": {"kind": "tabular", "records": records},
    }


def materialize_bar_seeds(
    theme_id: str,
    package: Dict[str, Any],
    out_dir: Path,
    count: int,
    *,
    title: str,
    overwrite: bool,
    dry_run: bool,
) -> Tuple[int, int, List[str]]:
    errors: List[str] = []
    written = skipped = 0
    n = max(1, int(count))
    for i in range(1, n + 1):
        path = out_dir / f"{theme_id}_seed{i:02d}.json"
        if path.is_file() and not overwrite:
            skipped += 1
            continue
        rng = random.Random(20260320 + i * 9973)
        try:
            doc = build_seed_document(package, theme_id, i, rng, title=title)
            if not dry_run:
                write_seed_json_compact(path, doc)
            written += 1
        except (ValueError, OSError, TypeError, KeyError) as e:
            errors.append(f"{path.name}: {e}")
    return written, skipped, errors


def build_arg_parser(description: str) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument(
        "--theme-dir",
        type=Path,
        default=None,
        help="主题目录（默认：当前脚本所在目录）",
    )
    ap.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="seed JSON 目录（默认：<theme-dir>/outputs/data_json）",
    )
    ap.add_argument("--dry-run", action="store_true", help="只统计将要写入，不写盘")
    ap.add_argument("--force", action="store_true", help="即使 title 已相同也重写文件")
    ap.add_argument(
        "--overwrite",
        action="store_true",
        help="物化 seed 时覆盖已存在文件；注入 title 时等同 --force",
    )
    ap.add_argument(
        "--count",
        type=int,
        default=None,
        metavar="N",
        help="物化 N 个 seed（theme_id_seed01..）；不传则仅对已有 seed 注入 title",
    )
    return ap


def main() -> int:
    ap = build_arg_parser(f"{THEME_ID}: package → seed 物化与 title 注入")
    args = ap.parse_args()
    force = bool(args.force or args.overwrite)
    theme_dir = (args.theme_dir or SCRIPT_PATH.parent).resolve()

    try:
        pkg_path = resolve_package_path(theme_dir, THEME_ID)
        package = load_json(pkg_path)
        title = theme_title_from_package(package)
    except (FileNotFoundError, ValueError) as e:
        print(f"[error] {e}", file=sys.stderr)
        return 1

    if args.data_dir is not None:
        data_dir = args.data_dir.resolve()
    else:
        data_dir = theme_dir / "outputs" / "data_json"

    if args.count is not None:
        data_dir.mkdir(parents=True, exist_ok=True)
    elif not data_dir.is_dir():
        print(f"[error] data-dir 不存在: {data_dir}", file=sys.stderr)
        return 1

    errors: List[str] = []
    mat_written = mat_skipped = 0
    if args.count is not None:
        mat_written, mat_skipped, m_err = materialize_bar_seeds(
            THEME_ID,
            package,
            data_dir,
            int(args.count),
            title=title,
            overwrite=force,
            dry_run=args.dry_run,
        )
        errors.extend(m_err)

    paths = sorted(data_dir.glob(f"{THEME_ID}_seed*.json"))
    if not paths:
        errors.append(f"无 seed 文件: {data_dir}")

    updated = unchanged = 0
    for p in paths:
        try:
            st = inject_title_into_seed(p, title, dry_run=args.dry_run, force=force)
            if st == "updated":
                updated += 1
            else:
                unchanged += 1
        except (OSError, json.JSONDecodeError, TypeError) as e:
            errors.append(f"{p.name}: {e}")

    summary = {
        "theme_id": THEME_ID,
        "theme_dir": str(theme_dir),
        "data_dir": str(data_dir),
        "title": title,
        "materialized_written": mat_written,
        "materialized_skipped": mat_skipped,
        "count": args.count,
        "updated": updated,
        "unchanged": unchanged,
        "dry_run": args.dry_run,
        "errors": errors,
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
