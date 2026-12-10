# Contributing

这是把一条真实的达人 BD 流程（筛选 → 起草 → 发送 → 跟进）沉淀成的个人业务工具，**不是通用 SaaS**。用、改、取用其中的规则都没问题；提 issue / PR 也可以，但不保证都合。

## 三条数据红线

公开仓库里永远不放这些：

1. **达人数据**：handle、姓名、邮箱、私信原文、沟通时间线。样本只用 `fixtures/` 里的虚构数据或 `scripts/anonymize.py` 产出的 `cr_NN` 脱敏数据。
2. **商务数字**：预算总额、单条审批门槛、默认佣金与佣金上限。字段口径在 `rules/budget.example.yaml`，真实值写本地 `rules/budget.local.yaml`（已 gitignore）。
3. **任何密钥**：API key、token、私钥、cookie。

提交前自查：

```bash
git grep -n -E "sk-[A-Za-z0-9]{16,}|ghp_|AKIA|BEGIN [A-Z ]*PRIVATE KEY"
git grep -n -i -E "@[a-z0-9.-]+\.[a-z]{2,}|utm_source=|佣金|预算"
```

命中就往本地挪，别提交。

## 改规则的规矩

- 规则都在 `rules/*.yaml`，改完跑 `pytest`（`tests/` 锁了定档边界、否决优先级、草稿校验、路由命中、文风体检的关键行为）。
- **改评分卡必须在 `scoring.yaml` 末尾的 `CHANGELOG` 段写一条**，否则历史定档失去可比性。
- 定档看**得分率**不看绝对分：加维度或调满分后，旧记录仍可横向比。

## 环境

Python 3.11+，`pip install -e ".[dev]"`，测试 `pytest`。SQLite 单文件台账，无外部服务依赖。

## 许可

MIT，见 [LICENSE](LICENSE)。
