"""文风体检（去 AI 味）：只提示，不拦发送。

规则来自三处，全部是「软提示」：
- humanizer 技能的结构性 tell（破折号、三段式、清单化、假升华、机器人残留）；
- 本库 memory/写作风格规则_去AI味.md 的 15 条中文清单；
- 法语/英语 B2B 专用套话（Bien cordialement、n'hésitez pas 等）。

为什么单独一个模块：compose 的硬约束管「能不能发」，这里管「像不像人写的」。
两者分开，才不会因为文风提示挡住一次真实发送。
"""

from __future__ import annotations

import re
from unicodedata import category

EMOJI_RANGES = ((0x1F300, 0x1FAFF), (0x2600, 0x27BF), (0x2B00, 0x2BFF))

# 本地清单 + humanizer §12 的词，按语言分开，避免误伤中文汇报
AI_WORDS = {
    "en": [
        "delve", "crucial", "pivotal", "testament", "underscore", "showcase", "tapestry",
        "intricate", "meticulous", "robust", "landscape", "vibrant", "seamless", "leverage",
        "foster", "elevate", "unlock", "empower", "game-changer", "cutting-edge",
    ],
    "fr": [
        "dans le cadre de", "force est de constater", "je me permets de", "je vous serais reconnaissant",
        "je reste à votre disposition", "n'hésitez pas à", "n’hésitez pas à", "au plaisir de",
        "bien cordialement", "cordialement vôtre", "il est à noter que", "notamment",
        "de manière à", "afin de", "en effet", "par ailleurs", "en outre", "à cet égard",
    ],
    "zh": [
        "赋能", "闭环", "抓手", "对齐", "助力", "值得注意的是", "总的来说", "换句话说",
        "不仅", "更是", "综上所述", "如有任何疑问",
    ],
}

CLOSERS = {
    "en": ["that is the real win", "read that again", "let that sink in", "hope this helps", "overall,", "ultimately,"],
    "fr": ["voilà tout", "en résumé", "pour résumer", "c'est tout", "j'espère que cela aide", "en conclusion"],
    "zh": ["总之", "总而言之", "希望以上", "以上。", "祝好，如有"],
}

NOT_X_BUT_Y = [
    re.compile(r"\bpas\s+(?:seulement\s+|juste\s+|uniquement\s+)?[^.,;]{2,60}?\s*,?\s*mais\s+", re.I),
    re.compile(r"\bce n'est pas\b[^.]{2,60}?,?\s*c'est\b", re.I),
    re.compile(r"\bnot (?:just|only|merely)\b[^.]{2,60}?\bbut\b", re.I),
    re.compile(r"\bit'?s not\b[^.]{2,60}?\bit'?s\b", re.I),
    re.compile(r"不是[^。，]{1,30}[，,]\s*而是"),
    re.compile(r"不仅[^。]{1,40}[，,]\s*(?:更|还)"),
]

HEDGES = ["peut-être", "éventuellement", "dans une certaine mesure", "il se pourrait", "might", "could potentially", "arguably", "可能会", "或许", "在一定程度上"]


def _count_emoji(text: str) -> int:
    n = 0
    for ch in text:
        cp = ord(ch)
        if any(lo <= cp <= hi for lo, hi in EMOJI_RANGES) and category(ch) != "Cf":
            n += 1
    return n


def _sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text.replace("\n", " "))
    parts = re.split(r"(?<=[.!?])\s+|(?<=[。！？])", flat)
    return [p.strip() for p in parts if p.strip()]


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def lint(body: str, *, lang: str = "fr", channel: str = "dm") -> list[str]:
    """返回提示列表；空列表 = 没抓到明显 AI 味。"""

    text = body.strip()
    low = text.lower()
    out: list[str] = []
    paras = _paragraphs(text)
    sents = _sentences(text)

    # 署名行的「Tate — Rokid France」不算破折号滥用
    SIG_LINE = re.compile(r"^\s*[A-Z][\w .'\-]{1,30}\s*[—–]\s*[\w .'\-]{1,40}\s*$")
    body_lines = [ln for ln in text.splitlines() if not SIG_LINE.match(ln)]
    scan = "\n".join(body_lines)
    dashes = scan.count("—") + scan.count("–") + len(re.findall(r"\s--\s", scan))
    if dashes > 1:
        out.append(f"破折号 {dashes} 处（humanizer §8：一段最多一个，多了换句号或逗号）")

    for phrase in AI_WORDS.get(lang, []):
        if phrase in low:
            out.append(f"套话/模型常用词：「{phrase}」")

    for pattern in NOT_X_BUT_Y:
        found = pattern.findall(text)
        if found:
            out.append(f"「不是…而是…」句式 {len(found)} 处（§1：直接说后半句）")
            break

    bullets = [ln for ln in text.splitlines() if re.match(r"^\s*(?:[-*•]|\d+[.)])\s+", ln)]
    if len(bullets) >= 2:
        out.append(f"清单化 {len(bullets)} 条（本地清单第 1 条：私信/首联不列点，改 prose）")

    emoji = _count_emoji(text)
    if emoji > 1:
        out.append(f"emoji {emoji} 个（本地清单第 5 条：0 个，或最多 1 个真情绪处）")

    bangs = text.count("!") + text.count("！")
    if bangs > 1:
        out.append(f"感叹号 {bangs} 个（假热情，§13）")

    long_sents = [s for s in sents if len(s) > 180]
    if long_sents:
        out.append(f"长句 {len(long_sents)} 处超过 180 字符（§6：该断则断）")

    for closer in CLOSERS.get(lang, []):
        if closer in low and paras and closer in paras[-1].lower():
            out.append(f"结尾套话：「{closer}」（本地清单第 6 条：署名即可）")

    hedges = sum(low.count(h) for h in HEDGES)
    if hedges >= 3:
        out.append(f"对冲词 {hedges} 处（§9：过度对冲，改「可以」「我建议」）")

    if len(sents) >= 3:
        openings = [s.split()[0].lower() for s in sents[:6] if s.split()]
        for word in set(openings):
            if openings.count(word) >= 3:
                out.append(f"连续 {openings.count(word)} 句同一开头「{word}」（§7：换主语或合并）")
                break

    questions = text.count("?") + text.count("？")
    if questions > 1:
        out.append(f"问句 {questions} 个（一条只问一个问题）")

    triads = re.search(r"(\b\w+,\s+\w+,\s+(?:and|et)\s+\w+)", text)
    if triads and channel == "dm":
        out.append(f"疑似三段并列：「{triads.group(1)}」（§6：三个真有必要才留）")

    return out
