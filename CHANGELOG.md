# CHANGELOG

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
