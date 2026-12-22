# -*- coding: utf-8 -*-
"""U1-03 受控目录扩展（所有权：agent/unified/catalog_ext.py，新文件）。

用户 turn13 选项 A 明确授权：为解决 U1-03-review-1 唯一阻塞 U1-03-R1-B1
（冻结用例 U1B-MT-12 T2 需要的 month_overview_2018_07 键在冻结目录中缺失），
在本 U1 自有模块面扩展受控目录键——**不修改任何 645 保护文件磁盘字节**
（services/monthly_analysis.py 等零改动），不新增任何 SQL：

- 复用既有已批准 month_overview 固定只读模板（monthly_analysis.SQL_MONTH_OVERVIEW，
  经同一 sql_guard AST/白名单与 execute_approved 批准账户只读执行，同一
  ads_v_sales_overview 视图）；仅注册键→intent=month_overview、params={"a": "2018-07"}；
- MonthlyAnalyzer.answer() 与 CommercePlanner.capability_context() 均在运行期
  读取 QUESTION_CATALOG 字典 → 注册后 Planner（上下文目录表）与 Executor
  （键查找）在 U1 对话路径下均可识别并执行；
- 注册仅在 U1 对话路径生效（由 agent/unified/conversation.py 在会话面初始化时
  调用 register_authorized_extensions()；幂等；进程内注册，不改磁盘）；
- 授权元数据随注册返回并进入 U1-03 报告，全程可审计。
"""
from __future__ import annotations

import threading

AUTHORIZATION = {
    "granted_by": "U1-03: 用户 turn13 明确裁决（选项 A）；U2-02: root 五路径精确授权"
                   "（u2_status source_evolution_authorizations，含本文件）",
    "for": "U1-03: month_overview_2018_07 目录键缺失（U1-03-R1-B1）；"
            "U2-02: 单月品类贡献目录键缺失——冻结目录无单月品类键，用户明确单月问句"
            "曾被迫选 compare_2018_06_07 双月执行（CE-03）",
    "scope": "仅 U1/U2 对话路径；复用既有固定只读模板（month_pair_compare handler 内"
              " SQL_MONTH_OVERVIEW/SQL_CATEGORY_MONTH，同 sql_guard/execute_approved）；"
              "零新 SQL；零 645 保护文件磁盘字节改动（运行期内存注册面）；"
              "同月参数 a=b 收敛执行范围（无 7 月行，不存在事后删行）",
    "stage": "U1-03 + U2-02",
    "recorded_in": "docs/implementation/U1-03/execution_report.json（rev3）；"
                    "docs/implementation/U2-01/execution_report.json（演进授权链）；"
                    "docs/implementation/U2-02/execution_report.json（本轮）",
}

# 授权扩展键（与冻结条目同形状：question/intent/params；intent 既有，模板既有）。
# U2-02（CE-03）：category_month_2018_06——单月品类贡献。intent=month_pair_compare
# 复用既有固定模板路径（overview(a)+SQL_CATEGORY_MONTH(a)+(b)），a=b 同月参数使
# 执行范围收敛于 2018-06（不执行 7 月；delta 表退化为同月对照，如实保留）。
AUTHORIZED_KEYS: dict[str, dict] = {
    "month_overview_2018_07": {
        "question": "2018年7月经营概况：金额、订单数、客单价",
        "intent": "month_overview",
        "params": {"a": "2018-07"},
    },
    "category_month_2018_06": {
        "question": "2018年6月各品类销售贡献和当月总额。",
        "intent": "month_pair_compare",
        "params": {"a": "2018-06", "b": "2018-06"},
    },
}

_lock = threading.Lock()
_registered = False
_last_result: dict | None = None


