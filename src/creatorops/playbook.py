"""话术路由：按 阶段 × 渠道 × 语言（可再按档位）选模板。

为什么要它：
- 模板名不再靠拼字符串，改规则只改 rules/playbook.yaml；
- 命中多条时取 tiers 最窄的一条，避免「宽规则吃掉精确规则」；
- vars 里列出的变量缺失时，compose 可以先提示再渲染，而不是渲染到一半报错。

只做选择，不发网络请求，也不碰数据库。
"""

from __future__ import annotations

from pathlib import Path

import yaml


class RouteError(ValueError):
    """没有可用路由，或参数不足以决定路由。"""


def load_playbook(path: Path | str) -> dict:
    p = Path(path)
    if not p.exists():
        return {"version": 0, "routes": [], "repeat_guard": False}
    with open(p, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {"routes": []}


def _tiers(route: dict) -> list[str]:
    return [str(t) for t in (route.get("tiers") or [])]


def route(
    playbook: dict,
    *,
    stage: str,
    channel: str = "dm",
    lang: str = "fr",
    tier: str | None = None,
) -> dict:
    """返回命中路由（含 template / vars / id）。

    优先级：tiers 命中当前档 > tiers 为空的通用路由；同分取文件中靠前的。
    """

    routes = playbook.get("routes") or []
    if not routes:
        raise RouteError("playbook 里没有任何路由（检查 rules/playbook.yaml）")

    matched = [
        r
        for r in routes
        if str(r.get("stage")) == stage
        and str(r.get("channel", "dm")) == channel
        and str(r.get("lang", "fr")) == lang
    ]
    if not matched:
        known = sorted({f"{r.get('stage')}/{r.get('channel', 'dm')}/{r.get('lang', 'fr')}" for r in routes})
        raise RouteError(f"没有匹配的路由：{stage}/{channel}/{lang}（已有：{', '.join(known)}）")

    if tier:
        narrowed = [r for r in matched if _tiers(r) and tier in _tiers(r)]
        if narrowed:
            return narrowed[0]

    generic = [r for r in matched if not _tiers(r)]
    if generic:
        return generic[0]
    return matched[0]


def missing_vars(route_def: dict, context: dict) -> list[str]:
    """列出模板需要但 context 里没有（或为空）的变量。"""

    return [k for k in (route_def.get("vars") or []) if not str(context.get(k) or "").strip()]
