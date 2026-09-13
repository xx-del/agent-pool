import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from db_health import check_integrity, run_report


def test_integrity_ok_on_healthy_db(tmp_db):
    con = sqlite3.connect(tmp_db)
    result = check_integrity(con)
    con.close()
    assert result["ok"] is True
    assert result["detail"] == "ok"


def test_integrity_fails_on_corrupt_db(tmp_path, monkeypatch):
    import db_health

    class FakeCon:
        def execute(self, sql):
            class Cur:
                def fetchone(self):
                    return ["database disk image is malformed"]
            return Cur()

    con = FakeCon()
    result = db_health.check_integrity(con)
    assert result["ok"] is False
    assert "malformed" in result["detail"]


def test_run_report_missing_db(tmp_path, monkeypatch, capsys):
    import db_health
    monkeypatch.setattr(db_health, "DB_PATH", tmp_path / "nope.db")
    run_report()
    out = capsys.readouterr().out
    assert "integrity" in out