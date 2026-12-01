#!/usr/bin/env python3
"""Compile data/raw/ (cyber.gc.ca HTML + NIST 800-53A OSCAL) into data/itsp10033.duckdb.

Idempotent: builds into a temp file, validates foreign keys, then atomically
replaces the target. Exits non-zero if validation fails.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import itsp_parse as P  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DEFAULT_DB = ROOT / "data" / "itsp10033.duckdb"

DDL = """
CREATE TABLE controls (
    control_id          VARCHAR PRIMARY KEY,
    family_id           VARCHAR NOT NULL,
    family_name         VARCHAR NOT NULL,
    title               VARCHAR NOT NULL,
    kind                VARCHAR NOT NULL,       -- 'control' | 'activity'
    is_privacy          BOOLEAN NOT NULL,
    in_medium_profile   BOOLEAN NOT NULL,
    withdrawn           BOOLEAN NOT NULL,
    statement           VARCHAR NOT NULL,
    guidance            VARCHAR,
    related_controls    VARCHAR[],
    profile_selection   VARCHAR,                -- raw ITSP.10.033-01 'Suggested for this profile'
    profile_values      VARCHAR,                -- raw 'Suggested placeholder values'
    profile_notes       VARCHAR
);
CREATE TABLE enhancements (
    enhancement_id      VARCHAR PRIMARY KEY,
    parent_control_id   VARCHAR NOT NULL REFERENCES controls(control_id),
    title               VARCHAR NOT NULL,
    in_medium_profile   BOOLEAN NOT NULL,
    withdrawn           BOOLEAN NOT NULL,
    statement           VARCHAR NOT NULL,
    guidance            VARCHAR,
    related_controls    VARCHAR[],
    profile_selection   VARCHAR,
    profile_values      VARCHAR,
    profile_notes       VARCHAR
);
CREATE TABLE odps (
    odp_id              VARCHAR PRIMARY KEY,
    target_id           VARCHAR NOT NULL,
    ordinal             INTEGER NOT NULL,
    param_label         VARCHAR NOT NULL,
    placeholder         VARCHAR NOT NULL,       -- exact bracket text in the statement
    medium_default      VARCHAR,
    constraint_notes    VARCHAR
);
CREATE TABLE assessment_procedures (
    procedure_id        VARCHAR PRIMARY KEY,
    target_id           VARCHAR NOT NULL,
    method              VARCHAR NOT NULL,       -- DETERMINE | EXAMINE | INTERVIEW | TEST
    label               VARCHAR,
    objective           VARCHAR NOT NULL,
    source              VARCHAR NOT NULL        -- 'NIST-800-53A' until ITSP.10.033-02 is published
);
CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR);
"""

FAMILY_FILES = "data/raw/html/*.html"


def is_privacy(fam: str, title: str) -> bool:
    t = title.lower()
    return fam == "PT" or "privacy" in t or "personal information" in t


def load(raw: Path):
    controls, enhancements, warnings = [], [], []
    for f in sorted((raw / "html").glob("*.html")):
        if f.name.startswith("profile-"):
            continue
        fp = P.parse_family_page(f.read_text(encoding="utf-8"))
        controls += fp.controls
        enhancements += fp.enhancements
        warnings += fp.warnings
    prof_path = raw / "html" / "profile-medium.html"
    profile = P.parse_profile_page(prof_path.read_text(encoding="utf-8")) if prof_path.exists() else {}
    if not profile:
        warnings.append("medium profile missing or empty: in_medium_profile will be false everywhere")
    nist_path = raw / "nist-800-53-rev5.json"
    assess = P.parse_nist_53a(json.loads(nist_path.read_text())["catalog"]) if nist_path.exists() else []
    return controls, enhancements, profile, assess, warnings


def build(raw: Path, out: Path, quiet: bool = False) -> dict:
    controls, enhancements, profile, assess, warnings = load(raw)
    if not controls:
        raise SystemExit(f"no controls parsed from {raw/'html'} - run `mise run fetch` first")

    ids = {c["control_id"] for c in controls}
    enh_ids = {e["enhancement_id"] for e in enhancements}
    all_ids = ids | enh_ids

    odps, unmatched_defaults = [], 0
    for item in controls + enhancements:
        tid = item.get("control_id") or item["enhancement_id"]
        prof = profile.get(tid, {})
        item["_prof"] = prof
        if item["withdrawn"]:
            continue
        o = P.extract_odps(tid, item["statement"])
        unmatched_defaults += len(P.assign_defaults(o, prof.get("placeholders", [])))
        for n, x in enumerate(o, 1):
            x["ordinal"] = n
        odps += o

    tmp = out.with_suffix(".duckdb.tmp")
    for p in (tmp, Path(str(tmp) + ".wal")):
        if p.exists():
            p.unlink()
    con = duckdb.connect(str(tmp))
    con.execute(DDL)

    con.executemany(
        "INSERT INTO controls VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [(c["control_id"], c["family_id"], c["family_name"], c["title"], c["kind"],
          is_privacy(c["family_id"], c["title"]),
          bool(c["_prof"].get("selected")) and not c["withdrawn"], c["withdrawn"],
          c["statement"], c["guidance"], c["related_controls"] or None,
          c["_prof"].get("selection"), c["_prof"].get("placeholder_raw"), c["_prof"].get("notes"))
         for c in controls])

    orphans = [e["enhancement_id"] for e in enhancements if e["parent_control_id"] not in ids]
    if orphans:
        raise SystemExit(f"FK violation: {len(orphans)} enhancements without parent: {orphans[:5]}")
    con.executemany(
        "INSERT INTO enhancements VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [(e["enhancement_id"], e["parent_control_id"], e["title"],
          bool(e["_prof"].get("selected")) and not e["withdrawn"], e["withdrawn"],
          e["statement"], e["guidance"], e["related_controls"] or None,
          e["_prof"].get("selection"), e["_prof"].get("placeholder_raw"), e["_prof"].get("notes"))
         for e in enhancements])

    con.executemany(
        "INSERT INTO odps VALUES (?,?,?,?,?,?,?)",
        [(o["odp_id"], o["target_id"], o["ordinal"], o["param_label"], o["placeholder"],
          o.get("medium_default"), o["constraint_notes"]) for o in odps])

    kept, dropped, counters = [], 0, {}
    for a in assess:
        if a["target_id"] not in all_ids:
            dropped += 1
            continue
        k = (a["target_id"], a["method"])
        counters[k] = counters.get(k, 0) + 1
        kept.append((f"{a['target_id']}-{a['method'][:3]}-{counters[k]:02d}", a["target_id"],
                     a["method"], a["label"], a["objective"], "NIST-800-53A"))
    con.executemany("INSERT INTO assessment_procedures VALUES (?,?,?,?,?,?)", kept)

    # FK validation for odps / assessment targets (not declared: targets span two tables)
    bad = con.execute("""
        SELECT count(*) FROM (SELECT target_id FROM odps UNION ALL SELECT target_id FROM assessment_procedures) t
        WHERE target_id NOT IN (SELECT control_id FROM controls UNION SELECT enhancement_id FROM enhancements)
    """).fetchone()[0]
    if bad:
        raise SystemExit(f"FK violation: {bad} odp/assessment rows reference unknown targets")

    missing_prof = sorted(all_ids - set(profile)) if profile else []

    con.execute("INSTALL fts; LOAD fts;")
    con.execute("PRAGMA create_fts_index('controls','control_id','title','statement','guidance',"
                "stemmer='porter', stopwords='english', overwrite=1)")
    con.execute("PRAGMA create_fts_index('enhancements','enhancement_id','title','statement','guidance',"
                "stemmer='porter', stopwords='english', overwrite=1)")

    manifest = (raw / "manifest.json")
    stats = {
        "built_at": datetime.now(timezone.utc).isoformat(),
        "controls": len(controls),
        "enhancements": len(enhancements),
        "medium_controls": con.execute("SELECT count(*) FROM controls WHERE in_medium_profile").fetchone()[0],
        "medium_enhancements": con.execute("SELECT count(*) FROM enhancements WHERE in_medium_profile").fetchone()[0],
        "odps": len(odps),
        "odps_with_medium_default": sum(1 for o in odps if o.get("medium_default")),
        "profile_values_unmatched": unmatched_defaults,
        "assessment_rows": len(kept),
        "assessment_rows_dropped_no_target": dropped,
        "ids_missing_from_profile": len(missing_prof),
        "parse_warnings": len(warnings),
        "assessment_source": "NIST-800-53A (ITSP.10.033-02 not published)",
    }
    con.executemany("INSERT INTO meta VALUES (?,?)", [(k, str(v)) for k, v in stats.items()])
    if manifest.exists():
        con.execute("INSERT INTO meta VALUES ('manifest', ?)", [manifest.read_text()])
    con.execute("CHECKPOINT")
    con.close()
    os.replace(tmp, out)

    if not quiet:
        for w in warnings:
            print(f"warn: {w}", file=sys.stderr)
        if missing_prof:
            print(f"warn: {len(missing_prof)} catalogue IDs absent from profile, e.g. {missing_prof[:8]}",
                  file=sys.stderr)
        print(json.dumps(stats, indent=2))
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", type=Path, default=RAW)
    ap.add_argument("--out", type=Path, default=DEFAULT_DB)
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args()
    build(a.raw, a.out, a.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
