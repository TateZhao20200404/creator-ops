"""知识库四处台账的审计与去重。

四处：① creatorops.db（主登记）② 星耀/达人档案表.md ③ 星耀/达人档案/*.md
④ 邮件整理/_重点监视.json

只读扫描与比对，不改文件。统一的做法：以 db 为主，把另外三处只出现在
别处的 handle 报出来，再由调用方决定是否导入（`--import-missing`）。
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from .discover import normalize_handle

HANDLE_RE = re.compile(r"(?<![A-Za-z0-9_.])@([A-Za-z0-9_][A-Za-z0-9_.]*)")
WATCH_KEYS = ("ig_threads", "ig_requests", "mail_threads")
INDEX_STEMS = {"达人档案索引", "README", "readme", "index"}


def _fuzzy(handle: str) -> str:
    """宽松比对键：去掉空格、点、连字符，专抓「写法不同其实是同一人」。"""

    return re.sub(r"[\s.\-]", "", handle or "").lower()


def handles_from_table(text: str) -> set[str]:
    """从档案表 Markdown 里取 @handle（邮箱里的 @ 不算）。"""

    return {normalize_handle(m) for m in HANDLE_RE.findall(text or "") if m}


def scan(vault_dir: Path | str, db_path: Path | str) -> dict:
    """扫四处台账，返回差异报告（纯只读）。"""

    vault = Path(vault_dir)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    db = {normalize_handle(r["handle"]) for r in conn.execute("SELECT handle FROM creators")}
    aliases = {normalize_handle(r["alias"]) for r in conn.execute("SELECT alias FROM aliases")}
    known = db | aliases

    watch: dict[str, list[dict]] = {}
    empty: list[dict] = []
    wpath = vault / "邮件整理" / "_重点监视.json"
    if wpath.exists():
        data = json.loads(wpath.read_text(encoding="utf-8"))
        for key in WATCH_KEYS:
            for item in data.get(key) or []:
                h = normalize_handle(item.get("handle") or "")
                if h:
                    watch.setdefault(h, []).append({"bucket": key, "name": item.get("name"), "status": item.get("status")})
                else:
                    empty.append({"bucket": key, "name": item.get("name"), "status": item.get("status")})

    files: set[str] = set()
    fdir = vault / "星耀" / "达人档案"
    if fdir.exists():
        for p in fdir.glob("*.md"):
            if p.stem in INDEX_STEMS:
                continue
            files.add(normalize_handle(p.stem))

    table: set[str] = set()
    tpath = vault / "星耀" / "达人档案表.md"
    if tpath.exists():
        table = handles_from_table(tpath.read_text(encoding="utf-8"))

    db_fuzzy = {_fuzzy(h): h for h in known}

    def unmatched(hs: set[str]) -> list[str]:
        return sorted(h for h in hs if h not in known and _fuzzy(h) not in db_fuzzy)

    near = []
    for label, hs in (("一人一档", files), ("重点监视", watch.keys()), ("档案表", table)):
        for h in sorted(hs):
            if h in known:
                continue
            key = _fuzzy(h)
            if key in db_fuzzy:
                near.append({"source": label, "variant": h, "db_handle": db_fuzzy[key]})

    return {
        "counts": {"db": len(db), "watchlist": len(watch), "files": len(files), "table": len(table)},
        "db": sorted(db),
        "watchlist": sorted(watch),
        "files": sorted(files),
        "table": sorted(table),
        "watch_only": unmatched(set(watch)),
        "files_only": unmatched(files),
        "table_only": unmatched(table),
        "db_missing_watch": sorted(db - set(watch)),
        "db_missing_files": sorted(db - files),
        "db_missing_table": sorted(db - table),
        "near_duplicates": near,
        "watch_empty": empty,
        "watch_dups": {k: v for k, v in watch.items() if len(v) > 1},
    }


def import_missing(conn, report: dict, source: str = "vault-audit") -> dict:
    """把只在另外三处出现的 handle 补进 db（状态 candidate，不覆盖已有记录）。"""

    from . import ledger

    added: list[str] = []
    skipped: list[str] = []
    for label, key in (("档案表", "table_only"), ("一人一档", "files_only"), ("重点监视", "watch_only")):
        for h in report.get(key) or []:
            if not h:
                skipped.append(h)
                continue
            if ledger.find_handle(conn, h):
                skipped.append(h)
                continue
            ledger.upsert_creator(conn, handle=h, status="candidate", discovered_from=f"{source}:{label}")
            added.append(h)
    return {"added": added, "skipped": skipped}


def format_report(report: dict) -> str:
    c = report["counts"]
    lines = [
        f"四处台账：db {c['db']} ｜ 档案表 {c['table']} ｜ 一人一档 {c['files']} ｜ 重点监视 {c['watchlist']}",
        f"只在档案表：{len(report['table_only'])} 条" + (f" —— {', '.join('@' + h for h in report['table_only'][:12])}" if report["table_only"] else ""),
        f"只在一人一档：{len(report['files_only'])} 条" + (f" —— {', '.join(report['files_only'])}" if report["files_only"] else ""),
        f"只在重点监视：{len(report['watch_only'])} 条" + (f" —— {', '.join('@' + h for h in report['watch_only'])}" if report["watch_only"] else ""),
        f"db 不在重点监视：{len(report['db_missing_watch'])} 条" + (f" —— {', '.join('@' + h for h in report['db_missing_watch'])}" if report["db_missing_watch"] else ""),
        f"db 不在一人一档：{len(report['db_missing_files'])} 条" + (f" —— {', '.join(report['db_missing_files'])}" if report["db_missing_files"] else ""),
        f"db 不在档案表：{len(report['db_missing_table'])} 条" + (f" —— {', '.join('@' + h for h in report['db_missing_table'])}" if report["db_missing_table"] else ""),
    ]
    if report["near_duplicates"]:
        lines.append("疑似同一人（写法不同）：")
        for item in report["near_duplicates"]:
            lines.append(f"  - {item['source']} {item['variant']} ≈ db {item['db_handle']}")
    if report["watch_empty"]:
        lines.append(f"重点监视里无 handle 的条目：{len(report['watch_empty'])} 条 —— " + "；".join(x.get("name") or "?" for x in report["watch_empty"][:10]))
    if report["watch_dups"]:
        lines.append("重点监视重复 handle：" + "；".join(f"{k}×{len(v)}" for k, v in report["watch_dups"].items()))
    return "\n".join(lines)
