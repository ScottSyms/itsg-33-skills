"""Token budgets (cl100k_base as a proxy for the Claude tokenizer).

Runs against the real database when present (data/itsp10033.duckdb), else the fixture DB.
"""
import pytest
from conftest import ROOT

tiktoken = pytest.importorskip("tiktoken")
ENC = tiktoken.get_encoding("cl100k_base")
REAL = ROOT / "data" / "itsp10033.duckdb"


@pytest.fixture()
def tok(fixture_db, monkeypatch):
    import control_cli
    monkeypatch.setenv("ITSP_DB", str(REAL if REAL.exists() else fixture_db[0]))

    def run(*argv):
        code, text = control_cli.run(list(argv))
        assert code == 0, text
        return len(ENC.encode(text))
    return run


def test_search_budget(tok):
    assert tok("search", "account management", "--limit", "8") < 300


def test_single_get_budget(tok):
    assert tok("get", "AC-07", "--with-odp") <= 350


def test_batch_get_budget_real(tok):
    if not REAL.exists():
        pytest.skip("real DB not built")
    ids = "IA-02,IA-05,AC-03,AC-07,AC-11,AC-12,AU-02,AU-03,SC-08,SC-13"
    assert tok("get", ids) < 1500


def test_batch_assess_budget_real(tok):
    if not REAL.exists():
        pytest.skip("real DB not built")
    assert tok("assess", "AC-07,AC-11,AU-03,IA-05,SC-08") < 1500
