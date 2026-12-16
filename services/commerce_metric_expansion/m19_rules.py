# -*- coding: utf-8 -*-
"""M19 受控规则模块：获批 rules_v2 的机械编译/匹配（与已批只读 SQL 谓词等价）。

设计纪律（root 冻结语义）：
- 规则文件物理 SHA 固定（2127d8d5…）——装载即校验，不得扩词/改语义；
- require / require_groups（组间 AND·组内 OR）/ exclude（仅本主题域）；
- LOWER 子串；否定例外='não recebi/não funciona' 等本身即 require 信号；
- 评分不参与；未命中=未分类（不等于没有投诉；coverage=规则识别覆盖率非客观投诉率）；
- 与 Temp 研究脚本零依赖（产品化独立实现；等价性由测试与 dry-run 双算核对）。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RULES_PATH = REPO / "config/metrics/m19_complaint_rules_v2.json"
RULES_SHA256_EXPECTED = "2127d8d5a6d0a9893a720a095d1b65bb327496a21e35a7903e510aa2dfee3250"
SOURCE = "rules_v2"


class RulesError(Exception):
    pass


def load_rules(path: Path | None = None) -> dict:
    p = path or RULES_PATH
    if not p.is_file():
        raise RulesError(f"rules_missing:{p}")
    raw = p.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != RULES_SHA256_EXPECTED:
        raise RulesError(f"rules_sha_mismatch:{sha[:16]}…")
    doc = json.loads(raw.decode("utf-8"))
    if doc.get("rules_version") != "m19_complaint_rules_v2":
        raise RulesError("rules_version_unexpected")
    themes = doc.get("themes") or {}
    for theme, spec in themes.items():
        if not isinstance(spec.get("require"), list) or not isinstance(spec.get("exclude"), list):
            raise RulesError(f"rules_shape_illegal:{theme}")
        for g in spec.get("require_groups", []):
            if not isinstance(g, list) or not g:
                raise RulesError(f"rules_group_illegal:{theme}")
    return doc


def match_theme(low_text: str, spec: dict) -> tuple[bool, list[str]]:
    """单主题判定：命中=(任一 require OR require_groups 组共现) AND NOT 任一 exclude；
    返回 (hit, 命中信号)——与已批 SQL 谓词（(require…) OR (groups…) AND NOT (exclude…)）等价。"""
    req_hits = [kw for kw in spec["require"] if kw in low_text]
    groups = spec.get("require_groups") or []
    group_hits: list[str] = []
    grp_ok = bool(groups) and all(
        any(kw in low_text for kw in g) for g in groups)
    if grp_ok:
        for g in groups:
            group_hits.extend(kw for kw in g if kw in low_text)
    if any(kw in low_text for kw in spec["exclude"]):
        return False, []
    hit = bool(req_hits) or grp_ok
    return hit, (sorted(set(req_hits + group_hits)) if hit else [])


def match_all(text: str, rules: dict) -> dict[str, list[str]]:
    """全主题判定：返回 {theme: 命中信号}（多标签并存；未命中主题不出现）。"""
    low = (text or "").lower()
    out: dict[str, list[str]] = {}
    for theme, spec in rules["themes"].items():
        hit, matched = match_theme(low, spec)
        if hit:
            out[theme] = matched
    return out


def sql_predicate(theme: str, rules: dict, alias: str = "r",
                   field: str = "review_comment_message") -> str:
    """与 match_all 等价的 SQL 谓词（LOWER 子串；与已批只读试算 theme_pred 同构）。"""
    spec = rules["themes"][theme]
    col = f"LOWER({alias}.{field})" if alias else f"LOWER({field})"

    def likes(kws):
        return " OR ".join(f"{col} LIKE '%{kw}%'" for kw in kws)

    parts = []
    if spec["require"]:
        parts.append(f"({likes(spec['require'])})")
    if spec.get("require_groups"):
        parts.append("(" + " AND ".join(f"({likes(g)})" for g in spec["require_groups"]) + ")")
    positive = " OR ".join(parts) if parts else "(1 = 0)"
    excl = likes(spec["exclude"]) if spec["exclude"] else "1 = 0"
    return f"(({positive}) AND NOT ({excl}))"


ELIGIBILITY_PREDICATE = ("{a}.score_valid = 1 AND {a}.review_comment_message IS NOT NULL "
                          "AND TRIM({a}.review_comment_message) <> ''")


def eligibility_predicate(alias: str = "r") -> str:
    return ELIGIBILITY_PREDICATE.format(a=alias)
