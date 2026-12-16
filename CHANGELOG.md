# CHANGELOG

## v0.5.0 — 2026-12-16

中位为主、分层门槛；知识库四处台账审计与去重。

### 变更

- `rules/scoring.yaml` v3：`metrics.primary = median_likes`；新增 `median_gates`（P0≥3000 / P1≥1500 / P2≥600 / P3<600）；`min_avg_likes` 仅作参照，不再当门槛
- `rules.median_gate()` / `rules.apply_median_gate()`：中位门槛；`score` 定档后按中位封顶（只降不升，中位缺失不触发）
- `measure` 打印「中位 X → P1（≥1500）」；`enrich` 的警告改为中位门槛提示，均赞只作参照
- 新模块 `creatorops.vault` + 命令 `vault-audit --vault <根目录> [--json] [--import-missing]`：扫 db / 达人档案表 / 一人一档 / 重点监视四处台账，报差异、近似重复（写法不同）、无 handle 条目；`--import-missing` 把只出现在别处的 handle 补进 db（candidate，标来源）
- 测试：新增 `tests/test_vault.py`

## v0.4.2 — 2026-12-16

项目内验证 skill + 功能地图 + 只读体检脚本（只加文档与脚本，不改任何命令行为）。

### 变更

- 新增 `.cursor/skills/verify-creatorops/SKILL.md`：Launch / Doctor / Drive / Evidence / Cleanup / Helpers
- 新增 `.cursor/skills/verify-creatorops/references/features/`：功能地图索引 + 5 个用户可见功能（指标与六维打分、草稿生成与文风体检、发送登记与回执判定、到期未跟进、批量入池与去重）
- 新增 `scripts/verify_doctor.py`：只读体检（Python 版本、import、rules 四个 YAML 可解析、样例 fixture、可选 `--db` 查表结构）
- 新增 `scripts/verify_proof.ps1`：在 `_out/verify/verify.db` 隔离库上端到端跑通一条路径（doctor → init → seed → list → compose → send → verify → followup），输出写入证据文件
- 证据留档：`.cursor/skills/verify-creatorops/evidence/2026-12-16.txt`

## v0.4.1 — 2026-12-15

回执确认只改待确认记录，命令提示与实际写入保持一致。

### 变更

- `verify` 找不到编号时退出 2，并提示未找到，不再显示成功
- 同一结论再次确认时不改写原证据，并提示已确认
- 已有结论被改成相反结论时报冲突，原记录保持不变
- 待确认记录仍可按 `--ok` / `--no-ok` 首次判定为 `sent` 或 `failed`

## v0.4.0 — 2026-12-15

新增 Lark 通道：用应用凭据读会话、读消息、发纯文本（可选功能，不配凭据不影响其余命令）。

### 变更

- 新增 `src/creatorops/lark.py`：`LarkClient`（tenant token 缓存 + 自动刷新）、`list_chats` / `find_chat_by_name` / `list_messages` / `send_text`、`message_text` 与 `format_message` 摘要；只用标准库
- 新增 CLI：`creatorops lark test | chats | read | send`
  - 凭据从 `CREATOROPS_LARK_APP_ID` / `CREATOROPS_LARK_APP_SECRET`（可选 `CREATOROPS_LARK_BASE`）或 `~/.creatorops/lark.env` 读，**不进仓库**
  - `send` 不带 `--confirm` 只打印预览并 `exit 2`
  - 接口返回成功不等于对方已读，代码注释与 README 都写明要靠会话里实际出现来验收
- 新增 `tests/test_lark.py`（假 transport：token 缓存、chats/find、messages、send payload、错误码、env 文件）

## v0.3.1 — 2026-12-10

公开前的两处收缩：把商务数字搬出仓库、把提交身份换成 noreply。

### 变更

- `rules/scoring.yaml`：`budget` 段只保留 `budget_source` 指针，真实预算/佣金值移出仓库
- 新增 `rules/budget.example.yaml`：字段口径 + 占位值；本地用 `rules/budget.local.yaml`（已 gitignore）
- 新增 `CONTRIBUTING.md`：个人业务工具，说明怎么用、怎么改、数据红线

## v0.3.0 — 2026-12-10

补「不断档」：话术路由、一人一档时间线、去 AI 味体检。**升级要点：`compose` 不再拼模板文件名，改按 `playbook.yaml` 路由；动笔前先读历史。**

### 变更

- 新增 `rules/playbook.yaml`（version 1）
  - 路由维度 `stage × channel × lang`，可选 `tiers` 收窄；命中多条取档位最窄
  - 每条路由声明 `template` 与 `vars`；缺变量时 `compose` 直接报缺哪些，渲染前就停
  - `repeat_guard`：同一人重复用同一路由时给提示（防「上次这套没回，这次还发同一套」）
  - 新增模板 `templates/first_touch_email.fr.j2` / `.en.j2`（带 Objet / Subject 抬头）
