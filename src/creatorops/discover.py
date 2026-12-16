"""P1：候选发现与指标导入。

- `normalize_handle`：把 @handle / 主页 URL / 大小写 统一成库内主键形态；
- `discover`：把候选批量入池，自动去重（同 handle、别名、URL 变体都算重）；
- `from_payload`：把一次采集结果（JSON）转成可入库的指标，缺证据就标 unverified。

本模块**不发起网络请求**：采集怎么做、要不要做，由使用者按平台条款自行决定，
结果以 JSON 交给这里落库。这样工具可测试、可审计，也不把爬虫绑进仓库。
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from . import metrics, rules

HOST_RE = re.compile(r"^(?:https?://)?(?:www\.)?instagram\.com/", re.IGNORECASE)


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def normalize_handle(raw: str) -> str:
    """@Foo.Bar  / https://instagram.com/foo.bar/  →  foo.bar"""

    s = (raw or "").strip()
    s = HOST_RE.sub("", s)
    s = s.strip().strip("/")
    s = s.split("?")[0].split("#")[0]
    s = s.split("/")[0]
    s = s.lstrip("@")
    return s.lower()


def discover(
    conn,
    *,
    seeds: list[str],
    candidates: list[dict],
    source: str = "manual",
) -> dict:
    """把候选入池并去重。

    candidates: [{"handle": "@x", "name": "...", "followers": 1234, "notes": "..."}]
    返回 {"added": [...], "skipped": [{"handle":..,"why":..}]}
    """

    from . import ledger

    added: list[str] = []
    skipped: list[dict] = []
    seen: dict[str, str] = {}  # 本批次内去重：normalized -> 原始 handle

    seed_handles = [normalize_handle(s) for s in seeds if normalize_handle(s)]

    for item in candidates:
        raw = item.get("handle") or item.get("url") or ""
        handle = normalize_handle(raw)
        if not handle:
            skipped.append({"handle": raw, "why": "无法解析 handle"})
            continue

        if handle in seen:
            skipped.append({"handle": handle, "why": f"批次内重复（已收 {seen[handle]}）"})
            continue
        seen[handle] = raw

        if handle in seed_handles:
            skipped.append({"handle": handle, "why": "与种子账号相同"})
            continue

        known = ledger.find_handle(conn, handle)
        if known:
            skipped.append({"handle": handle, "why": f"库内已存在（{known}）"})
            continue

        ledger.upsert_creator(
            conn,
            handle=handle,
            name=item.get("name"),
            platform=item.get("platform", "instagram"),
            language=item.get("language"),
            channel=item.get("channel", "instagram"),
            followers=item.get("followers"),
            posts=item.get("posts"),
            notes=item.get("notes"),
            status="candidate",
            discovered_from=source,
        )
        # 原始写法留作别名，下次用 @x / URL 再来也能识别
        if raw and normalize_handle(raw) != raw.strip():
            ledger.add_alias(conn, handle=handle, alias=raw.strip(), reason=f"discover:{source}")
        added.append(handle)

    return {"added": added, "skipped": skipped, "seed_count": len(seed_handles)}


def from_payload(payload: dict, scoring_rules: dict) -> dict:
    """把一次采集结果转成指标字典。

    payload 形如：
      {"handle":"x","followers":28000,"posts":1054,"likes":[...],"views":[...],
       "source":"measured","measured_at":"2026-12-10T10:00:00+08:00"}
    """

    cfg = scoring_rules["metrics"]
    handle = normalize_handle(payload.get("handle", ""))
    followers = payload.get("followers")
    source = payload.get("source", "measured")

    out = {
        "handle": handle,
        "measured_at": payload.get("measured_at") or now(),
        "metrics": [],
        "summary": None,
        "warnings": [],
    }

    if followers is not None:
        out["metrics"].append({"metric": "followers", "value": float(followers), "source": source, "window": None})
    if payload.get("posts") is not None:
        out["metrics"].append({"metric": "posts", "value": float(payload["posts"]), "source": source, "window": None})

    likes = [x for x in (payload.get("likes") or []) if x is not None]
    if likes:
        res = metrics.summarize(
            likes,
            followers=followers,
            min_posts=int(cfg.get("min_posts", 8)),
            viral_multiplier=float(cfg.get("viral_multiplier", 3)),
        )
        out["summary"] = res
        if res["ok"]:
            for key in ("avg_likes", "median_likes", "viral_rate", "er"):
                if key in res:
                    out["metrics"].append({"metric": key, "value": float(res[key]), "source": "measured", "window": res["window"]})
            if res.get("fragile"):
                out["warnings"].append("fragile：中位/均赞 < 0.5，靠爆款拉动")
            gate = rules.median_gate(res.get("median_likes"), scoring_rules)
            if gate:
                out["warnings"].append(
                    f"中位门槛：中位 {res['median_likes']:g} → 最高 {gate['tier']}（≥{gate['min_median']:g}）"
                )
            if followers and res["avg_likes"] < float(cfg.get("min_avg_likes", 0)):
                out["warnings"].append(f"参照：均赞 {res['avg_likes']:g} 低于旧均赞门槛 {cfg.get('min_avg_likes')}")
        else:
            out["warnings"].append(f"未成算：{res.get('reason')}")
            out["metrics"].append({"metric": "avg_likes", "value": 0.0, "source": "unverified", "window": None})

    views = [x for x in (payload.get("views") or []) if x is not None]
    if views:
        res_v = metrics.summarize_views(views, min_posts=int(cfg.get("min_posts", 8)))
        if res_v["ok"]:
            out["metrics"].append({"metric": "avg_views", "value": float(res_v["avg_views"]), "source": "measured", "window": res_v["count"]})
        else:
            out["warnings"].append(f"均播未成算：{res_v.get('reason')}")

    return out
