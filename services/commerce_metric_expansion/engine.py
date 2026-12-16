# -*- coding: utf-8 -*-
"""受控只读查询引擎：白名单编译 + 参数绑定 + 溯源。

安全模型：
- metric/granularity/参数全部白名单（catalog）；窗口值为绑定参数（%s）；
- 分组标识符不是用户输入——grouping 白名单映射到固定 SQL 片段；
- 库名/表名/列名来自冻结 catalog 常量，运行期不可被参数影响；
- 终局 SQL 防线：单条 SELECT、无分号/注释、无写动词、全部表引用限定冻结候选库。
"""
from __future__ import annotations

import hashlib
import re
import time
from decimal import Decimal
from pathlib import Path

from . import catalog as catmod

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FORBIDDEN_RE = re.compile(
    r"\b(insert|update|delete|drop|truncate|alter|create|grant|revoke|set|use|call|load|export|into\s+outfile)"
    r"\b|;|--|/\*|\*/", re.IGNORECASE)
METRIC_IDS = ("m03_goods_unit_sales_delivered", "m05_payment_value_sum",
              "m06_freight_amount_delivered")  # v1 默认契约（公开兼容，不变）
GROUPINGS = ("scalar", "month")
RATIO_METRICS = ("m07_order_cancel_rate", "m09_observed_repeat_purchase_rate",
                 "m14_ontime_delivery_rate", "m17_review_record_bad_rate",
                 "m20_review_comment_coverage")
AVG_METRICS = ("m12_avg_delivery_duration",)
SHARE_METRICS = ("m18_payment_type_value_share",)  # 固有输出分组=payment_type；scalar 全行保留


