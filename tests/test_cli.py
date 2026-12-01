def test_search_shape_and_cap(cli):
    code, data, _ = cli("search", "logon attempts", "--limit", "99")
    assert code == 0 and data and len(data) <= 15
    assert set(data[0]) == {"id", "family", "title", "score"}
    assert data[0]["id"] == "AC-07"


def test_search_family_filter_and_profile(cli):
    _, data, _ = cli("search", "account", "--family", "zz")
    assert data == []
    _, med, _ = cli("search", "supervision review", "--profile", "medium")
    assert all(h["id"] != "AC-13" for h in med)  # withdrawn never returned


def test_get_normalizes_and_strips(cli):
    code, data, raw = cli("get", "ac-7")
    assert code == 0 and data[0]["id"] == "AC-07"
    assert "guidance" not in data[0] and "null" not in raw and "[]" not in raw


def test_get_verbose_includes_guidance(cli):
    _, data, _ = cli("get", "AC-02", "--verbose")
    assert "guidance" in data[0] and "related" in data[0]


def test_get_inlines_odps(cli):
    _, data, _ = cli("get", "AC-07", "--with-odp")
    st = data[0]["statement"]
    assert "[ODP AC-07_odp.01: of a maximum of 5]" in st
    assert "[Assignment:" not in st
    assert data[0]["odp"][0] == {"id": "AC-07_odp.01", "label": "number", "gc": "of a maximum of 5", "fmt": "count"}


def test_get_enhancements_medium_only(cli):
    _, data, _ = cli("get", "AC-02", "--with-enhancements")
    ids = [e["id"] for e in data[0]["enh"]]
    assert "AC-02(01)" in ids and "AC-02(10)" not in ids


def test_get_cap(cli):
    code, data, _ = cli("get", ",".join(f"AC-{i}" for i in range(1, 12)))
    assert code == 2 and "max 10" in data["error"]


def test_get_invalid_and_missing(cli):
    code, data, _ = cli("get", "nope")
    assert code == 2
    _, data, _ = cli("get", "AC-99")
    assert data == [{"id": "AC-99", "error": "not found"}]


def test_assess_grouping(cli):
    _, data, _ = cli("assess", "AC-02")
    e = data["AC-02"]
    assert {"EXAMINE", "INTERVIEW", "TEST", "src", "n_objectives"} <= set(e)
    assert "DETERMINE" not in e
    _, data, _ = cli("assess", "AC-02", "--objectives")
    assert 0 < len(data["AC-02"]["DETERMINE"]) <= 12


def test_family_summary(cli):
    _, data, _ = cli("family-summary", "--profile", "all")
    assert data[0]["family_id"] == "AC" and data[0]["base_count"] == 3  # AC-13 withdrawn


def test_tsv(cli):
    _, _, raw = cli("--format", "tsv", "search", "account")
    assert raw.splitlines()[0] == "id\tfamily\ttitle\tscore"


def test_missing_db(monkeypatch, tmp_path):
    import control_cli
    monkeypatch.setenv("ITSP_DB", str(tmp_path / "none.duckdb"))
    code, text = control_cli.run(["family-summary"])
    assert code == 2 and "mise run" in text
