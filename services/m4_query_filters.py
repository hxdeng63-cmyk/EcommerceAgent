# -*- coding: utf-8 -*-
"""M4-05 受控证据过滤包装（05 所有权；root 预授权的最小补齐；不改 04 已批模块）。

职责（advisory §2 差距补齐）：
- raw review_score 的 score_band（bad=1-2 / mid=3 / good=4-5）——仅用于**评论证据过滤**，
  不得偷换 M16 订单差评率分母（M16 恒按订单 cohort 的 D04 代表评分计算）；
- logistics 组含 other（m13_eligible=0，评论异常/取消等检索对照；**不**当作 M13 合格 late/on_time）；
- purchase_ym 单值或数组（严格 ^\\d{4}-(0[1-9]|1[0-2])$ 解析）。

安全：全部字面量正则白名单；生成的 SQL 一律经 sql_guard.validate_sql（M4 白名单）后由
m4_doris_client.execute_m4 执行（调用方）；本模块零 DB/凭据依赖，纯函数可离线测试。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SCORE_BAND_MAP = {"bad": (1, 2), "mid": (3, 3), "good": (4, 5)}
LOGISTICS_GROUPS = ("late", "on_time", "other")
MAX_BANDS = 3
MAX_MONTHS = 12
MAX_STATES = 10
MAX_CATEGORIES = 8
DEFAULT_KEY_LIMIT = 1500

_RE_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_RE_STATE = re.compile(r"^[A-Z]{2}$")
_RE_CATEGORY = re.compile(r"^[a-z0-9_]{1,64}$")
_RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class FilterError(Exception):
    """受控过滤参数拒绝（code + detail）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


def score_values_of(bands) -> list[int]:
    """score_band 名称列表 → 去重排序的 raw review_score 值集（bad=1-2/mid=3/good=4-5）。"""
    if not isinstance(bands, (list, tuple)) or not bands:
        raise FilterError("BANDS_EMPTY", "score_band 必须为非空数组")
    if len(bands) > MAX_BANDS:
        raise FilterError("TOO_MANY_BANDS", str(len(bands)))
    values: set[int] = set()
    for b in bands:
        if b not in SCORE_BAND_MAP:
            raise FilterError("UNKNOWN_BAND", str(b)[:24])
        lo, hi = SCORE_BAND_MAP[b]
        values.update(range(lo, hi + 1))
    return sorted(values)


def parse_months(values) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple)):
        raise FilterError("MONTHS_NOT_ARRAY", type(values).__name__)
    if len(values) > MAX_MONTHS:
        raise FilterError("TOO_MANY_MONTHS", str(len(values)))
    out: list[str] = []
    for v in values:
        s = str(v)
        if not _RE_MONTH.match(s):
            raise FilterError("BAD_MONTH", s[:16])
        if s not in out:
            out.append(s)
    return sorted(out)


def parse_states(values) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple)):
        raise FilterError("STATES_NOT_ARRAY", type(values).__name__)
    if len(values) > MAX_STATES:
        raise FilterError("TOO_MANY_STATES", str(len(values)))
    out: list[str] = []
    for v in values:
        s = str(v)
        if not _RE_STATE.match(s):
            raise FilterError("BAD_STATE", s[:16])
        if s not in out:
            out.append(s)
    return sorted(out)


def parse_categories(values) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple)):
        raise FilterError("CATEGORIES_NOT_ARRAY", type(values).__name__)
    if len(values) > MAX_CATEGORIES:
        raise FilterError("TOO_MANY_CATEGORIES", str(len(values)))
    out: list[str] = []
    for v in values:
        s = str(v)
        if not _RE_CATEGORY.match(s):
            raise FilterError("BAD_CATEGORY", s[:24])
        if s not in out:
            out.append(s)
    return sorted(out)


