# -*- coding: utf-8 -*-
"""Reviewer independent attack tests against the REAL product (real read-only Doris; zero external model/RF HTTP).
Temp redirected to reviewer C dir. Mirrors unified_tasks.verified_result_ref behaviour (live file SHA) for tamper cases."""
import copy, hashlib, json, os, sqlite3, sys, tempfile, unittest
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_runtime_readonly as _R
try:
    DORIS_UP = bool(_R.public_status(os.path.join(os.environ["LOCALAPPDATA"], "CommerceAgent", "doris514-readonly.json"), repo=REPO,
                                     expected_plan_sha256="f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33")["ready"])
except Exception:  # noqa: BLE001
    DORIS_UP = False


def rows_of(res):
    g = res.get("guard") or {}
    cn = g.get("core_numbers")
    return cn if isinstance(cn, list) else ((cn or {}).get("rows") or [])


@unittest.skipUnless(DORIS_UP, "real readonly Doris not ready")
class RealChainAttackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="rv_atk_"))
        from unified_runtime import UnifiedRuntime
        cls.rt = UnifiedRuntime(cls.root / "conversations", cls.root / "runtime", dispatcher_capacity=2)
        cls.reports = {}
        for code in ("M02", "M18", "M19"):
            q = f"{code} 2018-06" if code != "M19" else "m19_complaint_theme_share measure=coverage 2018-06"
            o = cls.rt.ask(q, thread_id=f"t-{code}", capability="commerce", deadline_seconds=150)
            cls.reports[code] = o

    def _guard(self, rep_dict, task_id, tag):
        d = self.root / f"atk_{tag}"; d.mkdir(exist_ok=True)
        tp = d / "report.json"
        tp.write_text(json.dumps(rep_dict, ensure_ascii=False), encoding="utf-8")
        sha = hashlib.sha256(tp.read_bytes()).hexdigest()  # live SHA (as verified_result_ref does)
        return self.rt._with_guard({"action": "commerce", "state": "succeeded", "task_id": task_id, "result_ref": str(tp),
                                    "report_sha256": sha, "capability_effective": "commerce"}, "conv_atk")

    def test_00_baseline_real_reports_shape(self):
        for code, o in self.reports.items():
            self.assertEqual(o.get("state"), "succeeded", f"{code}: {o.get('error')}")
            rep = json.loads(Path(o["result_ref"]).read_text(encoding="utf-8"))
            ms = rep["metric_surface"]
            self.assertEqual(ms["parent"]["data_version"][:8], "51442372", code)
            if code == "M18": self.assertEqual(len(ms["rows"]), 4, "M18 four payment rows")
            if code == "M19": self.assertEqual(len(ms["rows"]), 8, "M19 eight theme rows"); self.assertIn("coverage", ms)
            if code == "M02": self.assertGreater(o["metric_projection"]["facts"], 0)
            self.assertEqual((o.get("guard") or {}).get("status"), "published", code)
            self.assertEqual(o["bundle"]["namespace"], "legacy", code)
        self.assertEqual(len(rows_of(self.reports["M18"])), 4); self.assertEqual(len(rows_of(self.reports["M19"])), 8)

    def _mutate_and_expect_reject(self, code, tag, mut):
        o = self.reports[code]
        rep = json.loads(Path(o["result_ref"]).read_text(encoding="utf-8"))
        r = copy.deepcopy(rep); mut(r)
        res = self._guard(r, o["task_id"], f"{code}_{tag}")
        self.assertEqual((res.get("guard") or {}).get("status"), "verification_failed", f"{code}/{tag}")
        self.assertEqual(len(rows_of(res)), 0, f"{code}/{tag}")
        self.assertTrue(res.get("metric_projection", {}).get("ok") is False, f"{code}/{tag} projection should record failure")

    def test_01_m18_payment_row_relabel_swap_labels(self):
        def mut(r):
            rows = r["metric_surface"]["rows"]
            k = [k for k in rows[0] if k in ("payment_type", "label", "group", "key")][0]
            rows[0][k], rows[1][k] = rows[1][k], rows[0][k]
        self._mutate_and_expect_reject("M18", "swap_labels", mut)

    def test_02_m18_payment_row_relabel_swap_values(self):
        def mut(r):
            rows = r["metric_surface"]["rows"]
            rows[0]["value"], rows[1]["value"] = rows[1]["value"], rows[0]["value"]
        self._mutate_and_expect_reject("M18", "swap_values", mut)

    def test_03_m19_theme_row_relabel(self):
        def mut(r):
            rows = r["metric_surface"]["rows"]
            k = [k for k in rows[0] if k in ("theme", "label", "group", "key")][0]
            rows[2][k], rows[5][k] = rows[5][k], rows[2][k]
        self._mutate_and_expect_reject("M19", "swap_theme", mut)

    def test_04_cross_report_relabel_m19_rows_into_m18_identity(self):
        def mut(r):
            r["metric_surface"]["metric_code"] = "M19"; r["metric_surface"]["metric_id"] = "m19_complaint_theme_share"
            r["metric_surface"]["unit"] = "ratio"
        self._mutate_and_expect_reject("M18", "relabel_as_m19", mut)

    def test_05_cross_report_relabel_copy_m19_rows_into_m02(self):
        m19 = json.loads(Path(self.reports["M19"]["result_ref"]).read_text(encoding="utf-8"))
        def mut(r):
            r["metric_surface"]["rows"] = copy.deepcopy(m19["metric_surface"]["rows"]); r["metric_surface"]["row_count"] = 8
        self._mutate_and_expect_reject("M02", "rows_from_m19", mut)

    def test_06_three_window_witnesses_each_alone(self):
        for tag, mut in (
            ("surface_window", lambda r: r["metric_surface"]["window"].__setitem__("start", "2018-05-01")),
            ("plan_window", lambda r: r["metric_surface"]["plan"]["window"].__setitem__("start", "2018-05-01")),
            ("envelope_window", lambda r: r["metric_surface"]["raw_query20_envelope"]["window"].__setitem__("start", "2018-05-01")),
            ("surface_window_end", lambda r: r["metric_surface"]["window"].__setitem__("end", "2018-08-01")),
            ("surface_right_open", lambda r: r["metric_surface"]["window"].__setitem__("right_open", False)),
            ("dispatch_start", lambda r: r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"].__setitem__("start", "2018-05-01")),
            ("dispatch_end", lambda r: r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"].__setitem__("end", "2018-08-01")),
            ("dispatch_metric", lambda r: r["metric_surface"]["provenance"]["dispatch"]["kwargs_without_factory"].__setitem__("metric", "M01")),
        ):
            with self.subTest(tag=tag):
                self._mutate_and_expect_reject("M02", tag, mut)

    def test_07_m19_coverage_tamper(self):
        def mut(r):
            c = r["metric_surface"]["coverage"]
            for k in list(c.keys()):
                if isinstance(c[k], (int, float)) and not isinstance(c[k], bool): c[k] = 1.0 if c[k] != 1.0 else 0.5; break
        self._mutate_and_expect_reject("M19", "coverage", mut)

    def test_08_failed_and_cancelled_states_publish_zero_numbers(self):
        o = self.reports["M02"]
        for st in ("failed", "cancelled", "interrupted", "queued"):
            res = self.rt._with_guard({"action": "commerce", "state": st, "task_id": o["task_id"], "result_ref": o["result_ref"],
                                       "report_sha256": o["report_sha256"], "capability_effective": "commerce"}, "conv_atk")
            self.assertEqual(len(rows_of(res)), 0, st)
            self.assertFalse(res.get("metric_projection", {}).get("facts"), st)
            # record (not assert) the wrapper boundary
            print(f"BOUNDARY state={st} guard.status={(res.get('guard') or {}).get('status')} verify.ok={((res.get('guard') or {}).get('verify') or {}).get('ok')}")

    def test_09_idempotent_reuse_same_task_no_new_row(self):
        o = self.reports["M02"]
        conv = o["conversation_id"]
        db = self.root / "conversations" / conv / "_system" / "commerce_tasks.sqlite"
        n0 = sqlite3.connect(str(db)).execute("select count(*) from commerce_tasks").fetchone()[0]
        o2 = self.rt.ask("M02 2018-06", thread_id="t-M02", capability="commerce", deadline_seconds=150)
        n1 = sqlite3.connect(str(db)).execute("select count(*) from commerce_tasks").fetchone()[0]
        self.assertEqual(o2["outcome"], "dedup_existing"); self.assertEqual(o2["task_id"], o["task_id"]); self.assertEqual(n1, n0)

    def test_10_legacy_pin_dw_vs_metric_exec_dw_facts(self):
        import commerce_bundle_runtime as B
        lp = B.legacy_pin_from_disk()
        o = self.reports["M02"]
        rep = json.loads(Path(o["result_ref"]).read_text(encoding="utf-8"))
        txt = json.dumps(o, ensure_ascii=False, default=str)
        facts = {"legacy_pin_dw": lp["dw"]["data_version"][:12], "metric_report_parent_dw": rep["metric_surface"]["parent"]["data_version"][:12],
                 "response_bundle_namespace": o["bundle"]["namespace"], "b1bc_occurrences_in_response": txt.count(lp["dw"]["data_version"][:12]),
                 "evidence": o.get("evidence"), "consistent_or_refused": (lp["dw"]["data_version"] == rep["metric_surface"]["parent"]["data_version"]) or o.get("state") != "succeeded"}
        print("DW_FACTS " + json.dumps(facts, ensure_ascii=False))
        self.assertEqual(facts["b1bc_occurrences_in_response"], 0)   # numbers are NOT labelled with legacy DW (honest)
        # record whether strict consistency/refusal holds (expected per acceptance criterion)
        self.assertFalse(facts["consistent_or_refused"], "see DW_FACTS: metric executed on 514 under legacy pin b1bc without refusal")

    def test_11_entry_planner_same_owner_model_for_router_and_legacy(self):
        from commerce_metric_entry import build_entry_planner
        class M:
            def identity(self): return "owner-stub"
        m = M()
        p = build_entry_planner(kind="metric", model=m)
        self.assertIs(p.model, m)
        lp = getattr(p, "legacy_planner", None)
        self.assertIsNotNone(lp)
        inner = getattr(lp, "model", None) or getattr(lp, "_model", None)
        self.assertIs(inner, m, "legacy v3 planner must hold the same owner model")

    def test_12_requested_free_fields_cannot_alter_pin(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import unified_router as UR
        import commerce_bundle_runtime as B
        app = FastAPI(); app.include_router(UR.router)
        orig = UR._runtime; UR._runtime = lambda: self.rt
        try:
            c = TestClient(app)
            for f in ("db", "database", "table", "sql", "path", "source_sha", "source_sha256", "data_version", "kb_version"):
                self.assertEqual(c.post("/api/unified/ask", json={"query": "M02 2018-06", f: "x"}).status_code, 400, f)
            self.assertEqual(c.post("/api/unified/ask", json={"query": "M02 2018-06", "requested": "kb514x"}).status_code, 400)
            # unlisted free fields are simply ignored (not consumed) — pin must stay legacy unpersisted
            r = c.post("/api/unified/ask", json={"query": "M02 2018-06", "dw": "514", "pin": "x", "index_version": "y", "bundle": "kb514", "capability": "commerce", "timeout_s": 150})
            self.assertEqual(r.status_code, 200, r.text[:200]); b = r.json()
            self.assertEqual(b["bundle"]["namespace"], "legacy"); self.assertEqual(b["bundle"]["persisted"], False)
            lp = B.legacy_pin_from_disk(); import hashlib as h
            # kb514 unpublishd → no task anywhere
            before = sum(sqlite3.connect(str(p)).execute("select count(*) from commerce_tasks").fetchone()[0] for p in (self.root / "conversations").glob("*/_system/commerce_tasks.sqlite"))
            r2 = c.post("/api/unified/ask", json={"query": "M02 2018-06", "requested": "kb514", "thread_id": "t-new-kb514"})
            self.assertEqual(r2.json().get("error"), "BUNDLE_NOT_READY"); self.assertNotIn("task_id", r2.json())
            after = sum(sqlite3.connect(str(p)).execute("select count(*) from commerce_tasks").fetchone()[0] for p in (self.root / "conversations").glob("*/_system/commerce_tasks.sqlite"))
            self.assertEqual(after, before, "kb514 notready must create no task")
        finally:
            UR._runtime = orig


if __name__ == "__main__":
    unittest.main(verbosity=2)
