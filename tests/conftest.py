import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="session")
def fixture_db(tmp_path_factory):
    import build_db
    raw = tmp_path_factory.mktemp("raw")
    (raw / "html").mkdir()
    shutil.copy(FIX / "family-ac.html", raw / "html" / "access-control.html")
    shutil.copy(FIX / "profile-medium.html", raw / "html" / "profile-medium.html")
    shutil.copy(FIX / "nist-800-53-rev5.json", raw / "nist-800-53-rev5.json")
    out = raw / "test.duckdb"
    stats = build_db.build(raw, out, quiet=True)
    return out, stats


@pytest.fixture()
def cli(fixture_db, monkeypatch):
    import json
    import control_cli
    monkeypatch.setenv("ITSP_DB", str(fixture_db[0]))

    def run(*argv):
        code, text = control_cli.run(list(argv))
        return code, (json.loads(text) if text.startswith(("[", "{")) else text), text
    return run
