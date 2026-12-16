# creator-ops 功能地图（验证用）

一页一个**用户可见**的功能。每页回答同样的四件事：有什么子功能 → 用户怎么走到它 → 用 CLI 怎么驱动 → 坑。

| 功能 | 文件 | 一句话 |
|---|---|---|
| 指标与六维打分 | [scoring_and_metrics.md](scoring_and_metrics.md) | `measure` / `enrich` 写指标，`score` 出六维分与 P0–P3 定档 |
| 草稿生成与文风体检 | [compose_drafts.md](compose_drafts.md) | `compose` 按 playbook 路由选模板，校验后入库；`style` 单独体检 |
| 发送登记与回执判定 | [send_and_verify.md](send_and_verify.md) | `send` 只登记 pending；`verify` 按最终状态判定 sent/failed |
| 到期未跟进 | [followup.md](followup.md) | `followup` 列出到期未跟进的人 |
| 批量入池与去重 | [discover_and_enrich.md](discover_and_enrich.md) | `discover` 三重去重入池；`enrich` 采集结果转指标 |

驱动前先读 `SKILL.md` 的 Launch / Doctor。所有命令在 `_out/verify/verify.db` 上跑（`--db` 显式给），不碰真实库。