class Refused(Exception):
    """执行前受控拒绝（零执行证据：connection_factory 未被调用）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}")
        self.code, self.detail = code, detail


def default_connection_factory():
    """已核现有连接模式（MC-01 schema_probe/metrics_run 同款）：env 加载 + mysql.connector。"""
    import mysql.connector

    cfg = {}
    for envf in (Path(catmod.REPO) / "deploy/doris/.env.local", Path(catmod.REPO) / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return mysql.connector.connect(
        host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
        user="root", password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        connection_timeout=20, charset="utf8mb4")


class MetricEngine:
    def __init__(self, catalog_path: Path | None = None,
                 connection_factory=default_connection_factory,
                 profile: str = "v1"):
        if profile not in catmod.PROFILE_METRIC_SETS:
            raise Refused("profile_unknown", f"got={profile!r}")
        if catalog_path is not None and not isinstance(catalog_path, Path):
            # 路径身份修正：str 等非 Path 输入归一为 Path 后走标准校验（缺失→CatalogError），
            # 不再在装载前抛 AttributeError
            catalog_path = Path(catalog_path)
        self.profile = profile
        self.catalog = catmod.load_catalog(catalog_path, profile=profile)
        # 引擎侧固定身份复核（纵深防御：即使 catalog 装载层被绕过也不放行未签库）
        exp = catmod.EXPECTED
        if self.catalog["warehouse_binding"]["physical_db"] != exp["physical_db"]:
            raise Refused("engine_identity_mismatch", "physical_db")
        if self.catalog["warehouse_binding"]["data_version"] != exp["data_version"]:
            raise Refused("engine_identity_mismatch", "data_version")
        if set(self.catalog["metrics"]) != catmod.PROFILE_METRIC_SETS[profile]:
            raise Refused("engine_identity_mismatch", f"metric_set:{profile}")
        if set(self.catalog["runtime_capability"]["parameter_enums"]["m05_status_scope"]) != \
                catmod.EXPECTED_ENUM_SETS["m05_status_scope"]:
            raise Refused("engine_identity_mismatch", "m05_status_scope_set")
        if set(self.catalog["runtime_capability"]["parameter_enums"]["m06_freight_caliber"]) != \
                catmod.EXPECTED_ENUM_SETS["m06_freight_caliber"]:
            raise Refused("engine_identity_mismatch", "m06_freight_caliber_set")
        if self.profile == "v3":
            if set(self.catalog["runtime_capability"]["parameter_enums"].get("m12_duration_caliber") or []) != \
                    catmod.EXPECTED_ENUM_SETS["m12_duration_caliber"]:
                raise Refused("engine_identity_mismatch", "m12_duration_caliber_set")
            if set(self.catalog["runtime_capability"]["parameter_enums"].get("m20_text_caliber") or []) != \
                    catmod.EXPECTED_ENUM_SETS["m20_text_caliber"]:
                raise Refused("engine_identity_mismatch", "m20_text_caliber_set")
        if self.profile == "v4":
            for k in ("m12_duration_caliber", "m20_text_caliber", "m18_status_scope"):
                if set(self.catalog["runtime_capability"]["parameter_enums"].get(k) or []) != \
                        catmod.EXPECTED_ENUM_SETS[k]:
                    raise Refused("engine_identity_mismatch", f"{k}_set")
        self.db = self.catalog["warehouse_binding"]["physical_db"]
        self._factory = connection_factory

    # ---------- 参数校验（全部先于任何连接发生） ----------
    def _validate_request(self, metric_id, grouping, start, end, params):
        if metric_id not in catmod.PROFILE_METRIC_SETS[self.profile]:
            raise Refused("metric_not_in_whitelist",
                          f"got={metric_id!r}; profile={self.profile!r}")
        if grouping not in GROUPINGS:
            raise Refused("grouping_not_supported",
                          f"got={grouping!r}; supported={list(GROUPINGS)}; 其余维度 deferred")
        if not isinstance(start, str) or not isinstance(end, str):
            raise Refused("date_format_illegal", "start/end 必须为字符串")
        if not (_DATE_RE.match(start) and _DATE_RE.match(end)):
            raise Refused("date_format_illegal", f"start={start!r} end={end!r}")
        # 真实日历解析（root 预检缺口：2017-02-30 曾直达 factory）
        import datetime as _dt
        try:
            d_start = _dt.date(int(start[:4]), int(start[5:7]), int(start[8:10]))
            d_end = _dt.date(int(end[:4]), int(end[5:7]), int(end[8:10]))
        except ValueError:
            raise Refused("date_calendar_illegal", f"start={start!r} end={end!r}") from None
        if d_start >= d_end:
            raise Refused("window_invalid", "[start,end) 要求 start<end（按有效日期比较）")
        params = dict(params or {})
        allowed = set()
        if metric_id == "m05_payment_value_sum":
            allowed = {"status_scope"}
        elif metric_id == "m06_freight_amount_delivered":
            allowed = {"freight_caliber"}
        elif metric_id == "m12_avg_delivery_duration":
            allowed = {"duration_caliber"}
        elif metric_id == "m20_review_comment_coverage":
            allowed = {"text_caliber"}
        elif metric_id == "m18_payment_type_value_share":
            allowed = {"status_scope"}  # 展示筛选本批不提供——参数拒绝（先全方式分母再筛的语义未启用）
        # M07/M08/M09/M14/M17：不接受任何参数（状态变体拒绝——合同无此变体）
        unknown = set(params) - allowed
        if unknown:
            raise Refused("parameter_not_allowed", f"got={sorted(unknown)}; allowed={sorted(allowed)}")
        enums = self.catalog["runtime_capability"]["parameter_enums"]
        if metric_id == "m05_payment_value_sum":
            v = params.get("status_scope", "delivered")
            if v not in enums["m05_status_scope"]:
                raise Refused("status_scope_illegal", f"got={v!r}; enum={enums['m05_status_scope']}")
        if metric_id == "m06_freight_amount_delivered":
            v = params.get("freight_caliber", "order_freight")
            if v not in enums["m06_freight_caliber"]:
                raise Refused("freight_caliber_illegal", f"got={v!r}; enum={enums['m06_freight_caliber']}")
        if metric_id == "m12_avg_delivery_duration":
            v = params.get("duration_caliber", "ts_precise")
            if v not in enums["m12_duration_caliber"]:
                raise Refused("duration_caliber_illegal",
                              f"got={v!r}; enum={enums['m12_duration_caliber']}")
        if metric_id == "m20_review_comment_coverage":
            v = params.get("text_caliber", "body_text")
            if v not in enums["m20_text_caliber"]:
                raise Refused("text_caliber_illegal", f"got={v!r}; enum={enums['m20_text_caliber']}")
        if metric_id == "m18_payment_type_value_share":
            v = params.get("status_scope", "delivered")
            if v not in enums["m18_status_scope"]:
                raise Refused("status_scope_illegal",
                              f"got={v!r}; enum={enums['m18_status_scope']}")
        return params

    # ---------- SQL 编译（标识符全部来自冻结常量） ----------
    def _build_sql(self, metric_id, grouping, params):
        db = self.db
        win = "o.order_purchase_timestamp >= %(start)s AND o.order_purchase_timestamp < %(end)s"
        month_expr = "CAST(DATE_TRUNC(o.order_purchase_timestamp, 'month') AS DATE)"
        sel = f"{month_expr} AS month_start, " if grouping == "month" else ""
        grp = f" GROUP BY {month_expr} ORDER BY {month_expr}" if grouping == "month" else ""

        if metric_id == "m03_goods_unit_sales_delivered":
            body = (f"FROM `{db}`.`dwd_fact_order_item` i "
                    f"JOIN `{db}`.`dwd_fact_order` o ON o.order_id = i.order_id "
                    f"WHERE o.order_status = 'delivered' AND o.has_items = 1 "
                    f"AND i.price_valid = 1 AND {win}")
            expr, unit = "COUNT(*)", "units"
        elif metric_id == "m05_payment_value_sum":
            scope = params.get("status_scope", "delivered")
            status_pred = "AND o.order_status = 'delivered'" if scope == "delivered" else ""
            body = (f"FROM `{db}`.`dwd_fact_payment` p "
                    f"JOIN `{db}`.`dwd_fact_order` o ON o.order_id = p.order_id "
                    f"WHERE p.payment_value_valid = 1 {status_pred} AND {win}")
            expr, unit = "SUM(p.payment_value)", "BRL"
        elif metric_id == "m06_freight_amount_delivered":
            caliber = params.get("freight_caliber", "order_freight")
            if caliber == "order_freight":
                body = (f"FROM `{db}`.`dwd_fact_order` o "
                        f"WHERE o.order_status = 'delivered' AND o.has_items = 1 AND {win}")
                expr = "SUM(o.freight_amount_sum)"
            else:
                body = (f"FROM `{db}`.`dwd_fact_order_item` i "
                        f"JOIN `{db}`.`dwd_fact_order` o ON o.order_id = i.order_id "
                        f"WHERE o.order_status = 'delivered' AND o.has_items = 1 "
                        f"AND i.price_valid = 1 AND {win}")
                expr = "SUM(i.freight_value)"
            unit = "BRL"
        elif metric_id in ("m07_order_cancel_rate", "m08_observed_distinct_customers",
                           "m09_observed_repeat_purchase_rate"):
            sql, unit = self._build_state_customer_sql(metric_id, grouping, win, month_expr)
            self._final_guard(sql, metric_id)
            return sql, unit
        elif metric_id in ("m12_avg_delivery_duration", "m14_ontime_delivery_rate",
                           "m17_review_record_bad_rate", "m20_review_comment_coverage"):
            sql, unit = self._build_logistics_reviews_sql(metric_id, grouping, params)
            self._final_guard(sql, metric_id)
            return sql, unit
        elif metric_id == "m18_payment_type_value_share":
            sql, unit = self._build_payment_share_sql(grouping, params)
            self._final_guard(sql, metric_id)
            return sql, unit
        else:
            raise Refused("metric_not_compilable", f"got={metric_id!r}")

        sql = f"SELECT {sel}{expr} AS value {body}{grp}"
        self._final_guard(sql, metric_id)
        return sql, unit

    def _build_state_customer_sql(self, metric_id, grouping, win, month_expr):
        """B 批（M07/M08/M09）显式分支——绝不落入 A 批模板。"""
        db = self.db
        sel = f"{month_expr} AS month_start, " if grouping == "month" else ""
        grp = f" GROUP BY {month_expr} ORDER BY {month_expr}" if grouping == "month" else ""
        if metric_id == "m07_order_cancel_rate":
            num = "SUM(CASE WHEN o.order_status = 'canceled' THEN 1 ELSE 0 END)"
            sql = (f"SELECT {sel}{num} AS numerator, COUNT(*) AS denominator "
                   f"FROM `{db}`.`dwd_fact_order` o WHERE {win}{grp}")
            return sql, "ratio"
        if metric_id == "m08_observed_distinct_customers":
            sql = (f"SELECT {sel}COUNT(DISTINCT c.customer_unique_id) AS value "
                   f"FROM `{db}`.`dwd_fact_order` o "
                   f"JOIN `{db}`.`dim_customer` c ON c.customer_id = o.customer_id "
                   f"WHERE o.order_status = 'delivered' AND o.has_items = 1 AND {win}{grp}")
            return sql, "customers"
        # m09：CTE 按客户聚订单数（DISTINCT order_id），外层判 ≥2；month=窗口∩该月独立判定
        msel = f"{month_expr} AS month_start, " if grouping == "month" else ""
        outer_sel = "month_start, " if grouping == "month" else ""
        inner = (f"WITH oc AS (SELECT {msel}c.customer_unique_id AS cuid, "
                 f"COUNT(DISTINCT o.order_id) AS n "
                 f"FROM `{db}`.`dwd_fact_order` o "
                 f"JOIN `{db}`.`dim_customer` c ON c.customer_id = o.customer_id "
                 f"WHERE o.order_status = 'delivered' AND o.has_items = 1 AND {win} "
                 f"GROUP BY {('month_start, ' if grouping == 'month' else '')}c.customer_unique_id) "
                 f"SELECT {outer_sel}SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS numerator, "
                 f"COUNT(*) AS denominator FROM oc"
                 f"{' GROUP BY month_start ORDER BY month_start' if grouping == 'month' else ''}")
        return inner, "ratio"

    def _final_guard(self, sql: str, metric_id: str) -> None:
        head = sql.lstrip().lower()
        if not (head.startswith("select") or head.startswith("with")):
            raise Refused("statement_not_readonly", metric_id)
        if _FORBIDDEN_RE.search(sql):
            raise Refused("forbidden_token_in_sql", "guard-hit")
        # 每个表引用必须以冻结候选库限定出现（无裸表名）
        for t in ("dwd_fact_order", "dwd_fact_order_item", "dwd_fact_payment", "dim_customer",
                  "dwd_fact_review"):
            if sql.count(f"`{t}`") != sql.count(f"`{self.db}`.`{t}`"):
                raise Refused("qualification_missing", f"table={t}")

    # ---------- 执行 ----------
    def query(self, metric_id: str, *, start: str, end: str,
              grouping: str = "scalar", params: dict | None = None) -> dict:
        params = self._validate_request(metric_id, grouping, start, end, params)
        sql, unit = self._build_sql(metric_id, grouping, params)
        sql_sha = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        bind = {"start": start, "end": end}
        t0 = time.monotonic()
        conn = self._factory()
        try:
            cur = conn.cursor()
            cur.execute(sql, bind)
            cols = [d[0] for d in cur.description] if cur.description else []
            raw = cur.fetchall()
        finally:
            try:
                conn.close()
            except Exception:
                pass
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        rows, raw_null = [], False
        is_ratio = metric_id in RATIO_METRICS
        is_avg = metric_id in AVG_METRICS
        is_share = metric_id in SHARE_METRICS
        zero_denominator_null = False
        avg_null_retained = False
        for r in raw:
            if is_share:
                row, zero = self._share_row(r, grouping)
                zero_denominator_null = zero_denominator_null or zero
                rows.append(row)
                continue
            if is_ratio:
                row, zero = self._ratio_row(r, grouping)
                zero_denominator_null = zero_denominator_null or zero
                rows.append(row)
                continue
            if is_avg:
                # ROOT-MC04-1/2：真实路径按口径传精确支撑；空集 value=NULL 保留（不置 coalesce 标记）
                caliber = params.get("duration_caliber", "ts_precise")
                row = self._avg_row(r, grouping, caliber=caliber)
                if row["avg_null_retained"]:
                    avg_null_retained = True
                rows.append(row)
                continue
            month = str(r[0]) if grouping == "month" else None
            val = r[-1]
            if val is None:
                raw_null = True
                val = Decimal(0)  # A 批合同 empty_set=returns_0（SUM 空窗）；B 批 M08 COUNT 天然 0
            if isinstance(val, Decimal):
                val = str(val)
            rows.append({"month_start": month, "value": val})
        if grouping == "scalar" and not is_share:
            rows = rows[:1]  # M18 例外：scalar 为固有多行输出（全部 payment_type 行保留）

        wb = self.catalog["warehouse_binding"]
        return {
            "metric_id": metric_id,
            "granularity": grouping,
            "window": {"start": start, "end": end, "convention": "[start,end)"},
            "unit": unit,
            "params": params,
            "rows": rows,
            "provenance": {
                "physical_db": wb["physical_db"],
                "data_version": wb["data_version"],
                "warehouse_manifest_sha256": wb["manifest_sha256"],
                "catalog_version": self.catalog["catalog_version"],
                "catalog_sha256": self.catalog["_catalog_sha256"],
                "upstream_contract_sha256": self.catalog["authority"]["upstream_contract"]["sha256"],
                "sql_sha256": sql_sha,
                "sql": sql,
                "empty_set_coalesced_per_contract": raw_null,  # 仅 A 批 SUM→0 真补零时 True
                "zero_denominator_null": zero_denominator_null if (is_ratio or is_share) else None,
                "avg_null_retained": avg_null_retained if is_avg else None,
                "empty_window_no_rows": (not rows) if is_share else None,
                "share_denominator_semantics":
                    "window+status_scope total (tot CTE, not partitioned by payment_type)"
                    if is_share else None,
                "profile": self.profile,
                "elapsed_ms": elapsed_ms,
                "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
            },
        }

    @staticmethod
    def _share_row(r, grouping):
        """M18 装配：金额 Decimal 不预舍入；fraction=Decimal 全精度；总分为 0→value NULL。"""
        if grouping == "month":
            month, payment_type, num, den = str(r[0]), str(r[1]), r[2], r[3]
        else:
            month, payment_type, num, den = None, str(r[0]), r[1], r[2]
        num_d = Decimal(str(num)) if num is not None else Decimal(0)
        den_d = Decimal(str(den)) if den is not None else Decimal(0)
        if den_d == 0:
            value, zero = None, True
        else:
            value, zero = str(num_d / den_d), False
        return ({"month_start": month, "payment_type": payment_type,
                 "numerator_amount": str(num_d), "denominator_amount": str(den_d),
                 "value": value}, zero)

    @staticmethod
    def _ratio_row(r, grouping):
        """比率行装配：SUM 空集分子 NULL→0；分母 0→value NULL；fraction Decimal 全精度。"""
        numerator = int(r[-2]) if r[-2] is not None else 0
        denominator = int(r[-1]) if r[-1] is not None else 0
        month = str(r[0]) if grouping == "month" else None
        if denominator == 0:
            return ({"month_start": month, "numerator": numerator,
                     "denominator": denominator, "value": None}, True)
        frac = Decimal(numerator) / Decimal(denominator)  # 默认 28 位上下文，不提前舍入
        return ({"month_start": month, "numerator": numerator,
                 "denominator": denominator, "value": str(frac)}, False)

    @staticmethod
    def _avg_row(r, grouping, caliber=None):
        """M12 装配（ROOT-MC04-1/2 修复后语义）。

        - caliber=None：旧受控 fixture 兼容路径（第 4 元素按 total_days 原样保留——C16 测试不改）；
        - caliber='ts_precise'：第 4 元素=SQL 原始整数总秒；total_days=Decimal(秒)/86400 应用层精确生成；
        - caliber='natural_day'：第 4 元素=整数总天。
        空集：value=NULL（保留，不 coalesce）+avg_null_retained=True；n=0；总量 0。
        """
        month = str(r[0]) if grouping == "month" else None
        value = r[-3]
        n = int(r[-2]) if r[-2] is not None else 0
        support = r[-1]
        avg_null = value is None
        if isinstance(value, float):
            value = repr(value)
        elif isinstance(value, Decimal):
            value = str(value)
        if caliber is None:
            total_days = str(Decimal(str(support))) if support is not None else "0"
            return {"month_start": month, "value": value, "n": n,
                    "total_days": total_days, "avg_null_retained": avg_null}
        if caliber == "ts_precise":
            total_seconds = int(support) if support is not None else 0
            total_days = str(Decimal(total_seconds) / Decimal(86400)) if total_seconds else "0"
            return {"month_start": month, "value": value, "n": n,
                    "total_days": total_days, "total_seconds": total_seconds,
                    "avg_null_retained": avg_null}
        total_days_natural = int(support) if support is not None else 0
        return {"month_start": month, "value": value, "n": n,
                "total_days": str(total_days_natural),
                "total_days_natural": total_days_natural,
                "avg_null_retained": avg_null}

    def _build_logistics_reviews_sql(self, metric_id, grouping, params):
        """C 批（M12/M14/M17/M20）显式分支——订单指标按购买日、评价指标按提交日窗口。"""
        db = self.db
        m_o = "CAST(DATE_TRUNC(o.order_purchase_timestamp, 'month') AS DATE)"
        m_r = "CAST(DATE_TRUNC(r.review_creation_date, 'month') AS DATE)"
        win_o = "o.order_purchase_timestamp >= %(start)s AND o.order_purchase_timestamp < %(end)s"
        win_r = "r.review_creation_date >= %(start)s AND r.review_creation_date < %(end)s"
        if metric_id == "m12_avg_delivery_duration":
            caliber = params.get("duration_caliber", "ts_precise")
            sel = f"{m_o} AS month_start, " if grouping == "month" else ""
            grp = f" GROUP BY {m_o} ORDER BY {m_o}" if grouping == "month" else ""
            if caliber == "ts_precise":
                expr = ("TIMESTAMPDIFF(SECOND, o.order_purchase_timestamp, "
                        "o.order_delivered_customer_date)")
                value = f"AVG({expr}) / 86400.0"
                # ROOT-MC04-1：SQL 只回原始整数总秒（不做 /86400.0——DB 定点 scale4 会截断总量）；
                # 别名 total_days_source_seconds=total_days 的精确源（整数秒）；
                # total_days 由应用层 Decimal(总秒)/86400 精确生成
                support = f"SUM({expr}) AS total_days_source_seconds"
            else:  # natural_day
                expr = "DATEDIFF(o.order_delivered_customer_date, o.order_purchase_timestamp)"
                value = f"AVG({expr})"
                support = f"SUM({expr}) AS total_days_natural"
            sql = (f"SELECT {sel}{value} AS value, COUNT(*) AS n, {support} "
                   f"FROM `{db}`.`dwd_fact_order` o "
                   f"WHERE o.order_status = 'delivered' "
                   f"AND o.order_delivered_customer_date IS NOT NULL "
                   f"AND o.order_delivered_customer_date >= o.order_purchase_timestamp "
                   f"AND {win_o}{grp}")
            return sql, "days"
        if metric_id == "m14_ontime_delivery_rate":
            sel = f"{m_o} AS month_start, " if grouping == "month" else ""
            grp = f" GROUP BY {m_o} ORDER BY {m_o}" if grouping == "month" else ""
            num = "SUM(CASE WHEN o.late_flag = 0 THEN 1 ELSE 0 END)"
            sql = (f"SELECT {sel}{num} AS numerator, COUNT(*) AS denominator "
                   f"FROM `{db}`.`dwd_fact_order` o "
                   f"WHERE o.order_status = 'delivered' AND o.m13_excluded_reason IS NULL "
                   f"AND {win_o}{grp}")
            return sql, "ratio"
        # M17/M20：评价行粒（无 join——避免扇出），提交日窗口
        sel = f"{m_r} AS month_start, " if grouping == "month" else ""
        grp = f" GROUP BY {m_r} ORDER BY {m_r}" if grouping == "month" else ""
        if metric_id == "m17_review_record_bad_rate":
            num = "SUM(CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END)"
            sql = (f"SELECT {sel}{num} AS numerator, COUNT(*) AS denominator "
                   f"FROM `{db}`.`dwd_fact_review` r "
                   f"WHERE r.score_valid = 1 AND {win_r}{grp}")
            return sql, "ratio"
        # m20：text_caliber 受控谓词（枚举白名单→固定 SQL 片段）
        caliber = params.get("text_caliber", "body_text")
        body = "(r.review_comment_message IS NOT NULL AND TRIM(r.review_comment_message) <> '')"
        if caliber == "body_text":
            pred = body
        else:  # any_text
            pred = (f"({body} OR (r.review_comment_title IS NOT NULL "
                    f"AND TRIM(r.review_comment_title) <> ''))")
        num = f"SUM(CASE WHEN {pred} THEN 1 ELSE 0 END)"
        sql = (f"SELECT {sel}{num} AS numerator, COUNT(*) AS denominator "
               f"FROM `{db}`.`dwd_fact_review` r "
               f"WHERE r.score_valid = 1 AND {win_r}{grp}")
        return sql, "ratio"

    def _build_payment_share_sql(self, grouping, params):
        """M18：支付行粒金额占比——分母=tot CTE 同窗口/同 scope 全量总金额（不按类型 partition）。"""
        db = self.db
        scope = params.get("status_scope", "delivered")
        status_pred = "AND o.order_status = 'delivered'" if scope == "delivered" else ""
        win_o = "o.order_purchase_timestamp >= %(start)s AND o.order_purchase_timestamp < %(end)s"
        m_o = "CAST(DATE_TRUNC(o.order_purchase_timestamp, 'month') AS DATE)"
        msel = f"{m_o} AS month_start, " if grouping == "month" else ""
        if grouping == "month":
            # tot 按月求和（每行配同月总额）；pay 按月×类型分组
            sql = (f"WITH pay AS (SELECT {m_o} AS month_start, p.payment_type AS payment_type, "
                   f"p.payment_value AS payment_value "
                   f"FROM `{db}`.`dwd_fact_payment` p "
                   f"JOIN `{db}`.`dwd_fact_order` o ON o.order_id = p.order_id "
                   f"WHERE p.payment_value_valid = 1 {status_pred} AND {win_o}), "
                   f"tot AS (SELECT month_start, SUM(payment_value) AS denominator_amount "
                   f"FROM pay GROUP BY month_start) "
                   f"SELECT pay.month_start, pay.payment_type, "
                   f"SUM(pay.payment_value) AS numerator_amount, "
                   f"tot.denominator_amount AS denominator_amount "
                   f"FROM pay JOIN tot ON tot.month_start = pay.month_start "
                   f"GROUP BY pay.month_start, pay.payment_type, tot.denominator_amount "
                   f"ORDER BY pay.month_start, pay.payment_type")
        else:
            sql = (f"WITH pay AS (SELECT p.payment_type AS payment_type, "
                   f"p.payment_value AS payment_value "
                   f"FROM `{db}`.`dwd_fact_payment` p "
                   f"JOIN `{db}`.`dwd_fact_order` o ON o.order_id = p.order_id "
                   f"WHERE p.payment_value_valid = 1 {status_pred} AND {win_o}), "
                   f"tot AS (SELECT SUM(payment_value) AS denominator_amount FROM pay) "
                   f"SELECT pay.payment_type, "
                   f"SUM(pay.payment_value) AS numerator_amount, "
                   f"(SELECT denominator_amount FROM tot) AS denominator_amount "
                   f"FROM pay GROUP BY pay.payment_type ORDER BY pay.payment_type")
        return sql, "ratio"
