from conftest import FIX
import itsp_parse as P


def test_norm_id():
    assert P.norm_id("ac-2") == "AC-02"
    assert P.norm_id("AC-2(1)") == "AC-02(01)"
    assert P.norm_id("ac-2.1") == "AC-02(01)"
    assert P.norm_id("IA-02(400)") == "IA-02(400)"
    assert P.norm_id("AC-02 (03)") == "AC-02(03)"
    assert P.norm_id("bogus") is None


def test_find_refs_dedupes():
    assert P.find_refs("AU-02, AU-06, AC-03(10), AU-02.") == ["AU-02", "AU-06", "AC-03(10)"]


def test_family_page():
    fp = P.parse_family_page((FIX / "family-ac.html").read_text())
    assert fp.family_id == "AC" and fp.family_name == "Access control"
    assert not fp.warnings
    by = {c["control_id"]: c for c in fp.controls}
    assert {"AC-02", "AC-07", "AC-12", "AC-13"} <= set(by)
    ac2 = by["AC-02"]
    assert ac2["title"] == "Account management"
    assert ac2["statement"].startswith("A. Define and document")
    assert " D. Specify 1. authorized users" in ac2["statement"]
    assert "AC-02" not in ac2["related_controls"]
    # inline "Activity/Control:" paragraph (no h3 Control section)
    assert by["AC-12"]["statement"].startswith("Automatically terminate a user session")
    assert by["AC-13"]["withdrawn"]


def test_enhancements():
    fp = P.parse_family_page((FIX / "family-ac.html").read_text())
    enh = {e["enhancement_id"]: e for e in fp.enhancements}
    e2 = enh["AC-02(02)"]
    assert e2["title"] == "Automated temporary and emergency accounts management"
    assert e2["statement"].startswith("Automatically [Selection (1): remove; disable]")
    assert e2["guidance"].startswith("Management of temporary")
    assert enh["AC-02(04)"]["related_controls"] == ["AU-02", "AU-06"]
    assert enh["AC-02(10)"]["withdrawn"]


def test_extract_odps_nested_selection():
    stmt = ("Enforce [Assignment: organization-defined number] tries; then [Selection (1 or more): "
            "lock for [Assignment: organization-defined time period]; notify admin].")
    o = P.extract_odps("AC-07", stmt)
    assert [x["odp_id"] for x in o] == ["AC-07_odp.01", "AC-07_odp.02"]
    assert o[0]["param_label"] == "number" and o[0]["constraint_notes"] == "count"
    assert o[1]["param_label"] == "Selection (1 or more)"
    assert o[1]["constraint_notes"] == "any of: lock for <time period>|notify admin"


def test_placeholder_values():
    f = P.parse_placeholder_values
    assert f("NA") == []
    assert f("(J) frequency [at a frequency no longer than monthly]") == [
        ("frequency", "at a frequency no longer than monthly")]
    assert f("A. number [of a maximum of 5] A. time period [period of at least 5 minutes]") == [
        ("number", "of a maximum of 5"), ("time period", "period of at least 5 minutes")]
    assert f("[ SSC ]") == [("", "SSC")]
    assert f("[1] privileged commands [x] [2] actions [y]") == [("privileged commands", "x"), ("actions", "y")]


def test_assign_defaults_by_label_in_order():
    odps = P.extract_odps("AC-07", "limit [Assignment: organization-defined number] in "
                                   "[Assignment: organization-defined time period]")
    left = P.assign_defaults(odps, [("number", "5"), ("time period", "5 minutes"), ("color", "red")])
    assert [o["medium_default"] for o in odps] == ["5", "5 minutes"]
    assert left == [("color", "red")]


def test_profile_page():
    prof = P.parse_profile_page((FIX / "profile-medium.html").read_text())
    assert prof["AC-02"]["selected"] is True
    assert prof["AC-07"]["placeholders"][0] == ("number", "of a maximum of 5")
    assert prof["AC-13"]["selected"] is False


def test_nist_53a():
    import json
    rows = P.parse_nist_53a(json.loads((FIX / "nist-800-53-rev5.json").read_text())["catalog"])
    methods = {r["method"] for r in rows if r["target_id"] == "AC-02"}
    assert methods == {"DETERMINE", "EXAMINE", "INTERVIEW", "TEST"}
    assert any(r["target_id"] == "AC-02(01)" for r in rows)
    det = next(r for r in rows if r["method"] == "DETERMINE" and r["target_id"] == "AC-02")
    assert det["label"].startswith("AC-02a.")
