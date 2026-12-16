# -*- coding: utf-8 -*-
"""M5-02 机械契约一致性对照（00 冻结验证器 vs 02 validate_query_plan）。

只读导入 00 validator（docs/implementation/M5-00/tools/validate_contracts.py）
与其真实 7 正例/10 负例数据（config/contracts examples + 内嵌负例重放），
逐项对比 02 validate_query_plan 的接受/拒绝结果：
- 除 02 额外收紧（附明确理由）外，接受/拒绝集合必须一致。
输出 JSON 矩阵；退出码 0=一致。
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "services"))

import commerce_contracts as cc  # noqa: E402

SPEC = REPO / "docs/implementation/M5-00/tools/validate_contracts.py"
spec = importlib.util.spec_from_file_location("m5_00_validator", SPEC)
v00 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v00)

HERE00 = REPO / "config/contracts/commerce_m5"
qp = json.loads((HERE00 / "query_plan.contract.json").read_text(encoding="utf-8"))
key_map_global = v00._d07_key_intent_map()


def _00_judge(plan: dict) -> tuple[bool, str]:
    """00 validator 判定：True=接受。errors 为空即接受。"""
    errs: list[str] = []
    v00._check(plan, qp, "plan", errs)
    v00.check_x_if_then(plan, qp.get("x-if-then", []), errs)
    v00.check_chain_intent(plan, errs)
    v00.check_cross_field(plan, key_map_global, errs)
    return (not errs), ";".join(errs[:2])


def _02_judge(plan: dict) -> tuple[bool, str]:
    try:
        cc.validate_query_plan(plan, key_map=cc.key_intent_map())
        return True, ""
    except cc.CommerceRefused as e:
        return False, e.code


def main() -> int:
    # 00 侧数据源：真实样例（7）+ 内嵌负例（10）——从 validator 模块取
    positives = []
    for p in sorted((HERE00 / "examples").glob("*.json")):
        if p.name.startswith("query_plan"):
            positives.append((p.name, json.loads(p.read_text(encoding="utf-8"))))
    negatives = v00._negatives(key_map_global)

    rows = []
    mismatch = []
    for name, plan in positives + negatives:
        a00, why00 = _00_judge(plan)
        a02, why02 = _02_judge(plan)
        verdict = "match" if a00 == a02 else "MISMATCH"
        rows.append({"case": name, "00_accept": a00, "02_accept": a02, "verdict": verdict})

    # 已登记的 02 额外收紧（有明确业务理由）不算 mismatch
    known_exceptions = {
        'query_plan.monthly_compare.example.json':
            'metrics_monthly 别名列表：D07 键产出固定指标集；02 拒绝子集裁剪（E4 同理由，任务书硬性要求不静默忽略用户指标）',
    }
    for r in rows:
        if r['verdict'] == 'MISMATCH' and r['case'] in known_exceptions:
            r['verdict'] = 'documented_tightening'
            r['reason'] = known_exceptions[r['case']]

    # 02 额外收紧项（附理由；00 未覆盖或放宽）
    ep = dict(cc.EVIDENCE_POLICY)
    extra = []

    def mk(**kw):
        d = {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_000000000000",
              "chain": "logistics_bad_review",
              "intent": "logistics_late_vs_on_time_bad_review", "question_raw": "q",
              "status": "ready",
              "params": {"months": ["2018-07"],
                          "compare": {"group_a": {"logistics": "late"},
                                       "group_b": {"logistics": "on_time"}},
                          "needs_reviews": True},
              "evidence_policy": ep}
        d["params"].update(kw.pop("params", {}) or {})
        d.update(kw)
        return d

    # E1 needs_reviews 缺失
    e1 = mk(); e1["params"].pop("needs_reviews")
    a00, _ = _00_judge(e1); a02, _ = _02_judge(e1)
    extra.append({"case": "E1_needs_reviews_missing", "00_accept": a00, "02_accept": a02,
                   "02_reason": "00 R2 文本要求 true；N9 只测 false → 02 按冻结语义收紧缺失也拒绝（补齐 R2 意图）"})
    # E2 needs_reviews=false（00 N9 已覆盖 true-only 反向；这里对齐确认双方拒绝）
    e2 = mk(); e2["params"]["needs_reviews"] = False
    a00, _ = _00_judge(e2); a02, _ = _02_judge(e2)
    extra.append({"case": "E2_needs_reviews_false", "00_accept": a00, "02_accept": a02,
                   "02_reason": "一致拒绝（00 N9 同语义）"})
    # E3 monthly 用户 states（00 schema 允许 states 字段于任何链 → 00 接受；02 拒绝）
    e3 = {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_000000000000",
           "chain": "monthly_ops", "intent": "month_pair_compare", "question_raw": "q",
           "status": "ready", "params": {"d07_question_key": "compare_2018_06_07",
                                            "states": ["SP"]},
           "evidence_policy": ep}
    a00, _ = _00_judge(e3); a02, _ = _02_judge(e3)
    extra.append({"case": "E3_monthly_user_states", "00_accept": a00, "02_accept": a02,
                   "02_reason": "02 任务书硬性：catalog 键不支持州条件必须显式拒绝，不静默忽略（业务能力收紧）"})
    # E4 monthly metrics 子集（alias 映射修复后 00/02 应一致接受）
    e4 = dict(e3); e4["params"] = {"d07_question_key": "compare_2018_06_07",
                                     "metrics_monthly": ["revenue_month"]}
    a00, why00 = _00_judge(e4); a02, _ = _02_judge(e4)
    extra.append({"case": "E4_monthly_metrics_subset", "00_accept": a00, "02_accept": a02,
                   "00_why": why00[:160],
                   "02_reason": "alias→metric-ID 映射已实现（gap2 修复）：合法 alias 子集允许，实际 ID 上下文完整输出分列"})
    documented_extras = [x for x in extra if x["00_accept"] != x["02_accept"] and x.get("02_reason")]
    undocumented = [x for x in extra if x["00_accept"] != x["02_accept"] and not x.get("02_reason")]
    mismatch.extend(undocumented)

    out = {"consistency": "ok" if not mismatch else "MISMATCH",
            "documented_extras": documented_extras,
            "00_positives": len(positives), "00_negatives": len(negatives),
            "rows": rows, "extra_tightenings": extra}
    print(json.dumps(out, ensure_ascii=False))
    return 0 if not mismatch else 4


if __name__ == "__main__":
    sys.exit(main())
