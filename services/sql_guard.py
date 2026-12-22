"""D07 SQL Guard：受控只读 SQL 静态校验（sqlglot 30.37.0，read="doris"）。

安全模型（LIMIT 不充当只读保护）：
1. 只读 = AST 结构白名单 + 物理对象白名单（仅批准 ADS/DWS 视图）+ app 账户真实 GRANT 收窄三重独立保障；
2. 解析层 fail-closed：多语句（parse 长度>1 或 Block）、解析失败、非 SELECT/UNION 顶层
   （Show/Describe/Use/Set/Kill/Command 等——本机 30.37.0 实测 SHOW 解析为 Show 节点而非
   Command，见 tests/sql_guard）、INTO/写节点/表函数/参数占位一律拒绝；
3. 递归 scope 检查：traverse_scope 为空 = 不可分析（fail-closed，不当作安全）；逐 scope 用
   selected_sources + table_argument_sources 枚举来源——exp.Table 必须是
   `commerce_dw.<批准视图>` 精确小写两段名（catalog 非空拒绝），Scope（CTE/派生表）放行但其
   内容经自身 scope 递归校验；裸名不在可见来源集 = 未解析物理表 → 拒绝；
4. WITH RECURSIVE 拒绝：本机实测 doris 方言将 RECURSIVE 解析为普通 Select（with=None），
   故用"CTE 名出现在自身定义来源集"检测自引用递归并拒绝（受控模板无需递归 CTE）；
5. 标识符精确小写匹配（MySQL CASE_SENSITIVE 归一策略——大小写不同 = 不同对象，拒绝）。

版本纪律：sqlglot==30.37.0（requirements-d07.lock.txt）；本模块在 import 时校验安装版本，
不符即拒绝执行（解析器行为随 MINOR 版本破坏性变化，静态调研结论不跨版本复用）。
"""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field

PINNED_SQLGLOT_VERSION = "30.37.0"

APP_DB = "commerce_dw"
# D07 批准端点：5 个当前发布态稳定 ADS/DWS 视图 + 本阶段自有只读投影
# ads_v_category_monthly_d07（delivered 口径 M11；root 授权唯一新增对象；
# 旧 ads_v_category_ranking=全期×全状态，仅独立诊断，不冒充 M11）
APPROVED_VIEWS = frozenset(
    {
        "dws_sales_monthly",
        "dws_logistics_monthly",
        "v_order_logistics",
        "ads_v_category_ranking",
        "ads_v_sales_overview",
        "ads_v_category_monthly_d07",
    }
)
DIAGNOSTIC_ONLY_VIEWS = frozenset({"ads_v_category_ranking"})  # 不得映射为 M11

# 显式拒绝的 AST 节点类型（本机 30.37.0 实测覆盖：SHOW=Show、DESCRIBE=Describe、
# USE=Use、SET=Set、KILL=Kill、GRANT/CALL=Command 回退；LATERAL=Laterally 包装 UDTF）
_REJECT_NODE_NAMES = frozenset(
    {
        "Insert",
        "Update",
        "Delete",
        "Merge",
        "TruncateTable",
        "Drop",
        "Create",
        "Alter",
        "AlterTable",
        "RenameTable",
        "Grant",
        "Revoke",
        "Command",
        "Show",
        "Describe",
        "Use",
        "Set",
        "Kill",
        "Analyze",
        "Cache",
        "Uncache",
        "LoadData",
        "Export",
        "Into",
        "Transaction",
        "Commit",
        "Rollback",
        "Checkpoint",
        "Vacuum",
        "Attach",
        "Detach",
        "Pragma",
        "Placeholder",
        "Parameter",
        "SessionParameter",
        "Catalog",
        "Schema",
        "Values",
        "TableFunction",
        "Anonymous",  # Anonymous = 未建模调用（含表函数回退形态）
        "Lateral",  # LATERAL Join 载体（其内 UDTF 由 exp.UDTF 继承检测覆盖）
    }
)


