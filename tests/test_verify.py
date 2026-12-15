from typer.testing import CliRunner

from creatorops.cli import app
from creatorops.db import connect, init_db

runner = CliRunner()


def _seed(db, send_id):
    init_db(db)
    with connect(db) as conn:
        conn.execute("INSERT INTO creators(handle, created_at) VALUES ('demo', '2000-01-01')")
        conn.execute(
            "INSERT INTO sends(id, handle, stage, channel, receipt) VALUES (?, 'demo', 'first_touch', 'dm', 'pending')",
            (send_id,),
        )


def _rows(db):
    with connect(db) as conn:
        return [tuple(row) for row in conn.execute("SELECT id, receipt, evidence FROM sends ORDER BY id")]


def _verify(db, *args):
    return runner.invoke(app, ["verify", *args, "--db", str(db)])


def test_verify_missing_repeat_and_conflict(tmp_path):
    db = tmp_path / "receipt.sqlite"
    _seed(db, 42)

    missing = _verify(db, "--send-id", "404", "--ok", "--evidence", "step-missing")
    assert missing.exit_code == 2
    assert "未找到" in missing.output
    assert _rows(db) == [(42, "pending", None)]

    first = _verify(db, "--send-id", "42", "--ok", "--evidence", "step-first")
    assert first.exit_code == 0
    assert "→ sent" in first.output
    assert _rows(db) == [(42, "sent", "step-first")]

    repeated = _verify(db, "--send-id", "42", "--ok", "--evidence", "step-repeat")
    assert repeated.exit_code == 0
    assert "已确认" in repeated.output
    assert "→ sent" not in repeated.output
    assert _rows(db) == [(42, "sent", "step-first")]

    reverse = _verify(db, "--send-id", "42", "--no-ok", "--evidence", "step-reverse")
    assert reverse.exit_code == 2
    assert "冲突" in reverse.output
    assert "→ failed" not in reverse.output
    assert _rows(db) == [(42, "sent", "step-first")]


def test_pending_receipt_can_be_marked_failed(tmp_path):
    db = tmp_path / "receipt.sqlite"
    _seed(db, 8)

    failed = _verify(db, "--send-id", "8", "--no-ok", "--evidence", "first-fail")
    assert failed.exit_code == 0
    assert "→ failed" in failed.output
    assert _rows(db) == [(8, "failed", "first-fail")]
