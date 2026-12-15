"""台账读写与导出（Markdown / JSON，供回填现有知识库）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .db import connect

def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def upsert_creator(conn, *, handle: str, **fields) -> None:
    with conn:
        conn.execute(
            """INSERT INTO creators (handle, platform, name, language, channel, followers, posts,
                                     status, notes, created_at, discovered_from)
               VALUES (:handle, :platform, :name, :language, :channel, :followers, :posts,
                       :status, :notes, :created_at, :discovered_from)
               ON CONFLICT(handle) DO UPDATE SET
                 platform=excluded.platform, name=excluded.name, language=excluded.language,
                 channel=excluded.channel, followers=excluded.followers, posts=excluded.posts,
                 status=excluded.status, notes=excluded.notes""",
            {
                "handle": handle,
                "platform": fields.get("platform", "instagram"),
                "name": fields.get("name"),
                "language": fields.get("language"),
                "channel": fields.get("channel"),
                "followers": fields.get("followers"),
                "posts": fields.get("posts"),
                "status": fields.get("status", "candidate"),
                "notes": fields.get("notes"),
                "created_at": now(),
                "discovered_from": fields.get("discovered_from"),
            },
        )


def find_handle(conn, handle: str) -> str | None:
    """按主键或别名查库内已存在的 handle，用于去重。"""

    row = conn.execute("SELECT handle FROM creators WHERE handle=?", (handle,)).fetchone()
    if row:
        return row["handle"]
    row = conn.execute("SELECT handle FROM aliases WHERE alias=?", (handle,)).fetchone()
    return row["handle"] if row else None


def add_alias(conn, *, handle: str, alias: str, reason: str | None = None) -> None:
    """记录同一账号的另一种写法（@x、主页 URL），下次再来时识别为同一人。"""

    if not alias or alias == handle:
        return
    with conn:
        conn.execute(
            """INSERT INTO aliases (alias, handle, reason, created_at) VALUES (?,?,?,?)
               ON CONFLICT(alias) DO NOTHING""",
            (alias, handle, reason, now()),
        )


def add_metric(conn, *, handle: str, metric: str, value: float, source: str, window: int | None = None) -> None:
    with conn:
        conn.execute(
            "INSERT INTO metrics (handle, metric, value, source, window, measured_at) VALUES (?,?,?,?,?,?)",
            (handle, metric, value, source, window, now()),
        )


def latest_metrics(conn, handle: str) -> dict:
    rows = conn.execute(
        """SELECT metric, value, source, measured_at FROM metrics
           WHERE handle=? ORDER BY measured_at ASC, id ASC""",
        (handle,),
    ).fetchall()
    out: dict[str, dict] = {}
    for r in rows:
        out[r["metric"]] = {"value": r["value"], "source": r["source"], "at": r["measured_at"]}
    return out


def save_score(conn, handle: str, result: dict) -> None:
    with conn:
        conn.execute(
            """INSERT INTO scores (handle, relevance, authenticity, audience, price_band, health,
                                   tier_level, total, max_total, ratio, tier, veto, escalate, missing, scored_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                handle,
                result["dims"]["relevance"],
                result["dims"]["authenticity"],
                result["dims"]["audience"],
                result["dims"]["price_band"],
                result["dims"]["health"],
                result["dims"].get("tier_level", 0),
                result["total"],
                result["max_total"],
                result["ratio"],
                result["tier"],
                json.dumps(result["veto"], ensure_ascii=False),
                json.dumps(result["escalate"], ensure_ascii=False),
                json.dumps(result["missing"], ensure_ascii=False),
                now(),
            ),
        )


def latest_score(conn, handle: str) -> dict | None:
    r = conn.execute(
        "SELECT * FROM scores WHERE handle=? ORDER BY scored_at DESC, id DESC LIMIT 1", (handle,)
    ).fetchone()
    return dict(r) if r else None


