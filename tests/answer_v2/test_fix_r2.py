"""C1 R2 contract replay. No external transports or credentials required."""

import json
from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from services.answer_v2.engine import AnswerV2Engine
from services.answer_v2.models import ResultRow
from services.answer_v2.permissions import extract_real_categories_from_query
from services.answer_v2.providers.v1_delegate import HttpLoopbackV1Delegate
from tests.answer_v2.test_fix_r1_review import (
    _async_terminal,
    _engine,
    _execute,
    _patch_v1_http,
    _principal,
    _with_v1_envelope,
    _wres,
)
from tests.answer_v2.test_stage_c1_real_adapters import _build_spy_stack, _SpyTracker

SUB = "sub_" + "ef09" * 6
TURN = "turn_" + "9ac0" * 8
REVIEW = "评论里买家吐槽什么？"
SAFE = "买家评论摘要：物流及时，包装完好。"


@pytest.fixture
def stack(tmp_path):
    spy = _SpyTracker()
    app, _ = _build_spy_stack(str(tmp_path), spy)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, spy


def both(client, role, q):
    sync = client.post("/api/v2/ask", headers={"X-Demo-Role": role}, json={"query": q, "thread_id": uuid4().hex})
    async_data = _async_terminal(client, role, q, uuid4().hex)
    assert sync.status_code == 200
    return sync.json(), async_data


@pytest.mark.parametrize("role", ["ops", "manager", "analyst"])
@pytest.mark.parametrize(
    "case,expected",
    [
        ("ok", "answered"),
        ("partial_failure", "partial"),
        ("error_detail", "error"),
        ("error_code", "error"),
        ("nonobject", "error"),
        ("bad_answer", "error"),
        ("failed", "error"),
        ("contradiction", "error"),
        ("unknown_guard", "error"),
        ("bad_state", "error"),
        ("empty", "error"),
        ("failed_guard", "error"),
        ("art", "denied"),
        ("toys", "denied"),
        ("amount", "denied"),
        ("route", "denied"),
        ("ref", "denied"),
        ("numbers", "denied"),
        ("invalid_id", "error"),
        ("hidden_evidence", "denied"),
        ("verify_failed", "error"),
    ],
)
def test_http_contract(stack, role, case, expected):
    client, spy = stack
    client.app.state.v2_engine.v1_backend = HttpLoopbackV1Delegate("http://127.0.0.1:1")
    marker = "UNTRUSTED"

    def handle(request):
        if case == "nonobject":
            return httpx.Response(200, json=[])
        if request.url.path.endswith("/async"):
            return httpx.Response(200, json={"submission_ref": SUB, "status": "accepted"})
        polling = request.method == "GET"
        state = "failed" if case in {"failed", "error_code"} else "succeeded"
        guard = {
            "partial_failure": "partial_failure",
            "unknown_guard": marker,
            "failed_guard": "verification_failed",
        }.get(case, "published")
        answer = {
            "art": "art 销售额为 13579",
            "toys": "toys 销售额为 13579",
            "amount": "营业金额为一万三千元",
            "empty": "",
            "bad_answer": {"text": marker},
        }.get(case, SAFE)
        if case == "bad_state":
            state = marker
        data = (
            {
                "status": "resolved",
                "turn_state": state,
                "guard_status": guard,
                "answer_summary": answer,
                "submission_ref": SUB,
            }
            if polling
            else {"turn_id": TURN, "state": state, "guard": {"status": guard}, "answer": answer, "routed": ["reviews"]}
        )
        if case == "error_detail":
            data = {"status": "error", "error_detail": marker, "answer": ""}
        if case == "error_code":
            data["error"] = {"code": marker}
        if case == "contradiction":
            data["error_code"] = marker
        if case == "route":
            data["routed"] = ["art"]
        if case == "ref":
            data["verified_result_refs"] = [{"entry_id": "toys", "report_sha256": marker}]
        if case == "numbers":
            if polling:
                data["core_numbers"] = [{"value": 13579}]
            else:
                data["guard"] = {"status": "published", "core_numbers": [{"value": 13579}]}
        if case == "hidden_evidence":
            data["background" if polling else "evidence"] = [{"detail": marker}]
        if case == "verify_failed":
            data["guard"] = {"status": "published", "verify": {"ok": False, "problems": [marker]}}
        if case == "invalid_id" and not polling:
            data["turn_id"] = "turn_" + marker
        return httpx.Response(200, json=data)

    with _patch_v1_http(_with_v1_envelope(handle)):
        responses = both(client, role, REVIEW)
    if expected == "denied" and role == "analyst":
        expected = "answered"
    for index, out in enumerate(responses):
        if case == "invalid_id" and index:
            assert out["status"] == "answered"
            continue
        assert out["status"] == expected
        if role != "analyst" or expected == "error":
            assert marker not in json.dumps(out)
        if expected in ("answered", "partial"):
            assert out["evidence"] and out["answer"]
            if role != "analyst":
                assert "评论" in out["answer"]
        else:
            assert not out["rows"] and not out["evidence"] and "13579" not in json.dumps(out)


