"""SQLite 台账：建库与连接。"""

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
    total            INTEGER NOT NULL,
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
    created_at  TEXT NOT NULL
);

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


def connect(db_path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | str) -> None:
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with connect(p) as conn:
        conn.executescript(SCHEMA)
