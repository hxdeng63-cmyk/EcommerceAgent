# -*- coding: utf-8 -*-
"""commerce 通用规划策略 v2（M5-07 整改；所有权：services/commerce_planner_policy_v2.py，新文件）。

授权：docs/implementation/runtime/M5-07_repair_v2_authorization.json
（SHA=60eacac378d13de7a299a08519bd8817469cb20fb62586f8df28aca4875e1afb；root 版本化整改授权）。

职责（不修改任何 0..06 已批源/旧 prompt/旧 planner）：
1. prompt v2（复制旧 prompt 安全边界）+ 两项公开产品策略：
   a) logistics M16 差评率缺省比较组（late/on_time 成对统计参照，产品策略写进 prompt，
      由真实模型自行输出；无 NL 关键词 Python 构造 Plan、无事后静默补参）；
   b) metrics_monthly per-intent 允许表（内嵌 prompt；与本模块运行时从实际注册映射
      monthly_analysis.METRIC_BY_INTENT × commerce_contracts.ALIAS_TO_METRIC_ID 计算的表
      逐一比对，不一致 fail-closed 拒绝构建——不硬编码 eval case/问句）。
2. build_v2_planner(...)：经既有公开接缝 CommercePlanner(prompt_path=v2) 建立真实规划器；
   provider/model/HTTP 预算/读超时全部沿用旧默认（CommerceModel 不变）。
3. policy_metadata()：当次策略自检结果（prompt SHA/内嵌表/实际表/核心统计集核验），
   供报告与冻结索引引用。

边界：本模块不含任何 eval case id/问句/oracle；默认策略只声明，不代用户过滤参数。
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import monthly_analysis as ma  # noqa: E402
from commerce_contracts import CommerceRefused  # noqa: E402

POLICY_ID = "commerce_planner_policy_v2"
PROMPT_V2_PATH = REPO / "prompt/commerce/planner_system_v2.md"
PROMPT_V2_REL = "prompt/commerce/planner_system_v2.md"
TABLE_BEGIN = "<!-- METRIC_REGISTRY_TABLE_V2 BEGIN -->"
TABLE_END = "<!-- METRIC_REGISTRY_TABLE_V2 END -->"
_LINE_RE = re.compile(r"^- intent=([a-z_]+): (?:允许= ?(.+)|必须省略 metrics_monthly)$")
# logistics ready 缺省完整核心统计集（canonical 名以 00 契约 METRICS_LOGISTICS 为准）
LOGISTICS_CORE_METRICS = ("bad_review_rate_m16_d04", "rated_orders", "unrated_orders",
                           "late_orders_full", "on_time_orders_full")
SHA = hashlib.sha256


def _sha_file(p: Path) -> str:
    return SHA(p.read_bytes()).hexdigest()


def per_intent_monthly_aliases() -> dict[str, list[str]]:
    """从实际注册映射现算 per-intent 可请求别名表（alias → ID ∈ METRIC_BY_INTENT[intent]）。"""
    out: dict[str, list[str]] = {}
    for intent, ids in ma.METRIC_BY_INTENT.items():
        id_set = set(ids)
        out[intent] = sorted(a for a, mid in cc.ALIAS_TO_METRIC_ID.items() if mid in id_set)
    return out


def parse_prompt_metric_table(text: str) -> dict[str, list[str]]:
    """解析 prompt 内嵌 per-intent 表（TABLE_BEGIN..END 之间）。

    行格式：`- intent=<name>: 允许= a, b` 或 `- intent=<name>: 必须省略 metrics_monthly`。
    解析失败/缺标记 → CommerceRefused（fail-closed）。省略行 → []。"""
    try:
        block = text.split(TABLE_BEGIN, 1)[1].split(TABLE_END, 1)[0]
    except IndexError:
        raise CommerceRefused("PROMPT_TABLE_MISSING",
                               "prompt v2 内嵌 per-intent 表标记缺失") from None
    table: dict[str, list[str]] = {}
    seen: set[str] = set()
    for raw in block.strip().splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _LINE_RE.match(line)
        if not m:
            raise CommerceRefused("PROMPT_TABLE_MALFORMED",
                                   f"无法解析内嵌表行: {line[:80]}")
        intent, aliases = m.group(1), m.group(2)
        if intent in seen:
            raise CommerceRefused("PROMPT_TABLE_DUP", f"intent 重复行: {intent}")
        seen.add(intent)
        table[intent] = []
        if aliases is not None:
            if not aliases.strip():
                raise CommerceRefused("PROMPT_TABLE_MALFORMED",
                                       f"允许行缺别名: {intent}")
            table[intent] = sorted(x.strip() for x in aliases.split(",") if x.strip())
    if not table:
        raise CommerceRefused("PROMPT_TABLE_EMPTY", "内嵌 per-intent 表为空")
    return table


def verify_prompt_registry_consistency() -> dict:
    """内嵌表 vs 实际注册映射逐一比对（集合相等；intent 集相等）；不一致 fail-closed。"""
    text = PROMPT_V2_PATH.read_text(encoding="utf-8")
    embedded = parse_prompt_metric_table(text)
    actual = per_intent_monthly_aliases()
    problems = []
    if set(embedded) != set(actual):
        problems.append(f"intent 集不一致: prompt={sorted(embedded)} registry={sorted(actual)}")
    for intent in sorted(set(embedded) & set(actual)):
        if set(embedded[intent]) != set(actual[intent]):
            problems.append(f"{intent}: prompt={sorted(embedded[intent])} "
                             f"registry={sorted(actual[intent])}")
    if problems:
        raise CommerceRefused("PROMPT_REGISTRY_MISMATCH",
                               "内嵌 per-intent 表与实际注册映射不一致（fail-closed）："
                               + "；".join(problems)[:400])
    return {"ok": True, "prompt_rel": PROMPT_V2_REL,
             "prompt_sha256": _sha_file(PROMPT_V2_PATH),
             "embedded_table": {k: list(v) for k, v in sorted(embedded.items())},
             "actual_table": {k: list(v) for k, v in sorted(actual.items())}}


def verify_logistics_core_metrics() -> dict:
    """核心统计集 canonical 名必须全部在实际 00 契约白名单内（防错名声明）。"""
    wl = set(cc.METRICS_LOGISTICS)
    unknown = sorted(set(LOGISTICS_CORE_METRICS) - wl)
    if unknown:
        raise CommerceRefused("POLICY_CORE_METRICS_INVALID",
                               f"核心统计集含白名单外名字: {unknown}")
    return {"ok": True, "core_metrics": list(LOGISTICS_CORE_METRICS),
             "whitelist": sorted(wl)}


def policy_metadata() -> dict:
    """当次策略自检（两项核验都通过才返回；任何失败抛 CommerceRefused）。"""
    reg = verify_prompt_registry_consistency()
    core = verify_logistics_core_metrics()
    return {"policy_id": POLICY_ID, "prompt_registry_check": reg,
             "logistics_core_check": core,
             "default_compare_groups": {"group_a": {"logistics": "late"},
                                          "group_b": {"logistics": "on_time"}}}


def build_v2_planner(*, model=None, knowledge=None):
    """经既有公开接缝建立 v2 真实规划器（旧 planner.py/旧 prompt 零改动）。

    先跑策略自检（fail-closed），再 CommercePlanner(prompt_path=v2)。planner 实例附带
    .policy_v2 元数据（自检结果；含 prompt SHA），供 runner/报告留痕。"""
    meta = policy_metadata()
    from agent.commerce.planner import CommercePlanner
    planner = CommercePlanner(model=model, knowledge=knowledge, prompt_path=PROMPT_V2_PATH)
    planner.policy_v2 = meta
    return planner


def source_fingerprint() -> dict:
    """本模块自身指纹与策略标识（供冻结索引引用；不静态嵌入他源 SHA）。"""
    return {"policy_id": POLICY_ID, "module": "services/commerce_planner_policy_v2.py",
             "sha256": _sha_file(Path(__file__)),
             "prompt_v2_sha256": _sha_file(PROMPT_V2_PATH)}
