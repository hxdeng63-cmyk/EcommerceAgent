"""M6-B1 分析面 analysis_surface_v1（所有权：services/analysis_surface.py；新文件）。

五个独立分析工具（全部经既有应用只读工厂 + 既有 sql_guard，真实 DW 只读；本批不接默认聊天/FactRef 旧源码，
默认接线留 B5）：rfm_segment / customer_cohort_retention / abc_product / abc_category / abc_seller。

公开接口：
    run_tool(tool, *, connection_factory=None, profile_path=None, **params) -> dict（JSON 可序列化 envelope）
    工具参数白名单见 SPECS；调用方不得传 SQL/DB/路径/任意阈值（param_unknown → 拒绝，零连接）。

身份与守卫链（每一步都是既有已签机制，不改任何既有源）：
  - 父身份：core8_cand_adapter._verified_parent()（M19 绑定 SHA 固定）== registry20.ROOT_ADOPTED["parent_514"]
    == 父 manifest 真实字节/内容（db/data_version）；
  - 连接：services.commerce_metric_entry.readonly_factory(profile_path)（f92 plan SHA 固定 = 范围声明；零 root/.env 回退）；
    仅取 factory.public_status()（无密钥）核 ready 与 DV；本模块绝不读/打印/复制/哈希私有 profile；
  - SQL：本批 5 个固定模板文件（services/sql/analysis_*.sql，"-- @stmt:" 分段）；参数经严格白名单渲染为字面量；
    每条渲染后的语句执行前必须通过 services.sql_guard.validate_sql(allowed_views={dwd_fact_order, dwd_fact_order_item,
    dim_customer, bridge_order_category} ⊆ f92 十对象, app_db=父库)；守卫拒绝即 guard_rejected，零执行；
  - 漂移：依赖的既有源码 SHA 必须 == 范围 immutable_source_witnesses（dependency_drift → 连接前拒绝）；
    profile 公开 DV ≠ 父 DV → dv_drift。

合同修正（root 四条，落在本文件与模板中，冻结草稿不改）：
  B1-ASOF-TIMESTAMP   观察截止用真实 TIMESTAMP 列 dwd_fact_order.order_delivered_customer_date，半开
                      delivered_ts < as_of 00:00:00；不用 DATE 级 m4_v_order_scope.delivered_date；as_of 当日及之后送达不入。
  B1-LOOKBACK-WINDOW  effective_start = max(start, as_of - lookback_days)（显式交集）；控制 SQL 用请求 start 计数被交集排除的订单/金额。
  B1-EXACT-TIERS      精确三分位：tier(v) 由"严格更优值的客户数" b 决定：b*3<n→1；b*3<2n→2；否则 3（整数精确比较）；
                      R 低优（b=#R<v），F/M 高优（b=#F>v）；同值同档（tier 只依赖值）；全同值→全 2 且 degenerate；
                      小人口确定：n=1→退化 2；n=2 两值→1,2；n=3 三值→1,2,3。
  B1-CONSERVATION-BASELINE 独立控制 SQL（同谓词、不按客户/键分组）与主查询 Decimal 精确对账；排除项显式计数；
                      零金额订单经订单级非倍增 LEFT JOIN 保留；全局 M01/M02 锚仅在谓词确实一致时比较。
金额口径：RFM M / ABC product / ABC seller = SUM(i.price) WHERE price_valid=1（M01 口径；不含运费/支付）；
ABC category = bridge_order_category.item_amount，构建器 etl/d06_transform_dq.py L632-643 = 同口径 price 在
(order_id, category) 粒度预聚合 —— 等价性在运行时用独立总额与粒度检查**证明**，不成立则拒绝，绝不冒称 M01。

M6-B2（revision2；B1 五工具行为与归档旧字节保持不变；sales_decomp 规则与 SQL 不变）同一 analysis_surface_v1 契约、同一工厂/守卫链：
  logistics_compare  §11.5 late/on_time × 代表评分差评率（rule_version analysis_rules_v2）：组维度取自已签视图 m4_v_order_scope（late_group /
                     m13_eligible），**评分一律按 review_event_v1**：评论事件可观察 iff creation 与 answer 均已知、creation<=answer、两者均严格 < as_of 00:00:00
                     （问卷创建时间不是评分已知时间）；资格过滤**先于**已签 D04 排序（score_valid=1、非空 answer 优先、answer DESC、review_key DESC），
                     早的合格 answer 不会被晚的未来 answer 遮住；未知/矛盾/未来事件显式计数；视图的全历史评分字段不再读取。
                     每组全组订单数 + rated/unrated 分列；Wilson 95% 单组区间；差值（百分点）；任一组 rated<30 → exploratory；非因果。
  anomaly_scan        各家族（订单维度/代表评分/评论事件/明细/支付/州/品类）**独立按月聚合**后按月键合并；基线 = [start, as_of) 内完整自然月且严格早于
                     目标月（不足 3 → baseline_unavailable）；规则 robust_z_mad_v2（None 安全：每指标有效基线 <3 → 不可判定，不进候选解释；MAD==0 → 不可判定）；
                     目标月订单<30 → exploratory；评论派生量同 review_event_v1；候选解释只引用可观察协变量，非因果；不编造成本/退款/敞口。
  sales_decomp        两期非重叠顺序 (category, translated_flag) 价量顺序拆解 sequential_volume_price_v1（未舍入 Decimal）：revision2 未改（SQL 只读）。
  观察截止同 B1：order_delivered_customer_date < as_of 00:00:00（真实 TIMESTAMP 半开）；as_of 是观察时间，与 DV 分开。
  对象仍在 f92 十对象内（追加 m4_v_order_scope / dwd_fact_payment / dwd_fact_review）；无 dim_category/dim_seller/geo。
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from sql_guard import SqlGuardError, validate_sql  # noqa: E402  既有已批只读守卫（不改）

CONTRACT = "analysis_surface_v1"
RULE_VERSION = "analysis_rules_v1"
# M6-B2 revision2：评论事件可观察规则改变的工具单独版本化为 analysis_rules_v2；B1 五工具与 sales_decomp 含义不变（v1）
RULE_VERSION_BY_TOOL = {"logistics_compare": "analysis_rules_v2", "anomaly_scan": "analysis_rules_v2"}
SURFACE_VERSION = "analysis_surface@1"
STAGE = "M6-B1"
B2_STAGE = "M6-B2"
PRODUCER_SESSION = "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6"
PLAN_SHA256_EXPECTED = "f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33"
B1_TOOLS = ("rfm_segment", "customer_cohort_retention", "abc_product", "abc_category", "abc_seller")
B2_TOOLS = ("logistics_compare", "anomaly_scan", "sales_decomp")
TOOLS = B1_TOOLS + B2_TOOLS
# 候选库内 B1 只读对象 ⊆ f92 十对象（ops/doris/prepare_readonly_514.SELECT_OBJECTS）；不扩权
B1_OBJECTS = frozenset({"dwd_fact_order", "dwd_fact_order_item", "dim_customer", "bridge_order_category"})
# B2 追加三个 f92 既有对象（支付/评价/已签 M4 订单范围视图）——仍在十对象内，无 dim_category/dim_seller/geo
B2_OBJECTS = frozenset({"m4_v_order_scope", "dwd_fact_payment", "dwd_fact_review"})
ALLOWED_OBJECTS = B1_OBJECTS | B2_OBJECTS
TEMPLATES = {
    "rfm_segment": "services/sql/analysis_rfm.sql",
    "customer_cohort_retention": "services/sql/analysis_customer_cohort.sql",
    "abc_product": "services/sql/analysis_abc_product.sql",
    "abc_category": "services/sql/analysis_abc_category.sql",
    "abc_seller": "services/sql/analysis_abc_seller.sql",
    "logistics_compare": "services/sql/analysis_logistics_compare.sql",
    "anomaly_scan": "services/sql/analysis_anomaly_scan.sql",
    "sales_decomp": "services/sql/analysis_sales_decomp.sql",
}
# 本模块依赖的既有源（范围 immutable_source_witnesses 子集）；漂移即连接前拒绝
DEPENDENCY_WITNESSES = {
    "services/commerce_metric_entry.py": "3b484b42cab1ce68f4d8bd15c32f3554ee37e2c6d11317b997cfe73854f1c2e4",
    "services/commerce_runtime_readonly.py": "15f1621d3451815a0d9b491cd0b16b17fd123c4adcb27b010d9b1142b78755e3",
    "services/sql_guard.py": "69056fd58f8939d95e318e4a627cd4efa47aefc694dca222e26c968750f83799",
    "services/commerce_metric_expansion/registry20.py": "a62ce028c0ae2860f8cc43bacab5aab805defb3db67d2135b24784553d5f9119",
    "ops/doris/prepare_readonly_514.py": "5c9eed079b7109e7b7223834450a268aff33da5b721b2679a5366c83ba2319de",
    "etl/d06_transform_dq.py": "12ac80ee5675a9f0ee129e3d16eaa3e6442cdda49333681f66a10a6cd1102c20",
    # B2：物流/异常依赖的已签视图定义（D04 代表评分排序 + m13_eligible + late_group 在此定义；漂移即拒）
    "services/sql/cand/m4_order_scope.sql": "d53174eebb7924dd9524357fcbe8cdb18cb5a2fa23e24004e86d57690d8a40b8",
}
# 已签全局锚（仅作实施期对账；只在谓词确实一致时比较；本批不重算、不声称相等）
ANCHORS_REL = "docs/implementation/DV-02/revision2/dq10_ext_result.json"
BRIDGE_BUILDER = {
    "path": "etl/d06_transform_dq.py",
    "lines": "L632-643",
    "sha256": "12ac80ee5675a9f0ee129e3d16eaa3e6442cdda49333681f66a10a6cd1102c20",
    "expr": "SUM(i.price) WHERE i.price_valid=1 GROUP BY (order_id, category, translated_flag) over ALL orders",
}
# ---- B2 固定版本化项目规则（非行业唯一标准；随规则变更递增）----
WILSON_Z95 = 1.959963984540054  # 双侧 95%（正态分位）
LOW_N_RULE = {
    "rule": "low_n_rule_v1",
    "min_rated": 30,
    "source": "config/metrics/commerce_metrics_m4_v1.json cohort_rules.low_n_rule",
}
ANOMALY_METRICS = ("delivered_orders", "delivered_amount", "avg_item_price", "late_rate", "bad_review_rate")
ANOMALY_BASELINE_MONTHS = (3, 6, 12)
ANOMALY_MIN_BASELINE = 3  # 可用基线月不足 → baseline_unavailable（显式）
ANOMALY_K = ("2.0", "2.5", "3.0")
ANOMALY_RULE = {
    "method": "robust_z_mad_v2",
    "scale": "1.4826 * MAD",
    "threshold": "k * 1.4826 * MAD(baseline)",
    "anomaly": "|x - median(baseline)| > threshold",
    "degenerate": "MAD == 0 (constant/zero baseline) -> anomaly undeterminable (null)",
    "baseline_none": "None (undefined) baseline values are dropped before median/MAD; effective baseline_n_valid exposed; < 3 valid -> baseline_unavailable (anomaly null, excluded from explanations)",
    "low_sample": "target-month delivered orders < 30 -> exploratory flag (result still computed)",
    "min_target_orders": 30,
    "v1_to_v2": "v1 raised TypeError on None baseline values; v2 is None-safe and requires >= 3 VALID baseline observations per metric",
}
# M6-B2 revision2（独审 B-1 / root 时间可观察 hold）：评论事件可观察规则（物流与异常一致）
REVIEW_EVENT_POLICY = {
    "version": "review_event_v1",
    "observed_iff": "review_creation_date AND review_answer_timestamp both known AND creation <= answer AND both strictly < as_of 00:00:00",
    "known_time": "the score/comment is observed at the RESPONSE (answer) event time; questionnaire creation time alone is NOT a known time for the score",
    "exclusions": [
        "unknown_timestamp (creation or answer NULL)",
        "date_contradiction (creation > answer)",
        "future_event (creation or answer on/after as_of)",
    ],
    "no_fallback": "no fallback invents a known response time; excluded events are counted, never silently dropped",
    "ordering": "eligibility applied BEFORE the signed D04 ordering (score_valid=1, nonnull-answer priority, answer DESC, review_key DESC); an earlier eligible answer survives a later ineligible future answer",
    "view_usage": "m4_v_order_scope used only for order/logistics dimensions; its whole-history score fields are never read as an as_of rating source",
}
SALES_DECOMP_RULE = {
    "method": "sequential_volume_price_v1",
    "order": "volume first at base-period average price, then price at current-period quantity",
    "volume_effect": "(Qb - Qa) * Pa",
    "price_effect": "Qb * (Pb - Pa)",
    "Pa": "Aa / Qa (Decimal, local precision 50, unrounded)",
    "new_lost": "new (absent in A): new_category_effect = delta; lost (absent in B): lost_category_effect = delta; no price/quantity split",
    "residual": "delta_c - (volume_c + price_c) for present_both (division-precision remainder only); 0 for new/lost",
    "identity": "volume + price + new + lost + residual == delta",
    "tolerance_abs": "1e-9",
}
SALES_UNKNOWN_SENTINEL = "UNKNOWN"  # 桥表构建器哨兵（无品类商品）
TRANSLATED_FLAG_SEMANTICS = {
    "1": "english_translation (bridge stores the translated English name)",
    "0": "portuguese_original (bridge stores the untranslated PT original)",
    "-1": "unknown_sentinel (builder maps missing product category to 'UNKNOWN')",
}
UNKNOWN_KEY_SENTINEL = "(unknown)"

DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
YM_RE = re.compile(r"^[0-9]{4}-[0-9]{2}$")
PARAM_RE = re.compile(r":([a-z_]+)")
IDENT_SAFE_RE = re.compile(r"^[A-Za-z0-9_ .|,()'%\-]+$")  # 渲染后字面量只含这些字符（防御性，不是安全边界）

SPECS = {
    "rfm_segment": {
        "required": ("start", "as_of"),
        "optional": {"lookback_days": (None, 90, 180, 365), "r_unit": ("natural_day",), "tiers": ("tertiles_3",)},
        "defaults": {"lookback_days": None, "r_unit": "natural_day", "tiers": "tertiles_3"},
    },
    "customer_cohort_retention": {
        "required": ("cohort_start", "cohort_end", "as_of"),
        "optional": {"max_relative_month": (6, 12, 24), "activity": ("cumulative_repeat", "monthly_active")},
        "defaults": {"max_relative_month": 12, "activity": "cumulative_repeat"},
    },
    "abc_product": {
        "required": ("start", "as_of"),
        "optional": {"thresholds": ("cum80_95",), "unknown_key_policy": ("row_unknown_keep", "row_unknown_exclude")},
        "defaults": {"thresholds": "cum80_95", "unknown_key_policy": "row_unknown_keep"},
    },
    # ---- B2 ----
    "logistics_compare": {
        "required": ("start", "as_of"),
        "optional": {"interval": ("wilson_95",), "low_n": (30,)},
        "defaults": {"interval": "wilson_95", "low_n": 30},
    },
    "anomaly_scan": {
        "required": ("start", "as_of", "target_month"),
        "optional": {"metric": ANOMALY_METRICS + ("all",), "baseline_months": ANOMALY_BASELINE_MONTHS, "k": ANOMALY_K},
        "defaults": {"metric": "all", "baseline_months": 6, "k": "2.5"},
    },
    "sales_decomp": {"required": ("start_a", "end_a", "start_b", "end_b", "as_of"), "optional": {}, "defaults": {}},
}
SPECS["abc_category"] = dict(SPECS["abc_product"])
SPECS["abc_seller"] = dict(SPECS["abc_product"])
ABC_KEY = {
    "abc_product": ("product_key", "product_amount", "(unknown)"),
    "abc_category": ("category_key", "category_amount", "UNKNOWN"),  # 构建器哨兵：无品类商品
    "abc_seller": ("seller_key", "seller_amount", "(unknown)"),
}
ABC_THRESHOLDS = {"cum80_95": (Decimal(80), Decimal(95))}


class SurfaceRefused(Exception):
    """受控拒绝（code + 脱敏 detail）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:300])
        self.code, self.detail = code, str(detail)[:200]


