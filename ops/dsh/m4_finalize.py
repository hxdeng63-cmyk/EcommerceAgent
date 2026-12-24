"""Root delivery record for six independently accepted M4 stages."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import m4_gate as gate


def main():
    ledger = gate.read(gate.LEDGER)
    assert ledger["M4_complete"] is True and len(ledger["approved_stages"]) == 6
    gate.assert_security_released(ledger)
    gate.assert_upstream_baseline()
    gate.assert_inner_report_bindings("M4-05", ledger["stages"]["M4-05"])
    stages = []
    for sid, item in ledger["stages"].items():
        report_path = gate.ROOT / f"docs/implementation/{sid}/execution_report.json"
        review_path = gate.ROOT / f"docs/implementation/reviews/{sid}_review.json"
        report, review = gate.read(report_path), gate.read(review_path)
        assert item["status"] == review["verdict"] == "pass"
        assert not review.get("blocking_findings")
        assert gate.sha(report_path) == item["execution_report_sha256"]
        assert gate.sha(review_path) == item["review_json_sha256"]
        stages.append(
            {
                "stage": sid,
                "title": item["title"],
                "report_version": report.get("report_version"),
                "review_id": review["review_id"],
                "verdict": "pass",
                "report_path": report_path.relative_to(gate.ROOT).as_posix(),
                "report_sha256": gate.sha(report_path),
                "review_path": review_path.relative_to(gate.ROOT).as_posix(),
                "review_sha256": gate.sha(review_path),
            }
        )
    # Only the final stage's current implementation fingerprint set is compared
    # directly. Earlier intentional upgrades are documented with archive aliases.
    for name, expected in gate.review("M4-06")["fingerprints"].items():
        p = Path(name)
        p = p if p.is_absolute() else gate.ROOT / p
        assert gate.sha(p) == expected, "Final reviewed artifact drift: " + name

    eval_path = gate.ROOT / "docs/implementation/M4-06/m4_06_eval_report.json"
    evaluation = gate.read(eval_path)
    aggregate = evaluation["aggregate"]
    assert evaluation["g4_all_pass"] is True
    assert evaluation["label_source"] == "agent_assisted"
    assert evaluation["human_confirmed"] is False
    assert aggregate["human_gold_target_verified"] is False
    assert aggregate["query_count_scored"] == 20
    assert aggregate["recall_hits_total"] == 51 and aggregate["recall_relevant_total"] == 60
    assert abs(aggregate["micro_recall_at5"] - 51 / 60) < 1e-12

    independent_path = gate.RUNTIME / "M4_06_independent_score_check_v2.json"
    independent = gate.read(independent_path)
    bound = independent["input_binding_sha256"]["report_current"]
    bound = bound["sha256"] if isinstance(bound, dict) else bound
    match = re.fullmatch(r"([0-9a-f]{64})(?:（[^）]*）)?", bound)
    assert match and match.group(1) == gate.sha(eval_path), "Independent score check is for a different input"
    assert independent["exit_code"] == 0
    assert independent["comparison_vs_current_aggregate"]["discrepancy"] is False

    oracle_path = gate.ROOT / "docs/implementation/M4-06/m4_oracle_crosscheck_18case.json"
    oracle = gate.read(oracle_path)
    assert oracle["all_ok"] is True and oracle["cases_ok"] == oracle["cases_run"] == 18
    original_oracle_name = "docs/implementation/M4-02/m4_oracle_crosscheck.json"
    assert gate.sha(gate.ROOT / original_oracle_name) == gate.review("M4-02")["fingerprints"][original_oracle_name]

    business_path = gate.ROOT / "docs/implementation/M4-05/m4_05_analysis_report.json"
    business = gate.read(business_path)["business_report"]["late_vs_on_time"]
    late, on_time = business["late"], business["on_time"]
    late_percent = str((Decimal(late["bad"]) / Decimal(late["rated"]) * 100).quantize(Decimal("0.01")))
    on_time_percent = str((Decimal(on_time["bad"]) / Decimal(on_time["rated"]) * 100).quantize(Decimal("0.01")))
    original_v1 = gate.ROOT / "技术文档/CommerceAgent_技术方案_V1.0.md"
    assert gate.sha(original_v1) == "9d9d1cb2e97ba4b46e6cb4ae2ff2a5433a8ca374fdec1f1860a01dfc0bb27ea2"
    record = {
        "record_type": "root delivery summary; independent reviews remain authoritative",
        "at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "authorized_scope": "M4-01 through M4-06",
        "authorized_scope_complete": True,
        "full_project_complete": False,
        "stages": stages,
        "g4_acceptance_scope": "800-review controlled SQL/retrieval/citation pipeline; technical gates only",
        "g4_gates": evaluation["g4_gates"],
        "g4_gate_count": len(evaluation["g4_gates"]),
        "review_corpus_size": 800,
        "semantic_benchmark": aggregate,
        "semantic_label_source": "agent_assisted",
        "human_confirmed": False,
        "exposure": "05 already used the 10 Chinese queries; frozen regression/bilingual comparison, not unseen heldout",
        "request_accounting": evaluation["retrieval_requests"],
        "numeric_cases": {"cases_run": 18, "cases_ok": 18, "all_ok": True},
        "business_observation": {
            "scope": "M13-eligible delivered orders; representative rating follows D04",
            "late": late,
            "on_time": on_time,
            "late_bad_percent": late_percent,
            "on_time_bad_percent": on_time_percent,
            "percentage_point_difference": business["percentage_points_late_minus_on_time"],
            "interpretation": "observed association, not a causal claim",
        },
        "original_metric_codes": {"implemented": 8, "total": 20, "remaining": 12},
        "original_v1_sha256": gate.sha(original_v1),
        "protected_baseline": "64 references / 62 distinct files unchanged",
        "source_bindings": {
            p.relative_to(gate.ROOT).as_posix(): gate.sha(p)
            for p in [eval_path, oracle_path, independent_path, business_path]
        },
        "remaining_work": [
            "Complete Schema/Metrics and six-knowledge-base integration (full M3).",
            "Implement explicit business graph/task events and connect the verified services to Agent/API/UI (M5).",
            "Complete human gold evaluation and the remaining 12 original metric codes.",
            "Repair DW-REP-SCORE-001 in a new warehouse version; current M4 uses canonical recomputation.",
            "Marketing Funnel Doris import and further scenario expansion remain pending.",
        ],
        "historical_limit": "One failed/unapproved M4-05 v2 execution JSON could not be recovered; exact old MD/service aliases and the limitation are documented in runtime/M4-05_post_repair_history_annotation.json.",
    }
    destination = gate.ROOT / "docs/implementation/M4_delivery_summary.json"
    assert not destination.exists(), "Preserve an existing delivery record; inspect before replacing"
    gate.write(destination, record)
    lines = [
        "# M4 本轮交付记录",
        "",
        "M4-01—06 共六步已由不同会话独立审批通过，root逐步放行。本页是协调汇总，独立审批JSON为各阶段权威。完整项目尚未完成。",
        "",
        "| 阶段 | 内容 | 执行报告版本 | 独立审批 |",
        "|---|---|---|---|",
    ]
    for item in stages:
        lines.append(
            f"| {item['stage']} | {item['title']} | {item['report_version']} | [{item['review_id']} pass](reviews/{item['stage']}_review.md) |"
        )
    lines += [
        "",
        "## 已运行结果",
        "",
        "- 800条真实葡语评论，独立业务索引；SQL候选硬过滤、ID/原文hash/版本关联和核心引用有效性已核验。",
        "- 18/18独立源SQL对照实际通过，147项测试、9/9技术门禁通过；旧02结果未覆写。",
        "- 20题冻结代理辅助回归：宏Recall@5 **85.92%**，微Recall@5 **85.00%（51/60）**，MRR@5 **1.00**。",
        "- 中文宏81.33%/微80.00%，葡语宏90.50%/微90.00%；第二实现按实际返回键独立复算一致。",
        "- 本run方法调用22次，其中检索API发送21次（20语义+1探针），空候选短路1次；服务端embedding调用未独立观测。本流程设计上不调用生成LLM，0是结构性声明，未作为运行时实测计数。",
        "- 标签human_confirmed=false；05已用10个中文问题联调，属于冻结回归与中葡对照，不能称未见过的盲测。原件人工金标80%目标仍待验收。",
        "",
        "## 真实业务观察",
        "",
        f"延迟组差评率{late_percent}%（{late['bad']}/{late['rated']}），准时组{on_time_percent}%（{on_time['bad']}/{on_time['rated']}），相差{business['percentage_points_late_minus_on_time']}个百分点。未评分订单153/493分列；这是观察关联，不是因果结论。",
        "",
        "[业务报告](M4-05/m4_05_analysis_report.md) · [评测报告](M4-06/m4_06_eval_report.md) · [独立计分复算](runtime/M4_06_independent_score_check_v2.md)",
        "",
        "## 复现",
        "",
        "在项目目录使用项目Python，输出到一个全新目录以保留已批报告：",
        "",
        "```powershell",
        ".\\.venv\\Scripts\\python.exe scripts/smoke/logistics_review_query.py --run-report --out Temp/user_logistics_run",
        ".\\.venv\\Scripts\\python.exe evaluation/m4/g4_eval_runner.py --out Temp/user_eval_run",
        "```",
        "",
        "## 交接范围",
        "",
        "原件指标当前8/20，剩12；完整M3知识接入、M5显式业务图/任务事件与默认Agent/API/UI接线、人工金标评测仍待实施。D6基础MAX评分字段DW-REP-SCORE-001须在新仓版本治理，M4重算正确不表示基础存储已修。Marketing Funnel两表Doris导入仍待。",
        "",
        "D01—D07保护基线64条目/62文件及V1原件保持核验值。旧未通过M4-05 v2一份执行JSON未恢复，旧MD/源码精确恢复与历史局限见[注解](runtime/M4-05_post_repair_history_annotation.json)；不声称所有旧版本字节齐备。",
        "",
        "下一步完成知识接入并把已验证的经营/物流分析服务接入显式业务编排和API。",
    ]
    (gate.ROOT / "docs/implementation/M4_delivery_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("M4 scoped delivery summary written; six independent gates verified")


if __name__ == "__main__":
    main()
