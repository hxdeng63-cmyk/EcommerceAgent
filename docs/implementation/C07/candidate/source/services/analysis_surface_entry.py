# -*- coding: utf-8 -*-
"""M6-B5（R2 候选，仅本工作目录）：八分析工具接统一对话的入口契约 / 确定性 planner / 图 / fns 装配。

范围与纪律（候选，未晋升；默认不激活）：
- 复用 services/analysis_surface.run_tool 与 SPECS（不改八工具、不改 SQL）；参数只来自 SPECS 白名单；
- 复用 agent.commerce.graph.run_commerce_graph 与 metric_graph 的装配模式（planner_node 复用、条件路由模块级）；
- 意图分流：受控 M01-M20 明确指标优先；RT-03「品类贡献前十」/ MT-04 跨品类订单并集 / CE-03 月度品类分析
  保留原问法（返回 None → legacy 链）；只有明确工具词（ABC 分级 / 同期群 / 异常扫描 / 销售分解 / 物流对比 / RFM）
  才进入本入口；歧义先澄清；缺参澄清（给建议不应用）；不猜日期/as_of；
- 追问：同一工具或 ABC 家族内切换时携带上一轮已验证分析报告的参数（context 由 specialists 从 verified_result_refs
  经 load_report 核 SHA 构造）；显式 Mxx / 旧问法回到原链；
- 报告形态：contract commerce_m5/report_chart@1 + chain analysis_surface_v1 + analysis_surface(原样 env) + analysis_plan；
  status complete_verified | partial_with_limitations（低样本/基线不足/空样本/未知键 → 如实局限）。
"""
import hashlib
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

