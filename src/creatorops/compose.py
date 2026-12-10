"""起草：Jinja2 渲染 + 硬约束校验。

校验不是风格建议，违规则草稿标 invalid，send 拒绝发送。
品牌相关项（必需片段、身份红线、署名）来自 brand.yaml，不写死在代码里。
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined


def render(template_dir: Path | str, template_name: str, context: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        undefined=StrictUndefined,
        autoescape=False,
        keep_trailing_newline=True,
    )
    return env.get_template(template_name).render(**context).strip() + "\n"


def _expand(text: str, brand: dict) -> str:
    """把 {display} {name} {product} 这类占位符换成品牌值。"""

    mapping = {
        "display": brand.get("display", ""),
        "name": brand.get("name", ""),
        "product": brand.get("product", ""),
    }
    for key, value in mapping.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def validate(
    body: str,
    compose_rules: dict,
    brand: dict | None = None,
    *,
    channel: str = "dm",
    lang: str = "fr",
) -> list[str]:
    """返回违规项列表；空列表 = 通过。"""

    brand = brand or {}
    limits = compose_rules.get("limits", {})
    max_chars = int(
        limits.get("max_chars_email" if channel == "email" else "max_chars_dm", 1000)
    )
    max_q = int(limits.get("max_questions", 1))

    violations: list[str] = []
    text = body.strip()
    low = text.lower()

    if len(text) > max_chars:
        violations.append(f"超长：{len(text)} > {max_chars} 字符（应拆条而不是删内容）")

    questions = text.count("?") + text.count("？")
    if questions > max_q:
        violations.append(f"问句过多：{questions} > {max_q}（一条只问一个问题）")
    if questions == 0 and lang in {"fr", "en"}:
        violations.append("缺少一个收尾提问（首联应只问一个问题）")

    for phrase in compose_rules.get("banned_phrases", []):
        if phrase.lower() in low:
            violations.append(f"命中禁词：{phrase}")

    for frag in brand.get("required_fragments", []):
        needle = _expand(str(frag), brand)
        if needle and needle.lower() not in low:
            violations.append(f"缺少必需表述：{needle}")

    for bad in brand.get("forbidden_identity", []):
        if str(bad).lower() in low:
            violations.append(f"身份红线：{bad}")

    sig = (brand.get("signatures") or {}).get(lang)
    if sig and sig not in text:
        violations.append(f"署名不符：应包含「{sig}」")

    return violations
