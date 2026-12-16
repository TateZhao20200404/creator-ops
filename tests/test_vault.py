import json

from creatorops import db as db_mod
from creatorops import ledger, vault


def _make(tmp_path):
    db_path = tmp_path / "ops.db"
    db_mod.init_db(db_path)
    conn = db_mod.connect(db_path)
    ledger.upsert_creator(conn, handle="alpha", status="candidate")

    (tmp_path / "星耀" / "达人档案").mkdir(parents=True)
    (tmp_path / "星耀" / "达人档案" / "alpha.md").write_text("x", encoding="utf-8")
    (tmp_path / "星耀" / "达人档案" / "beta.md").write_text("x", encoding="utf-8")
    (tmp_path / "星耀" / "达人档案" / "达人档案索引.md").write_text("x", encoding="utf-8")
    (tmp_path / "星耀" / "达人档案表.md").write_text(
        "| 达人 |\n| --- |\n| `@alpha` |\n| @gamma |\n| contact@delta.com |\n",
        encoding="utf-8",
    )
    (tmp_path / "邮件整理").mkdir()
    (tmp_path / "邮件整理" / "_重点监视.json").write_text(
        json.dumps(
            {
                "ig_threads": [{"handle": "alpha"}, {"handle": "@alpha"}],
                "mail_threads": [{"handle": "epsilon"}, {"name": "无handLe"}],
            }
        ),
        encoding="utf-8",
    )
    return db_path


def test_scan_finds_differences(tmp_path):
    db_path = _make(tmp_path)
    rep = vault.scan(tmp_path, db_path)
    assert rep["counts"] == {"db": 1, "watchlist": 2, "files": 2, "table": 2}
    assert rep["files_only"] == ["beta"]
    assert rep["table_only"] == ["gamma"]
    assert rep["watch_only"] == ["epsilon"]
    assert rep["watch_dups"] and "alpha" in rep["watch_dups"]
    assert len(rep["watch_empty"]) == 1
    # 邮箱里的 @ 不能当成 handle
    assert "delta.com" not in rep["table"]


def test_import_missing_adds_as_candidate(tmp_path):
    db_path = _make(tmp_path)
    rep = vault.scan(tmp_path, db_path)
    conn = db_mod.connect(db_path)
    res = vault.import_missing(conn, rep)
    assert set(res["added"]) == {"beta", "gamma", "epsilon"}
    conn2 = db_mod.connect(db_path)
    n = conn2.execute("select count(*) from creators").fetchone()[0]
    assert n == 4


def test_format_report_mentions_counts(tmp_path):
    db_path = _make(tmp_path)
    rep = vault.scan(tmp_path, db_path)
    text = vault.format_report(rep)
    assert "档案表 2" in text and "疑似" not in text