# --------------------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------------------
def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _repo_rel(rel: str) -> Path:
    q = Path(rel)
    if q.is_absolute() or ".." in q.parts:
        raise SurfaceRefused("path_invalid", rel[:80])
    p = (REPO / q).resolve(strict=False)
    if REPO.resolve(strict=False) not in p.parents:
        raise SurfaceRefused("path_invalid", rel[:80])
    return p


def _dec(v):
    """Doris DECIMAL(Decimal) 原样；int→Decimal；float/str→Decimal(str)；None 透传。"""
    if v is None or isinstance(v, Decimal):
        return v
    if isinstance(v, bool):
        raise SurfaceRefused("type_invalid", "bool")
    if isinstance(v, int):
        return Decimal(v)
    return Decimal(str(v))


def _jsonable(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat(sep=" ") if isinstance(v, _dt.datetime) else v.isoformat()
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return v


def _date(v, name: str, code: str = "window_invalid") -> _dt.date:
    """窗参数只接受规范 ASCII YYYY-MM-DD（Python>=3.11 fromisoformat 另接受 YYYYMMDD/星期日——一律拒绝）。"""
    if isinstance(v, Path) or not isinstance(v, str) or DATE_RE.fullmatch(v) is None:
        raise SurfaceRefused(code, f"{name}={v!r}"[:120])
    try:
        return _dt.date.fromisoformat(v)
    except ValueError:
        raise SurfaceRefused(code, f"{name}={v}") from None


def _month_add(ym01: str, k: int) -> _dt.date:
    d = _dt.date.fromisoformat(ym01)
    y, m = d.year + (d.month - 1 + k) // 12, (d.month - 1 + k) % 12 + 1
    return _dt.date(y, m, 1)


# --------------------------------------------------------------------------------------
# 参数白名单
# --------------------------------------------------------------------------------------
def validate_params(tool: str, params: dict) -> dict:
    if tool not in SPECS:
        raise SurfaceRefused("tool_invalid", repr(tool)[:60])
    spec = SPECS[tool]
    allowed = set(spec["required"]) | set(spec["optional"])
    extra = sorted(k for k in params if k not in allowed)
    if extra:
        raise SurfaceRefused("param_unknown", ",".join(extra)[:120])  # 任意 SQL/DB/路径/阈值到不了这里
    for k in spec["required"]:
        if k not in params or params[k] is None:
            raise SurfaceRefused("param_missing", k)
    out = dict(spec["defaults"])
    for k, enum in spec["optional"].items():
        if k in params and params[k] is not None:
            v = params[k]
            if all(
                x is None or (isinstance(x, int) and not isinstance(x, bool)) for x in enum
            ):  # int 枚举（可含 None：lookback_days）
                if isinstance(v, bool) or not isinstance(v, int) or v not in enum:
                    raise SurfaceRefused(f"{k}_invalid", repr(v)[:40])
            elif (
                not isinstance(v, str) or v not in enum
            ):  # str 枚举（r_unit/tiers/activity/thresholds/unknown_key_policy/interval/metric/k）
                raise SurfaceRefused(f"{k}_invalid", repr(v)[:40])
            out[k] = v
    for k in spec["required"]:
        out[k] = params[k]
    return out


# --------------------------------------------------------------------------------------
# 模板装载/渲染（渲染后必须过守卫）
# --------------------------------------------------------------------------------------
_STMT_MARK = re.compile(r"^\s*--\s*@stmt:\s*([a-z_]+)\s*$")


def load_template(tool: str) -> tuple[dict, str, str]:
    """返回 ({stmt_name: sql}, 模板相对路径, 模板 SHA256)。注释行丢弃；每段恰一条语句（无分号）。"""
    rel = TEMPLATES[tool]
    p = _repo_rel(rel)
    if not p.is_file():
        raise SurfaceRefused("template_missing", rel)
    raw = p.read_text(encoding="utf-8")
    stmts, name, buf = {}, None, []
    for ln in raw.splitlines():
        m = _STMT_MARK.match(ln)
        if m:
            if name is not None:
                stmts[name] = "\n".join(buf).strip().rstrip(";").strip()
            name, buf = m.group(1), []
            continue
        if name is None:
            continue
        s = ln.strip()
        if not s or s.startswith("--"):
            continue
        buf.append(ln)
    if name is not None:
        stmts[name] = "\n".join(buf).strip().rstrip(";").strip()
    for n, s in stmts.items():
        if not s or ";" in s:
            raise SurfaceRefused("template_invalid", f"{n}:{rel}")
    if not stmts:
        raise SurfaceRefused("template_invalid", rel)
    return stmts, rel, _sha_file(p)


def render(stmt_sql: str, *, db: str, literals: dict) -> str:
    """{CAND_DB} → `db`；:name → 已验证字面量。渲染后不得残留任何 :name；单语句。"""
    if not isinstance(db, str) or re.fullmatch(r"commerce_dw_cand_g[0-9a-f]{12}", db) is None:
        raise SurfaceRefused("db_invalid", str(db)[:40])
    sql = stmt_sql.replace("{CAND_DB}", f"`{db}`")
    set(PARAM_RE.findall(sql))

    def sub(m):
        k = m.group(1)
        if k not in literals:
            raise SurfaceRefused("template_invalid", f"literal {k} missing")
        return literals[k]

    sql = PARAM_RE.sub(sub, sql)
    if PARAM_RE.search(sql) or "{" in sql or "}" in sql or ";" in sql:
        raise SurfaceRefused("template_invalid", "placeholder/brace/semicolon residue")
    return " ".join(sql.split())


def _lit_date(d: _dt.date) -> str:
    return f"'{d.isoformat()}'"


def _lit_ts(d: _dt.date) -> str:
    return f"'{d.isoformat()} 00:00:00'"


def _lit_int(n: int) -> str:
    return str(int(n))


def _lit_str(s: str) -> str:
    if "'" in s or "\\" in s or not IDENT_SAFE_RE.fullmatch(s):
        raise SurfaceRefused("literal_invalid", s[:40])
    return f"'{s}'"


def guard(sql: str, db: str):
    """既有已批守卫：AST 只读 + 对象白名单（B1 四对象 + B2 三对象 ⊆ f92 十对象）+ app_db=父库。拒绝 → guard_rejected。"""
    try:
        return validate_sql(sql, allowed_views=ALLOWED_OBJECTS, app_db=db)
    except SqlGuardError as e:
        raise SurfaceRefused("guard_rejected", e.code) from None


def _run(cur, name: str, sql: str, db: str, log: list):
    g = guard(sql, db)  # 执行前守卫（每条）
    rec = {
        "stmt": name,
        "sql": sql,
        "sql_sha256": _sha_text(sql),
        "guard": {"statement_type": g.statement_type, "referenced_views": g.referenced_views, "cte_names": g.cte_names},
    }
    log.append(rec)
    try:
        cur.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [list(r) for r in cur.fetchall()]
    except Exception as e:  # noqa: BLE001 — DB 错误脱敏：只留类型
        raise SurfaceRefused("db_error", f"{name}:{type(e).__name__}") from None
    rec["rows"] = len(rows)
    rec["rows_sha256"] = _sha_text(json.dumps([[str(x) if x is not None else None for x in r] for r in rows]))
    return [dict(zip(cols, r, strict=False)) for r in rows]


def _one(rows, name):
    if len(rows) != 1:
        raise SurfaceRefused("control_shape_invalid", f"{name}:{len(rows)}")
    return rows[0]


# --------------------------------------------------------------------------------------
# 身份：父 DV/manifest + 依赖源 SHA + 工厂公开状态（无密钥）
# --------------------------------------------------------------------------------------
def _verified_parent() -> dict:
    from services.commerce_metric_expansion import core8_cand_adapter as C8
    from services.commerce_metric_expansion import registry20 as R20

    par = C8._verified_parent()  # 既有已签：M19 绑定 SHA 固定 → 父 manifest 真实字节+内容
    ra = R20.ROOT_ADOPTED["parent_514"]
    if (par["db"], par["data_version"], par["manifest"], par["manifest_sha256"]) != (
        ra["db"],
        ra["data_version"],
        ra["manifest_path"],
        ra["manifest_sha256"],
    ):
        raise SurfaceRefused("dv_drift", "binding parent != registry20 root-adopted parent")
    return {
        "parent_db": par["db"],
        "parent_data_version": par["data_version"],
        "parent_manifest_path": par["manifest"],
        "parent_manifest_sha256": par["manifest_sha256"],
        "fact_binding_sha256": C8.BINDING_SHA_EXPECTED,
        "parent_access": par.get("access"),
    }


def _dependency_witnesses() -> dict:
    out = {}
    for rel, exp in DEPENDENCY_WITNESSES.items():
        p = _repo_rel(rel)
        got = _sha_file(p) if p.is_file() else None
        out[rel] = {"sha256": got, "expected": exp, "match": got == exp}
    if not all(v["match"] for v in out.values()):
        bad = [k for k, v in out.items() if not v["match"]]
        raise SurfaceRefused("dependency_drift", ",".join(bad)[:160])
    return out


def _factory(connection_factory, profile_path):
    import commerce_metric_entry as ME

    if ME.PLAN_SHA256 != PLAN_SHA256_EXPECTED:
        raise SurfaceRefused("dv_drift", "entry plan sha != scope f92")
    if connection_factory is None:
        connection_factory = ME.readonly_factory(profile_path=profile_path)  # 唯一连接来源；零 root/.env 回退
    if not callable(connection_factory):
        raise SurfaceRefused("connection_factory_required", "pass a callable DB-API factory")
    return connection_factory, ME.PLAN_SHA256


def _public_status(factory) -> dict:
    fn = getattr(factory, "public_status", None)
    if not callable(fn):
        return {"available": False}
    try:
        st = fn()
    except Exception as e:  # noqa: BLE001
        raise SurfaceRefused("factory_not_ready", type(e).__name__) from None
    pub = {k: st.get(k) for k in ("ready", "code", "user", "network_host", "port", "plan_sha256")}
    pub["target"] = st.get("target")
    pub["available"] = True
    if not st.get("ready"):
        raise SurfaceRefused("factory_not_ready", str(st.get("code"))[:60])
    return pub


def _anchors(parent: dict) -> dict:
    p = _repo_rel(ANCHORS_REL)
    a = json.loads(p.read_text(encoding="utf-8"))
    km = (a.get("steps") or {}).get("key_metrics") or {}
    if a.get("db") != parent["parent_db"] or a.get("data_version") != parent["parent_data_version"]:
        raise SurfaceRefused("anchor_drift", "dq10_ext db/dv != parent")
    return {
        "path": ANCHORS_REL,
        "sha256": _sha_file(p),
        "m01_delivered_revenue": _dec(km.get("m01_delivered_revenue")),
        "m02_delivered_orders": int(km.get("m02_delivered_orders")),
    }


# --------------------------------------------------------------------------------------
# 纯函数：精确三分位 / ABC 分层 / cohort 单元格（可在合成行上做性质测试）
# --------------------------------------------------------------------------------------
def tercile_assign(values: list, better: str) -> tuple[list, bool]:
    """精确三分位。values 任意可比较（int/Decimal/str）；better='lower'（R）或 'higher'（F/M）。
    b(v) = 严格更优值的个数；tier = 1 若 b*3 < n；2 若 b*3 < 2n；否则 3。全同值 → 全 2, degenerate=True。"""
    if better not in ("lower", "higher"):
        raise SurfaceRefused("tier_rule_invalid", better)
    n = len(values)
    if n == 0:
        return [], False
    cnt = Counter(values)
    if len(cnt) == 1:
        return [2] * n, True
    before = {}
    run = 0
    for v in sorted(cnt):
        before[v] = run
        run += cnt[v]
    out = []
    for v in values:
        b = before[v] if better == "lower" else n - before[v] - cnt[v]
        if b * 3 < n:
            out.append(1)
        elif b * 3 < 2 * n:
            out.append(2)
        else:
            out.append(3)
    return out, False


def tier_ranges(values: list, tiers: list) -> dict:
    rng = {}
    for v, t in zip(values, tiers, strict=False):
        lo, hi = rng.get(t, (v, v))
        rng[t] = (min(lo, v), max(hi, v))
    return {str(t): [lo, hi] for t, (lo, hi) in sorted(rng.items())}


def abc_tier(rows: list, thresholds: tuple, unknown_policy: str, sentinel: str) -> dict:
    """ABC 80/95：按**前一累计占比**归属整行（cum_before*100 < 80*total → A；< 95*total → B；否则 C）。
    排序 amount DESC, key ASC（稳定并列）。零金额行自然落尾（cum_before==cum）。Decimal 精确。"""
    a_thr, b_thr = thresholds
    for r in rows:
        if r["amount"] < 0:
            raise SurfaceRefused("negative_amount", r["key"][:40])
    total_all = sum((r["amount"] for r in rows), Decimal(0))
    unknown = [r for r in rows if r["key"] == sentinel]
    n_unknown_amount = sum((r["amount"] for r in unknown), Decimal(0))
    kept = [r for r in rows if not (unknown_policy == "row_unknown_exclude" and r["key"] == sentinel)]
    total = sum((r["amount"] for r in kept), Decimal(0))
    excluded_amount = (
        n_unknown_amount if unknown_policy == "row_unknown_exclude" else Decimal(0)
    )  # keep：unknown 已在 total 内，不重复计
    out_rows, cum = [], Decimal(0)
    if total > 0:
        for r in sorted(kept, key=lambda x: (-x["amount"], x["key"])):
            before = cum
            cum += r["amount"]
            if before * 100 < a_thr * total:
                tier = "A"
            elif before * 100 < b_thr * total:
                tier = "B"
            else:
                tier = "C"
            out_rows.append(
                {
                    "key": r["key"],
                    "amount": r["amount"],
                    "cum_before": before,
                    "cum_after": cum,
                    "cum_share_before": before / total,
                    "cum_share_after": cum / total,
                    "tier": tier,
                }
            )
    boundary = []
    for i, r in enumerate(
        out_rows
    ):  # 跨阈值行 = 使累计占比首次 >= 阈值的行；同时记录下一档首行（草稿端点例两者都可见）
        nxt = out_rows[i + 1] if i + 1 < len(out_rows) else None
        for thr, name in ((a_thr, "A"), (b_thr, "B")):
            if r["cum_before"] * 100 < thr * total <= r["cum_after"] * 100:
                boundary.append(
                    {
                        "key": r["key"],
                        "threshold": f"{thr}%",
                        "boundary": name,
                        "tier": r["tier"],
                        "cum_share_before": r["cum_share_before"],
                        "cum_share_after": r["cum_share_after"],
                        "next_tier_first_key": nxt["key"] if nxt else None,
                        "next_tier": nxt["tier"] if nxt else None,
                    }
                )
    sums = {t: sum((r["amount"] for r in out_rows if r["tier"] == t), Decimal(0)) for t in "ABC"}
    counts = {t: sum(1 for r in out_rows if r["tier"] == t) for t in "ABC"}
    return {
        "total_all_keys": total_all,
        "total": total,
        "n_unknown_keys": len(unknown),
        "n_unknown_amount": n_unknown_amount,
        "excluded_amount": excluded_amount,
        "rows": out_rows,
        "tier_sums": sums,
        "tier_counts": counts,
        "tier_shares": ({t: (sums[t] / total if total > 0 else None) for t in "ABC"}),
        "boundary_rows": boundary,
        "conservation_ok": sum(sums.values(), Decimal(0)) == total and total + excluded_amount == total_all,
        "status": "ok" if total > 0 else "empty_population",
    }


def cohort_cells(
    cohort_month: str,
    size: int,
    active: dict,
    first_repeat: list,
    max_k: int,
    as_of: _dt.date,
    activity: str = "cumulative_repeat",
) -> dict:
    """右截尾：相对月 k 完整可观察 iff cohort_month+(k+1) <= as_of；否则 cell=NULL（非 0）。
    monthly_active[k] = |{c: 月 k 内有可观察已送达订单}| / size；
    cumulative_repeat[k] = |{c: first_repeat_k <= k}| / size（跨月并集，非逐月求和）；k=0 按定义 1.0。
    两个分子/比率都暴露；ratio = 调用方选择的 activity（白名单）。"""
    if activity not in ("cumulative_repeat", "monthly_active"):
        raise SurfaceRefused("activity_invalid", str(activity)[:40])
    upto = -1
    for k in range(0, max_k + 1):
        if _month_add(cohort_month, k + 1) <= as_of:
            upto = k
        else:
            break
    cells = []
    fr = sorted(first_repeat)
    for k in range(0, max_k + 1):
        if k <= upto:
            ma = active.get(k, 0)
            num_cum = size if k == 0 else sum(1 for x in fr if x <= k)
            r_ma, r_cum = (ma / size, num_cum / size) if size else (None, None)
            cells.append(
                {
                    "k": k,
                    "monthly_active": ma,
                    "cumulative_repeat": num_cum,
                    "ratio_monthly_active": r_ma,
                    "ratio_cumulative_repeat": r_cum,
                    "observable": True,
                    "ratio": r_ma if activity == "monthly_active" else r_cum,
                }
            )
        else:
            cells.append(
                {
                    "k": k,
                    "monthly_active": None,
                    "cumulative_repeat": None,
                    "ratio_monthly_active": None,
                    "ratio_cumulative_repeat": None,
                    "observable": False,
                    "ratio": None,
                }
            )
    return {"observable_upto_k": upto, "cells": cells}


# --------------------------------------------------------------------------------------
# B2 纯函数：Wilson 区间 / 稳健阈值 / 顺序分解 / 月序列组装（可在合成行上做性质测试）
# --------------------------------------------------------------------------------------
def wilson_interval(k: int, n: int, z: float = WILSON_Z95):
    """Wilson 评分区间（双侧，默认 95%）。n==0 → (None, None)。返回 (lo, hi) 浮点（计算精度；展示按需舍入）。"""
    import math

    if n is None or n <= 0:
        return None, None
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom
    return max(0.0, center - half), min(1.0, center + half)


def group_stats(k: int, n: int, z: float = WILSON_Z95) -> dict:
    lo, hi = wilson_interval(k, n, z)
    return {
        "numerator": k,
        "denominator": n,
        "rate": (Decimal(k) / Decimal(n)) if n else None,
        "wilson_lo": lo,
        "wilson_hi": hi,
    }


def _median(xs: list):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return None
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / Decimal(2)


def robust_rule(target, baseline: list, k: str):
    """robust_z_mad_v2：None（未定义）基线值先剔除再求 median b、MAD m=median(|x-b|)、scale=1.4826·m、threshold=k·scale；
    anomaly iff |target-b| > threshold。有效基线数 < ANOMALY_MIN_BASELINE → baseline_unavailable（anomaly None，不进候选解释）；
    m==0 → 常量/零基线 → anomaly None；target None → undefined_denominator。Decimal 精确；None 永不变成 0 或 TypeError。"""
    valid = [x for x in baseline if x is not None]
    if len(valid) < ANOMALY_MIN_BASELINE:
        return {
            "status": "baseline_unavailable",
            "anomaly": None,
            "baseline_n_valid": len(valid),
            "baseline_n_dropped_none": len(baseline) - len(valid),
            "min_required": ANOMALY_MIN_BASELINE,
            "method": ANOMALY_RULE["method"],
            "k": k,
        }
    b = _median(valid)
    mad = _median([abs(x - b) for x in valid])
    thr = Decimal(k) * Decimal("1.4826") * mad
    out = {
        "baseline_n_valid": len(valid),
        "baseline_n_dropped_none": len(baseline) - len(valid),
        "median": b,
        "mad": mad,
        "threshold": thr,
        "lower": b - thr,
        "upper": b + thr,
        "method": ANOMALY_RULE["method"],
        "k": k,
    }
    if target is None:
        return {**out, "status": "undefined_denominator", "anomaly": None}
    if mad == 0:
        return {**out, "status": "constant_or_zero_scale", "anomaly": None}
    return {**out, "status": "evaluated", "anomaly": bool(abs(target - b) > thr)}


def review_event_status(creation, answer, as_of_ts: _dt.datetime) -> str:
    """review_event_v1 的 Python 镜像（用于合成 fixture 与独立交叉核对；真实执行在 SQL 模板中）。
    creation/answer 为 datetime 或 None；as_of_ts = as_of 00:00:00。"""
    if creation is None or answer is None:
        return "unknown_timestamp"
    if creation > answer:
        return "date_contradiction"
    if creation >= as_of_ts or answer >= as_of_ts:
        return "future_event"
    return "observed"


def select_representative(rows: list, as_of_ts: _dt.datetime) -> dict:
    """镜像模板 rep CTE：先按事件资格过滤，再在 score_valid=1 的合格事件中按已签 D04 排序取第一行
    （(answer IS NULL) ASC → answer DESC → review_key DESC）。返回 {"score": int|None, "n_events": n, "excluded": {reason: n}}。
    rows: [{review_key, review_score, score_valid, review_creation_date, review_answer_timestamp}]（datetime/None）。"""
    excl, eligible = {}, []
    for r in rows:
        st = review_event_status(r.get("review_creation_date"), r.get("review_answer_timestamp"), as_of_ts)
        if st != "observed":
            excl[st] = excl.get(st, 0) + 1
            continue
        if int(r.get("score_valid") or 0) == 1:
            eligible.append(r)
    if not eligible:
        return {"score": None, "n_events": len(rows), "excluded": excl}
    eligible.sort(key=lambda r: str(r.get("review_key") or ""), reverse=True)  # review_key DESC（稳定基序）
    eligible.sort(
        key=lambda r: (
            r.get("review_answer_timestamp") is None,  # (answer IS NULL) ASC
            -(r["review_answer_timestamp"].timestamp() if r.get("review_answer_timestamp") is not None else 0),
        )
    )  # answer DESC
    return {"score": int(eligible[0]["review_score"]), "n_events": len(rows), "excluded": excl}


def sales_decompose(rows_a: list, rows_b: list, unknown_sentinel: str = SALES_UNKNOWN_SENTINEL) -> dict:
    """顺序分解 sequential_volume_price_v1（未舍入 Decimal，局部精度 50）：按 (category, translated_flag) 键合并两期；
    present_both：volume_c=(Qb-Qa)·Pa，price_c=Qb·(Pb-Pa)，residual_c=Δc-(volume_c+price_c)（仅 Decimal 除法精度残差）；
    新类（A 无）：new_category_effect=Δc；失类（B 无）：lost_category_effect=Δc（二者不做价量拆分，residual=0）；
    每行 volume+price+new+lost+residual == Δ；零金额/未知哨兵/translated_flag 显式。"""
    from decimal import localcontext

    with localcontext() as ctx:
        ctx.prec = 50

        def idx(rows):
            d, by_cat = {}, {}
            for r in rows:
                key = (str(r["category"]), int(r["translated_flag"]))
                if key in d:
                    raise SurfaceRefused("category_flag_conflict", str(key)[:60])
                if (
                    key[0] in by_cat and by_cat[key[0]] != key[1]
                ):  # 同一 category 串在同一期出现两个 flag：桥表异常，拒绝（不静默拆成两键）
                    raise SurfaceRefused("category_flag_conflict", f"{key[0]}:{by_cat[key[0]]} vs {key[1]}")
                by_cat[key[0]] = key[1]
                d[key] = {"qty": _dec(r["qty"]), "amount": _dec(r["amount"]), "orders": int(r["orders"])}
            return d

        A, B = idx(rows_a), idx(rows_b)
        keys = sorted(set(A) | set(B), key=lambda t: (t[0], t[1]))
        out, tot = (
            [],
            {
                "delta": Decimal(0),
                "volume": Decimal(0),
                "price": Decimal(0),
                "residual": Decimal(0),
                "new": Decimal(0),
                "lost": Decimal(0),
            },
        )
        for key in keys:
            a, b = A.get(key), B.get(key)
            qa, qb = (a["qty"] if a else Decimal(0)), (b["qty"] if b else Decimal(0))
            aa, ab = (a["amount"] if a else Decimal(0)), (b["amount"] if b else Decimal(0))
            delta = ab - aa
            vol = price = new = lost = resid = Decimal(0)
            if a is None:
                new, cls = delta, "new_category"
            elif b is None:
                lost, cls = delta, "lost_category"
            else:
                pa = (aa / qa) if qa else Decimal(0)
                pb = (ab / qb) if qb else Decimal(0)
                vol, price = (qb - qa) * pa, qb * (pb - pa)
                resid = delta - (vol + price)
                cls = "present_both"
            classes = [cls]
            if key[0] == unknown_sentinel:
                classes.append("unknown_category")
            if (a is None or a["amount"] == 0) or (b is None or b["amount"] == 0):
                classes.append("zero_amount_period")
            out.append(
                {
                    "category_key": key[0],
                    "translated_flag": key[1],
                    "qty_a": qa,
                    "qty_b": qb,
                    "amount_a": aa,
                    "amount_b": ab,
                    "delta": delta,
                    "volume_effect": vol,
                    "price_effect": price,
                    "new_category_effect": new,
                    "lost_category_effect": lost,
                    "residual": resid,
                    "classes": classes,
                }
            )
            tot["delta"] += delta
            tot["volume"] += vol
            tot["price"] += price
            tot["new"] += new
            tot["lost"] += lost
            tot["residual"] += resid
    tol = Decimal(SALES_DECOMP_RULE["tolerance_abs"])
    out.sort(key=lambda r: (-abs(r["delta"]), r["category_key"], r["translated_flag"]))
    identity = abs((tot["volume"] + tot["price"] + tot["new"] + tot["lost"] + tot["residual"]) - tot["delta"]) < tol
    return {"rows": out, "totals": tot, "conservation_ok": all(abs(r["residual"]) < tol for r in out) and identity}


def assemble_months(
    an_orders: list,
    an_rep: list,
    an_reviews: list,
    an_items: list,
    an_payments: list,
    an_states: list,
    an_categories: list,
) -> dict:
    """各家族**先独立按月聚合**（SQL 已做），这里只按月键合并（无扇出）：派生可观察协变量。
    rated/bad/rep_score_sum 来自 an_rep（事件资格过滤后的 D04 代表），评论行来自 an_reviews（已观察事件）。"""
    M = {}
    for r in an_orders:
        M.setdefault(str(r["ym"]), {})["orders"] = r
    for r in an_rep:
        M.setdefault(str(r["ym"]), {})["rep"] = r
    for r in an_items:
        M.setdefault(str(r["ym"]), {})["items"] = r
    for r in an_payments:
        M.setdefault(str(r["ym"]), {})["payments"] = r
    for r in an_reviews:
        M.setdefault(str(r["ym"]), {})["reviews"] = r
    st, cat = {}, {}
    for r in an_states:
        st.setdefault(str(r["ym"]), {})[r.get("state") or "(unknown)"] = int(r["orders"])
    for r in an_categories:
        cat.setdefault(str(r["ym"]), {})[r["category"]] = _dec(r["amount"])
    out = {}
    for ym, parts in M.items():
        o = parts.get("orders") or {}
        rp = parts.get("rep") or {}
        it = parts.get("items") or {}
        pay = parts.get("payments") or {}
        rv = parts.get("reviews") or {}
        orders = int(o.get("delivered_orders") or 0)
        eligible = int(o.get("m13_eligible_orders") or 0)
        rated = int(rp.get("rated_orders") or 0)  # 该月无已观察代表 → 0（无 rep 行 = 0 rated，不是缺失）
        item_rows = int(it.get("item_rows") or 0)
        amount = _dec(it.get("amount")) if it.get("amount") is not None else Decimal(0)
        states = st.get(ym, {})
        cats = cat.get(ym, {})
        out[ym] = {
            "delivered_orders": orders,
            "delivered_amount": amount,
            "item_rows": item_rows,
            "avg_item_price": (amount / item_rows) if item_rows else None,
            "n_products": int(it.get("n_products") or 0),
            "m13_eligible_orders": eligible,
            "late_orders": int(o.get("late_orders") or 0),
            "late_rate": (Decimal(int(o.get("late_orders") or 0)) / eligible) if eligible else None,
            "rated_orders": rated,
            "bad_1_2_orders": int(rp.get("bad_1_2_orders") or 0),
            "bad_review_rate": (Decimal(int(rp.get("bad_1_2_orders") or 0)) / rated) if rated else None,
            "avg_rep_score": (_dec(rp["rep_score_sum"]) / rated)
            if rated and rp.get("rep_score_sum") is not None
            else None,
            "payment_rows": int(pay.get("payment_rows") or 0),
            "payment_value_observed": _dec(pay["payment_value_sum"])
            if pay.get("payment_value_sum") is not None
            else Decimal(0),
            "orders_with_payment": int(pay.get("orders_with_payment") or 0),
            "review_rows_any": int(rv.get("review_rows_any") or 0),
            "review_rows_valid": int(rv.get("review_rows_valid") or 0),
            "orders_with_review": int(rv.get("orders_with_review") or 0),
            "n_states": len(states),
            "top_state_share": (Decimal(max(states.values())) / orders) if states and orders else None,
            "n_categories": len(cats),
            "top_category_share": (max(cats.values()) / amount) if cats and amount else None,
        }
    return out


COVARIATES = (
    "delivered_orders",
    "delivered_amount",
    "avg_item_price",
    "item_rows",
    "n_products",
    "late_rate",
    "bad_review_rate",
    "avg_rep_score",
    "payment_rows",
    "orders_with_payment",
    "review_rows_any",
    "review_rows_valid",
    "orders_with_review",
    "n_states",
    "top_state_share",
    "n_categories",
    "top_category_share",
)


def eligible_months(months: dict, start: _dt.date, as_of: _dt.date) -> list:
    """完整自然月（月初 >= start 且下月初 <= as_of）且在序列中有记录的月；基线资格据此。"""
    return sorted(
        ym for ym in months if _dt.date.fromisoformat(f"{ym}-01") >= start and _month_add(f"{ym}-01", 1) <= as_of
    )


# --------------------------------------------------------------------------------------
# 主入口
# --------------------------------------------------------------------------------------
def run_tool(tool: str, *, connection_factory=None, profile_path=None, **params) -> dict:
    """analysis_surface_v1 唯一执行入口。拒绝 → status=refused（含到达阶段与已执行语句列表）。
    非预期异常也收敛为 internal_error 拒绝（不带堆栈/DSN），绝不以半成品 envelope 冒充结果。"""
    env = {
        "contract": CONTRACT,
        "surface_version": SURFACE_VERSION,
        "rule_version": RULE_VERSION_BY_TOOL.get(tool, RULE_VERSION),
        "tool": tool,
        "stage": B2_STAGE if tool in B2_TOOLS else STAGE,
        "producer_session": PRODUCER_SESSION,
        "status": "refused",
        "refusal": None,
        "default_integration": False,
        "default_activation": False,
        "sql_executed": [],
        "connection_opened": False,
    }
    try:
        return _run_tool(tool, env, connection_factory, profile_path, params)
    except SurfaceRefused as e:
        env["refusal"] = {"code": e.code, "detail": e.detail}
    except Exception as e:  # noqa: BLE001 — 非预期：只留类型名，收敛为拒绝（测试会据此失败并暴露）
        env["refusal"] = {"code": "internal_error", "detail": type(e).__name__}
    return _jsonable(env)


def _run_tool(tool, env, connection_factory, profile_path, params):
    # 0) 工具/参数（连接前）；NB-4：注入工厂的显式附加来源标志（含受控拒绝；fixture 绝不冒充真 DW）
    injected = connection_factory is not None
    env["provenance"] = {
        "connection_factory_injected": bool(injected),
        "provenance_source": (
            "injected_connection_factory:SYNTHETIC (NOT a real-DW result)"
            if injected
            else "commerce_metric_entry.readonly_factory():REAL_DW"
        ),
    }
    env["data_provenance"] = "injected_connection_factory:SYNTHETIC" if injected else "readonly_factory:REAL_DW"
    P = validate_params(tool, params)
    env["params"] = _jsonable(P)
    # 1) 身份 + 依赖见证（连接前）
    parent = _verified_parent()
    env["provenance"].update({**parent, "dependency_sha256": _dependency_witnesses()})
    db = parent["parent_db"]
    # 2) 语义参数（连接前）
    as_of = _date(P["as_of"], "as_of", "as_of_not_date")
    lit = {"as_of_date": _lit_date(as_of), "as_of_ts": _lit_ts(as_of)}
    window = {
        "end_exclusive": as_of.isoformat(),
        "right_open": True,
        "cutoff_convention": "order_delivered_customer_date < as_of 00:00:00 (actual TIMESTAMP, half-open)",
    }
    if tool == "rfm_segment":
        start = _date(P["start"], "start")
        if not start < as_of:
            raise SurfaceRefused("as_of_before_start", f"{start}..{as_of}")
        eff = start
        if P["lookback_days"] is not None:
            lb = as_of - _dt.timedelta(days=P["lookback_days"])
            eff = max(start, lb)  # B1-LOOKBACK-WINDOW 显式交集
            window.update(
                lookback_days=P["lookback_days"],
                lookback_bound_start=lb.isoformat(),
                lookback_bound_applied=(lb > start),
            )
        window.update(requested_start=start.isoformat(), effective_start=eff.isoformat())
        lit.update(start_ts=_lit_ts(start), eff_start_ts=_lit_ts(eff))
    elif tool == "customer_cohort_retention":
        cs, ce = (
            _date(P["cohort_start"], "cohort_start", "cohort_window_invalid"),
            _date(P["cohort_end"], "cohort_end", "cohort_window_invalid"),
        )
        if cs.day != 1 or ce.day != 1:
            raise SurfaceRefused("cohort_window_not_month_aligned", f"{cs}..{ce}")
        if not cs < ce:
            raise SurfaceRefused("cohort_window_invalid", f"{cs}..{ce}")
        if as_of < cs:
            raise SurfaceRefused("as_of_before_cohort_start", f"{as_of} < {cs}")
        window.update(
            cohort_start=cs.isoformat(),
            cohort_end=ce.isoformat(),
            max_relative_month=P["max_relative_month"],
            activity=P["activity"],
        )
        lit.update(cohort_start=_lit_date(cs), cohort_end=_lit_date(ce), max_k=_lit_int(P["max_relative_month"]))
    elif tool == "logistics_compare":
        start = _date(P["start"], "start")
        if not start < as_of:
            raise SurfaceRefused("as_of_before_start", f"{start}..{as_of}")
        window.update(
            requested_start=start.isoformat(),
            effective_start=start.isoformat(),
            interval=P["interval"],
            low_n_rule={**LOW_N_RULE, "min_rated": P["low_n"]},
            group_rule="late/on_time per signed m4_v_order_scope.late_group (m13_eligible date-validity rule; natural-day comparison)",
            review_event_policy=REVIEW_EVENT_POLICY["version"],
            no_future_leakage="purchase_ts < as_of AND delivered_ts < as_of AND review creation & answer both < as_of (half-open)",
            causality="observational association only; no causal claim",
        )
        lit.update(start_ts=_lit_ts(start))
    elif tool == "anomaly_scan":
        start = _date(P["start"], "start")
        if not start < as_of:
            raise SurfaceRefused("as_of_before_start", f"{start}..{as_of}")
        tm = P["target_month"]
        try:
            ok_tm = isinstance(tm, str) and YM_RE.fullmatch(tm) is not None and 1 <= int(tm[5:7]) <= 12
            t_start = _dt.date(int(tm[:4]), int(tm[5:7]), 1) if ok_tm else None
        except (ValueError, TypeError):
            ok_tm, t_start = False, None
        if not ok_tm:
            raise SurfaceRefused("target_month_invalid", repr(tm)[:40])
        t_end = _month_add(f"{tm}-01", 1)
        if t_start < start or t_end > as_of:
            raise SurfaceRefused(
                "target_month_not_fully_observable", f"{tm} not a complete month within [{start}, {as_of})"
            )
        window.update(
            requested_start=start.isoformat(),
            effective_start=start.isoformat(),
            target_month=tm,
            target_month_range=[t_start.isoformat(), t_end.isoformat()],
            baseline_months_requested=P["baseline_months"],
            baseline_eligibility=f"complete calendar months within [{start.isoformat()}, {as_of.isoformat()}) strictly before the target month; need >= {ANOMALY_MIN_BASELINE}",
            no_future_leakage="purchase_ts < as_of AND delivered_ts < as_of AND review creation & answer both < as_of (half-open); baseline strictly before target",
            review_event_policy=REVIEW_EVENT_POLICY["version"],
            metric=P["metric"],
            k=P["k"],
        )
        lit.update(start_ts=_lit_ts(start), target_start_ts=_lit_ts(t_start), target_end_ts=_lit_ts(t_end))
    elif tool == "sales_decomp":
        sa, ea = (
            _date(P["start_a"], "start_a", "period_window_invalid"),
            _date(P["end_a"], "end_a", "period_window_invalid"),
        )
        sb, eb = (
            _date(P["start_b"], "start_b", "period_window_invalid"),
            _date(P["end_b"], "end_b", "period_window_invalid"),
        )
        if not (sa < ea <= sb < eb):
            raise SurfaceRefused(
                "period_window_invalid", f"A=[{sa},{ea}) B=[{sb},{eb}) (need sa<ea<=sb<eb: non-overlapping, A before B)"
            )
        if eb > as_of:
            raise SurfaceRefused("as_of_before_period_end", f"end_b {eb} > as_of {as_of}")
        window.update(
            period_a={"start": sa.isoformat(), "end_exclusive": ea.isoformat()},
            period_b={"start": sb.isoformat(), "end_exclusive": eb.isoformat()},
            decomp_rule=SALES_DECOMP_RULE,
            category_key="bridge_order_category.category AS STORED + translated_flag (no fabricated English label)",
            translated_flag_semantics=TRANSLATED_FLAG_SEMANTICS,
            unknown_sentinel=SALES_UNKNOWN_SENTINEL,
        )
        lit.update(start_a_ts=_lit_ts(sa), end_a_ts=_lit_ts(ea), start_b_ts=_lit_ts(sb), end_b_ts=_lit_ts(eb))
    else:  # abc_*
        start = _date(P["start"], "start")
        if not start < as_of:
            raise SurfaceRefused("as_of_before_start", f"{start}..{as_of}")
        window.update(
            requested_start=start.isoformat(),
            effective_start=start.isoformat(),
            thresholds=P["thresholds"],
            unknown_key_policy=P["unknown_key_policy"],
        )
        lit.update(start_ts=_lit_ts(start), unknown_sentinel=_lit_str(ABC_KEY[tool][2]))
    env["as_of"] = as_of.isoformat()
    env["as_of_ts"] = f"{as_of.isoformat()} 00:00:00"
    env["window"] = window
    # 3) 模板渲染 + 守卫（连接前；任一拒绝 → 零连接）
    stmts, trel, tsha = load_template(tool)
    rendered = {n: render(s, db=db, literals=lit) for n, s in stmts.items()}
    for _n, s in rendered.items():
        guard(s, db)
    env["provenance"]["template"] = {"path": trel, "sha256": tsha}
    env["provenance"].update(
        readonly_factory="services.commerce_metric_entry.readonly_factory()",
        sql_guard="services.sql_guard.validate_sql",
        allowed_objects=sorted(ALLOWED_OBJECTS),
        sql_execution_policy="guard before execute (every statement)",
    )
    # 4) 工厂（公开状态核 DV）→ 连接
    factory, plan_sha = _factory(connection_factory, profile_path)
    pub = _public_status(factory)
    env["provenance"].update(plan_sha256=plan_sha, factory_public_status=pub)
    if (pub.get("target") or {}).get("db") != db or (pub.get("target") or {}).get("data_version") != parent[
        "parent_data_version"
    ]:
        raise SurfaceRefused("dv_drift", "profile public target != parent db/dv")
    log = env["sql_executed"]
    conn = None
    try:
        try:
            conn = factory()
        except Exception as e:  # noqa: BLE001 — ReadonlyRefused 无凭据；只取 code，不带 DSN
            raise SurfaceRefused("factory_refused", str(getattr(e, "code", type(e).__name__))[:60]) from None
        env["connection_opened"] = True
        cur = conn.cursor()
        if tool == "rfm_segment":
            out = _rfm(cur, rendered, db, log, as_of, P, window, parent)
        elif tool == "customer_cohort_retention":
            out = _cohort(cur, rendered, db, log, as_of, P, window)
        elif tool in B2_TOOLS:
            out = {"logistics_compare": _logistics, "anomaly_scan": _anomaly, "sales_decomp": _sales}[tool](
                cur, rendered, db, log, as_of, P, window, parent
            )
        else:
            out = _abc(cur, rendered, db, log, tool, P, window, parent, as_of)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    env.update(out)
    env["provenance"]["sql"] = list(log)
    env["status"] = out.get("_status", "ok")
    env.pop("_status", None)
    return _jsonable(env)


def _check(verification: list, name: str, ok: bool, **detail) -> bool:
    verification.append({"check": name, "ok": bool(ok), **detail})
    return bool(ok)


def _rfm(cur, R, db, log, as_of, P, window, parent) -> dict:
    rows = _run(cur, "rfm_rows", R["rfm_rows"], db, log)
    ctl = _one(_run(cur, "rfm_control", R["rfm_control"], db, log), "rfm_control")
    ow = _one(_run(cur, "rfm_orders_window", R["rfm_orders_window"], db, log), "rfm_orders_window")
    tt = _one(_run(cur, "rfm_time_travel", R["rfm_time_travel"], db, log), "rfm_time_travel")
    gr = _one(_run(cur, "rfm_grain", R["rfm_grain"], db, log), "rfm_grain")
    V = []
    _check(
        V, "order_grain_unique", gr["n_order_rows"] == gr["n_order_ids"], rows=gr["n_order_rows"], ids=gr["n_order_ids"]
    )
    _check(
        V,
        "customer_grain_unique",
        gr["n_customer_rows"] == gr["n_customer_ids"],
        rows=gr["n_customer_rows"],
        ids=gr["n_customer_ids"],
    )
    for r in rows:
        r["M_amount"], r["R_days"], r["F_orders"] = _dec(r["M_amount"]), int(r["R_days"]), int(r["F_orders"])
    pop_n = len(rows)
    sum_m = sum((r["M_amount"] for r in rows), Decimal(0))
    sum_f = sum(r["F_orders"] for r in rows)
    c_amt = _dec(ctl["amount_window"])
    c_pop = _dec(ctl["amount_population_bucket"])
    c_miss = _dec(ctl["amount_missing_customer"])
    c_out = _dec(ctl["amount_outside_effective_mapped"])
    ok = True
    ok &= _check(V, "population_amount_equals_control_bucket", sum_m == c_pop, rows_sum=str(sum_m), control=str(c_pop))
    ok &= _check(
        V,
        "population_orders_equal_control_bucket",
        sum_f == ctl["n_orders_population_bucket"],
        rows_sum=sum_f,
        control=ctl["n_orders_population_bucket"],
    )
    ok &= _check(
        V,
        "window_amount_partition_conserves",
        c_amt == c_pop + c_miss + c_out,
        window=str(c_amt),
        parts=str(c_pop + c_miss + c_out),
    )
    ok &= _check(
        V,
        "window_orders_partition_conserves",
        ctl["n_orders_with_items_window"]
        == ctl["n_orders_population_bucket"]
        + ctl["n_orders_missing_customer"]
        + ctl["n_orders_outside_effective_mapped"],
    )
    ok &= _check(
        V,
        "no_negative_price",
        (ctl["n_negative_price_rows"] or 0) == 0 and all(r["M_amount"] >= 0 for r in rows),
        negative_rows=ctl["n_negative_price_rows"],
    )
    eff = _dt.date.fromisoformat(window["effective_start"])
    max_r = (as_of - eff).days  # last purchase >= effective_start  ⇒  R_days <= (as_of - effective_start)
    ok &= _check(
        V,
        "all_rows_in_effective_window",
        all(0 <= r["R_days"] <= max_r for r in rows),
        max_r_days=max_r,
        max_r_rows=max((r["R_days"] for r in rows), default=None),
    )
    if not ok:
        raise SurfaceRefused("amount_conservation_violation", "rfm control mismatch")
    # 全局锚（B1-CONSERVATION-BASELINE）：直接相等只在谓词确实与 M01/M02 一致时比较（无时间旅行排除、无缺送达时间、start <= 全历史下界）；
    # 否则只做"窗口 + 显式排除(NULL 送达时间) == 锚"的对账桥——证明差异恰为已计数排除项，不冒称相等。
    mt = _one(_run(cur, "rfm_missing_ts", R["rfm_missing_ts"], db, log), "rfm_missing_ts")
    floor = str(ow["min_purchase_ts"])[:10] if ow["min_purchase_ts"] is not None else None  # 空窗 → 无下界
    start_at_floor = floor is not None and _dt.date.fromisoformat(floor) >= _dt.date.fromisoformat(
        window["requested_start"]
    )
    no_future = (tt["n_delivered_on_or_after_asof"] or 0) == 0
    predicates_match = no_future and (tt["n_delivered_missing_ts"] or 0) == 0 and start_at_floor
    anc = _anchors(parent)
    ga = {
        "compared": bool(predicates_match),
        "predicates_match_m01_m02": bool(predicates_match),
        "anchors": anc,
        "purchase_floor": floor,
        "reason": None
        if predicates_match
        else "explicit exclusions present (NULL delivery ts / delivered on-or-after as_of) or start > floor: direct anchor equality not applicable",
    }
    if predicates_match:
        m01_ok = abs(c_amt - anc["m01_delivered_revenue"]) <= Decimal("0.005")
        m02_ok = ctl["n_orders_with_items_window"] == anc["m02_delivered_orders"]
        ga.update(
            amount_window=str(c_amt),
            m01_match=m01_ok,
            n_orders_with_items_window=ctl["n_orders_with_items_window"],
            m02_match=m02_ok,
        )
        if not (m01_ok and m02_ok):
            raise SurfaceRefused("global_anchor_mismatch", f"m01_ok={m01_ok} m02_ok={m02_ok}")
    recon = {
        "applicable": bool(start_at_floor and no_future),
        "excluded_null_delivery_ts_orders": mt["n_orders_delivered_missing_ts_with_items"],
        "excluded_null_delivery_ts_amount": _dec(mt["amount_delivered_missing_ts"]),
    }
    if recon["applicable"]:
        rec_amount = c_amt + _dec(mt["amount_delivered_missing_ts"])
        rec_orders = ctl["n_orders_with_items_window"] + mt["n_orders_delivered_missing_ts_with_items"]
        m01_ok = abs(rec_amount - anc["m01_delivered_revenue"]) <= Decimal("0.005")
        m02_ok = rec_orders == anc["m02_delivered_orders"]
        recon.update(
            window_plus_exclusion_amount=rec_amount,
            window_plus_exclusion_orders=rec_orders,
            m01_reconciled=m01_ok,
            m02_reconciled=m02_ok,
        )
        if not (m01_ok and m02_ok):
            raise SurfaceRefused(
                "global_anchor_mismatch", f"window+exclusions != anchors: m01_ok={m01_ok} m02_ok={m02_ok}"
            )
    ga["reconciliation_with_exclusions"] = recon
    # 分档（精确三分位）
    Rv = [r["R_days"] for r in rows]
    Fv = [r["F_orders"] for r in rows]
    Mv = [r["M_amount"] for r in rows]
    Rt, rd = tercile_assign(Rv, "lower")
    Ft, fd = tercile_assign(Fv, "higher")
    Mt, md = tercile_assign(Mv, "higher")
    degenerate = [n for n, d in (("R", rd), ("F", fd), ("M", md)) if d]
    # 倾斜分布塌缩：多值但全部落同一档（如 F：>1/3 客户同值 F=1 且同值同档 → 全员档 1）；如实标注，不人为拆档
    collapsed = [n for n, t in (("R", Rt), ("F", Ft), ("M", Mt)) if len(set(t)) == 1 and n not in degenerate]
    for r, a, b, c in zip(rows, Rt, Ft, Mt, strict=False):
        r.update(R_tier=a, F_tier=b, M_tier=c, segment=f"R{a}F{b}M{c}")
    status = "ok" if pop_n else "empty_population"
    out = {
        "_status": status,
        "populations": {
            "population_count": pop_n,
            "n_orders_population": sum_f,
            "n_delivered_window": ow["n_delivered_window"],
            "n_orders_with_items_window": ctl["n_orders_with_items_window"],
            "n_orders_missing_customer_window": ow["n_orders_missing_customer_window"],
            "n_zero_amount_customers": sum(1 for r in rows if r["M_amount"] == 0),
        },
        "exclusions": {
            "n_orders_missing_customer": ctl["n_orders_missing_customer"],
            "amount_missing_customer": c_miss,
            "n_orders_outside_effective_window": ctl["n_orders_outside_effective_mapped"],
            "amount_outside_effective_window": c_out,
            "n_delivered_on_or_after_asof": tt["n_delivered_on_or_after_asof"],
            "n_delivered_missing_ts": tt["n_delivered_missing_ts"],
            "amount_delivered_missing_ts": _dec(mt["amount_delivered_missing_ts"]),
            "first_delivered_on_or_after_asof": str(tt["first_delivered_on_or_after_asof"])
            if tt["first_delivered_on_or_after_asof"]
            else None,
        },
        "amounts": {"amount_sum_population": sum_m, "amount_window": c_amt},
        "tiers": {"R": tier_ranges(Rv, Rt), "F": tier_ranges(Fv, Ft), "M": tier_ranges(Mv, Mt)},
        "tier_counts": {"R": dict(Counter(Rt)), "F": dict(Counter(Ft)), "M": dict(Counter(Mt))},
        "degenerate_dims": degenerate,
        "collapsed_dims": collapsed,
        "tier_rule": "preceding_count_tercile: b=#customers with strictly better value; b*3<n→1; b*3<2n→2; else 3; R lower better, F/M higher better; same value same tier; all-same→2 (degenerate)",
        "conservation": {
            "population_amount_equals_control": sum_m == c_pop,
            "window_amount": c_amt,
            "parts": [c_pop, c_miss, c_out],
            "ok": True,
        },
        "global_anchor_check": ga,
        "verification": V,
        "source_facts": {
            "rfm_control": ctl,
            "rfm_orders_window": ow,
            "rfm_time_travel": tt,
            "rfm_missing_ts": mt,
            "rfm_grain": gr,
        },
        "rows": rows,
    }
    return out


def build_cohorts(
    act_rows: list,
    rep_rows: list,
    cohort_start: str,
    cohort_end: str,
    max_k: int,
    as_of: _dt.date,
    activity: str = "cumulative_repeat",
) -> dict:
    """由 (cohort_month,k,n_active) 与 (cohort_month,customer,first_repeat_k) 行组装 cohort 结果（纯函数，可 fixture 测试）。
    cohort_size = k=0 的 n_active（全历史首购所在月，不套窗口）；窗口过滤 [cohort_start, cohort_end) 只作用于输出。"""
    sizes, active, firsts = {}, {}, {}
    for r in act_rows:
        k = int(r["k"])
        cm = str(r["cohort_month"])
        n = int(r["n_active"])
        if k == 0:
            sizes[cm] = n
        active.setdefault(cm, {})[k] = n
    for r in rep_rows:
        firsts.setdefault(str(r["cohort_month"]), []).append(int(r["first_repeat_k"]))
    in_win = sorted(cm for cm in sizes if cohort_start <= cm < cohort_end)
    outside = {cm: sizes[cm] for cm in sorted(sizes) if not (cohort_start <= cm < cohort_end)}
    rows_out = []
    for cm in in_win:
        cc = cohort_cells(cm, sizes[cm], active.get(cm, {}), firsts.get(cm, []), max_k, as_of, activity)
        rows_out.append(
            {
                "cohort_month": cm,
                "cohort_size": sizes[cm],
                "observable_upto_k": cc["observable_upto_k"],
                "cells": cc["cells"],
            }
        )
    return {
        "sizes": sizes,
        "active": active,
        "firsts": firsts,
        "total_sizes": sum(sizes.values()),
        "n_cohorts_full_history": len(sizes),
        "n_cohorts_in_window": len(in_win),
        "n_customers_in_window": sum(sizes[cm] for cm in in_win),
        "n_cohorts_outside_window": len(outside),
        "n_customers_outside_window": sum(outside.values()),
        "outside": outside,
        "rows": rows_out,
        "status": "ok" if rows_out else "empty_population",
    }


def _cohort(cur, R, db, log, as_of, P, window) -> dict:
    act = _run(cur, "cohort_activity", R["cohort_activity"], db, log)
    rep = _run(cur, "cohort_repeat_first", R["cohort_repeat_first"], db, log)
    ctl = _one(_run(cur, "cohort_control", R["cohort_control"], db, log), "cohort_control")
    tt = _one(_run(cur, "cohort_time_travel", R["cohort_time_travel"], db, log), "cohort_time_travel")
    cs, ce, mk = window["cohort_start"], window["cohort_end"], P["max_relative_month"]
    B = build_cohorts(act, rep, cs, ce, mk, as_of, P["activity"])
    sizes, active, firsts, total_sizes = B["sizes"], B["active"], B["firsts"], B["total_sizes"]
    V = []
    _check(
        V,
        "cohort_sizes_conserve_full_history_customers",
        total_sizes == ctl["n_customers_full_history"],
        sum_sizes=total_sizes,
        control=ctl["n_customers_full_history"],
    )
    _check(V, "every_activity_has_k0_cohort_size", all(cm in sizes for cm in active), cohorts=len(active))
    _check(
        V,
        "no_activity_at_or_after_asof",
        ctl["max_purchase_ts"] is None or str(ctl["max_purchase_ts"])[:10] < as_of.isoformat(),
        max_purchase_ts=str(ctl["max_purchase_ts"]),
    )
    _check(
        V, "first_repeat_k_positive", all(k >= 1 for ks in firsts.values() for k in ks)
    )  # 首次复购月可 > max_k（不影响 k<=max_k 的累计）
    if not all(v["ok"] for v in V):
        raise SurfaceRefused("population_conservation_violation", "cohort control mismatch")
    return {
        "_status": B["status"],
        "populations": {
            "n_customers_full_history": ctl["n_customers_full_history"],
            "n_cohorts_full_history": len(sizes),
            "n_cohorts_in_window": B["n_cohorts_in_window"],
            "n_customers_in_window": B["n_customers_in_window"],
            "n_orders_observable": ctl["n_orders_observable"],
        },
        "exclusions": {
            "n_cohorts_outside_window": len(B["outside"]),
            "n_customers_outside_window": sum(B["outside"].values()),
            "cohorts_outside_window": B["outside"],
            "n_orders_missing_customer": ctl["n_orders_missing_customer"],
            "n_delivered_on_or_after_asof": tt["n_delivered_on_or_after_asof"],
            "n_delivered_missing_ts": tt["n_delivered_missing_ts"],
            "first_delivered_on_or_after_asof": str(tt["first_delivered_on_or_after_asof"])
            if tt["first_delivered_on_or_after_asof"]
            else None,
        },
        "conservation": {
            "sum_cohort_sizes": total_sizes,
            "n_customers_full_history": ctl["n_customers_full_history"],
            "ok": True,
        },
        "activity": P["activity"],
        "definitions": {
            "month_zero": "k=0 ratio 1.0 by definition (first purchase month itself)",
            "right_censoring": "cell NULL when cohort_month+(k+1) > as_of (incomplete month)",
            "monthly_active": "|customers with >=1 observable delivered order in month k| / cohort_size",
            "cumulative_repeat": "|customers whose first repeat month <= k| / cohort_size (union over months, not a sum)",
        },
        "verification": V,
        "source_facts": {
            "cohort_control": ctl,
            "cohort_time_travel": tt,
            "cohort_activity_rows": len(act),
            "cohort_repeat_first_rows": len(rep),
        },
        "rows": B["rows"],
    }


def _abc(cur, R, db, log, tool, P, window, parent, as_of) -> dict:
    kcol, acol, sentinel = ABC_KEY[tool]
    raw = _run(cur, "abc_rows", R["abc_rows"], db, log)
    ctl = _one(_run(cur, "abc_control", R["abc_control"], db, log), "abc_control")
    tt = _one(_run(cur, "abc_time_travel", R["abc_time_travel"], db, log), "abc_time_travel")
    V = []
    rows = [{"key": str(r[kcol]), "amount": _dec(r[acol])} for r in raw]
    c_amt = _dec(ctl["amount_window"])
    _check(
        V,
        "rows_total_equals_control_window",
        sum((r["amount"] for r in rows), Decimal(0)) == c_amt,
        rows_total=str(sum((r["amount"] for r in rows), Decimal(0))),
        control=str(c_amt),
    )
    _check(V, "no_negative_amount", (ctl.get("n_negative_price_rows") or ctl.get("n_negative_amount_rows") or 0) == 0)
    caliber = None
    if tool == "abc_category":
        ic = _one(_run(cur, "abc_items_control", R["abc_items_control"], db, log), "abc_items_control")
        gr = _one(_run(cur, "abc_grain", R["abc_grain"], db, log), "abc_grain")
        it = _one(_run(cur, "abc_items_total", R["abc_items_total"], db, log), "abc_items_total")
        no_fanout = gr["n_bridge_rows"] == gr["n_bridge_order_category"]
        whole_ok = _dec(gr["amount_bridge_all"]) == _dec(it["amount_items_all"])
        win_ok = c_amt == _dec(ic["amount_window_items"]) and ctl["n_orders_window"] == ic["n_orders_window_items"]
        _check(
            V,
            "bridge_grain_no_fanout",
            no_fanout,
            rows=gr["n_bridge_rows"],
            order_category=gr["n_bridge_order_category"],
        )
        _check(
            V,
            "bridge_total_equals_items_total_whole_table",
            whole_ok,
            bridge=str(gr["amount_bridge_all"]),
            items=str(it["amount_items_all"]),
        )
        _check(V, "bridge_window_equals_items_window", win_ok, bridge=str(c_amt), items=str(ic["amount_window_items"]))
        caliber = {
            "amount_expression": "SUM(bridge_order_category.item_amount)",
            "builder": BRIDGE_BUILDER,
            "distinction_from_price": "none proven: item_amount is SUM(price) WHERE price_valid=1 pre-aggregated at (order_id, category) over all orders; equivalence verified at run time",
            "equivalent_to_price_caliber": bool(no_fanout and whole_ok and win_ok),
            "facts": {"abc_items_control": ic, "abc_grain": gr, "abc_items_total": it},
        }
        if not caliber["equivalent_to_price_caliber"]:
            raise SurfaceRefused("bridge_caliber_mismatch", "bridge item_amount != item price caliber")
    if not all(v["ok"] for v in V):
        raise SurfaceRefused("amount_conservation_violation", f"{tool} control mismatch")
    res = abc_tier(rows, (Decimal(80), Decimal(95)), P["unknown_key_policy"], sentinel)
    if not res["conservation_ok"]:
        raise SurfaceRefused("amount_conservation_violation", f"{tool} tier sums")
    floor = str(ctl["min_purchase_ts"])[:10] if ctl["min_purchase_ts"] is not None else None  # 空窗 → 无下界
    mt = _one(_run(cur, "abc_missing_ts", R["abc_missing_ts"], db, log), "abc_missing_ts")
    start_at_floor = floor is not None and _dt.date.fromisoformat(floor) >= _dt.date.fromisoformat(
        window["requested_start"]
    )
    no_future = (tt["n_delivered_on_or_after_asof"] or 0) == 0
    predicates_match = no_future and (tt["n_delivered_missing_ts"] or 0) == 0 and start_at_floor
    ga = {
        "compared": bool(predicates_match),
        "predicates_match_m01_m02": bool(predicates_match),
        "purchase_floor": floor,
        "reason": None
        if predicates_match
        else "explicit exclusions present (NULL delivery ts / delivered on-or-after as_of) or start > floor: direct anchor equality not applicable",
    }
    recon = {
        "applicable": bool(start_at_floor and no_future),
        "excluded_null_delivery_ts_orders": mt["n_orders_delivered_missing_ts"],
        "excluded_null_delivery_ts_amount": _dec(mt["amount_delivered_missing_ts"]),
    }
    if predicates_match or recon["applicable"]:
        anc = _anchors(parent)
        ga["anchors"] = anc
    if predicates_match:
        m01_ok = abs(res["total_all_keys"] - anc["m01_delivered_revenue"]) <= Decimal("0.005")
        ga.update(
            total_all_keys=str(res["total_all_keys"]),
            m01_match=m01_ok,
            n_orders_window=ctl["n_orders_window"],
            m02_match=ctl["n_orders_window"] == anc["m02_delivered_orders"],
        )
        if not (m01_ok and ga["m02_match"]):
            raise SurfaceRefused("global_anchor_mismatch", f"m01_ok={m01_ok} m02_ok={ga['m02_match']}")
    if recon["applicable"]:
        rec_amount = res["total_all_keys"] + _dec(mt["amount_delivered_missing_ts"])
        rec_orders = ctl["n_orders_window"] + mt["n_orders_delivered_missing_ts"]
        m01_ok = abs(rec_amount - anc["m01_delivered_revenue"]) <= Decimal("0.005")
        m02_ok = rec_orders == anc["m02_delivered_orders"]
        recon.update(
            window_plus_exclusion_amount=rec_amount,
            window_plus_exclusion_orders=rec_orders,
            m01_reconciled=m01_ok,
            m02_reconciled=m02_ok,
        )
        if not (m01_ok and m02_ok):
            raise SurfaceRefused(
                "global_anchor_mismatch", f"window+exclusions != anchors: m01_ok={m01_ok} m02_ok={m02_ok}"
            )
    ga["reconciliation_with_exclusions"] = recon
    out_rows = res["rows"]
    return {
        "_status": res["status"],
        "key_name": kcol,
        "amount_name": acol,
        "unknown_sentinel": sentinel,
        "populations": {
            "n_keys": len(rows),
            "n_orders_window": ctl["n_orders_window"],
            "n_orders_unknown_key": ctl["n_orders_unknown_key"],
            "n_zero_amount_keys": sum(1 for r in rows if r["amount"] == 0),
        },
        "exclusions": {
            "n_unknown_keys": res["n_unknown_keys"],
            "n_unknown_amount": res["n_unknown_amount"],
            "unknown_policy": P["unknown_key_policy"],
            "n_delivered_on_or_after_asof": tt["n_delivered_on_or_after_asof"],
            "n_delivered_missing_ts": tt["n_delivered_missing_ts"],
            "amount_delivered_missing_ts": _dec(mt["amount_delivered_missing_ts"]),
            "first_delivered_on_or_after_asof": str(tt["first_delivered_on_or_after_asof"])
            if tt["first_delivered_on_or_after_asof"]
            else None,
        },
        "amounts": {"total_all_keys": res["total_all_keys"], "total": res["total"], "amount_window_control": c_amt},
        "tier_sums": res["tier_sums"],
        "tier_counts": res["tier_counts"],
        "tier_shares": res["tier_shares"],
        "boundary_rows": res["boundary_rows"],
        "thresholds": P["thresholds"],
        "tier_rule": "preceding cumulative share: cum_before*100 < 80*total → A; < 95*total → B; else C; order amount DESC, key ASC; zero-amount keys fall to C",
        "item_amount_caliber": caliber,
        "conservation": {
            "tier_sums_total": sum(res["tier_sums"].values(), Decimal(0)),
            "total": res["total"],
            "excluded_unknown_amount": res["excluded_amount"],
            "total_plus_excluded": res["total"] + res["excluded_amount"],
            "total_all_keys": res["total_all_keys"],
            "ok": True,
        },
        "global_anchor_check": ga,
        "verification": V,
        "source_facts": {"abc_control": ctl, "abc_time_travel": tt, "abc_missing_ts": mt},
        "rows": out_rows,
    }


# --------------------------------------------------------------------------------------
# B2 handlers
# --------------------------------------------------------------------------------------
def _logistics(cur, R, db, log, as_of, P, window, parent) -> dict:
    """§11.5：late/on_time（已签视图 late_group，m13_eligible 日期有效性规则）× D04 代表评分差评率；
    每组全组订单数 + rated/unrated 分列；Wilson 95% 单组区间；差值（百分点）；任一组 rated<low_n → exploratory；非因果。"""
    grp = _run(cur, "log_groups", R["log_groups"], db, log)
    ctl = _run(cur, "log_control", R["log_control"], db, log)
    ex = _run(cur, "log_exclusions", R["log_exclusions"], db, log)
    tt = _one(_run(cur, "log_time_travel", R["log_time_travel"], db, log), "log_time_travel")
    revx = _run(cur, "log_review_exclusions", R["log_review_exclusions"], db, log)
    rb = _one(_run(cur, "log_review_boundary", R["log_review_boundary"], db, log), "log_review_boundary")
    by = {str(r["late_group"]): r for r in grp}
    cby = {str(r["late_group"]): r for r in ctl}
    V = []
    groups = {}
    for g in ("on_time", "late"):
        r = by.get(g)
        c = cby.get(g)
        total = int(r["orders_total"]) if r else 0
        rated = int(r["rated_orders"]) if r else 0
        bad = int(r["bad_1_2_orders"]) if r else 0
        if r:
            _check(
                V,
                f"{g}_orders_match_independent_control",
                total == int(c["orders_total"]) if c else False,
                view=total,
                control=(int(c["orders_total"]) if c else None),
            )
            _check(
                V,
                f"{g}_rated_match_independent_control",
                rated == int(c["rated_orders"]) if c else False,
                view=rated,
                control=(int(c["rated_orders"]) if c else None),
            )
            _check(
                V,
                f"{g}_bad_match_independent_control",
                bad == int(c["bad_1_2_orders"]) if c else False,
                view=bad,
                control=(int(c["bad_1_2_orders"]) if c else None),
            )
        gs = group_stats(bad, rated)
        gs.update(
            orders_total=total,
            unrated_orders=total - rated,
            bad_rate_pp=(Decimal(bad) * 100 / rated) if rated else None,
        )
        groups[g] = gs
    _check(
        V,
        "groups_partition_eligible",
        sum(g["orders_total"] for g in groups.values())
        == sum(int(r["n"]) for r in ex if str(r["reason"]) == "eligible" and int(r["is_delivered"]) == 1),
        groups_total=sum(g["orders_total"] for g in groups.values()),
        eligible_exclusions=sum(
            int(r["n"]) for r in ex if str(r["reason"]) == "eligible" and int(r["is_delivered"]) == 1
        ),
    )
    _check(V, "rated_within_total", all(g["denominator"] <= g["orders_total"] for g in groups.values()))
    _check(V, "bad_within_rated", all(g["numerator"] <= g["denominator"] for g in groups.values()))
    if not all(v["ok"] for v in V):
        raise SurfaceRefused("control_mismatch", "logistics groups vs independent control")
    min_rated = int(P["low_n"])
    exploratory = any(g["denominator"] < min_rated for g in groups.values())
    on, la = groups["on_time"], groups["late"]
    diff_pp = (
        (la["bad_rate_pp"] - on["bad_rate_pp"])
        if (la["bad_rate_pp"] is not None and on["bad_rate_pp"] is not None)
        else None
    )
    reasons = {}
    for r in ex:
        reasons.setdefault(str(r["reason"]), {})[str(r["is_delivered"])] = int(r["n"])
    # 评论事件策略（revision2）：排除显式计数；observed+valid_score 的订单数必须 == Σ rated（有合格有效评分事件 ⇔ 有代表）
    rev_ex = {
        f"{r['event_status']}/{r['score_class']}": {
            "n_review_rows": int(r["n_review_rows"]),
            "n_orders": int(r["n_orders"]),
        }
        for r in revx
    }
    obs_valid_orders = sum(v["n_orders"] for k_, v in rev_ex.items() if k_ == "observed/valid_score")
    _check(
        V,
        "observed_valid_score_orders_equal_sum_rated",
        obs_valid_orders == sum(g["denominator"] for g in groups.values()),
        observed_valid_score_orders=obs_valid_orders,
        sum_rated=sum(g["denominator"] for g in groups.values()),
    )
    _check(
        V,
        "review_event_rows_partition",
        sum(v["n_review_rows"] for v in rev_ex.values()) == sum(int(r["n_review_rows"]) for r in revx),
    )
    if not all(v["ok"] for v in V):
        raise SurfaceRefused("control_mismatch", "logistics review-event accounting")
    status = "ok" if (on["orders_total"] + la["orders_total"]) > 0 else "empty_population"
    return {
        "_status": status,
        "populations": {
            g: {
                "orders_total": groups[g]["orders_total"],
                "rated_orders": groups[g]["denominator"],
                "unrated_orders": groups[g]["unrated_orders"],
            }
            for g in groups
        },
        "exclusions": {
            "m13_exclusion_reasons_is_delivered": reasons,
            "n_delivered_on_or_after_asof": tt["n_delivered_on_or_after_asof"],
            "n_delivered_missing_ts": tt["n_delivered_missing_ts"],
            "first_delivered_on_or_after_asof": str(tt["first_delivered_on_or_after_asof"])
            if tt["first_delivered_on_or_after_asof"]
            else None,
            "review_event_exclusions": rev_ex,
            "note": "groups are m13_eligible; review events: unknown_timestamp / date_contradiction / future_event are counted, never silently dropped; only observed valid-score events feed the D04 representative",
        },
        "review_event_policy": REVIEW_EVENT_POLICY,
        "review_boundary": {
            "n_creation_eq_asof": int(rb["n_creation_eq_asof"] or 0),
            "n_answer_eq_asof": int(rb["n_answer_eq_asof"] or 0),
            "n_creation_date_granular": int(rb["n_creation_date_granular"] or 0),
            "n_review_rows_known": int(rb["n_review_rows_known"] or 0),
            "max_observable_answer": str(rb["max_observable_answer"]) if rb["max_observable_answer"] else None,
            "min_future_answer": str(rb["min_future_answer"]) if rb["min_future_answer"] else None,
            "note": "events with creation or answer EXACTLY at as_of 00:00:00 are excluded by the strict '<'; creation timestamps are date-granular (== midnight) in this DW, so a real exact-midnight instance exists only for creation; an answer exactly at midnight has no real instance (synthetic fixture only)",
        },
        "groups": groups,
        "bad_rate_difference_pp": diff_pp,
        "interval": {
            "method": "wilson_score_95",
            "z": WILSON_Z95,
            "note": "single-group intervals only; no interval for the difference is computed",
        },
        "low_n_rule": {
            **LOW_N_RULE,
            "min_rated": min_rated,
            "exploratory": bool(exploratory),
            "groups_below_min": [g for g in groups if groups[g]["denominator"] < min_rated],
        },
        "causality": "observational association between delivery lateness and bad-review rate; no causal claim",
        "verification": V,
        "source_facts": {
            "log_exclusions": ex,
            "log_time_travel": tt,
            "log_review_exclusions": revx,
            "log_review_boundary": rb,
        },
        "rows": grp,
    }


def _anomaly(cur, R, db, log, as_of, P, window, parent) -> dict:
    """各家族独立月聚合 → 按月合并 → 目标月 vs 基线（完整月、严格早于目标）→ robust_z_mad_v2（None 安全；每指标有效基线 <3 → 不可判定）；
    评论派生量一律按 review_event_v1（见 REVIEW_EVENT_POLICY）；候选解释只引用可观察协变量（同规则同基线），非因果；样本/覆盖限制显式。"""
    an_orders = _run(cur, "an_orders", R["an_orders"], db, log)
    an_rep = _run(cur, "an_rep", R["an_rep"], db, log)
    an_reviews = _run(cur, "an_reviews", R["an_reviews"], db, log)
    an_review_ex = _run(cur, "an_review_exclusions", R["an_review_exclusions"], db, log)
    an_items = _run(cur, "an_items", R["an_items"], db, log)
    an_payments = _run(cur, "an_payments", R["an_payments"], db, log)
    an_states = _run(cur, "an_states", R["an_states"], db, log)
    an_categories = _run(cur, "an_categories", R["an_categories"], db, log)
    ctl = _one(_run(cur, "an_control", R["an_control"], db, log), "an_control")
    obs = _one(_run(cur, "an_obs_range", R["an_obs_range"], db, log), "an_obs_range")
    rb = _one(_run(cur, "an_review_boundary", R["an_review_boundary"], db, log), "an_review_boundary")
    tt = _one(_run(cur, "an_time_travel", R["an_time_travel"], db, log), "an_time_travel")
    months = assemble_months(an_orders, an_rep, an_reviews, an_items, an_payments, an_states, an_categories)
    start = _dt.date.fromisoformat(window["requested_start"])
    tm = window["target_month"]
    V = []
    if tm in months:
        t = months[tm]
        _check(
            V,
            "target_month_orders_match_control",
            t["delivered_orders"] == int(ctl["delivered_orders"]),
            series=t["delivered_orders"],
            control=int(ctl["delivered_orders"]),
        )
        _check(
            V,
            "target_month_amount_match_control",
            t["delivered_amount"] == _dec(ctl["amount"]),
            series=str(t["delivered_amount"]),
            control=str(ctl["amount"]),
        )
        _check(
            V,
            "target_month_item_rows_match_control",
            t["item_rows"] == int(ctl["item_rows"]),
            series=t["item_rows"],
            control=int(ctl["item_rows"]),
        )
    else:  # 目标月无任何可观察订单：控制 SQL 必须同样为 0 → empty_population（非拒绝）
        _check(
            V,
            "target_month_empty_matches_control",
            int(ctl["delivered_orders"]) == 0 and _dec(ctl["amount"]) == 0 and int(ctl["item_rows"]) == 0,
            control={"orders": int(ctl["delivered_orders"]), "amount": str(ctl["amount"])},
        )
    _check(
        V,
        "no_future_leakage",
        obs["max_purchase_ts"] is None or str(obs["max_purchase_ts"])[:10] < as_of.isoformat(),
        max_purchase_ts=str(obs["max_purchase_ts"]),
        target_month=tm,
    )
    # 评论事件一致性（revision2）：逐月 rated<=订单、bad<=rated；窗级 observed+valid_score 订单数 >= Σ各月 rated（按购买月各计一次，只能下界）
    _check(
        V,
        "rated_within_orders_and_bad_within_rated_every_month",
        all(
            m["rated_orders"] <= m["delivered_orders"] and m["bad_1_2_orders"] <= m["rated_orders"]
            for m in months.values()
        ),
    )
    rev_ex = {
        f"{r['event_status']}/{r['score_class']}": {
            "n_review_rows": int(r["n_review_rows"]),
            "n_orders": int(r["n_orders"]),
        }
        for r in an_review_ex
    }
    obs_valid_orders = sum(v["n_orders"] for k_, v in rev_ex.items() if k_ == "observed/valid_score")
    _check(
        V,
        "observed_valid_score_orders_not_less_than_sum_rated",
        obs_valid_orders >= sum(m["rated_orders"] for m in months.values()),
        observed_valid_score_orders=obs_valid_orders,
        sum_rated=sum(m["rated_orders"] for m in months.values()),
    )
    if not all(v["ok"] for v in V):
        raise SurfaceRefused("control_mismatch", "anomaly target month vs independent control")
    eligible = eligible_months(months, start, as_of)
    baseline_pool = [ym for ym in eligible if ym < tm]
    n_req = int(P["baseline_months"])
    baseline = baseline_pool[-n_req:] if n_req > 0 else []
    if not all(ym < tm for ym in baseline):
        raise SurfaceRefused("control_mismatch", "baseline must precede target month")
    baseline_unavailable = len(baseline) < ANOMALY_MIN_BASELINE  # 月数不足 → 整体不可用
    rule_baseline = (
        [] if baseline_unavailable else baseline
    )  # 每指标的有效值数由 robust_rule 再单独判定（NB-5：None 剔除并计数）
    metrics = list(ANOMALY_METRICS) if P["metric"] == "all" else [P["metric"]]
    k = P["k"]
    target = months.get(tm, {})
    low_sample = target.get("delivered_orders", 0) < ANOMALY_RULE["min_target_orders"]
    results, covariates = {}, {}
    for name in metrics + [c for c in COVARIATES if c not in metrics]:
        rule = robust_rule(target.get(name), [months[m].get(name) for m in rule_baseline], k)
        if name in metrics:
            results[name] = {"target": target.get(name), **rule}
        else:
            covariates[name] = {"target": target.get(name), **rule}
    flagged = [m for m, r in results.items() if r.get("anomaly") is True]
    explanations = sorted(c for c, r in covariates.items() if r.get("anomaly") is True) if flagged else []
    status = "baseline_unavailable" if baseline_unavailable else ("ok" if target else "empty_population")
    return {
        "_status": status,
        "populations": {
            "target_month": tm,
            "target_delivered_orders": target.get("delivered_orders"),
            "months_in_series": len(months),
            "eligible_months": len(eligible),
            "baseline_months_used": baseline,
            "baseline_pool_size": len(baseline_pool),
        },
        "exclusions": {
            "n_delivered_on_or_after_asof": tt["n_delivered_on_or_after_asof"],
            "n_delivered_missing_ts": tt["n_delivered_missing_ts"],
            "months_not_fully_observable": sorted(ym for ym in months if ym not in eligible),
            "months_after_target_in_series": sorted(ym for ym in months if ym > tm),
            "review_event_exclusions": rev_ex,
            "note": "incomplete months are never used as baseline or target; review events unknown_timestamp / date_contradiction / future_event counted, never silently dropped",
        },
        "review_event_policy": REVIEW_EVENT_POLICY,
        "review_boundary": {
            "n_creation_eq_asof": int(rb["n_creation_eq_asof"] or 0),
            "n_answer_eq_asof": int(rb["n_answer_eq_asof"] or 0),
            "n_creation_date_granular": int(rb["n_creation_date_granular"] or 0),
            "n_review_rows_known": int(rb["n_review_rows_known"] or 0),
            "max_observable_answer": str(rb["max_observable_answer"]) if rb["max_observable_answer"] else None,
            "min_future_answer": str(rb["min_future_answer"]) if rb["min_future_answer"] else None,
            "note": "events with creation or answer EXACTLY at as_of 00:00:00 are excluded by the strict '<'; creation is date-granular in this DW (real midnight instances are creation-side); an answer exactly at midnight has no real instance (synthetic fixture only)",
        },
        "baseline": {
            "requested": n_req,
            "min_required": ANOMALY_MIN_BASELINE,
            "used": baseline,
            "available": len(baseline),
            "unavailable": bool(baseline_unavailable),
            "eligibility": window["baseline_eligibility"],
            "per_metric_valid_n": {m: r.get("baseline_n_valid") for m, r in results.items()},
        },
        "rule": {**ANOMALY_RULE, "k": k},
        "low_sample": {
            "flag": bool(low_sample),
            "min_target_orders": ANOMALY_RULE["min_target_orders"],
            "note": "exploratory only when target-month delivered orders < min",
        },
        "metrics": results,
        "anomalies": flagged,
        "candidate_explanations": {
            "rule": "observable covariates whose target-month value breaches the same robust threshold against the same baseline; co-movement only, NOT causal; metrics/covariates with baseline_unavailable or undeterminable status are excluded",
            "covariates": explanations,
            "values": {c: covariates[c] for c in explanations},
        },
        "covariates_all": covariates,
        "causality": "no causal claims; no invented costs/refunds/exposure (payment_value is reported as an observed aggregate only)",
        "verification": V,
        "source_facts": {
            "an_control": ctl,
            "an_obs_range": obs,
            "an_review_boundary": rb,
            "an_time_travel": tt,
            "series": months,
        },
        "rows": grp_rows(an_orders, an_rep, an_reviews, an_items, an_payments),
    }


def grp_rows(*families):
    rows = []
    for fam in families:
        for r in fam:
            rows.append({k: (str(v) if isinstance(v, (_dt.datetime, _dt.date, Decimal)) else v) for k, v in r.items()})
    return rows


def _sales(cur, R, db, log, as_of, P, window, parent) -> dict:
    """两期（A 基期、B 当期，非重叠、顺序）按 (category, translated_flag) 的价量顺序拆解（未舍入 Decimal）；
    两期总额独立对账；Δ = Σ贡献 + Σ残差；零/新/失/未知/translated_flag 显式；不编造英文品名。"""
    ra = _run(cur, "sd_period_a", R["sd_period_a"], db, log)
    rb = _run(cur, "sd_period_b", R["sd_period_b"], db, log)
    ca = _one(_run(cur, "sd_control_a", R["sd_control_a"], db, log), "sd_control_a")
    cb = _one(_run(cur, "sd_control_b", R["sd_control_b"], db, log), "sd_control_b")
    tt = _run(cur, "sd_time_travel", R["sd_time_travel"], db, log)
    gr = _one(_run(cur, "sd_grain", R["sd_grain"], db, log), "sd_grain")
    V = []
    _check(
        V,
        "bridge_grain_no_fanout",
        gr["n_bridge_rows"] == gr["n_bridge_order_category"],
        rows=gr["n_bridge_rows"],
        order_category=gr["n_bridge_order_category"],
    )
    for nm, rows, c in (("a", ra, ca), ("b", rb, cb)):
        amt = sum((_dec(r["amount"]) for r in rows), Decimal(0))
        q = sum((int(r["qty"]) for r in rows), 0)
        _check(
            V,
            f"period_{nm}_amount_equals_independent_control",
            amt == _dec(c["amount"]),
            categories=str(amt),
            control=str(c["amount"]),
        )
        _check(
            V,
            f"period_{nm}_qty_equals_independent_control",
            q == int(c["item_rows"]),
            categories=q,
            control=int(c["item_rows"]),
        )
        # 订单数按类别**不可加**（多品类订单在多行各计一次）：只能断言 Σ类别订单 >= 控制去重订单数，且差值 = 多品类订单重复计数
        _check(
            V,
            f"period_{nm}_orders_non_additive_lower_bound",
            sum(int(r["orders"]) for r in rows) >= int(c["orders"]),
            categories_sum_non_additive=sum(int(r["orders"]) for r in rows),
            control_distinct=int(c["orders"]),
        )
    res = sales_decompose(ra, rb)
    _check(V, "residual_within_tolerance_and_conserves", res["conservation_ok"])
    _check(
        V,
        "delta_equals_control_difference",
        res["totals"]["delta"] == _dec(cb["amount"]) - _dec(ca["amount"]),
        delta=str(res["totals"]["delta"]),
    )
    if not all(v["ok"] for v in V):
        raise SurfaceRefused("control_mismatch", "sales decomposition vs independent controls")
    classes = {}
    for r in res["rows"]:
        for c in r["classes"]:
            classes[c] = classes.get(c, 0) + 1
    flags = {}
    for r in res["rows"]:
        flags[str(r["translated_flag"])] = flags.get(str(r["translated_flag"]), 0) + 1
    status = "ok" if res["rows"] else "empty_population"
    return {
        "_status": status,
        "populations": {
            "n_categories_a": len(ra),
            "n_categories_b": len(rb),
            "n_keys_union": len(res["rows"]),
            "orders_a": int(ca["orders"]),
            "orders_b": int(cb["orders"]),
            "item_rows_a": int(ca["item_rows"]),
            "item_rows_b": int(cb["item_rows"]),
            "orders_note": "control orders = DISTINCT orders with >=1 valid item; per-category order counts overlap across categories (non-additive) and are reported per row only",
        },
        "amounts": {"amount_a": _dec(ca["amount"]), "amount_b": _dec(cb["amount"]), "delta": res["totals"]["delta"]},
        "decomposition": {
            "volume_effect_total": res["totals"]["volume"],
            "price_effect_total": res["totals"]["price"],
            "residual_total": res["totals"]["residual"],
            "new_category_effect_total": res["totals"]["new"],
            "lost_category_effect_total": res["totals"]["lost"],
            "identity": "volume + price + new_category + lost_category + residual == delta (unrounded Decimal; residual = division-precision remainder only)",
            "rule": SALES_DECOMP_RULE,
        },
        "category_classes": classes,
        "translated_flag_counts": flags,
        "translated_flag_semantics": TRANSLATED_FLAG_SEMANTICS,
        "category_key_note": "category_key is the bridge value AS STORED (English translation when flag=1, PT original when flag=0, 'UNKNOWN' sentinel when flag=-1); it is never presented as an English name",
        "exclusions": {
            "time_travel": tt,
            "note": "delivered-status orders in either period not observable at as_of are excluded and counted",
        },
        "conservation": {
            "ok": True,
            "identity": "volume + price + residual == delta == amount_b - amount_a (both totals independently reconciled)",
        },
        "verification": V,
        "source_facts": {"sd_control_a": ca, "sd_control_b": cb, "sd_grain": gr, "sd_time_travel": tt},
        "rows": [{**r, "classes": list(r["classes"])} for r in res["rows"]],
    }


__all__ = [
    "run_tool",
    "validate_params",
    "load_template",
    "render",
    "guard",
    "tercile_assign",
    "abc_tier",
    "cohort_cells",
    "build_cohorts",
    "wilson_interval",
    "group_stats",
    "robust_rule",
    "review_event_status",
    "select_representative",
    "sales_decompose",
    "assemble_months",
    "eligible_months",
    "SurfaceRefused",
    "TOOLS",
    "B1_TOOLS",
    "B2_TOOLS",
    "SPECS",
    "B1_OBJECTS",
    "B2_OBJECTS",
    "ALLOWED_OBJECTS",
    "TEMPLATES",
    "CONTRACT",
    "RULE_VERSION",
    "RULE_VERSION_BY_TOOL",
    "REVIEW_EVENT_POLICY",
    "ANOMALY_RULE",
    "COVARIATES",
]
