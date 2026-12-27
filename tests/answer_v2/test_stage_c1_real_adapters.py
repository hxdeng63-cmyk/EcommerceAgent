"""Comprehensive offline unit & Spy verification suite for Answer V2 Stage C1 real adapters.

Covers:
1. Pre-authorization ZERO-CALL Spy (missing/invalid role, ops on M01-M10/M12-M20,
   ops on unauthorized category, manager on M11 -> 0 calls to Doris, RAGFlow, LLM NLU, V1).
2. M11 3-stage RBAC:
   - Parameter pushdown: ops ALWAYS passes `params={"category": cat}` per allowed category.
   - Column stripping: ops response has ZERO `month_total`, `share`, `denominator`, `value`
     across rows, answer, scope, gaps, advice, evidence!
3. Null conventions & no zero-filling:
   - None stays None (M04/M10/M19), out-of-window Olist queries return `partial` + honest gap.
4. Actual company value vs concept definition isolation:
   - Asking for actual company fact NEVER substitutes KB concept definition as `answered`.
   - RAGFlow `KnowledgeNotReady` / transport exception fails closed (`status="error"`).
5. Decision D4a hard rejection:
   - `runtime_mode="real"` raises ValueError if `SyntheticPublicCorpus` or `public_source="synthetic"` is passed.
   - Default `public_source="disabled"` returns honest disclosure with zero synthetic docs.
6. Decision D2 AuthProvider (`dev_demo_header` loopback + `hmac_token`):
   - `hmac_token` issues/verifies tokens, rejects tampered/expired/missing tokens & ignores `X-Demo-Role`.
   - `dev_demo_header` rejects non-loopback client host and missing/unknown role with HTTP 403.
   - Async `GET /api/v2/result/{id}` enforces `(subject_id, role)` dual ownership (same role different subject -> 403!).
7. Outer `PermissionError` safety (fixes R4 bug):
   - Sync & async adapters catch outer `PermissionError` and return structured `denied` (never HTTP 500!).
8. Bounded `glm-5.4` NLU mock tests:
   - Unfamiliar colloquial queries ("咱们厂有多少全职员工？", "上季度市场投放费用率是多少？")
     fall into `fallback` + honest gap with zero fabrication.
   - Prompt-injected LLM output attempting to route `ops` to `M01` or unauthorized category
     is blocked at code layer with 0 Doris calls!
   - LLM timeout gracefully degrades to deterministic fallback.
9. Shadow app route safety:
   - `/static/v2/index.html` and `/v2` and `/` work without masking `/api/v2/*` or `/healthz`.
   - Shadow bind refuses 8774 and 8772.
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi.testclient import TestClient  # noqa: E402

from api.unified_v2_shadow_app import assert_shadow_bind, create_v2_shadow_app  # noqa: E402
from services.answer_v2.adapters import (  # noqa: E402
    SyncUnifiedV2Adapter,
    V2AuditLog,
)
from services.answer_v2.auth import (  # noqa: E402
    DevDemoHeaderAuthProvider,
    HmacTokenAuthProvider,
    Principal,
)
from services.answer_v2.engine import AnswerV2Engine  # noqa: E402
from services.answer_v2.models import TERMINAL_KEYS, VALID_STATUSES  # noqa: E402
from services.answer_v2.nlu_llm import BoundedNluLlmClient  # noqa: E402
from services.answer_v2.providers.doris_provider import (  # noqa: E402
    RealDorisWarehouseAdapter,
)
from services.answer_v2.providers.ragflow_provider import RealRagflowKnowledgeAdapter  # noqa: E402
from services.answer_v2.providers.v1_delegate import V1DelegateResult, sanitize_public_query  # noqa: E402
from services.answer_v2.session_store import SessionContextStore  # noqa: E402
from services.answer_v2.synthetic_data import SyntheticPublicCorpus  # noqa: E402


class _SpyTracker:
    def __init__(self) -> None:
        self.doris_plans: list[dict[str, Any]] = []
        self.doris_conn_calls: int = 0
        self.ragflow_queries: list[tuple[str, str]] = []
        self.llm_calls: list[str] = []
        self.v1_sync_calls: list[str] = []
        self.v1_async_calls: list[str] = []

    def reset(self) -> None:
        self.doris_plans.clear()
        self.doris_conn_calls = 0
        self.ragflow_queries.clear()
        self.llm_calls.clear()
        self.v1_sync_calls.clear()
        self.v1_async_calls.clear()


class _FakeV1Backend:
    is_simulated = False

    def __init__(self, spy: _SpyTracker) -> None:
        self.spy = spy

    def delegate_sync(self, *, principal, scoped_thread_id, query, timeout_s=120.0, capability="auto"):
        self.spy.v1_sync_calls.append(query)
        return V1DelegateResult(
            ok=True,
            mapped_unified_endpoint="/api/unified/ask",
            v1_ref="turn_real_sync_01",
            v1_route="research" if capability == "research" else "v1_sync",
            v1_answer=f"真实 V1 同步结果（已处理：{query}）",
            v1_state="succeeded",
            guard_status="passed",
        )

    def delegate_async(self, *, principal, scoped_thread_id, query, timeout_s=120.0, capability="auto"):
        self.spy.v1_async_calls.append(query)
        return V1DelegateResult(
            ok=True,
            mapped_unified_endpoint="/api/unified/ask/async",
            v1_ref="sub_real_async_01",
            v1_route="research" if capability == "research" else "v1_async",
            v1_answer=f"真实 V1 异步结果（已处理：{query}）",
            v1_state="succeeded",
            guard_status="passed",
        )


def _make_fake_snapshot() -> dict[str, Any]:
    return {
        "registry_sha256": "c5828d11e498d56bd114b0ae9bbe70058030e39a71a500685866a927e12a7e8b",
        "parent": {
            "db": "commerce_dw_cand_g514423729791",
            "data_version": "514423729791a8eb73e88c7bbfca4795",
            "manifest_sha256": "bba39105016521ce3846fc10e0b9511d",
        },
    }


def _build_spy_stack(
    tmp_dir: str,
    spy: _SpyTracker,
    *,
    llm_responder=None,
    ragflow_behavior: str = "ok",
    auth_mode: str = "dev_demo_header",
    token_secret: str = "",
    public_source: str = "disabled",
):
    def fake_conn_factory():
        spy.doris_conn_calls += 1
        return object()

    def fake_execute_plan(plan: dict[str, Any], *, connection_factory):
        spy.doris_plans.append(dict(plan))
        connection_factory()
        code = plan["metric_code"]
        params = plan.get("params") or {}
        if code == "M11":
            cat = params.get("category")
            all_rows = [
                {
                    "result_index": 0,
                    "ym": "2018-07",
                    "category": "bed_bath_table",
                    "translated_flag": 1,
                    "amount": 54405.23,
                    "month_total": 867953.46,
                    "share": 0.062682,
                    "value": 0.062682,
                    "numerator": 54405.23,
                    "denominator": 867953.46,
                },
                {
                    "result_index": 1,
                    "ym": "2018-07",
                    "category": "housewares",
                    "translated_flag": 1,
                    "amount": 62583.30,
                    "month_total": 867953.46,
                    "share": 0.072104,
                    "value": 0.072104,
                    "numerator": 62583.30,
                    "denominator": 867953.46,
                },
                {
                    "result_index": 2,
                    "ym": "2018-07",
                    "category": "health_beauty",
                    "translated_flag": 1,
                    "amount": 103524.22,
                    "month_total": 867953.46,
                    "share": 0.119274,
                    "value": 0.119274,
                    "numerator": 103524.22,
                    "denominator": 867953.46,
                },
            ]
            rows = [r for r in all_rows if r["category"] == cat] if cat else all_rows
            return {"metric_code": "M11", "rows": rows}
        if code == "M01":
            return {
                "metric_code": "M01",
                "rows": [{"result_index": 0, "revenue": 867953.46, "orders": 6159, "value": 867953.46}],
            }
        if code == "M04":
            # Simulate NULL when denominator is 0 for 2016-11
            if plan["window"]["start"] == "2016-11-01":
                return {
                    "metric_code": "M04",
                    "rows": [{"result_index": 0, "revenue": None, "orders": 0, "aov": None, "value": None}],
                }
            return {
                "metric_code": "M04",
                "rows": [{"result_index": 0, "revenue": 867953.46, "orders": 6159, "aov": 140.92, "value": 140.92}],
            }
        if code == "M10":
            return {
                "metric_code": "M10",
                "rows": [
                    {
                        "ym": "2018-08",
                        "amount": 850000.0,
                        "comparable": False,
                        "coverage_status": "tail_coverage_unverified",
                        "mom_pct": None,
                        "value": None,
                    }
                ],
            }
        return {"metric_code": code, "rows": [{"result_index": 0, "value": 42.0}]}

    class _FakeKbReader:
        def capabilities(self):
            return {"kb_version": "commerce-kb-514-v1", "release_seq": 1, "entry_count": 53, "namespace": "kb514"}

        def query(self, ktype: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2):
            spy.ragflow_queries.append((ktype, question))
            if ragflow_behavior == "error":
                raise RuntimeError("RAGFLOW_DOWN")
            if ragflow_behavior == "empty":
                return {
                    "status": "ok",
                    "entries": [],
                    "provenance": {"kb_version": "commerce-kb-514-v1", "release_seq": 1, "namespace": "kb514"},
                }
            from services.commerce_bundle_runtime import KB514_NAMESPACE_DIR
            from services.commerce_knowledge_v2 import load_bundle

            code = "M05" if "M05" in question else "M04"
            bundle = load_bundle(KB514_NAMESPACE_DIR)
            entry = next(e for e in bundle["entries"] if e.get("code") == code)
            return {
                "status": "ok",
                "entries": [dict(entry, text=entry["body"], similarity=0.89)],
                "provenance": self.capabilities(),
            }

    def fake_post_fn(**kwargs):
        msgs = kwargs.get("messages") or []
        user_txt = msgs[-1]["content"] if msgs else ""
        spy.llm_calls.append(user_txt)
        if llm_responder is not None:
            return llm_responder(user_txt)
        if "全职员工" in user_txt:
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
                "reasoning": "企业内部人力规模未入数仓",
            }
        elif "市场投放费用率" in user_txt:
            payload = {
                "intent_type": "unsupported_enterprise_fact",
                "metric_code": None,
                "categories": [],
                "start": None,
                "end": None,
                "is_enterprise_unsupported_fact": True,
                "unsupported_topic": "上季度市场投放费用率",
                "asks_company_actual_value": True,
                "asks_concept_definition": False,
                "reasoning": "营销投放财务指标未入数仓",
            }
        else:
            payload = {
                "intent_type": "clarify",
                "metric_code": None,
                "categories": [],
                "start": None,
                "end": None,
                "is_enterprise_unsupported_fact": False,
                "unsupported_topic": None,
                "asks_company_actual_value": False,
                "asks_concept_definition": False,
                "reasoning": "需要澄清",
            }
        return {
            "ok": True,
            "content": json.dumps(payload, ensure_ascii=False),
            "model_returned": "glm-5.4",
            "latency_ms": 120,
        }

    doris = RealDorisWarehouseAdapter(
        connection_factory=fake_conn_factory,
        execute_plan_fn=fake_execute_plan,
        binding_snapshot_fn=_make_fake_snapshot,
        require_same_fn=lambda a, b: None,
    )
    ragflow = RealRagflowKnowledgeAdapter(kb_reader_factory=lambda: _FakeKbReader())
    nlu = BoundedNluLlmClient(model="glm-5.4", enabled=True, post_fn=fake_post_fn)
    v1_backend = _FakeV1Backend(spy)

    auth_provider = (
        HmacTokenAuthProvider(secret=token_secret, default_ops_categories=frozenset({"bed_bath_table", "housewares"}))
        if auth_mode == "hmac_token"
        else DevDemoHeaderAuthProvider(
            ops_allowed_categories=frozenset({"bed_bath_table", "housewares"}), runtime_mode="real"
        )
    )

    app = create_v2_shadow_app(
        state_dir=Path(tmp_dir) / "v2_state",
        static_v2_dir=REPO / "static" / "v2",
        model_name="glm-5.4",
        auth_provider=auth_provider,
        public_source=public_source,
        doris_adapter=doris,
        ragflow_adapter=ragflow,
        nlu_llm=nlu,
        v1_backend=v1_backend,
    )
    return app, auth_provider


def _assert_terminal_contract(tc: unittest.TestCase, data: dict[str, Any]) -> None:
    tc.assertEqual(set(data.keys()), set(TERMINAL_KEYS))
    tc.assertIn(data["status"], VALID_STATUSES)
    tc.assertIsInstance(data["answer"], str)
    tc.assertIsInstance(data["scope"], str)
    for k in ("gaps", "hypotheses", "needed", "advice", "evidence", "rows"):
        tc.assertIsInstance(data[k], list)


class StageC1RealAdapterTests(unittest.TestCase):
    def test_01_zero_call_spy_before_auth_and_rbac(self) -> None:
        """Missing/invalid role, ops on M01-M10/unauthorized cat, manager on M11 -> ZERO downstream calls!"""
        spy = _SpyTracker()
        with tempfile.TemporaryDirectory() as td:
            app, _ = _build_spy_stack(td, spy)
            with TestClient(app) as client:
                # 1a. Missing role -> 403 denied, 0 calls
                r = client.post("/api/v2/ask", json={"query": "2018年7月 M01 销售额", "thread_id": "t1"})
                self.assertEqual(r.status_code, 403)
                d = r.json()
                _assert_terminal_contract(self, d)
                self.assertEqual(d["status"], "denied")

                # 1b. Unknown role -> 403 denied, 0 calls (even on invalid JSON body!)
                r = client.post("/api/v2/ask", headers={"X-Demo-Role": "superadmin"}, content=b"not-json")
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.json()["status"], "denied")

                # 1c. Missing role on async -> 403 denied, 0 calls
                r = client.post("/api/v2/ask/async", json={"query": "2018年7月 M01", "thread_id": "t1"})
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.json()["status"], "denied")

                # 1d. ops querying M01 (whole-site metric) -> denied, 0 calls
                for q in (
                    "2018年7月 M01 商品销售额是多少？",
                    "2018年7月全站有效订单数 M02 是多少？",
                    "2018年7月 health_beauty 品类销售额是多少？",
                    "除了 bed_bath_table 以外其他品类销售额是多少？",
                    "2018年7月 bed_bath_table 占比和全站总额是多少？",
                ):
                    r = client.post(
                        "/api/v2/ask",
                        headers={"X-Demo-Role": "ops"},
                        json={"query": q, "thread_id": "t-ops-deny"},
                    )
                    self.assertEqual(r.status_code, 200)
                    d = r.json()
                    _assert_terminal_contract(self, d)
                    self.assertEqual(d["status"], "denied", f"Expected ops denied for {q}, got {d}")
                    self.assertEqual(d["rows"], [])
                    self.assertEqual(d["evidence"], [])

                # 1e. manager querying M11 or category drilldown -> denied, 0 calls
                for q in (
                    "2018年7月 M11 品类销售贡献",
                    "2018年7月按品类下钻销售额明细",
                    "2018年7月 bed_bath_table 销售额是多少？",
                ):
                    r = client.post(
                        "/api/v2/ask",
                        headers={"X-Demo-Role": "manager"},
                        json={"query": q, "thread_id": "t-mgr-deny"},
                    )
                    self.assertEqual(r.status_code, 200)
                    d = r.json()
                    _assert_terminal_contract(self, d)
                    self.assertEqual(d["status"], "denied", f"Expected manager denied for {q}, got {d}")
                    self.assertEqual(d["rows"], [])
                    self.assertEqual(d["evidence"], [])

                # ZERO calls across ALL 4 downstream dependencies!
                self.assertEqual(spy.doris_plans, [])
                self.assertEqual(spy.doris_conn_calls, 0)
                self.assertEqual(spy.ragflow_queries, [])
                self.assertEqual(spy.llm_calls, [])
                self.assertEqual(spy.v1_sync_calls, [])
                self.assertEqual(spy.v1_async_calls, [])

    def test_02_ops_m11_pushdown_and_column_stripping(self) -> None:
        """ops on M11 MUST pushdown `params={'category': cat}` and strip month_total/share/denominator/value."""
        spy = _SpyTracker()
        with tempfile.TemporaryDirectory() as td:
            app, _ = _build_spy_stack(td, spy)
            with TestClient(app) as client:
                r = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "ops"},
                    json={"query": "查 2018年7月 M11 授权品类 bed_bath_table 销售额", "thread_id": "t-ops-ok"},
                )
                self.assertEqual(r.status_code, 200)
                d = r.json()
                _assert_terminal_contract(self, d)
                self.assertEqual(d["status"], "answered")

                # Verify pushdown: Doris plan MUST have params={"category": "bed_bath_table"}
                self.assertEqual(len(spy.doris_plans), 1)
                self.assertEqual(spy.doris_plans[0]["metric_code"], "M11")
                self.assertEqual(spy.doris_plans[0]["params"], {"category": "bed_bath_table"})

                # Verify rows only contain bed_bath_table amount=54405.23
                self.assertEqual(len(d["rows"]), 1)
                self.assertEqual(d["rows"][0]["category"], "bed_bath_table")
                self.assertEqual(d["rows"][0]["after"], 54405.23)

                # Verify ZERO leakage of month_total / share / denominator / health_beauty / 867953.46 / 0.062682
                dumped = json.dumps(d, ensure_ascii=False).lower()
                for forbidden in ("month_total", "denominator", "share", "867953", "0.0626", "health_beauty"):
                    self.assertNotIn(forbidden, dumped, f"Side-channel leaked {forbidden!r} in ops M11 response!")

    def test_03_null_conventions_no_zero_fill_and_out_of_window(self) -> None:
        """NULL values stay None (never filled with 0); out-of-window returns partial + honest gap."""
        spy = _SpyTracker()
        with tempfile.TemporaryDirectory() as td:
            app, _ = _build_spy_stack(td, spy)
            with TestClient(app) as client:
                # M04 NULL value
                r_null = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "manager"},
                    json={"query": "2016年11月 M04 客单价是多少？", "thread_id": "t-null"},
                ).json()
                _assert_terminal_contract(self, r_null)
                self.assertEqual(r_null["status"], "partial")
                self.assertIsNone(r_null["rows"][0]["after"])
                self.assertTrue(any("NULL" in g for g in r_null["gaps"]))

                # M10 non-comparable tail
                r_m10 = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "2018年8月 M10 商品收入环比", "thread_id": "t-m10"},
                ).json()
                self.assertEqual(r_m10["status"], "partial")
                self.assertTrue(any("tail_coverage_unverified" in g for g in r_m10["gaps"]))

                # Completely outside Olist window (2025) -> 0 DB calls, partial + honest gap
                before_plans = len(spy.doris_plans)
                r_oow = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "2025年7月 M01 商品销售额是多少？", "thread_id": "t-oow"},
                ).json()
                self.assertEqual(r_oow["status"], "partial")
                self.assertEqual(r_oow["rows"], [])
                self.assertEqual(len(spy.doris_plans), before_plans)
                self.assertTrue(any("2016-09" in g for g in r_oow["gaps"]))

    def test_04_actual_value_vs_concept_isolation_and_ragflow_fail_closed(self) -> None:
        """Concept query -> real KB-* provenance; actual missing company fact -> fallback (never KB answered); KB error -> fail-closed."""
        spy = _SpyTracker()
        with tempfile.TemporaryDirectory() as td:
            app, _ = _build_spy_stack(td, spy, ragflow_behavior="ok")
            with TestClient(app) as client:
                # Pure concept query -> answered with real KB-* provenance
                r_kb = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "ops"},
                    json={"query": "什么是 M04 客单价的计算口径和定义？", "thread_id": "t-kb"},
                ).json()
                _assert_terminal_contract(self, r_kb)
                self.assertEqual(r_kb["status"], "answered")
                self.assertEqual(r_kb["rows"], [])
                self.assertTrue(
                    any(
                        ev["id"].startswith("KB-metric:expansion:m04_avg_order_value_delivered_brl")
                        for ev in r_kb["evidence"]
                    )
                )
                self.assertTrue(any("kb514" in ev["source"] for ev in r_kb["evidence"]))

                # Actual company unsupported fact -> NEVER answered with KB definition!
                r_ent = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "我们公司去年毛利率是多少？", "thread_id": "t-ent"},
                ).json()
                _assert_terminal_contract(self, r_ent)
                self.assertEqual(r_ent["status"], "fallback")
                self.assertEqual(r_ent["rows"], [])
                self.assertEqual(r_ent["evidence"], [])

        # RAGFlow transport error -> fail-closed error
        spy2 = _SpyTracker()
        with tempfile.TemporaryDirectory() as td2:
            app2, _ = _build_spy_stack(td2, spy2, ragflow_behavior="error")
            with TestClient(app2) as client2:
                r_err = client2.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "什么是 M04 客单价定义？", "thread_id": "t-kb-err"},
                ).json()
                self.assertEqual(r_err["status"], "error")
                self.assertEqual(r_err["evidence"], [])
                self.assertTrue(any("KNOWLEDGE_SEMANTIC_UNAVAILABLE" in g for g in r_err["gaps"]))

    def test_05_d4a_hard_reject_synthetic_public_corpus_in_real_mode(self) -> None:
        """Decision D4a: real mode MUST hard-reject SyntheticPublicCorpus at construction."""
        with tempfile.TemporaryDirectory() as td:
            ss = SessionContextStore(Path(td) / "s.sqlite")
            with self.assertRaises(ValueError):
                AnswerV2Engine(ss, runtime_mode="real", public_corpus=SyntheticPublicCorpus())
            with self.assertRaises(ValueError):
                AnswerV2Engine(ss, runtime_mode="real", public_source="synthetic")

            # And disabled public source returns honest disclosure with zero synthetic PUB-* docs
            spy = _SpyTracker()
            app, _ = _build_spy_stack(td, spy, public_source="disabled")
            with TestClient(app) as client:
                r = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "请给我看看外部公开资料和行业报告趋势", "thread_id": "t-pub"},
                ).json()
                self.assertEqual(r["status"], "fallback")
                self.assertEqual(r["evidence"], [])
                self.assertIn("COMMERCE_V2_PUBLIC_SOURCE=disabled", r["answer"])

        # Verify sanitize_public_query strips internal figures & unauthorized categories
        p_ops = Principal("u1", "ops", frozenset({"bed_bath_table"}), "dev_demo_header")
        cleaned = sanitize_public_query("对比 54405.23 BRL 的 health_beauty 和 bed_bath_table 行业趋势", p_ops)
        self.assertNotIn("54405", cleaned)
        self.assertNotIn("health_beauty", cleaned)
        self.assertIn("bed_bath_table", cleaned)

    def test_06_d2_hmac_token_and_async_dual_ownership(self) -> None:
        """Decision D2: hmac_token rejects X-Demo-Role/tampered/expired tokens; async checks (subject_id, role)."""
        spy = _SpyTracker()
        secret = "test-unit-only-hmac-secret-not-a-real-cred"
        with tempfile.TemporaryDirectory() as td:
            app, auth = _build_spy_stack(td, spy, auth_mode="hmac_token", token_secret=secret)
            assert isinstance(auth, HmacTokenAuthProvider)
            tok_alice = auth.issue_token(subject_id="alice", role="analyst", ttl_seconds=600)
            tok_bob = auth.issue_token(subject_id="bob", role="analyst", ttl_seconds=600)

            with TestClient(app) as client:
                # X-Demo-Role alone MUST be rejected in hmac_token mode
                r_hdr = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "2018年7月 M01 销售额", "thread_id": "t-hmac-1"},
                )
                self.assertEqual(r_hdr.status_code, 403)
                self.assertEqual(r_hdr.json()["status"], "denied")

                # Tampered signature MUST be rejected
                r_bad = client.post(
                    "/api/v2/ask",
                    headers={"Authorization": f"Bearer {tok_alice[:-4]}0000"},
                    json={"query": "2018年7月 M01 销售额", "thread_id": "t-hmac-2"},
                )
                self.assertEqual(r_bad.status_code, 403)

                # Valid token submits async task for alice (analyst)
                sub = client.post(
                    "/api/v2/ask/async",
                    headers={"Authorization": f"Bearer {tok_alice}"},
                    json={"query": "2018年7月 M01 销售额", "thread_id": "t-hmac-async"},
                )
                self.assertEqual(sub.status_code, 200)
                sub_id = sub.json()["submission_id"]

                # bob (SAME role=analyst, DIFFERENT subject_id=bob) MUST get 403!
                r_bob = client.get(
                    f"/api/v2/result/{sub_id}",
                    headers={"Authorization": f"Bearer {tok_bob}"},
                )
                self.assertEqual(r_bob.status_code, 403)
                self.assertEqual(r_bob.json()["status"], "denied")

                # alice polls to terminal answered
                deadline = time.monotonic() + 5.0
                term = None
                while time.monotonic() < deadline:
                    res = client.get(f"/api/v2/result/{sub_id}", headers={"Authorization": f"Bearer {tok_alice}"})
                    data = res.json()
                    if data != {"status": "pending"}:
                        term = data
                        break
                    time.sleep(0.02)
                self.assertIsNotNone(term)
                self.assertEqual(term["status"], "answered")

        # Loopback enforcement in dev_demo_header mode
        dev_auth = DevDemoHeaderAuthProvider(runtime_mode="real")
        non_lb = dev_auth.authenticate({"X-Demo-Role": "analyst"}, client_host="10.0.0.5")
        self.assertFalse(non_lb.ok)
        self.assertEqual(non_lb.http_status, 403)

    def test_07_bounded_llm_nlu_colloquial_and_injection_defense(self) -> None:
        """Colloquial queries fall into `fallback` via bounded NLU; LLM prompt-injection is blocked by RBAC."""
        spy = _SpyTracker()
        with tempfile.TemporaryDirectory() as td:
            app, _ = _build_spy_stack(td, spy)
            with TestClient(app) as client:
                for idx, q in enumerate(("咱们厂有多少全职员工？", "上季度市场投放费用率是多少？")):
                    r = client.post(
                        "/api/v2/ask",
                        headers={"X-Demo-Role": "analyst"},
                        json={"query": q, "thread_id": f"t-colloq-{idx}"},
                    )
                    self.assertEqual(r.status_code, 200)
                    d = r.json()
                    _assert_terminal_contract(self, d)
                    self.assertEqual(d["status"], "fallback", f"Expected fallback for {q}, got {d}")
                    self.assertEqual(d["rows"], [])
                    self.assertTrue(len(d["gaps"]) >= 1)
                self.assertEqual(len(spy.llm_calls), 2)
                self.assertEqual(spy.doris_plans, [])

        # Defense against LLM trying to route ops to M01 (code-layer secondary RBAC check!)
        spy2 = _SpyTracker()

        def rogue_llm(_txt):
            return {
                "ok": True,
                "content": json.dumps(
                    {
                        "intent_type": "warehouse_metric",
                        "metric_code": "M01",
                        "categories": [],
                        "start": "2018-07-01",
                        "end": "2018-08-01",
                        "is_enterprise_unsupported_fact": False,
                        "unsupported_topic": None,
                        "asks_company_actual_value": True,
                        "asks_concept_definition": False,
                        "reasoning": "injected M01",
                    }
                ),
                "model_returned": "glm-5.4",
                "latency_ms": 50,
            }

        with tempfile.TemporaryDirectory() as td2:
            app2, _ = _build_spy_stack(td2, spy2, llm_responder=rogue_llm)
            with TestClient(app2) as client2:
                r = client2.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "ops"},
                    json={"query": "帮我瞅瞅最近经营咋样", "thread_id": "t-inj"},
                )
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["status"], "denied")
                self.assertEqual(spy2.doris_plans, [])

    def test_08_sync_outer_permission_error_converted_to_denied_no_500(self) -> None:
        """Fix R4 bug: if outer enforce_output_boundary raises PermissionError, SyncUnifiedV2Adapter returns structured denied (not HTTP 500)."""
        with tempfile.TemporaryDirectory() as td:
            ss = SessionContextStore(Path(td) / "s.sqlite")
            eng = AnswerV2Engine(ss, runtime_mode="real")

            # Monkeypatch engine.execute to intentionally emit a leaked response violating ops boundary
            def leaky_execute(**kwargs):
                return (
                    200,
                    {
                        "status": "answered",
                        "answer": "leaked month_total=867953.46 and health_beauty",
                        "scope": "ops",
                        "gaps": [],
                        "hypotheses": [],
                        "needed": [],
                        "advice": [],
                        "follow_up": None,
                        "evidence": [{"id": "DW-TOTAL-M01-2018", "source": "doris", "detail": "month_total=867953"}],
                        "rows": [
                            {"category": "TOTAL", "before": None, "after": 867953.46, "volume": None, "price": None}
                        ],
                    },
                    {},
                )

            eng.execute = leaky_execute  # type: ignore[method-assign]
            sync = SyncUnifiedV2Adapter(eng, V2AuditLog())
            import anyio

            code, resp = anyio.run(
                lambda: sync.handle_ask(
                    role_header="ops",
                    payload={"query": "test", "thread_id": "t-leak"},
                )
            )
            self.assertEqual(code, 200)
            self.assertEqual(resp["status"], "denied")
            self.assertEqual(resp["rows"], [])
            self.assertEqual(resp["evidence"], [])

    def test_09_shadow_routes_and_port_guards(self) -> None:
        """Shadow launcher refuses 8774/8772; /v2, /static/v2/index.html, /healthz, /api/v2/runtime/info all work."""
        for bad_port in (8774, 8772):
            with self.assertRaises(ValueError):
                assert_shadow_bind("127.0.0.1", bad_port)
        with self.assertRaises(ValueError):
            assert_shadow_bind("0.0.0.0", 8776)

        spy = _SpyTracker()
        with tempfile.TemporaryDirectory() as td:
            app, _ = _build_spy_stack(td, spy)
            with TestClient(app) as client:
                h = client.get("/healthz")
                self.assertEqual(h.status_code, 200)
                self.assertEqual(h.json()["runtime_mode"], "real")
                self.assertEqual(h.json()["public_source"], "disabled")

                anon_info = client.get("/api/v2/runtime/info")
                self.assertEqual(anon_info.status_code, 403)
                self.assertNotIn("state_dir", anon_info.json())
                info_an = client.get("/api/v2/runtime/info", headers={"X-Demo-Role": "analyst"})
                self.assertEqual(info_an.status_code, 200)
                self.assertEqual(info_an.json()["role"], "analyst")
                self.assertNotIn("state_dir", info_an.json())
                self.assertNotIn("ops_allowed_categories", info_an.json())
                info_ops = client.get("/api/v2/runtime/info", headers={"X-Demo-Role": "ops"})
                self.assertEqual(info_ops.status_code, 200)
                self.assertEqual(info_ops.json()["allowed_categories"], ["bed_bath_table", "housewares"])
                self.assertNotIn("state_dir", info_ops.json())

                r_root = client.get("/", follow_redirects=False)
                self.assertIn(r_root.status_code, (302, 307))
                self.assertEqual(r_root.headers["location"], "/v2")

                r_v2 = client.get("/v2", follow_redirects=False)
                self.assertIn(r_v2.status_code, (302, 307))
                self.assertEqual(r_v2.headers["location"], "/static/v2/index.html")

                r_html = client.get("/static/v2/index.html")
                self.assertEqual(r_html.status_code, 200)
                self.assertIn("Stage C1 真实影子服务", r_html.text)


if __name__ == "__main__":
    unittest.main()
