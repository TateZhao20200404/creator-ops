"""一人一档：时间线解析、追加、幂等、缺段落时自建。"""

from __future__ import annotations

import pytest

from creatorops import journal

ARCHIVE = """# @demo 档案

## 1. 基本信息

| 字段 | 值 |
|:--|:--|
| 国家 | 法国 |

## 2. 沟通时间线

| 时间 | 渠道 | 方向 | 内容摘要 |
|:--|:--|:--|:--|
| 2026-12-09 19:52 | IG | 我方 | 首联已发，只问档期 |
| 2026-12-10 08:00 | IG | 对方 | 回：一月可以 |

## 3. 下一步

- 等报价
"""


def _write(tmp_path, name="demo.md", text=ARCHIVE):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_parse_timeline(tmp_path):
    p = _write(tmp_path)
    rows = journal.parse_timeline(p.read_text(encoding="utf-8"))
    assert len(rows) == 2
    assert rows[0]["time"] == "2026-12-09 19:52"
    assert rows[1]["direction"] == "对方"
    assert "一月" in rows[1]["summary"]


def test_find_archive_case_insensitive(tmp_path):
    # Windows 文件系统本身不区分大小写，比 stem 而不是比文件名
    _write(tmp_path, "Demo.md")
    found = journal.find_archive(tmp_path, "demo")
    assert found is not None and found.stem.lower() == "demo"


def test_find_archive_missing(tmp_path):
    assert journal.find_archive(tmp_path, "ghost") is None


def test_read_recent_returns_tail(tmp_path):
    _write(tmp_path)
    path, rows = journal.read_recent(tmp_path, "demo", 1)
    assert path is not None and len(rows) == 1 and "一月" in rows[0]["summary"]


def test_append_row_writes_and_is_idempotent(tmp_path):
    p = _write(tmp_path)
    path, added = journal.append_row(
        tmp_path, "demo", summary="催一次档期", channel="IG", direction="out", at="2026-12-13 10:00"
    )
    assert added is True
    rows = journal.parse_timeline(p.read_text(encoding="utf-8"))
    assert rows[-1]["time"] == "2026-12-13 10:00"
    assert rows[-1]["summary"] == "催一次档期"
    # 同样一行再写一次，不重复
    _, added2 = journal.append_row(
        tmp_path, "demo", summary="催一次档期", channel="IG", direction="out", at="2026-12-13 10:00"
    )
    assert added2 is False
    assert len(journal.parse_timeline(p.read_text(encoding="utf-8"))) == 3


def test_append_keeps_following_sections(tmp_path):
    p = _write(tmp_path)
    journal.append_row(tmp_path, "demo", summary="张冠李戴测试", at="2026-12-14 09:00")
    text = p.read_text(encoding="utf-8")
    assert "## 3. 下一步" in text
    assert text.index("张冠李戴测试") < text.index("## 3. 下一步")


def test_append_creates_section_when_missing(tmp_path):
    p = tmp_path / "bare.md"
    p.write_text("# @bare\n\n没有表格。\n", encoding="utf-8")
    journal.append_row(tmp_path, "bare", summary="首联", at="2026-12-10 12:00")
    text = p.read_text(encoding="utf-8")
    assert "## 沟通时间线" in text
    assert journal.parse_timeline(text)[0]["summary"] == "首联"


def test_append_missing_archive_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        journal.append_row(tmp_path, "ghost", summary="x")


def test_direction_maps_to_chinese(tmp_path):
    p = _write(tmp_path)
    journal.append_row(tmp_path, "demo", summary="备注行", direction="note", at="2026-12-15 09:00")
    rows = journal.parse_timeline(p.read_text(encoding="utf-8"))
    assert rows[-1]["direction"] == "备注"
