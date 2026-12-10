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
| `add --handle X --followers 28000 --posts 1054` | 登记达人 |
| `measure --handle X --likes "1200,980,760,..."` | 点赞序列 → 均赞 / 中位 / 爆款率 / 互动率；样本不足自动标 unverified |
| `score --handle X --relevance 4 --authenticity 3 ...` | 六维打分 → P0/P1/P2/P3；支持 `--veto` / `--escalate` |
| `list` | 台账 Markdown 表 |
| `compose --handle X --stage first_touch --lang fr --var k=v ...` | 渲染草稿 + 校验，存入 drafts 表 |
| `send --handle X --stage first_touch --channel dm` | 登记一次发送（pending），重复登记会被拒绝 |
| `verify --send-id 1 --ok --evidence "线程 7→8"` | 按最终状态判定成功/失败 |
| `followup --within 1` | 到期未跟进清单 |
| `export --md` / `--watchlist` | 导出可回填知识库的片段 |
| `seed --file data.json` | 批量灌入（示例与测试用） |

## 规则怎么改

全部在 `rules/`：

- `scoring.yaml` — 评分卡维度与满分、定档区间（≥16 P0 / ≥12 P1 / ≥8 P2 / 其余 P3）、一票否决与升级、指标门槛（均赞门槛、fragile 阈值、爆款倍数）、预算与佣金红线。
- `compose.yaml` — 字数上限、问句上限、禁词、必需表述、身份红线、署名。

改完跑 `pytest`：`tests/` 里锁了定档边界、否决优先级、草稿校验的关键行为。**规则改动要写进 `scoring.yaml` 末尾的 CHANGELOG 段**，否则历史定档失去可比性。

## 三条护栏

1. **不重复发**：同一个 `handle + stage` 最多一条 `pending`/`sent`（SQLite 部分唯一索引强制）。要再联系就换 stage，例如 `followup_1`。
2. **不认 toast**：`send` 只写 `pending`；必须 `verify --ok` 才变 `sent`，判据不成立就记 `failed` 并停手。
3. **缺证据不猜**：打分时没给的维度记 0 并进 `missing`，不自动补中位数。

## Roadmap

- [x] P0：规则引擎 + 指标 + 起草校验 + 台账 + 导出 + 测试
- [ ] P1：`discover` 候选发现、`enrich` 采集适配（需自行确认平台条款）、去重
- [ ] P2：邮件通道（SMTP/IMAP）、回执自动核验
- [ ] P3：预算台账、周报生成、话术 A/B 统计

## 已知口径说明

评分卡文档习惯称「六维」，但计分表只有 5 行（5+5+4+3+3=20）。本工具按 5 维计分，第 6 项（达人层级）按原文口径「不进分」，留给快捷规则处理。

## License

MIT，见 [LICENSE](LICENSE)。用到任何平台自动化前，请自行确认该平台的条款与当地法规。
