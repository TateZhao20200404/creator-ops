from pathlib import Path

import pytest

from creatorops import discover, ledger, rules
from creatorops.db import connect, init_db

RULES_DIR = Path(__file__).resolve().parents[1] / "rules"


@pytest.fixture()
def conn(tmp_path):
    db = tmp_path / "t.db"
    init_db(db)
    c = connect(db)
    yield c
    c.close()


@pytest.fixture(scope="module")
def r():
    return rules.load_rules(RULES_DIR)


def test_normalize_handle_variants():
    cases = {
        "@Foo.Bar": "foo.bar",
        "https://www.instagram.com/foo.bar/": "foo.bar",
        "instagram.com/foo.bar?hl=fr": "foo.bar",
        "  @foo.bar  ": "foo.bar",
        "https://instagram.com/foo.bar/reels/": "foo.bar",
    }
    for raw, want in cases.items():
        assert discover.normalize_handle(raw) == want


def test_discover_dedupes_batch_and_db(conn):
    first = discover.discover(
        conn,
        seeds=["@me"],
        candidates=[
            {"handle": "@a", "followers": 1000},
            {"handle": "https://instagram.com/a/", "followers": 1000},
            {"handle": "@me"},
        ],
        source="test",
    )
    assert first["added"] == ["a"]
    reasons = {s["why"] for s in first["skipped"]}
    assert any("批次内重复" in x for x in reasons)
    assert any("种子账号" in x for x in reasons)

    second = discover.discover(conn, seeds=[], candidates=[{"handle": "a"}], source="test")
    assert second["added"] == []
    assert any("库内已存在" in s["why"] for s in second["skipped"])


def test_alias_prevents_duplicate_person(conn):
    discover.discover(conn, seeds=[], candidates=[{"handle": "@x.y"}], source="test")
    ledger.add_alias(conn, handle="x.y", alias="@X.Y", reason="test")
    assert ledger.find_handle(conn, "x.y") == "x.y"
    res = discover.discover(conn, seeds=[], candidates=[{"handle": "@X.Y"}], source="test")
    assert res["added"] == []


def test_from_payload_metrics_and_fragile(conn, r):
    payload = {
        "handle": "@demo",
        "followers": 61000,
        "posts": 233,
        "likes": [1003, 637, 794, 50, 136, 23000, 297, 227, 731],
        "source": "measured",
    }
    out = discover.from_payload(payload, r["scoring"])
    assert out["handle"] == "demo"
    got = {m["metric"]: m["value"] for m in out["metrics"]}
    assert got["avg_likes"] > got["median_likes"]
    assert out["summary"]["fragile"] is True
    assert any("fragile" in w for w in out["warnings"])


def test_from_payload_thin_sample_is_unverified(conn, r):
    out = discover.from_payload({"handle": "thin", "likes": [10, 20, 30]}, r["scoring"])
    assert any(m["source"] == "unverified" for m in out["metrics"])
    assert out["warnings"]
