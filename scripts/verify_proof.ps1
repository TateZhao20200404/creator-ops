# creator-ops 端到端验证证明脚本（只碰隔离临时库）
# 用法：在仓库根目录执行  pwsh scripts\verify_proof.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:PYTHONPATH = "src"; $env:PYTHONIOENCODING = "utf-8"

$DB = "_out\verify\verify.db"
$AR = "_out\verify\archives"
$EV = ".cursor\skills\verify-creatorops\evidence\2026-12-16.txt"
$DRAFT = "_out\verify\draft.txt"

Remove-Item -Recurse -Force _out\verify -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path _out\verify, (Split-Path -Parent $EV) | Out-Null
"== creator-ops verification evidence ==" | Set-Content $EV -Encoding UTF8

function Step([string]$label, [scriptblock]$block) {
    "" | Add-Content $EV
    "> $label" | Add-Content $EV
    $out = & $block 2>&1 | Out-String
    $out.TrimEnd() | Add-Content $EV
    $out.TrimEnd()
}

Step "python scripts/verify_doctor.py"              { python scripts/verify_doctor.py }
Step "init"                                          { python -m creatorops init --db $DB }
Step "seed"                                          { python -m creatorops seed --db $DB --file fixtures\sample_creators.json }
Step "list"                                          { python -m creatorops list --db $DB }
Step "compose"                                       { python -m creatorops compose --db $DB --handle fictif.voyage --stage first_touch --lang fr --channel dm --var "greeting=Bonjour," --var "evidence=l'idée de votre dernière vidéo" --var "hook=votre façon de raconter les voyages me séduit." --var "ask=un test de nos lunettes en janvier" --archive-dir $AR --out $DRAFT }
Step "send"                                          { python -m creatorops send --db $DB --handle fictif.voyage --stage first_touch --channel dm --draft-id 1 }
Step "verify"                                        { python -m creatorops verify --db $DB --send-id 1 --ok --evidence "线程 7→8 且正文完整" }
Step "followup"                                      { python -m creatorops followup --db $DB --within 0 }

"" | Add-Content $EV
"== db state ==" | Add-Content $EV
$dbout = & python -c "import sqlite3;c=sqlite3.connect(r'$DB');print('sends',c.execute('select id,stage,receipt from sends').fetchall());print('drafts',c.execute('select id,template_id from drafts').fetchall())" 2>&1 | Out-String
$dbout.TrimEnd() | Add-Content $EV
$dbout.TrimEnd()

"" | Add-Content $EV
"== draft file ==" | Add-Content $EV
if (Test-Path $DRAFT) { (Get-Content $DRAFT -Raw -Encoding UTF8) | Add-Content $EV; "draft exists: $((Get-Item $DRAFT).Length) bytes" } else { "draft file MISSING" }
