"""R3 regression probes through the authenticated V2 endpoints, with no live V1."""

import json
import re
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from agent.unified.context import resolve_turn
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.answer_v2.providers.v1_delegate import HttpLoopbackV1Delegate
from tests.answer_v2.test_fix_r1_review import _patch_v1_http
from tests.answer_v2.test_fix_r2 import REVIEW, SAFE, SUB, TURN, both
from tests.answer_v2.test_stage_c1_real_adapters import _build_spy_stack, _SpyTracker


@pytest.fixture
def stack(tmp_path):
    spy = _SpyTracker()
    app, _ = _build_spy_stack(str(tmp_path), spy)
    with TestClient(app) as client:
        yield client, spy


BAD_SCOPES = [
    ("manager", "2018年7月火星用品品类的订单数"),
    ("analyst", "2018年7月火星用品订单数"),
    ("analyst", "2018年7月 M11 不要 art，只要 housewares，不要订单数"),
    ("ops", "2018年7月 M11 housewares和bed_bath_table，不要bed_bath_table，不要订单数"),
    ("analyst", "2018年7月 M11 SKU"),
    ("analyst", "2018年7月 M11 art 和 SKU"),
    ("analyst", "上个月订单数"),
    ("manager", "2018年7月只统计圣保罗州订单数"),
    ("manager", "2018年7月订单数和利润是多少"),
    ("analyst", "不要订单数，只看M11 家居用品，床品除外"),
    ("ops", "M11 家居用品以及天体模型的销售额"),
    ("analyst", "不要2018年7月订单量，只看销售额"),
    ("manager", "前一个月成交单数"),
    ("analyst", "M02 订单总数加上转化率"),
    ("analyst", "请查上个自然月一共多少单"),
    ("analyst", "2018年7月完成了多少笔订单，按商圈拆"),
    ("analyst", "M11 art 或 toys"),
    ("analyst", "2018年7月 M11 不含玩具和母婴，只看艺术品"),
    ("analyst", "2018年7月 M02 和品类"),
    ("analyst", "2018年7月 M18 支付方式及利润份额"),
    ("analyst", "2018年7月到8月再到10月 M01"),
    ("analyst", "M11 不查 art 与 housewares，不看 M02"),
    ("analyst", "上个月M11 的定义是什么"),
    ("analyst", "不要 M01 和 M02"),
    ("analyst", "火星用品品类的定义"),
    ("analyst", "火星用品的买家吐槽什么"),
    ("analyst", "评论里上个月买家吐槽什么"),
    ("analyst", "SKU 的定义和金额"),
    ("analyst", "M11 art 和 GMV"),
    ("analyst", "M11 art 和 营收"),
    ("analyst", "M11 art 和总营收"),
    ("analyst", "M11 art 和成交额"),
    ("analyst", "只看 M11 家居用品，不要全站 GMV"),
    ("analyst", "2018年7月 M11 和 2018年8月 M11"),
    ("analyst", "M11 不要全部品类只看艺术品"),
    ("analyst", "M11 category=art 或者 category=toys"),
    ("analyst", "M11 按销量排序"),
    ("analyst", "M11 category=art and SKU"),
    ("analyst", "2018年7月全站商品收入和品类贡献"),
    ("analyst", "不要订单数、销售额"),
    ("analyst", "不看订单量以及客单价"),
    ("analyst", "别查销售额，订单数"),
    ("analyst", "M11 授权品类"),
    ("analyst", "火星用品有几单"),
    ("analyst", "上个月GMV"),
    ("analyst", "M11 art 和商品收入"),
    ("analyst", "M11 art 还有销售额"),
    ("analyst", "M11 housewares 和品类销售贡献以及全站订单额"),
    ("analyst", "M11 只查 category=art，排除家居用品，不看M01"),
    ("analyst", "2018年7月销售额及订单数的定义"),
    ("analyst", "M11 art-UNKNOWN"),
    ("analyst", "M11 art and"),
    ("analyst", "M11 art 和所有品类"),
    ("analyst", "M11 category=art=toys"),
    ("analyst", "M11 housewares 和 category=nosuch"),
    ("analyst", "全站 M11 和 art 的销售额"),
    ("analyst", "M11 art 和全品类"),
    ("analyst", "2018年7月M11 housewares和销售额"),
    ("analyst", "M11 category=art+"),
    ("analyst", "M11 只看品类"),
] + [("analyst", f"2018年7月星际配件的 M{i:02d}") for i in range(1, 21)]


@pytest.mark.parametrize("role,query", BAD_SCOPES)
def test_unconsumed_scope_never_calls(stack, role, query):
    client, spy = stack
    out = both(client, role, query)
    assert not any(vars(spy).values()), vars(spy)
    assert all(x["status"] in ("clarify", "denied") and not x["rows"] and not x["evidence"] for x in out)


