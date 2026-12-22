"""U3-04 actual12：RT-09 修复回归（经营+知识混合答复保留知识口径）+ 历史输出隔离。

控制性（无模型/SQL）：以真实 knowledge_explain 的返回形态为夹具驱动真实生产接缝
（_supervisor_disciplined_factory 的包装/观测中间件、_knowledge_delivery_from_messages、
knowledge_section、_with_guard 拼装）。父草稿可含伪条目/错误文本——不得被当知识发布。"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_response import compose_response, knowledge_section  # noqa: E402

from services.unified_runtime import UnifiedRuntime, _knowledge_delivery_from_messages, _wrap_knowledge_subagent  # noqa: E402

KB_OK = {
    "kb_version": "commerce-m5-kb-v1",
    "dataset_id": "ds-x",
    "data_version": "v7",
    "entry_count_total": 56,
    "entries": [
        {
            "entry_id": "metric:d07:m01_goods_revenue_delivered_brl",
            "title": "商品销售额（已送达）",
            "ktype": "metric",
            "text": "口径：已送达订单的商品金额，BRL；" + "细则" * 300,
        },
        {
            "entry_id": "metric:d07:m02_valid_delivered_orders",
            "title": "有效已送达订单数",
            "ktype": "metric",
            "text": "口径：is_delivered=1 去重订单",
        },
    ],
    "note": "知识仅为语义参考",
}
KB_FAIL = {
    "error": "KNOWLEDGE_SEMANTIC_UNAVAILABLE",
    "detail": "Timeout",
    "kb_version": "commerce-m5-kb-v1",
    "dataset_id": "ds-x",
    "data_version": "v7",
    "degraded": True,
}


def _msg(cls, content, tool_calls=None, tool_call_id=None):
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    if cls == "Tool":
        return ToolMessage(content=content, tool_call_id=tool_call_id or "")
    m = {"AI": AIMessage, "Human": HumanMessage}[cls](content=content)
    if tool_calls:
        m.tool_calls = tool_calls
    return m


class TestKnowledgeCapture(unittest.TestCase):
    def test_wrapper_captures_kb_result_and_passes_through(self):
        cap = {"last": None, "by_call_id": {}}
        inner = SimpleNamespace(
            invoke=lambda state, config=None, **k: {"messages": [], "kb_result": KB_OK, "kb_error": False}
        )
        spec = _wrap_knowledge_subagent({"name": "business_knowledge_agent", "runnable": inner}, cap)
        r = spec["runnable"].invoke({"messages": []})
        self.assertEqual(r["kb_result"]["kb_version"], "commerce-m5-kb-v1")
        self.assertEqual(cap["last"]["kb_result"]["kb_version"], "commerce-m5-kb-v1")
        self.assertFalse(cap["last"]["kb_error"])
        # 非知识子层原样
        other = {"name": "web_research_agent", "runnable": inner}
        self.assertIs(_wrap_knowledge_subagent(other, cap), other)

    def test_middleware_links_call_id_to_capture(self):
        from services.unified_runtime import _KnowledgeCaptureMiddleware

        cap = {"last": None, "by_call_id": {}}
        m = _KnowledgeCaptureMiddleware(cap)

        def handler(req):
            cap["last"] = {"kb_result": KB_OK, "kb_error": False}
            return "msg"

        req = SimpleNamespace(
            tool_call={"name": "task", "args": {"subagent_type": "business_knowledge_agent"}, "id": "c1"}
        )
        m.wrap_tool_call(req, handler)
        self.assertEqual(
            cap["by_call_id"]["c1"]["kb_result"]["entries"][0]["entry_id"], "metric:d07:m01_goods_revenue_delivered_brl"
        )
        # 非知识 task 不关联
        req2 = SimpleNamespace(tool_call={"name": "task", "args": {"subagent_type": "web_research_agent"}, "id": "c2"})
        m.wrap_tool_call(req2, lambda r: "x")
        self.assertNotIn("c2", cap["by_call_id"])


class TestDeliveryFromMessages(unittest.TestCase):
    def _msgs(self, cid="c1", tgt="business_knowledge_agent"):
        return [
            _msg(
                "AI", "", tool_calls=[{"name": "task", "args": {"subagent_type": tgt}, "id": cid, "type": "tool_call"}]
            ),
            _msg("Tool", "ok", tool_call_id=cid),
        ]

    def test_positive_deterministic_section(self):
        cap = {"last": None, "by_call_id": {"c1": {"kb_result": KB_OK, "kb_error": False}}}
        kd = _knowledge_delivery_from_messages(self._msgs(), cap)
        self.assertTrue(kd["ok"])
        self.assertEqual(kd["kb_version"], "commerce-m5-kb-v1")
        self.assertEqual(
            [e["entry_id"] for e in kd["entries"]][:2],
            ["metric:d07:m01_goods_revenue_delivered_brl", "metric:d07:m02_valid_delivered_orders"],
        )
        self.assertTrue(kd["entries"][0]["text_truncated"])
        text, ok = knowledge_section(kd)
        self.assertTrue(ok)
        self.assertIn("metric:d07:m01_goods_revenue_delivered_brl", text)
        self.assertIn("commerce-m5-kb-v1", text)
        self.assertIn("ds-x", text)
        self.assertIn("正文已截断", text)
        self.assertIn("平台经营数值以上方已验证数字为准", text)
        self.assertLessEqual(len(kd["entries"][0]["text"]), 400)

    def test_routed_but_missing_result_is_partial(self):
        kd = _knowledge_delivery_from_messages(self._msgs(), {"last": None, "by_call_id": {}})
        self.assertFalse(kd["ok"])
        self.assertEqual(kd["reason"], "kb_result_missing_from_turn")
        text, ok = knowledge_section(kd)
        self.assertFalse(ok)
        self.assertIn("知识口径分部未交付", text)
        self.assertNotIn("metric:d07", text)

    def test_knowledge_failure_is_partial_with_error_code(self):
        cap = {"last": None, "by_call_id": {"c1": {"kb_result": KB_FAIL, "kb_error": True}}}
        kd = _knowledge_delivery_from_messages(self._msgs(), cap)
        self.assertFalse(kd["ok"])
        self.assertEqual(kd["reason"], "knowledge_subagent_failed")
        self.assertEqual(kd["error_code"], "KNOWLEDGE_SEMANTIC_UNAVAILABLE")
        self.assertEqual(kd["entries"], [])

    def test_untrusted_version_rejected(self):
        bad = dict(KB_OK, kb_version=None)
        cap = {"last": None, "by_call_id": {"c1": {"kb_result": bad, "kb_error": False}}}
        kd = _knowledge_delivery_from_messages(self._msgs(), cap)
        self.assertFalse(kd["ok"])
        self.assertEqual(kd["reason"], "kb_version_untrusted")

    def test_ambiguous_call_id_rejected(self):
        msgs = [
            _msg(
                "AI",
                "",
                tool_calls=[
                    {
                        "name": "task",
                        "args": {"subagent_type": "business_knowledge_agent"},
                        "id": "c1",
                        "type": "tool_call",
                    },
                    {"name": "task", "args": {"subagent_type": "web_research_agent"}, "id": "c1", "type": "tool_call"},
                ],
            )
        ]
        kd = _knowledge_delivery_from_messages(
            msgs, {"last": None, "by_call_id": {"c1": {"kb_result": KB_OK, "kb_error": False}}}
        )
        self.assertIsNone(kd)  # 歧义 ID 不构成可信知识调用

    def test_no_knowledge_route_returns_none(self):
        self.assertIsNone(
            _knowledge_delivery_from_messages(self._msgs(tgt="web_research_agent"), {"last": None, "by_call_id": {}})
        )
        self.assertIsNone(_knowledge_delivery_from_messages([], {"last": None, "by_call_id": {}}))


class TestFactoryHolderBinding(unittest.TestCase):
    """回归（actual12 真实缺陷）：_ask_supervisor 必须以关键字把 holder 传给工厂，
    否则 holder 被当作 base_factory、capture 永不回传 → 知识分部永远 missing。"""

    def test_factory_binds_holder_by_keyword(self):
        import inspect

        src = inspect.getsource(UnifiedRuntime._ask_supervisor)
        self.assertIn("_holder=_cap_holder", src)
        self.assertNotIn("_supervisor_disciplined_factory(_cap_holder)", src)
        h = {}
        f = UnifiedRuntime._supervisor_disciplined_factory(_holder=h)
        # 走到 create_agent 前的 holder 赋值：用一个最小 kw 触发 policy 检查之前的路径
        from agent.unified.budget import TurnBudget, TurnDeadline
        from agent.unified.specialists import build_turn_subagents
        from agent.unified.tool_policy import parent_policy

        b = TurnBudget(turn_id="turn_" + "b" * 32)
        d = TurnDeadline(b.turn_id)
        subs = build_turn_subagents(capability="auto", budget=b, deadline=d, model_name=None)
        try:
            f(
                model=None,
                subagents=subs,
                backend=None,
                middleware=[parent_policy("p", budget=b, deadline=d)],
                system_prompt="",
            )
        except Exception:
            pass
        self.assertIn("capture", h, "factory 必须把本轮 capture 放回 holder")
        self.assertEqual(h["capture"], {"last": None, "by_call_id": {}})


class TestGuardComposition(unittest.TestCase):
    """经营数字成功 + 知识分部：compose_response 状态与 unavailable 如实。"""

    def _resp(self, kd_ok, kd_reason=None):
        kd = (
            {
                "routed": True,
                "ok": True,
                "kb_version": "commerce-m5-kb-v1",
                "dataset_id": "ds-x",
                "data_version": "v7",
                "entries": KB_OK["entries"],
            }
            if kd_ok
            else {"routed": True, "ok": False, "reason": kd_reason or "kb_result_missing_from_turn", "entries": []}
        )
        parts = [{"part_id": "part_knowledge", "kind": "kb", "required": True, "evidence_ok": kd_ok}]
        tmp = Path(tempfile.mkdtemp()) / "report.json"
        tmp.write_text("{}", encoding="utf-8")
        sha = hashlib.sha256(tmp.read_bytes()).hexdigest()
        resp = compose_response(
            request_id="t",
            core_factrefs=[],
            main_sections={"intro": "i", "narrative": "父草稿", "background": ""},
            deterministic_summary=True,
            delivery={"knowledge": kd},
            mixed_parts=parts,
        )
        return resp, kd

    def test_knowledge_ok_does_not_fail_commerce(self):
        resp, _ = self._resp(True)
        self.assertEqual(resp["status"], "published")
        self.assertTrue(all(p["ok"] for p in resp["parts"] if p["part_id"] == "part_knowledge"))

    def test_knowledge_failed_is_partial_not_false_success(self):
        resp, _ = self._resp(False)
        self.assertEqual(resp["status"], "partial_failure")
        self.assertTrue(any(not p["ok"] and p["part_id"] == "part_knowledge" for p in resp["parts"]))
        self.assertTrue(resp["unavailable"])


class TestHistoricalOutputIsolation(unittest.TestCase):
    """历史重评分：输出不得落在历史输入目录内，不得覆盖原件；拒绝发生在写之前。"""

    def test_refuses_out_inside_input_dir_before_writing(self):
        d = Path(tempfile.mkdtemp(prefix="u304_hist_"))
        inp = d / "formal_x"
        inp.mkdir()
        (inp / "case_A.json").write_text('{"case_id":"A"}', encoding="utf-8")
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inp.iterdir()}
        out = inp / "score_summary_historical_u3_04.json"
        r = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(REPO / "evaluation/unified/score_u3_04_v1.py"),
                "--run-dir",
                str(inp),
                "--historical",
                "--out",
                str(out),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            cwd=str(REPO),
        )
        after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inp.iterdir()}
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("refuse", (r.stderr + r.stdout).lower())
        self.assertEqual(before, after, "拒绝必须发生在写之前，输入目录不得有任何新文件/改动")
        self.assertFalse(out.exists())

    def test_refuses_default_out_inside_input_dir(self):
        d = Path(tempfile.mkdtemp(prefix="u304_hist2_"))
        inp = d / "formal_y"
        inp.mkdir()
        (inp / "case_A.json").write_text("{}", encoding="utf-8")
        before = sorted(p.name for p in inp.iterdir())
        r = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(REPO / "evaluation/unified/score_u3_04_v1.py"),
                "--run-dir",
                str(inp),
                "--historical",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            cwd=str(REPO),
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(sorted(p.name for p in inp.iterdir()), before)

    def test_accepts_outside_and_refuses_overwrite(self):
        d = Path(tempfile.mkdtemp(prefix="u304_hist3_"))
        inp = d / "formal_z"
        inp.mkdir()
        (inp / "case_A.json").write_text("{}", encoding="utf-8")
        out = d / "new_results" / "summary.json"
        out.parent.mkdir()
        out.write_text('{"keep":1}', encoding="utf-8")
        h = hashlib.sha256(out.read_bytes()).hexdigest()
        r = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(REPO / "evaluation/unified/score_u3_04_v1.py"),
                "--run-dir",
                str(inp),
                "--historical",
                "--out",
                str(out),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            cwd=str(REPO),
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(), h, "不得覆盖已存在文件")
        out2 = d / "new_results" / "summary2.json"
        r2 = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(REPO / "evaluation/unified/score_u3_04_v1.py"),
                "--run-dir",
                str(inp),
                "--historical",
                "--out",
                str(out2),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            cwd=str(REPO),
        )
        self.assertEqual(r2.returncode, 0, r2.stderr[-400:])
        self.assertTrue(out2.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
