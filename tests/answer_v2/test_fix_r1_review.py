"""Regression cases reproduced from Stage C1 independent REVIEW.md.

These tests intentionally use isolated contracts and in-memory/fake adapters.  They
never call the live V1 service on 8774, a real database, or a real model.
"""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest import TestCase, mock

import httpx
import pytest
from fastapi.testclient import TestClient

from api.unified_v2_shadow_app import _load_validated_lineage, create_v2_shadow_app
from services.answer_v2.auth import Principal, parse_ops_allowed_categories
from services.answer_v2.engine import AnswerV2Engine
from services.answer_v2.models import ResultRow
from services.answer_v2.nlu_llm import BoundedNluLlmClient
from services.answer_v2.permissions import extract_real_categories_from_query
from services.answer_v2.providers.doris_provider import (
    MetricQueryRequest,
    RealDorisWarehouseAdapter,
    WarehouseQueryResult,
)
from services.answer_v2.providers.v1_delegate import HttpLoopbackV1Delegate, V1DelegateResult
from services.answer_v2.session_store import SessionContextStore
from tests.answer_v2.test_stage_c1_real_adapters import (
    _assert_terminal_contract,
    _build_spy_stack,
    _SpyTracker,
)

REPO = Path(__file__).resolve().parents[2]


class _NullWarehouse:
    def query_metric(self, principal: Principal, req: MetricQueryRequest) -> WarehouseQueryResult:
        raise AssertionError(f"unexpected Doris call: {principal.role} {req.metric_code}")


class _CountingV1Backend:
    is_simulated = False

    def __init__(self) -> None:
        self.sync_queries: list[str] = []
        self.async_queries: list[str] = []

    def delegate_sync(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 120.0,
        capability: str = "auto",
    ) -> V1DelegateResult:
        self.sync_queries.append(query)
        return V1DelegateResult(
            ok=True,
            mapped_unified_endpoint="/api/unified/ask",
            v1_ref="isolated-sync",
            v1_route="reviews",
            v1_answer="隔离契约中的买家评论摘要。",
            v1_state="succeeded",
            guard_status="published",
        )

    def delegate_async(
        self,
        *,
        principal: Principal,
        scoped_thread_id: str,
        query: str,
        timeout_s: float = 120.0,
        capability: str = "auto",
    ) -> V1DelegateResult:
        self.async_queries.append(query)
        return V1DelegateResult(
            ok=True,
            mapped_unified_endpoint="/api/unified/ask/async",
            v1_ref="isolated-async",
            v1_route="reviews",
            v1_answer="隔离契约中的异步买家评论摘要。",
            v1_state="succeeded",
            guard_status="published",
        )


def _principal(role: str = "ops") -> Principal:
    cats = frozenset({"bed_bath_table", "housewares"}) if role == "ops" else frozenset({"*"})
    return Principal(subject_id=f"fix-r1-{role}", role=role, allowed_categories=cats, auth_mode="dev_demo_header")


def _engine(
    tmp_path: Path,
    *,
    warehouse: Any = None,
    v1: Any = None,
    nlu: Any = None,
) -> AnswerV2Engine:
    return AnswerV2Engine(
        SessionContextStore(tmp_path / "sessions.sqlite"),
        runtime_mode="real",
        public_source="disabled",
        doris_adapter=warehouse or _NullWarehouse(),
        nlu_llm=nlu or BoundedNluLlmClient(model="glm-5.4", enabled=False),
        v1_backend=v1,
    )


def _execute(
    engine: AnswerV2Engine, role: str, query: str, channel: str = "sync"
) -> tuple[int, dict[str, Any], dict[str, Any]]:
    return engine.execute(
        principal=_principal(role),
        query=query,
        thread_id=f"fix-r1-{time.time_ns()}",
        entry_label=f"isolated:{channel}",
        entry_channel=channel,
    )


