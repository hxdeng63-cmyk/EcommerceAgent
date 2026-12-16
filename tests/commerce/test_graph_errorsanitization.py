# -*- coding: utf-8 -*-
"""M5-04 round2 错误面修复离线回归（ROOT-M5-04-ERROR-MASK / ROOT-M5-04-ENTRYFAIL）。

合成 fixture（本测试文件字面量，经既有 m4_llm_client.register_secret 仅在本进程注册；
不读取任何真实 env 值）离线验证：
- 入口 snapshot 失败（带 out_dir）稳定返回 failed + 安全落盘，不因 None 自身崩溃；
- 入口 runtime/planner 资源初始化失败同面结构化；
- 图机制异常出口 mask（detail 经 mask_secrets；code 仅安全标量/类名）；
- planner 节点异常结构化（不冒泡裸对象）；节点正路径零 fixture；
- post 快照漂移出口 mask 且撤销成功报告面；
- 无效 task_id 沿原 ValueError 行为。
零网络零 DB；全部 stub 注入。修复前该文件在 v1 源上的等价探针=执行者C
Temp/m5_graph_error_sanitization/（F1 泄漏 + D1 crash 均已复现）。
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_contracts as cc  # noqa: E402
import commerce_facade as cf  # noqa: E402
import m4_llm_client as llmc  # noqa: E402
from agent.commerce import graph as grf  # noqa: E402
from agent.commerce.nodes import default_fns  # noqa: E402

FIXTURE = "SYNTH-AUTHOR-E-ROUND2-0f1e2d3c4b5a6978"  # 合成标记；非真实凭据、非任何 env 值
KB = "kb-stub-1"


def _snap(version: str = "dv"):
    return {"d6": {"active_data_version": version, "physical_db": "db", "gate_state": "open",
                    "journal_state": "ok", "pointer_sha256": "x", "gate_sha256": "y"},
             "corpus": {"release_seq": 1, "corpus_version": "cv", "manifest_sha256": "c" * 64},
             "index": {"release_seq": 1, "index_version": "iv", "corpus_version": "cv",
                        "binding_sha256": "b", "manifest_sha256": "i" * 64}}


class StubKnowledge:
    state = {"pointer": {"kb_version": KB, "release_seq": 3, "manifest_sha256": "a" * 64,
                          "dataset_id": "ds_stub"}}


class StubAnalyzer:
    def answer(self, key):
        return SimpleNamespace(
            question_key=key, intent="month_pair_compare", params={"a": "2018-06"},
            executions=[{"sql": "SELECT 1", "columns": ["m", "revenue"],
                          "rows": [["2018-06", "100.0"]], "elapsed_ms": 5}],
            metrics_used=["m01_monthly_goods_revenue_delivered_brl"], exclusions=[],
            versions={})


class StubPlannerReady:
    def plan_question(self, q):
        plan = {"contract": "commerce_m5/query_plan@1", "plan_id": "qp_san000000001",
                 "chain": "monthly_ops", "intent": "month_pair_compare",
                 "question_raw": q, "status": "ready",
                 "params": {"d07_question_key": "compare_2018_06_07"},
                 "evidence_policy": dict(cc.EVIDENCE_POLICY), "rejected_reason": None}
        return {"status": "ready", "plan": plan,
                 "trace": {"counters": {"model_attempts": 1},
                            "kb": {"status": "ok", "kb_version": KB}}}


class StubPlannerBoom:
    def plan_question(self, q):
        raise RuntimeError(f"planner blew up while drafting {FIXTURE} (synthetic)")


def _stub_runtime():
    return SimpleNamespace(analyzer=StubAnalyzer(),
                            retriever=SimpleNamespace(
                                mapping_state={"mapping": {}, "index_version": "iv",
                                                "dataset_id": "ds", "corpus_version": "cv"}),
                            corpus={}, key_map=cc.key_intent_map(),
                            kb_state=StubKnowledge.state)


def _offline_fns(**extra):
    fns = default_fns()
    fns["snapshot"] = _snap
    fns["kb_load_state"] = lambda: {"pointer": {"kb_version": KB, "release_seq": 3,
                                                 "manifest_sha256": "a" * 64,
                                                 "dataset_id": "ds_stub"}}
    fns.update(extra)
    return fns


def _scan_obj(obj, token: str) -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            for sub in _scan_obj(v, token):
                hits.append(f"{k}.{sub}")
            if isinstance(v, str) and token in v:
                hits.append(str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            for sub in _scan_obj(v, token):
                hits.append(f"[{i}].{sub}")
    elif isinstance(obj, str):
        if token in obj:
            hits.append("<str>")
    return hits


def _scan_dir(d: Path, token: str) -> list[str]:
    found = []
    if not d.exists():
        return found
    for p in sorted(d.rglob("*")):
        if p.is_file():
            try:
                if token in p.read_text(encoding="utf-8", errors="replace"):
                    found.append(p.name)
            except OSError:
                pass
    return found


class TestErrorSanitizationRound2(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._reg = llmc.register_secret(FIXTURE)
        masked = llmc.mask_secrets(f"prefix {FIXTURE} suffix")
        assert cls._reg is True and FIXTURE not in masked  # 掩码基线（masker 未改）

    def _assert_clean(self, res, od: Path):
        self.assertIsNotNone(res)
        ret_hits = _scan_obj(res, FIXTURE)
        disk_hits = _scan_dir(od, FIXTURE)
        self.assertEqual(ret_hits, [], f"返回面泄漏: {ret_hits}")
        self.assertEqual(disk_hits, [], f"落盘泄漏: {disk_hits}")

    # ---- ROOT-M5-04-ENTRYFAIL：入口快照失败带 out_dir 稳定返回 ----
    def test_entry_snapshot_fail_stable_failed_with_outdir(self):
        def bad_snapshot():
            raise RuntimeError(f"snapshot read failed at node entry {FIXTURE} (synthetic)")
        with tempfile.TemporaryDirectory() as td:
            od = Path(td) / "case_entry"
            res = grf.run_commerce_graph("q", "ct_sanentry000001",
                                          runtime=_stub_runtime(), planner=StubPlannerReady(),
                                          knowledge=StubKnowledge(),
                                          fns=_offline_fns(snapshot=bad_snapshot),
                                          out_dir=od)
            self.assertEqual(res["status"], "failed")          # 稳定返回，不 AttributeError
            err = res["decision"]["error"]
            self.assertEqual(err["code"], "SNAPSHOT_UNAVAILABLE")
            self.assertIn("***MASKED***", err["detail_masked"])
            self.assertEqual(err["node"], "entry")
            self.assertTrue((od / "decision.json").exists())   # 安全 artifacts 落盘
            self._assert_clean(res, od)

    # ---- ROOT-M5-04-ENTRYFAIL：runtime 资源初始化失败结构化 ----
    def test_entry_runtime_init_fail_structured(self):
        with tempfile.TemporaryDirectory() as td:
            boom = type("BoomRuntime", (), {"create": staticmethod(
                lambda: (_ for _ in ()).throw(
                    RuntimeError(f"doris registry load failed {FIXTURE}")))})
            with mock.patch.object(grf, "CommerceRuntime", boom):
                res = grf.run_commerce_graph("q", "ct_sanrtinit0001", runtime=None,
                                              fns=_offline_fns(), out_dir=Path(td) / "rt")
            self.assertEqual(res["status"], "failed")
            err = res["decision"]["error"]
            self.assertEqual(err["code"], "RESOURCE_INIT_FAILED")
            self.assertIn("***MASKED***", err["detail_masked"])
            self._assert_clean(res, Path(td) / "rt")

    # ---- ROOT-M5-04-ENTRYFAIL：planner 构造失败结构化 ----
    def test_entry_planner_init_fail_structured(self):
        with tempfile.TemporaryDirectory() as td:
            boom = type("BoomPlanner", (), {"__init__": lambda self, **kw: (_ for _ in ()).throw(
                RuntimeError(f"prompt load failed {FIXTURE}"))})
            with mock.patch("agent.commerce.planner.CommercePlanner", boom):
                res = grf.run_commerce_graph("q", "ct_sanplinit0001",
                                              runtime=_stub_runtime(), planner=None,
                                              knowledge=StubKnowledge(),
                                              fns=_offline_fns(), out_dir=Path(td) / "pl")
            self.assertEqual(res["status"], "failed")
            err = res["decision"]["error"]
            self.assertEqual(err["code"], "RESOURCE_INIT_FAILED")
            self.assertIn("***MASKED***", err["detail_masked"])
            self._assert_clean(res, Path(td) / "pl")

    # ---- ROOT-M5-04-ERROR-MASK：图机制出口 mask + code 安全标量 ----
    def test_graph_mechanism_error_masked(self):
        def boom_stream(*a, **k):
            raise RuntimeError(f"pregel loop failed on {FIXTURE} (synthetic)")
        fake_app = SimpleNamespace(stream=boom_stream)
        res = grf.run_commerce_graph("q", "ct_sanmech000001",
                                      runtime=_stub_runtime(), planner=StubPlannerReady(),
                                      knowledge=StubKnowledge(), fns=_offline_fns(),
                                      app=fake_app)
        self.assertEqual(res["status"], "failed")
        err = res["decision"]["error"]
        self.assertEqual(err["node"], "graph")
        self.assertEqual(err["code"], "RuntimeError")           # 类名，非对象/非裸文本
        self.assertIn("***MASKED***", err["detail_masked"])      # 既有 masker 真实遮蔽
        self.assertEqual(_scan_obj(res, FIXTURE), [])             # 返回面零泄漏（out_dir=None 无落盘）

    def test_graph_mechanism_code_object_downgraded_to_class_name(self):
        class WeirdCodeError(Exception):
            code = SimpleNamespace(repr_hint="not-a-scalar")     # 未知 SDK 对象当 code 的形态

        def boom_stream(*a, **k):
            raise WeirdCodeError(f"boom {FIXTURE}")
        fake_app = SimpleNamespace(stream=boom_stream)
        res = grf.run_commerce_graph("q", "ct_sancode000001",
                                      runtime=_stub_runtime(), planner=StubPlannerReady(),
                                      knowledge=StubKnowledge(), fns=_offline_fns(),
                                      app=fake_app)
        err = res["decision"]["error"]
        self.assertEqual(err["code"], "WeirdCodeError")          # 非 str code → 降级类名
        self.assertNotIn("repr_hint", err["code"])
        self.assertEqual(_scan_obj(res, FIXTURE), [])             # 返回面零泄漏

    # ---- ROOT-M5-04-ERROR-MASK：planner 节点异常结构化（原 F1 冒泡面收口） ----
    def test_planner_bubble_structured_masked_at_node(self):
        with tempfile.TemporaryDirectory() as td:
            od = Path(td) / "case_planner"
            res = grf.run_commerce_graph("q", "ct_sanplan000001",
                                          runtime=_stub_runtime(), planner=StubPlannerBoom(),
                                          knowledge=StubKnowledge(), fns=_offline_fns(),
                                          out_dir=od)
            self.assertEqual(res["status"], "failed")
            pe = res["decision"]["planner_error"] or {}
            self.assertEqual(pe.get("code"), "RuntimeError")
            self.assertIn("***MASKED***", pe.get("detail_masked", ""))
            self._assert_clean(res, od)                          # 原 F1：v1 在此泄漏 fixture

    # ---- post 漂移出口 mask + 撤销成功报告面 ----
    def test_post_snapshot_drift_masked_and_report_revoked(self):
        calls = {"n": 0}

        def drift_late():
            calls["n"] += 1
            if calls["n"] >= 3:  # call1=entry、call2=validator 一致；call3=post 漂移含 fixture
                return _snap(f"dv-drifted-{FIXTURE}")
            return _snap()
        with tempfile.TemporaryDirectory() as td:
            od = Path(td) / "case_post"
            res = grf.run_commerce_graph("q", "ct_sanpost000001",
                                          runtime=_stub_runtime(), planner=StubPlannerReady(),
                                          knowledge=StubKnowledge(),
                                          fns=_offline_fns(snapshot=drift_late), out_dir=od)
            self.assertEqual(res["status"], "failed")
            err = res["decision"]["error"]
            # str 型 e.code 优先（安全标量，语义更可诊断）：_require_same 抛 ReportAuditFailed
            self.assertEqual(err["code"], "REPORT_SNAPSHOT_DRIFT")
            self.assertIn("***MASKED***", err["detail_masked"])
            self.assertIsNone(res["decision"]["report_status"])  # 成功报告面已撤销
            self._assert_clean(res, od)

    # ---- 节点正路径：注册 fixture 存在时正常链零泄漏 ----
    def test_node_happy_path_no_fixture_anywhere(self):
        with tempfile.TemporaryDirectory() as td:
            od = Path(td) / "case_happy"
            res = grf.run_commerce_graph("比较 2018 年 6 月与 7 月", "ct_sanhappy00001",
                                          runtime=_stub_runtime(), planner=StubPlannerReady(),
                                          knowledge=StubKnowledge(), fns=_offline_fns(),
                                          out_dir=od)
            self.assertEqual(res["status"], "complete_verified")
            self._assert_clean(res, od)

    # ---- 输入校验：无效 task_id 沿原 ValueError（root 明确保留） ----
    def test_invalid_task_id_keeps_valueerror(self):
        with self.assertRaises(ValueError):
            grf.run_commerce_graph("q", "  ",
                                    runtime=_stub_runtime(), planner=StubPlannerReady(),
                                    fns=_offline_fns())
        with self.assertRaises(ValueError):
            grf.run_commerce_graph("q", None, runtime=_stub_runtime(),
                                    planner=StubPlannerReady(), fns=_offline_fns())


if __name__ == "__main__":
    unittest.main()
