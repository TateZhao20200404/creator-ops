# CHANGELOG

## v0.1.0 — 2026-12-10

首个可用版本（P0），从一条真实 BD 流程抽出的最小闭环。

- 规则引擎：`rules/scoring.yaml` 承载六维评分卡（实际计分 5 维，满分 20）、定档区间、一票否决/升级、指标门槛、预算与佣金红线
- 指标计算：`metrics.summarize` 出均赞/中位/爆款率/互动率；样本不足标 `unverified`；中位/均赞 < 0.5 标 `fragile`
- 起草校验：`rules/compose.yaml` + Jinja2 模板；校验长度、问句数、禁词、必需表述、身份红线、署名
- 台账：SQLite（creators / metrics / scores / drafts / sends / followups），`sends` 上有部分唯一索引防重复发送
- 命令：`init / add / measure / score / list / compose / send / verify / followup / export / seed`
- 测试：18 条，覆盖定档边界、否决优先级、缺失维度、草稿校验、指标口径
- 文档：README、DATA-POLICY、LICENSE（MIT）、虚构 fixtures