def save_draft(
    conn, *, handle: str, stage: str, lang: str, body: str, violations: list[str],
    template_id: str | None = None,
) -> int:
    with conn:
        cur = conn.execute(
            """INSERT INTO drafts (handle, stage, lang, body, valid, violations, template_id, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                handle, stage, lang, body, 0 if violations else 1,
                json.dumps(violations, ensure_ascii=False), template_id, now(),
            ),
        )
    return int(cur.lastrowid)


def record_event(
    conn, *, handle: str, summary: str, channel: str | None = None, direction: str = "out",
    stage: str | None = None, template_id: str | None = None, at: str | None = None,
) -> int:
    """记一条沟通事件（与档案时间线同源）。"""

    with conn:
        cur = conn.execute(
            """INSERT INTO events (handle, channel, direction, stage, template_id, summary, at)
               VALUES (?,?,?,?,?,?,?)""",
            (handle, channel, direction, stage, template_id, summary, at or now()),
        )
    return int(cur.lastrowid)


def recent_events(conn, handle: str, n: int = 3) -> list[dict]:
    rows = conn.execute(
        "SELECT at, channel, direction, stage, template_id, summary FROM events WHERE handle=? ORDER BY at DESC, id DESC LIMIT ?",
        (handle, n),
    ).fetchall()
    return [dict(r) for r in reversed(rows)]


def used_templates(conn, handle: str) -> list[str]:
    """这个人用过的模板/路由：草稿与事件都算（起草过就算用过）。"""

    rows = conn.execute(
        """SELECT DISTINCT template_id FROM drafts
           WHERE handle=? AND template_id IS NOT NULL AND template_id<>''
           UNION
           SELECT DISTINCT template_id FROM events
           WHERE handle=? AND template_id IS NOT NULL AND template_id<>''""",
        (handle, handle),
    ).fetchall()
    return [r["template_id"] for r in rows]


def record_send(conn, *, handle: str, stage: str, channel: str, draft_id: int | None) -> int:
    """同一 handle+stage 已存在 pending/sent 时抛错（防重复发送）。"""
    dup = conn.execute(
        "SELECT id, receipt FROM sends WHERE handle=? AND stage=? AND receipt IN ('pending','sent')",
        (handle, stage),
    ).fetchone()
    if dup:
        raise ValueError(f"{handle} 的 {stage} 已有记录（id={dup['id']}, receipt={dup['receipt']}），拒绝重复发送")
    with conn:
        cur = conn.execute(
            "INSERT INTO sends (handle, stage, channel, draft_id, receipt, sent_at) VALUES (?,?,?,?,'pending',?)",
            (handle, stage, channel, draft_id, now()),
        )
    return int(cur.lastrowid)


def verify_send(conn, send_id: int, *, ok: bool, evidence: str | None = None) -> bool:
    """本次有更新返回 True；同一结论返回 False。已有相反结论时拒绝改写。"""
    receipt = "sent" if ok else "failed"
    with conn:
        cur = conn.execute(
            "UPDATE sends SET receipt=?, evidence=? WHERE id=? AND receipt='pending'",
            (receipt, evidence, send_id),
        )
        if cur.rowcount == 1:
            return True
        row = conn.execute("SELECT receipt FROM sends WHERE id=?", (send_id,)).fetchone()
        if row is None:
            raise LookupError(f"未找到 {send_id} 号记录")
        if row["receipt"] == receipt:
            return False
        raise ValueError(f"send_id={send_id} 结论冲突，未改写原记录")


def schedule_followup(conn, *, handle: str, stage: str, due_at: str, round_no: int = 1, note: str | None = None) -> None:
    with conn:
        conn.execute(
            "INSERT INTO followups (handle, stage, round, due_at, note) VALUES (?,?,?,?,?)",
            (handle, stage, round_no, due_at, note),
        )


def due_followups(conn, *, within_days: int = 0) -> list[dict]:
    limit = (datetime.now(timezone.utc) + timedelta(days=within_days)).isoformat(timespec="seconds")
    rows = conn.execute(
        """SELECT handle, stage, round, due_at, note FROM followups
           WHERE done_at IS NULL AND due_at <= ? ORDER BY due_at ASC""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def export_markdown(conn) -> str:
    rows = conn.execute(
        """SELECT c.handle, c.followers, c.posts, s.total, s.max_total, s.tier, s.scored_at,
                  s.missing, s.veto
           FROM creators c LEFT JOIN scores s ON s.id = (
               SELECT id FROM scores WHERE handle=c.handle ORDER BY scored_at DESC, id DESC LIMIT 1)
           ORDER BY (s.total IS NULL), s.total DESC, c.handle"""
    ).fetchall()

    lines = [
        "| 达人 | 粉丝 | 帖子 | 总分/满分 | 定档 | 缺失 | 否决 | 评定时间 |",
        "|:--|--:|--:|:--|:--|:--|:--|:--|",
    ]
    for r in rows:
        missing = json.loads(r["missing"]) if r["missing"] else []
        veto = json.loads(r["veto"]) if r["veto"] else []
        lines.append(
            "| @{h} | {f} | {p} | {t} | {tier} | {m} | {v} | {at} |".format(
                h=r["handle"],
                f=r["followers"] if r["followers"] is not None else "待补",
                p=r["posts"] if r["posts"] is not None else "待补",
                t=(f"{r['total']}/{r['max_total']}" if r["total"] is not None else "-"),
                tier=r["tier"] or "未评",
                m=",".join(missing) if missing else "-",
                v=",".join(veto) if veto else "-",
                at=(r["scored_at"] or "")[:10] or "-",
            )
        )
    return "\n".join(lines) + "\n"


def export_watchlist(conn) -> str:
    """导出 _重点监视.json 兼容片段（结构可并入现有文件）。"""

    ig, mail = [], []
    for r in conn.execute(
        """SELECT c.handle, c.channel, c.status, s.tier,
                  (SELECT due_at FROM followups f WHERE f.handle=c.handle AND f.done_at IS NULL
                    ORDER BY due_at ASC LIMIT 1) AS next_due
           FROM creators c LEFT JOIN scores s ON s.id = (
              SELECT id FROM scores WHERE handle=c.handle ORDER BY scored_at DESC, id DESC LIMIT 1)
           ORDER BY c.handle"""
    ).fetchall():
        item = {
            "handle": r["handle"],
            "status": r["status"],
            "tier": r["tier"],
            "next_due": r["next_due"],
        }
        if (r["channel"] or "instagram") == "email":
            item["channel"] = "email"
            mail.append(item)
        else:
            item["channel"] = "instagram"
            ig.append(item)

    return json.dumps(
        {"updated": now()[:10], "ig_threads": ig, "mail_threads": mail},
        ensure_ascii=False,
        indent=2,
    )
