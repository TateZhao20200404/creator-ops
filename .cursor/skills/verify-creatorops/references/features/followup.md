# 到期未跟进

## Sub-features

- `followup [--within N]`：列出到期未跟进的人；`--within 1` 提前一天提醒。
- 结果来自库里的发送记录与跟进窗口（`send`/`verify` 之后才有东西可算）。

## How to get to it (user POV)

每天开工先看一眼「今天该跟进谁」，不再靠人肉翻表格——`twaylo4`（11-26）、`momotrip3`（11-30）就是靠它才没再滑过去。

## Driving it with `python -m creatorops`

```powershell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
$DB = "_out\verify\verify.db"

python -m creatorops followup --db $DB --within 0
# 刚发完并 verify 的当天：没有到期未跟进。

python -m creatorops followup --db $DB --within 7
```

## Gotchas

- 空结果输出「没有到期未跟进。」——这是正常，不是命令坏了。
- 日期以库里的发送/跟进时间算；不传 `--db` 会看当前目录的默认库。
- `followup` 只产清单，不会起草稿；起草走 `compose --stage followup_1`。
