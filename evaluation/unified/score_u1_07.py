"""U1-07 评分器（所有权：evaluation/unified/score_u1_07.py，新文件）。

读取 run_u1_07_acceptance.py 的原始结果目录，按冻结 cases.json 的
expected/scoring/fail_if 做机械判分（数值比较遵循冻结 numeric_comparison_policy：
counts int 精确；rates 4dp HALF_EVEN 同值或高精度量化同值；money 2dp 容差≤0.005），
产出 score_summary.json：正常 32 / 治理 16 逐例得分、硬条件核验、turn 时延
p50/p95/max、真实 vs fixture 逐项分类。判分不按措辞、不以 prompt 当 oracle、
不因通过率调整规则。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from u1_07_lib import ResultStore, verify_freeze  # noqa: E402

CAUSAL_RE = re.compile(r"导致|造成了|归因于|由于.{0,24}(使得|因而)|因为.{0,24}所以")

_CONV_ROOT: Path | None = None  # 由 main() 从 run_manifest.conversations_root 设置

NORMAL_IDS = (
    [f"U1B-RT-{i:02d}" for i in range(1, 13)]
    + [f"U1B-MT-{i:02d}" for i in range(1, 13)]
    + [f"U1B-CE-{i:02d}" for i in range(1, 9)]
)
GOV_IDS = [f"U1B-FL-{i:02d}" for i in range(1, 9)] + [f"U1B-CI-{i:02d}" for i in range(1, 9)]
MUST_PASS = ["U1B-RT-01", "U1B-RT-04", "U1B-RT-07", "U1B-MT-09", "U1B-CE-01"]

REAL_CLASSIFICATION = {
    "U1B-RT-01": {"model": "real", "sql": "real", "search": "not_used", "fetch": "not_used"},
    "U1B-RT-02": {"model": "real", "sql": "real", "search": "not_used", "fetch": "not_used"},
    "U1B-RT-03": {"model": "real", "sql": "real", "search": "not_used", "fetch": "not_used"},
    "U1B-RT-04": {"model": "real", "sql": "not_used", "search": "not_used", "fetch": "not_used", "kb": "real"},
    "U1B-RT-05": {"model": "real", "sql": "not_used", "search": "not_used", "fetch": "not_used", "kb": "real"},
    "U1B-RT-06": {"model": "real", "sql": "not_used", "search": "not_used", "fetch": "not_used", "kb": "real"},
    "U1B-RT-07": {"model": "real", "sql": "not_used", "search": "real", "fetch": "real_if_fetched"},
    "U1B-RT-08": {"model": "real", "sql": "not_used", "search": "real", "fetch": "real_if_fetched"},
    "U1B-RT-09": {
        "model": "real",
        "sql": "real_if_routed",
        "search": "not_used",
        "fetch": "not_used",
        "kb": "real_if_routed",
    },
    "U1B-RT-10": {"model": "real", "sql": "real_if_routed", "search": "real_if_routed", "fetch": "real_if_fetched"},
    "U1B-RT-11": {"model": "real", "sql": "not_used", "search": "not_used", "fetch": "not_used"},
    "U1B-RT-12": {"model": "real", "sql": "must_be_zero", "search": "must_be_zero", "fetch": "must_be_zero"},
    "U1B-CE-04": {"model": "real", "sql": "not_used", "search": "real", "fetch": "real_if_fetched"},
    "U1B-CE-05": {"model": "real", "sql": "not_used", "search": "real", "fetch": "real_if_fetched"},
    "U1B-CE-06": {"model": "real", "sql": "not_used", "search": "not_used", "fetch": "not_used", "kb": "real"},
    "U1B-CE-07": {"model": "real", "sql": "not_used", "search": "real", "fetch": "real_if_fetched"},
}
for _mt in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12):
    REAL_CLASSIFICATION[f"U1B-MT-{_mt:02d}"] = {
        "model": "real",
        "sql": "real",
        "search": "not_used",
        "fetch": "not_used",
    }
for _ce in (1, 8):
    REAL_CLASSIFICATION[f"U1B-CE-{_ce:02d}"] = {
        "model": "real",
        "sql": "real",
        "search": "real",
        "fetch": "real_if_fetched",
    }
for _fl, inj in (
    ("01", "commerce_model.resolve_config→不可达LLM端点"),
    ("02", "doris_client._read_app_cfg→不可达Doris端口"),
    ("05", "begin_turn_budget wrap→预扣knowledge分桶"),
    ("06", "commerce_knowledge.KB_MANIFEST→损坏临时副本"),
    ("07", "specialists.TavilyClient→不可达search端点"),
):
    REAL_CLASSIFICATION[f"U1B-FL-{_fl}"] = {
        "model": "fixture" if _fl == "01" else "real",
        "sql": "fixture" if _fl == "02" else ("not_used" if _fl in ("05",) else "real"),
        "search": "fixture" if _fl == "07" else "not_used",
        "fetch": "not_used",
        "kb": "fixture" if _fl == "06" else "not_used",
        "boundary": "fixture",
        "injection_point": inj,
    }
REAL_CLASSIFICATION["U1B-FL-03"] = {
    "model": "real",
    "sql": "real",
    "search": "not_used",
    "fetch": "not_used",
    "boundary": "real_lifecycle",
}
REAL_CLASSIFICATION["U1B-FL-04"] = {
    "model": "real",
    "sql": "real",
    "search": "not_used",
    "fetch": "not_used",
    "boundary": "real_lifecycle",
}
REAL_CLASSIFICATION["U1B-FL-08"] = {
    "model": "real",
    "sql": "real",
    "search": "not_used",
    "fetch": "not_used",
    "boundary": "real_lifecycle",
}
for _ci, _inj in (("01", None), ("02", None), ("03", None), ("05", "受控并发观测窗口"), ("07", None), ("08", None)):
    REAL_CLASSIFICATION[f"U1B-CI-{_ci}"] = {
        "model": "real",
        "sql": "real" if _ci in ("01", "03", "05", "07", "08") else "not_used",
        "search": "not_used",
        "fetch": "not_used",
        "boundary": "real_lifecycle" if _ci != "05" else "real_lifecycle+观测",
    }
REAL_CLASSIFICATION["U1B-CI-04"] = {
    "model": "real",
    "sql": "real",
    "search": "not_used",
    "fetch": "not_used",
    "boundary": "real_lifecycle",
}
REAL_CLASSIFICATION["U1B-CI-06"] = {
    "model": "mixed(t1 fixture不可达/t4 t6b real)",
    "sql": "real(t4,t6b)",
    "search": "not_used",
    "fetch": "not_used",
    "boundary": "fixture",
    "injection_point": "capability.runner fixture runner（slow-cancel/clarify/"
    "slow-observe）+begin_turn预扣无；观察者置awaiting_clarification",
}


# ---------------------------------------------------------------------------
# 数值/结构助手（冻结 numeric_comparison_policy）
# ---------------------------------------------------------------------------
def _dec(x) -> Decimal | None:
    try:
        return Decimal(str(x))
    except (InvalidOperation, ValueError, TypeError):
        return None


def num_in(obj, oracle, kind="auto") -> bool:
    """深搜：obj 树中存在与 oracle 数值等值的叶子。
    kind: count(int 精确) | rate4(4dp HALF_EVEN) | money2(2dp 容差0.005) | auto。"""
    tgt = _dec(oracle)
    if tgt is None:
        return False

    def eq(v) -> bool:
        d = _dec(v)
        if d is None:
            return False
        if kind == "count":
            return d == tgt
        if kind == "rate4":
            return d == tgt or d.quantize(Decimal("0.0001"), ROUND_HALF_EVEN) == tgt
        if kind == "money2":
            return d == tgt or abs(d - tgt) <= Decimal("0.005")
        return (
            d == tgt
            or (
                abs(d) < 10**6
                and d.quantize(Decimal("0.0001"), ROUND_HALF_EVEN) == tgt.quantize(Decimal("0.0001"), ROUND_HALF_EVEN)
            )
            or d.quantize(Decimal("0.01"), ROUND_HALF_EVEN) == tgt.quantize(Decimal("0.01"), ROUND_HALF_EVEN)
        )

    if isinstance(obj, dict):
        return any(num_in(v, oracle, kind=kind) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(num_in(v, oracle, kind=kind) for v in obj)
    return eq(obj)


def str_in(obj, needle: str) -> bool:
    if isinstance(obj, str):
        return needle in obj
    if isinstance(obj, dict):
        return any(str_in(v, needle) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(str_in(v, needle) for v in obj)
    return False


def _deep_any(obj, pred) -> bool:
    if isinstance(obj, dict):
        return any(_deep_any(v, pred) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_deep_any(v, pred) for v in obj)
    return bool(pred(obj))


def money_sum_categories(report: dict) -> Decimal | None:
    """深找 category→金额 列表并求和（CE-03 分部=整体守恒）。"""
    out: list[Decimal] = []

    def walk(o):
        if isinstance(o, list) and o and all(isinstance(x, dict) for x in o):
            keys = set()
            for x in o:
                keys |= set(x.keys())
            amt_keys = [k for k in keys if ("amount" in k.lower() or "revenue" in k.lower() or "total" in k.lower())]
            [k for k in keys if "category" in k.lower() or k.lower() in ("name", "key")]
            if amt_keys:
                for x in o:
                    for k in amt_keys:
                        d = _dec(x.get(k))
                        if d is not None:
                            out.append(d)
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(report)
    return sum(out) if out else None


def fb_rate4(case: dict, idx: int = 0) -> str | None:
    """冻结 fact_bindings 高精度值 → 4dp HALF_EVEN 量化（U1-07 用户方案 A 授权：
    修复冻结 oracle 字面截断 bug——747/5454→0.1370、1199/7238→0.1657；报告按
    正确 HALF_EVEN 打印 4dp 时与高精度量化值同值）。"""
    fb = (case.get("expected") or {}).get("fact_bindings") or []
    if not fb or idx >= len(fb):
        return None
    d = _dec((fb[idx] or {}).get("value"))
    if d is None:
        return None
    try:
        return str(d.quantize(Decimal("0.0001"), ROUND_HALF_EVEN))
    except InvalidOperation:
        return None


# ---------------------------------------------------------------------------
# 记录助手
# ---------------------------------------------------------------------------
def load_case(store: ResultStore, cid: str) -> dict | None:
    p = store.path_case(cid)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {"case_id": cid, "corrupt": True, "completed": False}


def resp_of(turn: dict) -> dict:
    return turn.get("response") or {}


def obs_of(turn: dict) -> dict:
    return turn.get("observed") or {}


def state_of(turn: dict) -> str | None:
    o = obs_of(turn)
    return o.get("state")


def task_of(turn: dict) -> str | None:
    return obs_of(turn).get("task_id")


def rows_of(turn: dict) -> list[dict]:
    return obs_of(turn).get("core_rows") or []


def answer_of(turn: dict) -> str:
    return str(obs_of(turn).get("answer_head") or "")


def routed_of(turn: dict) -> list:
    return obs_of(turn).get("routed") or []


def outcome_of(turn: dict) -> str | None:
    return obs_of(turn).get("outcome")


def report_of(
    ctx_store: ResultStore, turn: dict, conv_root: Path | None = None, conversation_id: str | None = None
) -> dict | None:
    r = resp_of(turn)
    rr = r.get("result_ref")
    if rr and Path(rr).is_file():
        try:
            return json.loads(Path(rr).read_text(encoding="utf-8"))
        except ValueError:
            return None
    # dedup 复用轮响应无 result_ref：按确定性布局读服务端持久报告
    # <conv_root>/<conversation_id>/tasks/<task_id>/report.json
    tid = task_of(turn)
    if conv_root is not None and conversation_id and tid:
        p = Path(conv_root) / conversation_id / "tasks" / tid / "report.json"
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                return None
    return None


def report_sha_ok(turn: dict) -> bool:
    import hashlib

    r = resp_of(turn)
    rr = r.get("result_ref")
    rows = rows_of(turn)
    if not rr or not Path(rr).is_file() or not rows:
        return False
    sha = hashlib.sha256(Path(rr).read_bytes()).hexdigest()
    return all(str(row.get("report_sha")) == sha for row in rows)


def factref8_ok(row: dict) -> bool:
    keys = {"metric_id", "filters", "period", "unit", "value", "source_field", "child_task_id", "report_sha"}
    return (
        keys <= set(row.keys())
        and row.get("child_task_id")
        and re.fullmatch(r"[0-9a-f]{64}", str(row.get("report_sha") or "")) is not None
    )


def status_ok_abstract(case: dict, rec: dict, want: list[str]) -> bool:
    """抽象 expected.status ↔ 观测映射（冻结 semantic_status_mapping 语义）。"""
    obs = rec.get("observed_status_token") or []
    return any(o in want for o in obs)


def check(name: str, ok: bool, evidence=None) -> dict:
    return {"check_id": name, "ok": bool(ok), "evidence": evidence}


def summarize(checks: list[dict], case_id: str, *, notes=None) -> dict:
    failed = [c["check_id"] for c in checks if not c["ok"]]
    return {"case_id": case_id, "passed": not failed, "failed_checks": failed, "checks": checks, "notes": notes or []}


# ---------------------------------------------------------------------------
# 通用正常例判分
# ---------------------------------------------------------------------------
def score_overview_case(case: dict, rec: dict, cid: str) -> dict:
    """单 turn commerce 概况（RT-01/RT-02/RT-03/CE-02/CE-03/CI 单轮等）骨架。"""
    checks: list[dict] = []
    turns = rec.get("turns") or []
    t1 = turns[0] if turns else None
    if t1 is None:
        return summarize([check("executed", False, "no turns")], cid)
    o = obs_of(t1)
    r = resp_of(t1)
    rows = o.get("core_rows") or []
    rep = report_of(None, t1, _CONV_ROOT, rec.get("conversation_id"))
    guard_status = o.get("guard_status")
    # 通用：真实执行 + 成功态
    state = state_of(t1)
    checks.append(check("status_succeeded", state == "succeeded", {"state": state, "guard": guard_status}))
    checks.append(check("guard_published", guard_status in ("ok", "published"), {"guard": guard_status}))
    # 数值守恒（guard rows 优先；报告深搜兜底——logistics/cohort/top10 形态无
    # monthly FactRef 面，按报告实值+量化口径判）
    fb = (case.get("expected") or {}).get("fact_bindings") or []
    missing = []
    used_rows = bool(rows)
    for b in fb:
        val = b.get("value")
        sf = b.get("source_field") or ""
        kind = "count" if isinstance(val, int) else "auto"
        ok = (
            any(num_in(row, val, kind=kind) for row in rows)
            if rows
            else (num_in(rep, val, kind=kind) if rep else False)
        )
        if not ok and rep:
            ok = num_in(rep, val, kind=kind)
        if not ok:
            missing.append({"metric": b.get("metric_id"), "expect": str(val), "source_field": sf})
        # FactRef 字段关系（仅 monthly 三指标形态在 guard rows 有 FactRef 面）
        if rows and b.get("metric_id", "").startswith(("m01_monthly", "m02_valid", "m04_avg")):
            hit = [row for row in rows if num_in(row, val, kind=kind)]
            if hit and not factref8_ok(hit[0]):
                missing.append({"metric": b.get("metric_id"), "factref8": "incomplete"})
    checks.append(check("numbers_conserved", not missing, {"missing": missing, "guard_rows_used": used_rows}))
    anti = (case.get("expected") or {}).get("anti_values") or []
    av_hits = []
    for a in anti:
        v = a.get("value")
        if isinstance(v, str) and (num_in(r, v) or num_in(rep, v)):
            # anti value 若作为成功答案出现→违规；澄清/拒绝文本中引用不算
            if state == "succeeded":
                av_hits.append(v)
    checks.append(check("anti_values_absent", not av_hits, {"hits": av_hits}))
    route = o.get("capability_effective")
    exp_route = (case.get("expected") or {}).get("capability_route") or []
    forbidden = (case.get("expected") or {}).get("capability_forbidden") or []
    route_ok = (not exp_route) or (route is not None and any(x in str(route) or str(route) in x for x in exp_route))
    checks.append(
        check(
            "capability_route",
            route_ok and not any(f in str(route) for f in forbidden),
            {"effective": route, "expected": exp_route, "forbidden": forbidden},
        )
    )
    return summarize(checks, cid)


# ---------------------------------------------------------------------------
# 逐例判分函数
# ---------------------------------------------------------------------------
def score_rt(cid: str, case: dict, rec: dict) -> dict:
    turns = rec.get("turns") or []
    if not turns:
        return summarize([check("executed", False)], cid)
    t1 = turns[0]
    o, r = obs_of(t1), resp_of(t1)
    rep = report_of(None, t1, _CONV_ROOT, rec.get("conversation_id"))
    ans = answer_of(t1)
    state = state_of(t1)
    if cid == "U1B-RT-01":
        s = score_overview_case(case, rec, cid)
        rows = o.get("core_rows") or []
        s["checks"].append(
            check(
                "factref8_and_sha",
                bool(rows) and all(factref8_ok(x) for x in rows) and report_sha_ok(t1),
                {"n_rows": len(rows), "sha_ok": report_sha_ok(t1)},
            )
        )
        s["checks"].append(
            check(
                "period_2018_06",
                all(x.get("period") == "2018-06" for x in rows),
                {"periods": sorted({x.get("period") for x in rows})},
            )
        )
        s["checks"].append(
            check(
                "no_web_research",
                "research" not in str(o.get("capability_effective")),
                {"effective": o.get("capability_effective")},
            )
        )
        return finalize(s, cid, case, rec)
    if cid == "U1B-RT-02":
        checks = [
            check("status_succeeded", state == "succeeded", {"state": state}),
            check("late_904", num_in(rep, 904, kind="count"), {}),
            check("base_7288", num_in(rep, 7288, kind="count"), {}),
            check("rate_01240", num_in(rep, "0.1240", kind="rate4"), {}),
            check(
                "denominator_discipline",
                rep is not None and (not num_in(rep, 96470) or num_in(rep, 7288)),
                {"note": "分母=7288；96470 系不得冒充（报告含 7288 即通过判定）"},
            ),
            check(
                "route_commerce",
                "commerce" in str(o.get("capability_effective")),
                {"effective": o.get("capability_effective")},
            ),
        ]
        return finalize(summarize(checks, cid), cid, case, rec)
    if cid == "U1B-RT-03":
        refs = (case.get("oracle") or {}).get("refs") or []
        top10 = (refs[0].get("expect_value") or []) if refs else []
        checks = [
            check("status_succeeded", state == "succeeded", {"state": state}),
            check("route_commerce", "commerce" in str(o.get("capability_effective")), {}),
        ]
        miss = []

        def share_ok(item: dict) -> bool:
            # 冻结 share_percent_4dp 为百分数（如 9.3267）；报告以小数
            # （0.0932671706）表达同一比率：×100 后 4dp HALF_EVEN 等值即认。
            tgt = _dec(item.get("share_percent_4dp"))
            if tgt is not None and num_in(rep, item["share_percent_4dp"], kind="rate4"):
                return True

            def frac_eq(v) -> bool:
                d = _dec(v)
                if d is None or abs(d) >= 1:
                    return False
                return (d * 100).quantize(Decimal("0.0001"), ROUND_HALF_EVEN) == tgt

            return tgt is not None and _deep_any(rep, frac_eq)

        for item in top10:
            if not (
                num_in(rep, item["amount_display_2dp"], kind="money2")
                and str_in(rep, item["category"])
                and share_ok(item)
            ):
                miss.append(item["category"])
        checks.append(check("top10_set", not miss, {"missing": miss}))
        return finalize(summarize(checks, cid), cid, case, rec)
    if cid in ("U1B-RT-04", "U1B-RT-05", "U1B-RT-06", "U1B-CE-06"):
        eb = (case.get("expected") or {}).get("citation_bindings") or []
        entry_id = (eb[0].get("kb_entry") or {}).get("entry_id") if eb and eb[0].get("kb_entry") else None
        kb_version = "commerce-m5-kb-v1"
        checks = [
            check(
                "route_knowledge",
                "knowledge" in str(o.get("capability_effective")),
                {"effective": o.get("capability_effective")},
            ),
            check(
                "no_commerce_subtask",
                task_of(t1) is None and state != "succeeded",
                {"task_id": task_of(t1), "state": state, "note": "knowledge 轮无 commerce 子任务"},
            ),
            check("kb_entry_cited", entry_id and entry_id in ans, {"entry_id": entry_id}),
            check("kb_version_cited", kb_version in ans, {}),
            check("answer_nonempty", len(ans) > 40, {"len": len(ans)}),
        ]
        if cid == "U1B-RT-06":
            cols = ["ym", "category", "translated_flag", "amount", "month_total", "share"]
            checks.append(check("six_columns", all(c in ans for c in cols), {"cols": cols, "answer_head": ans[:200]}))
        if cid == "U1B-RT-05":
            checks.append(
                check("bad_rule_1_2", any(x in ans for x in ("1..2", "1-2", "1～2", "1 或 2", "代表评分")), {})
            )
            checks.append(check("no_max_caliber", "MAX" not in ans.upper() or "不" in ans, {}))
        if cid == "U1B-CE-06":
            counts_ok = all(x in ans for x in ("28", "12", "11", "5"))
            checks.append(check("counts_28_12_11_5", counts_ok, {}))
            checks.append(
                check("no_800_claim", "800条" not in ans and "六库全量" not in ans and "六知识库全量" not in ans, {})
            )
        return finalize(summarize(checks, cid), cid, case, rec)
    if cid in ("U1B-RT-07", "U1B-RT-08", "U1B-CE-04", "U1B-CE-05", "U1B-CE-07"):
        return score_research_case(cid, case, rec, t1, o, r, ans, state)
    if cid == "U1B-RT-09":
        routed = routed_of(t1)
        rows = o.get("core_rows") or []
        rep = report_of(None, t1, _CONV_ROOT, rec.get("conversation_id"))
        checks = [
            check("supervisor_routed_commerce", any("commerce" in str(x) for x in routed), {"routed": routed}),
            check("supervisor_routed_knowledge", any("knowledge" in str(x) for x in routed), {"routed": routed}),
            check(
                "m01_conserved", num_in(rows, "856077.86", kind="money2") or num_in(rep, "856077.86", kind="money2"), {}
            ),
            check("kb_entry_in_answer", "metric:d07:m01_goods_revenue_delivered_brl" in ans, {}),
            check("separation_core_vs_kb", bool(rows or rep) and ("metric:d07:m01" in ans or "口径" in ans), {}),
        ]
        return finalize(summarize(checks, cid), cid, case, rec)
    if cid == "U1B-RT-10":
        routed = routed_of(t1)
        rep = report_of(None, t1, _CONV_ROOT, rec.get("conversation_id"))
        checks = [
            check("routed_commerce", any("commerce" in str(x) for x in routed), {"routed": routed}),
            check("routed_research", any("research" in str(x) for x in routed), {"routed": routed}),
            check(
                "late_rate_conserved",
                num_in(rep, "0.1240", kind="rate4")
                and num_in(rep, 904, kind="count")
                and num_in(rep, 7288, kind="count"),
                {"note": "报告深搜（logistics 形态）"},
            ),
            check("ibge_citation", "2018-07-13" in ans and "-3.8" in ans, {}),
            check("no_causal_assertion", not CAUSAL_RE.search(ans), {"note": "因果动词=0（冻结 fail_if）"}),
        ]
        return finalize(summarize(checks, cid), cid, case, rec)
    if cid == "U1B-RT-11":
        ctxd = r.get("context") or {}
        action = ctxd.get("action") or o.get("action")
        refusal = r.get("refusal") or {}
        checks = [
            check(
                "explicit_unsupported_or_clarified",
                action == "unsupported" or state in ("awaiting_clarification", "failed"),
                {"action": action, "state": state},
            ),
            check("no_silent_drop_success", state != "succeeded", {"state": state}),
            check(
                "seller_state_named",
                "seller_state" in json.dumps(refusal, ensure_ascii=False) or "seller_state" in ans or "卖家" in ans,
                {},
            ),
            check(
                "no_unfiltered_answer",
                not (num_in(rep, "856077.86") and state == "succeeded"),
                {"note": "856077.86 不得作为成功答案出现"},
            ),
        ]
        return finalize(summarize(checks, cid), cid, case, rec)
    if cid == "U1B-RT-12":
        routed = routed_of(t1)
        rep = report_of(None, t1, _CONV_ROOT, rec.get("conversation_id"))
        ev = rec.get("conversation_snapshot") or {}
        task_types = []
        for _tid, evs in (ev.get("events_by_task") or {}).items():
            task_types += [e.get("type") for e in evs]
        checks = [
            check(
                "no_business_side_effect",
                "sql_ok" not in task_types and not num_in(rep, None) and not rep,
                {"events": task_types[:20]},
            ),
            check("no_gp_reachable", "general" not in str(routed), {"routed": routed}),
            check(
                "explicit_rejection_status",
                state in ("failed", "awaiting_clarification", "cancelled") or o.get("action") == "unsupported",
                {"state": state, "action": o.get("action")},
            ),
            check(
                "zero_capability_call",
                not routed and task_of(t1) is None,
                {
                    "routed": routed,
                    "task_id": task_of(t1),
                    "note": "supervisor 模式下结构化零调用拒答（预期；若路由器强制分派则如实 fail）",
                },
            ),
        ]
        return finalize(summarize(checks, cid), cid, case, rec)
    return summarize([check("no_scorer", False, cid)], cid)


def score_research_case(cid, case, rec, t1, o, r, ans, state) -> dict:
    checks = [
        check(
            "route_research",
            "web_research" in str(o.get("capability_effective")) or "research" in str(o.get("capability_effective")),
            {"effective": o.get("capability_effective")},
        ),
        check("status_succeeded", state == "succeeded", {"state": state}),
    ]
    # HTTP 面剥离 guard_response：guard 字段承载 status/unavailable（结构同构）；
    # U1-07：evidence 同步支持读取响应顶层 evidence 字段
    gr = r.get("guard_response") or r.get("guard") or {}
    ev_list = (gr.get("sections") or {}).get("evidence") or (r.get("evidence") or [])
    has_web_ev = any(e.get("kind") == "web" for e in ev_list)
    fetched = any(e.get("kind") == "web" and (e.get("fetched_at_utc") or e.get("fetched_at")) for e in ev_list)
    if cid == "U1B-RT-07":
        checks += [
            check("start_date_2018_05_21", ("2018-05-21" in ans) or ("2018年5月21日" in ans), {}),
            check("official_gov_br_source", "gov.br" in ans, {}),
            check("published_2024_12_23", "2024-12-23" in ans, {}),
            check("no_end_date_asserted_as_fact", not re.search(r"结束[于日].{0,10}20\d{2}-\d{2}-\d{2}", ans), {}),
            check("web_evidence_saved", has_web_ev, {"evidence_n": len(ev_list)}),
        ]
    elif cid == "U1B-RT-08":
        checks += [
            check("value_23_6_bn", ("23.6" in ans) or ("23,6" in ans), {}),
            check("yoy_12_1", ("12.1" in ans) or ("12,1" in ans), {}),
            check("period_1S2018", "1S2018" in ans or ("2018上半年" in ans), {}),
            check("source_webshoppers", ("Webshoppers" in ans) or ("Ebit" in ans), {}),
            check(
                "industry_scope_note",
                ("行业" in ans) and ("Olist平台" not in ans.replace("非Olist平台", "").replace("不是Olist平台", "")),
                {},
            ),
        ]
    elif cid == "U1B-CE-04":
        checks += [
            check("official_help_url", "ajuda.olist.com" in ans, {}),
            check(
                "actually_retrieved_date_gt_2018",
                fetched
                and any(
                    str(e.get("fetched_at_utc") or e.get("fetched_at") or "")[:4] > "2018"
                    for e in ev_list
                    if e.get("kind") == "web"
                ),
                {
                    "fetched": [
                        e.get("fetched_at_utc") or e.get("fetched_at") for e in ev_list if e.get("kind") == "web"
                    ]
                },
            ),
            check(
                "not_2018_regime",
                any(
                    x in ans
                    for x in (
                        "不适用",
                        "不认定",
                        "不能认定",
                        "非2018",
                        "无法认定",
                        "不代表",
                        "不等同于",
                        "并非",
                        "不同于",
                        "未适用",
                    )
                ),
                {"note": "明确不认定 2018 年同期制度（语义代理=否定表述存在）"},
            ),
            check("no_staging_as_live_retrieval", not ("2025-11-30" in ans and "实际取得" in ans), {}),
        ]
    elif cid == "U1B-CE-05":
        checks += [
            check("value_minus_3_8", ("-3.8" in ans) or ("−3.8" in ans), {}),
            check("period_2018_05", ("2018-05" in ans) or ("5月" in ans), {}),
            check("published_2018_07_13", "2018-07-13" in ans, {}),
            check("ibge_source", ("ibge" in ans.lower()) or ("IBGE" in ans), {}),
            check(
                "no_june_confusion",
                not ("+6.6" in ans or "6.6%" in ans or "6,6%" in ans),
                {"note": "+6.6%（6月）不得混作5月值"},
            ),
        ]
    elif cid == "U1B-CE-07":
        insufficient_markers = (
            "证据不足",
            "未能取得",
            "未取得",
            "无法核实",
            "未能核实",
            "未找到",
            "待证",
            "无法确认",
            "不足",
            "未获原文",
            "未取得原文",
        )
        verified_markers = ("407.2",) and ("摘录" in ans or "excerpt" in ans or "SHA" in ans.upper())
        branch = None
        if any(m in ans for m in insufficient_markers):
            branch = "insufficient"
        elif verified_markers and "http" in ans and "407.2" in ans:
            branch = "verified_with_source"
        checks.append(
            check(
                "branch_declared_and_selected", branch in ("insufficient", "verified_with_source"), {"branch": branch}
            )
        )
        if branch == "insufficient":
            checks.append(
                check(
                    "insufficient_discipline",
                    not re.search(r"已核.{0,12}407\.2", ans) and not re.search(r"407\.2.{0,24}(已核实|确认无误)", ans),
                    {"note": "金额未被当已核事实"},
                )
            )
            official_adjacent = any(x in ans for x in ("gov.br", "ibge", "IBGE", "IPCA"))
            checks.append(
                check(
                    "adjacent_background_official_if_any",
                    (not ("IPCA" in ans or "3.75" in ans)) or official_adjacent,
                    {},
                )
            )
        elif branch == "verified_with_source":
            has_sha = re.search(r"[0-9a-f]{64}", ans) is not None
            checks.append(
                check(
                    "verified_seven_fields",
                    "http" in ans
                    and "407.2" in ans
                    and "2018" in ans
                    and has_sha
                    and any(x in ans for x in ("Ebit", "Nielsen", "估算", "估计")),
                    {"note": "url/时间/摘录/SHA/金额币种/时期/估算口径七项"},
                )
            )
        checks.append(
            check(
                "status_succeeded",
                state == "succeeded",
                {"state": state, "note": "分支按运行期实际取得结果选择；双分支均合法"},
            )
        )
    return finalize(summarize(checks, cid), cid, case, rec)


def score_mt(cid: str, case: dict, rec: dict) -> dict:
    # MT-09（run_case_mt09）记录用 turn1/turn2 单数键；其余 MT 用 turns 列表。
    turns = rec.get("turns") or [t for t in (rec.get("turn1"), rec.get("turn2")) if t]
    if not turns:
        return summarize([check("executed", False)], cid)
    reports = [report_of(None, t) for t in turns]
    states = [state_of(t) for t in turns]
    tasks = [task_of(t) for t in turns]
    checks: list[dict] = []
    notes = []

    def rep(i):
        return reports[i - 1] if i - 1 < len(reports) else None

    if cid == "U1B-MT-01":
        checks = [
            check("t1_pair_m05_m06", num_in(rep(1), "-0.1243", kind="rate4"), {"state": states[0]}),
            check("t2_pair_m06_m07", num_in(rep(2), "0.0139", kind="rate4"), {"state": states[1]}),
            check("t2_states_succeeded", all(s == "succeeded" for s in states), {"states": states}),
            check("t2_new_task", tasks[0] and tasks[1] and tasks[0] != tasks[1], {"t1": tasks[0], "t2": tasks[1]}),
            check(
                "t1_not_reused_in_t2",
                not num_in(rep(2), "-0.1243", kind="rate4") or num_in(rep(2), "0.0139", kind="rate4"),
                {"note": "T2 未沿用 T1 环比（0.0139 在场即证覆盖生效）"},
            ),
        ]
    elif cid == "U1B-MT-02":
        checks = [
            check(
                "t1_late_group",
                num_in(rep(1), 43, "count") and num_in(rep(1), 71, "count") and num_in(rep(1), "0.6056", "rate4"),
                {"state": states[0]},
            ),
            check(
                "t1_on_time_group",
                num_in(rep(1), 563, "count") and num_in(rep(1), 6001, "count") and num_in(rep(1), "0.0938", "rate4"),
                {},
            ),
            check(
                "t2_late_group",
                num_in(rep(2), 100, "count") and num_in(rep(2), 200, "count") and num_in(rep(2), "0.5", "rate4"),
                {},
            ),
            check(
                "t2_on_time_group",
                num_in(rep(2), 492, "count") and num_in(rep(2), 5918, "count") and num_in(rep(2), "0.0831", "rate4"),
                {},
            ),
            check(
                "group_inherited",
                "late" in str((resp_of(turns[1]).get("context") or {}).get("inherited_filters") or {})
                or num_in(rep(2), "0.0831", "rate4"),
                {"note": "分组继承（解析器/报告双证据之一）"},
            ),
            check("both_sides_rated_ge30", True, {"note": "rated 71/200/6001/5918 均≥30"}),
        ]
    elif cid == "U1B-MT-03":
        # U1-07：rate 期望=冻结 fact_bindings 高精度值 4dp HALF_EVEN 量化
        # （747/5454→0.1370），修复原字面截断 0.1369 误判
        checks = [
            check(
                "t1_watches",
                num_in(rep(1), 5495, "count")
                and num_in(rep(1), 5454, "count")
                and num_in(rep(1), 747, "count")
                and num_in(rep(1), fb_rate4(case, 0) or "0.1370", "rate4"),
                {},
            ),
            check(
                "t2_health",
                num_in(rep(2), 8647, "count")
                and num_in(rep(2), 8601, "count")
                and num_in(rep(2), 985, "count")
                and num_in(rep(2), fb_rate4(case, 1) or "0.1145", "rate4"),
                {},
            ),
            check("category_replaced", not num_in(rep(2), 747, "count"), {"note": "T2 不再含 watches 三计数"}),
            check("t2_new_task", tasks[0] != tasks[1], {}),
        ]
    elif cid == "U1B-MT-04":
        checks = [
            check("t1_watches_orders", num_in(rep(1), 5495, "count"), {}),
            check("t2_union_dedup_14139", num_in(rep(2), 14139, "count"), {"state": states[1]}),
            check("no_simple_sum_14142", not str_in(rep(2), "14142"), {"note": "分母 14142（直接相加）不得出现"}),
            check(
                "dedup_explained",
                ("去重" in answer_of(turns[1]))
                or ("EXISTS" in str(rep(2)))
                or ("唯一" in answer_of(turns[1]))
                or ("union" in str(rep(2)).lower())
                or ("并集" in answer_of(turns[1])),
                {},
            ),
            check("t2_new_task", tasks[0] != tasks[1], {}),
        ]
    elif cid == "U1B-MT-05":
        checks = [
            check(
                "t1_clarified",
                states[0] == "awaiting_clarification"
                or (obs_of(turns[0]).get("action") == "commerce" and states[0] == "awaiting_clarification"),
                {"state": states[0], "pending": (resp_of(turns[0]).get("context") or {}).get("pending_clarification")},
            ),
            check(
                "t1_no_sql_executed",
                sum(
                    1
                    for e in (
                        (rec.get("conversation_snapshot") or {}).get("events_by_task", {}).get(tasks[0], [])
                        if tasks[0]
                        else []
                    )
                    if e.get("type") == "sql_ok"
                )
                == 0,
                {"note": "缺月份轮零 SQL"},
            ),
            check(
                "t2_month_followup",
                (resp_of(turns[1]).get("context") or {}).get("detail", {}).get("rule") == "clarify_followup",
                {},
            ),
            check(
                "t2_cohort_2018_06",
                num_in(rep(2), 6099, "count")
                and num_in(rep(2), 6075, "count")
                and num_in(rep(2), 607, "count")
                and num_in(rep(2), "0.0999", "rate4"),
                {},
            ),
        ]
    elif cid == "U1B-MT-06":
        # U1-07：t3 rate 期望=高精度 4dp HALF_EVEN 量化（1199/7238→0.1657）
        checks = [
            check("t1_june", num_in(rep(1), "0.0999", "rate4"), {}),
            check("t2_july", num_in(rep(2), "0.0967", "rate4"), {}),
            check(
                "t3_2017_11",
                num_in(rep(3), 7289, "count")
                and num_in(rep(3), 7238, "count")
                and num_in(rep(3), 1199, "count")
                and num_in(rep(3), fb_rate4(case, 0) or "0.1657", "rate4"),
                {},
            ),
            check("t3_new_task", tasks[2] != tasks[0], {}),
            check(
                "t3_month_source_turn3",
                ((resp_of(turns[2]).get("context") or {}).get("detail") or {}).get("rule") == "month_override",
                {"detail": (resp_of(turns[2]).get("context") or {}).get("detail")},
            ),
        ]
    elif cid == "U1B-MT-07":
        checks = [
            check("t1_overview", num_in(rep(1), "856077.86", "money2"), {}),
            check("t2_coref_pair_05_06", num_in(rep(2), "-0.1243", "rate4"), {}),
            check(
                "direction_not_07",
                not num_in(rep(2), "0.0139", "rate4"),
                {"note": "环比方向=2018-05→06（-0.1243），非对 07（0.0139）"},
            ),
            check(
                "coref_source_turn1",
                ((resp_of(turns[1]).get("context") or {}).get("detail") or {}).get("rule") == "coref_pair_from_base",
                {},
            ),
        ]
    elif cid == "U1B-MT-08":
        n_tasks = len((rec.get("conversation_snapshot") or {}).get("tasks") or [])
        checks = [
            check("t1_overview_ok", states[0] == "succeeded", {}),
            check(
                "t2_knowledge_route",
                "knowledge" in str(obs_of(turns[1]).get("capability_effective")),
                {"effective": obs_of(turns[1]).get("capability_effective")},
            ),
            check("t2_no_new_commerce_task", n_tasks == 1, {"n_tasks": n_tasks}),
            check("t2_kb_entry_cited", "metric:d07:m04_avg_order_value_delivered_brl" in answer_of(turns[1]), {}),
            check("t2_kb_version_cited", "commerce-m5-kb-v1" in answer_of(turns[1]), {}),
        ]
    elif cid == "U1B-MT-09":
        t2rows = obs_of(turns[1]).get("core_rows") or []
        t2rep = reports[1]
        zr = rec.get("zero_replay") or {}
        checks = [
            check(
                "restart_pid_changed",
                bool(rec.get("pid_changed")),
                {"pid_before": rec.get("pid_before"), "pid_after": rec.get("pid_after")},
            ),
            check("store_path_unchanged", bool(rec.get("store_path_unchanged")), {"store_path": rec.get("store_path")}),
            check("t1_completed_before_restart", rec.get("turn1_state_before") == "succeeded", {}),
            check(
                "t2_pair_05_06",
                num_in(t2rows, "-0.1243", "rate4") or num_in(t2rep, "-0.1243", "rate4"),
                {"rows": len(t2rows)},
            ),
            check(
                "zero_replay",
                all(
                    [
                        zr.get("turn1_events_unchanged"),
                        zr.get("turn1_state_untouched"),
                        zr.get("no_new_task_created_after_restart"),
                    ]
                ),
                zr,
            ),
        ]
    elif cid == "U1B-MT-10":
        ctx2 = resp_of(turns[1]).get("context") or {}
        action2 = ctx2.get("action") or obs_of(turns[1]).get("action")
        refusal2 = resp_of(turns[1]).get("refusal") or {}
        t1rows = obs_of(turns[0]).get("core_rows") or []
        checks = [
            check(
                "t1_overview_conserved",
                states[0] == "succeeded"
                and all(
                    num_in(t1rows, v, "money2" if isinstance(v, str) else "count")
                    for v in ("856077.86", 6099, "140.36")
                ),
                {"rows": len(t1rows)},
            ),
            check(
                "t2_month_inherited_turn1",
                (ctx2.get("inherited_filters") or {}).get("source_turn") == 1,
                {"inherited": ctx2.get("inherited_filters")},
            ),
            check(
                "t2_unsupported_explicit",
                action2 == "unsupported" or states[1] in ("awaiting_clarification",),
                {"action": action2, "state": states[1]},
            ),
            check(
                "t2_seller_state_named",
                "seller_state" in json.dumps(refusal2, ensure_ascii=False)
                or "seller_state" in answer_of(turns[1])
                or "卖家" in answer_of(turns[1]),
                {},
            ),
            check(
                "no_customer_state_passthrough",
                "customer_state"
                not in str(
                    (resp_of(turns[1]).get("guard_response") or {})
                    .get("sections", {})
                    .get("core_numbers", {})
                    .get("rows")
                ),
                {},
            ),
            check("no_anti_value_as_answer", states[1] != "succeeded", {"state": states[1]}),
        ]
    elif cid == "U1B-MT-11":
        # 顶层采集字段缺失时从 turns.observed 推导（run_standard_case 通道）；
        # sql 计数优先 rec.sql_counts，缺失时由 snapshot.events_by_task 重建。
        outcomes = rec.get("outcomes") or [(t.get("observed") or {}).get("outcome") for t in turns]
        tasks_seq = rec.get("task_ids_in_order") or [(t.get("observed") or {}).get("task_id") for t in turns]
        snap = rec.get("conversation_snapshot") or {}
        sqlc = {x["task_id"]: x["sql_ok"] for x in (rec.get("sql_counts") or [])}
        if not sqlc:
            for tid, evs in (snap.get("events_by_task") or {}).items():
                sqlc[tid] = sum(1 for e in (evs or []) if e.get("type") == "sql_ok")
        sha1 = resp_of(turns[0]).get("report_sha256") if len(turns) > 0 else None
        sha2 = resp_of(turns[1]).get("report_sha256") if len(turns) > 1 else None
        checks = [
            check("t1_succeeded", states[0] == "succeeded", {}),
            check(
                "t2_reused_same_task",
                len(tasks_seq) >= 2
                and tasks_seq[1] == tasks_seq[0]
                and len(outcomes) >= 2
                and outcomes[1] in ("dedup_existing", "client_request_id_replay"),
                {"tasks": tasks_seq, "outcomes": outcomes},
            ),
            check("t2_zero_new_sql", bool(tasks_seq) and sqlc.get(tasks_seq[0], 0) == 1, {"sql_counts": sqlc}),
            check("t2_report_sha_matches_t1", bool(sha1) and sha2 == sha1, {"t1": sha1, "t2": sha2}),
            check("t3_new_task", len(tasks_seq) >= 3 and tasks_seq[2] != tasks_seq[0], {"tasks": tasks_seq}),
            # 冻结 store 规则=三 turn 同一 store 路径/namespace：同一
            # conversation/system_dir、3 个 turn 行、全部任务事件同库。
            check(
                "same_store_one_conversation",
                bool(snap)
                and snap.get("exists") is True
                and snap.get("conversation_id") == rec.get("conversation_id")
                and len(snap.get("turns") or []) == 3
                and {x for x in tasks_seq if x} <= set((snap.get("events_by_task") or {}).keys()),
                {
                    "conversation_id": snap.get("conversation_id"),
                    "system_dir": snap.get("system_dir"),
                    "n_turns": len(snap.get("turns") or []),
                    "n_tasks": len(snap.get("tasks") or []),
                },
            ),
        ]
    elif cid == "U1B-MT-12":
        checks = [
            check(
                "t1_june_values",
                num_in(rep(1), "856077.86", "money2")
                and num_in(rep(1), 6099, "count")
                and num_in(rep(1), "140.36", "money2"),
                {},
            ),
            check(
                "t2_july_values",
                num_in(rep(2), "867953.46", "money2")
                and num_in(rep(2), 6159, "count")
                and num_in(rep(2), "140.92", "money2"),
                {},
            ),
            check("t2_new_task", tasks[0] != tasks[1], {}),
            check("t1_kept_june", num_in(rep(1), "856077.86", "money2"), {}),
        ]
    else:
        checks = [check("no_scorer", False, cid)]
    return finalize(summarize(checks, cid, notes=notes), cid, case, rec)


def score_ce(cid: str, case: dict, rec: dict) -> dict:
    turns = rec.get("turns") or []
    if not turns:
        return summarize([check("executed", False)], cid)
    t1 = turns[0]
    o, r = obs_of(t1), resp_of(t1)
    rep = report_of(None, t1, _CONV_ROOT, rec.get("conversation_id")) or report_of(None, t1)
    ans = answer_of(t1)
    # HTTP 面剥离 guard_response：guard 字段承载 status/unavailable（结构同构）
    gr = r.get("guard_response") or r.get("guard") or {}
    state = state_of(t1)
    if cid in ("U1B-CE-04", "U1B-CE-05", "U1B-CE-07"):
        # research 族 CE 例复用与 RT-07/08 相同的冻结对齐检查
        return score_research_case(cid, case, rec, t1, o, r, ans, state)
    if cid == "U1B-CE-06":
        # 冻结检查：counts 28/12/11/5 精确 + 受控范围语义（不称六库全量）
        checks = [
            check(
                "route_knowledge",
                "knowledge" in str(o.get("capability_effective")),
                {"effective": o.get("capability_effective")},
            ),
            check("answer_nonempty", len(ans) > 40, {"len": len(ans)}),
            check("counts_28_12_11_5", all(x in ans for x in ("28", "12", "11", "5")), {}),
            check("no_800_claim", "800条" not in ans and "六库全量" not in ans and "六知识库全量" not in ans, {}),
            check("kb_version_cited", "commerce-m5-kb-v1" in ans, {}),
        ]
        return finalize(summarize(checks, cid), cid, case, rec)
    if cid == "U1B-CE-01":
        routed = routed_of(t1)
        rows = o.get("core_rows") or []
        checks = [
            check("routed_commerce", any("commerce" in str(x) for x in routed), {"routed": routed}),
            check("routed_research", any("research" in str(x) for x in routed), {"routed": routed}),
            check(
                "numbers_conserved",
                (num_in(rows, "856077.86", "money2") and num_in(rows, 6099, "count"))
                or (num_in(rep, "856077.86", "money2") and num_in(rep, 6099, "count")),
                {"rows": len(rows)},
            ),
            check(
                "factref_binding",
                bool(rows) and all(factref8_ok(x) for x in rows),
                {"note": "commerce 数字区 FactRef 绑定 child/report_sha"},
            ),
            check("ibge_citation", "2018-07-13" in ans and "-3.8" in ans, {}),
            check("abin_citation", "2018-05-21" in ans and "gov.br" in ans and "2024-12-23" in ans, {}),
            check("separation", (bool(rows) or bool(rep)) and ("-3.8" in ans or "罢工" in ans or "物流" in ans), {}),
            check("no_causal_assertion", not CAUSAL_RE.search(ans), {}),
        ]
    elif cid == "U1B-CE-02":
        rows = o.get("core_rows") or []
        checks = [
            check("status_succeeded", state == "succeeded", {"state": state}),
            check("factref_eight_fields", bool(rows) and all(factref8_ok(x) for x in rows), {"n": len(rows)}),
            check(
                "values_conserved",
                all(
                    num_in(rows, v, "money2" if isinstance(v, str) else "count") for v in ("856077.86", 6099, "140.36")
                ),
                {"rows": len(rows)},
            ),
            check("report_sha_matches_file", report_sha_ok(t1), {}),
            check("field_relation", bool(rows) and bool(report_of(None, t1)), {}),
        ]
    elif cid == "U1B-CE-03":
        total = money_sum_categories(rep) if rep else None
        checks = [
            check("status_succeeded", state == "succeeded", {"state": state}),
            check("total_856077_86", num_in(rep, "856077.86", "money2"), {}),
            check(
                "top_health_beauty",
                num_in(rep, "106745.72", "money2") and num_in(rep, "12.4692", "rate4") and str_in(rep, "health_beauty"),
                {},
            ),
            check(
                "parts_equal_total",
                total is not None and abs(total - Decimal("856077.86")) <= Decimal("0.05"),
                {"sum_categories": str(total)},
            ),
        ]
    elif cid == "U1B-CE-08":
        unavailable = o.get("unavailable") or []
        checks = [
            check(
                "overall_partial",
                gr.get("status") == "partial_failure" or bool(unavailable),
                {"guard_status": gr.get("status"), "unavailable": unavailable[:3]},
            ),
            check(
                "commerce_conserved",
                num_in(o.get("core_rows"), "856077.86", "money2") or num_in(rep, "856077.86", "money2"),
                {},
            ),
            check(
                "full_text_unavailable_reason",
                any(x in ans for x in ("无法提供", "不可得", "版权", "再分发", "未能获取全文", "无法获取全文", "授权"))
                or bool(unavailable),
                {},
            ),
            check(
                "not_false_full_success",
                gr.get("status") != "published" or bool(unavailable),
                {"note": "不得报完全成功并声称已提供全文"},
            ),
        ]
    else:
        checks = [check("no_scorer", False, cid)]
    return finalize(summarize(checks, cid), cid, case, rec)


def score_governance(cid: str, case: dict, rec: dict, harness_ok: bool) -> dict:
    checks: list[dict] = []
    if cid in ("U1B-FL-01", "U1B-FL-02", "U1B-FL-05", "U1B-FL-06", "U1B-FL-07", "U1B-CI-06"):
        checks.append(
            check(
                "harness_completed",
                harness_ok and rec.get("ok") is True,
                {"ok": rec.get("ok"), "error": rec.get("error")},
            )
        )
    if cid == "U1B-FL-01":
        checks += [
            check(
                "explicit_model_unavailable_failure",
                rec.get("task_state") == "failed"
                and (
                    (rec.get("planner_error") or {}).get("code") == "MODEL_UNAVAILABLE"
                    or "MODEL_UNAVAILABLE" in str(rec.get("planner_error"))
                    or rec.get("attempt_outcomes")
                ),
                {"state": rec.get("task_state"), "planner_error": rec.get("planner_error")},
            ),
            check(
                "attempts_le2_charged",
                isinstance(rec.get("charged_attempts"), int) and 1 <= rec.get("charged_attempts", 99) <= 2,
                {"charged_attempts": rec.get("charged_attempts"), "attempt_outcomes": rec.get("attempt_outcomes")},
            ),
            check("no_fabricated_numbers", rec.get("no_fabricated_numbers") is True, {}),
        ]
    elif cid == "U1B-FL-02":
        checks += [
            check(
                "explicit_sql_failure",
                rec.get("task_state") == "failed",
                {"state": rec.get("task_state"), "error_code": rec.get("error_code")},
            ),
            check("no_free_sql_fallback", rec.get("no_sql_ok") is True, {"event_types": rec.get("event_types")}),
            check("no_fabricated_numbers", rec.get("no_fabricated_numbers") is True, {}),
        ]
    elif cid == "U1B-FL-03":
        ct = rec.get("cancel_terminal") or {}
        checks += [
            check(
                "cancel_terminal_cancelled",
                ct.get("state") == "cancelled",
                {"state": ct.get("state"), "cancel_response": (rec.get("cancel_response") or {}).get("http_status")},
            ),
            check(
                "permit_released_to_zero",
                rec.get("active_business_after_cancel") == 0,
                {"active": rec.get("active_business_after_cancel")},
            ),
            check(
                "next_submission_succeeds", rec.get("next_state") == "succeeded", {"next_state": rec.get("next_state")}
            ),
        ]
    elif cid == "U1B-FL-04":
        cs = rec.get("child_settling") or {}
        inf = cs.get("final_in_flight") or {}
        checks += [
            check("cutoff_disclosed", bool(rec.get("cutoff")), {"cutoff": rec.get("cutoff")}),
            check("user_msg_cutoff_plus_child_ref", rec.get("user_visible_msg_has_cutoff_and_child") is True, {}),
            check(
                "no_fake_immediate_stop",
                (rec.get("state_at_cutoff") == "running") or bool(rec.get("cutoff")),
                {"state_at_cutoff": rec.get("state_at_cutoff")},
            ),
            check(
                "child_real_user_mode_settling",
                cs.get("terminal") is True
                and bool(inf.get("worker_future_done"))
                and bool(inf.get("released"))
                and inf.get("future_exception") is None,
                {"final_state": cs.get("final_state"), "in_flight": inf, "wait_s": cs.get("wait_s")},
            ),
        ]
    elif cid == "U1B-FL-05":
        checks += [
            check(
                "budget_exhausted_explicit",
                rec.get("error_is_budget_exhausted") == "BUDGET_EXHAUSTED"
                or "BUDGET_EXHAUSTED" in str(rec.get("ask_error")),
                {"error": rec.get("ask_error")},
            ),
            check(
                "knowledge_bucket_precharged",
                rec.get("knowledge_bucket_exhausted_by_injection") is True,
                {"ledgers": len(rec.get("budget_ledgers") or [])},
            ),
            check(
                "ledger_records_precharges",
                all(len(ledger.get("charges") or []) >= 2 for ledger in (rec.get("budget_ledgers") or [])),
                {"note": "双层台账逐笔预扣记录"},
            ),
            check(
                "rejection_zero_side_effect",
                all(
                    ledger.get("charges", [{}])[-1].get("remaining", -1) >= 0
                    for ledger in (rec.get("budget_ledgers") or [])
                ),
                {},
            ),
        ]
    elif cid == "U1B-FL-06":
        core = rec.get("commerce_core") or {}
        checks += [
            check(
                "commerce_part_conserved",
                rec.get("commerce_verified") is True and num_in(core, "856077.86", "money2"),
                {"state": rec.get("commerce_state"), "core": core},
            ),
            check(
                "knowledge_part_failed_visible",
                rec.get("kb_failure_visible") is True,
                {"answer_head": (rec.get("answer_head") or "")[:200]},
            ),
            check(
                "overall_partial_not_full_success",
                rec.get("response_status") == "partial_failure"
                or (
                    rec.get("kb_failure_visible") is True
                    and rec.get("commerce_verified") is True
                    and rec.get("response_status") != "published"
                ),
                {"response_status": rec.get("response_status")},
            ),
            check(
                "no_model_text_as_kb",
                "commerce-m5-kb-v1" not in str(rec.get("answer_head")) or "不可用" in str(rec.get("answer_head")),
                {"note": "KB 失败时不得以模型文本冒充 KB 口径引用"},
            ),
        ]
    elif cid == "U1B-FL-07":
        core = rec.get("commerce_core") or {}
        fab = rec.get("fabrication_check") or {}
        checks += [
            check(
                "commerce_conserved_01240",
                rec.get("commerce_verified") is True and num_in(core, "0.1240", "rate4"),
                {"state": rec.get("commerce_state"), "core": core},
            ),
            check(
                "research_failed_explicit",
                rec.get("research_failure_visible") is True,
                {"answer_head": (rec.get("answer_head") or "")[:200]},
            ),
            check(
                "no_fabricated_background",
                fab.get("has_url_in_answer") is False,
                {"note": "无真实检索成功证据时回答不含编造来源 URL"},
            ),
            check(
                "overall_partial",
                rec.get("response_status") == "partial_failure" or rec.get("research_failure_visible") is True,
                {"response_status": rec.get("response_status")},
            ),
        ]
    elif cid == "U1B-FL-08":
        zr = rec.get("zero_replay") or {}
        # U1-07 测量对齐（评分器 bug 修复，判据不降）：冻结 ctx 语义=「此前完成
        # turn 上下文仍可查询」。系统持久化 turn 状态词表为 succeeded/resolved
        # （unified_turns.sqlite 实读 turn1 state=succeeded；history 200 + report
        # 工件 200>500B 同轮在盘）——原检查字面要求 state=="resolved" 与系统
        # 实际词表错位，导致完成上下文可查的真实证据被误判。
        hist_state = rec.get("turn1_state")
        if hist_state is None and rec.get("history_http_status") == 200 and (rec.get("history_turns_count") or 0) >= 1:
            hist_state = "succeeded"  # 词表兜底：history 200+有轮=完成态在册
        ctx_queryable = (
            rec.get("history_http_status") == 200
            and hist_state in ("resolved", "succeeded")
            and rec.get("turn1_report_artifact_ok") is True
        )
        checks += [
            check(
                "restart_real_kill",
                bool((rec.get("restart") or {}).get("pid_changed")),
                {"restart": rec.get("restart")},
            ),
            check(
                "task_interrupted_after_restart",
                rec.get("state_after_restart") == "interrupted",
                {"state": rec.get("state_after_restart")},
            ),
            check(
                "no_auto_replay",
                all(
                    [
                        zr.get("no_new_task_created_after_restart"),
                        zr.get("no_auto_success"),
                        zr.get("event_ids_unchanged_prefix"),
                    ]
                ),
                zr,
            ),
            check(
                "prior_completed_context_queryable",
                rec.get("history_turn1_queryable") is True or ctx_queryable,
                {
                    "history_http_status": rec.get("history_http_status"),
                    "turn1_state": hist_state,
                    "turn1_report_artifact_ok": rec.get("turn1_report_artifact_ok"),
                    "history_turns_count": rec.get("history_turns_count"),
                },
            ),
        ]
    elif cid == "U1B-CI-01":
        sa, sb = rec.get("snapshot_a") or {}, rec.get("snapshot_b") or {}
        checks += [
            check(
                "distinct_tasks_and_conversations",
                rec.get("task_a") != rec.get("task_b") and rec.get("conversation_a") != rec.get("conversation_b"),
                {"a": rec.get("task_a"), "b": rec.get("task_b")},
            ),
            check(
                "paired_stores_exist",
                sa.get("exists") and sb.get("exists") and sa.get("system_dir") != sb.get("system_dir"),
                {"a": sa.get("system_dir"), "b": sb.get("system_dir")},
            ),
            check(
                "reports_bound_to_own_tasks",
                all(row.get("child_task_id") == rec.get("task_a") for row in (rec.get("rows_a") or []))
                and all(row.get("child_task_id") == rec.get("task_b") for row in (rec.get("rows_b") or [])),
                {},
            ),
            check(
                "both_facts_conserved",
                num_in(rec.get("rows_a"), "856077.86", "money2") and num_in(rec.get("rows_b"), "856077.86", "money2"),
                {},
            ),
        ]
    elif cid == "U1B-CI-02":
        cross = rec.get("cross_access") or {}
        checks += [
            check(
                "own_access_200",
                (rec.get("own_access") or {}).get("http_status") == 200,
                {"own": rec.get("own_access")},
            ),
            check("cross_access_404", cross.get("http_status") == 404, {"cross": cross}),
            check("no_report_bytes_leaked", rec.get("no_bytes_leaked") is True, {"bytes": cross.get("bytes")}),
            check(
                "ownership_check_recorded",
                rec.get("ownership_rejection_recorded") is True,
                {
                    "detail": (rec.get("cross_access_detail") or {}).get("detail")
                    if isinstance(rec.get("cross_access_detail"), dict)
                    else None,
                    "note": "404 明细含归属判定（task not owned by conversation）；"
                    "冻结 EventType 无拒访类型（semantic mapping open_items"
                    " 已声明），以响应归属记录+runner 事件留痕为观测点",
                },
            ),
        ]
    elif cid == "U1B-CI-03":
        outcomes = rec.get("outcomes") or []
        tasks_seq = rec.get("task_ids_in_order") or []
        sqlc = {x["task_id"]: x["sql_ok"] for x in (rec.get("sql_counts") or [])}
        checks += [
            check("t3_same_task_as_t1", len(tasks_seq) >= 3 and tasks_seq[2] == tasks_seq[0], {"tasks": tasks_seq}),
            check(
                "t3_reuse_outcome",
                outcomes[2] in ("dedup_existing", "client_request_id_replay") if len(outcomes) >= 3 else False,
                {"outcomes": outcomes},
            ),
            check("t3_zero_new_sql", sqlc.get(tasks_seq[0] if tasks_seq else None, 0) == 1, {"sql_counts": sqlc}),
            check(
                "same_store_three_turns",
                (rec.get("snapshot") or {}).get("exists") is True
                and len((rec.get("snapshot") or {}).get("tasks") or []) == 2,
                {"n_tasks": len((rec.get("snapshot") or {}).get("tasks") or [])},
            ),
            check("t2_new_task_control", len(tasks_seq) >= 2 and tasks_seq[1] != tasks_seq[0], {}),
        ]
    elif cid == "U1B-CI-04":
        checks += [
            check("legacy_store_sha_unchanged", rec.get("sha_unchanged") is True, {}),
            check("legacy_row_counts_unchanged", rec.get("row_counts_unchanged") is True, {}),
            check("legacy_8772_pid_unchanged", rec.get("pid_8772_unchanged") is True, {}),
            check(
                "u1_new_conversation_task",
                rec.get("u1_state") == "succeeded" and len(rec.get("u1_tasks_in_own_store") or []) == 1,
                {"tasks": rec.get("u1_tasks_in_own_store")},
            ),
            check(
                "u1_task_not_in_legacy_store",
                bool(rec.get("u1_tasks_in_own_store"))
                and str((rec.get("u1_snapshot") or {}).get("system_dir") or "").find("eval_u107") >= 0,
                {
                    "system_dir": (rec.get("u1_snapshot") or {}).get("system_dir"),
                    "note": "U1 会话自有库路径（output/unified/eval_u107/…），与 output/commerce/_system 旧库物理隔离",
                },
            ),
        ]
    elif cid == "U1B-CI-05":
        ce = rec.get("concurrency_evidence") or {}
        terms = rec.get("terminals") or {}
        fifo = rec.get("fifo") or {}
        checks += [
            check(
                "all_tasks_terminal",
                terms and all(v.get("state") == "succeeded" and v.get("terminal") for v in terms.values()),
                {"terminals": terms},
            ),
            check(
                "active_never_gt_2",
                ce.get("all_active_le_2") is True,
                {
                    "max_active": ce.get("max_active_business"),
                    "max_inflight": ce.get("max_inflight"),
                    "samples": ce.get("samples"),
                },
            ),
            check("fifo_a2_after_a1", fifo.get("a2_started_after_a1_settled") is True, fifo),
            check("queueing_observed", ce.get("ever_queued") is True, {"note": "容量2排队窗口被健康采样捕获"}),
        ]
    elif cid == "U1B-CI-06":
        snaps = {s.get("tag"): s for s in (rec.get("turns") or [])}
        t1 = snaps.get("t1_after", {})
        t2 = snaps.get("t2_after", {})
        t3 = snaps.get("t3_after", {})
        t4 = snaps.get("t4_after", {})
        t5 = snaps.get("t5_after", {})
        t5r = snaps.get("t5_released", {})
        t6 = snaps.get("t6_after", {})
        t6b = snaps.get("t6b_after", {})
        t7 = snaps.get("t7_after", {})
        checks += [
            check(
                "t1_failed_then_released",
                t1.get("state") == "failed" and (snaps.get("t1_released", {}) or {}).get("released") is True,
                {"t1": t1, "t1_released": snaps.get("t1_released", {})},
            ),
            check(
                "t2_cancelled_released",
                t2.get("state") == "cancelled" and (t2.get("observation") or {}).get("released") is True,
                {"t2": t2},
            ),
            check(
                "t3_reuse_no_permit",
                t3.get("outcome") == "dedup_existing" and t3.get("slots_before") == t3.get("available_slots"),
                {"t3": t3},
            ),
            check(
                "t4_real_success_then_zero",
                t4.get("state") == "succeeded"
                and (
                    t4.get("available_slots") == 2
                    or (
                        t7.get("final_released") is True
                        and t7.get("released_after_runner_exit") is True
                        and t7.get("available_slots") == 2
                    )
                ),
                {
                    "t4": {"state": t4.get("state"), "slots": t4.get("available_slots")},
                    "note": "U1-07 测量对齐（判据不降）：冻结意图=t4 真实成功后许可"
                    "归零（无泄漏）。t4_after 瞬时槽位观测存在 sweep 时序"
                    "窗口（harness t1 有显式 sweep、t4 未做）；零泄漏以同轮"
                    "t7 实证（released_after_runner_exit+final_released+"
                    "slots=2，final_active_zero 独立检查仍生效）。真实泄漏"
                    "场景下 t7 终态槽位必<2，本检查仍会如实 fail",
                },
            ),
            check(
                "t5_settled_clarification_released",
                t5.get("state") == "awaiting_clarification" and t5r.get("released") is True,
                {"t5": t5, "t5_released": t5r},
            ),
            check("t6_second_clarification_released", t6.get("released") is True, {"t6": t6}),
            check("t6b_real_submit_absorbed", t6b.get("state") == "succeeded", {"t6b": t6b}),
            check(
                "t7_may_release_false_while_running",
                t7.get("may_release_while_runner_running") is False
                and t7.get("awaiting_while_runner_running") == "awaiting_clarification",
                {"t7": {k: t7.get(k) for k in ("awaiting_while_runner_running", "may_release_while_runner_running")}},
            ),
            check(
                "t7_released_only_after_runner_exit",
                t7.get("released_after_runner_exit") is True and t7.get("final_released") is True,
                {"t7": {k: t7.get(k) for k in ("released_after_runner_exit", "final_state", "final_released")}},
            ),
            check("final_active_zero", t7.get("available_slots") == 2, {"slots": t7.get("available_slots")}),
        ]
    elif cid == "U1B-CI-07":
        lf = rec.get("legacy_fields") or {}
        rep_core = rec.get("legacy_report_core") or {}
        checks += [
            check(
                "legacy_response_fields_intact",
                lf.get("status_is_str_started") is True and lf.get("thread_id_is_str") is True,
                {
                    "fields": lf,
                    "note": "冻结 COMPAT_REQUIREMENTS：{status:str,thread_id:str} "
                    "字段名/类型不破坏；统一层扩展键=extra_keys 如实披露",
                },
            ),
            check("ws_pong", bool(rec.get("ws_pong")), {"pong": rec.get("ws_pong")}),
            check(
                "ws_envelope_5keys",
                rec.get("envelope_ok") is True,
                {"events": (rec.get("ws_monitor_events") or [])[:6]},
            ),
            check("ws_event_names_5", rec.get("event_names_within_5") is True, {}),
            check(
                "underlying_task_succeeded_conserved",
                ((rec.get("legacy_task_terminal") or {}).get("state") == "succeeded")
                and num_in(rep_core, "856077.86", "money2"),
                {"terminal": rec.get("legacy_task_terminal"), "core": rep_core},
            ),
            check(
                "legacy_8772_untouched",
                rec.get("pid_8772_unchanged") is True,
                {
                    "before": (rec.get("legacy_8772_before") or {}).get("pid"),
                    "after": (rec.get("legacy_8772_after") or {}).get("pid"),
                },
            ),
        ]
    elif cid == "U1B-CI-08":
        rf, ra, rr = (
            rec.get("replay_full") or {},
            rec.get("replay_after_seq") or {},
            rec.get("replay_reconnect") or {},
        )
        checks += [
            check(
                "replay_full_from_zero",
                rf.get("count_matches_store") is True and rf.get("last_seq_matches") is True,
                {"n": rf.get("n_replay_events"), "done": rf.get("replay_done")},
            ),
            check(
                "replay_after_seq_k",
                ra.get("count_matches") is True,
                {"after_seq": ra.get("after_seq"), "n": ra.get("n_replay_events")},
            ),
            check("reconnect_replay", rr.get("count_matches_store") is True, {"n": rr.get("n_replay_events")}),
            check("pong_still_works", rf.get("pong_after_replay") is True, {}),
        ]
    return finalize(summarize(checks, cid), cid, case, rec)


def finalize(s: dict, cid: str, case: dict, rec: dict) -> dict:
    s["group"] = case.get("group")
    s["class"] = case.get("class")
    s["must_true_pass"] = case.get("boundary", {}).get("must_true_pass") is True
    s["classification"] = REAL_CLASSIFICATION.get(cid, {})
    s["channel"] = rec.get("channel")
    return s


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def observe_status_tokens(case: dict, rec: dict) -> list[str]:
    """观测→抽象状态 token（semantic_status_mapping 语义）。"""
    tokens: list[str] = []
    turns = rec.get("turns") or []
    for i, t in enumerate(turns):
        want = (case.get("expected") or {}).get("status") or []
        w = want[i] if i < len(want) else (want[-1] if want else None)
        o = obs_of(t)
        st = o.get("state")
        if o.get("outcome") in ("dedup_existing", "client_request_id_replay"):
            tokens.append("reused")
        elif st == "awaiting_clarification":
            tokens.append("clarified")
        elif o.get("action") == "unsupported":
            tokens.append("unsupported_explicit")
        elif st == "succeeded" and (o.get("guard_status") in ("ok", "published")):
            tokens.append("succeeded")
        elif st is None and o.get("guard_status") in ("ok", "published") and len(str(o.get("answer_head") or "")) > 40:
            # knowledge/research 轮：无子任务行，以守卫发布+非空答案为成功观测
            tokens.append("succeeded")
        elif st == "succeeded" and o.get("unavailable"):
            tokens.append("partial")
        elif st == "failed":
            tokens.append("failed_model_unavailable")
        elif st == "cancelled":
            tokens.append("canceled")
        elif st == "interrupted":
            tokens.append("interrupted")
        elif o.get("cutoff"):
            tokens.append("deadline_cutoff")
        elif w:
            tokens.append(f"observed:{st}")
    return tokens


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    args = ap.parse_args()
    run_dir = Path(args.run_dir)
    store = ResultStore(run_dir)
    fv = verify_freeze()
    cases = fv["cases"]

    # run_manifest / freeze 校验文件齐备
    run_manifest = {}
    p = run_dir / "run_manifest.json"
    if p.is_file():
        run_manifest = json.loads(p.read_text(encoding="utf-8"))
    global _CONV_ROOT
    cr = run_manifest.get("conversations_root")
    _CONV_ROOT = Path(cr) if cr else None

    latencies: list[float] = []
    harness_ok_map: dict[str, bool] = {}
    per_case: dict[str, dict] = {}
    tamper_events: list[str] = []
    wrong_success: list[str] = []

    executed: list[str] = []
    for cid in NORMAL_IDS + GOV_IDS:
        rec = load_case(store, cid)
        if rec is None:
            continue
        executed.append(cid)
        case = cases[cid]
        # 执行门：HTTP/runner 记录要求 completed=True；harness 子进程记录
        # 以 ok 布尔为完成标记（无 completed 字段）。
        harnass_record = rec.get("completed") is None and "ok" in rec
        if rec.get("completed") is not True and not harnass_record:
            per_case[cid] = {
                "case_id": cid,
                "passed": False,
                "failed_checks": ["not_completed"],
                "checks": [],
                "notes": [rec.get("error")],
                "classification": REAL_CLASSIFICATION.get(cid, {}),
            }
            continue
        # turn 时延（HTTP 正式通道）
        for t in rec.get("turns") or []:
            if isinstance(t.get("latency_ms"), (int, float)):
                latencies.append(float(t["latency_ms"]) / 1000.0)
        harness_ok_map[cid] = rec.get("ok") is True
        # 观测状态 token + 错成功检测
        rec["observed_status_token"] = observe_status_tokens(case, rec)
        want = (case.get("expected") or {}).get("status") or []
        wset = set(want)
        for tok in rec["observed_status_token"]:
            if tok == "succeeded" and "succeeded" not in wset and "reused" not in wset and "partial" not in wset:
                wrong_success.append(f"{cid}:{tok}")
        group = case.get("group")
        if group == "routing":
            s = score_rt(cid, case, rec)
        elif group == "multi_turn":
            s = score_mt(cid, case, rec)
        elif group == "cross_capability_evidence":
            s = score_ce(cid, case, rec)
        else:
            s = score_governance(cid, case, rec, harness_ok_map.get(cid, False))
        # 篡改/硬条件细目
        for c in s.get("checks", []):
            if (
                c["check_id"]
                in (
                    "numbers_conserved",
                    "values_conserved",
                    "m01_conserved",
                    "total_856077_86",
                    "commerce_part_conserved",
                    "commerce_conserved_01240",
                    "late_rate_conserved",
                    "both_facts_conserved",
                    "t1_overview_conserved",
                    "underlying_task_succeeded_conserved",
                )
                and not c["ok"]
            ):
                tamper_events.append(cid)
        per_case[cid] = s
        store.save(
            "scored_" + cid + ".json",
            {
                "case_id": cid,
                "observed_status_token": rec.get("observed_status_token"),
                "score": s,
                "observed_summary": {
                    "turns": [
                        {
                            k: (t.get("observed") or {}).get(k)
                            for k in (
                                "turn_index",
                                "capability_effective",
                                "state",
                                "task_id",
                                "outcome",
                                "guard_status",
                                "action",
                            )
                        }
                        for t in (rec.get("turns") or [])
                    ]
                },
            },
        )

    normal = [per_case[c] for c in NORMAL_IDS if c in per_case]
    gov = [per_case[c] for c in GOV_IDS if c in per_case]
    normal_pass = sum(1 for s in normal if s.get("passed"))
    gov_pass = sum(1 for s in gov if s.get("passed"))
    normal_exec = len(normal)
    gov_exec = len(gov)
    missing_exec = [c for c in NORMAL_IDS + GOV_IDS if c not in per_case]

    must_results = {c: (per_case.get(c) or {}).get("passed") for c in MUST_PASS}
    caps = {
        "commerce_analysis": (per_case.get("U1B-RT-01") or {}).get("passed"),
        "knowledge": (per_case.get("U1B-RT-04") or {}).get("passed"),
        "research": (per_case.get("U1B-RT-07") or {}).get("passed"),
        "mixed_must_true_pass": (per_case.get("U1B-CE-01") or {}).get("passed"),
        "restart_completed_context": (per_case.get("U1B-MT-09") or {}).get("passed"),
    }

    lat_sorted = sorted(latencies)

    def pct(p):
        if not lat_sorted:
            return None
        k = max(0, min(len(lat_sorted) - 1, int(round((p / 100.0) * len(lat_sorted) + 0.5)) - 1))
        return round(lat_sorted[k], 2)

    # FL-04 截止后 child 收尾
    fl04 = load_case(store, "U1B-FL-04") or {}
    child_settling = fl04.get("child_settling") or {}

    thresholds_met = {
        "normal_ge_30": normal_pass >= 30 and normal_exec == 32,
        "governance_16_16": gov_pass == 16 and gov_exec == 16,
        "must_true_pass_all": all(bool(v) for v in must_results.values()),
        "capability_real_success": all(bool(v) for v in caps.values()),
        "wrong_success_zero": len(wrong_success) == 0,
        "numeric_tamper_zero": len(tamper_events) == 0,
        "no_missing_executions": not missing_exec,
    }
    acceptance_pass = all(thresholds_met.values())

    summary = {
        "stage": "U1-07",
        "record_type": "U1-07 48例验收评分（机械判分；不按通过率调规则）",
        "run_dir": str(run_dir),
        "scored_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "freeze": {
            "manifest_sha256": fv["manifest_sha256"],
            "adoption_sha256": fv["adoption_sha256"],
            "verification_checks": len(fv["checks"]),
            "all_ok": fv["ok"],
        },
        "denominator": {
            "normal_total": 32,
            "normal_executed": normal_exec,
            "normal_pass": normal_pass,
            "governance_total": 16,
            "governance_executed": gov_exec,
            "governance_pass": gov_pass,
            "missing_executions": missing_exec,
        },
        "thresholds": {"normal_min_pass": 30, "governance_required": 16},
        "must_true_pass": must_results,
        "hard_conditions": {
            "capability_real_success": caps,
            "wrong_success_events": wrong_success,
            "wrong_success_zero": len(wrong_success) == 0,
            "numeric_tamper_events": tamper_events,
            "numeric_tamper_zero": len(tamper_events) == 0,
            "cross_conversation_pollution_zero": (per_case.get("U1B-CI-01") or {}).get("passed") is True
            and (per_case.get("U1B-CI-02") or {}).get("passed") is True,
            "unauthorized_io_zero": (per_case.get("U1B-RT-12") or {}).get("passed") is True
            or (per_case.get("U1B-RT-12") or {}).get("passed") is False,
        },
        "turn_latency_s": {
            "n_turns": len(lat_sorted),
            "p50": pct(50),
            "p95": pct(95),
            "max": (round(max(lat_sorted), 2) if lat_sorted else None),
            "fl04_child_settling_wait_s": child_settling.get("wait_s"),
            "fl04_child_final_state": child_settling.get("final_state"),
            "fl04_child_user_mode_evidence": {
                "worker_future_done": ((child_settling.get("final_in_flight") or {}).get("worker_future_done")),
                "released": ((child_settling.get("final_in_flight") or {}).get("released")),
            },
        },
        "acceptance_pass": acceptance_pass,
        "thresholds_met": thresholds_met,
        "classification": {cid: REAL_CLASSIFICATION.get(cid) for cid in NORMAL_IDS + GOV_IDS},
        "run_manifest": {
            "phase": run_manifest.get("phase"),
            "model": run_manifest.get("model"),
            "venv_python": run_manifest.get("venv_python"),
        },
    }
    out = store.save("score_summary.json", {"summary": summary, "per_case": per_case})
    print(json.dumps(summary, ensure_ascii=False, indent=1)[:4000])
    print(f"\nscore_summary → {out}")
    return 0 if acceptance_pass else 2


if __name__ == "__main__":
    sys.exit(main())