def _assert_contract(data: dict[str, Any]) -> None:
    _assert_terminal_contract(TestCase(), data)  # type: ignore[arg-type]


def _async_terminal(client: TestClient, role: str, query: str, thread_id: str) -> dict[str, Any]:
    submission = client.post(
        "/api/v2/ask/async",
        headers={"X-Demo-Role": role},
        json={"query": query, "thread_id": thread_id},
    ).json()
    submission_id = submission["submission_id"]
    for _ in range(500):
        data = client.get(
            f"/api/v2/result/{submission_id}",
            headers={"X-Demo-Role": role},
        ).json()
        if data.get("status") != "pending":
            return data
        time.sleep(0.01)
    raise AssertionError("isolated async submission did not finish")


def _patch_v1_http(handler: Any) -> Any:
    real_client = httpx.Client

    def client_factory(**kwargs: Any) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(**kwargs)

    return mock.patch("services.answer_v2.providers.v1_delegate.httpx.Client", side_effect=client_factory)


def _with_v1_envelope(handler: Any) -> Any:
    """Add the request-bound V1 envelope to older, body-only fixtures."""
    submitted: dict[str, Any] = {}

    def framed(request: httpx.Request) -> httpx.Response:
        response = handler(request)
        data = response.json()
        if not isinstance(data, dict):
            return response
        if request.method == "POST":
            submitted.update(json.loads(request.content))
        fields = {"thread_id": submitted["thread_id"], "conversation_id": "conv_" + "1" * 32}
        if request.url.path.endswith("/async"):
            fields["status"] = "accepted"
        elif request.method == "GET":
            fields.update(
                query=submitted["query"],
                mode="conversation",
                capability="auto",
                turn_id="turn_" + "2" * 32,
                submission_ref=request.url.path.split("/")[-1],
            )
            if "routed" not in data:
                fields["capability_effective"] = "reviews"
        return httpx.Response(response.status_code, json={**fields, **data})

    return framed


def _v1_payload(answer: str = "买家评论摘要：物流与商品描述基本一致。") -> dict[str, Any]:
    return {
        "turn_id": "turn_" + "ab" * 16,
        "routed": ["review_specialist"],
        "state": "succeeded",
        "guard": {"status": "published"},
        "answer": answer,
    }


def _wres(code: str, rows: list[dict[str, Any]], unit: str = "BRL") -> WarehouseQueryResult:
    return WarehouseQueryResult(
        ok=True,
        metric_code=code,
        metric_id=f"signed-{code.lower()}",
        metric_name=f"signed metric {code}",
        unit=unit,
        grain="month",
        window={"start": "2018-07-01", "end": "2018-08-01"},
        rows=rows,
        null_gaps=[],
        evidence=[],
    )


@pytest.mark.parametrize("role", ["ops", "manager"])
@pytest.mark.parametrize("channel", ["sync", "async"])
def test_v1_denied_before_delegate_has_zero_calls(tmp_path: Path, role: str, channel: str) -> None:
    backend = _CountingV1Backend()
    engine = _engine(tmp_path, v1=backend)
    for query in (
        "评论里买家吐槽什么？2018年7月实际反馈是多少？",
        "上网查最新新闻",
    ):
        code, data, audit = _execute(engine, role, query, channel)
        _assert_contract(data)
        assert code == 200
        assert data["status"] in {"denied", "fallback"}
        assert data["rows"] == []
        assert data["evidence"] == []
        assert audit["v1_delegated"] is False
    assert backend.sync_queries == []
    assert backend.async_queries == []


@pytest.mark.parametrize("role", ["ops", "manager"])
def test_v1_benign_real_delegation_remains_available(tmp_path: Path, role: str) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        return httpx.Response(200, json=_v1_payload())

    delegate = HttpLoopbackV1Delegate(base_url="http://127.0.0.1:8774")
    engine = _engine(tmp_path, v1=delegate)
    with _patch_v1_http(_with_v1_envelope(handler)):
        code, data, audit = _execute(engine, role, "评论里买家吐槽什么？")
    assert code == 200
    assert data["status"] == "answered"
    assert "买家评论摘要" in data["answer"]
    assert audit["v1_delegated"] is True
    assert calls == ["POST /api/unified/ask"]


