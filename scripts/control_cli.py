#!/usr/bin/env python3
"""Token-minimal query CLI over data/itsp10033.duckdb (ITSP.10.033 / -01, NIST 800-53A objectives).

  search <query> [--profile medium|all] [--family AC] [--limit 8]
  get <ID,ID,...> [--with-enhancements] [--with-odp] [--verbose] [--profile medium|all]
  assess <ID,ID,...> [--objectives]
  family-summary [--profile medium|all]

Output: compact JSON (default) or TSV. Null/empty fields are omitted.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from itsp_parse import bracket_spans, norm_id  # noqa: E402

MAX_GET = 10
MAX_SEARCH = 15
ASSESS_OBJ_CAP = 12  # determination statements per target when --objectives


class CliError(Exception):
    pass


def db_path() -> Path:
    return Path(os.environ.get("ITSP_DB", ROOT / "data" / "itsp10033.duckdb"))


def connect():
    import duckdb
    p = db_path()
    if not p.exists():
        raise CliError(f"database not found at {p}; run `mise run fetch && mise run build` in {ROOT}")
    con = duckdb.connect(str(p), read_only=True)
    con.execute("LOAD fts")
    return con


def compact(obj):
    if isinstance(obj, dict):
        return {k: compact(v) for k, v in obj.items() if v not in (None, [], {}, "")}
    if isinstance(obj, list):
        return [compact(v) for v in obj]
    return obj


def parse_ids(raw: str) -> list[str]:
    ids, bad = [], []
    for tok in [t for t in re.split(r"[,\s]+", raw) if t]:
        n = norm_id(tok)
        (ids if n else bad).append(n or tok)
    if bad:
        raise CliError(f"invalid control id(s): {','.join(bad)}")
    ids = list(dict.fromkeys(ids))
    if len(ids) > MAX_GET:
        raise CliError(f"max {MAX_GET} IDs per call (got {len(ids)}); split into batches")
    return ids


# ------------------------------------------------------------------ search

def cmd_search(con, a) -> list[dict]:
    limit = max(1, min(a.limit, MAX_SEARCH))
    prof = "AND in_medium_profile" if a.profile == "medium" else ""
    fam_c = "AND family_id = $fam" if a.family else ""
    fam_e = "AND split_part(enhancement_id,'-',1) = $fam" if a.family else ""
    sql = f"""
    SELECT id, family, title, score FROM (
      SELECT control_id AS id, family_id AS family, title,
             fts_main_controls.match_bm25(control_id, $q) AS score
      FROM controls WHERE NOT withdrawn {prof} {fam_c}
      UNION ALL
      SELECT enhancement_id, split_part(enhancement_id,'-',1), title,
             fts_main_enhancements.match_bm25(enhancement_id, $q)
      FROM enhancements WHERE NOT withdrawn {prof} {fam_e}
    ) WHERE score IS NOT NULL ORDER BY score DESC, id LIMIT {limit}"""
    params = {"q": a.query}
    if a.family:
        params["fam"] = a.family.upper()
    rows = con.execute(sql, params).fetchall()
    return [{"id": r[0], "family": r[1], "title": r[2], "score": round(r[3], 2)} for r in rows]


# ------------------------------------------------------------------ get

def inline_odps(statement: str, odps: list[tuple]) -> str:
    """Replace each placeholder (in order) with [ODP <id>: <value|unset>]."""
    spans = bracket_spans(statement)
    out, last = [], 0
    for (s, e), (odp_id, _label, default, _notes) in zip(spans, odps):
        out.append(statement[last:s])
        out.append(f"[ODP {odp_id}: {default or 'unset'}]")
        last = e
    out.append(statement[last:])
    return "".join(out)


def _odps_for(con, tid: str) -> list[tuple]:
    return con.execute(
        "SELECT odp_id, param_label, medium_default, constraint_notes FROM odps WHERE target_id=? ORDER BY ordinal",
        [tid]).fetchall()


def _render(con, tid, title, statement, guidance, related, in_med, values, notes, a) -> dict:
    item = {"id": tid, "title": title}
    if not in_med:
        item["medium"] = False
    if a.with_odp:
        odps = _odps_for(con, tid)
        item["statement"] = inline_odps(statement, odps)
        if odps:
            item["odp"] = [compact({"id": o[0], "label": o[1], "gc": o[2], "fmt": o[3]}) for o in odps]
        if values:
            item["gc_values_raw"] = values
    else:
        item["statement"] = statement
    if notes:
        item["profile_notes"] = notes
    if a.verbose:
        item["guidance"] = guidance
        item["related"] = related
    return item


def cmd_get(con, a) -> list[dict]:
    ids = parse_ids(a.ids)
    out = []
    for tid in ids:
        if "(" in tid:
            r = con.execute("""SELECT enhancement_id, title, statement, guidance, related_controls,
                               in_medium_profile, profile_values, profile_notes, withdrawn
                               FROM enhancements WHERE enhancement_id=?""", [tid]).fetchone()
            if not r:
                out.append({"id": tid, "error": "not found"})
                continue
            out.append(_render(con, *r[:8], a))
            continue
        r = con.execute("""SELECT control_id, title, statement, guidance, related_controls,
                           in_medium_profile, profile_values, profile_notes, family_name, kind, is_privacy
                           FROM controls WHERE control_id=?""", [tid]).fetchone()
        if not r:
            out.append({"id": tid, "error": "not found"})
            continue
        item = _render(con, *r[:8], a)
        if r[9] == "activity":
            item["kind"] = "activity"
        if r[10]:
            item["privacy"] = True
        if a.with_enhancements:
            med = "AND in_medium_profile" if a.profile == "medium" else ""
            enh = con.execute(f"""SELECT enhancement_id, title, statement, guidance, related_controls,
                                  in_medium_profile, profile_values, profile_notes
                                  FROM enhancements WHERE parent_control_id=? AND NOT withdrawn {med}
                                  ORDER BY enhancement_id""", [tid]).fetchall()
            if enh:
                item["enh"] = [_render(con, *e, a) for e in enh]
        out.append(item)
    return compact(out)


# ------------------------------------------------------------------ assess

def cmd_assess(con, a) -> dict:
    ids = parse_ids(a.ids)
    out = {}
    for tid in ids:
        rows = con.execute("""SELECT method, label, objective FROM assessment_procedures
                              WHERE target_id=? ORDER BY procedure_id""", [tid]).fetchall()
        if not rows:
            out[tid] = {"error": "no assessment procedures"}
            continue
        entry: dict = {}
        for method, label, obj in rows:
            if method == "DETERMINE":
                if not a.objectives:
                    entry["n_objectives"] = entry.get("n_objectives", 0) + 1
                    continue
                lst = entry.setdefault("DETERMINE", [])
                if len(lst) < ASSESS_OBJ_CAP:
                    lst.append(f"{label} {obj}" if label else obj)
                continue
            entry.setdefault(method, []).append(obj)
        entry["src"] = "NIST-800-53A"
        out[tid] = entry
    return compact(out)


# ------------------------------------------------------------------ family-summary

def cmd_family_summary(con, a) -> list[dict]:
    med = "AND in_medium_profile" if a.profile == "medium" else ""
    rows = con.execute(f"""
      SELECT c.family_id, any_value(c.family_name),
             count(DISTINCT c.control_id) FILTER (WHERE NOT c.withdrawn {med.replace('in_', 'c.in_')}),
             (SELECT count(*) FROM enhancements e
               WHERE split_part(e.enhancement_id,'-',1)=c.family_id AND NOT e.withdrawn {med.replace('in_', 'e.in_')})
      FROM controls c GROUP BY c.family_id ORDER BY c.family_id""").fetchall()
    return [{"family_id": r[0], "family_name": r[1], "base_count": r[2], "enhancement_count": r[3]} for r in rows]


# ------------------------------------------------------------------ output

def to_tsv(data) -> str:
    if isinstance(data, dict):
        data = [{"id": k, **v} for k, v in data.items()]
    if not data:
        return ""
    cols = list(dict.fromkeys(k for row in data for k in row))
    def cell(v):
        if isinstance(v, (list, dict)):
            v = json.dumps(v, separators=(",", ":"), ensure_ascii=False)
        return "" if v is None else str(v).replace("\t", " ").replace("\n", " ")
    return "\n".join(["\t".join(cols)] + ["\t".join(cell(r.get(c)) for c in cols) for r in data])


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="control_cli", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", choices=["json", "tsv"], default="json")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="BM25 search over controls and enhancements")
    s.add_argument("query")
    s.add_argument("--profile", choices=["medium", "all"], default="medium")
    s.add_argument("--family")
    s.add_argument("--limit", type=int, default=8)

    g = sub.add_parser("get", help=f"fetch up to {MAX_GET} controls/enhancements")
    g.add_argument("ids")
    g.add_argument("--with-enhancements", action="store_true")
    g.add_argument("--with-odp", action="store_true")
    g.add_argument("--verbose", action="store_true", help="include guidance and related controls")
    g.add_argument("--profile", choices=["medium", "all"], default="medium",
                   help="enhancement filter for --with-enhancements")

    x = sub.add_parser("assess", help="assessment methods/objects (NIST 800-53A) per target")
    x.add_argument("ids")
    x.add_argument("--objectives", action="store_true",
                   help=f"include determination statements (max {ASSESS_OBJ_CAP}/target)")

    f = sub.add_parser("family-summary", help="control counts per family")
    f.add_argument("--profile", choices=["medium", "all"], default="medium")
    return ap


def run(argv: list[str] | None = None) -> tuple[int, str]:
    a = build_parser().parse_args(argv)
    try:
        con = connect()
        data = {"search": cmd_search, "get": cmd_get, "assess": cmd_assess,
                "family-summary": cmd_family_summary}[a.cmd](con, a)
    except CliError as e:
        return 2, json.dumps({"error": str(e)}, separators=(",", ":"))
    if a.format == "tsv":
        return 0, to_tsv(data)
    return 0, json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def main() -> int:
    code, text = run()
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