def parse_window(start, end) -> tuple[str | None, str | None]:
    """半开区间 [start, end)；两端可选但成对给出时须 start<end。"""
    start = str(start) if start else None
    end = str(end) if end else None
    for name, v in (("window_start", start), ("window_end", end)):
        if v and not _RE_DATE.match(v):
            raise FilterError("BAD_DATE", f"{name}={v[:16]}")
    if start and end and not (start < end):
        raise FilterError("WINDOW_NOT_HALF_OPEN", f"{start} !< {end}")
    return start, end


def parse_logistics(groups) -> list[str]:
    if not isinstance(groups, (list, tuple)) or not groups:
        raise FilterError("LOGISTICS_EMPTY", "logistics 必须为非空数组")
    if len(groups) > 3:
        raise FilterError("TOO_MANY_LOGISTICS", str(len(groups)))
    out: list[str] = []
    for g in groups:
        if g not in LOGISTICS_GROUPS:
            raise FilterError("UNKNOWN_LOGISTICS_GROUP", str(g)[:24])
        if g not in out:
            out.append(g)
    return sorted(out)


@dataclass
class EvidenceFilterSpec:
    """评论证据过滤规格（raw review_score 口径；与订单 D04 统计口径严格分离）。"""

    score_values: list[int] = field(default_factory=list)
    logistics_groups: list[str] = field(default_factory=list)
    months: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    window_start: str | None = None
    window_end: str | None = None

    def order_business_params(self) -> dict:
        """可传入 m4_doris_client.render_template 的订单级业务过滤参数
        （score_band/logistics 不进入订单统计——M16 恒按 cohort D04 代表评分）。"""
        params: dict = {}
        if self.categories:
            params["CATEGORY_LIST"] = self.categories
        if self.months:
            if len(self.months) != 1:
                raise FilterError("COHORT_MONTHS_ARRAY_UNSUPPORTED",
                                  "订单 cohort 模板仅支持单月（EXTRA_CLAUSE PURCHASE_YM）")
            params["PURCHASE_YM"] = self.months[0]
        if self.states:
            params["STATE_LIST"] = self.states
        if self.window_start:
            params["WINDOW_START"] = self.window_start
        if self.window_end:
            params["WINDOW_END"] = self.window_end
        return params

    def business_clauses(self, *, include_logistics: bool = True,
                         include_band: bool = True) -> list[str]:
        """evidence 面业务过滤子句（o=order_scope 别名；e=evidence 别名）。"""
        clauses: list[str] = []
        if include_band and self.score_values:
            clauses.append("e.review_score IN (" + ", ".join(str(v) for v in self.score_values) + ")")
        if include_logistics and self.logistics_groups:
            parts = []
            for g in self.logistics_groups:
                if g == "other":
                    parts.append("o.m13_eligible = 0")
                else:
                    parts.append(f"(o.m13_eligible = 1 AND o.late_group = '{g}')")
            clauses.append("(" + " OR ".join(parts) + ")")
        if self.months:
            inlist = ", ".join("'" + m + "'" for m in self.months)
            clauses.append(f"o.purchase_ym IN ({inlist})")
        if self.states:
            inlist = ", ".join("'" + s + "'" for s in self.states)
            clauses.append(f"o.customer_state IN ({inlist})")
        if self.categories:
            inlist = ", ".join("'" + c + "'" for c in self.categories)
            clauses.append("EXISTS (SELECT 1 FROM commerce_dw.m4_v_category_member m "
                           f"WHERE m.order_id = o.order_id AND m.category IN ({inlist}))")
        if self.window_start:
            clauses.append(f"o.purchase_ts >= '{self.window_start} 00:00:00'")
        if self.window_end:
            clauses.append(f"o.purchase_ts < '{self.window_end} 00:00:00'")
        return clauses

    @staticmethod
    def from_structured_filter(sf: dict) -> "EvidenceFilterSpec":
        """从冻结 cases.json structured_filter 形状构造（数组严格解析）。

        score_band/logistics 仅属证据面过滤：键存在时必须为非空合法数组；
        键缺省（如订单 cohort 边界 B1..B9）→ 空集（不施加该过滤）。"""
        if not isinstance(sf, dict):
            raise FilterError("FILTER_NOT_OBJECT", type(sf).__name__)
        unknown = sorted(set(sf) - {"score_band", "logistics", "purchase_ym",
                                     "customer_state", "categories",
                                     "window_start", "window_end"})
        if unknown:
            raise FilterError("UNKNOWN_FILTER_KEYS", ",".join(unknown)[:80])
        bands = sf.get("score_band")
        groups = sf.get("logistics")
        return EvidenceFilterSpec(
            score_values=(score_values_of(bands) if bands not in (None, []) else []),
            logistics_groups=(parse_logistics(groups) if groups not in (None, []) else []),
            months=parse_months(sf.get("purchase_ym")),
            states=parse_states(sf.get("customer_state")),
            categories=parse_categories(sf.get("categories")),
            window_start=(sf.get("window_start") or None),
            window_end=(sf.get("window_end") or None))


