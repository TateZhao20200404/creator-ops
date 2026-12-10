"""creatorops — 达人筛选与触达 CLI（本地优先）。

命令一览：
  init        建库
  discover    批量入池（种子 + 候选，自动去重）
  add         登记达人
  enrich      采集结果 JSON → 指标入库
  measure     写入实测指标（点赞序列 → 均赞/中位/爆款率）
  score       六维打分并定档
  list        列台账
  compose     生成草稿并校验
  send        记录发送（默认 manual，不自动发）
  verify      回执判定（硬规则第 10 条）
  followup    到期未跟进清单
  export      导出 Markdown 表 / 监视清单 JSON
"""

from __future__ import annotations

import json
from pathlib import Path

import typer

from . import compose as compose_mod
from . import ledger, metrics, rules as rules_mod
from .db import connect, init_db

app = typer.Typer(add_completion=False, help="达人筛选与触达管道（本地优先）")

DEFAULT_DB = Path("creatorops.db")
DEFAULT_RULES = Path("rules")
DEFAULT_TEMPLATES = Path("templates")


def _ctx(db: Path, rules_dir: Path):
    if not db.exists():
        typer.secho(f"库不存在：{db}（先跑 `creatorops init`）", fg="red")
        raise typer.Exit(2)
    return connect(db), rules_mod.load_rules(rules_dir)


@app.command()
def init(
    db: Path = typer.Option(DEFAULT_DB, help="SQLite 文件路径"),
    rules_dir: Path = typer.Option(DEFAULT_RULES, help="规则目录"),
) -> None:
    """建库（幂等）。"""
    init_db(db)
    typer.secho(f"已就绪：{db}", fg="green")
    if not (rules_dir / "scoring.yaml").exists():
        typer.secho(f"提示：{rules_dir}/scoring.yaml 不存在，score 会失败", fg="yellow")


