"""Replay native report receipts and released KB chunks without external I/O."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter
from services.answer_v2.providers.v1_delegate import InProcessV1Delegate
from services.commerce_bundle_runtime import KB514_NAMESPACE_DIR
from services.commerce_knowledge_v2 import CommerceKnowledgeV2
from tests.answer_v2 import test_fix_r4_native as fixtures
from tests.answer_v2.test_fix_r4_native import UNCHANGED, api_pair, args

native = fixtures.native
stack = fixtures.stack
OTHER = "用户评价原文"
COUNT = "2018年7月 M02 有多少？计算口径是什么？"
CATEGORY = "2018年7月 M11 家居用品金额有多少？计算口径是什么？"


def reject(result):
    assert not result.ok and not result.v1_answer and not result.core_numbers
    assert not result.to_evidence_items() and "PRIVATE_SENTINEL" not in repr(result)


def test_only_body_swapped(native):
    native.backend.qualitative_capability = True
    native.amounts = {UNCHANGED: "43.21", OTHER: "65.43"}
    thread = uuid4().hex

    def ask(q):
        return api_pair(native.client, "analyst", q, thread)

    for q, own in native.amounts.items():
        for item in ask(q):
            assert item["status"] == "answered" and own in item["answer"] and own in str(item["evidence"])
    a, _, b, bp = native.receipts

    def swap(data):
        assert data["task_id"] == a["task_id"] != b["task_id"]
        assert "43.21" in str(data.get("guard", data)["core_numbers"])
        if "submission_ref" in data:
            data["answer_summary"] = bp["answer_summary"]
        else:
            data["answer"] = b["answer"]

    native.mutate = swap
    for item in ask(UNCHANGED):
        assert item["status"] == "error" and not item["rows"] and not item["evidence"]
        assert "65.43" not in str(item)
    native.mutate = None
    assert all("43.21" in x["answer"] and "65.43" not in str(x) for x in ask(UNCHANGED))


@pytest.mark.parametrize("first", ["async", "sync"])
@pytest.mark.parametrize("case", ["append", "same_value", "forged_rows", "no_rows", "missing_report", "bad_report"])
def test_native_delivery_requires_bound_output(native, first, case):
    req = args()
    creator = getattr(native.backend, "delegate_" + first)
    assert creator(**req).ok
    path = (
        native.runtime.root
        / native.receipts[0]["conversation_id"]
        / "tasks"
        / native.receipts[0]["task_id"]
        / "report.json"
    )
    assert path.is_relative_to(native.runtime.root)
    original = path.read_bytes()
    if case == "missing_report":
        path.unlink()
    elif case == "bad_report":
        path.write_bytes(original.replace(b"123.45", b"987.65"))

    def tamper(data):
        field = "answer_summary" if "submission_ref" in data else "answer"
        guard = data.get("guard", data)
        if case == "append":
            data[field] += " PRIVATE_SENTINEL"
        elif case == "same_value":
            data[field] = data[field].replace("商品销售额", "PRIVATE_SENTINEL")
        elif case == "forged_rows":
            data[field] = data[field].replace("123.45", "987.65")
            for number in guard["core_numbers"]:
                number["value"] = "987.65"
                if "verification" in number:
                    number["verification"]["located_value"] = "987.65"
        elif case == "no_rows":
            guard.update(core_numbers=[], numbers_rows=0)
            data[field] = "PRIVATE_SENTINEL"

    def echo(history):
        row = history["turns"][-1]
        if row.get("submission_ref"):
            row["answer_summary"] = native.receipts[-1]["answer_summary"]

    native.mutate, native.change_history = tamper, echo
    for call in (native.backend.delegate_sync, native.backend.delegate_async):
        reject(call(**req))
    native.mutate = native.change_history = None
    if case in {"missing_report", "bad_report"}:
        path.write_bytes(original)
    assert "123.45" in creator(**req).v1_answer
    assert len(native.reports) == 1


@pytest.mark.parametrize("channel", ["sync", "async"])
def test_native_empty_numeric_report_is_not_a_review(native, channel):
    native.numeric = False
    result = getattr(native.backend, "delegate_" + channel)(**args())
    assert native.reports[0]["review_summary"]
    reject(result)


@pytest.fixture
def signed(stack):
    client, spy = stack
    transport = SimpleNamespace(order=[], calls=[])
    kb = CommerceKnowledgeV2(KB514_NAMESPACE_DIR, rf=transport)
    index = {item["code"]: item for item in kb.state["entries"] if item.get("code")}
    chunks_path = (
        Path(__file__).resolve().parents[2]
        / "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/chunks.json"
    )
    chunks = {item["entry_id"]: item["content"] for item in json.loads(chunks_path.read_text("utf-8-sig"))}

    def retrieve(**kw):
        transport.calls.append(kw["question"])
        if transport.order is None:
            raise TimeoutError("PRIVATE_SENTINEL")
        found = []
        for code in transport.order:
            entry = index[code]["entry_id"]
            binding = kb.state["bindings"][entry]
            assert binding["doc_id"] in kw["document_ids"]
            found.append(
                SimpleNamespace(
                    document_id=binding["doc_id"], id=binding["chunk_id"], content=chunks[entry], similarity=0.6
                )
            )
        return found

    transport.retrieve = retrieve
    client.app.state.v2_engine.ragflow_adapter = RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: kb)
    return client, spy, transport, index


@pytest.mark.parametrize("role", ["analyst", "manager"])
@pytest.mark.parametrize(
    "question", [COUNT, "2018年7月订单数有多少？计算口径是什么？", "M02 计算口径是什么？2018年7月有多少单？"]
)
@pytest.mark.parametrize("order", [["M05", "M02"], ["M02", "M05"]])
def test_hybrid_matches_one_metric(signed, role, question, order):
    client, spy, rf, index = signed
    rf.order = order
    for item in api_pair(client, role, question, uuid4().hex):
        assert item["status"] == "answered" and len(item["rows"]) == 1
        assert "COUNT(order_id)" in item["answer"] and "M05" not in str(item)
        kb = [ev for ev in item["evidence"] if ev["id"].startswith("KB-")]
        assert len(kb) == 1 and index["M02"]["content_sha256"][:12] in kb[0]["detail"]
        assert "metric=M02" in kb[0]["detail"] and "COUNT(order_id)" in kb[0]["detail"]
    assert [p["metric_code"] for p in spy.doris_plans] == ["M02", "M02"] and len(rf.calls) == 2


@pytest.mark.parametrize("question", [CATEGORY, "2018年7月 M11 家居用品金额是多少？解释一下口径是什么？"])
@pytest.mark.parametrize("order", [["M05", "M11"], ["M11"]])
def test_ops_amount_and_definition(signed, question, order):
    client, spy, rf, index = signed
    rf.order = order
    for item in api_pair(client, "ops", question, uuid4().hex):
        assert item["status"] == "answered" and len(item["rows"]) == 1
        assert item["rows"][0]["after"] == 62583.30
        assert "明细" in item["answer"] and "购买" in item["answer"]
        assert index["M11"]["content_sha256"][:12] in str(item["evidence"])
        for forbidden in (
            "份额",
            "占比",
            "share",
            "分母",
            "month_total",
            "全平台",
            "UNKNOWN",
            "M05",
            "867953",
            "0.072104",
            "denominator",
            "pc_gamer",
            "health_beauty",
        ):
            assert forbidden not in str(item)
    assert [p["params"]["category"] for p in spy.doris_plans] == ["housewares"] * 2


@pytest.mark.parametrize("order", [None, [], ["M05"]])
@pytest.mark.parametrize("role,question", [("ops", CATEGORY), ("analyst", COUNT)])
def test_gap_preserves_only_authorized_rows(signed, order, role, question):
    client, _, rf, _ = signed
    rf.order = order
    for item in api_pair(client, role, question, uuid4().hex):
        assert item["status"] == "partial" and len(item["rows"]) == 1 and item["gaps"]
        assert "口径" in str(item["gaps"])
        assert all("KB-" not in ev["id"] for ev in item["evidence"])
        assert all(bad not in str(item) for bad in ("M05", "PRIVATE_SENTINEL", "867953", "month_total"))


@pytest.mark.parametrize(
    "role,question",
    [
        ("ops", COUNT),
        ("manager", CATEGORY),
        ("ops", CATEGORY.replace("家居用品", "火星用品")),
        ("ops", CATEGORY.replace("家居用品", "家居用品和火星用品")),
        ("ops", CATEGORY.replace("家居用品", "art")),
        ("ops", CATEGORY.replace("家居用品", "")),
        ("ops", CATEGORY.replace("金额", "占比")),
        ("analyst", COUNT.replace("计算口径", "M05 计算口径")),
        ("analyst", COUNT.replace("M02", "M02 和 M05")),
    ],
)
def test_hybrid_denial_never_calls_providers(signed, role, question):
    client, spy, rf, _ = signed
    for item in api_pair(client, role, question, uuid4().hex):
        assert item["status"] in ("clarify", "denied") and not item["evidence"] and not item["rows"]
    assert not any(vars(spy).values()) and not rf.calls


def test_singles_do_not_borrow_the_other_metric(signed):
    client, spy, rf, _ = signed
    rf.order = ["M02", "M05"]
    for item in api_pair(client, "analyst", "M05 计算口径是什么？", uuid4().hex):
        assert item["status"] == "answered" and not item["rows"]
        assert "payment_value" in item["answer"] and "M02" not in str(item)
    assert not spy.doris_plans
    for item in api_pair(client, "analyst", "2018年7月 M02 有多少？", uuid4().hex):
        assert item["status"] == "answered" and item["rows"] and "KB-" not in str(item["evidence"])
    assert len(rf.calls) == 2


@pytest.mark.parametrize("first", ["sync", "async"])
def test_untrusted_creation_cannot_establish_reuse(native, first):
    req = args()

    def tamper(data):
        key = "answer_summary" if "submission_ref" in data else "answer"
        data[key] = data[key].replace("123.45", "987.65")

    native.mutate = tamper
    reject(getattr(native.backend, "delegate_" + first)(**req))
    native.mutate = None
    reject(native.backend.delegate_sync(**req))
    reject(native.backend.delegate_async(**req))
    assert len(native.reports) == 1
    assert native.backend.delegate_sync(**(req | {"query": OTHER})).ok


def test_inprocess_checks_the_same_report(native, monkeypatch):
    backend = InProcessV1Delegate(native.runtime, enable_l3_llm=False)
    req = args()
    assert backend.delegate_sync(**req).ok
    ask = native.runtime.ask

    def tamper(*args, **kwargs):
        out = ask(*args, **kwargs)
        out["answer"] = out["answer"].replace("123.45", "987.65")
        out["guard"]["core_numbers"][0]["value"] = "987.65"
        return out

    monkeypatch.setattr(native.runtime, "ask", tamper)
    reject(backend.delegate_async(**req))
    reject(backend.delegate_sync(**req))


@pytest.mark.parametrize("case", ["relabel", "redigest", "release", "evidence"])
def test_no_self_attested_definition(signed, case):
    client, _, _, index = signed
    hit = dict(index["M02"], text=index["M02"]["body"])
    prov = {"kb_version": "commerce-kb-514-v1", "release_seq": 1}
    if case == "relabel":
        hit["metric_id"] = index["M05"]["metric_id"]
    elif case == "redigest":
        hit["text"] = "PRIVATE_SENTINEL"
        hit["content_sha256"] = hashlib.sha256(hit["text"].encode()).hexdigest()
    elif case == "release":
        prov["release_seq"] += 1
    reader = SimpleNamespace(query=lambda *a, **kw: {"entries": [hit], "provenance": prov})
    adapter = RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: reader)
    result = adapter.search(COUNT)
    if case == "evidence":
        result.evidence.clear()
    client.app.state.v2_engine.ragflow_adapter = SimpleNamespace(search=lambda *a, **kw: result)
    for q, status in ((COUNT, "partial"), ("M02 计算口径是什么？", "fallback")):
        for item in api_pair(client, "analyst", q, uuid4().hex):
            assert item["status"] == status and bool(item["rows"]) == (status == "partial")
            assert "PRIVATE_SENTINEL" not in str(item) and "KB-" not in str(item["evidence"])


@pytest.mark.parametrize("order", [["M02", "M05"], ["M05", "M02"]])
def test_reverse_metric_selection(signed, order):
    client, spy, rf, index = signed
    rf.order = order
    q = "2018年7月 M05 有多少？计算口径是什么？"
    for item in api_pair(client, "analyst", q, uuid4().hex):
        assert item["status"] == "answered" and len(item["rows"]) == 1
        assert "payment_value" in item["answer"] and "M02" not in str(item)
        assert index["M05"]["content_sha256"][:12] in str(item["evidence"])
    assert [plan["metric_code"] for plan in spy.doris_plans] == ["M05"] * 2


def test_definition_timeout_has_no_business_fact(signed):
    client, spy, rf, _ = signed
    rf.order = None
    for item in api_pair(client, "ops", "请解释 M11 品类销售贡献的定义和计算口径。", uuid4().hex):
        assert item["status"] == "error" and not item["rows"] and not item["evidence"]
        assert item["gaps"] and "PRIVATE_SENTINEL" not in str(item)
    assert len(rf.calls) == 2 and not spy.doris_plans
