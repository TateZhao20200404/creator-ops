"""SQLite 台账：建库、迁移与连接。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS creators (
    handle      TEXT PRIMARY KEY,
    platform    TEXT NOT NULL DEFAULT 'instagram',
    name        TEXT,
    language    TEXT,
    channel     TEXT,
    followers   INTEGER,
    posts       INTEGER,
    status      TEXT NOT NULL DEFAULT 'candidate',
    notes       TEXT,
    created_at  TEXT NOT NULL,
    discovered_from TEXT
);

CREATE TABLE IF NOT EXISTS aliases (
    alias       TEXT PRIMARY KEY,
    handle      TEXT NOT NULL REFERENCES creators(handle),
    reason      TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    handle      TEXT NOT NULL REFERENCES creators(handle),
    metric      TEXT NOT NULL,
    value       REAL NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('measured','self_reported','unverified')),
    window      INTEGER,
    measured_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scores (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    handle           TEXT NOT NULL REFERENCES creators(handle),
    relevance        INTEGER NOT NULL DEFAULT 0,
    authenticity     INTEGER NOT NULL DEFAULT 0,
    audience         INTEGER NOT NULL DEFAULT 0,
    price_band       INTEGER NOT NULL DEFAULT 0,
    health           INTEGER NOT NULL DEFAULT 0,
    tier_level       INTEGER NOT NULL DEFAULT 0,
    total            INTEGER NOT NULL,
    max_total        INTEGER NOT NULL DEFAULT 24,
    ratio            REAL NOT NULL DEFAULT 0,
    tier             TEXT NOT NULL,
    veto             TEXT NOT NULL DEFAULT '[]',
    escalate         TEXT NOT NULL DEFAULT '[]',
    missing          TEXT NOT NULL DEFAULT '[]',
    scored_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS drafts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    handle      TEXT NOT NULL REFERENCES creators(handle),
    stage       TEXT NOT NULL,
    lang        TEXT NOT NULL,
    body        TEXT NOT NULL,
    valid       INTEGER NOT NULL DEFAULT 0,
    violations  TEXT NOT NULL DEFAULT '[]',
    template_id TEXT,
    created_at  TEXT NOT NULL
);

-- 沟通事件：与「一人一档」的 Markdown 时间线同源，便于查「对这人说过什么」
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    handle      TEXT NOT NULL,
    channel     TEXT,
    direction   TEXT NOT NULL DEFAULT 'out' CHECK (direction IN ('out','in','note')),
    stage       TEXT,
    template_id TEXT,
    summary     TEXT NOT NULL,
    at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_handle ON events(handle, at);

CREATE TABLE IF NOT EXISTS sends (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    handle      TEXT NOT NULL REFERENCES creators(handle),
    stage       TEXT NOT NULL,
    channel     TEXT NOT NULL,
    draft_id    INTEGER REFERENCES drafts(id),
    receipt     TEXT NOT NULL DEFAULT 'pending'
                CHECK (receipt IN ('pending','sent','failed')),
    evidence    TEXT,
    sent_at     TEXT
);

-- 同一对象同一阶段最多一条 pending/sent：防止重复发送
CREATE UNIQUE INDEX IF NOT EXISTS ux_sends_active
    ON sends(handle, stage) WHERE receipt IN ('pending','sent');

CREATE TABLE IF NOT EXISTS followups (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    handle    TEXT NOT NULL REFERENCES creators(handle),
    stage     TEXT NOT NULL,
    round     INTEGER NOT NULL DEFAULT 1,
    due_at    TEXT NOT NULL,
    done_at   TEXT,
    note      TEXT
);
"""

# 旧库升级：补齐 v2 新增的列（ALTER 不支持 IF NOT EXISTS，用 PRAGMA 判断）
MIGRATIONS = {
    "creators": {"discovered_from": "TEXT"},
    "drafts": {"template_id": "TEXT"},
    "scores": {
        "tier_level": "INTEGER NOT NULL DEFAULT 0",
        "max_total": "INTEGER NOT NULL DEFAULT 24",
        "ratio": "REAL NOT NULL DEFAULT 0",
    },
}


def connect(db_path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrate(conn: sqlite3.Connection) -> list[str]:
    applied: list[str] = []
    for table, columns in MIGRATIONS.items():
        exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if not exists:
            continue
        have = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for column, ddl in columns.items():
            if column not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
                applied.append(f"{table}.{column}")
    return applied


def init_db(db_path: Path | str) -> list[str]:
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with connect(p) as conn:
        conn.executescript(SCHEMA)
        applied = _migrate(conn)
    return applied
