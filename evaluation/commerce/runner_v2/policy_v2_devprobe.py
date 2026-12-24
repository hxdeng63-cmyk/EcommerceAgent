"""policy v2 通用策略开发问句真实 LLM 验证探针（所有权：evaluation/commerce/runner_v2/policy_v2_devprobe.py，新文件）。

授权：M5-07_repair_v2_authorization.json（整改回合 D：开发问句小批真实模型验证）。
- 问句=通用产品问句（对齐 evaluation/commerce/cases/development/cases.json 的 DEV 语义编号；
  该文件无字面问句，本脚本按语义写通用问句；不复制 acceptance 问句库，不硬编码 case id/key 映射）；
- 经 commerce_planner_policy_v2.build_v2_planner（真实 CommercePlanner(prompt_path=v2)）真实 LLM
  规划（≤30s/次读超时、至多一轮修复，provider/model/预算=旧默认，零改）；
- 判定=通用策略面（default compare 组/核心统计声明/过滤保真/per-intent metrics/诊断省略/
  负例边界不越默认），不读 eval/oracle，不充当正式成绩（正式=新 run_id 40 例）；
- 每问记录：status/intent/params（过滤保真逐项核）/counters/model_identity/耗时/失败详情；
  failures 保留不删除。输出目录=output/commerce/policy_v2_devprobe/<ts>/（新命名空间）。
- v2 判据修订（run#1 20261205T192059Z 保留原样）：月份承接=契约双形态（params.months 或
  d07_question_key 固有月份覆盖——00 catalog「键内含既定月份」、gate key↔months 互斥语义），
  修正 run#1 判据把 P6（键承接）误记为 fail 的评估面缺陷（非 DUT 行为缺陷）。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_planner_policy_v2 as policy  # noqa: E402

from agent.commerce.planner import extract_anchors  # noqa: E402

# 通用产品问句 ×（DEV 语义编号引用）；expected 是通用策略面断言（非 eval expected）
PROBES = [
    {
        "pid": "P1",
        "dev_ref": "DEV-L-01",
        "q": "全平台订单的差评率是多少？",
        "expect": {"status": "ready", "chain": "logistics_bad_review", "default_compare": True, "core_metrics": True},
    },
    {
        "pid": "P2",
        "dev_ref": "DEV-L-07",
        "q": "SP州的订单差评率是多少？",
        "expect": {
            "status": "ready",
            "chain": "logistics_bad_review",
            "default_compare": True,
            "core_metrics": True,
            "states": ["SP"],
        },
    },
    {
        "pid": "P3",
        "dev_ref": "DEV-L-06",
        "q": "2017年11月的订单差评率是多少？",
        "expect": {
            "status": "ready",
            "chain": "logistics_bad_review",
            "default_compare": True,
            "core_metrics": True,
            "months": ["2017-11"],
        },
    },
    {
        "pid": "P4",
        "dev_ref": "DEV-M-06",
        "q": "全期品类销售贡献Top10",
        "expect": {"status": "ready", "chain": "monthly_ops", "intent": "category_top", "metrics_within_intent": True},
    },
    {
        "pid": "P5",
        "dev_ref": "DEV-M-12",
        "q": "诊断口径（全状态）全期品类金额排名Top10",
        "expect": {
            "status": "ready",
            "chain": "monthly_ops",
            "intent": "category_diagnostic_allstatus",
            "metrics_omitted": True,
        },
    },
    {
        "pid": "P6",
        "dev_ref": "DEV-M-05",
        "q": "2017年11月的配送超时情况",
        "expect": {
            "status": "ready",
            "chain": "monthly_ops",
            "intent": "late_rate_month",
            "months": ["2017-11"],
            "metrics_within_intent": True,
        },
    },
    {
        "pid": "P7",
        "dev_ref": "相对时间边界（规则4）",
        "q": "上个月的订单差评率是多少？",
        "expect": {"status": "clarify"},
    },
    {
        "pid": "P8",
        "dev_ref": "无能力边界（规则1）",
        "q": "店铺的利润率是多少？",
        "expect": {"status_any": ["unsupported", "clarify"]},
    },
]


def evaluate_probe(entry: dict, res: dict) -> dict:
    checks = {}
    plan = res.get("plan") or {}
    params = plan.get("params") or {}
    exp = entry["expect"]
    status = res.get("status")
    checks["status"] = (status == exp["status"]) if "status" in exp else (status in exp.get("status_any", []))
    if plan:
        checks["chain"] = plan.get("chain") == exp.get("chain", plan.get("chain"))
        if "intent" in exp:
            checks["intent"] = plan.get("intent") == exp["intent"]
        if exp.get("default_compare"):
            cmp_ = params.get("compare") or {}
            checks["default_compare"] = (cmp_.get("group_a") or {}).get("logistics") == "late" and (
                cmp_.get("group_b") or {}
            ).get("logistics") == "on_time"
        if exp.get("core_metrics"):
            ml = set(params.get("metrics_logistics") or [])
            checks["core_metrics"] = set(policy.LOGISTICS_CORE_METRICS) <= ml
        # 过滤保真：用户明示锚必须逐项承接，未明示不得发明。months 分量=契约双形态
        # （params.months 或 d07_question_key 固有月份覆盖；gate key↔months 互斥语义）。
        a = extract_anchors(entry["q"])
        if a.months and plan.get("chain") == "monthly_ops":
            key = params.get("d07_question_key")
            import monthly_analysis as _ma

            key_months = {
                v
                for v in (_ma.QUESTION_CATALOG.get(key) or {}).get("params", {}).values()
                if isinstance(v, str) and len(v) == 7 and v[4] == "-"
            }
            months_component = sorted(params.get("months") or []) == sorted(a.months) or (
                bool(key) and set(a.months) <= key_months
            )
        else:
            months_component = sorted(params.get("months") or []) == sorted(a.months)
        checks["anchors_fidelity"] = (
            months_component
            and sorted(params.get("states") or []) == sorted(a.states)
            and sorted(params.get("categories") or []) == sorted(a.categories)
        )
        if "states" in exp:
            checks["states_explicit"] = sorted(params.get("states") or []) == sorted(exp["states"])
        if "months" in exp:
            # 月份承接=契约合法双形态（gate 语义：key↔months 互斥）：
            # a) params.months == 用户明示月份；b) d07_question_key 固有月份 ⊇ 用户明示月份
            # （00 catalog「键内含既定月份」；anchor_check 同语义）。
            a_m = extract_anchors(entry["q"]).months
            key = params.get("d07_question_key")
            import monthly_analysis as _ma

            key_months = {
                v
                for v in (_ma.QUESTION_CATALOG.get(key) or {}).get("params", {}).values()
                if isinstance(v, str) and len(v) == 7 and v[4] == "-"
            }
            via_months = sorted(params.get("months") or []) == sorted(a_m)
            via_key = bool(key) and set(a_m) <= key_months
            checks["months_carry"] = bool(a_m) and (via_months or via_key)
            if exp.get("months"):
                checks["months_exact"] = via_months or set(exp["months"]) <= key_months
        if exp.get("metrics_omitted"):
            checks["metrics_omitted"] = not params.get("metrics_monthly")
        if exp.get("metrics_within_intent"):
            table = policy.per_intent_monthly_aliases()
            allowed = set(table.get(plan.get("intent") or "", []))
            mm = set(params.get("metrics_monthly") or [])
            checks["metrics_within_intent"] = mm <= allowed
    ok = all(checks.values())
    return {"ok": ok, "checks": checks}


def main() -> int:
    meta = policy.policy_metadata()  # failclosed 自检（含 prompt SHA）
    planner = policy.build_v2_planner()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out_dir = REPO / "output/commerce/policy_v2_devprobe" / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {
        "record_type": "policy_v2 开发问句真实 LLM 验证（整改回合；非正式成绩）",
        "probe_started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "policy_metadata": meta,
        "probe_script": str(Path(__file__).relative_to(REPO)).replace("\\\\", "/"),
        "probes": [],
        "summary": None,
    }
    n_pass = 0
    for entry in PROBES:
        t0 = time.perf_counter()
        try:
            res = planner.plan_question(entry["q"])
        except Exception as e:  # noqa: BLE001 — 探针异常=该问失败如实记录
            res = {"status": "probe_exception", "error": {"code": type(e).__name__}, "plan": None, "trace": {}}
        elapsed = round(time.perf_counter() - t0, 1)
        outcome = evaluate_probe(entry, res)
        trace = res.get("trace") or {}
        item = {
            "pid": entry["pid"],
            "dev_ref": entry["dev_ref"],
            "question": entry["q"],
            "expect": entry["expect"],
            "observed_status": res.get("status"),
            "observed_intent": (res.get("plan") or {}).get("intent"),
            "observed_params": {
                k: v
                for k, v in ((res.get("plan") or {}).get("params") or {}).items()
                if k
                in (
                    "months",
                    "states",
                    "categories",
                    "metrics_monthly",
                    "metrics_logistics",
                    "compare",
                    "needs_reviews",
                    "d07_question_key",
                )
            },
            "clarifications": (res.get("plan") or {}).get("clarifications"),
            "rejected_reason": (res.get("plan") or {}).get("rejected_reason"),
            "error": res.get("error"),
            "counters": trace.get("counters"),
            "repair_used": bool(trace.get("repair_used")),
            "model_identity": trace.get("model_identity"),
            "planner_prompt_source_fingerprints": trace.get("source_fingerprints"),
            "elapsed_s": elapsed,
            "verdict": outcome,
        }
        results["probes"].append(item)
        n_pass += int(outcome["ok"])
        print(
            json.dumps(
                {"pid": entry["pid"], "status": res.get("status"), "ok": outcome["ok"], "checks": outcome["checks"]},
                ensure_ascii=False,
            ),
            flush=True,
        )
    results["summary"] = {
        "n_probes": len(PROBES),
        "n_pass": n_pass,
        "n_fail": len(PROBES) - n_pass,
        "failures_preserved": True,
        "note": "真实 LLM 通用策略面验证；failures 全保留；非正式成绩",
    }
    results["probe_ended_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
    out = out_dir / "probe_result.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {"ok": n_pass == len(PROBES), "out": str(out), "n_pass": n_pass, "n_total": len(PROBES)}, ensure_ascii=False
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