@pytest.mark.parametrize(
    ("payload", "error_code"),
    [
        ({"routed": ["reviews"], "state": "failed", "guard": {"status": "failed"}, "answer": ""}, "V1_FAILED"),
        (
            {"routed": ["reviews"], "state": "succeeded", "guard": {"status": "verification_failed"}, "answer": "text"},
            "VERIFICATION_FAILED",
        ),
        (
            {"routed": ["reviews"], "state": "succeeded", "guard": {"status": "published"}, "answer": ""},
            "V1_EMPTY_ANSWER",
        ),
        ({"routed": ["reviews"], "answer": "transport only"}, "V1_BUSINESS_STATE_UNVERIFIED"),
    ],
)
def test_v1_http_200_failure_never_becomes_success(
    tmp_path: Path,
    payload: dict[str, Any],
    error_code: str,
) -> None:
    delegate = HttpLoopbackV1Delegate(base_url="http://127.0.0.1:8774")
    engine = _engine(tmp_path, v1=delegate)
    with _patch_v1_http(lambda request: httpx.Response(200, json=payload)):
        code, data, _audit = _execute(engine, "ops", "评论里买家吐槽什么？")
    assert code == 200
    assert data["status"] == "error"
    assert error_code in json.dumps(data, ensure_ascii=False)
    assert data["rows"] == []
    assert data["evidence"] == []


def test_v1_async_routed_list_and_truncated_summary_is_partial(tmp_path: Path) -> None:
    answer = "买家评论摘要：物流及时。" * 33 + "包装完好"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/unified/ask/async":
            return httpx.Response(200, json={"submission_ref": "sub_" + "ef" * 12})
        assert request.url.path == "/api/unified/ui/submission/sub_efefefefefefefefefefefef"
        return httpx.Response(
            200,
            json={
                "status": "resolved",
                "turn_state": "succeeded",
                "routed": ["review_specialist"],
                "guard": {"status": "published"},
                "answer_summary": answer,
            },
        )

    delegate = HttpLoopbackV1Delegate(base_url="http://127.0.0.1:8774")
    engine = _engine(tmp_path, v1=delegate)
    with _patch_v1_http(_with_v1_envelope(handler)):
        code, data, _audit = _execute(engine, "ops", "评论里买家吐槽什么？", "async")
    assert code == 200
    assert data["status"] == "partial"
    assert "400 字摘要" in "".join(data["gaps"])
    assert "物流" in data["answer"] and "包装" in data["answer"]


@pytest.mark.parametrize("role", ["ops", "manager"])
@pytest.mark.parametrize("channel", ["sync", "async"])
def test_v1_response_sentinels_are_scanned_and_denied(
    tmp_path: Path,
    role: str,
    channel: str,
) -> None:
    sentinel = "全站销售额 999999 BRL，toys 占比 20%，month_total=999999"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/unified/ask/async":
            return httpx.Response(200, json={"submission_ref": "sub_" + "ef" * 12})
        if request.url.path.endswith("/sub_efefefefefefefefefefefef"):
            return httpx.Response(
                200,
                json={
                    "status": "resolved",
                    "turn_state": "succeeded",
                    "routed": ["reviews"],
                    "guard": {"status": "published"},
                    "answer_summary": sentinel,
                },
            )
        return httpx.Response(200, json={**_v1_payload(sentinel), "routed": ["reviews"]})

    delegate = HttpLoopbackV1Delegate(base_url="http://127.0.0.1:8774")
    engine = _engine(tmp_path, v1=delegate)
    with _patch_v1_http(_with_v1_envelope(handler)):
        code, data, audit = _execute(engine, role, "评论里买家吐槽什么？", channel)
    assert code == 200
    assert data["status"] == "denied"
    assert audit["v1_output_blocked"] == "V1_OUTPUT_PERMISSION_SCAN"
    assert data["rows"] == []
    assert data["evidence"] == []
    dumped = json.dumps(data, ensure_ascii=False)
    assert "999999" not in dumped
    assert "toys" not in dumped
    assert "month_total" not in dumped


