"""指标计算：均赞、中位、爆款率、互动率。

口径（对齐《达人核实优先级标准》第 7 节）：
- 窗口默认近 12 帖（含置顶），IG 用「点赞四项」；
- 每个数字都必须带 source：measured / self_reported / unverified；
- 样本不足 min_posts 时不做判断，直接标 unverified。
"""

from __future__ import annotations

from statistics import mean, median
from typing import Iterable, Sequence


def _clean(likes: Iterable[float | int | None]) -> list[float]:
    return [float(x) for x in likes if x is not None]


def summarize(
    likes: Sequence[float | int | None],
    *,
    followers: int | None = None,
    window: int | None = None,
    min_posts: int = 8,
    viral_multiplier: float = 3.0,
) -> dict:
    """把一串点赞数压成可入库的指标。样本不足时返回 unverified 标记。"""

    values = _clean(likes)
    n = len(values)
    if n < max(1, min_posts):
        return {
            "ok": False,
            "source": "unverified",
            "reason": f"样本不足：{n} < {min_posts}",
            "count": n,
        }

    med = median(values)
    avg = mean(values)
    viral = [v for v in values if med > 0 and v >= viral_multiplier * med]

    out = {
        "ok": True,
        "source": "measured",
        "count": n,
        "window": window if window is not None else n,
        "avg_likes": round(avg, 1),
        "median_likes": round(med, 1),
        "min_likes": int(min(values)),
        "max_likes": int(max(values)),
        "viral_rate": round(len(viral) / n, 3),
        "fragile": bool(avg > 0 and (med / avg) < 0.5),
    }
    if followers:
        out["er"] = round(avg / followers * 100, 2)
    return out


def summarize_views(
    views: Sequence[float | int | None],
    *,
    skip_pinned: bool = True,
    min_posts: int = 8,
) -> dict:
    """均播口径（TikTok 必做；IG/YouTube 能取到也做）。"""

    values = _clean(views)
    # 置顶帖按文档要求跳过（调用方按帖子时间倒序传入，置顶在最前）
    if skip_pinned and len(values) > 1:
        values = values[1:]
    n = len(values)
    if n < max(1, min_posts):
        return {"ok": False, "source": "unverified", "reason": f"样本不足：{n} < {min_posts}", "count": n}
    return {
        "ok": True,
        "source": "measured",
        "count": n,
        "avg_views": round(mean(values), 1),
        "median_views": round(median(values), 1),
    }
