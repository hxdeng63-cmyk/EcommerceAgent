# -*- coding: utf-8 -*-
"""BLOCK-4 修复：严格区分『确认库不存在』与观测失败。

- _derived_db_exists(cur)：SHOW DATABASES 精确比对库名（只读、无歧义）。
- _is_unknown_derived_db(exc)：仅识别【绑定本派生库名】的 'Unknown database' 文本（1105 是
  通用码——任意 1105 不当 NONE；网络/权限/语法一律 OBSERVATION_FAILED 零写）。
- bootstrap 状态机：库不存在（SHOW DATABASES 确认）且 SHOW TRANSACTION 异常文本匹配
  本库名 Unknown database → 视为『库确认不存在』（fresh 语义），仍须无既往写尝试。
  其它任何异常→OBSERVATION_FAILED。
"""
from __future__ import annotations

DERIVED_DB = "commerce_dw_cand_g514423729791_m19v1"
UNKNOWN_DB_TOKEN = "Unknown database"
LABEL_NOT_FOUND_TOKEN = "does not exist"
# 安全摘要：不输出库名以外敏感内容；errno/code 仅记录数字。


def is_label_txn_not_found(exc: Exception) -> bool:
    """库存在但事务/label 不存在（实测暖探针：1105 'transaction with label … does not exist'）。"""
    text = str(exc)
    return (LABEL_NOT_FOUND_TOKEN in text and "transaction with label" in text.lower()
            and UNKNOWN_DB_TOKEN not in text)


def derived_db_exists(cur, derived_db: str = DERIVED_DB) -> bool:
    """SHOW DATABASES 精确判存在（只读）。"""
    cur.execute("SHOW DATABASES")
    return any(str(r[0]) == derived_db for r in cur.fetchall())


def is_unknown_derived_db(exc: Exception, derived_db: str = DERIVED_DB) -> bool:
    """仅当异常文本同时含 'Unknown database' 与本派生库名时判真（绑定库名——通用 1105 不算）。"""
    text = str(exc)
    return UNKNOWN_DB_TOKEN in text and f"'{derived_db}'" in text


def safe_exc_summary(exc: Exception) -> dict:
    """安全异常摘要：类型/errno/code/含 Unknown database 标记（不透传原始消息）。"""
    code = getattr(exc, "errno", None)
    return {"type": type(exc).__name__, "errno": code,
            "token_unknown_database": UNKNOWN_DB_TOKEN in str(exc)}
