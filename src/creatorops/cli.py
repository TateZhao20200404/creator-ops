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
import os
from pathlib import Path

import typer

from . import compose as compose_mod
from . import journal, lark as lark_mod, ledger, metrics, playbook as playbook_mod, rules as rules_mod
from . import style as style_mod
from .db import connect, init_db

app = typer.Typer(add_completion=False, help="达人筛选与触达管道（本地优先）")
lark_app = typer.Typer(no_args_is_help=True, help="Lark 通道：会话列表 / 读消息 / 发文本（需应用凭据，凭据不入库）")
app.add_typer(lark_app, name="lark")

# 默认路径可用环境变量覆盖，方便接进既有知识库而不改代码
DEFAULT_DB = Path(os.environ.get("CREATOROPS_DB", "creatorops.db"))
DEFAULT_RULES = Path(os.environ.get("CREATOROPS_RULES", "rules"))
DEFAULT_TEMPLATES = Path(os.environ.get("CREATOROPS_TEMPLATES", "templates"))
DEFAULT_ARCHIVES = Path(os.environ.get("CREATOROPS_ARCHIVES", "archives"))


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
    gate = rules_mod.median_gate(res.get("median_likes"), r["scoring"])
    if gate:
        typer.secho(
            f"中位门槛：中位 {res['median_likes']:g} → {gate['tier']}（≥{gate['min_median']:g}）",
            fg="cyan",
        )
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
    # 中位门槛（2026-12-16）：分数定档后按中位点赞封顶
    m = ledger.latest_metrics(conn, handle)
    avg = (m.get("avg_likes") or {}).get("value")
    med = (m.get("median_likes") or {}).get("value")
    if med is not None:
        gated, note = rules_mod.apply_median_gate(res["tier"], float(med), r["scoring"])
        if note:
            res["tier"] = gated
            res["reasons"] = list(res.get("reasons") or []) + [note]

    ledger.save_score(conn, handle, res)
    typer.secho(f"@{handle} 总分 {res['total']}/{res['max_total']}（{res['ratio']:.0%}）→ {res['tier']}", fg="green")
    for reason in res["reasons"]:
        typer.secho(f"  · {reason}", fg="yellow")

    # 只提示不拦截：指标层面的风险单独说，不改变定档
    mcfg = r["scoring"]["metrics"]
    if med is not None:
        typer.secho(f"  中位 {med:g}（主指标）｜均赞 {avg if avg is not None else '待补'}（仅参照）", fg="cyan")
    if avg and med and (med / avg) < float(mcfg.get("fragile_ratio", 0.5)):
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
    channel: str = typer.Option("dm", help="dm / email"),
    tier: str = typer.Option(None, help="档位 P0–P3，用于收窄路由"),
    route_id: str = typer.Option(None, "--route", help="强制指定 playbook 路由 id"),
    template_name: str = typer.Option(None, "--template-name", help="跳过路由，直接指定模板文件"),
    template: Path = typer.Option(DEFAULT_TEMPLATES, help="模板目录"),
    out: Path = typer.Option(None, help="写入文件；不传则打印"),
    var: list[str] = typer.Option(None, help="模板变量 key=value，可多次传"),
    archive_dir: Path = typer.Option(DEFAULT_ARCHIVES, help="一人一档目录（读最近沟通用）"),
    context_entries: int = typer.Option(3, help="回看最近几条沟通"),
    style_check: bool = typer.Option(True, "--style/--no-style", help="跑文风体检（软提示）"),
    strict_style: bool = typer.Option(False, help="文风提示按硬违规处理（仍然只拦，不发）"),
    db: Path = typer.Option(DEFAULT_DB),
    rules_dir: Path = typer.Option(DEFAULT_RULES),
) -> None:
    """按路由选模板生成草稿：先读历史，再渲染，硬约束 + 文风体检，入库。"""
    conn, r = _ctx(db, rules_dir)
    brand = rules_mod.load_brand(rules_dir)
    context = {k: v for k, v in (kv.split("=", 1) for kv in (var or []))}
    context.setdefault("signature", (brand.get("signatures") or {}).get(lang, ""))
    context.setdefault("sender_name", brand.get("sender_name", ""))
    context.setdefault("product", brand.get("product", ""))
    context.setdefault("display", brand.get("display", ""))
    context.setdefault("brand", brand.get("name", ""))
    context.setdefault("product_line", brand.get("product_line", ""))
    if channel == "email":
        context.setdefault("subject", f"Partenariat — {brand.get('display', '')}")

    # —— 话术路由 ——
    tpl = template_name
    route_def: dict = {}
    if not tpl:
        try:
            if route_id:
                pool = [x for x in (r["playbook"].get("routes") or []) if x.get("id") == route_id]
                if not pool:
                    typer.secho(f"playbook 里没有路由 {route_id}", fg="red")
                    raise typer.Exit(2)
                route_def = pool[0]
            else:
                route_def = playbook_mod.route(
                    r["playbook"], stage=stage, channel=channel, lang=lang, tier=tier
                )
        except playbook_mod.RouteError as exc:
            typer.secho(str(exc), fg="red")
            raise typer.Exit(2)
        tpl = route_def["template"]
        miss = playbook_mod.missing_vars(route_def, context)
        if miss:
            typer.secho(f"路由 {route_def.get('id')} 需要这些变量：{', '.join(miss)}", fg="red")
            typer.secho("用 --var key=value 补，例如 --var evidence=\"ta série sur les vans\"", fg="yellow")
            raise typer.Exit(2)
        typer.secho(f"路由：{route_def.get('id')} → {tpl}", fg="cyan")

    # —— 先读历史，再动笔 ——
    arc_path, arc_rows = journal.read_recent(archive_dir, handle, context_entries)
    if arc_rows:
        typer.secho(f"最近沟通（{arc_path.name}）：", fg="cyan")
        for row in arc_rows:
            typer.echo(f"  {row['time']}  {row['channel']}  {row['direction']}  {row['summary'][:70]}")
    else:
        db_rows = ledger.recent_events(conn, handle, context_entries)
        if db_rows:
            typer.secho("最近沟通（台账）：", fg="cyan")
            for row in db_rows:
                typer.echo(f"  {row['at'][:16]}  {row['channel'] or '-'}  {row['summary'][:70]}")
        else:
            typer.secho("没有历史沟通记录（首联）", fg="yellow")

    used = ledger.used_templates(conn, handle)
    if r["playbook"].get("repeat_guard") and route_def.get("id") in used:
        typer.secho(f"重复提示：@{handle} 之前已经用过 {route_def.get('id')}，考虑换一套说法", fg="yellow")

    try:
        body = compose_mod.render(template, tpl, context)
    except Exception as exc:  # 模板缺变量等
        typer.secho(f"渲染失败：{exc}", fg="red")
        raise typer.Exit(2)

    violations = compose_mod.validate(body, r["compose"], brand, channel=channel, lang=lang)
    warnings = style_mod.lint(body, lang=lang, channel=channel) if style_check else []
    if ledger.find_handle(conn, handle) is None:
        ledger.upsert_creator(conn, handle=handle, status="candidate")
        typer.secho(f"提示：台账里没有 @{handle}，已按候选自动登记", fg="yellow")
    draft_id = ledger.save_draft(
        conn, handle=handle, stage=stage, lang=lang, body=body,
        violations=violations, template_id=(route_def.get("id") or tpl),
    )

    if out:
        out.write_text(body, encoding="utf-8")
        typer.secho(f"已写入 {out}（draft_id={draft_id}）", fg="green")
    else:
        typer.echo(body)

    if warnings:
        typer.secho("文风体检（提示，不拦）：", fg="yellow")
        for w in warnings:
            typer.secho(f"  · {w}", fg="yellow")

    if violations:
        typer.secho("校验未通过：", fg="red")
        for v in violations:
            typer.secho(f"  · {v}", fg="red")
        raise typer.Exit(1)
    if strict_style and warnings:
        typer.secho("--strict-style：文风提示按违规处理", fg="red")
        raise typer.Exit(1)
    typer.secho(f"校验通过（{len(body)} 字符）", fg="green")


