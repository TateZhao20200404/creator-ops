# 批量入池与去重 / 采集结果转指标

## Sub-features

- `discover --candidates cand.json [--seeds @me] [--source manual]`：批量入池；同 handle / 别名 / URL 变体都算重（批次内 + 库内 + 别名三重去重）。候选 JSON：`[{handle,name,followers,notes}]`。
- `enrich --handle X --payload scraped.json`：把一次采集结果（followers/posts/likes/views）转成指标入库，**不含网络请求**。
- `alias` / 别名（`ledger.add_alias`）：同一人跨平台不同名时防止重复建档。

## How to get to it (user POV)

从一个 hashtag / reels 页面 / 竞品号下面顺出一批人时，先批量入池去重；采完数据再 `enrich` 入库，别手工抄数字。

## Driving it with `python -m creatorops`

```powershell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
$DB = "_out\verify\verify.db"
# 候选文件（写进 _out\verify\cand.json）：
# [{"handle":"@fictif.nouveau","name":"X","followers":5200}]
python -m creatorops discover --db $DB --candidates _out\verify\cand.json --source reels
```

## Gotchas

- `discover` 只入池（creators）+ 来源标记，不算指标；指标走 `measure` 或 `enrich`。
- handle 归一化：`@`、`https://instagram.com/x/`、大小写都会归到同一个 handle（见 `tests/test_discover.py`）。
- `enrich` 的 payload 里 `likes` 少于 `min_posts` 会标 `unverified`（薄样本）。
- 不传 `--db` 会写真实库；验证时一律显式给 `_out/verify/verify.db`。
- 验证这一条时不需要联网：`discover`/`enrich` 都不做网络请求。
