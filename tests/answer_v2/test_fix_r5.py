"""Native task attribution, request scope, metric phrasing and signed concept projection."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import pytest

from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.answer_v2.providers.v1_delegate import HttpLoopbackV1Delegate, InProcessV1Delegate
from tests.answer_v2 import test_fix_r4_native as fixtures
from tests.answer_v2.test_fix_r1_review import _principal
from tests.answer_v2.test_fix_r2 import REVIEW, both
from tests.answer_v2.test_fix_r4_native import UNCHANGED, api_pair, args

native = fixtures.native
stack = fixtures.stack


def reject(result):
    assert not result.ok and not result.v1_answer and not result.core_numbers
    assert not result.to_evidence_items() and "PRIVATE_SENTINEL" not in repr(result)


@pytest.mark.parametrize("first", ["async", "sync"])
def test_rewrite_does_not_claim_original(native, first):
    req = args() | {"query": REVIEW}
    for channel in [first, "sync", "async", "sync"]:
        result = getattr(native.backend, "delegate_" + channel)(**req)
        if channel == "sync":
            assert result.ok and result.core_numbers
        else:
            reject(result)
    assert len(native.reports) == 2


@pytest.mark.parametrize("first", ["async", "sync"])
def test_no_cold_reuse_or_scope_change(native, first):
    req = args() | {"principal": _principal("ops")}
    assert getattr(native.backend, "delegate_" + first)(**req).ok
    fresh = HttpLoopbackV1Delegate("http://127.0.0.1:1")
    for backend in (fresh, native.backend):
        for channel in ("async", "sync"):
            call = getattr(backend, "delegate_" + channel)
            if backend is fresh:
                reject(call(**req))
                continue
            before = len(native.calls)
            for change in (
                dict(subject_id="two"),
                dict(auth_mode="hmac_token"),
                dict(role="manager"),
                dict(allowed_categories=frozenset({"housewares"})),
            ):
                reject(call(**(req | {"principal": replace(req["principal"], **change)})))
            assert len(native.calls) == before
            reject(call(**(req | {"capability": "commerce"})))
            assert call(**req).ok
    assert len(native.reports) == 1


@pytest.mark.parametrize("first", ["sync", "async"])
def test_same_thread_creation_is_serialized(native, first):
    entered, release = Event(), Event()
    req = args()

    def pause(_):
        entered.set()
        assert release.wait(10)

    native.mutate = pause
    with ThreadPoolExecutor(2) as executor:
        creator = executor.submit(getattr(native.backend, "delegate_" + first), **req)
        assert entered.wait(10)
        other = "sync" if first == "async" else "async"
        repeat = executor.submit(getattr(native.backend, "delegate_" + other), **req)
        release.set()
        assert creator.result().ok and repeat.result().ok
    assert len(native.reports) == 1


def test_swapped_native_child_is_not_published(native):
    native.backend.qualitative_capability = True
    thread = uuid4().hex
    native.amounts = {UNCHANGED: "31.87", "用户评价原文": "52.39"}
    for question, expected in native.amounts.items():
        pair = api_pair(native.client, "analyst", question, thread)
        assert all(x["status"] == "answered" and expected in x["answer"] for x in pair)
    a, _, sync, poll = deepcopy(native.receipts)
    assert a["conversation_id"] == sync["conversation_id"] and a["task_id"] != sync["task_id"]

    def swap(data):
        source = poll if "submission_ref" in data else sync
        for key in (
            "task_id",
            "task_live",
            "result_ref",
            "owner_turn_id",
            "report_sha256",
            "guard",
            "core_numbers",
            "answer_summary",
            "answer",
        ):
            if key in source:
                data[key] = source[key]

    native.mutate = swap
    for item in api_pair(native.client, "analyst", UNCHANGED, thread):
        assert item["status"] == "error" and not item["evidence"] and not item["rows"]
        assert "52.39" not in json.dumps(item) and "31.87" not in json.dumps(item)
    native.mutate = None
    assert all(
        "31.87" in x["answer"] and "52.39" not in x["answer"]
        for x in api_pair(native.client, "analyst", UNCHANGED, thread)
    )
    assert len(native.reports) == 2


@pytest.mark.parametrize("channel", ["sync", "async"])
@pytest.mark.parametrize("case", ["remove", "outcome", "history", "ambiguous", "digest", "owner", "error", "numbers"])
def test_untrusted_initial_receipt(native, case, channel):
    def mutate(data):
        if case == "remove":
            for key in ("task_id", "task_live", "result_ref", "owner_turn_id", "report_sha256"):
                data.pop(key, None)
        if case == "outcome":
            data["outcome"] = "dedup_existing"
        if case == "owner":
            if channel == "sync":
                data.pop("owner_turn_id")
            else:
                data["owner_turn_id"] = "turn_" + "0" * 32
        if case == "digest":
            data.get("task_live", data)["report_sha256"] = "a" * 64
        if case == "error":
            data["error_message_masked"] = "PRIVATE_SENTINEL"
        if case == "numbers":
            data.get("guard", data)["core_numbers"][0]["child_task_id"] = "ct_" + "0" * 16

    def history(data):
        row = data["turns"][-1]
        if case == "history":
            row["resolved_question"] = "PRIVATE_SENTINEL"
        if case == "ambiguous":
            data["turns"].append(row)

    native.mutate, native.change_history = mutate, history
    req = args()
    reject(getattr(native.backend, "delegate_" + channel)(**req))
    native.mutate = native.change_history = None
    reject(native.backend.delegate_async(**req))
    assert native.backend.delegate_sync(**args()).ok


def test_result_scope_change(stack, monkeypatch):
    client, spy = stack
    auth = client.app.state.v2_async_adapter.auth_provider
    headers = {"X-Demo-Role": "ops"}
    resp = client.post("/api/v2/ask/async", headers=headers, json={"query": UNCHANGED, "thread_id": uuid4().hex})
    url = "/api/v2/result/" + resp.json()["submission_id"]
    original = auth.authenticate
    for change in (dict(auth_mode="hmac_token"), dict(allowed_categories=frozenset({"housewares"}))):

        def changed(*a, change=change, **kw):
            result = original(*a, **kw)
            return replace(result, principal=replace(result.principal, **change))

        monkeypatch.setattr(auth, "authenticate", changed)
        denied = client.get(url, headers=headers)
        assert denied.status_code == 403 and not denied.json()["evidence"] and not denied.json()["rows"]
    monkeypatch.setattr(auth, "authenticate", original)
    assert client.get(url, headers=headers).status_code == 200


@pytest.mark.parametrize("label,code", [("订单数", "M02"), ("销售额", "M01"), (" M02 ", "M02")])
def test_quantity_word_order(stack, label, code):
    client, spy = stack
    for suffix in ("有多少？", "是多少呢？"):
        both(client, "analyst", "2018年7月" + label + suffix)
    assert [p["metric_code"] for p in spy.doris_plans] == [code] * 4
    spy.reset()
    both(client, "analyst", "2018年7月火星用品" + label + "有多少？")
    assert not any(vars(spy).values())


@pytest.mark.parametrize(
    "question", ["请解释 M11 品类销售贡献的定义和计算口径。", "M11 计算口径是什么？", "M11 口径是什么？"]
)
def test_signed_m11_projection(stack, question):
    client, spy = stack
    path = (
        Path(__file__).resolve().parents[2]
        / "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/entries.json"
    )
    entries = json.loads(path.read_text(encoding="utf-8-sig"))
    reader = Mock()
    adapter = RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: reader)
    client.app.state.v2_engine.ragflow_adapter = adapter

    def metric(code):
        entry = next(row for row in entries if row.get("code") == code)
        return dict(entry, text=entry["body"])

    other, target = metric("M05"), metric("M11")
    reader.query.return_value = {"entries": [other, target], "provenance": {"kb_version": "commerce-kb-514-v1"}}
    for item in both(client, "ops", question):
        assert item["status"] == "answered" and not item["rows"] and len(item["evidence"]) == 1
        assert "类别商品金额 / 全平台商品金额" in item["answer"] and "同月全品类" in item["answer"]
        assert target["content_sha256"][:12] in item["evidence"][0]["detail"]
        assert all(label not in json.dumps(item) for label in ("UNKNOWN", "pc_gamer", "M05"))
    for bad in ([other], [dict(target, text=target["text"] + "PRIVATE_SENTINEL")]):
        reader.query.return_value["entries"] = bad
        for item in both(client, "ops", question):
            assert item["status"] == "fallback" and not item["evidence"] and not item["rows"]
    assert not any(vars(spy).values())


def test_native_failure_is_masked(native, monkeypatch):
    def fail(space, task, question):
        assert space.tasks.transition(task, "running")
        assert space.tasks.transition(task, "failed", error=dict(code="FAILED", message_masked="PRIVATE_SENTINEL"))

    monkeypatch.setattr(native.runtime.dispatcher, "enqueue", fail)
    for call in (native.backend.delegate_sync, native.backend.delegate_async):
        reject(call(**args()))
    assert native.receipts[0]["state"] == native.receipts[1]["turn_state"] == "failed"


def test_direct_runtime_obeys_same_binding(native):
    req = args()
    backend = InProcessV1Delegate(native.runtime, enable_l3_llm=False)
    first = backend.delegate_async(**req)
    assert first.ok and first.valid_receipt() and first.core_numbers
    assert backend.delegate_sync(**req).core_numbers == first.core_numbers
    reject(backend.delegate_async(**(req | {"query": REVIEW})))
    reject(backend.delegate_sync(**(req | {"principal": _principal("manager")})))
    reject(InProcessV1Delegate(native.runtime, enable_l3_llm=False).delegate_async(**req))
    assert len(native.reports) == 1


@pytest.mark.parametrize("channel", ["sync", "async"])
def test_conflicting_history_cannot_reassign_known_task(native, channel):
    req = args()
    call = getattr(native.backend, "delegate_" + channel)
    assert call(**req).ok
    other = req | {"query": "用户评价原文"}
    assert call(**other).ok
    b = deepcopy(native.receipts[-1])
    meta = b.get("task_live", b)
    owner = b["turn_id"]

    def swap(data):
        for key in ("task_id", "task_live", "result_ref", "owner_turn_id", "report_sha256", "guard", "core_numbers"):
            if key in b:
                data[key] = b[key]

    def forge_history(history):
        row = history["turns"][-1]
        row["task_id"] = b["task_id"]
        row["verified_result_refs"][0].update(
            child_task_id=b["task_id"],
            owner_turn_id=owner,
            result_ref=meta["result_ref"],
            report_sha256=meta["report_sha256"],
        )

    native.mutate, native.change_history = swap, forge_history
    reject(call(**req))
    native.mutate = native.change_history = None
    assert call(**req).ok and call(**other).ok