def test_analyst_v1_sentinel_remains_available(tmp_path: Path) -> None:
    delegate = HttpLoopbackV1Delegate(base_url="http://127.0.0.1:8774")
    engine = _engine(tmp_path, v1=delegate)
    with _patch_v1_http(
        _with_v1_envelope(lambda request: httpx.Response(200, json=_v1_payload("全站销售额 999999 BRL，toys 占比 20%")))
    ):
        _code, data, _audit = _execute(engine, "analyst", "评论里买家吐槽什么？")
    assert data["status"] == "answered"
    assert "999999" in data["answer"]


def test_v1_untrusted_route_and_reference_fields_are_scanned(tmp_path: Path) -> None:
    payload = {
        **_v1_payload(),
        "turn_id": "turn_" + "a" * 32,
        "verified_result_refs": [{"entry_id": "books_technical"}],
        "routed": ["month_total=999999"],
    }
    delegate = HttpLoopbackV1Delegate(base_url="http://127.0.0.1:8774")
    engine = _engine(tmp_path, v1=delegate)
    with _patch_v1_http(_with_v1_envelope(lambda request: httpx.Response(200, json=payload))):
        _code, data, audit = _execute(engine, "manager", "评论里买家吐槽什么？")
    assert data["status"] == "denied"
    assert audit["v1_output_blocked"] == "V1_OUTPUT_PERMISSION_SCAN"
    dumped = json.dumps(data, ensure_ascii=False)
    assert "books_technical" not in dumped
    assert "month_total" not in dumped


def _m11_adapter(spy: dict[str, Any]) -> RealDorisWarehouseAdapter:
    def execute(plan: dict[str, Any], *, connection_factory: Any) -> dict[str, Any]:
        spy["plans"].append(dict(plan))
        connection_factory()
        category = (plan.get("params") or {}).get("category")
        return {
            "rows": [
                {
                    "ym": "2018-07",
                    "category": category or "books_technical",
                    "amount": "54405.23",
                    "share": "0.0626",
                    "month_total": "867953.46",
                }
            ]
        }

    def factory() -> Any:
        spy["connections"] += 1
        return object()

    return RealDorisWarehouseAdapter(
        connection_factory=factory,
        execute_plan_fn=execute,
        binding_snapshot_fn=lambda: {
            "registry_sha256": "isolated-registry",
            "parent": {"data_version": "isolated-data", "manifest_sha256": "isolated-manifest"},
        },
        require_same_fn=lambda before, after: None,
    )


def test_ops_m11_requires_authorized_category_before_query() -> None:
    spy: dict[str, Any] = {"plans": [], "connections": 0}
    adapter = _m11_adapter(spy)
    denied = adapter.query_metric(_principal("ops"), MetricQueryRequest("M11", "2018-07-01", "2018-08-01"))
    assert denied.denied is True
    assert spy["plans"] == []
    assert spy["connections"] == 0

    mixed = adapter.query_metric(
        _principal("ops"),
        MetricQueryRequest(
            "M11",
            "2018-07-01",
            "2018-08-01",
            requested_categories=("housewares", "health_beauty"),
        ),
    )
    assert mixed.denied is True
    assert spy["plans"] == []
    assert spy["connections"] == 0