def _check_version() -> None:
    mod = importlib.import_module("sqlglot")
    if getattr(mod, "__version__", None) != PINNED_SQLGLOT_VERSION:
        raise SqlGuardError(
            "SQLGUOT_VERSION_MISMATCH",
            f"installed={getattr(mod, '__version__', None)!r} pinned={PINNED_SQLGLOT_VERSION!r}"
            "（requirements-d07.lock.txt；解析器 MINOR 版本为破坏性变更，禁止未固定版本下放行）",
        )


class SqlGuardError(Exception):
    """受控拒绝（带 reason code；不含原始 SQL 全文回显职责由调用方决定）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list = field(default_factory=list)
    statement_type: str = ""
    referenced_views: list = field(default_factory=list)
    cte_names: list = field(default_factory=list)
    has_limit: bool = False


def _table_fq(t) -> tuple:
    """(catalog, db, name) 原样（大小写敏感；unquoted 标识符按解析保留）。"""
    name = getattr(t.this, "name", None) if t.this is not None else None
    return (t.catalog or "", t.db or "", name or "")


def validate_sql(sql: str, *, allowed_views=APPROVED_VIEWS, app_db=APP_DB) -> GuardResult:
    """静态校验一条只读受控 SQL。通过返回 GuardResult(ok=True)；拒绝 raise SqlGuardError。"""
    _check_version()
    import sqlglot
    import sqlglot.expressions as exp
    from sqlglot.optimizer.scope import Scope, build_scope, traverse_scope

    if not isinstance(sql, str) or not sql.strip():
        raise SqlGuardError("EMPTY_SQL")

    try:
        stmts = sqlglot.parse(sql, read="doris")
    except Exception as e:
        raise SqlGuardError("PARSE_FAILED", f"{type(e).__name__}（解析失败即拒绝）") from None
    real = [s for s in stmts if s is not None]
    if len(stmts) != len(real) or any(s is None for s in stmts):
        raise SqlGuardError("UNPARSED_STATEMENT", "parse 结果含 None 分支——fail-closed")
    if len(real) > 1 or isinstance(real[0], exp.Block):
        raise SqlGuardError("MULTI_STATEMENT", f"statements={len(real)}（单语句限定）")
    stmt = real[0]

    # 顶层只允许 SELECT / UNION（括号包裹的子查询解包）
    root = stmt
    while isinstance(root, exp.Subquery) or isinstance(root, exp.Paren):
        root = root.this
    if not isinstance(root, (exp.Select, exp.Union)):
        raise SqlGuardError(
            "TOP_LEVEL_NOT_READONLY",
            f"root={type(root).__name__}（仅 SELECT/UNION；Show/Describe/Use/Set/Kill/Command/DDL/DML 一律拒绝）",
        )

    # 显式拒绝节点全树扫描（含 CTE/子查询/UNION 分支内部）+ 建模 UDTF 继承检测
    # （NB01：UNNEST/EXPLODE/FLATTEN 等被 sqlglot 建模为 exp.UDTF 子类——30.37.0 实测
    #   Unnest mro: Unnest→Expression→Func→Condition→UDTF；不靠字符串/名字特判，
    #   按真实继承 API 检测，未来新增建模 UDTF 自动覆盖）
    bad_nodes = []
    for node in stmt.walk():
        cls = type(node).__name__
        if cls in _REJECT_NODE_NAMES:
            bad_nodes.append(f"{cls}@{getattr(node, 'sql', lambda: '')()[:40]}")
        elif isinstance(node, exp.UDTF):
            bad_nodes.append(f"UDTF:{cls}@{getattr(node, 'sql', lambda: '')()[:40]}")
    if bad_nodes:
        raise SqlGuardError("FORBIDDEN_NODE", "; ".join(sorted(set(bad_nodes))[:6]))

    # 表函数/匿名表来源：exp.Table 的 this 非 Identifier = 表函数/派生物 → 拒绝
    for t in stmt.find_all(exp.Table):
        if t.this is not None and not isinstance(t.this, exp.Identifier):
            raise SqlGuardError("TABLE_FUNCTION", t.sql()[:80])
        cat, db, name = _table_fq(t)
        if cat:
            raise SqlGuardError("THREE_PART_NAME", t.sql()[:80] + "（catalog 限定拒绝）")

    # WITH / CTE：拒绝递归（with_.recursive 显式标志 + scope 自引用双检测，本机 30.37.0 实测）
    cte_names: list[str] = []
    with_node = root.args.get("with_") if isinstance(root, exp.Select) else None
    if with_node is not None:
        if with_node.args.get("recursive"):
            raise SqlGuardError("RECURSIVE_CTE", "WITH RECURSIVE 拒绝（受控模板无递归需求）")
        for cte in with_node.expressions:
            cte_names.append(cte.alias)

    # 递归 scope 分析
    scopes = traverse_scope(stmt)
    if not scopes:
        raise SqlGuardError("UNSCOPEABLE", "traverse_scope 为空——不可分析即拒绝（fail-closed）")
    build_scope(stmt)  # 根 scope 一致性（异常即拒绝）
    referenced_views: list[str] = []
    seen_physical: set[str] = set()
    for scope in scopes:
        sources = dict(scope.selected_sources)
        try:
            tas = dict(scope.table_argument_sources())
        except Exception as e:
            raise SqlGuardError("TABLE_ARGUMENT_ANALYSIS_FAILED", type(e).__name__) from None
        for name, (node, src) in list(sources.items()) + list(tas.items()):
            if isinstance(src, exp.Table):
                cat, db, tname = _table_fq(src)
                key = f"{db}.{tname}"
                if key in seen_physical:
                    continue
                seen_physical.add(key)
                if db != app_db:
                    raise SqlGuardError(
                        "NON_WHITELIST_DB", f"{key}（仅允许 {app_db}.<批准视图>；候选物理库/系统库/主库基表拒绝）"
                    )
                if tname not in allowed_views:
                    raise SqlGuardError("NON_WHITELIST_OBJECT", f"{key}（批准视图集={sorted(allowed_views)}）")
                if re.fullmatch(r"[a-z_][a-z0-9_]*", tname or "") is None:
                    raise SqlGuardError("IDENTIFIER_SHAPE", key)
                referenced_views.append(key)
            elif isinstance(src, Scope):
                cte_or_derived = getattr(node, "alias", None) or name
                cte_names.append(f"(scope){cte_or_derived}")
            else:
                raise SqlGuardError("UNKNOWN_SOURCE", f"{name}->{type(src).__name__}")

    # 递归 CTE 检测（scope 自引用兜底；with_.recursive 已显式拒绝）
    cte_bodies = {}
    if with_node is not None:
        for cte in with_node.expressions:
            cte_bodies[id(cte.this)] = cte.alias
    for scope in scopes:
        alias = cte_bodies.get(id(scope.expression))
        if alias and any(name == alias for name, _ in scope.selected_sources.items()):
            raise SqlGuardError("RECURSIVE_CTE", alias)

    limit = root.args.get("limit") or stmt.args.get("limit")
    # 受控只读约束：语句必须至少引用一个批准视图（零来源语句——如无对象 UNNEST——一律拒绝）
    if not referenced_views:
        raise SqlGuardError("NO_APPROVED_REFERENCE", "语句未引用任何批准视图（零来源构造拒绝；表函数/常量查询不放行）")
    return GuardResult(
        ok=True,
        reason_codes=[],
        statement_type=type(root).__name__,
        referenced_views=sorted(set(referenced_views)),
        cte_names=cte_names,
        has_limit=limit is not None,
    )


def require_readonly_select(sql: str, **kw) -> GuardResult:
    """便捷入口：validate + 必须带 LIMIT（受控端点策略：物化行必须有限；只读性不依赖 LIMIT）。"""
    res = validate_sql(sql, **kw)
    if not res.has_limit:
        raise SqlGuardError("LIMIT_REQUIRED", "受控物化查询必须显式 LIMIT（只读性另由 AST+白名单+GRANT 保证）")
    return res


if __name__ == "__main__":
    import sys

    _check_version()
    q = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        r = require_readonly_select(q)
        print("OK", r.statement_type, r.referenced_views, "limit=", r.has_limit)
    except SqlGuardError as e:
        print("REJECTED", e)
        sys.exit(2)
