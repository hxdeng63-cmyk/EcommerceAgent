"""DV-03 release_ext 针对性测试（无 Doris 写入）：四段引用解析/改写、语义分类（含 d07 教训）、
计划/派生绑定、epoch 单调、演练命名空间守卫、备份自洽、门关拒读语义。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "etl"), str(REPO / "etl/dwd_rep_d04"), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import release_ext as RX  # noqa: E402

ACTIVE = "commerce_dw_cand_gb1bc516f5a49_r01"
CAND = "commerce_dw_cand_g514423729791"

# 真实 live SHOW CREATE 形态（2026-12-13 实查）：FROM `internal`.`db`.`tbl` AS `alias`；列 `internal`.`db`.`alias`.`col`
LIVE_ORDER_SCOPE = (
    "CREATE VIEW `m4_v_order_scope` (`order_id`,`customer_state`)\n AS SELECT `internal`.`%s`.`o`.`order_id` AS `order_id`, "
    "`internal`.`%s`.`c`.`customer_state` AS `customer_state` FROM `internal`.`%s`.`dwd_fact_order` `o` "
    "LEFT JOIN `internal`.`commerce_dw`.`m4_review_index_map` `m` ON `m`.`review_key` = `o`.`order_id`"
    % (ACTIVE, ACTIVE, ACTIVE)
)


class TestRefs(unittest.TestCase):
    def test_parse_refs_four_part_alias_form(self):
        refs = RX.parse_refs(LIVE_ORDER_SCOPE)
        self.assertIn((ACTIVE, "dwd_fact_order"), refs)
        self.assertIn(("commerce_dw", "m4_review_index_map"), refs)

    def test_rewrite_to_target_all_candidate_refs(self):
        new, st = RX.rewrite_to_target(LIVE_ORDER_SCOPE, CAND)
        self.assertNotIn(ACTIVE, new)
        self.assertEqual(st["old_candidate_refs_left"], 0)
        self.assertEqual(st["main_meta_refs"], 1)  # parse_refs 去重：(commerce_dw, m4_review_index_map) 计 1
        self.assertIn(f"`internal`.`{CAND}`.`o`.`order_id`", new)  # 别名列引用也随库名改写

    def test_rewrite_refuses_leftover_physical(self):
        # 任何候选库引用都会被改写到目标（含别名形态）；非候选库的物理引用（非法形态）→ 拒绝
        bad = "SELECT 1 FROM `internal`.`some_other_db`.`dwd_fact_order`"
        with self.assertRaises(RX.ReleaseExtError):
            RX.rewrite_to_target(bad, CAND)
        ok = (
            "SELECT 1 FROM `internal`.`%s`.`dwd_fact_order` JOIN `internal`.`commerce_dw_cand_g000000000000`.`dwd_fact_review`"
            % ACTIVE
        )
        new, st = RX.rewrite_to_target(ok, CAND)
        self.assertEqual(st["old_candidate_refs_left"], 0)
        self.assertNotIn("g000000000000", new)

    def test_bare_template_refs(self):
        self.assertEqual(RX._phys_targets("FROM commerce_dw_cand_g514423729791.bridge_order_category b"), {CAND})
        self.assertEqual(RX._phys_targets("FROM `internal`.`%s`.`dwd_fact_order` `o`" % ACTIVE), {ACTIVE})


class TestSemanticClassify(unittest.TestCase):
    """DV-03 revision2 修复二：AST 规范化严格比较——列与表相同但 WHERE/JOIN/聚合/DISTINCT/GROUP/HAVING 变化必须 unknown。
    root 控制复现（Temp/dv_root/DV-03_classifier_predicate_probe.json）：合法计划追加 WHERE 1=0 曾被判 new。"""

    PLAN = (
        "CREATE VIEW `db`.`v` (`a`, `b`) AS SELECT `internal`.%s.`o`.`a` AS `a`, MAX(`internal`.%s.`o`.`b`) AS `b` "
        "FROM `internal`.%s.`dwd_fact_order` `o` LEFT JOIN `internal`.`commerce_dw`.`m4_review_index_map` `m` ON `m`.`k` = `o`.`a` "
        "GROUP BY `internal`.%s.`o`.`a`" % ((ACTIVE,) * 4)
    )

    def _echo(self, plan):
        # Doris 回显形态：视图名无库限定；补反引号；不改变语义
        import re

        t = re.sub(r"^CREATE VIEW `[^`]+`\.", "CREATE VIEW ", plan)
        return t

    def test_valid_plan_matches_echo(self):
        self.assertEqual(RX.semantic_view_state(self._echo(self.PLAN), self.PLAN, None, ACTIVE), "new")

    def test_root_probe_where_1_0_is_unknown(self):
        bad = self.PLAN.rstrip(";") + " WHERE 1=0"
        self.assertEqual(RX.semantic_view_state(self._echo(self.PLAN), bad, None, ACTIVE), "unknown")

    def test_predicate_join_aggregate_distinct_group_having_mutations(self):
        good = self._echo(self.PLAN)
        muts = {
            "WHERE 1=1": self.PLAN + " WHERE 1=1",
            "HAVING": self.PLAN + " HAVING 1=1",
            "DISTINCT": self.PLAN.replace(" AS SELECT", " AS SELECT DISTINCT", 1),
            "LEFT→INNER JOIN": self.PLAN.replace("LEFT JOIN", "INNER JOIN"),
            "MAX→MIN": self.PLAN.replace("MAX(", "MIN("),
            "extra agg SUM": self.PLAN.replace("MAX(", "SUM("),
            "GROUP BY dropped": self.PLAN.rsplit("GROUP BY", 1)[0],
            "GROUP BY changed": self.PLAN.replace("GROUP BY `internal`.%s.`o`.`a`" % ACTIVE, "GROUP BY 1"),
            "expression changed": self.PLAN.replace(
                "MAX(`internal`.%s.`o`.`b`)" % ACTIVE, "MAX(`internal`.%s.`o`.`b`) + 1" % ACTIVE
            ),
            "target db changed": self.PLAN.replace(ACTIVE, "commerce_dw_cand_g000000000000"),
        }
        for name, m in muts.items():
            with self.subTest(mutation=name):
                self.assertEqual(RX.semantic_view_state(good, m, None, ACTIVE), "unknown")

    def test_old_echo_vs_backup_echo_with_table_quals(self):
        """回显 vs 回显（备份）比较保留表限定：不同列的表别名不能互相顶替。"""
        a = "CREATE VIEW `v` (`a`) AS SELECT `internal`.%s.`o`.`a` AS `a` FROM `internal`.%s.`dwd_fact_order` `o`" % (
            ACTIVE,
            ACTIVE,
        )
        b = (
            "CREATE VIEW `v` (`a`) AS SELECT `internal`.%s.`c`.`a` AS `a` FROM `internal`.%s.`dwd_fact_order` `o` JOIN `internal`.%s.`dim_customer` `c`"
            % (ACTIVE, ACTIVE, ACTIVE)
        )
        self.assertEqual(RX.semantic_view_state(a, None, a, ACTIVE), "old")
        self.assertEqual(RX.semantic_view_state(b, None, a, ACTIVE), "unknown")

    def test_absent_and_none(self):
        self.assertEqual(RX.semantic_view_state(None, self.PLAN, None, ACTIVE), "absent")
        self.assertEqual(RX.semantic_view_state(self._echo(self.PLAN), None, None, ACTIVE), "unknown")


class TestDiagnosticAlias(unittest.TestCase):
    """DV-03 revision2 修复一（DV-03-BLOCK-1）：候选 DWD 的 rep_review_score 已为 D04，诊断别名 rep_review_score_dwd_max
    必须明确读候选的 rep_review_score_max；回退到旧库（无该列）时别名保持旧列名。"""

    ALIAS = "`internal`.`%s`.`o`.`rep_review_score` AS `rep_review_score_dwd_max`"
    D04 = "`internal`.`%s`.`r`.`rep_review_score_d04` AS `rep_review_score_d04`"

    def _def(self, db):
        return (
            "CREATE VIEW `db`.`m4_v_order_scope` (`rep_review_score_d04`,`rep_review_score_dwd_max`) AS SELECT "
            + (self.D04 % db)
            + ", "
            + (self.ALIAS % db)
            + " FROM `internal`.`"
            + db
            + "`.`dwd_fact_order` `o`"
        )

    def test_transform_to_candidate_reads_rep_max_only_in_alias(self):
        d = self._def(ACTIVE)
        new, st = RX.transform_diagnostic_alias(d, CAND, True)
        self.assertIn("`internal`.`%s`.`o`.`rep_review_score_max` AS `rep_review_score_dwd_max`" % CAND, new)
        self.assertNotIn("`internal`.`%s`.`o`.`rep_review_score` AS `rep_review_score_dwd_max`" % CAND, new)
        self.assertEqual(st["rewritten_to"], "rep_review_score_max")
        # 其它 rep_review_score 引用不动（D04 列仍指原库——本函数只变换诊断别名；整体库名改写由 rewrite_to_target 负责）
        self.assertIn("`internal`.`%s`.`r`.`rep_review_score_d04` AS `rep_review_score_d04`" % ACTIVE, new)

    def test_transform_keeps_old_column_when_target_lacks_rep_max(self):
        new, st = RX.transform_diagnostic_alias(self._def(ACTIVE), ACTIVE, False)
        self.assertIn("`internal`.`%s`.`o`.`rep_review_score` AS `rep_review_score_dwd_max`" % ACTIVE, new)
        self.assertTrue(st["kept_old_column"])

    def test_assert_published_def_candidate(self):
        RX.assert_published_def_diag_alias(RX.transform_diagnostic_alias(self._def(ACTIVE), CAND, True)[0], CAND, True)
        RX.assert_published_def_diag_alias(self._def(ACTIVE), ACTIVE, False)

    def test_assert_refuses_misbound_alias(self):
        bad = RX.transform_diagnostic_alias(self._def(ACTIVE), CAND, True)[0].replace(
            "`%s`.`o`.`rep_review_score_max` AS `rep_review_score_dwd_max`" % CAND,
            "`%s`.`o`.`rep_review_score` AS `rep_review_score_dwd_max`" % CAND,
        )
        with self.assertRaises(RX.ReleaseExtError):
            RX.assert_published_def_diag_alias(bad, CAND, True)

    def test_assert_refuses_new_column_on_old_db(self):
        bad = RX.transform_diagnostic_alias(self._def(ACTIVE), CAND, True)[0].replace(CAND, ACTIVE)
        with self.assertRaises(RX.ReleaseExtError):
            RX.assert_published_def_diag_alias(bad, ACTIVE, False)

    def test_assert_refuses_wrong_db_or_missing_alias(self):
        with self.assertRaises(RX.ReleaseExtError):
            RX.assert_published_def_diag_alias(
                RX.transform_diagnostic_alias(self._def(ACTIVE), CAND, True)[0], ACTIVE, True
            )
        with self.assertRaises(RX.ReleaseExtError):
            RX.assert_published_def_diag_alias("CREATE VIEW `v` (`a`) AS SELECT 1", CAND, True)

    def test_two_alias_occurrences_refused(self):
        d = self._def(ACTIVE).replace(" FROM `internal`", ", " + (self.ALIAS % ACTIVE) + " FROM `internal`", 1)
        with self.assertRaises(RX.ReleaseExtError):
            RX.transform_diagnostic_alias(d, CAND, True)

    def test_ast_normalize_strips_only_echo_artifacts(self):
        # 回显 vs 书写：等价（反引号/自别名/表限定/internal 伪 catalog/视图头库名）
        e = (
            "CREATE VIEW `v` (`ym`) AS SELECT `t`.`ym` AS `ym` FROM (SELECT `internal`.`%s`.`o`.`ym` AS `ym` FROM `internal`.`%s`.`dwd_fact_order` `o`) `t` GROUP BY `t`.`ym`"
            % (CAND, CAND)
        )
        w = "CREATE VIEW `db`.`v` (`ym`) AS SELECT ym FROM (SELECT o.ym FROM %s.dwd_fact_order o) t GROUP BY ym" % CAND
        self.assertTrue(RX.ast_equal(e, w, echo_vs_plan=True))
        self.assertFalse(RX.ast_equal(e, w + " HAVING 1=1", echo_vs_plan=True))


class TestDdlNamespaceGuard(unittest.TestCase):
    """DV-03 revision2 真实事故：未限定库的 CREATE OR REPLACE VIEW 落到连接默认库，曾改写生产 commerce_dw.m4_v_order_scope
    （已按备份字节精确还原）。守卫：任何模式下 DDL 视图库名必须 == 命名空间 view_db；retarget 永远输出限定头。"""

    def test_view_db_of_forms(self):
        self.assertEqual(
            RX._view_db_of("CREATE OR REPLACE VIEW `commerce_dw_dv03_rehearsal`.`v` (`a`) AS SELECT 1"),
            "commerce_dw_dv03_rehearsal",
        )
        self.assertIsNone(RX._view_db_of("CREATE VIEW `v` (`a`) AS SELECT 1"))  # Doris 回显形态：无库限定

    def test_retarget_always_qualifies(self):
        ns = RX.Namespace.rehearsal(Path("/x"), "commerce_dw_dv03_rehearsal")
        d = RX.retarget_view_ddl(ns, "CREATE VIEW `v` (`a`) AS SELECT 1", "v")
        self.assertTrue(d.startswith("CREATE OR REPLACE VIEW `commerce_dw_dv03_rehearsal`.`v`"))
        prod = RX.Namespace.production()
        self.assertTrue(
            RX.retarget_view_ddl(prod, "CREATE OR REPLACE VIEW `commerce_dw`.`v` (`a`) AS SELECT 1", "v").startswith(
                "CREATE OR REPLACE VIEW `commerce_dw`.`v`"
            )
        )

    def test_guard_refuses_unqualified_or_wrong_db(self):
        ns = RX.Namespace.rehearsal(Path("/x"), "commerce_dw_dv03_rehearsal")
        for bad in (
            "CREATE OR REPLACE VIEW `v` (`a`) AS SELECT 1",
            "CREATE OR REPLACE VIEW `commerce_dw`.`v` (`a`) AS SELECT 1",
            "CREATE OR REPLACE VIEW `commerce_dw_cand_g514423729791`.`v` (`a`) AS SELECT 1",
        ):
            with self.subTest(ddl=bad[:60]):
                with self.assertRaises(RX.ReleaseExtError):
                    RX.assert_ddl_targets_namespace(ns, bad, "v")
        RX.assert_ddl_targets_namespace(
            ns, "CREATE OR REPLACE VIEW `commerce_dw_dv03_rehearsal`.`v` (`a`) AS SELECT 1", "v"
        )
        prod = RX.Namespace.production()
        with self.assertRaises(RX.ReleaseExtError):
            RX.assert_ddl_targets_namespace(prod, "CREATE OR REPLACE VIEW `v` (`a`) AS SELECT 1", "v")
        with self.assertRaises(RX.ReleaseExtError):
            RX.assert_ddl_targets_namespace(
                prod, "CREATE OR REPLACE VIEW `commerce_dw_dv03_rehearsal`.`v` (`a`) AS SELECT 1", "v"
            )

    def test_republish_guard_pointer_already_target(self):
        """pointer 已指向目标（已是新态）时发布必须拒绝——否则『旧』备份实为新态。"""
        import tempfile

        d = Path(tempfile.mkdtemp())
        ns = RX.Namespace.rehearsal(d, "commerce_dw_dv03_rehearsal")
        RX.pointer_write(ns, {"physical_db": CAND})
        with self.assertRaises(SystemExit) as c:
            RX.cmd_publish(ns, "nonexistent_manifest.json")
        self.assertIn("已是新态", str(c.exception))


class TestNamespaceAndEpoch(unittest.TestCase):
    def test_rehearsal_namespace_only_allowed_db(self):
        ns = RX.Namespace.rehearsal(Path("/x"), "commerce_dw_dv03_rehearsal")
        self.assertEqual(ns.mode, "rehearsal")
        self.assertEqual(ns.view_db, "commerce_dw_dv03_rehearsal")
        with self.assertRaises(SystemExit):
            RX.Namespace.rehearsal(Path("/x"), "commerce_dw")
        with self.assertRaises(SystemExit):
            RX.Namespace.rehearsal(Path("/x"), CAND)

    def test_production_namespace_targets_main(self):
        ns = RX.Namespace.production()
        self.assertEqual(ns.view_db, "commerce_dw")
        self.assertEqual(ns.files_root, REPO)

    def test_epoch_monotonic_no_aba(self):
        d = Path(tempfile.mkdtemp())
        ns = RX.Namespace.rehearsal(d, "commerce_dw_dv03_rehearsal")
        self.assertEqual(RX.next_epoch(ns), 1)
        RX.journal_write(ns, {"state": "x", "epoch": 1})
        self.assertEqual(RX.next_epoch(ns), 2)
        RX.backup_old_bytes(ns, 2, {}, None)
        self.assertEqual(RX.next_epoch(ns), 3)
        RX.journal_write(ns, {"state": "y", "epoch": 2})
        self.assertEqual(RX.next_epoch(ns), 3)  # 旧 epoch 不回退

    def test_backup_old_bytes_roundtrip_and_self_consistency_inputs(self):
        d = Path(tempfile.mkdtemp())
        ns = RX.Namespace.rehearsal(d, "commerce_dw_dv03_rehearsal")
        f = ns.file("knowledge/generated/commerce_m5/release/gate.json")
        f.parent.mkdir(parents=True)
        f.write_bytes(b'{"a":1}')
        rec = RX.backup_old_bytes(ns, 1, {"v1": "CREATE VIEW v1 AS SELECT 1"}, {"active_data_version": "x"})
        self.assertEqual(RX._sha_file(Path(rec["views"]["v1"]["path"])), rec["views"]["v1"]["sha256"])
        self.assertEqual(
            RX._sha_file(Path(rec["files"]["knowledge/generated/commerce_m5/release/gate.json"]["path"])),
            RX._sha_file(f),
        )
        self.assertIsNotNone(rec["pointer"])


class TestPlan(unittest.TestCase):
    def test_plan_view_defs_classes_and_targets(self):
        ns = RX.Namespace.rehearsal(Path("/x"), "commerce_dw_dv03_rehearsal")
        old = {
            v: "CREATE VIEW `%s` (`a`) AS SELECT `a` FROM `internal`.`%s`.`%s`" % (v, ACTIVE, t)
            for v, t in (
                ("dws_sales_monthly", "dws_sales_monthly_v1"),
                ("dws_logistics_monthly", "dws_logistics_monthly_v1"),
                ("v_order_logistics", "dwd_fact_order"),
                ("ads_v_category_ranking", "bridge_order_category"),
                ("m4_v_order_scope", "dwd_fact_order"),
                ("m4_v_category_member", "bridge_order_category"),
                ("m4_v_review_evidence", "dwd_fact_review"),
            )
        }
        old["ads_v_sales_overview"] = (
            "CREATE VIEW `ads_v_sales_overview` (`a`) AS SELECT `a` FROM `internal`.`commerce_dw`.`dws_sales_monthly`"
        )
        plan = RX.plan_view_defs(ns, old, CAND)
        self.assertEqual(set(plan), set(RX.VIEWS_ALL))
        for v in RX.VIEWS_REWRITE_DIRECT + RX.VIEWS_REWRITE_M4:
            self.assertEqual(plan[v]["class"], "rewrite")
            self.assertEqual(RX._phys_targets(plan[v]["definition"]), {CAND})
            self.assertTrue(plan[v]["ddl"].lstrip().upper().startswith("CREATE OR REPLACE VIEW"))
        self.assertEqual(plan["ads_v_sales_overview"]["class"], "follow")
        self.assertIsNone(plan["ads_v_sales_overview"]["ddl"])
        d07 = plan["ads_v_category_monthly_d07"]
        self.assertEqual(d07["class"], "regenerate")
        self.assertEqual(RX._phys_targets(d07["definition"]), {CAND})
        self.assertIn("`commerce_dw_dv03_rehearsal`.`ads_v_category_monthly_d07`", d07["definition"])

    def test_retarget_rehearsal_ddl_moves_view_db(self):
        ns = RX.Namespace.rehearsal(Path("/x"), "commerce_dw_dv03_rehearsal")
        dd = RX.retarget_view_ddl(
            ns, "CREATE OR REPLACE VIEW `commerce_dw`.`m4_v_order_scope` (`a`) AS SELECT 1", "m4_v_order_scope"
        )
        self.assertTrue(dd.startswith("CREATE OR REPLACE VIEW `commerce_dw_dv03_rehearsal`.`m4_v_order_scope`"))

    def test_plan_derived_files_rebinds_fields_and_bytes_sha(self):
        d = Path(tempfile.mkdtemp())
        ns = RX.Namespace.rehearsal(d, "commerce_dw_dv03_rehearsal")
        # DV-04：plan_derived_files 现委托 dv04_binding，产出超集（6 注册表 + M4 corpus/index/KB + 归档/binding/journal）
        out = RX.plan_derived_files(ns, "f" * 64, CAND, "b_x", 3)
        self.assertGreaterEqual(len(out), 18)
        self.assertTrue(any("corpus__" in r and "manifests" in r for r in out))
        self.assertTrue(any("index__" in r and "binding" in r for r in out))
        self.assertIn("knowledge/generated/m4/v2/m4_schema_registry_v2.json", out)
        self.assertIn("knowledge/generated/commerce_m5/release/current.json", out)
        for rel, p in out.items():
            self.assertEqual(RX._sha_bytes(p["content"].encode("utf-8")), p["sha256"])
        reg = json.loads(out["knowledge/generated/m4/m4_schema_registry.json"]["content"])
        self.assertEqual(reg["data_version"], "f" * 64)
        self.assertNotEqual(reg["m4_index_version"], "m4-index-not-loaded")  # 消除 not-loaded
        # 身份公式闭合：corpus/index identity 内嵌 d6，故 dv 变 → corpus_version/index_version 必变（不复用旧 hash）
        cp = json.loads(out["knowledge/generated/m4/release/corpus_pointer.json"]["content"])
        ip = json.loads(out["knowledge/generated/m4/release/index_pointer.json"]["content"])
        self.assertEqual(cp["d6_data_version"], "f" * 64)
        self.assertNotEqual(cp["corpus_version"], "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f")
        self.assertNotEqual(ip["index_version"], "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe")
        self.assertIn("binding_sha256", ip)


class TestGateSemantics(unittest.TestCase):
    def test_gate_closed_then_open_writes(self):
        d = Path(tempfile.mkdtemp())
        ns = RX.Namespace.rehearsal(d, "commerce_dw_dv03_rehearsal")
        RX.gate_write(ns, "closed", "t")
        self.assertEqual(RX.gate_read(ns)["gate_state"], "closed")
        RX.gate_write(ns, "open", "t2")
        self.assertEqual(RX.gate_read(ns)["gate_state"], "open")

    def test_no_frozen_entrypoints_called(self):
        src = Path(RX.__file__).read_text(encoding="utf-8")
        for forbidden in (
            "R6.run_publish(",
            "R6.run_recover(",
            "R6.run_rollback(",
            "R6.apply_switch(",
            "R6.converge_closed(",
            "R6.restore_from_journal(",
            "R6.bind_manifest(",
            "R6.build_journal(",
            "R6.plan_new_defs(",
            "R6._classify(",
        ):
            self.assertNotIn(forbidden, src)
        for used in ("R6.atomic_write_json", "R6.RealAdapter", "R6.make_switch_ddl", "R6.now_iso"):
            self.assertIn(used, src)
        self.assertNotIn("R6._def_body(", src)  # revision2：文本判等已由 AST 规范化取代


if __name__ == "__main__":
    unittest.main(verbosity=2)
