# -*- coding: utf-8 -*-
"""U1-04 回复装配与校验（所有权：services/unified_response.py，新文件）。

- 核心报告数字区由本模块从 FactRef 校验结果 + 真实磁盘报告值**直接生成**
  （数值逐字来自已验证报告字段），主 Agent 文本只能进导读/串联解释/背景段；
- 发布前强制过 unified_fact_guard：任一核心 FactRef 校验失败 → 该数字不出现；
- 主文扫描：①未授权数字（指标关键词邻接的小数/大数不在已验证值集合内 → 拒，
  防改写核心口径/数值）②因果动词断言无因果证据支撑 → 拒（背景相关性伪装因果）；
- 状态机：published（全部校验通过）/ partial_failure（混合请求部分失败——如实
  分列可用部分，严禁包装全成功）/ verification_failed（核心数字校验失败——
  数字区为空，绝不以网络数填补）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from unified_fact_guard import (FactRef, VerifyResult, check_claim_type,
                                 classify_era, verify_fact)

# 主文中允许的因果断言词（出现即要求因果证据支撑）
_CAUSAL_RE = re.compile(r"导致|造成了|归因于|由于.{0,24}(使得|因而)|因为.{0,24}所以")
# 指标语义关键词（邻接数字视为核心数值改写企图）
_METRIC_WORD_RE = re.compile(
    r"金额|订单数|客单价|差评率|环比|收入|销售额|revenue|orders|AOV|aov|"
    "bad_review|late_rate|coverage")
_NUMBER_RE = re.compile(r"-?\d+\.\d+|-?\d{4,}")


@dataclass
class PartResult:
    part_id: str
    kind: str                      # commerce_numbers | kb | web | narrative
    ok: bool
    status_code: str = "OK"
    detail: str = ""
    payload: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"part_id": self.part_id, "kind": self.kind, "ok": self.ok,
                 "status_code": self.status_code, "detail": self.detail[:220],
                 "payload": self.payload}


def _scan_main_text(text: str, verified_values: set[str],
                     evidence: list[dict]) -> list[dict]:
    """主 Agent 文本越界扫描（改写企图/伪装因果）。"""
    problems: list[dict] = []
    # ① 未授权数字：指标关键词邻接的数值不在已验证值集合 → 拒
    for m in _NUMBER_RE.finditer(text):
        start = max(0, m.start() - 24)
        window = text[start:m.end() + 24]
        if _METRIC_WORD_RE.search(window) and m.group(0) not in verified_values:
            # 整数年份/序号例外：4 位且被「年」跟随的年份不算
            if re.fullmatch(r"20\d{2}", m.group(0)) and \
                    text[m.end():m.end() + 1] == "年":
                continue
            problems.append({"code": "UNAUTHORIZED_NUMBER_IN_NARRATIVE",
                              "token": m.group(0), "context": window[:80]})
    # ② 伪装因果：因果断言需因果证据
    if _CAUSAL_RE.search(text):
        chk = check_claim_type("causal_conclusion", evidence)
        if not chk["ok"]:
            problems.append({"code": chk["code"], "detail": chk["detail"],
                              "trigger": _CAUSAL_RE.search(text).group(0)})
    return problems


def compose_response(*, request_id: str, core_factrefs: list[FactRef],
                     main_sections: dict, evidence: list[dict] | None = None,
                     mixed_parts: list[dict] | None = None,
                     authorized_values: set[str] | None = None,
                     numeric_expected: bool = False) -> dict:
    """装配最终回复（发布前强制守卫）。

    core_factrefs：核心数字区唯一来源（逐条过 fact_guard；失败者不得出现）。
    main_sections：{"intro":…,"narrative":…,"background":…}（主 Agent 只写这些）。
    evidence：KB/网页证据记录（fact_guard.save_*_evidence 产物）。
    mixed_parts：混合请求分部声明 [{"part_id","kind","required","evidence_ok"?}]。
    authorized_values（U1-07 用户方案 A 授权）：仅并入叙述扫描授权集——来自真实
    fetch 证据的确定性摘录数字；核心数字区纪律不变（数字区仍只由 FactRef 生成）。
    numeric_expected（U2-02 root 五路径授权）：数值型 commerce 报告面（monthly
    executions 存在且 summary 已验证）必须产出≥1条通过校验的核心行——提取失败/零
    核心行时 status=verification_failed，绝不允许空数字 published；纯
    knowledge/research/澄清面（无 numeric commerce summary）不受影响。"""
    evidence = list(evidence or [])
    parts: list[PartResult] = []
    verified_rows: list[dict] = []
    verified_values: set[str] = set()

    # ① 核心数字：逐条守卫
    for i, ref in enumerate(core_factrefs):
        vr: VerifyResult = verify_fact(ref)
        if vr.ok:
            verified_rows.append({"metric_id": ref.metric_id, "value": ref.value,
                                   "unit": ref.unit, "period": ref.period,
                                   "filters": ref.filters,
                                   "category": getattr(ref, "category", ""),
                                   "source_field": ref.source_field,
                                   "child_task_id": ref.child_task_id,
                                   "report_sha": ref.report_sha,
                                   "verification": vr.as_dict()})
            verified_values.add(ref.value)
            verified_values.add(str(vr.located_value))
            parts.append(PartResult(f"fact_{i}", "commerce_numbers", True,
                                     payload=vr.as_dict()))
        else:
            parts.append(PartResult(f"fact_{i}", "commerce_numbers", False,
                                     status_code=vr.code, detail=vr.detail,
                                     payload=vr.as_dict()))

    # ② 主文越界扫描（authorized_values 仅并入叙述授权集；核心区纪律不变）
    narrative_allowed = verified_values | {str(v) for v in (authorized_values or set())}
    joined_text = "\n".join(str(v) for v in (main_sections or {}).values())
    for p in _scan_main_text(joined_text, narrative_allowed, evidence):
        parts.append(PartResult("narrative_scan", "narrative", False,
                                 status_code=p["code"],
                                 detail=str(p.get("detail") or p.get("context") or ""),
                                 payload=p))

    # ③ 证据 era 分类（如实标注；不可判定=unknown）
    for e in evidence:
        e.setdefault("era", classify_era(e) if e.get("kind") == "web" else None)

    # ④ 混合请求分部
    failed_required = [p for p in parts if not p.ok]
    severity = {"published": 0, "partial_failure": 1, "verification_failed": 2}
    status = "published"
    available_parts: list[str] = []
    if mixed_parts:
        facts_all_ok = all(p.ok for p in parts if p.kind == "commerce_numbers") \
            if any(p.kind == "commerce_numbers" for p in parts) else False
        for mp in mixed_parts:
            pid = mp["part_id"]
            kind = mp.get("kind")
            if kind == "commerce_numbers":
                ok = facts_all_ok          # commerce 分部可用=核心事实全部校验通过
            else:
                ok = bool(mp.get("evidence_ok", True))
            if ok:
                available_parts.append(pid)
            parts.append(PartResult(pid, kind or "mixed_part", ok,
                                     status_code="OK" if ok else "PART_FAILED",
                                     detail=mp.get("fail_reason", "")))
        if len(available_parts) < len(mixed_parts):
            status = "partial_failure"
    if failed_required and not verified_rows and not mixed_parts:
        status = "verification_failed"
    elif failed_required and mixed_parts is None and verified_rows:
        status = "partial_failure"
    # U2-02：数值型 commerce 报告面提取失败/零核心行 → 显式 verification_failed
    #（绝不空数字 published）；非数值面（knowledge/research/澄清）不进此分支。
    if numeric_expected and not verified_rows and not mixed_parts \
            and status == "published":
        status = "verification_failed"
    # 主文越界（改写企图/伪装因果）与核心数字校验失败 = 硬失败（最高severity，不可被覆盖）
    if any(p.ok is False and p.kind == "narrative" for p in parts):
        status = "verification_failed"

    # ⑤ 数字区：仅由已验证值生成（主文永不进入数字区）
    numbers_region = {"source": "verified_commerce_reports",
                       "rows": verified_rows,
                       "note": "数值逐字来自 FactRef 校验通过的真实磁盘报告字段"
                               "（含 SHA/child_task_id/source_field 定位）；"
                               "主 Agent 文本不含于本区"}
    if status == "verification_failed":
        numbers_region["rows"] = []
        numbers_region["note"] += "；核心数字校验失败——数字区置空，绝不以网络/背景数填补"

    sections = {"core_numbers": numbers_region,
                 "main_agent_text": {k: str(v) for k, v in (main_sections or {}).items()},
                 "evidence": evidence}
    return {"request_id": request_id, "status": status,
             "available_parts": available_parts,
             "unavailable": [p.as_dict() for p in parts if not p.ok],
             "sections": sections,
             "parts": [p.as_dict() for p in parts]}


def verify_response(response: dict) -> dict:
    """发布前复验（终检）：status 与 parts 一致性 + 数字区行全部携带校验通过记录。"""
    problems = []
    if response["status"] in ("verification_failed",) and \
            response["sections"]["core_numbers"]["rows"]:
        problems.append("verification_failed 但数字区非空（违反失败语义）")
    for row in response["sections"]["core_numbers"]["rows"]:
        if not row.get("verification", {}).get("ok"):
            problems.append(f"数字区存在未通过校验的行: {row.get('metric_id')}")
    if response["status"] == "published" and \
            any(p["ok"] is False for p in response["parts"]):
        problems.append("published 但存在失败分部（包装全成功违规）")
    return {"ok": not problems, "problems": problems}