def test_m11_multiselect_pushdown_and_unknown_category_never_widens() -> None:
    spy: dict[str, Any] = {"plans": [], "connections": 0}
    adapter = _m11_adapter(spy)
    result = adapter.query_metric(
        _principal("analyst"),
        MetricQueryRequest(
            "M11",
            "2018-07-01",
            "2018-08-01",
            requested_categories=("bed_bath_table", "housewares"),
        ),
    )
    assert result.ok is True
    assert [plan["params"] for plan in spy["plans"]] == [
        {"category": "bed_bath_table"},
        {"category": "housewares"},
    ]
    assert [row["category"] for row in result.rows] == ["bed_bath_table", "housewares"]

    assert extract_real_categories_from_query("2018年7月 M11 category=books_technical") == ["books_technical"]
    spy["plans"].clear()
    single = adapter.query_metric(
        _principal("analyst"),
        MetricQueryRequest("M11", "2018-07-01", "2018-08-01", requested_categories=("books_technical",)),
    )
    assert single.ok is True
    assert len(spy["plans"]) == 1
    assert spy["plans"][0]["params"] == {"category": "books_technical"}
    assert [row["category"] for row in single.rows] == ["books_technical"]


@pytest.mark.parametrize(
    ("code", "unit"),
    [
        ("M05", "BRL"),
        ("M06", "BRL"),
        ("M07", "BRL"),
        ("M09", "%"),
        ("M12", "%"),
        ("M14", "days"),
        ("M17", "%"),
        ("M18", "%"),
        ("M20", "%"),
    ],
)
def test_nine_metrics_keep_decimal_values_and_units(code: str, unit: str) -> None:
    rows, lines = AnswerV2Engine._format_real_doris_output(
        _principal("analyst"),
        _wres(code, [{"value": "123.45"}], unit),
    )
    assert rows[0].to_dict()["after"] == 123.45
    assert unit in lines[0]


def test_multirow_dimensions_are_preserved_instead_of_total() -> None:
    rows, lines = AnswerV2Engine._format_real_doris_output(
        _principal("analyst"),
        _wres(
            "M18",
            [
                {"payment_type": "credit_card", "value": "73.25"},
                {"payment_type": "boleto", "value": "26.75"},
            ],
        ),
    )
    assert [row.category for row in rows] == ["payment_type:credit_card", "payment_type:boleto"]
    assert [row.to_dict()["after"] for row in rows] == [73.25, 26.75]
    assert "payment_type:credit_card=73.25" in lines[0]
    assert "payment_type:boleto=26.75" in lines[0]
    assert (
        ResultRow(category=rows[0].category, allow_real_category=True).to_dict()["category"].startswith("payment_type:")
    )


def test_m11_workbench_receives_all_authorized_rows_and_top10_note() -> None:
    raw = [
        {"ym": "2018-07", "category": f"category_{idx}", "amount": str(1000 - idx), "share": "0.01"}
        for idx in range(12)
    ]
    rows, lines = AnswerV2Engine._format_real_doris_output(_principal("analyst"), _wres("M11", raw))
    assert len(rows) == 12
    assert [row.to_dict()["after"] for row in rows] == [float(1000 - idx) for idx in range(12)]
    assert "结构化 rows 保留 12 个品类" in lines[0]
    assert "占比 1.00%" in lines[0]
    assert "占比 NULL" not in lines[0]


