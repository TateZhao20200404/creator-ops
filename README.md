# creator-ops

达人筛选与触达的**本地优先**命令行工具：把「找达人 → 测数据 → 打分定档 → 起草 → 发送记录 → 回执判定 → 跟进提醒 → 导出台账」串成一条可重复、可审计的管道。

> 从一条真实的品牌方 BD 流程里抽出来的工具。仓库里**只有代码和虚构数据**，真实达人名单、报价、合同、截图一律不进库（见 [DATA-POLICY.md](DATA-POLICY.md)）。

## 是什么 / 不是什么

| 是 | 不是 |
|:--|:--|
| 规则配置化（YAML），定档可复现、可回归测试 | 不替你做「这个人该不该合作」的判断 |
| 指标入库时标 `measured / self_reported / unverified` | 不抓取、不破解、不绕过平台风控 |
| 草稿有硬约束校验（长度、问句数、禁词、署名、身份红线） | 不自动群发：`send` 只登记，发不发由你决定 |
| 回执判定按「最终状态」而非 toast | 不承诺平台接口稳定，采集需要你自己确认条款 |

## 快速开始

```bash
python -m pip install -e .
creatorops init                                   # 建 SQLite 库
creatorops seed --file fixtures/sample_creators.json   # 灌 3 个虚构样例
creatorops list
```

不想安装也可以直接跑源码：

```bash
# Windows PowerShell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
python -m creatorops list
```

`PYTHONIOENCODING=utf-8` 是 Windows 控制台显示中文的必要设置，不设会乱码（功能不受影响）。

## 命令

| 命令 | 作用 |
|:--|:--|
| `init` | 建库（幂等） |
| `discover --seeds @me --candidates cand.json --source reels` | 批量入池：批次内 + 库内 + 别名三重去重 |
| `add --handle X --followers 28000 --posts 1054` | 登记单个达人 |
| `enrich --handle X --payload scraped.json` | 采集结果 JSON → 指标入库（含均赞/中位/爆款率/均播） |
| `measure --handle X --likes "1200,980,760,..."` | 点赞序列 → 均赞 / 中位 / 爆款率 / 互动率；样本不足自动标 unverified |
| `score --handle X --relevance 4 --authenticity 3 --tier-level 3 ...` | 六维打分（满分 24）→ 按得分率定档；支持 `--veto` / `--escalate` |
| `list` | 台账 Markdown 表 |
| `compose --handle X --stage first_touch --lang fr --var k=v ...` | 按 playbook 路由选模板 → 先读该人最近沟通 → 渲染 + 硬校验 + 文风体检 → 存 drafts |
| `timeline --handle X -n 5 --archive-dir archives` | 读「一人一档」的最近沟通（档案没有就回退台账） |
| `log --handle X --summary "..." --direction out --channel IG` | 往档案时间线追加一行，同时记台账（同一时间+摘要不重复写） |
| `style --file draft.txt --lang fr` | 对成稿跑去 AI 味体检（只提示；`--strict` 时有提示就 exit 1） |
| `send --handle X --stage first_touch --channel dm` | 登记一次发送（pending），重复登记会被拒绝 |
| `verify --send-id 1 --ok --evidence "线程 7→8"` | 按最终状态判定成功/失败 |
| `followup --within 1` | 到期未跟进清单 |
| `export --md` / `--watchlist` | 导出可回填知识库的片段 |
| `vault-audit --vault <库根目录>` | 核对 db / 档案表 / 一人一档 / 重点监视四处台账的差异与近似重复；`--import-missing` 把只在别处出现的 handle 补进 db |
| `seed --file data.json` | 批量灌入（示例与测试用） |
| `lark test` | 取应用 token 并拉一次会话列表，确认凭据与 im 权限 |
| `lark chats --limit 20` | 列出应用可见的会话（群 / 单聊） |
| `lark read --chat-name "…" --limit 20` | 读某个会话的最近消息 |
| `lark send --chat-name "…" --text "…" --confirm` | 发一条纯文本；不带 `--confirm` 只预览 |

## 把真实结果带进仓库

仓库只存代码和虚构数据，但真实跑过的结果想留档，就跑脱敏导出：

```bash
python scripts/anonymize.py --db path/to/creatorops.db --out fixtures/anonymized_scored.json
```

它把 handle 换成 `cr_01…`、粉丝/帖子换区间、均赞取整到 500，**正文、笔记、沟通事件、草稿、发送记录整表丢弃**。当前样本：`fixtures/anonymized_scored_2026-12.json`（12 个真实达人的结构，不含任何可定位信息）。

## 规则怎么改

全部在 `rules/`：

- `scoring.yaml` — 六个维度的满分（5/5/4/3/3/4，合计 24）、定档区间（得分率 ≥0.80 P0 / ≥0.60 P1 / ≥0.40 P2 / 其余 P3）、一票否决与升级、指标门槛（均赞门槛、fragile 阈值、爆款倍数）。预算与佣金只在这里声明字段来源，真实数字不进仓库。
- `budget.example.yaml` — 预算/佣金的字段口径与占位值；要真用就复制成 `rules/budget.local.yaml` 填数（已被 .gitignore 忽略）。
- `compose.yaml` — 字数上限、问句上限、禁词。
- `brand.yaml` — 品牌名与产品、署名、正文必需片段、身份红线、产品默认描述。**换品牌只改这一个文件**；没有它时回落到 `brand.example.yaml`。
- `playbook.yaml` — 话术路由：`stage × channel × lang`（可再按档位 `tiers` 收窄）→ 模板文件 + 必填变量。命中多条时取档位最窄的一条；同一人重复用同一路由时 `compose` 会提示换说法。

