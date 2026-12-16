# -*- coding: utf-8 -*-
"""M5-04 业务图 checkpoint 生命周期离线单测（独立 SQLite 文件；零网络零 DB）：

- SqliteSaver 写入 → 连接关闭 → 重开同文件 → 新编译图 get_state 读回完整业务 state
  （preflight F1 同流程；get_state 属编译图而非 saver）；
- thread_id 隔离：同文件不同 thread 各自独立读回；
- checkpoint state 仅业务字段（无 configurable 资源键；JSON 可序列化）。
不验证多线程并发写同一文件（saver 限制，如实标注局限）。
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: E402

from agent.commerce import graph as grf  # noqa: E402
from agent.commerce.graph_state import STATE_FIELDS  # noqa: E402
from agent.commerce.nodes import default_fns  # noqa: E402

KB = "kb-stub-1"


def _snap():
    return {"d6": {"active_data_version": "dv", "physical_db": "db", "gate_state": "open",
                    "journal_state": "ok", "pointer_sha256": "x", "gate_sha256": "y"},
             "corpus": {"release_seq": 1, "corpus_version": "cv", "manifest_sha256": "c" * 64},
             "index": {"release_seq": 1, "index_version": "iv", "corpus_version": "cv",
                        "binding_sha256": "b", "manifest_sha256": "i" * 64}}


class StubAnalyzer:
    def answer(self, key):
        return SimpleNamespace(
            question_key=key, intent="month_pair_compare", params={"a": "2018-06"},
            executions=[{"sql": "SELECT 1", "columns": ["m", "revenue"],
                          "rows": [["2018-06", "100.0"]], "elapsed_ms": 5}],
            metrics_used=["m01_monthly_goods_revenue_delivered_brl"], exclusions=[],
            versions={})


class StubKnowledge:
    state = {"pointer": {"kb_version": KB, "release_seq": 3, "manifest_sha256": "a" * 64,
                          "dataset_id": "ds_stub"}}


class StubPlanner:
    def plan_question(self, q):
        return {"status": "ready",
                 "plan": {"contract": "commerce_m5/query_plan@1",
                           "plan_id": "qp_ck000000001", "chain": "monthly_ops",
                           "intent": "month_pair_compare", "question_raw": q,
                           "status": "ready",
                           "params": {"d07_question_key": "compare_2018_06_07"},
                           "evidence_policy": dict(cc.EVIDENCE_POLICY),
                           "rejected_reason": None},
                 "trace": {"counters": {"model_attempts": 1},
                            "kb": {"status": "ok", "kb_version": KB}}}


def _stub_runtime():
    return SimpleNamespace(analyzer=StubAnalyzer(),
                            retriever=SimpleNamespace(
                                mapping_state={"mapping": {}, "index_version": "iv",
                                                "dataset_id": "ds", "corpus_version": "cv"}),
                            corpus={}, key_map=cc.key_intent_map(),
                            kb_state=StubKnowledge.state)


def _offline_fns():
    fns = default_fns()
    fns["snapshot"] = _snap
    # KB 重读桩（生产默认=真实 01 load_state；离线测试不触真实 KB）
    fns["kb_load_state"] = lambda: {"pointer": {"kb_version": KB, "release_seq": 3,
                                                 "manifest_sha256": "a" * 64,
                                                 "dataset_id": "ds_stub"}}
    return fns


class TestCheckpointLifecycle(unittest.TestCase):
    def test_write_close_reopen_readback(self):
        with tempfile.TemporaryDirectory() as td:
            ck = Path(td) / "ckpt_graph.sqlite"
            conn = sqlite3.connect(str(ck), check_same_thread=False)
            saver = SqliteSaver(conn)
            app = grf.build_graph(checkpointer=saver)
            res = grf.run_commerce_graph("比较 2018 年 6 月与 7 月", "ct_ck_reopen0001",
                                          runtime=_stub_runtime(), planner=StubPlanner(),
                                          knowledge=StubKnowledge(), fns=_offline_fns(),
                                          checkpointer=saver, thread_id="ct_ck_reopen0001",
                                          app=app)
            self.assertEqual(res["status"], "complete_verified")
            conn.close()
            # 关闭重开：新连接/新 saver/新编译图（get_state 属编译图）
            reopen = grf.reopen_checkpoint_state(ck, "ct_ck_reopen0001")
            self.assertEqual(reopen["task_id"], "ct_ck_reopen0001")
            self.assertEqual(reopen["plan_status"], "ready")
            self.assertEqual(reopen["report_status"], "complete_verified")
            self.assertTrue(reopen["has_report"])
            self.assertIn("sql", reopen["steps"])
            self.assertIn("report", reopen["state_keys"])

    def test_thread_isolation_same_file(self):
        with tempfile.TemporaryDirectory() as td:
            ck = Path(td) / "ckpt_graph2.sqlite"
            conn = sqlite3.connect(str(ck), check_same_thread=False)
            saver = SqliteSaver(conn)
            app = grf.build_graph(checkpointer=saver)
            grf.run_commerce_graph("q1", "ct_ck_thread_aaa1", runtime=_stub_runtime(),
                                    planner=StubPlanner(), knowledge=StubKnowledge(),
                                    fns=_offline_fns(), checkpointer=saver,
                                    thread_id="ct_ck_thread_aaa1", app=app)
            grf.run_commerce_graph("q2", "ct_ck_thread_bbb2", runtime=_stub_runtime(),
                                    planner=StubPlanner(), knowledge=StubKnowledge(),
                                    fns=_offline_fns(), checkpointer=saver,
                                    thread_id="ct_ck_thread_bbb2", app=app)
            ra = grf.reopen_checkpoint_state(ck, "ct_ck_thread_aaa1")
            rb = grf.reopen_checkpoint_state(ck, "ct_ck_thread_bbb2")
            self.assertEqual(ra["task_id"], "ct_ck_thread_aaa1")
            self.assertEqual(rb["task_id"], "ct_ck_thread_bbb2")
            conn.close()

    def test_state_business_only(self):
        with tempfile.TemporaryDirectory() as td:
            ck = Path(td) / "ckpt_graph3.sqlite"
            conn = sqlite3.connect(str(ck), check_same_thread=False)
            saver = SqliteSaver(conn)
            app = grf.build_graph(checkpointer=saver)
            res = grf.run_commerce_graph("q", "ct_ck_pure000001",
                                          runtime=_stub_runtime(), planner=StubPlanner(),
                                          knowledge=StubKnowledge(), fns=_offline_fns(),
                                          checkpointer=saver, thread_id="ct_ck_pure000001",
                                          app=app)
            snap = app.get_state({"configurable": {"thread_id": "ct_ck_pure000001"}})
            values = snap.values or {}
            self.assertTrue(set(values.keys()) <= set(STATE_FIELDS))
            blob = json.dumps(values, ensure_ascii=False)  # 全 JSON 可序列化
            for forbidden in ("facade_ctx", "run_record", "api_key", "connection",
                               "cancel_check", "observer"):
                self.assertNotIn(forbidden, blob)
            conn.close()


if __name__ == "__main__":
    unittest.main()