@pytest.mark.parametrize(
    "q",
    [
        "2018年7月 art 销售额",
        "M11 housewares 和 art",
        "M11 housewares 和 nosuch",
        REVIEW + "art 的评价如何",
        REVIEW + "music 的评价如何",
        REVIEW + "books_technical 的评价如何",
        REVIEW + "unknownword 的评价如何",
        "2018年7月 M11 UNKNOWN",
        "M11 housewares 和 未知品类",
    ],
)
@pytest.mark.parametrize("role", ["ops", "manager"])
def test_scope_denies_before_any_provider(stack, q, role):
    client, spy = stack
    out = both(client, role, q)
    assert not any(vars(spy).values())
    assert all(x["status"] == "denied" and not x["rows"] and not x["evidence"] for x in out)


@pytest.mark.parametrize(
    "q,code,cats",
    [
        ("2018年7月 M11 art", "M11", ["art"]),
        ("M11 UNKNOWN", "M11", ["UNKNOWN"]),
        ("M11 category=ART,housewares", "M11", ["art", "housewares"]),
        ("M11 housewares 和 art", "M11", ["housewares", "art"]),
        ("按省份统计2018年7月 M01", None, []),
        ("按城市看销售额", None, []),
        ("2018年7月销售额和订单数", None, []),
        ("不要订单数，只看2018年7月销售额", "M01", []),
        ("不要销售额，查订单数", "M02", []),
        ("2018年7月 M02 和销售额", None, []),
        ("2018年7月销售额环比", "M10", []),
        ("M11 housewares 和 mystery", None, []),
        ("M11 category=", None, []),
        ("M11 火星用品", None, []),
        ("2018年13月 M01", None, []),
        ("2018年7月到5月 M11", None, []),
        ("2018年5月和7月 M11", None, []),
    ],
)
def test_selection(stack, q, code, cats):
    client, spy = stack
    out = both(client, "analyst", q)
    if code:
        assert [(p["metric_code"], p["params"].get("category")) for p in spy.doris_plans] == [
            (code, c) for c in (cats or [None])
        ] * 2
    else:
        assert not any(vars(spy).values())
        assert all(x["status"] == "clarify" and x["gaps"] for x in out)


def test_short_words():
    for slug in ("art", "music", "flowers", "la_cuisine", "security_and_services", "party_supplies", "auto"):
        assert extract_real_categories_from_query(f"查询{slug.upper()}销售额") == [slug]
    assert "art" not in extract_real_categories_from_query("smart party_supplies cartoon")


@pytest.mark.parametrize("code,field", [("M11", "share"), ("M10", "mom_pct")])
def test_amount_ratio_period(tmp_path, code, field):
    raw = [
        {"category": "housewares", "ym": f"2018-0{i}", "amount": "234.56", field: rate}
        for i, rate in zip((5, 6, 7), (0.0123456789, -0.2, None), strict=True)
    ]
    w = _wres(code, raw, "share_of_month_category_amount" if code == "M11" else "mom_pct_or_null")
    w.window["start"] = "2018-05-01"
    _status, out, _audit = _execute(
        _engine(tmp_path, warehouse=Mock(query_metric=Mock(return_value=w))), "analyst", f"2018年5月到7月 {code}"
    )
    assert "单位=BRL" in out["scope"] and "1.23%" in out["answer"]
    assert [(row["period"], row["after"], row[field]) for row in out["rows"]] == [
        (r["ym"], 234.56, r[field]) for r in raw
    ]
    assert out["status"] == "partial"
    if code == "M11":
        rows, _ = AnswerV2Engine._format_real_doris_output(_principal("ops"), w)
        assert all("share" not in row.to_dict() for row in rows)


def test_m18_month_and_payment():
    raw = [
        {"month_start": m, "payment_type": p, "value": 0.12345678}
        for m in ("2018-06-01", "2018-07-01")
        for p in ("boleto", "credit_card")
    ]
    rows, _ = AnswerV2Engine._format_real_doris_output(_principal("manager"), _wres("M18", raw, "ratio"))
    assert len({(r.to_dict()["period"], r.category) for r in rows}) == 4


def test_precision():
    assert ResultRow("TOTAL", after=0.123456789).to_dict()["after"] == 0.123456789


def test_m19_unrelated_error(tmp_path):
    w = _wres("M19", [])
    w = replace(w, ok=False, refused_code="TIMEOUT")
    _, out, _ = _execute(
        _engine(tmp_path, warehouse=Mock(query_metric=Mock(return_value=w))), "analyst", "2018年7月 M19"
    )
    assert out["status"] == "error" and "ready_missing" not in json.dumps(out)