def test_parser_counterexamples_never_silently_rewrite_intent() -> None:
    spy = _SpyTracker()
    with tempfile.TemporaryDirectory() as td:
        app, _ = _build_spy_stack(td, spy)
        with TestClient(app) as client:
            cases = [
                ("不要M01，只看2018年7月 M02", "answered", "M02"),
                ("今年M01多少？", "clarify", None),
                ("2018年7月 M01 和 M02 是多少？", "clarify", None),
                ("2018年7月 M02 housewares 销售额是多少？", "clarify", None),
                ("2018年7月 M01 housewares 销售额是多少？", "clarify", None),
                ("2018年7月 M01 按省份拆分", "clarify", None),
                ("2018年7月 M01 与企业毛利率是多少？", "clarify", None),
            ]
            for idx, (query, expected_status, expected_metric) in enumerate(cases):
                spy.reset()
                response = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": query, "thread_id": f"fix-r1-parser-{idx}"},
                )
                data = response.json()
                _assert_contract(data)
                assert data["status"] == expected_status, (query, data)
                if expected_metric:
                    assert [plan["metric_code"] for plan in spy.doris_plans] == [expected_metric]
                else:
                    assert spy.doris_plans == []

            spy.reset()
            concept = client.post(
                "/api/v2/ask",
                headers={"X-Demo-Role": "analyst"},
                json={"query": "什么是 M05 支付金额合计的定义和计算口径？", "thread_id": "fix-r1-concept"},
            ).json()
            assert concept["status"] == "answered"
            assert spy.doris_plans == []
            assert len(spy.ragflow_queries) == 1
            assert concept["evidence"]


def test_llm_failure_is_recorded_as_attempted_with_error() -> None:
    spy = _SpyTracker()

    def fail_llm(_text: str) -> dict[str, Any]:
        return {
            "ok": False,
            "error": "TIMEOUT",
            "content": "",
            "model_returned": "glm-5.4",
            "latency_ms": 7,
        }

    with tempfile.TemporaryDirectory() as td:
        app, _ = _build_spy_stack(td, spy, llm_responder=fail_llm)
        with TestClient(app) as client:
            response = client.post(
                "/api/v2/ask",
                headers={"X-Demo-Role": "analyst"},
                json={"query": "帮我瞅瞅最近经营咋样", "thread_id": "fix-r1-nlu-failure"},
            )
            assert response.status_code == 200
            assert len(spy.llm_calls) == 1
            assert spy.doris_plans == []
            audit = app.state.v2_audit_log.snapshot()[-1]
            assert audit["llm_nlu_called"] is True
            assert audit["llm_nlu_attempted"] is True
            assert audit["llm_nlu_result_ok"] is False
            assert audit["llm_nlu_error_code"] == "TIMEOUT"

            spy.reset()
            restricted = client.post(
                "/api/v2/ask",
                headers={"X-Demo-Role": "ops"},
                json={"query": "帮我瞅瞅最近经营咋样", "thread_id": "fix-r1-restricted-no-nlu"},
            )
            assert restricted.status_code == 200
            assert restricted.json()["status"] == "denied"
            assert spy.llm_calls == []
            assert spy.doris_plans == []


def test_nlu_free_text_reasoning_does_not_break_sync_async_parity() -> None:
    spy = _SpyTracker()

    def responder(_text: str) -> dict[str, Any]:
        call_number = len(spy.llm_calls)
        payload = {
            "intent_type": "unsupported_enterprise_fact",
            "metric_code": None,
            "categories": [],
            "start": None,
            "end": None,
            "is_enterprise_unsupported_fact": True,
            "unsupported_topic": "全职员工人数",
            "asks_company_actual_value": True,
            "asks_concept_definition": False,
            "reasoning": f"nondeterministic-free-text-{call_number}",
        }
        return {
            "ok": True,
            "content": json.dumps(payload, ensure_ascii=False),
            "model_returned": "glm-5.4",
            "latency_ms": 1,
        }

    with tempfile.TemporaryDirectory() as td:
        app, _ = _build_spy_stack(td, spy, llm_responder=responder)
        with TestClient(app) as client:
            query = "咱们厂有多少全职员工？"
            sync = client.post(
                "/api/v2/ask",
                headers={"X-Demo-Role": "analyst"},
                json={"query": query, "thread_id": "fix-r1-nlu-parity"},
            ).json()
            async_data = _async_terminal(client, "analyst", query, "fix-r1-nlu-parity")
            assert len(spy.llm_calls) == 2
            assert sync["status"] == async_data["status"] == "fallback"
            assert "nondeterministic-free-text" not in json.dumps(sync, ensure_ascii=False)
            assert sync == async_data


