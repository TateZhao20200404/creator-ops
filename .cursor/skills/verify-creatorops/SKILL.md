---
name: verify-creatorops
description: 用真实 CLI 驱动 creator-ops（达人筛选与触达管道），在隔离的临时库上证明行为：建库/灌虚构样例 → 六维打分 → compose 草稿（路由 + 硬校验 + 文风体检）→ send/verify 回执 → followup 到期。改了 src/、rules/、templates/ 之后用它跑通一条用户路径并留下证据。不要拿它打真实库（邮件整理/creatorops.db）。
disable-model-invocation: true
---

# 验证 creator-ops

creator-ops 没有 HTTP 界面，用户面就是 CLI。验证 = 在一个**隔离的临时库**里，按用户会走的顺序把命令敲一遍，看输出和库里的最终状态。

> 硬规则：**真实库在别处**（`D:\3-项目\星耀库\邮件整理\creatorops.db`）。下面每条命令都显式带 `--db`，指到 `_out/verify/verify.db`。忘掉 `--db` 会写到当前目录的 `creatorops.db`。

## Launch

在仓库根目录（`D:\3-项目\creator-ops`）开 PowerShell：

```powershell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
python -m pytest -q                     # 期望：61 passed（同秒级）
python scripts/verify_doctor.py         # 体检，期望退出码 0
```

不设 `PYTHONIOENCODING=utf-8` 中文输出会乱码（功能不受影响）。不想用 `python -m` 也可以先 `python -m pip install -e .` 然后直接 `creatorops ...`；两条路等价。`pytest` 走 `pyproject.toml` 里的 `pythonpath = ["src"]`，不需要设 PYTHONPATH。

## Doctor

```powershell
python scripts/verify_doctor.py [--db _out\verify\verify.db]
```

只读检查：Python ≥ 3.11、`import creatorops`、`rules/` 四个规则文件存在且可解析、`fixtures/sample_creators.json` 可读；传了 `--db` 还会只读打开库，确认 `creators / drafts / sends / events` 四张表都在。任何 FAIL 先修再驱动。它不建表、不写库、不跑测试。

## Drive

一条完整用户路径（首联 → 发出 → 回执 → 跟进），每步都带 `--db`：

```powershell
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
$DB = "_out\verify\verify.db"
$AR = "_out\verify\archives"

python -m creatorops init   --db $DB                                  # 已就绪：_out\verify\verify.db
python -m creatorops seed   --db $DB --file fixtures\sample_creators.json  # 灌 3 个虚构达人
python -m creatorops list   --db $DB                                  # 表格：fictif.voyage P1 / fictif.bricolage P2 / fictif.repost P3（否决 pure_repost）

python -m creatorops compose --db $DB --handle fictif.voyage --stage first_touch --lang fr --channel dm `
  --var "greeting=Bonjour," --var "evidence=l'idée de votre dernière vidéo" `
  --var "hook=votre façon de raconter les voyages me séduit." --var "ask=un test de nos lunettes en janvier" `
  --archive-dir $AR --out _out\verify\draft.txt
# 期望：路由：first_touch_dm_fr → first_touch.fr.j2 / 没有历史沟通记录（首联） / 已写入 …（draft_id=1） / 校验通过（377 字符）

python -m creatorops send   --db $DB --handle fictif.voyage --stage first_touch --channel dm --draft-id 1
# 期望：已登记 send_id=1（pending，未判定成功）
python -m creatorops verify --db $DB --send-id 1 --ok --evidence "线程 7→8 且正文完整"
# 期望：send_id=1 → sent
python -m creatorops followup --db $DB --within 0
# 期望：没有到期未跟进。
```

其它常用驱动（同一个库）：

```powershell
python -m creatorops measure  --db $DB --handle fictif.voyage --likes "1003,637,794,50,136,23000,297,227,731,400" --followers 61000
python -m creatorops score    --db $DB --handle fictif.voyage --relevance 4 --authenticity 3 --tier-level 3
python -m creatorops export   --db $DB --md
python -m creatorops timeline --db $DB --handle fictif.voyage --archive-dir $AR
python -m creatorops log      --db $DB --handle fictif.voyage --summary "测试记录" --direction out --channel IG --archive-dir $AR
```

可选的两条命令（改到它们时再看）：`discover --seeds @me --candidates cand.json`（批量入池的去重，见 `references/features/discover_and_enrich.md`）、`lark ...`（联网，验证时不要驱动：`lark test` 会请求 Lark 接口）。

## Evidence

一次通过的证明要同时留下**命令输出**和**最终状态**，不能只看一句话：

- 把上面 Drive 整段跑起来的 stdout 存到 `.cursor/skills/verify-creatorops/evidence/<YYYY-MM-DD>.txt`：
  `... 2>&1 | Tee-Object -FilePath .cursor\skills\verify-creatorops\evidence\2026-12-16.txt`
- 关键断言：`compose` 出现 `路由：first_touch_dm_fr` 且 `校验通过`；`send` 返回 `pending`；`verify` 后 `send_id=1 → sent`；`followup` 输出 `没有到期未跟进。`
- 库里的最终状态也查一遍（只读）：
  `python -c "import sqlite3; c=sqlite3.connect('_out/verify/verify.db'); print(c.execute('select id,status from sends').fetchall(), c.execute('select id,route from drafts').fetchall())"`

（草稿文件是否落盘：`_out\verify\draft.txt` 存在且开头是 `Bonjour,`。）

## Cleanup

- 删掉本次验证的临时目录：`Remove-Item -Recurse -Force _out\verify`（只删这一个目录；`_out` 在 `.gitignore` 里，不会进仓库）。
- **不要**删 `.cursor/skills/verify-creatorops/evidence/` —— 证据要留。
- **不要**动 `D:\3-项目\星耀库\邮件整理\creatorops.db` 或仓库根目录的默认 `creatorops.db`。
- 没有后台进程要杀（CLI 一跑就退）；不要用 `Stop-Process` 乱杀。

## Helpers

- `scripts/verify_doctor.py` —— Doctor 段的体检脚本，只读，退出码 0/1。
- `scripts/verify_proof.ps1` —— 把 Drive 整段跑一遍并把输出写进证据文件；在仓库根目录 `pwsh -NoProfile -File scripts\verify_proof.ps1`。
- `fixtures/sample_creators.json` —— 3 个**虚构**达人，任何证据里都只出现虚构数据；真实达人数据一律不进仓库。
- 默认 `--archive-dir` 是仓库里的 `archives/`（**不在 .gitignore 里**），验证时一律传 `--archive-dir $AR` 指到 `_out/verify/archives`。

## Feature map

`references/features/README.md` 是索引，一页一个用户可见功能：`scoring_and_metrics.md`、`compose_drafts.md`、`send_and_verify.md`、`followup.md`、`discover_and_enrich.md`。每个文件回答：有什么子功能 → 用户怎么走到它 → 用 CLI 怎么驱动 → 坑。只验一个功能证明系统能跑；**地图里列到的入口要逐个走**，不能拿一个方便入口糊弄。
