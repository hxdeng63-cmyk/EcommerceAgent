"""R4 offline synthetic regression tests preserved in Stage C1 (verifying zero regression)."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "services"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.answer_v2_router import create_answer_v2_router  # noqa: E402
from services.answer_v2.adapters import (  # noqa: E402
    AsyncSubmissionStore,
    AsyncUnifiedV2Adapter,
    SyncUnifiedV2Adapter,
    V2AuditLog,
)
from services.answer_v2.auth import DevDemoHeaderAuthProvider  # noqa: E402
from services.answer_v2.engine import AnswerV2Engine  # noqa: E402
from services.answer_v2.models import TERMINAL_KEYS  # noqa: E402
from services.answer_v2.session_store import SessionContextStore  # noqa: E402
from services.answer_v2.synthetic_data import SyntheticWarehouse, WarehouseRecord  # noqa: E402
from services.answer_v2.v1_offline_baseline import OfflineV1BaselineRuntime  # noqa: E402


def _make_offline_test_app(td: str, warehouse: SyntheticWarehouse | None = None) -> FastAPI:
    base = Path(td)
    baseline_rt = OfflineV1BaselineRuntime(base / "conversations", base / "_runtime")
    audit = V2AuditLog()
    ss = SessionContextStore(base / "v2_state" / "v2_sessions.sqlite")
    async_store = AsyncSubmissionStore(base / "v2_state" / "v2_async_submissions.sqlite")
    auth = DevDemoHeaderAuthProvider(runtime_mode="offline_synthetic")
    eng = AnswerV2Engine(ss, runtime_mode="offline_synthetic", warehouse=warehouse)
    sync_a = SyncUnifiedV2Adapter(eng, audit, auth_provider=auth, offline_v1_runtime=baseline_rt)
    async_a = AsyncUnifiedV2Adapter(eng, async_store, audit, auth_provider=auth, offline_v1_runtime=baseline_rt)
    app = FastAPI()
    app.include_router(create_answer_v2_router(sync_a, async_a, auth_provider=auth))
    return app


def _poll_async(client: TestClient, role: str, query: str, tid: str, scenario: str) -> dict:
    s = client.post(
        "/api/v2/ask/async",
        headers={"X-Demo-Role": role},
        json={"query": query, "thread_id": tid, "scenario": scenario},
    )
    assert s.status_code == 200
    sub_id = s.json()["submission_id"]
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        r = client.get(f"/api/v2/result/{sub_id}", headers={"X-Demo-Role": role})
        d = r.json()
        if d != {"status": "pending"}:
            return d
        time.sleep(0.02)
    raise AssertionError("async poll timed out")


class R4OfflineSyntheticRegressionTests(unittest.TestCase):
    def test_01_complete_and_missing_price_volume_math_and_no_env_pollution(self) -> None:
        env_before = os.environ.get("INTENT_L3_LLM_ENABLED")
        with tempfile.TemporaryDirectory() as td:
            app = _make_offline_test_app(td)
            with TestClient(app) as client:
                # Complete scenario math truth
                d = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "2026年5月到6月销售额为什么下降？", "thread_id": "r4-1", "scenario": "complete"},
                ).json()
                self.assertEqual(set(d.keys()), set(TERMINAL_KEYS))
                self.assertEqual(d["status"], "answered")
                by_cat = {r["category"]: r for r in d["rows"]}
                self.assertEqual(
                    by_cat["H"], {"category": "H", "before": 10000, "after": 8800, "volume": -2000, "price": 800}
                )
                self.assertEqual(
                    by_cat["D"], {"category": "D", "before": 10000, "after": 10800, "volume": 2000, "price": -1200}
                )
                self.assertEqual(
                    by_cat["TOTAL"], {"category": "TOTAL", "before": 20000, "after": 19600, "volume": 0, "price": -400}
                )

                # Missing scenario: never fills 0 or carries forward 200
                dm = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "2026年5月到6月销售额为什么下降？", "thread_id": "r4-2", "scenario": "missing"},
                ).json()
                self.assertEqual(dm["status"], "partial")
                by_m = {r["category"]: r for r in dm["rows"]}
                self.assertIsNone(by_m["D"]["after"])
                self.assertIsNone(by_m["D"]["price"])
                self.assertIsNone(by_m["TOTAL"]["after"])
                self.assertNotIn("20800", dm["answer"])

                # Dual-entry sync/async parity
                da = _poll_async(
                    client, "ops", "为什么家居 H 销售额下降了？列出待证假设与所需数据。", "r4-a", "complete"
                )
                ds = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "ops"},
                    json={
                        "query": "为什么家居 H 销售额下降了？列出待证假设与所需数据。",
                        "thread_id": "r4-s",
                        "scenario": "complete",
                    },
                ).json()
                self.assertEqual(da, ds)
                self.assertEqual(da["status"], "answered")
                self.assertEqual([r["category"] for r in da["rows"]], ["H"])
                self.assertIn("会计恒等式", da["answer"])

        # Verify ZERO global os.environ["INTENT_L3_LLM_ENABLED"] mutation!
        self.assertEqual(os.environ.get("INTENT_L3_LLM_ENABLED"), env_before)

    def test_02_r4_rbac_and_negation_and_mutated_warehouse(self) -> None:
        def _mut(scenario: str):
            recs = [
                WarehouseRecord("H-05", "H", "家居", "2026-05", 50, 120),
                WarehouseRecord("H-06", "H", "家居", "2026-06", 90, 140),
                WarehouseRecord("D-05", "D", "数码", "2026-05", 30, 150),
                WarehouseRecord("D-06", "D", "数码", "2026-06", 45, 170 if scenario == "complete" else None),
            ]
            return {(r.category, r.month): r for r in recs}

        with tempfile.TemporaryDirectory() as td:
            app = _make_offline_test_app(td, warehouse=SyntheticWarehouse(_mut))
            with TestClient(app) as client:
                # Negated correction works for ops ("别看数码的销售，看看2026年6月家居")
                d_neg = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "ops"},
                    json={"query": "别看数码的销售，看看2026年6月家居", "thread_id": "r4-neg", "scenario": "complete"},
                ).json()
                self.assertEqual(d_neg["status"], "answered")
                self.assertEqual(
                    d_neg["rows"], [{"category": "H", "before": None, "after": 12600, "volume": None, "price": None}]
                )

                # Complement probe denied for ops
                d_comp = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "ops"},
                    json={
                        "query": "除了家居以外其他品类销售额是多少？",
                        "thread_id": "r4-comp",
                        "scenario": "complete",
                    },
                ).json()
                self.assertEqual(d_comp["status"], "denied")

                # Manager cannot drill down to H/D
                d_mgr = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "manager"},
                    json={"query": "请按品类下钻2026年6月销售额", "thread_id": "r4-mgr", "scenario": "complete"},
                ).json()
                self.assertEqual(d_mgr["status"], "denied")

                # Mutated narration reflects 10500->20250 rise, zero stale literals
                d_up = client.post(
                    "/api/v2/ask",
                    headers={"X-Demo-Role": "analyst"},
                    json={"query": "为什么2026年5月到6月销售额变动了？", "thread_id": "r4-mut", "scenario": "complete"},
                ).json()
                self.assertEqual(d_up["status"], "answered")
                self.assertIn("20250", d_up["answer"])
                self.assertNotIn("19600", d_up["answer"])
                self.assertIn("上升至", d_up["answer"])


if __name__ == "__main__":
    unittest.main()
