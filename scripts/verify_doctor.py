#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""只读体检：这个 creator-ops 检出值不值得拿来验证？

用法（Windows PowerShell）::

    $env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
    python scripts/verify_doctor.py

--db 传一个 SQLite 路径时，额外检查库里有没有 expected 表（不会建表/写库）。
退出码 0 = 可以驱动；1 = 有致命问题。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ["scoring.yaml", "compose.yaml", "playbook.yaml", "brand.yaml"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="creator-ops 只读体检")
    ap.add_argument("--db", help="可选：待检查的 SQLite 文件")
    args = ap.parse_args(argv)

    problems: list[str] = []

    def ok(msg: str) -> None:
        print("ok   " + msg)

    def bad(msg: str) -> None:
        problems.append(msg)
        print("FAIL " + msg)

    if sys.version_info < (3, 11):
        bad(f"Python >= 3.11 才支持；当前 {sys.version.split()[0]}")
    else:
        ok(f"Python {sys.version.split()[0]}")

    try:
        import creatorops  # noqa: F401

        ok("import creatorops（PYTHONPATH=src 或已 pip install -e .）")
    except Exception as exc:  # noqa: BLE001
        bad(f"import creatorops 失败：{exc!r}；先设 PYTHONPATH=src")

    for name in RULES:
        p = ROOT / "rules" / name
        if not p.exists():
            bad(f"缺规则文件 rules/{name}")
            continue
        try:
            import yaml

            with p.open(encoding="utf-8") as fh:
                yaml.safe_load(fh)
            ok(f"rules/{name} 存在且可解析")
        except Exception as exc:  # noqa: BLE001
            bad(f"rules/{name} 解析失败：{exc!r}")

    fixture = ROOT / "fixtures" / "sample_creators.json"
    try:
        with fixture.open(encoding="utf-8") as fh:
            data = json.load(fh)
        n = len(data.get("creators", []))
        if n < 1:
            bad("fixtures/sample_creators.json 没有 creators")
        else:
            ok(f"样例 fixture 可读（{n} 个虚构达人）")
    except Exception as exc:  # noqa: BLE001
        bad(f"样例 fixture 不可读：{exc!r}")

    if args.db:
        p = Path(args.db)
        if not p.exists():
            bad(f"--db 指向的文件不存在：{p}")
        else:
            try:
                con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
                tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
                con.close()
                need = {"creators", "drafts", "sends", "events"}
                missing = sorted(need - tables)
                if missing:
                    bad(f"库里缺表：{missing}（先 creatorops init --db {p}）")
                else:
                    ok(f"库结构完整（{p}）")
            except Exception as exc:  # noqa: BLE001
                bad(f"打不开库 {p}：{exc!r}")

    print("")
    if problems:
        print(f"体检不通过：{len(problems)} 项，先修完再驱动。")
        return 1
    print("体检通过，可以驱动。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
