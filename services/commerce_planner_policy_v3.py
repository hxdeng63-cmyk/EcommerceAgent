# -*- coding: utf-8 -*-
"""commerce 通用规划策略 v3（M5-07 round3 修复；所有权：services/commerce_planner_policy_v3.py，新文件）。

授权：docs/implementation/runtime/M5-07_repair_round3_authorization.json
（SHA=88eda45d55cd21e4f574ea31a9e5deff25eba4c0441169bd7e4b08c68b53d96e）。

与 v2（commerce_planner_policy_v2.py，字节零改动并存）的关系：
- 同一 failclosed 机制：prompt v3 内嵌 per-intent 表与运行时实际注册映射
  （monthly_analysis.METRIC_BY_INTENT × commerce_contracts.ALIAS_TO_METRIC_ID）逐一比对，
  不一致拒绝构建（PROMPT_REGISTRY_MISMATCH）；
- prompt v3 新增（review-2 BF-04/BF-05 修复，由真实模型自行输出，无 NL 路由/无 case 硬编码）：
  非执行哨兵信封（unsupported/clarify 的合法 intent 哨兵 + 非 null chain）、链字段条件互斥
  （monthly 禁 compare/needs_reviews/metrics_logistics；logistics 禁 metrics_monthly/d07 key；
  key/months 互斥）；
- build_v3_planner(...)：经既有公开接缝 CommercePlanner(prompt_path=v3) 建立真实规划器；
  provider/model/HTTP 预算/读超时全部旧默认（CommerceModel 不变）；不改 base planner/schema/gate。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "services"), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import monthly_analysis as ma  # noqa: E402
from commerce_contracts import CommerceRefused  # noqa: E402

POLICY_ID = "commerce_planner_policy_v3"
PROMPT_V3_PATH = REPO / "prompt/commerce/planner_system_v3.md"
PROMPT_V3_REL = "prompt/commerce/planner_system_v3.md"
TABLE_BEGIN = "<!-- METRIC_REGISTRY_TABLE_V2 BEGIN -->"
TABLE_END = "<!-- METRIC_REGISTRY_TABLE_V2 END -->"
_LINE_RE = __import__("re").compile(
    r"^- intent=([a-z_]+): (?:允许= ?(.+)|必须省略 metrics_monthly)$")
LOGISTICS_CORE_METRICS = ("bad_review_rate_m16_d04", "rated_orders", "unrated_orders",
                           "late_orders_full", "on_time_orders_full")
SENTINEL_INTENTS = ("unsupported", "clarify")
SHA = hashlib.sha256


def _sha_file(p: Path) -> str:
    return SHA(p.read_bytes()).hexdigest()


def per_intent_monthly_aliases() -> dict[str, list[str]]:
    """从实际注册映射现算 per-intent 可请求别名表。"""
    out: dict[str, list[str]] = {}
    for intent, ids in ma.METRIC_BY_INTENT.items():
        id_set = set(ids)
        out[intent] = sorted(a for a, mid in cc.ALIAS_TO_METRIC_ID.items() if mid in id_set)
    return out


def parse_prompt_metric_table(text: str) -> dict[str, list[str]]:
    """解析 prompt 内嵌 per-intent 表（与 v2 同格式同标记）。"""
    try:
        block = text.split(TABLE_BEGIN, 1)[1].split(TABLE_END, 1)[0]
    except IndexError:
        raise CommerceRefused("PROMPT_TABLE_MISSING",
                               "prompt v3 内嵌 per-intent 表标记缺失") from None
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
                raise CommerceRefused("PROMPT_TABLE_MALFORMED", f"允许行缺别名: {intent}")
            table[intent] = sorted(x.strip() for x in aliases.split(",") if x.strip())
    if not table:
        raise CommerceRefused("PROMPT_TABLE_EMPTY", "内嵌 per-intent 表为空")
    return table


def verify_prompt_registry_consistency() -> dict:
    """内嵌表 vs 实际注册映射逐一比对（集合相等）；不一致 fail-closed。"""
    text = PROMPT_V3_PATH.read_text(encoding="utf-8")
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
    return {"ok": True, "prompt_rel": PROMPT_V3_REL,
             "prompt_sha256": _sha_file(PROMPT_V3_PATH),
             "embedded_table": {k: list(v) for k, v in sorted(embedded.items())},
             "actual_table": {k: list(v) for k, v in sorted(actual.items())}}


def verify_logistics_core_metrics() -> dict:
    wl = set(cc.METRICS_LOGISTICS)
    unknown = sorted(set(LOGISTICS_CORE_METRICS) - wl)
    if unknown:
        raise CommerceRefused("POLICY_CORE_METRICS_INVALID",
                               f"核心统计集含白名单外名字: {unknown}")
    return {"ok": True, "core_metrics": list(LOGISTICS_CORE_METRICS), "whitelist": sorted(wl)}


def verify_sentinel_shape_rules(text: str) -> dict:
    """prompt v3 哨兵/链互斥规则文本存在性核验（fail-closed；防误集成丢失关键规则）。

    这是文本面核验（真实形状语义由 21/21 离线机械检查与 gate 保证）；检查四条关键规则
    的稳定标记片段在 prompt 中在场。"""
    required_markers = (
        'intent` 必须填哨兵 `"unsupported"`',           # BF-04 哨兵规则
        '禁止编造上下文之外的任何 intent 名',           # BF-04 禁自拟 intent
        '仅允许出现在 logistics_bad_review 链',          # BF-05 compare/needs_reviews 反约束
        "禁止 null、禁止省略、禁止任何其它字符串",       # chain 非 null Literal
        "`d07_question_key` 与 `months` **互斥二选一**",  # key/months 互斥
    )
    missing = [m for m in required_markers if m not in text]
    if missing:
        raise CommerceRefused("PROMPT_SENTINEL_RULES_MISSING",
                               "prompt v3 关键规则片段缺失（fail-closed）: " + "；".join(missing)[:300])
    return {"ok": True, "markers_checked": len(required_markers),
             "sentinel_intents": list(SENTINEL_INTENTS)}


def policy_metadata() -> dict:
    reg = verify_prompt_registry_consistency()
    core = verify_logistics_core_metrics()
    text = PROMPT_V3_PATH.read_text(encoding="utf-8")
    sent = verify_sentinel_shape_rules(text)
    return {"policy_id": POLICY_ID, "prompt_registry_check": reg,
             "logistics_core_check": core, "sentinel_shape_check": sent,
             "default_compare_groups": {"group_a": {"logistics": "late"},
                                          "group_b": {"logistics": "on_time"}}}


def build_v3_planner(*, model=None, knowledge=None):
    """经既有公开接缝建立 v3 真实规划器（旧 planner.py/旧 prompt/旧 gate 零改动）。"""
    meta = policy_metadata()
    from agent.commerce.planner import CommercePlanner
    planner = CommercePlanner(model=model, knowledge=knowledge, prompt_path=PROMPT_V3_PATH)
    planner.policy_v3 = meta
    return planner


def source_fingerprint() -> dict:
    return {"policy_id": POLICY_ID, "module": "services/commerce_planner_policy_v3.py",
             "sha256": _sha_file(Path(__file__)),
             "prompt_v3_sha256": _sha_file(PROMPT_V3_PATH)}
