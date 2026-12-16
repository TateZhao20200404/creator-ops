# 草稿生成与文风体检

## Sub-features

- `compose --handle --stage --lang --channel --var k=v ... [--route] [--template-name] [--out] [--strict-style]`：按 `rules/playbook.yaml` 的路由（阶段 × 渠道 × 语言，可再按档位收窄）选模板 → 先读这个人的最近沟通（`--archive-dir`，没有就回退台账）→ 渲染 → 硬约束校验（长度、问句数、禁词、必需表述、署名、身份红线）→ 文风体检（软提示）→ 存 `drafts` 表。
- `style --file draft.txt --lang fr [--strict]`：单独对一段成稿跑文风体检，只提示不修改。
- `timeline --handle [--n 5] [--from-db]`：看这个人的最近沟通（档案优先，档案没有就回退台账）。

## How to get to it (user POV)

要给人写信时，先知道「这个人在哪个阶段、什么渠道、哪个档位」——`compose` 自己按 playbook 决定用哪套话术，不让人背文件名。

## Driving it with `python -m creatorops`

```powershell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
$DB = "_out\verify\verify.db"; $AR = "_out\verify\archives"

python -m creatorops compose --db $DB --handle fictif.voyage --stage first_touch --lang fr --channel dm `
  --var "greeting=Bonjour," --var "evidence=l'idée de votre dernière vidéo" `
  --var "hook=votre façon de raconter les voyages me séduit." `
  --var "ask=un test de nos lunettes en janvier" `
  --archive-dir $AR --out _out\verify\draft.txt
```

期望输出：`路由：first_touch_dm_fr → first_touch.fr.j2` / `没有历史沟通记录（首联）` / `已写入 _out\verify\draft.txt（draft_id=1）` / `校验通过（377 字符）`。

## Gotchas

- **模板注释用 `{# #}`**（Jinja 注释）；`#` 开头的注释会漏进正文（v0.1 踩过）。
- 缺模板变量会**退出码 2** 并列出缺哪个；必填变量由 playbook 的 `vars` 声明，别靠猜。
- `--style` 默认开但只是**软提示**；要让它变成硬失败得加 `--strict-style`（此时有提示就 exit 1）。
- `compose` 只生成草稿（写 `drafts` 表 + `--out` 文件），**不会发送**。发送是 `send`/`verify` 的事。
- 台账里没有这个人时，`compose` 会自动 `upsert_creator(status="candidate")` 自动登记。
- 路由命中多条时取 `tiers` 最窄的那条；`--route` 可强制指定。
- 别忘了 `--db`，否则写到当前目录 `creatorops.db`。