@pytest.mark.parametrize(
    "query,code,cats",
    [
        ("不要订单数，只看2018年7月销售额", "M01", [None]),
        ("不要 M01，只查 2018年7月订单量", "M02", [None]),
        ("2018年7月订单总数是多少？", "M02", [None]),
        ("2018年7月 M11 艺术品与家居用品", "M11", ["art", "housewares"]),
        ("2018年7月 M11 category=UNKNOWN", "M11", ["UNKNOWN"]),
        ("请问2018年7月全站销售额环比是多少？", "M10", [None]),
    ],
)
def test_valid_scope(stack, query, code, cats):
    client, spy = stack
    both(client, "analyst", query)
    assert [(p["metric_code"], p["params"].get("category")) for p in spy.doris_plans] == [(code, c) for c in cats] * 2


@pytest.mark.parametrize("role", ["manager", "ops", "analyst"])
@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "no_artifact",
        "missing_context",
        "missing_guard",
        "wrong_action",
        "missing_query",
        "invalid_ownership",
        "task_receipt",
        "wrong_owner",
        "wrong_sha",
        "wrong_task",
        "hidden_guard",
        "negative_verify",
        "unrelated",
        "amount_words",
        "missing_route",
        "mixed_route",
        "missing_binding",
        "partial_failure",
        "foreign_thread",
        "foreign_conv",
        "wrong_query",
        "bad_turn",
        "missing_turn",
        "conflict",
        "failed_guard",
        "error",
        "evidence",
        "numbers",
        "amount",
        "category",
        "hidden_refs",
        "cutoff",
    ],
)
def test_conversation_receipts(stack, role, case, monkeypatch):
    # This matrix isolates envelope and downstream role checks. The synthetic
    # receipts have no artifact. Real artifact admission is tested in R6.
    if case != "no_artifact":
        monkeypatch.setattr(HttpLoopbackV1Delegate, "_verified_delivery", lambda *args: True)
    client, spy = stack
    client.app.state.v2_engine.v1_backend = HttpLoopbackV1Delegate("http://127.0.0.1:1")
    calls = []
    accepted = {}
    marker = "PRIVATE_SENTINEL"
    history = {}

    def handler(request):
        if request.url.path.endswith("/history"):
            assert request.url.path == f"/api/unified/conversations/{history['conversation_id']}/history"
            return httpx.Response(200, json=history)
        calls.append(request.url.path)
        poll = request.method == "GET"
        # both() uses different threads. Each creates its own native child.
        is_async = poll or request.url.path.endswith("/async")
        conv = "conv_" + ("8" if is_async else "9") * 32
        turn = "turn_" + "c" * 32 if is_async else TURN
        if not poll:
            body = json.loads(request.content)
            assert body["capability"] == "auto" and body["mode"] == "conversation"
            assert re.fullmatch(r"[0-9a-f-]{8,64}", body["thread_id"])
            assert body["query"] == REVIEW
            accepted.update(thread_id=body["thread_id"], conversation_id=conv)
            if request.url.path.endswith("/async"):
                accepted.update(status="accepted", submission_ref=SUB)
                return httpx.Response(200, json=accepted)
        ctx = resolve_turn([], REVIEW).as_dict()
        assert ctx["action"] == "commerce" and not ctx["clarify_pending"]
        status = "partial_failure" if case == "partial_failure" else "published"
        if case == "failed_guard":
            status = "verification_failed"
        answer = {"amount": "评论中全站销售额 123 BRL", "category": "玩具类的包装反馈"}.get(case, SAFE)
        if case == "unrelated":
            answer = "公司内部经营情况很好"
        if case == "amount_words":
            answer = "买家反馈包装费为一百元"
        data = {**accepted, "turn_id": turn, "capability_effective": ctx["action"]}
        if poll:
            data.update(
                status="resolved",
                turn_state="succeeded",
                turn_index=1,
                guard_status=status,
                answer_summary=answer,
                mode="conversation",
                capability="auto",
                query=REVIEW,
            )
        else:
            data.update(
                context=ctx,
                action=ctx["action"],
                state="succeeded",
                guard={
                    "status": status,
                    "verify": {"ok": case != "failed_guard"},
                    "core_numbers": [],
                    "numbers_rows": 0,
                },
                evidence=[],
                answer=answer,
            )
        task = "ct_" + ("e" if poll else "d") * 16
        digest = "0" * 64
        ref = f"conversations/{conv}/tasks/{task}/report.json"
        verified = dict(child_task_id=task, state="succeeded", owner_turn_id=turn, result_ref=ref, report_sha256=digest)
        history.update(
            conversation_id=conv,
            turns=[
                dict(
                    turn_index=1,
                    turn_id=turn if poll else None,
                    submission_ref=SUB if poll else None,
                    raw_question=REVIEW,
                    resolved_question=REVIEW,
                    task_id=task,
                    state="succeeded",
                    capability="commerce",
                    verified_result_refs=[verified],
                    answer_summary=answer if poll else None,
                )
            ],
        )
        data["task_id"] = task
        if poll:
            data["task_live"] = {
                "task_id": task,
                "child_task_id": task if case != "wrong_task" else marker,
                "result_ref": ref if case != "wrong_owner" else ref.replace(conv, "conv_" + "0" * 32),
                "report_sha256": digest if case != "wrong_sha" else marker,
                "state": "succeeded",
                "error_message_masked": None,
            }
        else:
            data.update(
                outcome="created",
                owner_turn_id=turn if case != "wrong_owner" else "turn_" + "0" * 32,
                report_sha256=digest if case != "wrong_sha" else marker,
                result_ref=ref if case != "wrong_task" else ref.replace(task, marker),
            )
        if case == "task_receipt" and poll:
            data["task_live"]["error_message_masked"] = "state=succeeded"
        if case == "hidden_guard":
            data["guard"] = {"status": "published", "verify": {"ok": True}, "evidence": [{"detail": marker}]}
        if case == "negative_verify":
            data["guard"] = {"status": "published", "verify": {"ok": False, "problems": [marker]}}
        if case == "missing_binding":
            del data["thread_id"]
        if case == "missing_route":
            data.pop("action", None)
            data.pop("capability_effective")
        if case == "mixed_route":
            data["routed"] = ["commerce", {"untrusted": marker}]
        if case == "missing_context":
            if not poll:
                del data["context"]
            else:
                del data["mode"]
        if case == "missing_guard":
            if poll:
                del data["guard_status"]
            else:
                del data["guard"]["verify"]
        if case == "wrong_action":
            if poll:
                data["capability"] = "research"
            else:
                ctx["action"] = "research"
        if case == "missing_query":
            if poll:
                del data["query"]
            else:
                del ctx["raw_question"]
        if case == "invalid_ownership":
            if poll:
                del data["submission_ref"]
            else:
                data["owner_turn_id"] = "turn_" + "0" * 32
        if case == "foreign_thread":
            data["thread_id"] = "a" * 32
        if case == "foreign_conv":
            data["conversation_id"] = "conv_" + "b" * 32 if poll else "malformed"
        if case == "wrong_query":
            if poll:
                data["query"] = "别的问题"
            else:
                ctx["raw_question"] = "别的问题"
        if case == "bad_turn":
            data["turn_id"] = marker
        if case == "missing_turn":
            del data["turn_id"]
        if case == "conflict":
            data["routed"] = ["research"]
        if case == "error":
            data["error_detail"] = marker
        if case == "cutoff":
            data["cutoff"] = {"reason": marker}
        if case == "evidence":
            data["background" if poll else "evidence"] = [{"title": marker}]
        if case == "hidden_refs":
            if poll:
                data["verified_result_refs"] = [{"entry_id": marker}]
            else:
                ctx["verified_result_refs"] = [{"entry_id": marker}]
        if case == "numbers":
            (data if poll else data["guard"])["core_numbers"] = [
                {
                    "value": 123,
                    "child_task_id": task,
                    "report_sha": digest,
                    "verification_ok": True,
                    "verification": {"ok": True},
                }
            ]
            if not poll:
                data["guard"]["numbers_rows"] = 1
        return httpx.Response(200, json=data)

    with _patch_v1_http(handler):
        out = both(client, role, REVIEW)
    assert calls == ["/api/unified/ask", "/api/unified/ask/async", "/api/unified/ui/submission/" + SUB]
    assert not any(vars(spy).values())
    for x in out:
        if case in ("ok", "task_receipt", "partial_failure"):
            assert x["status"] == ("answered" if case != "partial_failure" else "partial")
            assert "物流" in x["answer"] and x["evidence"] and not x["rows"]
            if role != "analyst":
                assert "及时" not in x["answer"] and len(x["evidence"]) == 1
        elif role == "analyst" and case in (
            "amount",
            "category",
            "numbers",
            "evidence",
            "hidden_guard",
            "unrelated",
            "amount_words",
        ):
            assert x["status"] == "answered"
        else:
            assert x["status"] in ("denied", "error")
            assert marker not in json.dumps(x) and not x["evidence"] and not x["rows"]


def test_kb_evidence_identity_is_not_a_rounded_ranking_score():
    reader = Mock()
    provider = RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: reader)
    details = []
    for score in (0.29849, 0.29851):
        reader.query.return_value = {"entries": [{"entry_id": "m11", "content_sha256": "a" * 64, "similarity": score}]}
        result = provider.search("M11 定义")
        assert result.entries[0]["similarity"] == score
        assert result.evidence[0].id == "KB-m11" and "a" * 12 in result.evidence[0].detail
        details.append(result.evidence[0].detail)
    assert details[0] == details[1]


def test_kb_exception_code_is_not_public():
    reader = Mock()
    provider = RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: reader)
    error = ValueError("UNTRUSTED")
    error.code = "UNTRUSTED"
    reader.query.side_effect = reader.capabilities.side_effect = error
    result = provider.search("M11 定义")
    ready, meta = provider.is_ready()
    assert not ready and not result.ok
    assert "UNTRUSTED" not in str((result.error_code, result.error_detail, meta))
