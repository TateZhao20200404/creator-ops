# 指标与六维打分

## Sub-features

- `measure --handle --likes "a,b,c" [--followers] [--window] [--min-posts]`：点赞序列 → 均赞、中位、爆款率、互动率；样本不足自动标 `unverified`。
- `enrich --handle --payload scraped.json`：一次采集结果（followers/posts/likes/views）→ 指标入库，不联网。
- `score --handle --relevance --authenticity --audience --price-band --health --tier-level [--veto] [--escalate]`：六维（满分 24）→ 按得分率定档（≥0.80 P0 / ≥0.60 P1 / ≥0.40 P2 / 其余 P3）；缺证据的维度按 0 分并记 `missing`。
- `list --db`：台账 Markdown 表（粉丝、帖子、总分、定档、缺失、否决、评定时间）。

## How to get to it (user POV)

用户把一批候选达人入库后，先跑指标再跑打分，最后 `list` 看一张总表决定谁进核实队列。

## Driving it with `python -m creatorops`

```powershell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
$DB = "_out\verify\verify.db"
python -m creatorops init --db $DB
python -m creatorops seed --db $DB --file fixtures\sample_creators.json
python -m creatorops list --db $DB

python -m creatorops measure --db $DB --handle fictif.voyage --likes "1003,637,794,50,136,23000,297,227,731,400" --followers 61000
python -m creatorops score   --db $DB --handle fictif.voyage --relevance 4 --authenticity 3 --tier-level 3
```

## Gotchas

- `seed` 灌出的三条样例输出：`@fictif.bricolage: 14 → P2`、`@fictif.voyage: 16 → P1`、`@fictif.repost: 5 → P3`；`list` 里三条都显示 `缺失: tier_level`（样例 dims 没给第 6 维），这不是 bug。
- 定档看的是**得分率**不是绝对分：改 `rules/scoring.yaml` 的 `dimensions` 会改变满分，历史分随之不可比，改动要写 CHANGELOG。
- `score` 的 `--ok/--no-ok` 类参数是 Typer 布尔旗标（`--escalate` 可多次传）。
- `measure` 样本少于 `min_posts`（默认 8）会标 `unverified`——这是有意的，别用 `--min-posts 0` 绕过。
- `list` 输出是 Markdown 表；断言时看「定档」「缺失」「否决」三列。
