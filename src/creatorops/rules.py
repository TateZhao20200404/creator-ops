"""规则引擎：读 rules/*.yaml，给达人对档。

设计原则：
- 规则是配置，不是代码里的 if；
- 定档按「得分率」，加维度不改变历史口径的可比性；
- 证据缺失记 0 并进 missing，绝不补猜；
- 一票否决优先于分数。
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import yaml

DIM_KEYS = ("relevance", "authenticity", "audience", "price_band", "health", "tier_level")


def load_yaml(path: Path | str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_brand(rules_dir: Path | str) -> dict:
    """读品牌配置；没有 brand.yaml 就退回 brand.example.yaml 并给出提示。"""

    d = Path(rules_dir)
    for name in ("brand.yaml", "brand.example.yaml"):
        p = d / name
        if p.exists():
            return load_yaml(p)["brand"]
    return {}


def load_playbook(rules_dir: Path | str) -> dict:
    """话术路由表；没有 playbook.yaml 时返回空表（compose 退回按文件名拼）。"""

    p = Path(rules_dir) / "playbook.yaml"
    if not p.exists():
        return {"version": 0, "routes": [], "repeat_guard": False}
    return load_yaml(p)


def load_rules(rules_dir: Path | str) -> dict:
    d = Path(rules_dir)
    return {
        "scoring": load_yaml(d / "scoring.yaml"),
        "compose": load_yaml(d / "compose.yaml"),
        "brand": load_brand(d),
        "playbook": load_playbook(d),
    }


def max_total(scoring: dict) -> int:
    return sum(int(v["max"]) for v in scoring["dimensions"].values())


def tier_for(ratio: float, bands: Iterable[dict]) -> str:
    for band in bands:
        if ratio >= float(band["min_ratio"]):
            return str(band["tier"])
    return "P3"


def score(
    dims: dict[str, int | None],
    rules: dict,
    *,
    veto: Iterable[str] = (),
    escalate: Iterable[str] = (),
) -> dict:
    """返回 {total, max_total, ratio, tier, dims, missing, veto, escalate, reasons}。"""

    scoring = rules["scoring"]
    maxes = {k: int(v["max"]) for k, v in scoring["dimensions"].items()}
    caps = max_total(scoring)
    known_veto = {v["id"] for v in scoring.get("veto", [])}
    known_esc = {v["id"] for v in scoring.get("escalate", [])}

    veto_list = [v for v in veto if v]
    unknown_veto = [v for v in veto_list if v not in known_veto]
    if unknown_veto:
        raise ValueError(f"未知的一票否决 id：{unknown_veto}（可选：{sorted(known_veto)}）")

    esc_list = [e for e in escalate if e]
    unknown_esc = [e for e in esc_list if e not in known_esc]
    if unknown_esc:
        raise ValueError(f"未知的升级 id：{unknown_esc}（可选：{sorted(known_esc)}）")

    clean: dict[str, int] = {}
    missing: list[str] = []
    for key in DIM_KEYS:
        if key not in maxes:
            continue
        raw = dims.get(key)
        if raw is None:
            clean[key] = 0
            missing.append(key)
            continue
        cap = maxes[key]
        if not 0 <= int(raw) <= cap:
            raise ValueError(f"{key} 取值 {raw} 超出 0..{cap}")
        clean[key] = int(raw)

    total = sum(clean.values())
    ratio = round(total / caps, 4) if caps else 0.0
    tier = tier_for(ratio, scoring["bands"])
    reasons: list[str] = []

    if veto_list:
        tier = "P3"
        reasons.append("一票否决：直接 P3，不进核实队列")
    elif esc_list and tier == "P2":
        tier = "P1"
        reasons.append(f"一票升级：{esc_list} → 至少 P1")
    if missing:
        reasons.append(f"证据缺失按 0 分计：{missing}")

    return {
        "total": total,
        "max_total": caps,
        "ratio": ratio,
        "tier": tier,
        "dims": clean,
        "missing": missing,
        "veto": veto_list,
        "escalate": esc_list,
        "reasons": reasons,
    }