定档按**得分率**而不是绝对分：以后再加维度或调满分，历史定档仍可比。

改完跑 `pytest`：`tests/` 里锁了定档边界、否决优先级、草稿校验的关键行为。**规则改动要写进 `scoring.yaml` 末尾的 CHANGELOG 段**，否则历史定档失去可比性。

## 三条护栏

1. **不重复发**：同一个 `handle + stage` 最多一条 `pending`/`sent`（SQLite 部分唯一索引强制）。要再联系就换 stage，例如 `followup_1`。
2. **不认 toast**：`send` 只写 `pending`。`verify` 只改待确认记录：编号不存在就退出且不报成功；同一结论再确认不改写；改口报冲突并保留原记录。
3. **缺证据不猜**：打分时没给的维度记 0 并进 `missing`，不自动补中位数。
4. **不断档**：`compose` 动笔前先读该人最近 3 条沟通（档案优先、台账兜底），`log` 把每次交流写回档案时间线；档案是 Markdown 表格，人看得懂也适合 git diff。

## Roadmap

- [x] P0：规则引擎 + 指标 + 起草校验 + 台账 + 导出 + 测试
- [x] P1：`discover` 批量入池与三重去重、`enrich` 采集结果导入（不发网络请求，条款由使用者确认）
- [x] P2 前半：Lark 通道（`lark test|chats|read|send`，需应用凭据，凭据不入库）
- [ ] P2：邮件通道（SMTP/IMAP）、回执自动核验
- [x] P1.5：话术路由（playbook.yaml）、一人一档时间线读写（`timeline` / `log`）、去 AI 味体检（`style`）
- [ ] P3：预算台账、周报生成、话术 A/B 统计

## 第六维：达人层级匹配度

第 6 维（`tier_level`，满分 4）按**与目标价带的匹配度**计分，不按粉丝量：

| 分 | 含义 |
|--:|:--|
| 4 | 中腰部且垂直匹配、成本可控 |
| 3 | 垂直匹配，层级待核实 |
| 2 | 小达人但匹配度高（寄样优先） |
| 1 | 头部（成本高、不放松审核）或过小（转化风险） |
| 0 | 层级与目标不匹配 / 无证据 |

粉丝量只用来算互动率，不参与定档。

## 一人一档与不断档

每位建联的达人一份 Markdown 档案，`compose` / `log` 读写它的「沟通时间线」表格：

```bash
creatorops timeline --handle alice.demo --archive-dir archives   # 最近说过什么
creatorops log --handle alice.demo --channel IG --direction out \
    --summary "首联已发，只问档期" --archive-dir archives --at "2026-12-10 10:20"
```

档案目录默认 `./archives`，用 `--archive-dir` 指到你的知识库。档案不存在时 `log` 只记台账并提示，不会替你凭空建文件。

## 去 AI 味体检

`style` 把 humanizer 的结构性 tell（破折号、三段并列、清单化、假升华、机器人残留）与本地 15 条清单做成可跑的检查，输出是提示不是拦截：

```bash
creatorops style --file drafts/alice.txt --lang fr          # 只提示
creatorops style --file drafts/alice.txt --lang fr --strict # CI 用，有提示就失败
```

`compose` 默认也会跑一遍（`--no-style` 关掉），`--strict-style` 把它升格为违规。

## Lark 通道（可选）

用 Lark（飞书国际版）自建应用的 tenant token 读会话、读消息、发纯文本，走的是开放平台 IM 接口，只用标准库。

应用后台需要开通的权限（按你实际用的能力最小化授权）：

| 能力 | 需要的权限 |
|:--|:--|
| `lark test` / `lark chats` | `im:chat:readonly`（或 `im:chat:read`） |
| `lark read` | `im:message:readonly`（或 `im:message:read`） |
| `lark send` | `im:message:send_as_bot`，且机器人要在该会话里 |

凭据只放本地环境变量或 `~/.creatorops/lark.env`，**不进仓库**：

```bash
# 环境变量
export CREATOROPS_LARK_APP_ID="cli_…"
export CREATOROPS_LARK_APP_SECRET="…"
export CREATOROPS_LARK_BASE="https://open.larksuite.com"   # 可选，默认就是这个

# 或写文件（更省事，但记得自己看好权限）
# ~/.creatorops/lark.env 里一行一个 KEY=VALUE
```

```bash
creatorops lark test                          # token 通不通、会话可见几个
creatorops lark chats --limit 20              # 拿 chat_id
creatorops lark read --chat-name "客户群" --limit 20
creatorops lark send --chat-id oc_… --file drafts/msg.txt --confirm
```

边界写在代码里：`send` 不带 `--confirm` 只打印预览并退出；接口返回成功只代表调用成功，**不等于对方读到**——真正验收还是看会话里有没有这条消息。凭据被截图或贴进聊天后，到开发者后台重新生成一次 Secret 即可让旧的失效。

## License

MIT，见 [LICENSE](LICENSE)。用到任何平台自动化前，请自行确认该平台的条款与当地法规。
