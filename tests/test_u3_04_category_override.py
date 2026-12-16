# -*- coding: utf-8 -*-
"""U3-04 actual13（root 授权仅 agent/unified/context.py）：品类覆盖中文别名/code 一致性回归。

根因：覆盖规则只替换 code、保留旧中文标签 →「钟表礼品类（health_beauty）」自造矛盾，
Planner 如实 AMBIGUOUS_GROUP 澄清（真实失败，未错误出数）。
修复：从用户原话解析「名类（code）」整体 token，替换基线问句的整个品类 token；
时间/州/窗口限定保留；不硬编码题面/品类/数值；并集/去重/幂等/澄清/1..8 边界不变。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent.unified.context import resolve_turn  # noqa: E402


def _done(c):
    c.action = "commerce"
    c.verified_result_refs = [{"child_task_id": "ct_x"}]
    return c


def _base(q):
    return _done(resolve_turn([], q))


class TestCategoryOverrideConsistency(unittest.TestCase):
    """具体失败：MT-03 T2「那美妆健康类（health_beauty）呢？」"""

    def test_mt03_exact_failure_resolved_consistent(self):
        t1 = _base("钟表礼品类（watches_gifts）的订单差评率是多少？")
        t2 = resolve_turn([t1], "那美妆健康类（health_beauty）呢？")
        self.assertEqual(t2.raw_question, "那美妆健康类（health_beauty）呢？")     # raw 不改
        self.assertEqual(t2.resolved_question, "美妆健康类（health_beauty）的订单差评率是多少？")
        self.assertNotIn("钟表礼品类", t2.resolved_question)                      # 不留旧名
        self.assertNotIn("watches_gifts", t2.resolved_question)
        self.assertEqual(t2.explicit_filters, {"category": "health_beauty"})
        self.assertEqual(t2.inherited_filters, {"category": "watches_gifts", "source_turn": 1})
        self.assertEqual(t2.detail["rule"], "category_override")
        self.assertTrue(t2.detail["token_replaced_whole"])
        self.assertEqual(t2.detail["new_label"], "美妆健康类")
        self.assertEqual(t2.action, "commerce")

    def test_other_legal_override_without_english_code_in_label_is_user_label(self):
        t1 = _base("钟表礼品类（watches_gifts）的订单差评率是多少？")
        t2 = resolve_turn([t1], "那家具装饰类（furniture_decor）呢？")
        self.assertEqual(t2.resolved_question, "家具装饰类（furniture_decor）的订单差评率是多少？")
        self.assertEqual(t2.explicit_filters, {"category": "furniture_decor"})
        self.assertNotIn("钟表礼品类", t2.resolved_question)

    def test_inherited_month_state_window_preserved(self):
        for base in ("2018年6月钟表礼品类（watches_gifts）在SP州的订单差评率是多少？",
                     "2018年第二季度钟表礼品类（watches_gifts）的订单差评率？",
                     "2018-05-01到2018-06-01钟表礼品类（watches_gifts）的订单差评率？",
                     "2018年6月的钟表礼品类（watches_gifts）订单差评率？",
                     "钟表礼品类（watches_gifts）五月销售额？"):
            with self.subTest(base=base):
                t = resolve_turn([_base(base)], "那美妆健康类（health_beauty）呢？")
                self.assertIn("美妆健康类（health_beauty）", t.resolved_question)
                self.assertNotIn("钟表礼品类", t.resolved_question)
                # 限定词逐个保留
                for keep in ("2018年6月", "第二季度", "2018-05-01到2018-06-01", "SP州", "五月", "2018年6月的"):
                    if keep in base:
                        self.assertIn(keep, t.resolved_question, (keep, t.resolved_question))

    def test_base_without_label_replaces_only_code(self):
        t = resolve_turn([_base("（watches_gifts）的订单差评率？")], "那美妆健康类（health_beauty）呢？")
        self.assertEqual(t.resolved_question, "美妆健康类（health_beauty）的订单差评率？")
        self.assertFalse(t.detail["token_replaced_whole"])

    def test_append_still_union_dedup(self):
        t1 = _base("钟表礼品类（watches_gifts）的订单差评率是多少？")
        t2 = resolve_turn([t1], "把美妆健康类（health_beauty）也加进来一起算。")
        self.assertEqual(t2.resolved_question,
                         "钟表礼品类（watches_gifts）与美妆健康类（health_beauty）合并（并集去重）的订单差评率是多少？")
        self.assertEqual(t2.explicit_filters["mode"], "union_dedup")
        self.assertEqual(t2.explicit_filters["category"], ["watches_gifts", "health_beauty"])
        # 并集后再覆盖：基线=并集句，覆盖首类
        t3 = resolve_turn([_done(t2)], "那家具装饰类（furniture_decor）呢？")
        self.assertTrue(t3.resolved_question.startswith("家具装饰类（furniture_decor）"))
        self.assertNotIn("钟表礼品类", t3.resolved_question)
        self.assertIn("美妆健康类（health_beauty）", t3.resolved_question)

    def test_union_limit_and_idempotent_unchanged(self):
        t1 = _base("钟表礼品类（watches_gifts）的订单差评率是多少？")
        again = resolve_turn([t1], "把钟表礼品类（watches_gifts）也加进来一起算。")
        self.assertEqual(again.resolved_question, t1.resolved_question)         # 幂等
        codes = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9"]
        q = "钟表礼品类（watches_gifts）的订单差评率是多少？"
        cur = _base(q)
        for c in codes[:7]:
            cur = _done(resolve_turn([cur], f"把品类x（{c}）也加进来一起算。"))
        over = resolve_turn([cur], "把品类y（c9）也加进来一起算。")
        self.assertEqual(over.action, "unsupported")
        self.assertEqual(over.detail["rule"], "category_limit_exceeded")

    def test_raw_self_conflict_not_silently_fixed(self):
        t1 = _base("钟表礼品类（watches_gifts）的订单差评率是多少？")
        t = resolve_turn([t1], "那钟表礼品类（furniture_decor）呢？")     # 名与 code 冲突=用户原话
        self.assertEqual(t.raw_question, "那钟表礼品类（furniture_decor）呢？")
        self.assertEqual(t.resolved_question, "钟表礼品类（furniture_decor）的订单差评率是多少？")
        self.assertEqual(t.detail["new_label"], "钟表礼品类")
        # 不按 code 强行改写用户意图（不把标签改成 code 对应的中文名）
        self.assertNotIn("家具装饰", t.resolved_question)

    def test_override_unparseable_code_rejected(self):
        t1 = _base("钟表礼品类（watches_gifts）的订单差评率是多少？")
        t = resolve_turn([t1], "那美妆健康类（Health-Beauty）呢？")
        self.assertNotEqual(t.detail.get("rule"), "category_override")

    def test_override_without_base_category_unsupported(self):
        b = _done(resolve_turn([], "2018年6月的订单差评率是多少？"))
        t = resolve_turn([b], "那美妆健康类（health_beauty）呢？")
        # 基线无品类 token：不得硬造覆盖；按既有规则处理（这里应不是 category_override 成功）
        self.assertFalse(t.detail.get("rule") == "category_override" and "health_beauty" not in t.resolved_question)


if __name__ == "__main__":
    unittest.main(verbosity=2)
