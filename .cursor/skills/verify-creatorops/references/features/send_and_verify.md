# 发送登记与回执判定

## Sub-features

- `send --handle --stage --channel [--draft-id] [--template-id]`：**只登记**一次发送，状态 `pending`，等 `verify` 判定。工具本身不代发。
- `verify --send-id --ok/--no-ok --evidence "…"`：按**最终状态**判定成功/失败；只改待确认（pending）记录；缺号、重复、改口都不报成新结果。
- `log --handle --summary "…" --direction out|in|note --channel …`：往「一人一档」时间线追加一行，同时记台账（同一时间+摘要不重复写）。

## How to get to it (user POV)

人把消息发出去之后，工具要知道「这条已经发过了，等回执」。没回执前它永远是 pending，不会被当成成功。

## Driving it with `python -m creatorops`

```powershell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
$DB = "_out\verify\verify.db"

python -m creatorops send --db $DB --handle fictif.voyage --stage first_touch --channel dm --draft-id 1
# 期望：已登记 send_id=1（pending，未判定成功）

python -m creatorops verify --db $DB --send-id 1 --ok --evidence "线程 7→8 且正文完整"
# 期望：send_id=1 → sent
```

## Gotchas

- `send` 的重复登记会被拒绝（防手滑重发）；重复 `verify` 同一个 `send_id` 不会报成新结果。
- 判定依据是**最终状态**（线程计数 +1 / 对方收到回执 / 群里出现蓝色气泡等），不是 toast、返回值或按钮变灰。
- `verify` 的 `--ok` 是 Typer 布尔旗标：写 `--ok` 或 `--no-ok`，不要写 `--ok true`（v0.1 踩过）。
- `draft-id` 可选；`template-id` 用于防重复与追溯。
- 这条链路最容易出事：`send` 之后必须有人真的去发，然后拿证据回来 `verify`；工具不替你发。