- 新增 `journal.py`（一人一档）
  - `find_archive`：`<handle>.md` 精确 → 大小写不敏感 → 去空格
  - `parse_timeline` / `read_recent`：解析「沟通时间线」Markdown 表格
  - `append_row`：写回表格，同一「时间 + 摘要」不重复写（定时任务可反复跑）；段落缺失时自动补
- 新增 `style.py`（去 AI 味体检，软提示）
  - 结构 tell：破折号滥用、清单化、三段并列、单一问句、长句、同开头连排
  - 词表：中/法/英三份（`dans le cadre de`、`n'hésitez pas à`、`delve`、`赋能` …）
  - 署名行的 `Tate — Rokid France` 不计入破折号；结尾套话单独识别
- `db.py`：新表 `events`（沟通事件，与档案同源）+ `drafts.template_id`；旧库自动补列
- `ledger.py`：`record_event` / `recent_events` / `used_templates`（草稿+事件取并集）
- CLI
  - `compose`：路由选模板 → 先读最近 3 条沟通 → 渲染 → 硬校验 → 文风体检 → 入库（记 `template_id`）；台账没有此人时按候选自动登记
  - 新增 `timeline`（读档案，缺失回退台账）、`log`（写档案时间线 + 台账）、`style`（成稿体检，`--strict` 可接 CI）
  - `send --template-id`：记录本次所用模板，供防重复与追溯

### 测试

- 52 条（新增 25 条）：路由命中/档位收窄/缺路由报错/缺变量、时间线解析与追加幂等、段落边界不被破坏、缺段落自建、缺档案抛错、文风各规则单独可测、署名破折号豁免

## v0.2.0 — 2026-12-10

补第 6 维、品牌外置、P1 入池。**升级要点：定档口径从「绝对总分」改为「得分率」，满分 20 → 24。**

### 变更

- `rules/scoring.yaml` → version 2
  - 新增第 6 维 `tier_level`（满分 4，达人层级匹配度，按与目标价带的匹配度计分，不按粉丝量）
  - 满分 24；定档改为得分率 `≥0.80 P0 / ≥0.60 P1 / ≥0.40 P2 / 其余 P3`，与历史 20 分制按比例等价
- 新增 `rules/brand.yaml`（品牌名/产品/署名/必需片段/身份红线/产品默认描述）与 `rules/brand.example.yaml`（公开用占位）
  - 品牌词不再硬编码在代码和模板里；缺 `brand.yaml` 时自动回落 `brand.example.yaml`
- `rules/compose.yaml` → version 2：品牌相关项移出，只留字数上限、问句上限、禁词
- `compose.validate(body, compose_rules, brand, channel=..., lang=...)`：新增必需片段与身份红线校验，`{display}` 等占位符按 brand 展开
- `db.py`：`creators.discovered_from`、`scores.tier_level/max_total/ratio`、新表 `aliases`；`init_db` 对旧库自动补列（PRAGMA 迁移）
- P1 新增 `discover.py`
  - `normalize_handle`：`@x` / 主页 URL / 查询串 统一
  - `discover(seeds, candidates, source)`：批次内 + 库内 + 别名三重去重，原始写法留作别名
  - `from_payload`：采集结果 JSON（followers/posts/likes/views）→ 指标；样本不足标 `unverified`
  - 该模块**不发网络请求**：采集方式与合规由使用者自行决定
- CLI：`score --tier-level`、新增 `discover` / `enrich`、`compose` 从 brand 取署名与产品描述
- 导出：表头改为「总分/满分」

### 测试

- 27 条：定档边界、否决优先级、缺失维度、第 6 维单列、草稿校验（含 brand 红线与必需片段）、handle 归一化、去重、别名、fragile 判定、样本不足

## v0.1.0 — 2026-12-10

首个可用版本（P0），从一条真实 BD 流程抽出的最小闭环。

- 规则引擎：`rules/scoring.yaml` 承载评分卡（5 维计分，满分 20）、定档区间、一票否决/升级、指标门槛、预算与佣金红线
- 指标计算：`metrics.summarize` 出均赞/中位/爆款率/互动率；样本不足标 `unverified`；中位/均赞 < 0.5 标 `fragile`
- 起草校验：`rules/compose.yaml` + Jinja2 模板；校验长度、问句数、禁词、署名
- 台账：SQLite（creators / metrics / scores / drafts / sends / followups），`sends` 上有部分唯一索引防重复发送
- 命令：`init / add / measure / score / list / compose / send / verify / followup / export / seed`
- 测试：18 条
- 文档：README、DATA-POLICY、LICENSE（MIT）、虚构 fixtures