@app.command()
def send(
    handle: str = typer.Option(...),
    stage: str = typer.Option("first_touch"),
    channel: str = typer.Option("dm", help="dm / email"),
    draft_id: int = typer.Option(None),
    template_id: str = typer.Option(None, help="本次用的模板/路由 id，用于防重复与追溯"),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """记录一次发送（本工具不代发；status=pending，等 verify）。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    if ledger.find_handle(conn, handle) is None:
        ledger.upsert_creator(conn, handle=handle, status="candidate")
    try:
        sid = ledger.record_send(conn, handle=handle, stage=stage, channel=channel, draft_id=draft_id)
        ledger.record_event(
            conn, handle=handle, stage=stage, channel=channel, direction="out",
            template_id=template_id,
            summary=f"发送 {stage}（send_id={sid}，待回执判定）",
        )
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
    """回执判定：只改待确认记录；缺号、重复和改口都不报成新结果。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    try:
        updated = ledger.verify_send(conn, send_id, ok=ok, evidence=evidence)
    except LookupError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(2) from exc
    except ValueError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(2) from exc
    if not updated:
        typer.echo(f"send_id={send_id} 已确认，无需重复写入")
        return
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


@app.command("vault-audit")
def vault_audit(
    vault: Path = typer.Option(..., help="知识库根目录（含 星耀/ 与 邮件整理/）"),
    db: Path = typer.Option(DEFAULT_DB),
    as_json: bool = typer.Option(False, "--json", help="输出 JSON"),
    import_missing: bool = typer.Option(False, "--import-missing", help="把只在别处出现的 handle 补进 db（candidate）"),
) -> None:
    """四处台账（db / 档案表 / 一人一档 / 重点监视）差异与去重检查。"""
    from . import vault as vault_mod

    report = vault_mod.scan(vault, db)
    if import_missing:
        conn, _ = _ctx(db, DEFAULT_RULES)
        res = vault_mod.import_missing(conn, report)
        report["imported"] = res["added"]
        typer.secho(f"补进 db {len(res['added'])} 条" + ("：" + ", ".join("@" + h for h in res["added"]) if res["added"] else ""), fg="green")
    if as_json:
        typer.echo(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        typer.echo(vault_mod.format_report(report))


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


@app.command()
def timeline(
    handle: str = typer.Option(...),
    n: int = typer.Option(5, help="最近几条"),
    archive_dir: Path = typer.Option(DEFAULT_ARCHIVES, help="一人一档目录"),
    db: Path = typer.Option(DEFAULT_DB),
    from_db: bool = typer.Option(False, "--from-db", help="只读台账，不读档案文件"),
) -> None:
    """看这个人的最近沟通（档案优先，档案没有就回退台账）。"""
    if not from_db:
        path, rows = journal.read_recent(archive_dir, handle, n)
        if rows:
            typer.secho(f"{path}（最近 {len(rows)} 条）", fg="cyan")
            for row in rows:
                typer.echo(f"{row['time']}  {row['channel']}  {row['direction']}  {row['summary']}")
            return
        typer.secho(f"没找到 @{handle} 的档案，改读台账", fg="yellow")
    conn, _ = _ctx(db, DEFAULT_RULES)
    rows = ledger.recent_events(conn, handle, n)
    if not rows:
        typer.echo("台账里也没有记录。")
        return
    for row in rows:
        typer.echo(f"{row['at'][:16]}  {row['channel'] or '-'}  {row['summary']}")


@app.command()
def log(
    handle: str = typer.Option(...),
    summary: str = typer.Option(..., help="一句摘要（谁说了什么 / 我方做了什么）"),
    channel: str = typer.Option("IG", help="IG / 邮箱 / TikTok"),
    direction: str = typer.Option("out", help="out 我方 / in 对方 / note 备注"),
    stage: str = typer.Option(None),
    template_id: str = typer.Option(None),
    at: str = typer.Option(None, help="时间，默认现在；写 2026-12-10 14:30"),
    archive_dir: Path = typer.Option(DEFAULT_ARCHIVES, help="一人一档目录"),
    db: Path = typer.Option(DEFAULT_DB),
) -> None:
    """往「一人一档」的时间线追加一行，同时记台账（档案不存在只记台账）。"""
    conn, _ = _ctx(db, DEFAULT_RULES)
    ledger.record_event(
        conn, handle=handle, summary=summary, channel=channel,
        direction=direction if direction in {"out", "in", "note"} else "out",
        stage=stage, template_id=template_id, at=at,
    )
    wrote = "台账"
    try:
        path, added = journal.append_row(
            archive_dir, handle, summary=summary, channel=channel, direction=direction, at=at
        )
        wrote = f"{path.name}" + ("" if added else "（已存在，未重复写）")
    except FileNotFoundError:
        typer.secho(f"提示：没有 @{handle} 的档案文件，只记了台账", fg="yellow")
    typer.secho(f"已记录：@{handle} · {summary[:60]} → {wrote}", fg="green")


@app.command()
def style(
    file: Path = typer.Option(..., "--file", help="要体检的文本文件"),
    lang: str = typer.Option("fr"),
    channel: str = typer.Option("dm"),
    strict: bool = typer.Option(False, help="有提示就 exit 1（给 CI/脚本用）"),
) -> None:
    """对一段成稿跑文风体检（去 AI 味），只提示不修改。"""
    body = Path(file).read_text(encoding="utf-8")
    warnings = style_mod.lint(body, lang=lang, channel=channel)
    if not warnings:
        typer.secho("没抓到明显 AI 味。", fg="green")
        return
    typer.secho(f"{len(warnings)} 条提示：", fg="yellow")
    for w in warnings:
        typer.echo(f"  · {w}")
    if strict:
        raise typer.Exit(1)



# ---------------------------------------------------------------- Lark 通道

def _lark_client():
    try:
        return lark_mod.from_env()
    except lark_mod.LarkError as exc:
        typer.secho(str(exc), fg="red")
        raise typer.Exit(2)


def _lark_guard(fn):
    try:
        return fn()
    except lark_mod.LarkError as exc:
        typer.secho(str(exc), fg="red")
        raise typer.Exit(1)


@lark_app.command("test")
def lark_test() -> None:
    """取 token 并拉一次会话列表，确认凭据和 im 权限。"""
    client = _lark_client()
    res = _lark_guard(client.ping)
    typer.secho(f"Lark 通道可用：token=ok，可见会话 {res['chats_visible']} 个（仅展示前 1 个）", fg="green")


@lark_app.command("chats")
def lark_chats(limit: int = typer.Option(50, help="最多列多少个会话")) -> None:
    """列出应用可见的会话（群 / 单聊）。"""
    client = _lark_client()
    data = _lark_guard(lambda: client.list_chats(page_size=min(limit, 100)))
    items = data.get("items", [])[:limit]
    if not items:
        typer.echo("没有可见会话。")
        return
    for it in items:
        typer.echo(f"{it.get('chat_id')}  {it.get('chat_type', '')}  {it.get('name', '')}")


@lark_app.command("read")
def lark_read(
    chat_id: str = typer.Option(None, "--chat-id", help="会话 id（oc_…）"),
    chat_name: str = typer.Option(None, "--chat-name", help="按会话名找"),
    limit: int = typer.Option(20, help="最多读多少条，默认 20"),
) -> None:
    """读某个会话的最近消息（倒序）。"""
    client = _lark_client()
    cid = chat_id
    if not cid:
        if not chat_name:
            typer.secho("要给 --chat-id 或 --chat-name 之一（先跑 `creatorops lark chats`）", fg="red")
            raise typer.Exit(2)
        hit = _lark_guard(lambda: client.find_chat_by_name(chat_name))
        if not hit:
            typer.secho(f"没找到名为「{chat_name}」的会话", fg="red")
            raise typer.Exit(2)
        cid = hit["chat_id"]
    data = _lark_guard(lambda: client.list_messages(cid, page_size=min(limit, 50)))
    items = data.get("items", [])[:limit]
    if not items:
        typer.echo("这个会话里没有消息，或应用没有消息读取权限。")
        return
    for m in items:
        typer.echo(lark_mod.format_message(m))


@lark_app.command("send")
def lark_send(
    chat_id: str = typer.Option(None, "--chat-id", help="会话 id（oc_…）"),
    chat_name: str = typer.Option(None, "--chat-name", help="按会话名找"),
    to: str = typer.Option(None, help="直接给接收方 id（配 --receive-id-type）"),
    receive_id_type: str = typer.Option("chat_id", help="chat_id / open_id / user_id / email / union_id"),
    file: Path = typer.Option(None, "--file", help="从文本文件读正文"),
    text: str = typer.Option(None, "--text", help="直接给正文"),
    confirm: bool = typer.Option(False, "--confirm", help="确认发送；不加只打印预览并退出 2"),
) -> None:
    """发一条纯文本消息。必须带 --confirm 才会真的发出。"""
    if file:
        body = Path(file).read_text(encoding="utf-8")
    elif text:
        body = text
    else:
        typer.secho("要给 --file 或 --text", fg="red")
        raise typer.Exit(2)
    if not (chat_id or chat_name or to):
        typer.secho("要给 --chat-id / --chat-name / --to 之一", fg="red")
        raise typer.Exit(2)

    if not confirm:
        target = chat_id or chat_name or to
        typer.secho(f"预览（未发送，需加 --confirm）→ {receive_id_type}:{target}", fg="yellow")
        typer.echo(body)
        raise typer.Exit(2)

    client = _lark_client()
    rid_type, rid = receive_id_type, to or chat_id or ""
    if chat_name and not chat_id:
        hit = _lark_guard(lambda: client.find_chat_by_name(chat_name))
        if not hit:
            typer.secho(f"没找到名为「{chat_name}」的会话", fg="red")
            raise typer.Exit(2)
        rid, rid_type = hit["chat_id"], "chat_id"
    res = _lark_guard(lambda: client.send_text(rid_type, rid, body))
    typer.secho(
        f"已调用发送：message_id={res.get('message_id', '?')} chat_id={res.get('chat_id', rid)}",
        fg="green",
    )
    typer.secho("提醒：接口返回成功不等于对方读到；真正验收看会话里有没有这条消息。", fg="yellow")

if __name__ == "__main__":
    app()

