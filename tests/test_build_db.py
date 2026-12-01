import duckdb


def test_counts_and_fk(fixture_db):
    path, stats = fixture_db
    assert stats["controls"] == 4
    assert stats["assessment_rows"] > 0
    con = duckdb.connect(str(path), read_only=True)
    assert con.execute("""SELECT count(*) FROM enhancements e LEFT JOIN controls c
                          ON e.parent_control_id=c.control_id WHERE c.control_id IS NULL""").fetchone()[0] == 0
    # withdrawn items are never in the medium profile and carry no ODPs
    assert con.execute("SELECT in_medium_profile FROM controls WHERE control_id='AC-13'").fetchone()[0] is False
    assert con.execute("SELECT count(*) FROM odps WHERE target_id='AC-13'").fetchone()[0] == 0


def test_medium_defaults_applied(fixture_db):
    con = duckdb.connect(str(fixture_db[0]), read_only=True)
    rows = dict(con.execute("SELECT odp_id, medium_default FROM odps WHERE target_id='AC-07'").fetchall())
    assert rows["AC-07_odp.01"] == "of a maximum of 5"
    assert rows["AC-07_odp.02"] == "period of at least 5 minutes"


def test_fts_index_exists(fixture_db):
    con = duckdb.connect(str(fixture_db[0]), read_only=True)
    con.execute("LOAD fts")
    hits = con.execute("""SELECT control_id FROM (SELECT control_id,
        fts_main_controls.match_bm25(control_id, 'logon attempts') s FROM controls) WHERE s IS NOT NULL""").fetchall()
    assert ("AC-07",) in hits


def test_rebuild_is_idempotent(fixture_db, tmp_path):
    import build_db
    raw = fixture_db[0].parent
    out = tmp_path / "again.duckdb"
    a = build_db.build(raw, out, quiet=True)
    b = build_db.build(raw, out, quiet=True)
    a.pop("built_at"), b.pop("built_at")
    assert a == b