def register_authorized_extensions() -> dict:
    """幂等注册授权键进受控目录与计划契约运行期副本（两者均为内存 dict/list；
    冻结源磁盘字节不变）。返回审计面（applied/already + authorization + 形状核验）。

    三个运行期识别面（缺一不可，均为既有冻结代码的运行期读取点）：
    ① Planner 上下文：capability_context→_catalog_month_sets() 读 QUESTION_CATALOG；
    ② 执行器路由：MonthlyAnalyzer.answer(question_key) / nodes._resolve_monthly_key
       读 QUESTION_CATALOG（同一冻结 SQL_MONTH_OVERVIEW 固定模板+execute_approved）；
    ③ 计划契约闸：commerce_contracts._schema_gate 读 _QP_CONTRACT（冻结 JSON 的
       运行期内存副本）的 params.d07_question_key.enum——注册键不进 enum 则
       GATE_REJECTED（SCHEMA_CONFORMANCE）。"""
    global _registered, _last_result
    with _lock:
        if _registered and _last_result is not None:
            return dict(_last_result)
        import monthly_analysis as ma
        import commerce_contracts as cc
        applied: list[str] = []
        already: list[str] = []
        enum_extended: list[str] = []
        for key, entry in AUTHORIZED_KEYS.items():
            if key in ma.QUESTION_CATALOG:
                already.append(key)
            else:
                # 形状守卫：intent 必须是既有受控 intent（复用既有模板路径）；
                # params 仅允许既有白名单形参（a/b/n）；月份格式 YYYY-MM
                if entry["intent"] not in ma.METRIC_BY_INTENT:
                    raise ValueError(f"扩展键 {key} intent 非既有受控 intent（拒绝注册）")
                allowed_params = {"a", "b", "n"}
                if not set(entry["params"]) <= allowed_params:
                    raise ValueError(f"扩展键 {key} params 越界（拒绝注册）")
                for v in entry["params"].values():
                    if isinstance(v, str) and not (len(v) == 7 and v[4] == "-"):
                        raise ValueError(f"扩展键 {key} 月份参数格式非法（拒绝注册）")
                ma.QUESTION_CATALOG[key] = dict(entry)
                applied.append(key)
            # ③ 计划契约运行期副本：d07_question_key enum 追加（磁盘 JSON 不变）
            spec = (cc._QP_CONTRACT.get("properties", {}).get("params", {})
                     .get("properties", {}).get("d07_question_key", {}))
            enum_list = spec.get("enum")
            if not isinstance(enum_list, list):
                raise ValueError("契约运行期副本缺 d07_question_key.enum（拒绝注册）")
            if key not in enum_list:
                enum_list.append(key)
                enum_extended.append(key)
        shape = verify_registration()
        gate_shape = verify_contract_enum(cc)
        _registered = True
        _last_result = {"applied": applied, "already_registered": already,
                         "contract_enum_extended": enum_extended,
                         "authorization": AUTHORIZATION, "shape_check": shape,
                         "gate_shape_check": gate_shape,
                         "catalog_key_count": len(ma.QUESTION_CATALOG),
                         "note": "运行期注册（QUESTION_CATALOG + 契约内存副本 enum）；"
                                 "复用冻结 SQL_MONTH_OVERVIEW 固定只读模板"
                                 "（sql_guard/批准账户/ads_v_sales_overview 同一执行路径）；"
                                 "冻结源与契约 JSON 磁盘字节零改动"}
        return dict(_last_result)


def verify_contract_enum(cc) -> dict:
    """只读验证：契约内存副本 enum 已含授权键（磁盘文件 SHA 另由 baseline 645 保证）。"""
    spec = (cc._QP_CONTRACT.get("properties", {}).get("params", {})
             .get("properties", {}).get("d07_question_key", {}))
    return {"enum_contains_authorized": all(k in spec.get("enum", [])
                                              for k in AUTHORIZED_KEYS),
             "enum_len": len(spec.get("enum", [])),
             "note": "磁盘契约 JSON 未改（baseline 645 + SHA 由报告登记）"}


def verify_registration() -> dict:
    """只读验证：注册键的 intent/params 可被既有模板路径消费（不执行 SQL）。"""
    import monthly_analysis as ma
    out: dict[str, dict] = {}
    for key in AUTHORIZED_KEYS:
        q = ma.QUESTION_CATALOG.get(key)
        if q is None:
            out[key] = {"present": False}
            continue
        intent = q["intent"]
        out[key] = {
            "present": True,
            "intent": intent,
            "intent_in_metric_map": intent in ma.METRIC_BY_INTENT,
            "metrics_used": list(ma.METRIC_BY_INTENT.get(intent, [])),
            "params": dict(q["params"]),
            "executor_lookup": "MonthlyAnalyzer.answer(question_key) 运行期字典查找",
            "template": "SQL_MONTH_OVERVIEW（冻结固定文本；%(a)s 仅绑定月份）",
        }
    return out


def registration_status() -> dict:
    """当前进程注册状态（审计面）。"""
    import monthly_analysis as ma
    return {"registered": _registered, "keys": list(AUTHORIZED_KEYS),
             "keys_in_catalog": [k for k in AUTHORIZED_KEYS if k in ma.QUESTION_CATALOG],
             "last_result": _last_result}
