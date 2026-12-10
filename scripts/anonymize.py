"""把本地台账导成一份可公开的脱敏样本。

用途：仓库里只有代码和虚构数据（见 DATA-POLICY.md）。想把真实跑分结果带进仓库展示，
就用这个脚本导出——它只保留「结构」，丢掉一切能指回具体达人的东西。

用法：
    python scripts/anonymize.py --db path/to/creatorops.db --out fixtures/anonymized_scored.json

脱敏规则（改规则请同步改 DATA-POLICY.md）：
  handle      → cr_01, cr_02 …（按定档得分率降序、同分按 handle 升序）
  name/notes  → 整列丢弃（含品牌、报价、邮箱等）
  粉丝/帖子   → 换成区间
  均赞/中位    → 取整到 500（保留量级，去掉指纹）
  ER / 爆款率  → 保留 1 位小数
  沟通事件/草稿/发送记录 → 整表丢弃（正文与时间线最容易定位到人）
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

FANS_BANDS = [(0, 50_000, "<50k"), (50_000, 100_000, "50k–100k"),
              (100_000, 200_000, "100k–200k"), (200_000, 500_000, "200k–500k"),
              (500_000, 10**9, ">500k")]
POST_BANDS = [(0, 500, "<500"), (500, 1500, "500–1500"),
              (1500, 3000, "1500–3000"), (3000, 10**9, ">3000")]
STATUS_MAP = {"signed": "signed", "contract_pending": "in_pipeline",
              "first_touch_sent": "contacted", "candidate": "pool"}


def band(value, table):
    if value is None:
        return "unknown"
    for lo, hi, label in table:
        if lo <= value < hi:
            return label
    return "unknown"


def round_to(value, step):
    if value is None:
        return None
    return int(round(float(value) / step) * step)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    rows = conn.execute(
        """
        SELECT c.handle, c.platform, c.language, c.followers, c.posts, c.status,
               s.total, s.max_total, s.ratio, s.tier,
               s.relevance, s.authenticity, s.audience, s.price_band, s.health, s.tier_level
        FROM creators c
        LEFT JOIN (
            SELECT * FROM scores s1
            WHERE s1.id = (SELECT MAX(id) FROM scores s2 WHERE s2.handle = s1.handle)
        ) s ON s.handle = c.handle
        ORDER BY COALESCE(s.ratio, -1) DESC, c.handle ASC
        """
    ).fetchall()

    metrics: dict[str, dict] = {}
    for m in conn.execute(
        """
        SELECT handle, metric, value FROM metrics m1
        WHERE m1.id = (SELECT MAX(id) FROM metrics m2 WHERE m2.handle = m1.handle AND m2.metric = m1.metric)
        """
    ):
        metrics.setdefault(m["handle"], {})[m["metric"]] = m["value"]

    creators = []
    for i, r in enumerate(rows, start=1):
        m = metrics.get(r["handle"], {})
        creators.append({
            "id": f"cr_{i:02d}",
            "platform": r["platform"],
            "language": r["language"],
            "followers_band": band(r["followers"], FANS_BANDS),
            "posts_band": band(r["posts"], POST_BANDS),
            "status": STATUS_MAP.get(r["status"], "unknown"),
            "metrics": {
                "avg_likes": round_to(m.get("avg_likes"), 500),
                "median_likes": round_to(m.get("median_likes"), 500),
                "viral_rate_pct": None if m.get("viral_rate") is None else round(m["viral_rate"], 1),
                "er_pct": None if m.get("er") is None else round(m["er"], 1),
            },
            "score": None if r["total"] is None else {
                "dims": {
                    "relevance": r["relevance"], "authenticity": r["authenticity"],
                    "audience": r["audience"], "price_band": r["price_band"],
                    "health": r["health"], "tier_level": r["tier_level"],
                },
                "total": r["total"], "max_total": r["max_total"],
                "ratio": round(r["ratio"], 3), "tier": r["tier"],
            },
        })

    payload = {
        "_note": "脱敏样本：handle 已替换为 cr_NN，粉丝/帖子换区间，均赞取整到 500；正文、笔记、事件、草稿一律不导出。由 scripts/anonymize.py 生成。",
        "generated_from": "creatorops 本地台账",
        "count": len(creators),
        "creators": creators,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已导出 {len(creators)} 条 → {args.out}")


if __name__ == "__main__":
    main()
