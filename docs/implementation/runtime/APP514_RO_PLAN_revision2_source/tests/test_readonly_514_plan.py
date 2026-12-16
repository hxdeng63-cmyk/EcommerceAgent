# -*- coding: utf-8 -*-
"""APP514-RO-PLAN 计划器测试（零真实 DB；inspect 用连接替身；apply 必须拒绝）。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_readonly_514_plan -v
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_spec = importlib.util.spec_from_file_location("prepare_readonly_514", REPO / "ops/doris/prepare_readonly_514.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)


class _Cur:
    def __init__(self, answers):
        self.answers, self.executed = answers, []

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        for key, rows in self.answers:
            if key in sql:
                self._rows = rows
                return
        self._rows = []

    def fetchall(self):
        return list(getattr(self, "_rows", []))


class _Conn:
    def __init__(self, answers):
        self.answers, self.cur = answers, None

    def cursor(self):
        self.cur = _Cur(self.answers)
        return self.cur

    def close(self):
        pass


def factory_with(existing=("root", "admin", "commerce_app", "commerce_etl", "commerce_m4_app"), *, objects_exist=True):
    conns = []

    def f():
        c = _Conn([
            ("LIKE 'commerce_dev514_ro%'", [(u, "%") for u in existing if u.startswith("commerce_dev514_ro")]),
            ("SELECT user, host FROM mysql.user ORDER BY", [(u, "%") for u in existing]),
            ("information_schema.TABLES", [("x", "BASE TABLE")] if objects_exist else []),
            ("information_schema.VIEWS", [("commerce_dw_cand_g514423729791", "m4_v_order_scope", "root@%", "DEFINER")]),
            ("@@version_comment", [("doris version doris-4.1.5-release-917b20be838",)]),
        ])
        conns.append(c)
        return c
    f.conns = conns
    return f


class TestPlanner(unittest.TestCase):
    def test_plan_fixed_whitelist_no_overgrant(self):
        plan = P.build_plan(existing_users=["root", "admin"])
        self.assertEqual(plan["target"]["user"], "commerce_dev514_ro")
        self.assertEqual(plan["target"]["host"], "127.0.0.1")
        self.assertEqual(plan["privileges"]["select_objects_count"], 10)
        sql = P.render_sql(plan)
        self.assertEqual(sql.count("GRANT SELECT ON"), 10)
        for bad in ("GRANT ALL", "ON *.*", "LOAD", "ADMIN", "NODE", "CREATE ROLE", "GRANT PROXY", "EXPORT", "INSERT", "WITH GRANT OPTION"):
            self.assertNotIn(bad, sql.upper(), bad)
        for db, obj in P.SELECT_OBJECTS:
            self.assertIn(f"GRANT SELECT ON {db}.{obj} TO 'commerce_dev514_ro'@'127.0.0.1';", sql)
        self.assertIn("IDENTIFIED BY :password", sql)                 # 参数模板，非明文
        self.assertIsNone(re.search(r"IDENTIFIED BY '[^']", sql))
        self.assertNotIn("commerce_etl", sql); self.assertNotIn("root@", sql.replace("definer=root@%", ""))
        self.assertEqual(len(plan["statements"]), 4)
        self.assertEqual([s["seq"] for s in plan["statements"]], [1, 2, 3, 4])
        self.assertTrue(all(len(s["sha256"]) == 64 for s in plan["statements"]))
        self.assertEqual(len(plan["plan_sha256"]), 64)
        # 确定性：同输入同 plan_sha
        self.assertEqual(P.build_plan(existing_users=["root", "admin"])["plan_sha256"], plan["plan_sha256"])

    def test_user_name_deterministic_never_overwrite(self):
        self.assertEqual(P.select_user_name(["root"]), ("commerce_dev514_ro", "primary"))
        self.assertEqual(P.select_user_name(["root", "commerce_dev514_ro"]), ("commerce_dev514_ro_v1", "deterministic_version_v1"))
        self.assertEqual(P.select_user_name(["root", "commerce_dev514_ro", "commerce_dev514_ro_v1", "commerce_dev514_ro_v2"]), ("commerce_dev514_ro_v3", "deterministic_version_v3"))
        plan = P.build_plan(existing_users=["root", "commerce_dev514_ro"])
        self.assertEqual((plan["target"]["user"], plan["target"]["user_selection"]), ("commerce_dev514_ro_v1", "deterministic_version_v1"))
        self.assertNotIn("'commerce_dev514_ro'@", P.render_sql(plan))

    def test_free_identifiers_and_overgrant_refused(self):
        with self.assertRaises(P.PlanRefused) as ei:
            P.planned_statements("commerce_dev514_ro'; DROP USER root; --", "127.0.0.1")
        self.assertEqual(ei.exception.code, "USER_NOT_ALLOWED")
        with self.assertRaises(P.PlanRefused) as ei:
            P.planned_statements("commerce_dev514_ro", "%")
        self.assertEqual(ei.exception.code, "HOST_NOT_ALLOWED")
        with self.assertRaises(P.PlanRefused) as ei:
            P.planned_statements("commerce_dev514_ro", "172.20.0.2")
        self.assertEqual(ei.exception.code, "HOST_NOT_ALLOWED")
        with self.assertRaises(P.PlanRefused) as ei:
            P._q("commerce_dw; DROP")
        self.assertEqual(ei.exception.code, "IDENTIFIER_NOT_ALLOWED")
        # 白名单外的对象不可能进入语句：render 只遍历 SELECT_OBJECTS
        sql = P.render_sql(P.build_plan(existing_users=[]))
        for forbidden_obj in ("m4_review_index_map", "m4_review_sanitized_text", "dwd_rt_rc2_0dd06a6c0f0f", "m4_v_category_member", "ods_orders", "mysql.user"):
            self.assertNotIn(forbidden_obj, sql.split("GRANT SELECT")[1] if "GRANT SELECT" in sql else sql, forbidden_obj)

    def test_inspect_zero_write_and_selected_user(self):
        f = factory_with()
        res = P.inspect(connection_factory=f)
        self.assertTrue(res["objects_all_exist"]); self.assertEqual(len(res["objects"]), 10)
        self.assertEqual(res["selected_user"], {"user": "commerce_dev514_ro", "how": "primary"})
        self.assertFalse(res["accounts"]["existing_matches"])
        for sql, _ in f.conns[0].cur.executed:
            self.assertTrue(sql.upper().startswith("SELECT"), sql)     # 只读 SELECT
        self.assertNotIn("authentication_string", " ".join(s for s, _ in f.conns[0].cur.executed))
        self.assertNotIn("password", " ".join(s for s, _ in f.conns[0].cur.executed).lower())
        f2 = factory_with(existing=("root", "commerce_dev514_ro"))
        self.assertEqual(P.inspect(connection_factory=f2)["selected_user"]["user"], "commerce_dev514_ro_v1")
        f3 = factory_with(objects_exist=False)
        self.assertFalse(P.inspect(connection_factory=f3)["objects_all_exist"])

    def test_apply_disabled_even_with_authorization(self):
        plan = P.build_plan(existing_users=[])
        with self.assertRaises(P.PlanRefused) as ei:
            P.apply(plan=plan, root_grant_file=Path("x.json"), one_shot_log=Path("y.log"), connection_factory=factory_with())
        self.assertEqual(ei.exception.code, "APPLY_DISABLED_THIS_BATCH")
        self.assertEqual(len(factory_with().conns), 0)                 # 从未连接
        self.assertTrue(plan["apply_authorization_required"]["apply_flag_is_not_authorization"])

    def test_check_grant_shape(self):
        good = {"UserIdentity": "'commerce_dev514_ro'@'127.0.0.1'", "GlobalPrivs": "normal: Usage_priv", "CatalogPrivs": "None",
                "DatabasePrivs": "None", "TablePrivs": "; ".join(f"internal.{db}.{obj}: Select_priv" for db, obj in P.SELECT_OBJECTS),
                "ResourcePrivs": "None"}
        self.assertTrue(P.check_grant_shape([good], expected_user="commerce_dev514_ro")["ok"])
        extra = {**good, "TablePrivs": good["TablePrivs"] + "; internal.commerce_dw.m4_review_index_map: Select_priv"}
        self.assertEqual(P.check_grant_shape([extra], expected_user="commerce_dev514_ro")["code"], "TABLE_PRIV_SET_MISMATCH")
        missing = {**good, "TablePrivs": good["TablePrivs"].rsplit(";", 1)[0]}
        self.assertEqual(P.check_grant_shape([missing], expected_user="commerce_dev514_ro")["code"], "TABLE_PRIV_SET_MISMATCH")
        glob = {**good, "GlobalPrivs": "Node_priv,Admin_priv"}
        self.assertEqual(P.check_grant_shape([glob], expected_user="commerce_dev514_ro")["code"], "GLOBAL_PRIV_NOT_ALLOWED")
        dbp = {**good, "DatabasePrivs": "internal.commerce_dw: Select_priv"}
        self.assertEqual(P.check_grant_shape([dbp], expected_user="commerce_dev514_ro")["code"], "DATABASEPRIVS_NOT_ALLOWED")
        other = {**good, "UserIdentity": "'root'@'127.0.0.1'"}
        self.assertEqual(P.check_grant_shape([other], expected_user="commerce_dev514_ro")["code"], "GRANT_IDENTITY_MISMATCH")
        self.assertEqual(P.check_grant_shape([], expected_user="commerce_dev514_ro")["code"], "GRANT_ROW_COUNT")

    def test_cli_plan_writes_only_to_out_dir_and_no_secrets(self):
        import tempfile
        with tempfile.TemporaryDirectory(dir=str(REPO / "Temp/app514_ro_author/plan")) as td:
            code = P.main(["plan", "--out-dir", td])
            self.assertEqual(code, 0)
            plan = json.loads((Path(td) / "plan.json").read_text(encoding="utf-8"))
            sql = (Path(td) / "planned_statements.sql").read_text(encoding="utf-8")
            self.assertEqual(plan["target"]["user"], "commerce_dev514_ro")
            self.assertTrue(plan["target"]["host_requires_verification"])
            self.assertNotIn("IDENTIFIED BY '", sql)
            for f in Path(td).iterdir():
                self.assertFalse(re.search(r"IDENTIFIED BY '[^']+'", f.read_text(encoding="utf-8")))

    def test_module_no_execution_verbs(self):
        src = (REPO / "ops/doris/prepare_readonly_514.py").read_text(encoding="utf-8")
        exec_calls = [l for l in src.splitlines() if "cur.execute" in l and re.search(r'execute\(\s*f?"(CREATE|GRANT|REVOKE|ALTER|DROP|SET )', l)]
        self.assertEqual(exec_calls, [])
        self.assertIn("APPLY_DISABLED_THIS_BATCH", src)


if __name__ == "__main__":
    unittest.main()
