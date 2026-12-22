"""M5-03 planner 流程离线单测（stub 模型/KB；零网络零 DB）：

- 锚定校验只降级真实 draft、不选链；计数分列；question_raw 原样绑定；
- 失败显式（无响应/无效 JSON/闸拒绝）；KB fail-closed 不阻断注册表权威面。
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)

from commerce_model import CommerceModel  # noqa: E402

from agent.commerce.planner import CommercePlanner, extract_anchors  # noqa: E402


class StubModel:
    """可脚本化的模型 stub：statuses 队列；attempt_counter 模拟调用前计数。"""

    def __init__(self, parsed_queue, ok_flags=None):
        self.queue = list(parsed_queue)
        self.ok_flags = list(ok_flags) if ok_flags else [True] * max(1, len(self.queue))
        self.attempt_counter = 0

    def identity(self):
        return {
            "model": "stub-model",
            "model_source": "test",
            "base_url_source": "test",
            "timeout_s": 30.0,
            "max_attempts": 2,
            "transport": "stub",
        }

    def draft_with_repair(self, messages, validate, **kw):
        out = {
            "status": "invalid",
            "error_code": "MODEL_DRAFT_INVALID",
            "detail": "stub",
            "calls": [],
            "attempt_count": 0,
            "parsed_masked": None,
            "draft_parse_ok": False,
        }
        for i, parsed in enumerate(self.queue):
            self.attempt_counter += 1  # 调用前计数
            ok = self.ok_flags[i] if i < len(self.ok_flags) else True
            out["calls"].append({"attempt_no": self.attempt_counter, "ok": ok})
            if not ok:
                out.update(
                    {
                        "status": "unavailable",
                        "error_code": "MODEL_CALL_FAILED",
                        "detail": "stub transport down",
                        "attempt_count": self.attempt_counter,
                    }
                )
                return out
            fb = validate(parsed)
            if fb is None:
                out.update(
                    {
                        "status": "ok",
                        "parsed": parsed,
                        "content": "json",
                        "repair_used": i > 0,
                        "attempt_count": self.attempt_counter,
                    }
                )
                return out
            out["detail"] = fb
            out["draft_parse_ok"] = True
            out["parsed_masked"] = json.dumps(parsed, ensure_ascii=False)[:200]
        out["attempt_count"] = self.attempt_counter
        return out


class KBFailed(Exception):
    def __init__(self):
        self.code = "KNOWLEDGE_GATE_CLOSED"
        self.detail = "stub closed"
        super().__init__(self.code)


class StubKnowledge:
    """KB stub：可切换 ok/fail。"""

    def __init__(self, fail=False):
        self.fail = fail
        self.state = {"pointer": {"kb_version": "kb-stub-1"}}

    def query(self, ktype, question, **kw):
        if self.fail:
            raise KBFailed()
        return {
            "status": "ok",
            "entries": [{"entry_id": "method:x", "title": "t", "text": "body"}],
            "provenance": {"kb_version": "kb-stub-1"},
        }


def _l_ready_draft(months=None, states=None, categories=None):
    d = {
        "status": "ready",
        "chain": "logistics_bad_review",
        "intent": "logistics_late_vs_on_time_bad_review",
        "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
        "needs_reviews": True,
    }
    if months:
        d["months"] = months
    if states:
        d["states"] = states
    if categories:
        d["categories"] = categories
    return d


def _planner(parsed_queue, ok_flags=None, kb_fail=False):
    return CommercePlanner(model=StubModel(parsed_queue, ok_flags), knowledge=StubKnowledge(fail=kb_fail))


class TestAnchors(unittest.TestCase):
    def test_extract_anchors_basic(self):
        a = extract_anchors("2018年6月 SP 州 watches_gifts 品类差评率，上个月怎么样？2018-07")
        self.assertEqual(a.months, ["2018-06", "2018-07"])
        self.assertEqual(a.states, ["SP"])
        self.assertIn("watches_gifts", a.categories)
        self.assertTrue(a.relative_time)

    def test_extract_anchors_ignores_non_uf_uppercase(self):
        a = extract_anchors("分析 OK 指标")
        self.assertEqual(a.states, [])  # OK 非 UF

    def test_extract_anchors_bare_month_inherits_year(self):
        a = extract_anchors("比较2018年6月与7月的销售额")
        self.assertEqual(a.months, ["2018-06", "2018-07"])

    def test_extract_anchors_no_inherit_without_connector(self):
        a = extract_anchors("2018年6月的数据，另外看看3月的报表格式")
        self.assertEqual(a.months, ["2018-06"])  # 无连接词不继承（保守）

    # ---------- B2：ASCII 码紧贴中文（Unicode \b 盲区修复） ----------
    def test_b2_uf_tight_chinese(self):
        a = extract_anchors("对比2018年7月SP州延迟订单与准时订单的差评率")
        self.assertEqual(a.states, ["SP"])
        self.assertEqual(a.months, ["2018-07"])

    def test_b2_uf_after_chinese(self):
        a = extract_anchors("州SP的差评率")
        self.assertEqual(a.states, ["SP"])

    def test_b2_category_tight_chinese(self):
        a = extract_anchors("2018年7月watches_gifts品类的差评率")
        self.assertIn("watches_gifts", a.categories)

    def test_b2_dates_tight_chinese(self):
        a = extract_anchors("统计2018-07-01至2018-07-31的差评率")
        self.assertEqual(a.dates, ["2018-07-01", "2018-07-31"])
        self.assertEqual(a.months, [])  # 完整日期不重复计为月份锚

    def test_b2_ascii_word_letters_not_uf(self):
        a = extract_anchors("DISPLAY 屏的数据")
        self.assertEqual(a.states, [])  # 嵌在 ASCII 单词内的字母不误认 UF

    def test_b2_month_range_spaced_dash(self):
        a = extract_anchors("2018-07 - 2018-08 差评率对比")
        self.assertEqual(a.months, ["2018-07", "2018-08"])  # 间隔写法不误判为完整日期

    def test_b2_wrong_state_no_space_downgrades(self):
        q = "对比2018年7月SP州延迟订单与准时订单的差评率"
        r = _planner([_l_ready_draft(months=["2018-07"], states=["RJ"])]).plan_question(q)
        self.assertEqual(r["status"], "clarify")  # 错州（紧贴中文）必须被锚定拦截
        self.assertEqual(r["plan"]["clarifications"][0]["code"], "MISSING_CATEGORY")

    def test_b2_missing_state_no_space_downgrades(self):
        q = "对比2018年7月SP州延迟订单与准时订单的差评率"
        r = _planner([_l_ready_draft(months=["2018-07"])]).plan_question(q)
        self.assertEqual(r["status"], "clarify")  # 漏州（紧贴中文）必须被锚定拦截

    def test_b2_wrong_category_no_space_downgrades(self):
        q = "对比2018年7月watches_gifts品类的差评率"
        r = _planner([_l_ready_draft(months=["2018-07"], categories=["health_beauty"])]).plan_question(q)
        self.assertEqual(r["status"], "clarify")  # 错品类（紧贴中文）必须被锚定拦截

    def test_b2_correct_conditions_no_space_pass(self):
        q = "对比2018年7月SP州watches_gifts品类的延迟与准时差评率"
        r = _planner([_l_ready_draft(months=["2018-07"], states=["SP"], categories=["watches_gifts"])]).plan_question(q)
        self.assertEqual(r["status"], "ready")
        self.assertEqual(r["trace"]["counters"]["anchoring_enforced"], 0)


class TestDateWindowAnchoring(unittest.TestCase):
    """ROOT-M5-03-DATEWINDOW：用户明示 ISO 起止 + 半开语义逐项校验真实 draft.window。

    只验证真实 draft；不替模型补窗口/换全量；沿 00 既有 clarify 码降级；无题目硬编码。
    """

    Q_C = (
        "请对比 2018-07-01 至 2018-08-01（截止日期不含，半开区间）内，配送超时与准时订单的差评率对比，并给出评论证据。"
    )

    def _win_draft(self, window=None):
        d = {
            "status": "ready",
            "chain": "logistics_bad_review",
            "intent": "logistics_late_vs_on_time_bad_review",
            "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
            "needs_reviews": True,
        }
        if window:
            d["window"] = window
        return d

    def test_c_repro_wrong_window_downgrades(self):
        r = _planner([self._win_draft({"start": "2018-06-01", "end_exclusive": "2018-09-01"})]).plan_question(self.Q_C)
        self.assertEqual(r["status"], "clarify")
        self.assertEqual(r["plan"]["clarifications"][0]["code"], "MISSING_MONTH")

    def test_c_repro_missing_window_downgrades(self):
        r = _planner([self._win_draft()]).plan_question(self.Q_C)
        self.assertEqual(r["status"], "clarify")

    def test_c_repro_correct_window_ready_preserved(self):
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(self.Q_C)
        self.assertEqual(r["status"], "ready")
        self.assertEqual(r["plan"]["params"]["window"], {"start": "2018-07-01", "end_exclusive": "2018-08-01"})
        self.assertEqual(r["trace"]["counters"]["anchoring_enforced"], 0)

    def test_tight_dates_no_marker_ambiguous_clarify(self):
        q = "统计2018-07-01至2018-07-31的差评率"
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-07-31"})]).plan_question(q)
        self.assertEqual(r["status"], "clarify")  # 端点语义不明→澄清，不代用户假定

    def test_inclusive_marker_clarify(self):
        q = "统计2018-07-01至2018-07-31（闭区间，含截止）的差评率"
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(q)
        self.assertEqual(r["status"], "clarify")  # 含截止口径不代改，请用户按半开重述

    def test_invalid_order_clarify(self):
        q = "统计2018-08-01至2018-07-01（截止日期不含）的差评率"
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(q)
        self.assertEqual(r["status"], "clarify")

    def test_single_date_clarify(self):
        q = "统计2018-07-01当天的差评率（截止日期不含）"
        r = _planner([self._win_draft()]).plan_question(q)
        self.assertEqual(r["status"], "clarify")

    def test_monthly_with_dates_unsupported(self):
        draft = {
            "status": "ready",
            "chain": "monthly_ops",
            "intent": "month_overview",
            "d07_question_key": "month_overview_2018_06",
        }
        r = _planner([draft]).plan_question("2018-06-01至2018-06-30（截止日期不含）的营业概况")
        self.assertEqual(r["status"], "unsupported")
        self.assertEqual(r["plan"]["rejected_reason"], "OUT_OF_SCOPE_FIELD")

    def test_window_with_states_monthly_conditions_coexist(self):
        q = "2018年7月SP州watches_gifts品类2018-07-01至2018-08-01（截止日期不含）延迟与准时差评率对比"
        d = self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})
        d["months"] = ["2018-07"]
        d["states"] = ["SP"]
        d["categories"] = ["watches_gifts"]
        r = _planner([d]).plan_question(q)
        self.assertEqual(r["status"], "ready")  # 多条件逐项承接，互不遮蔽

    def test_window_right_but_months_wrong_downgrades(self):
        q = "2018年6月SP州2018-07-01至2018-08-01（截止日期不含）延迟与准时差评率对比"
        d = self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})
        d["months"] = ["2018-07"]
        d["states"] = ["SP"]
        r = _planner([d]).plan_question(q)
        self.assertEqual(r["status"], "clarify")  # 窗口对但月份错→月份规则独立生效，不静默忽略


class TestDateMarkerSemantics(unittest.TestCase):
    """ROOT-M5-03-DATE-MARKERS：端点语义族分类（顺序掩码防正负词互撞）+ 承接分支。

    半开（起含止不含）=唯一可承接口径；开区间/排除起点、闭区间、自相矛盾、不明 → 一律 clarify。
    """

    Q_OPEN = (
        "请对比2018-07-01至2018-08-01（不含起点和终点，开区间）内，"
        "配送超时与准时订单的差评率并给出评论证据。"
    )  # root 原样 repro

    def _win_draft(self, window=None):
        d = {
            "status": "ready",
            "chain": "logistics_bad_review",
            "intent": "logistics_late_vs_on_time_bad_review",
            "compare": {"group_a": {"logistics": "late"}, "group_b": {"logistics": "on_time"}},
            "needs_reviews": True,
        }
        if window:
            d["window"] = window
        return d

    def test_classifier_families(self):
        from agent.commerce.planner import _endpoint_semantics

        self.assertEqual(_endpoint_semantics("（截止日期不含，半开区间）"), {"half_open"})
        self.assertEqual(_endpoint_semantics("（半开）"), {"half_open"})
        self.assertEqual(_endpoint_semantics("（不含截止）"), {"half_open"})  # 不被「含截止」子串污染
        self.assertEqual(_endpoint_semantics("（起含止不含）"), {"half_open"})
        self.assertEqual(_endpoint_semantics("（不含起点和终点，开区间）"), {"open"})
        self.assertEqual(_endpoint_semantics("（开区间）"), {"open"})
        self.assertEqual(_endpoint_semantics("（排除起点）"), {"open"})
        self.assertEqual(_endpoint_semantics("（闭区间，含截止）"), {"inclusive"})
        self.assertEqual(_endpoint_semantics("（含截止）"), {"inclusive"})  # 不被「不含截止」干扰
        self.assertEqual(_endpoint_semantics("（半开并闭区间）"), {"half_open", "inclusive"})  # 矛盾双命中
        self.assertEqual(_endpoint_semantics("（尽快）"), set())  # 语义不明

    def test_root_repro_open_interval_clarify(self):
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(
            self.Q_OPEN
        )
        self.assertEqual(r["status"], "clarify")  # 开区间排除起点：正确窗口也不承接（修复点）
        self.assertEqual(r["plan"]["clarifications"][0]["code"], "MISSING_MONTH")
        self.assertIn("开区间", r["trace"]["anchoring"]["violations"][0])

    def test_open_variant_without_kaijiquan_clarify(self):
        q = "请对比2018-07-01至2018-08-01（不含起点和终点）内延迟与准时差评率对比"
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(q)
        self.assertEqual(r["status"], "clarify")

    def test_half_open_still_carried(self):
        q = (
            "请对比 2018-07-01 至 2018-08-01（截止日期不含，半开区间）内，"
            "配送超时与准时订单的差评率对比，并给出评论证据。"
        )
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(q)
        self.assertEqual(r["status"], "ready")  # 真·半开不被「开区间」子串误拒

    def test_bu_han_jiezhi_still_carried(self):
        q = "请对比2018-07-01至2018-08-01（不含截止）内延迟与准时差评率对比"
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(q)
        self.assertEqual(r["status"], "ready")  # 「不含截止」不被「含截止」子串误判为闭区间

    def test_contradiction_markers_clarify(self):
        q = "请对比2018-07-01至2018-08-01（半开并闭区间）内延迟与准时差评率对比"
        r = _planner([self._win_draft({"start": "2018-07-01", "end_exclusive": "2018-08-01"})]).plan_question(q)
        self.assertEqual(r["status"], "clarify")  # 任一标志命中不得 ready（矛盾必须澄清）

    def test_wrong_window_half_open_still_clarify(self):
        q = (
            "请对比 2018-07-01 至 2018-08-01（截止日期不含，半开区间）内，"
            "配送超时与准时订单的差评率对比，并给出评论证据。"
        )
        r = _planner([self._win_draft({"start": "2018-06-01", "end_exclusive": "2018-09-01"})]).plan_question(q)
        self.assertEqual(r["status"], "clarify")

    def test_missing_window_half_open_still_clarify(self):
        q = (
            "请对比 2018-07-01 至 2018-08-01（截止日期不含，半开区间）内，"
            "配送超时与准时订单的差评率对比，并给出评论证据。"
        )
        r = _planner([self._win_draft()]).plan_question(q)
        self.assertEqual(r["status"], "clarify")


class TestPerInvocationCounting(unittest.TestCase):
    """N7/root 授权最小修正：同实例两次 invocation，per-invocation 计数=本次真实发送前增量
    （=calls 条数），实例累计字段独立可解释。故障注入于 _call_once（零网络）。"""

    def _model_with_scripted_calls(self, script):
        """script: 每次 _call_once 依次弹出的 (ok, content_or_none)。"""

        inst = CommerceModel.__new__(CommerceModel)  # 绕过网络初始化
        inst.attempt_counter = 0
        inst.model = "stub"
        inst.base_url = "http://stub"
        inst.model_source = "test"
        inst.base_url_source = "test"
        seq = {"i": 0}

        def fake_call_once(messages, *, temperature, max_tokens):
            ok, content = script[min(seq["i"], len(script) - 1)]
            seq["i"] += 1
            inst.attempt_counter += 1  # 发送前增量（真实口径）
            rec = {
                "attempt_no": inst.attempt_counter,
                "ok": ok,
                "request_count": inst.attempt_counter,
                "request_summary": {},
                "attempts": (
                    [{"finish_reason": "stop", "http_status": 200, "content": content}]
                    if ok
                    else [{"error": {"error_type": "ReadTimeout"}}]
                ),
                "prompt_digest": {},
            }
            if ok:
                rec["content_chars"] = len(content or "")
            return rec

        inst._call_once = fake_call_once
        return inst

    def _validate_pass(self, parsed):
        return None

    def test_two_invocations_same_instance_counts_isolated(self):
        m = self._model_with_scripted_calls(
            [
                (True, '{"a": 1}'),  # invocation1：1 次即过
                (False, None),  # invocation2：第 1 次传输失败
                (True, '{"a": 1}'),  # invocation2：第 2 次重试过
            ]
        )
        r1 = m.draft_with_repair([{"role": "user", "content": "q1"}], self._validate_pass)
        self.assertEqual(r1["attempt_count"], 1)  # 本次真实增量
        self.assertEqual(r1["instance_attempt_total"], 1)
        self.assertEqual(len(r1["calls"]), 1)
        self.assertEqual(r1["calls"][0]["attempt_no_in_invocation"], 1)
        r2 = m.draft_with_repair([{"role": "user", "content": "q2"}], self._validate_pass)
        self.assertEqual(r2["attempt_count"], 2)  # 不被实例累计污染（修复点）
        self.assertEqual(r2["instance_attempt_total"], 3)  # 实例累计独立可解释
        self.assertEqual(len(r2["calls"]), 2)
        self.assertEqual([c["attempt_no_in_invocation"] for c in r2["calls"]], [1, 2])


class TestSourceFingerprints(unittest.TestCase):
    def test_trace_records_source_fingerprints(self):
        q = "2018-07 延迟与准时差评率对比并给评论证据"
        r = _planner([_l_ready_draft(months=["2018-07"])]).plan_question(q)
        fp = r["trace"].get("source_fingerprints") or {}
        for k in (
            "agent/commerce/planner.py",
            "agent/commerce/schemas.py",
            "services/commerce_model.py",
            "prompt/commerce/planner_system.md",
            "scripts/smoke/commerce_question.py",
        ):
            self.assertIn(k, fp)
            self.assertTrue(re.fullmatch(r"[0-9a-f]{64}|<missing>", fp[k] or ""), k)
        # 逐跑源归属：与磁盘实算一致（当次执行生成）
        import hashlib
        from pathlib import Path as _P

        root = _P(__file__).resolve().parents[2]
        self.assertEqual(
            fp["agent/commerce/planner.py"],
            hashlib.sha256((root / "agent/commerce/planner.py").read_bytes()).hexdigest(),
        )


class TestReadyFlow(unittest.TestCase):
    def test_ready_logistics_passes_gate_and_counts(self):
        q = "2018-07 SP 州延迟与准时订单差评率对比并给评论证据"
        r = _planner([_l_ready_draft(months=["2018-07"], states=["SP"])]).plan_question(q)
        self.assertEqual(r["status"], "ready")
        plan = r["plan"]
        self.assertEqual(plan["question_raw"], q)  # 原始问句原样绑定
        self.assertEqual(plan["params"]["months"], ["2018-07"])
        self.assertEqual(plan["params"]["states"], ["SP"])
        self.assertTrue(plan["params"]["needs_reviews"])
        self.assertTrue(plan["plan_id"].startswith("qp_"))
        self.assertEqual(len(plan["plan_id"]), 15)
        c = r["trace"]["counters"]
        self.assertEqual(c["model_attempts"], 1)
        self.assertEqual(c["llm_responses"], 1)
        self.assertEqual(c["plans_contract_valid"], 1)
        self.assertEqual(c["drafts_schema_valid"], 1)
        self.assertEqual(c["anchoring_enforced"], 0)
        self.assertEqual(c["rule_shortcut_used"], 0)
        self.assertEqual(r["trace"]["kb"]["status"], "ok")

    def test_ready_logistics_uses_evidence_policy_constant(self):
        import commerce_contracts as cc

        r = _planner([_l_ready_draft(months=["2018-07"])]).plan_question("2018-07 延迟与准时订单差评率对比并给评论证据")
        self.assertEqual(r["plan"]["evidence_policy"], dict(cc.EVIDENCE_POLICY))


class TestAnchorEnforcement(unittest.TestCase):
    def test_anchor_month_dropped_downgrades_to_clarify(self):
        q = "2018年6月订单差评率"  # 明示 2018-06
        r = _planner([_l_ready_draft()]).plan_question(q)  # 模型漏掉 months
        self.assertEqual(r["status"], "clarify")
        self.assertEqual(r["trace"]["counters"]["anchoring_enforced"], 1)
        self.assertEqual(r["trace"]["counters"]["plans_contract_valid"], 1)
        self.assertEqual(r["plan"]["clarifications"][0]["code"], "MISSING_MONTH")

    def test_anchor_state_dropped_downgrades_to_clarify(self):
        r = _planner([_l_ready_draft()]).plan_question("SP 州订单差评率")
        self.assertEqual(r["status"], "clarify")
        self.assertEqual(r["plan"]["clarifications"][0]["code"], "MISSING_CATEGORY")

    def test_anchor_state_wrong_value_downgrades(self):
        r = _planner([_l_ready_draft(states=["RJ"])]).plan_question("SP 州订单差评率")
        self.assertEqual(r["status"], "clarify")

    def test_relative_time_downgrades(self):
        r = _planner([_l_ready_draft()]).plan_question("上个月订单差评率怎么样？")
        self.assertEqual(r["status"], "clarify")
        self.assertIn("历史数据", r["plan"]["clarifications"][0]["message"])

    def test_monthly_with_states_downgrades_unsupported(self):
        draft = {
            "status": "ready",
            "chain": "monthly_ops",
            "intent": "month_overview",
            "d07_question_key": "month_overview_2018_06",
        }
        r = _planner([draft]).plan_question("SP 州 2018年6月营业概况")
        self.assertEqual(r["status"], "unsupported")
        self.assertEqual(r["plan"]["rejected_reason"], "OUT_OF_SCOPE_FIELD")
        self.assertNotIn("clarifications", r["plan"])
        self.assertEqual(r["trace"]["counters"]["anchoring_enforced"], 1)

    def test_monthly_months_not_covered_downgrades(self):
        draft = {
            "status": "ready",
            "chain": "monthly_ops",
            "intent": "month_pair_compare",
            "months": ["2018-04", "2018-05"],
        }
        r = _planner([draft]).plan_question("2018年4月商品金额环比怎么样？")
        self.assertEqual(r["status"], "clarify")  # 2018-04 无 month_pair_compare 键覆盖

    def test_monthly_explicit_month_ready_passes(self):
        draft = {
            "status": "ready",
            "chain": "monthly_ops",
            "intent": "month_overview",
            "d07_question_key": "month_overview_2018_06",
        }
        r = _planner([draft]).plan_question("2018年6月经营概况：金额、订单数、客单价")
        self.assertEqual(r["status"], "ready")
        self.assertEqual(r["trace"]["counters"]["anchoring_enforced"], 0)


class TestExplicitFailures(unittest.TestCase):
    def test_no_real_response_fails(self):
        r = _planner([{"status": "ready"}], ok_flags=[False]).plan_question("2018-07 差评率")
        self.assertEqual(r["status"], "failed")
        self.assertEqual(r["error"]["code"], "MODEL_UNAVAILABLE")
        self.assertIsNone(r["plan"])
        self.assertEqual(r["trace"]["counters"]["model_attempts"], 1)

    def test_invalid_json_fails_after_repair(self):
        bad1 = {
            "status": "ready",
            "chain": "logistics_bad_review",
            "intent": "logistics_late_vs_on_time_bad_review",
            "evil_field": 1,
        }
        bad2 = {
            "status": "ready",
            "chain": "logistics_bad_review",
            "intent": "logistics_late_vs_on_time_bad_review",
            "sql": "SELECT 1",
        }
        r = _planner([bad1, bad2]).plan_question("2018-07 差评率")
        self.assertEqual(r["status"], "failed")
        self.assertEqual(r["error"]["code"], "MODEL_DRAFT_INVALID")
        self.assertEqual(r["trace"]["counters"]["model_attempts"], 2)
        self.assertIsNone(r["plan"])

    def test_repair_round_success(self):
        bad = {
            "status": "ready",
            "chain": "logistics_bad_review",
            "intent": "logistics_late_vs_on_time_bad_review",
            "needs_reviews": False,
        }
        r = _planner([bad, _l_ready_draft(months=["2018-07"])]).plan_question(
            "2018-07 延迟与准时差评率对比并给评论证据"
        )
        self.assertEqual(r["status"], "ready")
        self.assertTrue(r["trace"]["repair_used"])
        self.assertEqual(r["trace"]["counters"]["model_attempts"], 2)

    def test_gate_rejected_malicious_month_value(self):
        draft = _l_ready_draft(months=["DROP TABLE orders"])
        r = _planner([draft]).plan_question("2018-07 差评率对比")
        self.assertEqual(r["status"], "failed")
        self.assertEqual(r["error"]["code"], "GATE_REJECTED")
        self.assertIn(r["trace"]["gate_refused_code"], ("SCHEMA_CONFORMANCE", "BAD_MONTHS"))

    def test_gate_rejected_unknown_key(self):
        """schema 闸先于业务键校验：目录 enum 外键 → SCHEMA_CONFORMANCE（与 02 NEG 同层）。"""
        draft = {
            "status": "ready",
            "chain": "monthly_ops",
            "intent": "month_overview",
            "d07_question_key": "profit_margin_2026",
        }
        r = _planner([draft]).plan_question("利润情况")
        self.assertEqual(r["status"], "failed")
        self.assertEqual(r["trace"]["gate_refused_code"], "SCHEMA_CONFORMANCE")


class TestKnowledge(unittest.TestCase):
    def test_kb_failure_recorded_not_blocking(self):
        """KB fail-closed：记录失败码；流程以实际注册表权威面继续，不回查旧库。"""
        q = "2018-07 延迟与准时差评率对比并给评论证据"
        r = _planner([_l_ready_draft(months=["2018-07"])], kb_fail=True).plan_question(q)
        self.assertEqual(r["status"], "ready")
        self.assertEqual(r["trace"]["kb"]["status"], "failed")
        self.assertEqual(r["trace"]["kb"]["code"], "KNOWLEDGE_GATE_CLOSED")
        self.assertEqual(r["trace"]["counters"]["kb_failures"], 1)
        self.assertEqual(r["trace"]["counters"]["kb_retrievals"], 0)

    def test_kb_ok_counted(self):
        q = "2018-07 延迟与准时差评率对比并给评论证据"
        r = _planner([_l_ready_draft(months=["2018-07"])]).plan_question(q)
        self.assertEqual(r["trace"]["counters"]["kb_retrievals"], 1)
        self.assertEqual(r["trace"]["kb"]["kb_version"], "kb-stub-1")


class TestInputGuards(unittest.TestCase):
    def test_empty_and_overlong_question_fail(self):
        r1 = _planner([_l_ready_draft()]).plan_question("   ")
        self.assertEqual(r1["status"], "failed")
        self.assertEqual(r1["error"]["code"], "EMPTY_QUESTION")
        r2 = _planner([_l_ready_draft()]).plan_question("x" * 501)
        self.assertEqual(r2["status"], "failed")
        self.assertEqual(r2["error"]["code"], "QUESTION_TOO_LONG")

    def test_draft_rationale_not_in_plan(self):
        q = "2018-07 延迟与准时差评率对比并给评论证据"
        d = _l_ready_draft(months=["2018-07"])
        d["rationale"] = "用户明示了月份"
        r = _planner([d]).plan_question(q)
        self.assertNotIn("rationale", r["plan"])
        self.assertEqual(r["trace"]["draft"]["rationale"], "用户明示了月份")


if __name__ == "__main__":
    unittest.main()
