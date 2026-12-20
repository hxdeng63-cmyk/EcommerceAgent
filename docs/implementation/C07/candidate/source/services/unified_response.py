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
                     numeric_expected: bool = False,
                     deterministic_summary: bool = False,
                     delivery: dict | None = None) -> dict:
    """装配最终回复（发布前强制守卫）。

    core_factrefs：核心数字区唯一来源（逐条过 fact_guard；失败者不得出现）。
    main_sections：{"intro":…,"narrative":…,"background":…}（主 Agent 只写这些）。
    evidence：KB/网页证据记录（fact_guard.save_*_evidence 产物）。
    mixed_parts：混合请求分部声明 [{"part_id","kind","required","evidence_ok"?}]。
    authorized_values（U1-07 用户方案 A 授权）：仅并入叙述扫描授权集——来自真实
    fetch 证据的确定性摘录数字；核心数字区纪律不变（数字区仍只由 FactRef 生成）。
    deterministic_summary（U3-03）：True 时主答复=由已验证行/状态/分部结果确定性生成
    的交付摘要；模型转述只作诊断草稿（main_agent_text.model_narrative_draft，不发布、
    不进入主文扫描）。摘要文本本身仍过主文越界扫描（数字须在已验证值集合内）。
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
                                   "verification": vr.as_dict(),
                                   "component": getattr(ref, "component", "")})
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
    if deterministic_summary:
        # U3-03：先按事实/分部得出暂定状态与摘要，再对「导读+摘要」做越界扫描
        _pre_status = "published"
        _need = [p for p in parts if not p.ok]
        if _need and not verified_rows and not mixed_parts:
            _pre_status = "verification_failed"
        elif _need and mixed_parts is None and verified_rows:
            _pre_status = "partial_failure"
        _d = dict(delivery or {})
        _summary0 = delivery_summary(
            [] if _pre_status == "verification_failed" else verified_rows,
            status=_pre_status, unavailable=[p.as_dict() for p in _need],
            task_state=_d.get("task_state"), has_sources=bool(_d.get("has_sources")),
            sources_failed=bool(_d.get("sources_failed")))
        scan_sections = {k: v for k, v in (main_sections or {}).items() if k != "narrative"}
        scan_sections["narrative"] = _summary0
        joined_text = "\n".join(str(v) for v in scan_sections.values())
    else:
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

    main_text = {k: str(v) for k, v in (main_sections or {}).items()}
    delivery_applied = False
    if deterministic_summary:
        # 终态可能因摘要越界扫描变为 verification_failed：按终态重生摘要（不发布数字）
        final_rows = [] if status == "verification_failed" else verified_rows
        final_summary = delivery_summary(
            final_rows, status=status,
            unavailable=[p.as_dict() for p in parts if not p.ok],
            task_state=(delivery or {}).get("task_state"),
            has_sources=bool((delivery or {}).get("has_sources")),
            sources_failed=bool((delivery or {}).get("sources_failed")))
        main_text = {"intro": main_text.get("intro", ""),
                     "narrative": final_summary, "background": "",
                     "model_narrative_draft": str((main_sections or {}).get("narrative") or "")}
        delivery_applied = True
    sections = {"core_numbers": numbers_region, "main_agent_text": main_text,
                  "evidence": evidence}
    out = {"request_id": request_id, "status": status,
             "available_parts": available_parts,
             "unavailable": [p.as_dict() for p in parts if not p.ok],
             "sections": sections,
              "parts": [p.as_dict() for p in parts]}
    if delivery_applied:
        out["delivery_summary_applied"] = True
    return out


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


# ---------------------------------------------------------------------------
# U3-03（RT-03/RT-10）：确定性交付摘要——只由已通过 guard 的结构化数字、真实任务
# 状态与分部结果生成；模型转述仅作诊断草稿保留，不再作为主答复发布。
# 摘要中的数字全部来自已验证值（不扩大数字白名单）；任一失败/部分/守卫失败如实反映。
# ---------------------------------------------------------------------------
DELIVERY_LABELS = {
    "m01_monthly_goods_revenue_delivered_brl": "商品销售额（已送达）",
    "m02_valid_delivered_orders": "有效已送达订单数",
    "m04_avg_order_value_delivered_brl": "客单价",
    "m10_sales_mom_pct_goods_revenue": "商品销售额环比",
    "m13_delivery_late_rate_naturaldays": "配送超时率（M13，按自然日）",
    "m16_order_bad_review_rate": "订单差评率（M16）",
    "cohort_delivered_valid_orders": "已送达订单样本（品类并集去重）",
    "rated_orders": "有评分订单数",
    "unrated_orders": "无评分订单数",
}
_UNIT_SUFFIX = {"count": " 单", "单": " 单", "BRL": " BRL", "BRL/订单": " BRL/订单",
                "BRL/单": " BRL/单", "ratio": "", "share": "", "%": "%", "pp": " 个百分点"}


def _cn_period(period: str) -> str:
    if not period or period == "full_period":
        return "全期"
    if len(period) == 7 and period[4] == "-":
        return f"{period[:4]}年{int(period[5:7])}月"
    if period.startswith("window["):
        return "半开日期窗口（见结构化字段）"
    return "见结构化字段"


_ANALYSIS_ID_PREFIXES = ("rfm_", "abc_", "cohort_", "logistics_", "anomaly_", "sales_")


def _cn_date(v) -> str:
    """YYYY-MM-DD → YYYY年MM月DD日；YYYY-MM → YYYY年MM月（与旧交付行 _cn_period 同一纪年写法；
    主文越界扫描对「20xx年」年份豁免，日期不会被当成改写数字）。"""
    s = str(v)
    if re.fullmatch(r"20\d{2}-\d{2}-\d{2}", s):
        return f"{s[:4]}年{s[5:7]}月{s[8:10]}日"
    if re.fullmatch(r"20\d{2}-\d{2}", s):
        return f"{s[:4]}年{s[5:7]}月"
    return "?" if v is None else s


def _analysis_delivery_line(row: dict, catalog: dict):
    """M6-B5（候选）：analysis_surface_v1. 事实的交付行——真实工具名、参数、半开窗口/as_of、
    分母（rated_orders/cohort_size）与可判定性（探索性/低样本/基线不足/空样本）；相关非因果，不编造结论。
    metric_id 不在 analysis 目录时返回 None（旧交付行零改动）。"""
    spec = catalog.get(row.get("metric_id") or "")
    if spec is None:
        return None
    f = row.get("filters") or {}
    tool = f.get("tool") or spec["tool"]
    label = f"{spec['label']}（{tool}）"
    scope = []
    cat = row.get("category") or ""
    if cat:
        scope.append(f"分组 {cat}")
    w = f.get("window") or {}
    p = f.get("params") or {}

    def _fmt(v):
        if isinstance(v, (list, tuple)):
            return "、".join(_cn_date(x) for x in v)
        return _cn_date(v)

    if tool == "customer_cohort_retention":
        scope.append(f"同期群 [{_fmt(w.get('cohort_start'))},{_fmt(w.get('cohort_end'))}) 月初对齐；观察截止 as_of={_fmt(w.get('end_exclusive'))}")
        scope.append(f"活动口径 {_fmt(p.get('activity'))}；相对月上限 {_fmt(p.get('max_relative_month'))}（右删失）")
    elif tool == "anomaly_scan":
        scope.append(f"目标月 {_fmt(w.get('target_month'))}；序列窗口 [{_fmt(w.get('requested_start'))},{_fmt(w.get('end_exclusive'))})")
        scope.append(f"基线月 {_fmt(f.get('baseline_months'))}；k={_fmt(p.get('k'))}（观测关联，非因果）")
    elif tool == "sales_decomp":
        pa, pb = w.get("period_a") or {}, w.get("period_b") or {}
        scope.append(f"A 期 [{_fmt(pa.get('start'))},{_fmt(pa.get('end_exclusive'))}) vs B 期 [{_fmt(pb.get('start'))},{_fmt(pb.get('end_exclusive'))})；观察截止 as_of={_fmt(w.get('end_exclusive'))}")
        scope.append("顺序量价分解（观测关联，非因果）")
    else:
        scope.append(f"窗口 [{_fmt(w.get('requested_start'))},{_fmt(w.get('end_exclusive'))})，观察截止 as_of={_fmt(w.get('end_exclusive'))}")
        extra = {k: v for k, v in p.items() if k not in ("start", "as_of")}
        if extra:
            scope.append("参数 " + "，".join(f"{k}={_fmt(v)}" for k, v in extra.items()))
    if f.get("denominator") is not None:
        scope.append(f"分母 {f['denominator']} 单")
    if f.get("orders_total") is not None:
        scope.append(f"样本订单 {f['orders_total']} 单")
    flags = []
    if f.get("exploratory"):
        flags.append("探索性：低样本/基线不足，不可判定，不作结论")
    unit = row.get("unit") or ""
    line = f"- {label}（{'；'.join(scope)}）：{row.get('value')}{_UNIT_SUFFIX.get(unit, '')}"
    if flags:
        line += f"【{'；'.join(flags)}】"
    return line


def delivery_line(row: dict) -> str:
    mid = row.get("metric_id") or ""
    if str(mid).startswith(_ANALYSIS_ID_PREFIXES):
        try:
            from unified_analysis_projection import CATALOG as _A_CATALOG  # 延迟导入：仅 analysis 事实触发
        except Exception:  # noqa: BLE001 — 目录不可用→按旧格式（metric_id 原样）
            _A_CATALOG = {}
        _a_line = _analysis_delivery_line(row, _A_CATALOG)
        if _a_line is not None:
            return _a_line
    comp = (row.get("component") or "").strip()
    unit = row.get("unit") or ""
    if mid == "m11_category_sales_contribution":
        label = "品类销售贡献占比" if unit in ("ratio", "share", "%") else "品类销售额"
    elif mid == "m13_delivery_late_rate_naturaldays" and comp == "numerator":
        label = "配送超时订单数（M13 分子）"
    elif mid == "m13_delivery_late_rate_naturaldays" and comp == "denominator":
        label = "有效配送日期订单数（M13 分母；非评分订单）"
    elif mid == "m16_order_bad_review_rate" and comp == "numerator":
        label = "差评订单数（D04 评分 1–2，M16 分子）"
    elif mid == "m16_order_bad_review_rate" and comp == "denominator":
        label = "有评分订单数（M16 分母）"
    else:
        label = DELIVERY_LABELS.get(mid, mid)
    scope = []
    if row.get("category"):
        scope.append(f"品类 {row['category']}")
    f = row.get("filters") or {}
    if f.get("categories"):
        scope.append("品类集合 " + "+".join(f["categories"]))
    if f.get("states"):
        scope.append("州 " + ",".join(f["states"]))
    if f.get("window"):
        scope.append("半开日期窗口")
    scope.append("时期 " + _cn_period(row.get("period") or ""))
    return f"- {label}（{'；'.join(scope)}）：{row.get('value')}{_UNIT_SUFFIX.get(unit, '')}"


def knowledge_section(kd: dict | None) -> tuple:
    """U3-04（actual12）：由本轮知识子层真实 kb_result 确定性生成「知识口径」段。
    只发布可信返回字段（entry_id/title/正文片段/kb_version/dataset/data_version）；
    截断如实标注；知识定义与平台经营数字分开陈述。失败/缺失返回 (说明行, False)。"""
    if not kd:
        return "", False
    if not kd.get("ok"):
        why = {"knowledge_subagent_failed": "知识子层调用失败",
               "kb_result_missing_from_turn": "本轮未捕获到知识子层的结构化返回",
               "no_entries_returned": "知识检索无命中条目",
               "kb_version_untrusted": "知识库版本字段缺失或不一致，条目不可信"}.get(
            kd.get("reason"), "知识分部不可用")
        ver = f"（kb_version={kd.get('kb_version')}）" if kd.get("kb_version") else ""
        return (f"知识口径分部未交付——知识库（KB）不可用：{why}{ver}。已路由到 "
                f"business_knowledge_agent，但无可信条目；不以上述经营数字的成功代替知识交付，"
                f"也不以模型文本冒充知识库口径。"), False
    lines = [f"【知识口径（来自本轮 business_knowledge_agent 的真实检索结果）】",
             f"- 知识库版本：{kd.get('kb_version')}｜数据集：{kd.get('dataset_id')}"
             f"｜数据版本：{kd.get('data_version')}｜条目 {len(kd.get('entries') or [])} 条"
             + (f"（共 {kd.get('entries_total')} 条，显示前 {len(kd.get('entries') or [])}）"
                if (kd.get("entries_total") or 0) > len(kd.get("entries") or []) else "")]
    for e in (kd.get("entries") or [])[:12]:
        frag = str(e.get("text") or "").replace("\n", " ").strip()
        trunc = "…（正文已截断）" if e.get("text_truncated") else ""
        lines.append(f"- [{e.get('entry_id')}] {e.get('title')}（{e.get('ktype')}）：{frag}{trunc}")
    lines.append("- 说明：以上为业务口径的语义解释（知识仅为参考）；平台经营数值以上方已验证数字为准。")
    return "\n".join(lines), True


def delivery_summary(rows: list, *, status: str, unavailable: list, task_state=None,
                     has_sources: bool = False, sources_failed: bool = False) -> str:
    if status == "published" and rows:
        head = "【已交付】经营分析报告已完成，下列数字全部通过数值与来源校验。"
    elif status == "partial_failure":
        head = "【部分交付】下列为已通过校验的经营数字；未交付或未通过的部分见末尾，不代表全部完成。"
    elif status == "verification_failed":
        head = "【未发布数字】核心数字校验未通过，本轮不发布经营数字。"
    else:
        head = "【已收口】本轮没有可发布的已验证经营数字。"
    lines = [head]
    if task_state and task_state not in ("succeeded", None):
        lines.append(f"经营分析子任务状态：{task_state}。")
    if rows:
        lines.append("已验证经营数字（逐项来自真实报告字段）：")
        lines.extend(delivery_line(r) for r in rows[:40])
    if has_sources or sources_failed:
        if sources_failed:
            lines.append("背景与研究来源：部分分部未交付可核来源（见分部结果），不作背景结论。")
        else:
            # U3-03 候选3：总引导不统称「已核/同期」；时效与性质见各条目标注
            lines.append("背景与研究来源：见下方研究事实段与文末来源引用（研究子层交付；"
                         "与经营数字相互独立，是否同期及时效见各条目标注，不作因果结论）。")
    if unavailable:
        lines.append("未交付/未通过部分：")
        for u in unavailable[:12]:
            if isinstance(u, dict) and u.get("kind") == "narrative":
                continue
            code = (u or {}).get("status_code") if isinstance(u, dict) else None
            kind = (u or {}).get("kind") if isinstance(u, dict) else None
            lines.append(f"- {kind or 'part'}（{code or 'FAILED'}）")
    return "\n".join(lines)