@app.command()
def add(
    handle: str = typer.Option(..., help="达人 handle（不含 @）"),
    name: str = typer.Option(None, help="显示名"),
    language: str = typer.Option(None, help="主语言 fr/en/…"),
    channel: str = typer.Option("instagram", help="首联渠道 instagram/email"),
    followers: int = typer.Option(None, help="粉丝数（实测）"),
    posts: int = typer.Option(None, help="帖子数（实测）"),
    notes: str = typer.Option(None, help="备注"),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """登记一个达人（幂等更新）。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    ledger.upsert_creator(
        conn,
        handle=handle,
        name=name,
        language=language,
        channel=channel,
        followers=followers,
        posts=posts,
        notes=notes,
        status="candidate",
    )
    typer.secho(f"已登记 @{handle}", fg="green")


@app.command()
def measure(
    handle: str = typer.Option(...),
    likes: str = typer.Option(..., help="近 N 帖点赞，逗号分隔，按时间倒序"),
    followers: int = typer.Option(None, help="用于算互动率"),
    window: int = typer.Option(None, help="窗口帖数，默认取样本数"),
    min_posts: int = typer.Option(8),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """写入点赞序列并算指标。"""
    conn, r = _ctx(db, DEFAULT_RULES)
    values = [float(x) for x in likes.replace(" ", "").split(",") if x]
    mcfg = r["scoring"]["metrics"]
    res = metrics.summarize(
        values,
        followers=followers,
        window=window,
        min_posts=min_posts,
        viral_multiplier=float(mcfg.get("viral_multiplier", 3)),
    )
    if not res["ok"]:
        typer.secho(f"未成算：{res['reason']}（标 unverified，不判断）", fg="yellow")
        ledger.add_metric(conn, handle=handle, metric="avg_likes", value=0, source="unverified", window=window)
        raise typer.Exit(0)

    for key in ("avg_likes", "median_likes", "viral_rate", "er"):
        if key in res:
            ledger.add_metric(conn, handle=handle, metric=key, value=float(res[key]), source="measured", window=res["window"])
    typer.secho(json.dumps(res, ensure_ascii=False), fg="green")
    if res["avg_likes"] < float(mcfg.get("min_avg_likes", 0)):
        typer.secho(f"提示：均赞 {res['avg_likes']} 低于门槛 {mcfg.get('min_avg_likes')}", fg="yellow")
    if res.get("fragile"):
        typer.secho("提示：中位/均赞 < 0.5，判为 fragile（靠爆款拉动），不建议按付费签", fg="yellow")


@app.command()
def score(
    handle: str = typer.Option(...),
    relevance: int = typer.Option(None),
    authenticity: int = typer.Option(None),
    audience: int = typer.Option(None),
    price_band: int = typer.Option(None, help="--price-band"),
    health: int = typer.Option(None),
    tier_level: int = typer.Option(None, help="第 6 维：达人层级匹配度 0–4"),
    veto: list[str] = typer.Option(None, help="一票否决 id，可多次传"),
    escalate: list[str] = typer.Option(None, help="一票升级 id，可多次传"),
    db: Path = typer.Option(DEFAULT_DB),
    rules_dir: Path = typer.Option(DEFAULT_RULES),
) -> None:
    """六维打分 → 定档（证据缺失按 0 分并记 missing）。"""
    conn, r = _ctx(db, rules_dir)
    dims = {
        "relevance": relevance,
        "authenticity": authenticity,
        "audience": audience,
        "price_band": price_band,
        "health": health,
        "tier_level": tier_level,
    }
    try:
        res = rules_mod.score(dims, r, veto=veto or (), escalate=escalate or ())
    except ValueError as exc:
        typer.secho(str(exc), fg="red")
        raise typer.Exit(2)
    ledger.save_score(conn, handle, res)
    typer.secho(f"@{handle} 总分 {res['total']}/{res['max_total']}（{res['ratio']:.0%}）→ {res['tier']}", fg="green")
    for reason in res["reasons"]:
        typer.secho(f"  · {reason}", fg="yellow")

    # 只提示不拦截：指标层面的风险单独说，不改变定档
    m = ledger.latest_metrics(conn, handle)
    min_avg = float(r["scoring"]["metrics"].get("min_avg_likes", 0))
    avg = (m.get("avg_likes") or {}).get("value")
    med = (m.get("median_likes") or {}).get("value")
    if avg is not None and avg < min_avg:
        typer.secho(f"  ! 均赞 {avg} 低于门槛 {min_avg}", fg="yellow")
    if avg and med and (med / avg) < float(r["scoring"]["metrics"].get("fragile_ratio", 0.5)):
        typer.secho(f"  ! fragile：中位 {med} / 均赞 {avg} < 0.5（靠爆款拉动，慎按付费签）", fg="yellow")


@app.command("list")
def list_cmd(db: Path = typer.Option(DEFAULT_DB)) -> None:
    """打印台账（Markdown 表）。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    typer.echo(ledger.export_markdown(conn))


@app.command()
def compose(
    handle: str = typer.Option(...),
    stage: str = typer.Option("first_touch", help="first_touch / pricing_bridge"),
    lang: str = typer.Option("fr"),
    template: Path = typer.Option(DEFAULT_TEMPLATES),
    out: Path = typer.Option(None, help="写入文件；不传则打印"),
    var: list[str] = typer.Option(None, help="模板变量 key=value，可多次传"),
    channel: str = typer.Option("dm", help="dm / email"),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """按模板生成草稿，跑硬约束校验并入库。"""
    conn, r = _ctx(db, DEFAULT_RULES)
    brand = rules_mod.load_brand(DEFAULT_RULES)
    context = {k: v for k, v in (kv.split("=", 1) for kv in (var or []))}
    context.setdefault("signature", (brand.get("signatures") or {}).get(lang, ""))
    context.setdefault("sender_name", brand.get("sender_name", ""))
    context.setdefault("product", brand.get("product", ""))
    context.setdefault("display", brand.get("display", ""))
    context.setdefault("brand", brand.get("name", ""))
    context.setdefault("product_line", brand.get("product_line", ""))

    tpl = f"{stage}.{lang}.j2"
    try:
        body = compose_mod.render(template, tpl, context)
    except Exception as exc:  # 模板缺变量等
        typer.secho(f"渲染失败：{exc}", fg="red")
        raise typer.Exit(2)

    violations = compose_mod.validate(body, r["compose"], brand, channel=channel, lang=lang)
    draft_id = ledger.save_draft(conn, handle=handle, stage=stage, lang=lang, body=body, violations=violations)

    if out:
        out.write_text(body, encoding="utf-8")
        typer.secho(f"已写入 {out}（draft_id={draft_id}）", fg="green")
    else:
        typer.echo(body)

    if violations:
        typer.secho("校验未通过：", fg="red")
        for v in violations:
            typer.secho(f"  · {v}", fg="red")
        raise typer.Exit(1)
    typer.secho(f"校验通过（{len(body)} 字符）", fg="green")


@app.command()
def send(
    handle: str = typer.Option(...),
    stage: str = typer.Option("first_touch"),
    channel: str = typer.Option("dm", help="dm / email"),
    draft_id: int = typer.Option(None),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """记录一次发送（本工具不代发；status=pending，等 verify）。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    try:
        sid = ledger.record_send(conn, handle=handle, stage=stage, channel=channel, draft_id=draft_id)
    except ValueError as exc:
        typer.secho(str(exc), fg="red")
        raise typer.Exit(2)
    typer.secho(f"已登记 send_id={sid}（pending，未判定成功）", fg="yellow")
    typer.secho("下一步：发送完成后用 `creatorops verify --send-id` 按硬规则判定", fg="yellow")


@app.command()
def verify(
    send_id: int = typer.Option(..., help="send 返回的 id"),
    ok: bool = typer.Option(..., help="是否达到成功判据"),
    evidence: str = typer.Option(None, help="证据描述，如 线程 7→8 且正文完整"),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """回执判定：不成立就标 failed 并停手（不许再点一次发送）。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    ledger.verify_send(conn, send_id, ok=ok, evidence=evidence)
    typer.secho(f"send_id={send_id} → {'sent' if ok else 'failed'}", fg="green" if ok else "red")


@app.command()
def followup(
    within: int = typer.Option(0, help="提前多少天提醒"),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """列出到期未跟进。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    rows = ledger.due_followups(conn, within_days=within)
    if not rows:
        typer.echo("没有到期未跟进。")
        return
    for row in rows:
        typer.echo(f"{row['due_at'][:10]}  @{row['handle']}  第{row['round']}轮  {row['stage']}  {row['note'] or ''}")


@app.command()
def export(
    md: bool = typer.Option(False, help="导出档案表 Markdown"),
    watchlist: bool = typer.Option(False, help="导出监视清单 JSON"),
    out: Path = typer.Option(None),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """导出可回填知识库的片段。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    if not md and not watchlist:
        typer.secho("至少指定 --md 或 --watchlist", fg="red")
        raise typer.Exit(2)
    if md:
        text = ledger.export_markdown(conn)
    else:
        text = ledger.export_watchlist(conn)
    if out:
        out.write_text(text, encoding="utf-8")
        typer.secho(f"已写入 {out}", fg="green")
    else:
        typer.echo(text)


@app.command()
def discover(
    seeds: str = typer.Option("", help="种子账号，逗号分隔（如自己或竞品号）"),
    candidates: Path = typer.Option(..., help="候选 JSON 文件：[{handle,name,followers,notes}]"),
    source: str = typer.Option("manual", help="来源标记：hashtag/reels/network/manual"),
    db: Path = typer.Option(DEFAULT_DB),
    rules_dir: Path = typer.Option(DEFAULT_RULES),
) -> None:
    """批量入池并去重（同 handle / 别名 / URL 变体都算重）。"""
    from . import discover as discover_mod

    conn, _ = _ctx(db, rules_dir)
    items = json.loads(Path(candidates).read_text(encoding="utf-8"))
    if isinstance(items, dict):
        items = items.get("candidates", [])
    res = discover_mod.discover(
        conn,
        seeds=[s for s in seeds.split(",") if s.strip()],
        candidates=items,
        source=source,
    )
    typer.secho(f"新增 {len(res['added'])} 条：{', '.join('@' + h for h in res['added']) or '-'}", fg="green")
    for item in res["skipped"]:
        typer.secho(f"  跳过 {item['handle']}：{item['why']}", fg="yellow")


@app.command()
def enrich(
    handle: str = typer.Option(..., help="达人 handle"),
    payload: Path = typer.Option(..., help="采集结果 JSON（followers/posts/likes/views）"),
    db: Path = typer.Option(DEFAULT_DB),
    rules_dir: Path = typer.Option(DEFAULT_RULES),
) -> None:
    """把一次采集结果转成指标入库（不含网络请求）。"""
    from . import discover as discover_mod

    conn, r = _ctx(db, rules_dir)
    data = json.loads(Path(payload).read_text(encoding="utf-8"))
    data.setdefault("handle", handle)
    res = discover_mod.from_payload(data, r["scoring"])

    if data.get("followers") is not None or data.get("posts") is not None:
        ledger.upsert_creator(
            conn,
            handle=res["handle"],
            followers=data.get("followers"),
            posts=data.get("posts"),
        )
    for m in res["metrics"]:
        ledger.add_metric(conn, handle=res["handle"], metric=m["metric"], value=m["value"], source=m["source"], window=m["window"])

    typer.secho(f"@{res['handle']} 写入 {len(res['metrics'])} 项指标", fg="green")
    if res["summary"] and res["summary"].get("ok"):
        typer.echo(json.dumps(res["summary"], ensure_ascii=False))
    for w in res["warnings"]:
        typer.secho(f"  ! {w}", fg="yellow")


@app.command()
def seed(
    file: Path = typer.Option(..., help="JSON 种子文件（见 fixtures/sample_creators.json）"),
    db: Path = typer.Option(DEFAULT_DB),
    rules_dir: Path = typer.Option(DEFAULT_RULES),
) -> None:
    """从 JSON 批量灌入示例/批量数据（幂等）。"""
    conn, r = _ctx(db, rules_dir)
    data = json.loads(Path(file).read_text(encoding="utf-8"))
    mcfg = r["scoring"]["metrics"]

    for item in data.get("creators", []):
        ledger.upsert_creator(conn, **{k: v for k, v in item.items() if k not in {"likes", "dims", "veto", "escalate"}})
        if item.get("likes"):
            res = metrics.summarize(
                item["likes"],
                followers=item.get("followers"),
                min_posts=int(mcfg.get("min_posts", 8)),
                viral_multiplier=float(mcfg.get("viral_multiplier", 3)),
            )
            if res["ok"]:
                for key in ("avg_likes", "median_likes", "viral_rate", "er"):
                    if key in res:
                        ledger.add_metric(
                            conn, handle=item["handle"], metric=key, value=float(res[key]),
                            source="measured", window=res["window"],
                        )
        if item.get("dims"):
            res = rules_mod.score(item["dims"], r, veto=item.get("veto", ()), escalate=item.get("escalate", ()))
            ledger.save_score(conn, item["handle"], res)
            typer.echo(f"@{item['handle']}: {res['total']} → {res['tier']}")
    typer.secho(f"已灌入 {len(data.get('creators', []))} 条", fg="green")


if __name__ == "__main__":
    app()
