"""一人一档：读/写达人档案的「沟通时间线」。

设计取舍：
- 档案是 Markdown 表格，人看得懂，也适合 git diff；
- 追加前先查重（同一时间 + 同一摘要不重复写），因为这套流程会被定时任务反复跑；
- 不负责业务判断：只认「时间 / 渠道 / 方向 / 摘要」四列，表头之外的内容原样保留。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

HEADING_KEYS = ("沟通时间线", "时间线", "沟通记录")
DIRECTIONS = {"out": "我方", "in": "对方", "note": "备注"}


def find_archive(archives_dir: Path | str, handle: str) -> Path | None:
    """按 handle 找档案文件：先精确，再忽略大小写，最后比 stem 去空格。"""

    d = Path(archives_dir)
    if not d.exists():
        return None
    direct = d / f"{handle}.md"
    if direct.exists():
        return direct
    target = handle.strip().lstrip("@").lower()
    for p in sorted(d.glob("*.md")):
        if p.stem.lower() == target or p.stem.lower().replace(" ", "") == target.replace(" ", ""):
            return p
    return None


def _section_bounds(lines: list[str]) -> tuple[int, int] | None:
    start = None
    for i, line in enumerate(lines):
        if line.lstrip().startswith("#") and any(k in line for k in HEADING_KEYS):
            start = i
            break
    if start is None:
        return None
    for j in range(start + 1, len(lines)):
        if lines[j].lstrip().startswith("#"):
            return start, j
    return start, len(lines)


def _is_separator(row: str) -> bool:
    cells = [c.strip() for c in row.strip().strip("|").split("|")]
    return bool(cells) and all(set(c) <= set(":- ") for c in cells)


def parse_timeline(text: str) -> list[dict]:
    """取表格行，返回 [{time, channel, direction, summary}]；没有表格就返回空表。"""

    lines = text.splitlines()
    bounds = _section_bounds(lines)
    if not bounds:
        return []
    start, end = bounds
    rows: list[dict] = []
    for line in lines[start + 1 : end]:
        raw = line.strip()
        if not raw.startswith("|") or _is_separator(raw):
            continue
        cells = [c.strip() for c in raw.strip("|").split("|")]
        if len(cells) < 4 or cells[0] in {"时间", ""}:
            continue
        rows.append(
            {"time": cells[0], "channel": cells[1], "direction": cells[2], "summary": "|".join(cells[3:])}
        )
    return rows


def read_recent(archives_dir: Path | str, handle: str, n: int = 3) -> tuple[Path | None, list[dict]]:
    path = find_archive(archives_dir, handle)
    if not path:
        return None, []
    return path, parse_timeline(path.read_text(encoding="utf-8"))[-n:]


def _normalize(at: str | None) -> str:
    if not at:
        return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    cleaned = at.replace("T", " ").strip()
    return cleaned[:16]


def append_row(
    archives_dir: Path | str,
    handle: str,
    *,
    summary: str,
    channel: str = "IG",
    direction: str = "out",
    at: str | None = None,
) -> tuple[Path, bool]:
    """追加一行到「沟通时间线」，返回 (档案路径, 是否真的写入)。

    档案不存在时报 FileNotFoundError，由调用方决定要不要建档。
    """

    path = find_archive(archives_dir, handle)
    if not path:
        raise FileNotFoundError(f"找不到 @{handle} 的档案（目录：{archives_dir}）")

    stamp = _normalize(at)
    arrow = DIRECTIONS.get(direction, DIRECTIONS["out"])
    text = path.read_text(encoding="utf-8")
    for row in parse_timeline(text):
        if row["time"] == stamp and row["summary"].strip() == summary.strip():
            return path, False

    lines = text.rstrip("\n").splitlines()
    new_row = f"| {stamp} | {channel} | {arrow} | {summary.replace('|', '/')} |"
    bounds = _section_bounds(lines)

    if not bounds:
        lines += ["", "## 沟通时间线", "", "| 时间 | 渠道 | 方向 | 内容摘要 |", "|:--|:--|:--|:--|", new_row]
    else:
        start, end = bounds
        last_row = None
        for i in range(start + 1, end):
            raw = lines[i].strip()
            if raw.startswith("|") and not _is_separator(raw):
                last_row = i
        if last_row is None:
            insert_at = start + 1
            lines[insert_at:insert_at] = ["", "| 时间 | 渠道 | 方向 | 内容摘要 |", "|:--|:--|:--|:--|", new_row]
        else:
            lines.insert(last_row + 1, new_row)

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, True
