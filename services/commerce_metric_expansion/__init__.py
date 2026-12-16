# -*- coding: utf-8 -*-
"""MC-02 交易 3 指标新增独立实现（候选只读；scalar/month 最小能力）。

公开面：catalog.load_catalog / engine.MetricEngine / cli.main。
设计依据：MC-01 revision3 metric_contracts_v2（eb25ee54…）+ revision2 canonical_sql_map。
"""
from . import catalog, engine  # noqa: F401

__all__ = ["catalog", "engine"]