def test_all_signed_categories_and_aliases():
    import re
    from pathlib import Path

    from services.answer_v2.permissions import CN_CATEGORY_ALIASES, KNOWN_OLIST_CATEGORIES

    fixture = Path(__file__).resolve().parents[2] / "docs/implementation/DV-02/revision2/reconciliation.json"
    catalog = set(re.findall(r'"20\d\d-\d\d",\s*"([a-zA-Z][a-z_0-9A-Z]+)"', fixture.read_text("utf-8-sig")))
    assert len(catalog) == 74 and KNOWN_OLIST_CATEGORIES == catalog
    for slug in catalog:
        assert extract_real_categories_from_query(f"2018年7月 M11 {slug.upper()}") == [slug]
    for cn, slug in CN_CATEGORY_ALIASES.items():
        assert slug in catalog
        assert extract_real_categories_from_query(f"查询{cn}销售额") == [slug]


def test_zero_calls_entire_matrix(stack):
    client, spy = stack
    queries = [("ops", f"2018年7月 M{i:02}") for i in range(1, 21) if i != 11]
    queries.extend(
        [
            ("manager", "M11"),
            ("ops", "其他品类"),
            ("ops", "反推全站总额"),
            ("ops", "housewares 占比"),
            ("ops", "帮我瞅瞅最近经营咋样"),
        ]
    )
    for role in ["ops", "manager"]:
        for q in (
            REVIEW + "火星牌怎么样",
            REVIEW + "2018年7月实际反馈是多少？",
            "M11 housewares,books_technical",
            "M11 art",
            "art 的评价如何",
        ):
            queries.append((role, q))
    for role, q in queries:
        out = both(client, role, q)
        assert not any(vars(spy).values()), q
        assert all(item["status"] == "denied" and not item["rows"] and not item["evidence"] for item in out), q


@pytest.mark.parametrize(
    "q",
    [
        "2018-07-15 M01",
        "2018年7月 M11 housewares,category",
        "2018年7月 M11 和全站销售额",
        "M11 category=art-music",
        "2018年7月 M11 123",
        "M11 请查火星用品的定义及2018年7月实际金额",
    ],
)
def test_ambiguous_scope_never_expands(stack, q):
    client, spy = stack
    assert all(result["status"] == "clarify" for result in both(client, "analyst", q))
    assert not any(vars(spy).values())


@pytest.mark.parametrize(
    "case", ["missing_status", "different_ref", "invalid_sub", "failed_accept", "non_object_poll", "truncated"]
)
def test_poll_contract(stack, case):
    client, _ = stack
    client.app.state.v2_engine.v1_backend = HttpLoopbackV1Delegate("http://127.0.0.1:1")
    polls = []

    def handle(request):
        if request.method == "POST":
            return httpx.Response(
                200,
                json={"submission_ref": "../invalid" if case == "invalid_sub" else SUB, "ok": case != "failed_accept"},
            )
        polls.append(request.url.path)
        data = {
            "status": "resolved",
            "submission_ref": SUB,
            "turn_state": "succeeded",
            "guard_status": "published",
            "answer_summary": SAFE,
        }
        if case == "missing_status":
            del data["status"]
        if case == "different_ref":
            data["submission_ref"] = "sub_" + "0" * 24
        if case == "truncated":
            data["answer_summary"] = "评" * 400
        return httpx.Response(200, json=[] if case == "non_object_poll" else data)

    with _patch_v1_http(_with_v1_envelope(handle)):
        out = _async_terminal(client, "analyst", REVIEW, uuid4().hex)
    if case == "truncated":
        assert out["status"] == "partial" and len(out["answer"]) == 400 and out["gaps"]
    else:
        assert out["status"] == "error" and not out["rows"] and not out["evidence"]
    if case in ("failed_accept", "invalid_sub"):
        assert not polls


@pytest.mark.parametrize(
    "q",
    [
        "2018年5月到7月 M15",
        "2018年5月到7月 M16",
        "2018年按月看 M16",
        "2018年7月 M11 housewares 不要 art",
        "M11 category=art,",
        "2018年7月 M01 和 M11",
    ],
)
def test_incomplete_or_unsupported_group(stack, q):
    client, spy = stack
    assert all(out["status"] == "clarify" for out in both(client, "analyst", q))
    assert not any(vars(spy).values())


def test_model_cannot_replace_user_scope(tmp_path):
    from services.answer_v2.nlu_llm import NluLlmSlotResult

    for attrs in (dict(categories=("toys",)), dict(start="2017-01-01", end="2017-02-01")):
        result = NluLlmSlotResult(ok=True, used_llm=True, intent_type="warehouse_metric", metric_code="M11", **attrs)
        nlu = Mock(enabled=True, classify=Mock(return_value=result))
        _, out, audit = _execute(_engine(tmp_path, nlu=nlu), "analyst", "2018年7月 art 和 music 表现怎样")
        assert out["status"] == "clarify" and not audit["doris_called"]
        assert audit["llm_nlu_called"]