_HERE = Path(__file__).resolve()
_SRC = _HERE.parents[1]                      # <root>/services/x.py → <root>
for _p in (str(_SRC), str(_SRC / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as AS  # noqa: E402  已签八工具（只读复用）
from agent.commerce.graph import route_planner, run_commerce_graph  # noqa: E402
from agent.commerce.graph_state import CommerceGraphState  # noqa: E402
from agent.commerce.nodes import _cfgres, _fns, _safe_error, planner_node, validate_report_chain  # noqa: E402
import commerce_contracts as cc  # noqa: E402
from commerce_facade import CommerceCancelled  # noqa: E402
from langgraph.graph import END, START, StateGraph  # noqa: E402

ENTRY_VERSION = "analysis_surface_entry@1"
CHAIN = "analysis_surface_v1"
INTENT = "analysis_tool_query"
SURFACE_VERSION = "analysis_surface_v1"       # 与 AS.CONTRACT 同值（报告内 analysis_surface.version）
REPORT_CONTRACT = "commerce_m5/report_chart@1"
REPORTABLE = ("ok", "empty_population", "baseline_unavailable")
MAX_QUESTION_CHARS = 500
CHART_ROWS_CAP = 50
ANALYSIS_NS = SURFACE_VERSION + "."          # FactRef.source_field 前缀（窄委托给 unified_analysis_fact_guard）
ASPECT = "M6-B5"

# 已签 metric 契约（显式 Mxx 永远优先；仅用正则，不触发注册表装载）
from agent.commerce import metric_contracts as MC  # noqa: E402

_START_AS_OF_TOOLS = ("rfm_segment", "abc_product", "abc_category", "abc_seller", "logistics_compare")
_ABC_FAMILY = ("abc_product", "abc_category", "abc_seller")
_ABC_DIM = (("品类", "abc_category"), ("类目", "abc_category"), ("商品", "abc_product"), ("产品", "abc_product"),
            ("卖家", "abc_seller"), ("店铺", "abc_seller"), ("商家", "abc_seller"))
_TOOL_LABEL = {
    "rfm_segment": "RFM 客户分层（rfm_segment）",
    "customer_cohort_retention": "同期群留存（customer_cohort_retention）",
    "abc_product": "商品 ABC 分级（abc_product）",
    "abc_category": "品类 ABC 分级（abc_category）",
    "abc_seller": "卖家 ABC 分级（abc_seller）",
    "logistics_compare": "物流准时/超时对比（logistics_compare）",
    "anomaly_scan": "异常扫描（anomaly_scan）",
    "sales_decomp": "销售变化量价分解（sales_decomp）",
}


# ---------------------------------------------------------------------------
# 意图识别（确定性；显式工具词才命中；旧问法让路）
# ---------------------------------------------------------------------------
_STRONG = {
    "rfm_segment": [r"(?<![A-Za-z])[rR][fF][mM](?![A-Za-z])", r"客户分层", r"客户价值分层"],
    "customer_cohort_retention": [r"customer_cohort_retention", r"(?<![A-Za-z])cohort(?![A-Za-z])", r"同期群"],
    "abc_product": [r"abc_product", r"(?:商品|产品)\s*(?:abc|ABC|分级|帕累托)", r"(?:abc|ABC)\s*(?:商品|产品)"],
    "abc_category": [r"abc_category", r"品类\s*(?:abc|ABC|分级|帕累托)", r"(?:abc|ABC)\s*品类"],
    "abc_seller": [r"abc_seller", r"(?:卖家|店铺|商家)\s*(?:abc|ABC|分级|帕累托)", r"(?:abc|ABC)\s*(?:卖家|店铺|商家)"],
    "logistics_compare": [r"logistics_compare", r"物流\s*(?:对比|比较)",
                          r"准时(?:订单)?\s*(?:与|和|vs\.?|versus)\s*(?:超时|延迟)",
                          r"(?:超时|延迟)(?:订单)?\s*(?:与|和|vs\.?)\s*准时"],
    "anomaly_scan": [r"anomaly_scan", r"异常\s*(?:扫描|检测|识别|排查|检查)", r"(?:扫描|检测|排查)\s*异常",
                     r"(?:找出|列出|有哪些|看下|看看)[^。；;]{0,8}异常"],
    "sales_decomp": [r"sales_decomp", r"(?:销售额?|销售变化|销售额变化|销售变动|销售差异)(?:的)?\s*(?:量价)?\s*分解",
                     r"(?:量价|销售)\s*分解", r"分解\s*(?:销售|销售额)(?:额)?\s*(?:变化|变动|差异|原因)"],
}
_WEAK_ABC = re.compile(r"(?<![A-Za-z])abc(?![A-Za-z])|分级|帕累托")
_WEAK_COHORT = re.compile(r"留存")
_WEAK_ANOMALY = re.compile(r"异常")
# 旧问法（RT-03 / MT-04 / CE-03）：不匹配任何分析词时返回 None；与分析词同现时先澄清（除 R2 表明确允许的组合）
_LEGACY_RT03 = re.compile(
    r"(?:品类|商品|卖家)[^。；;]{0,10}(?:贡献|销售贡献|占比|销售额)[^。；;]{0,10}(?:排名|前\s*\d+|前十|top\s*\d+)"
    r"|前\s*\d+\s*(?:个)?\s*(?:品类|商品|卖家)"
    r"|(?:品类|商品|卖家)[^。；;]{0,8}(?:贡献|占比)[^。；;]{0,6}(?:排名|前\s*\d+|前十)", re.I)
_LEGACY_MT04 = re.compile(
    r"(?:跨|多|全部|几个)[^。；;]{0,6}品类[^。；;]{0,14}订单[^。；;]{0,14}(?:去重|并集|合起来|一起算)"
    r"|订单[^。；;]{0,10}(?:去重|并集)")
_LEGACY_CE03 = re.compile(
    r"月度[^。；;]{0,10}(?:品类|销售|经营|分析)|按月[^。；;]{0,10}(?:品类|销售)[^。；;]{0,6}(?:分析|走势|趋势|情况)"
    r"|(?:品类|销售)[^。；;]{0,6}月度[^。；;]{0,6}(?:分析|走势|趋势)|逐月[^。；;]{0,8}(?:分析|走势|趋势)")
# 追问里出现这些旧口径/指标词 → 不按分析追问解释（回原链）
_LEGACY_HINT = re.compile(
    r"经营概况|经营情况|销售额|销售情况|订单差评率|配送超时率|差评率|超时率|品类销售|销售贡献|商品金额|客单价"
    r"|环比|同比|排名|前十|top\s*\d|去重|并集|口径|怎么算|是什么|为什么|解释|M\d{2}", re.I)
_KV_RE = re.compile(r"(?<![A-Za-z0-9_])([a-z_]+)\s*=\s*([A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*)")
_DATE_RE = re.compile(r"(?<![\d-])(20\d{2}-\d{2}-\d{2})(?![\d-])")
_YM_CN_RE = re.compile(r"(20\d{2})\s*年\s*(\d{1,2})\s*月")
_YM_ISO_RE = re.compile(r"(?<![\d-])(20\d{2}-(?:0[1-9]|1[0-2]))(?![\d-])")
_BARE_MONTH_RE = re.compile(r"(?<![\d年])(\d{1,2})\s*月")
_DIM_SWITCH_RE = re.compile(r"卖家|商品|产品|品类|类目|店铺|商家")
_FOLLOWUP_FILLER = re.compile(
    r"那|呢|换成|改为|改到|改用|换到|看|查|分析|一下|吧|的|再|请|帮我|用|到|截至|截止|还是|只|只看|改成|给|我|想|要|看看|情况|如何|怎么样")


class AnalysisRefused(Exception):
    """不可执行（非法参数/白名单外参数）→ unsupported 终态。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}"[:400])
        self.code, self.detail = code, detail


class AnalysisClarify(Exception):
    """缺参/歧义 → clarify 终态（plan.clarifications[0].message 交给用户）。"""

    def __init__(self, code: str, message: str, *, missing: tuple[str, ...] = ()):
        super().__init__(f"{code}:{message}"[:400])
        self.code, self.message = code, message
        self.missing = missing


def _ambiguous(code: str, message: str, candidates: list[str] | None = None) -> dict:
    return {"kind": "ambiguous", "code": code, "message": message, "candidates": candidates or []}


def _compatible(tool: str, ctx_tool) -> bool:
    if not ctx_tool or ctx_tool not in AS.TOOLS:
        return False
    if tool == ctx_tool:
        return True
    return tool in _ABC_FAMILY and ctx_tool in _ABC_FAMILY


def classify_analysis(question, context: dict | None = None) -> dict | None:
    """确定性意图识别。返回 None=非分析意图（让路给 metric/legacy）；dict(kind tool|ambiguous)。
    显式 Mxx 永远让路（受控指标优先）。上下文（上一轮已验证分析报告）仅在追问无任何工具词/旧口径词时使用。"""
    q = str(question or "").strip()
    if not q or MC.METRIC_CODE_RE.search(q):
        return None
    strong = [t for t, pats in _STRONG.items() if any(re.search(p, q) for p in pats)]
    weak_abc = bool(_WEAK_ABC.search(q)) and not any(t.startswith("abc_") for t in strong)
    weak_cohort = bool(_WEAK_COHORT.search(q)) and "customer_cohort_retention" not in strong
    weak_anom = bool(_WEAK_ANOMALY.search(q)) and "anomaly_scan" not in strong
    rt03, mt04, ce03 = bool(_LEGACY_RT03.search(q)), bool(_LEGACY_MT04.search(q)), bool(_LEGACY_CE03.search(q))
    if strong:
        if len(set(strong)) > 1:
            return _ambiguous("AMBIGUOUS_ANALYSIS_INTENT",
                              "问句同时命中多个分析工具：" + "、".join(_TOOL_LABEL[t] for t in sorted(set(strong)))
                              + "；请一次只指定一个工具。", sorted(set(strong)))
        t = strong[0]
        if mt04 and t == "customer_cohort_retention":
            return _ambiguous("COHORT_INTENT_REQUIRED",
                              "问句同时涉及跨品类订单去重口径与同期群留存：请明确是按原口径统计订单并集，"
                              "还是改做同期群留存（customer_cohort_retention）？", [t])
        if rt03 and t != "abc_category":
            return _ambiguous("ANALYSIS_INTENT_CONFLICT",
                              f"问句含「品类/商品/卖家贡献排名」原口径，又出现 {_TOOL_LABEL[t]}：请明确要先做哪一项"
                              "（贡献排名按原模板；只有明确要求分级才转品类 ABC）。", [t])
        if ce03 and t not in ("anomaly_scan", "sales_decomp"):
            return _ambiguous("ANALYSIS_INTENT_CONFLICT",
                              f"问句含月度品类分析原口径，又出现 {_TOOL_LABEL[t]}：请明确要先做哪一项。", [t])
        return {"kind": "tool", "tool": t, "source": "explicit"}
    if weak_abc:
        dims = [tool for word, tool in _ABC_DIM if word in q]
        if dims:
            return {"kind": "tool", "tool": dims[0], "source": "explicit_abc_weak"}
        return _ambiguous("ANALYSIS_SCOPE_REQUIRED",
                          "ABC 分级需要维度：请明确是商品（abc_product）、品类（abc_category）还是卖家（abc_seller）。",
                          list(_ABC_FAMILY))
    if weak_cohort:
        return _ambiguous("COHORT_INTENT_REQUIRED",
                          "「留存」只有明确为同期群留存分析（customer_cohort_retention）时才调用该工具；请明确是否做同期群留存。"
                          + ("（问句含跨品类订单去重口径，不会自动改用客户留存。）" if mt04 else ""),
                          ["customer_cohort_retention"])
    if weak_anom:
        return _ambiguous("ANOMALY_INTENT_REQUIRED",
                          "「异常」需明确为异常扫描（anomaly_scan：指定目标月与观察窗口）才调用工具；"
                          "若要月度品类经营分析请按原口径提问。", ["anomaly_scan"])
    # ---- 追问：仅当问句没有任何工具词/弱词，且只剩参数式追问（月份/KV）时才继承上下文 ----
    ctx_tool = (context or {}).get("tool")
    if ctx_tool in AS.TOOLS and not _LEGACY_HINT.search(q):
        kv = _parse_kv(q)
        months = _month_tokens(q)
        sw = _DIM_SWITCH_RE.fullmatch(_FOLLOWUP_FILLER.sub("", q).strip(" \t，。？?！!"))
        if ctx_tool in _ABC_FAMILY and sw and not months.full and not months.bare and not kv:
            return {"kind": "tool", "tool": dict(_ABC_DIM)[sw.group(0)], "source": "context_switch"}
        if (months.full or months.bare or kv) and _is_param_followup(q):
            return {"kind": "tool", "tool": ctx_tool, "source": "context_followup"}
    return None


def _is_param_followup(q: str) -> bool:
    """问句去掉月份/KV token 与追问填充词后，不再含实质内容 → 参数式追问。"""
    s = _YM_CN_RE.sub(" ", q)
    s = _YM_ISO_RE.sub(" ", s)
    s = _KV_RE.sub(" ", s)
    s = _BARE_MONTH_RE.sub(" ", s)
    s = _DATE_RE.sub(" ", s)
    s = _FOLLOWUP_FILLER.sub("", s)
    s = re.sub(r"[\s，。？?！!、,.;；:：]+", "", s)
    return len(s) == 0


class _Months:
    def __init__(self, full: list[str], bare: list[str]):
        self.full, self.bare = full, bare          # full: YYYY-MM（显式年月）；bare: ["6"]（无年）


def _month_tokens(q: str) -> _Months:
    full = sorted({f"{y}-{int(m):02d}" for y, m in _YM_CN_RE.findall(q)} | set(_YM_ISO_RE.findall(q)))
    bare = sorted({str(int(m)) for m in _BARE_MONTH_RE.findall(q)})
    return _Months(full, bare)


def _parse_kv(q: str) -> dict:
    out: dict = {}
    for k, v in _KV_RE.findall(q):
        out[k] = v
    return out


def _int_enum_keys(spec: dict) -> set[str]:
    return {k for k, enum in spec["optional"].items() if all(x is None or isinstance(x, int) for x in enum)}


def _missing_message(tool: str, got: dict, missing: list[str]) -> str:
    spec = AS.SPECS[tool]
    req = "、".join(spec["required"])
    have = "、".join(f"{k}={got[k]}" for k in sorted(got)) or "（暂无）"
    example = {
        "rfm_segment": "start=2018-01-01 as_of=2018-08-01",
        "customer_cohort_retention": "cohort_start=2018-01-01 cohort_end=2018-03-01 as_of=2018-08-01",
        "abc_product": "start=2018-01-01 as_of=2018-08-01",
        "abc_category": "start=2018-01-01 as_of=2018-08-01",
        "abc_seller": "start=2018-01-01 as_of=2018-08-01",
        "logistics_compare": "start=2018-01-01 as_of=2018-08-01",
        "anomaly_scan": "start=2018-01-01 as_of=2018-08-01 target_month=2018-06",
        "sales_decomp": "start_a=2018-05-01 end_a=2018-06-01 start_b=2018-06-01 end_b=2018-07-01 as_of=2018-08-01",
    }[tool]
    return (f"{_TOOL_LABEL[tool]} 需要参数 {req}（YYYY-MM-DD；cohort 两端须为月初；as_of 为观察截止、不得晚于今日）。"
            f"目前识别到：{have}；缺少：{'、'.join(missing)}。"
            f"请补充（示例格式，仅为说明、未应用）：{example}")


_WINDOW_MSG = {
    "as_of_before_start": "观察窗口无效：start 必须早于 as_of。",
    "window_invalid": "日期格式无效：只接受 YYYY-MM-DD（cohort 为月初日期；target_month 为 YYYY-MM）。",
    "as_of_not_date": "as_of 必须是 YYYY-MM-DD 日期。",
    "cohort_window_not_month_aligned": "同期群窗口须按自然月对齐（cohort_start/cohort_end 均为某月 1 日）。",
    "cohort_window_invalid": "同期群窗口无效：cohort_start 必须早于 cohort_end。",
    "as_of_before_cohort_start": "as_of 不得早于 cohort_start。",
    "target_month_invalid": "target_month 必须是 YYYY-MM（01-12）。",
    "target_month_not_fully_observable": "目标月必须在 [start, as_of) 内完整可观察（整月落在观察窗口内）。",
    "period_window_invalid": "两段对比期无效：须满足 start_a<end_a<=start_b<end_b（A 期在 B 期之前，不重叠）。",
    "as_of_before_period_end": "as_of 不得早于 end_b（B 期须完整落在观察截止之前）。",
}


def window_request(tool: str, P: dict) -> dict:
    """plan 侧窗口请求（进入 report.analysis_plan.window；validate/verifier 用它与 surface.window 交叉核对）。"""
    if tool in _START_AS_OF_TOOLS:
        return {"requested_start": P["start"], "end_exclusive": P["as_of"], "right_open": True}
    if tool == "customer_cohort_retention":
        return {"cohort_start": P["cohort_start"], "cohort_end": P["cohort_end"],
                "end_exclusive": P["as_of"], "right_open": True}
    if tool == "anomaly_scan":
        return {"requested_start": P["start"], "end_exclusive": P["as_of"],
                "target_month": P["target_month"], "right_open": True}
    if tool == "sales_decomp":
        return {"period_a": {"start": P["start_a"], "end_exclusive": P["end_a"]},
                "period_b": {"start": P["start_b"], "end_exclusive": P["end_b"]},
                "end_exclusive": P["as_of"], "right_open": True}
    raise AnalysisRefused("tool_invalid", repr(tool)[:60])


def check_window(tool: str, P: dict) -> str | None:
    """纯函数复核 run_tool 的窗口语义（权威仍是 run_tool；此处只为澄清消息）。返回拒绝码或 None。"""
    try:
        d = lambda k: AS._date(P[k], k)  # noqa: E731
        if tool in _START_AS_OF_TOOLS:
            return None if d("start") < d("as_of") else "as_of_before_start"
        if tool == "customer_cohort_retention":
            cs, ce, a = d("cohort_start"), d("cohort_end"), d("as_of")
            if cs.day != 1 or ce.day != 1:
                return "cohort_window_not_month_aligned"
            if not cs < ce:
                return "cohort_window_invalid"
            return None if a >= cs else "as_of_before_cohort_start"
        if tool == "anomaly_scan":
            s, a = d("start"), d("as_of")
            tm = str(P["target_month"])
            if AS.YM_RE.fullmatch(tm) is None or not (1 <= int(tm[5:7]) <= 12):
                return "target_month_invalid"
            t_start = date.fromisoformat(tm + "-01")
            return None if (s <= t_start and AS._month_add(tm + "-01", 1) <= a) else "target_month_not_fully_observable"
        if tool == "sales_decomp":
            sa, ea, sb, eb, a = d("start_a"), d("end_a"), d("start_b"), d("end_b"), d("as_of")
            if not (sa < ea <= sb < eb):
                return "period_window_invalid"
            return None if eb <= a else "as_of_before_period_end"
    except AS.SurfaceRefused as e:
        return e.code
    return None


def build_params(tool: str, question: str, context: dict | None = None) -> tuple[dict, dict]:
    """从问句（+已验证上下文）装配 SPECS 白名单参数。返回 (完整参数, 参数来源)。
    拒绝猜测：单个裸日期/多日期角色不明 → 澄清；缺参 → 澄清；枚举非法 → AnalysisRefused。"""
    if tool not in AS.SPECS:
        raise AnalysisRefused("tool_invalid", repr(tool)[:60])
    spec = AS.SPECS[tool]
    q = str(question or "")
    kv = _parse_kv(q)
    kv_vals = set(kv.values())
    unknown = sorted(k for k in kv if k not in spec["required"] and k not in spec["optional"])
    if unknown:   # SPECS 白名单外参数：不静默丢弃（已签 run_tool 对 param_unknown 同样拒绝）
        raise AnalysisRefused("ANALYSIS_PARAM_UNKNOWN",
                              f"param_unknown:{'、'.join(unknown)}（{_TOOL_LABEL[tool]} 仅接受 "
                              f"{'、'.join(list(spec['required']) + list(spec['optional']))}）"[:160])
    dates = sorted(d for d in set(_DATE_RE.findall(q)) if d not in kv_vals)   # 已由 KV 绑定的日期不再参与角色推断
    months = _month_tokens(q)
    ctx_params = dict(((context or {}).get("params") or {})) if _compatible(tool, (context or {}).get("tool")) else {}
    if (tool in _START_AS_OF_TOOLS and ctx_params and not kv and not dates
            and (months.full or months.bare)):
        raise AnalysisClarify("ANALYSIS_PARAM_AMBIGUOUS",
                              "请用 as_of=YYYY-MM-DD 指定观察截止日期。只给月份无法确定截止日期。")
    params: dict = {}
    sources: dict = {}
    int_keys = _int_enum_keys(spec)
    for k in list(spec["required"]) + list(spec["optional"]):
        if k in kv:
            v = kv[k]
            if k in int_keys and re.fullmatch(r"-?\d+", v):
                v = int(v)
            params[k], sources[k] = v, "explicit_kv"
    # start/as_of：两个显式日期且两角色均空闲 → 按时间先后（早=start，晚=as_of）；否则角色不明 → 澄清
    if tool in _START_AS_OF_TOOLS:
        free = [k for k in ("start", "as_of") if k not in params]
        if dates and free:
            if len(dates) == len(free):                      # 空闲角色数与裸日期数一致 → 按时间先后一一对应（早=start，晚=as_of）
                for k, v in zip(free, dates):
                    params[k], sources[k] = v, "explicit_date_pair"
            else:
                raise AnalysisClarify("ANALYSIS_PARAM_AMBIGUOUS",
                                      f"{_TOOL_LABEL[tool]} 中的日期 {('、'.join(dates))} 角色不明确："
                                      "请用 start=YYYY-MM-DD 与 as_of=YYYY-MM-DD 分别指明（不自动猜测）。")
    if tool == "anomaly_scan" and "target_month" not in params:
        if len(months.full) == 1 and not months.bare:
            params["target_month"], sources["target_month"] = months.full[0], "explicit_month_token"
        elif not months.full and len(months.bare) == 1 and ctx_params:
            yrs = {str(ctx_params.get(k, ""))[:4] for k in ("start", "as_of") if ctx_params.get(k)}
            if len(yrs) == 1 and re.fullmatch(r"20\d{2}", yrs.pop() or ""):
                y = str(ctx_params.get("start"))[:4]
                params["target_month"], sources["target_month"] = f"{y}-{int(months.bare[0]):02d}", "context_year+bare_month"
            else:
                raise AnalysisClarify("ANALYSIS_PARAM_MISSING",
                                      f"目标月「{months.bare[0]} 月」缺年份：请写成 target_month=YYYY-MM（上一轮观察窗口跨多年，不自动取年）。",
                                      missing=("target_month",))
        elif months.full or months.bare:
            raise AnalysisClarify("ANALYSIS_PARAM_AMBIGUOUS",
                                  f"异常扫描只接受一个目标月（target_month=YYYY-MM）；问句含多个月份："
                                  f"{'、'.join(months.full + [m + '月' for m in months.bare])}。")
    if tool == "sales_decomp" and not any(k in params for k in ("start_a", "end_a", "start_b", "end_b")):
        if len(months.full) == 2 and not months.bare:
            a, b = months.full
            if a >= b:
                raise AnalysisClarify("ANALYSIS_WINDOW_INVALID", "两段对比期须 A 期在 B 期之前（月份先后）。")
            nxt = AS._month_add(b + "-01", 1).isoformat()
            for k, v in (("start_a", a + "-01"), ("end_a", b + "-01"), ("start_b", b + "-01"), ("end_b", nxt)):
                params[k], sources[k] = v, "explicit_month_pair"
            params["end_b"] = nxt
        elif len(months.full) > 2 or months.bare:
            raise AnalysisClarify("ANALYSIS_PARAM_AMBIGUOUS",
                                  "销售分解需要两个完整月份（YYYY-MM）或显式 start_a/end_a/start_b/end_b；问句月份不唯一。")
    # 上下文继承（同工具/ABC 家族；仅填仍缺失者）
    for k in spec["required"]:
        if k not in params and ctx_params.get(k) is not None:
            params[k], sources[k] = ctx_params[k], "context"
    for k in spec["optional"]:
        if k not in params and ctx_params.get(k) is not None:
            params[k], sources[k] = ctx_params[k], "context"
    missing = [k for k in spec["required"] if k not in params or params[k] is None]
    if missing:
        raise AnalysisClarify("ANALYSIS_PARAM_MISSING", _missing_message(tool, params, missing),
                              missing=tuple(missing))
    try:
        full = AS.validate_params(tool, params)      # 白名单 + 枚举（纯函数，零 DB）
    except AS.SurfaceRefused as e:
        if e.code in ("window_invalid", "as_of_not_date"):      # 日期形态非法 → 澄清（不是 unsupported）
            raise AnalysisClarify("ANALYSIS_WINDOW_INVALID", f"{_TOOL_LABEL[tool]}：{_WINDOW_MSG.get(e.code, e.code)}") from None
        code = {"param_unknown": "ANALYSIS_PARAM_UNKNOWN", "param_missing": "ANALYSIS_PARAM_MISSING"}.get(e.code, "ANALYSIS_PARAM_INVALID")
        if code == "ANALYSIS_PARAM_MISSING":
            raise AnalysisClarify(code, _missing_message(tool, params, [e.detail])) from None
        raise AnalysisRefused(code, f"{e.code}:{e.detail}"[:160]) from None
    bad = check_window(tool, full)
    if bad:
        raise AnalysisClarify("ANALYSIS_WINDOW_INVALID", f"{_TOOL_LABEL[tool]}：{_WINDOW_MSG.get(bad, bad)}")
    return full, sources


def clarifications_plan(question: str, tool: str | None, code: str, message: str, context: dict | None = None) -> dict:
    return {"plan_id": None, "chain": CHAIN, "intent": INTENT, "tool": tool, "metric_code": None, "metric_id": None,
            "tool_params": {}, "window": None, "question_raw": str(question or ""),
            "clarifications": [{"code": code, "message": str(message)[:300]}],
            "plan_source": "analysis_router", "context_source": _context_source(context),
            "rule_version": (AS.RULE_VERSION_BY_TOOL.get(tool, AS.RULE_VERSION) if tool else None)}


def _context_source(context: dict | None) -> dict | None:
    if not context:
        return None
    return {"child_task_id": context.get("child_task_id"), "report_sha256": context.get("report_sha256"),
            "tool": context.get("tool"), "as_of": context.get("as_of")}


def _plan_id(payload: dict) -> str:
    return "ap_" + hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:24]


def build_analysis_plan(question: str, tool: str, P: dict, sources: dict, context: dict | None = None) -> dict:
    wr = window_request(tool, P)
    payload = {"tool": tool, "tool_params": P, "window": wr, "question_raw": str(question or "")}
    return {"plan_id": _plan_id(payload), "chain": CHAIN, "intent": INTENT, "tool": tool, "metric_code": None, "metric_id": None,
            "tool_params": dict(P), "param_sources": dict(sources), "window": wr, "question_raw": str(question or ""),
            "clarifications": [], "plan_source": "analysis_router_deterministic", "context_source": _context_source(context),
            "rule_version": AS.RULE_VERSION_BY_TOOL.get(tool, AS.RULE_VERSION), "surface_version": SURFACE_VERSION,
            "entry_version": ENTRY_VERSION}


class AnalysisPlannerRouter:
    """确定性分析规划器：包装已构造的 entry planner（继承同一 execution-owner 模型对象，不另建模型；
    本规划器零模型调用；取消由图 planner 节点 checkpoint 负责）。"""

    def __init__(self, *, model, inner=None, context: dict | None = None, cancel_check=None):
        if model is None:
            raise ValueError("MODEL_REQUIRED: analysis planner 必须消费 entry planner 的同一 owner 模型对象")
        self.model = model
        self.inner = inner
        self.context = context
        self.cancel_check = cancel_check
        self.kb_state = None
        self.kb_version = None

    @property
    def legacy_planner(self):
        return getattr(self.inner, "legacy_planner", self.inner)

    def _source_fingerprints(self) -> dict:
        out = {}
        for p in (Path(AS.__file__), _HERE):
            try:
                out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
            except OSError:
                out[p.name] = None
        return out

    def _identity(self):
        ident = getattr(self.model, "identity", None)
        try:
            return ident() if callable(ident) else ident
        except Exception as e:  # noqa: BLE001 — 身份不可读如实记录，不中断确定性规划
            return {"error_code": getattr(e, "code", type(e).__name__)}

    def _base(self, question: str) -> dict:
        return {"question_chars": len(str(question or "")),
                "counters": {"model_attempts": 0, "llm_responses": 0, "deterministic": 0, "delegated": 0,
                             "repair_used": 0, "rule_shortcut_used": 1},
                "source_fingerprints": self._source_fingerprints(), "model_identity": self._identity(),
                "model_calls": [], "kb": None, "entry_version": ENTRY_VERSION}

    def plan_question(self, question) -> dict:
        q = str(question or "")
        trace = self._base(q)
        if not q.strip():
            return {"status": "failed", "plan": {}, "trace": trace,
                    "error": {"code": "EMPTY_QUESTION", "detail_masked": "空问句"}}
        if len(q) > MAX_QUESTION_CHARS:
            return {"status": "failed", "plan": {}, "trace": trace,
                    "error": {"code": "QUESTION_TOO_LONG", "detail_masked": f"{len(q)}>{MAX_QUESTION_CHARS}"}}
        cls = classify_analysis(q, self.context)
        trace["analysis_router"] = {"classification": cls, "context_tool": (self.context or {}).get("tool")}
        if cls is None:
            return {"status": "unsupported", "plan": _unsupported_plan(q, "UNSUPPORTED_INTENT", "非分析意图（入口分类与规划分类不一致，未执行）"),
                    "trace": trace, "error": None}
        tool = cls.get("tool")
        if cls.get("kind") != "tool":
            plan = clarifications_plan(q, None, cls.get("code", "AMBIGUOUS_ANALYSIS_INTENT"), cls.get("message", ""), self.context)
            trace["counters"]["deterministic"] = 1
            return {"status": "clarify", "plan": plan, "trace": trace, "error": None}
        try:
            P, sources = build_params(tool, q, self.context)
        except AnalysisClarify as e:
            plan = clarifications_plan(q, tool, e.code, e.message, self.context)
            trace["counters"]["deterministic"] = 1
            return {"status": "clarify", "plan": plan, "trace": trace, "error": None}
        except AnalysisRefused as e:
            trace["counters"]["deterministic"] = 1
            return {"status": "unsupported", "plan": _unsupported_plan(q, e.code, e.detail, tool), "trace": trace, "error": None}
        plan = build_analysis_plan(q, tool, P, sources, self.context)
        trace["counters"]["deterministic"] = 1
        return {"status": "ready", "plan": plan, "trace": trace, "error": None}


def _unsupported_plan(question: str, code: str, detail: str, tool: str | None = None) -> dict:
    return {"plan_id": None, "chain": CHAIN, "intent": INTENT, "tool": tool, "metric_code": None, "metric_id": None,
            "tool_params": {}, "window": None, "question_raw": str(question or ""), "clarifications": [],
            "rejected_reason": code, "rationale": f"{code}:{detail}"[:300], "plan_source": "analysis_router"}


# ---------------------------------------------------------------------------
# 图：planner(旧节点复用) → analysis_tool → validate → report（run_commerce_graph 公开入口）
# ---------------------------------------------------------------------------
class AnalysisGraphState(CommerceGraphState, total=False):
    analysis_envelope: dict
    analysis_surface: dict


class AnalysisChainRuntime:
    """与 MetricChainRuntime 同形：绑定来自已签 bridge.verify_live_binding（零 DB）；kb 面如实为 None。"""

    def __init__(self, binding: dict | None = None):
        import commerce_metric_bridge as _bridge
        self.binding = binding or _bridge.verify_live_binding()
        self.kb_state = None
        self.retriever = None

    def versions(self) -> dict:
        b = self.binding or {}
        parent = b.get("parent") or {}
        return {"kb_version": None, "corpus_version": None, "index_version": None,
                "d6_data_version": parent.get("data_version"), "parent_physical_db": parent.get("db"),
                "registry_version": b.get("registry_version"), "registry_sha256": b.get("registry_sha256"),
                "analysis_surface_version": AS.SURFACE_VERSION, "analysis_rules_version": AS.RULE_VERSION,
                "analysis_entry_version": ENTRY_VERSION}

    def identity(self) -> dict:
        return {"runtime": "analysis_chain_runtime_v1", "binding": (self.binding or {}).get("surface"),
                "entry_version": ENTRY_VERSION}


def analysis_snapshot() -> dict:
    import commerce_metric_bridge as _bridge
    return _bridge.binding_snapshot()


def analysis_require_same(start: dict, end: dict) -> None:
    import commerce_metric_bridge as _bridge
    _bridge.require_binding_same(start, end)


def analysis_fns(connection_factory=None) -> dict:
    """run_commerce_graph 的 fns 受控装配：绑定快照/一致性 + 八工具入口 + 连接工厂（其余沿旧 default_fns）。
    测试通过 fns 覆盖 analysis_run_tool / analysis_connection_factory / analysis_live_identity / analysis_dependency_witnesses。"""
    return {"snapshot": analysis_snapshot, "require_same": analysis_require_same,
            "analysis_run_tool": AS.run_tool, "analysis_connection_factory": connection_factory,
            "analysis_live_identity": AS._verified_parent, "analysis_dependency_witnesses": AS._dependency_witnesses,
            "analysis_validate_params": AS.validate_params}


def _surface_ok(env: dict) -> bool:
    return isinstance(env, dict) and env.get("status") in REPORTABLE and not env.get("refusal")


def analysis_tool_node(state: dict, *, config) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    plan = state.get("plan") or {}
    fns = _fns(config)
    ctx.checkpoint("analysis_tool")
    t0 = time.perf_counter()
    tool = plan.get("tool")
    ctx.emit("analysis_tool", "node_start", {"tool": tool, "plan_id": plan.get("plan_id")})
    try:
        run_tool = fns.get("analysis_run_tool") or AS.run_tool
        env = run_tool(tool, connection_factory=fns.get("analysis_connection_factory"), **dict(plan.get("tool_params") or {}))
    except CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001 — 工具入口意外异常结构化失败（脱敏）
        ctx.emit("analysis_tool", "tool_fail", {"code": _safe_code(e)})
        return {"steps": {"analysis_tool": cc.StepResult(step="analysis_tool", ok=False, elapsed_ms=_ms(t0),
                                                          error={"code": _safe_code(e), "detail_masked": str(e)[:200]}).to_dict()},
                "error": _safe_error(_safe_code(e), "analysis_tool", str(e))}
    elapsed = _ms(t0)
    refusal = env.get("refusal") if isinstance(env, dict) else {"code": "internal_error", "detail": "non-dict"}
    if not _surface_ok(env):
        code = str((refusal or {}).get("code") or "tool_refused")[:40]
        ctx.emit("analysis_tool", "tool_refused", {"code": code})
        return {"steps": {"analysis_tool": cc.StepResult(step="analysis_tool", ok=False, elapsed_ms=elapsed,
                                                          error={"code": code, "detail_masked": str((refusal or {}).get("detail"))[:200]}).to_dict()},
                "analysis_envelope": env if isinstance(env, dict) else None,
                "error": _safe_error(code, "analysis_tool", str((refusal or {}).get("detail")))}
    sql = [r.get("sql_sha256") for r in ((env.get("provenance") or {}).get("sql") or []) if isinstance(r, dict)]
    steps = dict(state.get("steps") or {})
    steps["analysis_tool"] = cc.StepResult(step="analysis_tool", ok=True, elapsed_ms=elapsed, payload={
        "tool": env.get("tool"), "status": env.get("status"), "rule_version": env.get("rule_version"),
        "sql_sha256": sql, "row_count": len(env.get("rows") or []),
        "provenance_source": (env.get("provenance") or {}).get("provenance_source"),
        "data_provenance": env.get("data_provenance")}).to_dict()
    ctx.emit("analysis_tool", "tool_ok", {"status": env.get("status"), "sql": len(sql), "elapsed_ms": elapsed})
    return {"steps": steps, "analysis_envelope": env}


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000.0, 1)


def _safe_code(e: BaseException) -> str:
    return str(getattr(e, "code", None) or type(e).__name__)[:40]


def route_analysis_tool(state: dict) -> str:
    return "failed" if state.get("error") else "validate"


def route_analysis_after(state: dict) -> str:
    return "failed" if state.get("error") else "report"


def validate_analysis_surface(task_id: str, plan: dict, env: dict, live_parent: dict | None, live_dep: dict | None,
                              validate_params=None) -> list[dict]:
    """报告前机械校验：contract/version/tool/params plan↔surface、状态、SQL 指纹、父身份、依赖见证、规则/模板版本、窗口交叉。"""
    problems: list[dict] = []
    vp = validate_params or AS.validate_params

    def bad(code: str, detail: str):
        problems.append({"code": code, "detail_masked": str(detail)[:200]})

    if not isinstance(env, dict) or env.get("contract") != AS.CONTRACT or env.get("surface_version") != AS.SURFACE_VERSION:
        bad("SURFACE_IDENTITY_INVALID", f"contract={env.get('contract') if isinstance(env, dict) else type(env).__name__}")
        return problems
    if env.get("tool") != plan.get("tool") or plan.get("tool") not in AS.TOOLS:
        bad("TOOL_MISMATCH", f"plan={plan.get('tool')} surface={env.get('tool')}")
    if not _surface_ok(env):
        bad("TOOL_STATUS_NOT_REPORTABLE", f"status={env.get('status')} refusal={env.get('refusal')}")
    try:
        expect = vp(plan.get("tool"), dict(plan.get("tool_params") or {}))
        if expect != (env.get("params") or {}):
            bad("PARAM_MISMATCH", "validate_params(plan) != surface.params")
    except AS.SurfaceRefused as e:
        bad("PARAM_WHITELIST_MISMATCH", f"{e.code}:{e.detail}")
    # 窗口交叉核对（plan.window 请求 ⊆ surface.window 证词）
    wr = plan.get("window") or {}
    win = env.get("window") or {}
    for k in ("requested_start", "cohort_start", "cohort_end", "end_exclusive", "target_month", "right_open"):
        if k in wr and win.get(k) != wr[k]:
            bad("WINDOW_MISMATCH", f"{k}: plan={wr[k]} surface={win.get(k)}")
    for pk in ("period_a", "period_b"):
        if pk in wr:
            for k, v in (wr[pk] or {}).items():
                if (win.get(pk) or {}).get(k) != v:
                    bad("WINDOW_MISMATCH", f"{pk}.{k}: plan={v} surface={(win.get(pk) or {}).get(k)}")
    if env.get("as_of") != (env.get("params") or {}).get("as_of"):
        bad("WINDOW_MISMATCH", "env.as_of != params.as_of")
    sql = (env.get("provenance") or {}).get("sql") or []
    if not sql:
        bad("SQL_EXECUTION_MISSING", "provenance.sql 为空")
    for i, rec in enumerate(sql):
        if not isinstance(rec, dict) or hashlib.sha256(str(rec.get("sql", "")).encode()).hexdigest() != rec.get("sql_sha256"):
            bad("SQL_FINGERPRINT_MISMATCH", f"provenance.sql[{i}]")
            break
    if len(env.get("sql_executed") or []) != len(sql):
        bad("SQL_EXECUTION_MISMATCH", f"sql_executed={len(env.get('sql_executed') or [])} provenance.sql={len(sql)}")
    if env.get("rule_version") != AS.RULE_VERSION_BY_TOOL.get(env.get("tool"), AS.RULE_VERSION):
        bad("RULE_VERSION_MISMATCH", str(env.get("rule_version")))
    if live_parent is not None:
        prov = env.get("provenance") or {}
        for k in ("parent_db", "parent_data_version", "parent_manifest_sha256", "fact_binding_sha256"):
            if prov.get(k) != live_parent.get(k):
                bad("PARENT_IDENTITY_MISMATCH", f"{k}: surface={prov.get(k)} live={live_parent.get(k)}")
    if live_dep is not None and (env.get("provenance") or {}).get("dependency_sha256") != live_dep:
        bad("DEPENDENCY_DRIFT", "surface.dependency_sha256 != live witnesses")
    if str(task_id) != str(plan.get("_task_id", task_id)):
        bad("TASK_ID_MISMATCH", "plan.task_id")
    return problems


def analysis_validate_node(state: dict, *, config) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    fns = _fns(config)
    plan = state.get("plan") or {}
    env = state.get("analysis_envelope") or {}
    t0 = time.perf_counter()
    ctx.checkpoint("validate")
    try:
        live = (fns.get("analysis_live_identity") or AS._verified_parent)()
        dep = (fns.get("analysis_dependency_witnesses") or AS._dependency_witnesses)()
        if fns.get("require_same") and res.get("start_snapshot") is not None:
            fns["require_same"](res["start_snapshot"], fns["snapshot"]())
    except CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001 — 身份/快照漂移 fail-closed
        code = _safe_code(e) or "SNAPSHOT_DRIFT"
        ctx.emit("validate", "validate_fail", {"code": code})
        return {"steps": {**dict(state.get("steps") or {}), "validate": cc.StepResult(
            step="validate", ok=False, elapsed_ms=_ms(t0), error={"code": code, "detail_masked": str(e)[:200]}).to_dict()},
            "error": _safe_error(code, "validate", str(e))}
    steps = dict(state.get("steps") or {})
    if not (steps.get("analysis_tool") or {}).get("ok"):
        steps["validate"] = cc.StepResult(step="validate", ok=False, elapsed_ms=_ms(t0), error={"code": "ANALYSIS_TOOL_NOT_OK"}).to_dict()
        ctx.emit("validate", "validate_fail", {"code": "ANALYSIS_TOOL_NOT_OK"})
        return {"steps": steps, "error": _safe_error("ANALYSIS_TOOL_NOT_OK", "validate", "工具步未成功")}
    plan_t = dict(plan)
    plan_t["_task_id"] = state.get("task_id")
    problems = validate_analysis_surface(state.get("task_id"), plan_t, env, live, dep, fns.get("analysis_validate_params"))
    checks = [{"check": "analysis_surface", "ok": not problems, "problems": len(problems)}]
    steps["validate"] = cc.StepResult(step="validate", ok=not problems, elapsed_ms=_ms(t0),
                                      error=(problems[0] if problems else None), payload={"checks": checks}).to_dict()
    if problems:
        ctx.emit("validate", "validate_fail", {"code": problems[0]["code"]})
        return {"steps": steps, "error": _safe_error(problems[0]["code"], "validate", problems[0]["detail_masked"])}
    ctx.emit("validate", "validate_ok", {"elapsed_ms": _ms(t0)})
    return {"steps": steps}


def analysis_limitations(env: dict) -> list[str]:
    tool = env.get("tool")
    out = [f"观察截止 as_of={env.get('as_of')}（半开窗口：order_delivered_customer_date < as_of 00:00:00；右开）；"
           "所有组间差异为观察性关联，不作因果解释。"]
    st = env.get("status")
    if st == "empty_population":
        out.append("有效样本为空（empty_population）：窗口内无可分析订单/客户，不输出结论。")
    if st == "baseline_unavailable":
        out.append(f"基线不足（baseline_unavailable）：目标月之前完整可观察月份少于 "
                   f"{((env.get('baseline') or {}).get('min_required'))}，异常判定不可判定。")
    if tool == "logistics_compare":
        ln = env.get("low_n_rule") or {}
        if ln.get("exploratory"):
            out.append(f"物流对比低样本：{'/'.join(ln.get('groups_below_min') or [])} 有评分订单数 < {ln.get('min_rated')}，"
                       "组间差评率差为探索性观察（low_n_rule_v1），不作结论。")
        if (env.get("groups") or {}).get("late", {}).get("unrated_orders") or (env.get("groups") or {}).get("on_time", {}).get("unrated_orders"):
            out.append("差评率分母为有评分订单数（rated_orders），无评分订单不进入分母。")
    if tool == "anomaly_scan":
        ls = env.get("low_sample") or {}
        if ls.get("flag"):
            out.append(f"目标月订单数 {((env.get('populations') or {}).get('target_delivered_orders'))} 低于最小样本 "
                       f"{ls.get('min_target_orders')}，异常标记为探索性。")
        for m, d in (env.get("metrics") or {}).items():
            if (d or {}).get("status") == "constant_or_zero_scale":
                out.append(f"指标 {m} 基线尺度为 0（MAD=0），不可判定。")
    if tool in _ABC_FAMILY:
        n_unk = (env.get("populations") or {}).get("n_orders_unknown_key")
        if n_unk:
            out.append(f"未知键订单 {n_unk} 单按 {((env.get('exclusions') or {}).get('unknown_policy'))} 处理（见 conservation）。")
    if tool == "customer_cohort_retention":
        out.append("同期群第 k 月仅对已可观察月份计算（右删失；observable=False 的格子为空）。")
    if tool == "sales_decomp":
        out.append("品类键按 bridge_order_category.category 原样（含 translated_flag），不臆造英文标签；"
                   "量价分解为序贯分解（sequential_volume_price_v1），残差如实列出。")
    return out


def _chart_rows(env: dict) -> list[dict]:
    tool = env.get("tool")
    rows: list[dict] = []
    if tool in _ABC_FAMILY:
        for t in ("A", "B", "C"):
            rows.append({"label": t, "value": (env.get("tier_counts") or {}).get(t), "amount": (env.get("tier_sums") or {}).get(t)})
    elif tool == "rfm_segment":
        for dim in ("R", "F", "M"):
            for t in ("1", "2", "3"):
                rows.append({"label": f"{dim}{t}", "value": ((env.get("tier_counts") or {}).get(dim) or {}).get(t)})
    elif tool == "customer_cohort_retention":
        for r in (env.get("rows") or [])[:CHART_ROWS_CAP]:
            rows.append({"label": r.get("cohort_month"), "value": r.get("cohort_size")})
    elif tool == "logistics_compare":
        for g, d in (env.get("groups") or {}).items():
            rows.append({"label": g, "value": (d or {}).get("bad_rate_pp"), "n_denominator": (d or {}).get("denominator"),
                         "exploratory": bool((env.get("low_n_rule") or {}).get("exploratory"))})
    elif tool == "anomaly_scan":
        for m, d in (env.get("metrics") or {}).items():
            rows.append({"label": m, "value": (d or {}).get("target"), "anomaly": (d or {}).get("anomaly"),
                         "exploratory": bool((env.get("low_sample") or {}).get("flag")) or (d or {}).get("anomaly") is None})
    elif tool == "sales_decomp":
        for r in (env.get("rows") or [])[:CHART_ROWS_CAP]:
            rows.append({"label": r.get("category"), "value": r.get("amount_b") or r.get("amount_a") or r.get("delta")})
    return rows[:CHART_ROWS_CAP]


def render_analysis_markdown(report: dict) -> str:
    env = report.get("analysis_surface") or {}
    lines = [f"# {_TOOL_LABEL.get(env.get('tool'), env.get('tool'))}（{env.get('status')}）",
             f"- task_id: {report.get('task_id')}；plan_id: {report.get('plan_id')}；chain: {CHAIN}",
             f"- 观察截止 as_of: {env.get('as_of')}；窗口: {json.dumps(env.get('window'), ensure_ascii=False)}",
             f"- 参数: {json.dumps(env.get('params'), ensure_ascii=False, sort_keys=True)}",
             f"- 规则版本: {env.get('rule_version')}；数据来源: {env.get('data_provenance')}",
             "", "## 局限", *[f"- {x}" for x in report.get("limitations") or []], "", "## 摘要行（见结构化字段 analysis_surface）"]
    for r in _chart_rows(env):
        lines.append(f"- {r.get('label')}: {r.get('value')}")
    return "\n".join(lines) + "\n"


def analysis_report_node(state: dict, *, config) -> dict:
    res = _cfgres(config)
    ctx = res["facade_ctx"]
    t0 = time.perf_counter()
    try:
        steps = dict(state.get("steps") or {})
        if not (steps.get("validate") or {}).get("ok"):
            ctx.emit("report", "report_fail", {"code": "VALIDATE_NOT_OK"})
            return {"error": _safe_error("VALIDATE_NOT_OK", "report", "validate 未成功，不出报告")}
        task_id = state.get("task_id")
        plan = dict(state.get("plan") or {})
        plan.pop("_task_id", None)
        env = dict(state.get("analysis_envelope") or {})
        versions = state.get("versions") or ctx.versions or {}
        sql = (env.get("provenance") or {}).get("sql") or []
        limitations = analysis_limitations(env)
        exploratory = env.get("status") != "ok" or any(
            k in lim for lim in limitations for k in ("探索性", "不可判定", "为空", "未知键"))
        report = {"contract": REPORT_CONTRACT, "task_id": task_id, "chain": CHAIN,
                  "generated_at_utc": _utc_now(), "status": "partial_with_limitations" if exploratory else "complete_verified",
                  "data_versions": versions, "sql_refs": [
                      {"sha256": r.get("sql_sha256"), "ref": f"report.json#analysis_surface.provenance.sql[{i}]",
                       "backend": env.get("surface_version"), "metric_code": env.get("tool"), "sql_sha256": r.get("sql_sha256")}
                      for i, r in enumerate(sql) if isinstance(r, dict)],
                  "stats": {"analysis": {"tool": env.get("tool"), "status": env.get("status"), "rule_version": env.get("rule_version"),
                                         "plan_id": plan.get("plan_id"), "stage": env.get("stage"), "aspect": ASPECT,
                                         "analysis_surface_version": SURFACE_VERSION, "entry_version": ENTRY_VERSION}},
                  "evidence": {"provenance_source": (env.get("provenance") or {}).get("provenance_source"),
                               "data_provenance": env.get("data_provenance"),
                               "template": (env.get("provenance") or {}).get("template"),
                               "plan_sha256": (env.get("provenance") or {}).get("plan_sha256"),
                               "dependency_sha256": (env.get("provenance") or {}).get("dependency_sha256"),
                               "rule_source_sha256": _rule_source_sha256()},
                  "limitations": limitations, "markdown_ref": None, "chart_dataset_refs": [],
                  "plan_id": plan.get("plan_id"), "analysis_plan": plan, "analysis_surface": env}
        charts = [cc.ChartDataset(
            chart_id=cc.short_id(f"{task_id}:analysis", "ch_"), task_id=task_id, type="table",
            title=f"{env.get('tool')}（{env.get('status')}；as_of={env.get('as_of')}；null=空值）",
            series=[{"name": "rows", "points": [dict(r, tool=env.get("tool")) for r in _chart_rows(env)]}],
            source={"dataset_ref": "report.json#analysis_surface", "sql_sha256": [r.get("sql_sha256") for r in sql if isinstance(r, dict)]}).to_dict()]
        md = render_analysis_markdown(report)
        problems = validate_report_chain(report, charts, [], task_id)
        if problems:
            ctx.emit("report", "report_fail", {"problems": len(problems)})
            return {"error": _safe_error("REPORT_CHAIN_INVALID", "report", "; ".join(problems[:6]))}
        ctx.emit("report", "report_ok", {"status": report["status"], "elapsed_ms": _ms(t0)})
        return {"report": report, "charts": charts, "markdown": md, "analysis_surface": env}
    except CommerceCancelled:
        raise
    except Exception as e:  # noqa: BLE001
        ctx.emit("report", "report_fail", {"code": type(e).__name__[:40]})
        return {"error": _safe_error(getattr(e, "code", None) or type(e).__name__, "report", str(e))}


def _utc_now() -> str:
    from agent.commerce.graph import _utc_now as _now
    return _now()


def _rule_source_sha256() -> str:
    """已签规则源（root services/analysis_surface.py）的内容指纹：供 verifier 核 RULE_SOURCE_DRIFT。"""
    return hashlib.sha256(Path(AS.__file__).read_bytes()).hexdigest()


def build_analysis_graph(*, checkpointer=None, name: str = "commerce_analysis_surface_graph"):
    """显式 StateGraph 真实编译：planner(旧节点复用) → analysis_tool → validate → report。"""
    g = StateGraph(AnalysisGraphState)
    g.add_node("planner", planner_node)
    g.add_node("analysis_tool", analysis_tool_node)
    g.add_node("validate", analysis_validate_node)
    g.add_node("report", analysis_report_node)
    g.add_edge(START, "planner")
    g.add_conditional_edges("planner", route_planner, {"ready": "analysis_tool", "clarify": END, "unsupported": END, "failed": END})
    g.add_conditional_edges("analysis_tool", route_analysis_tool, {"validate": "validate", "failed": END})
    g.add_conditional_edges("validate", route_analysis_after, {"report": "report", "failed": END})
    g.add_edge("report", END)
    return g.compile(checkpointer=checkpointer, name=name)


def analysis_runner(question_raw: str, task_id: str, *, planner, context: dict | None = None, runtime=None, **kw) -> dict:
    """analysis 入口 runner（与 metric_runner 同形）：只运行一个图，经 run_commerce_graph 公开入口透传全部运行参数
    （checkpointer/thread_id/observer/cancel_check/out_dir/fns）。planner=entry planner（同一 owner 模型）。
    工具入口与连接工厂默认取 analysis_fns（AS.run_tool + 只读工厂）；测试经 fns 注入 fake。"""
    if planner is None:
        raise AnalysisRefused("PLANNER_REQUIRED", "analysis_runner 需要 entry planner")
    if not isinstance(planner, AnalysisPlannerRouter):
        raise AnalysisRefused("PLANNER_TYPE_INVALID", type(planner).__name__)
    try:
        rt = runtime or AnalysisChainRuntime()
    except Exception as e:  # noqa: BLE001 — 绑定漂移（零 DB）→ 结构化 failed（同 metric 入口）
        from agent.commerce.graph import _entry_failed, _utc_now
        return _entry_failed(task_id, _safe_error(_safe_code(e), "entry", "BINDING_DRIFT"),
                             {"planner_trace": None, "kb_provenance": None, "versions": None,
                              "node_timings": {}, "node_sequence": [], "kb_note": None},
                             [], kw.get("out_dir"), _utc_now(), time.perf_counter())
    planner.context = context if context is not None else planner.context
    merged = analysis_fns(None)
    merged.update(kw.pop("fns", None) or {})
    checkpointer = kw.pop("checkpointer", None)
    app = build_analysis_graph(checkpointer=checkpointer)
    return run_commerce_graph(question_raw, task_id, runtime=rt, planner=planner, knowledge=None,
                              checkpointer=checkpointer, app=app, fns=merged, **kw)


def analysis_surface_of(result: dict) -> dict | None:
    """从 runner 返回面取真实 report.json 的 analysis_surface（仅 analysis_surface_v1）。"""
    rep = (result or {}).get("final_state", {}).get("report") if isinstance(result, dict) else None
    if isinstance(rep, dict) and (rep.get("analysis_surface") or {}).get("contract") == SURFACE_VERSION:
        return rep["analysis_surface"]
    return None


__all__ = ["AnalysisChainRuntime", "AnalysisPlannerRouter", "AnalysisRefused", "AnalysisClarify", "ANALYSIS_NS",
           "ASPECT", "CHAIN", "ENTRY_VERSION", "INTENT", "REPORTABLE", "SURFACE_VERSION", "analysis_fns", "analysis_runner",
           "analysis_snapshot", "analysis_surface_of", "build_analysis_graph", "build_analysis_plan", "build_params",
           "check_window", "classify_analysis", "clarifications_plan", "validate_analysis_surface", "window_request",
           "analysis_limitations", "render_analysis_markdown"]