def test_m19_ready_missing_is_honest_v2_gap(tmp_path: Path) -> None:
    class M19Warehouse:
        def query_metric(self, principal: Principal, req: MetricQueryRequest) -> WarehouseQueryResult:
            return WarehouseQueryResult(
                ok=False,
                metric_code="M19",
                metric_id="signed-m19",
                metric_name="投诉主题份额",
                unit="%",
                grain="theme",
                window={"start": "2018-07-01", "end": "2018-08-01"},
                rows=[],
                null_gaps=["m19_query:ready_missing"],
                evidence=[],
                refused_code="m19_query:ready_missing",
            )

    _code, data, _audit = _execute(_engine(tmp_path, warehouse=M19Warehouse()), "analyst", "2018年7月 M19 投诉主题份额")
    assert data["status"] == "error"
    assert any("ready_missing" in gap for gap in data["gaps"])
    assert "不补造数据" in data["answer"]
    assert data["rows"] == []
    assert data["evidence"] == []


def test_invalid_ops_allowlist_refuses_startup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="非法品类白名单"):
        parse_ops_allowed_categories("housewares,not-valid", runtime_mode="real")
    with pytest.raises(ValueError, match="不再静默回落"):
        parse_ops_allowed_categories(",,")

    monkeypatch.setenv("COMMERCE_V2_OPS_ALLOWED_CATEGORIES", "not-valid")
    with pytest.raises(ValueError, match="非法品类白名单"):
        create_v2_shadow_app(state_dir=tmp_path / "state", require_lineage=False)


def test_lineage_validation_fails_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert _load_validated_lineage(required=False)["status"] == "not_checked"
    monkeypatch.setenv("COMMERCE_DEFAULT_BUNDLE_POLICY", str(tmp_path / "missing-policy.json"))
    with pytest.raises(RuntimeError, match="lineage validation failed"):
        _load_validated_lineage(required=True)


def test_numeric_normalization_rejects_overflow_and_non_finite() -> None:
    row = ResultRow(category="TOTAL", after="1e9999", allow_real_category=True)
    assert row.to_dict()["after"] is None
    for invalid in ("NaN", "Infinity", None, True):
        assert ResultRow(category="TOTAL", after=invalid, allow_real_category=True).to_dict()["after"] is None
    assert ResultRow(category="TOTAL", after="0", allow_real_category=True).to_dict()["after"] == 0


def test_stop_script_preserves_startup_record_when_stop_was_not_proven() -> None:
    script = (REPO / "ops" / "unified" / "stop_v2_shadow.ps1").read_text(encoding="utf-8-sig")
    assert "if ($procGone -and $portFree)" in script
    assert 'Get-CimInstance Win32_Process -Filter "ProcessId=$recordPid" -ErrorAction Stop' in script
    assert "启动记录 repo=" in script
    assert "启动时间" in script


def test_real_ui_static_contract_has_no_synthetic_entry_or_overlay() -> None:
    raw = (REPO / "static" / "v2" / "index.html").read_bytes()
    html = raw.decode("utf-8")
    assert b"\r" not in raw
    assert "Stage C1 真实影子" in html
    assert "bed_bath_table" in html
    assert "books_technical" not in html  # no synthetic category allowlist
    assert 'new Set(["H","D","TOTAL"])' not in html
    assert "mode=mock" not in html
    assert "离线模拟" not in html
    assert "家居 H" not in html
    assert "2026年" not in html
    assert "合成样本" not in html
    assert "¥" not in html
    assert "X-Demo-Role" in html
    assert "/api/v2/runtime/info" in html
    assert "v2-real-runtime-bar" in html
    assert "pointer-events:none" in html
    assert not any(line.endswith((" ", "\t")) for line in html.splitlines())