def _from_and_join(spec: EvidenceFilterSpec, *, include_band: bool,
                   include_logistics: bool) -> str:
    clauses = ["e.review_score BETWEEN 1 AND 5"]
    clauses += spec.business_clauses(include_band=include_band,
                                     include_logistics=include_logistics)
    return ("FROM commerce_dw.m4_v_review_evidence e "
            "JOIN commerce_dw.m4_v_order_scope o ON o.order_id = e.order_id "
            "WHERE " + " AND ".join(clauses))


def candidate_keys_sql(spec: EvidenceFilterSpec, limit: int = DEFAULT_KEY_LIMIT) -> str:
    """全量候选 review_key（同业务过滤；**明确包含空正文评论**——text 列不参与过滤）。"""
    if not (1 <= int(limit) <= DEFAULT_KEY_LIMIT):
        raise FilterError("BAD_LIMIT", str(limit))
    return ("SELECT DISTINCT e.review_key " + _from_and_join(spec, include_band=True,
                                                              include_logistics=True)
            + f" LIMIT {int(limit)}")


def indexed_keys_sql(spec: EvidenceFilterSpec, limit: int = DEFAULT_KEY_LIMIT) -> str:
    """已索引候选 review_key（index_ready=1；⊆800 当前激活索引映射）。"""
    if not (1 <= int(limit) <= DEFAULT_KEY_LIMIT):
        raise FilterError("BAD_LIMIT", str(limit))
    return ("SELECT DISTINCT e.review_key " + _from_and_join(spec, include_band=True,
                                                              include_logistics=True)
            + " AND e.index_ready = 1"
            + f" LIMIT {int(limit)}")


def candidate_counts_sql(spec: EvidenceFilterSpec) -> str:
    """三路计数分列（单行聚合）：
    - candidate_reviews_total：全量候选（同业务过滤；**明确包含空正文评论**）；
    - loaded_sanitized_nonempty：已加载 800 语料内 sanitized_text 非空（≠全量原文非空数——
      当前视图未投影全量原文非空 flag，诚实分列不冒充）；
    - candidate_reviews_indexed：当前激活索引映射内（≤800，index_ready=1）。"""
    where = _from_and_join(spec, include_band=True, include_logistics=True)
    return ("SELECT COUNT(DISTINCT e.review_key) AS candidate_reviews_total, "
            "COUNT(DISTINCT CASE WHEN e.sanitized_text IS NOT NULL "
            "AND LENGTH(TRIM(e.sanitized_text)) > 0 THEN e.review_key END) "
            "AS loaded_sanitized_nonempty, "
            "COUNT(DISTINCT CASE WHEN e.index_ready = 1 THEN e.review_key END) "
            "AS candidate_reviews_indexed " + where + " LIMIT 1")
