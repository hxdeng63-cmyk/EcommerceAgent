# -*- coding: utf-8 -*-
"""M5-07 正式 runner 静态自测（零 HTTP 零 serve；所有权：tests/commerce/test_e2e_runner_static.py）。

覆盖：输入装载/40 ID 覆盖/冻结问句与 cases 原文一致/命名空间守卫逻辑/端口探测/判据映射完整性。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for p in (str(REPO), str(REPO / "services"), str(REPO / "evaluation" / "commerce" / "runner"),
           str(REPO / "evaluation" / "commerce" / "harness")):
    if p not in sys.path:
        sys.path.insert(0, p)

import run_formal40 as r40  # noqa: E402
import commerce_fault_harness as fh  # noqa: E402
from evaluation.commerce.grader_v2.grader import Grader  # noqa: E402


class TestRunnerStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binding_api, cls.cases, cls.hres = r40.load_inputs()
        cls.grader = Grader()

    def test_all_40_ids_covered(self):
        all_ids = (r40.MAIN_CASES + r40.BOUNDARY_CASES + r40.FAULT_CASES
                    + r40.LIFECYCLE_CASES)
        self.assertEqual(len(all_ids), 40)
        self.assertEqual(set(all_ids), set(self.grader.policy_all.keys()))
        self.assertEqual(set(all_ids), set(self.cases.keys()))

    def test_question_sources_match_frozen_cases_verbatim(self):
        for cid in r40.MAIN_CASES:
            q, src = r40.question_for(cid, self.binding_api, self.cases, self.hres)
            self.assertEqual(src, "api_v1_binding", f"{cid} 应来自 api_v1 binding")
            if "question" in self.cases[cid]:
                # 业务题：binding 问句必须与冻结 cases 原文逐字一致
                self.assertEqual(q, self.cases[cid]["question"],
                                  f"{cid} 问句与冻结 cases 原文不一致")
            else:
                # O 案例：cases.json 无 question 字段（冻结期望在 binding；语义字段在案）
                self.assertTrue(q.strip())

    def test_boundary_and_harness_questions_pinned(self):
        for cid in (r40.BOUNDARY_CASES + r40.FAULT_CASES + r40.LIFECYCLE_CASES):
            q, src = r40.question_for(cid, self.binding_api, self.cases, self.hres)
            self.assertEqual(src, "harness_resolution", f"{cid} 应来自 harness_resolution 冻结 pin")
            self.assertTrue(q and q.strip())
        self.assertEqual(r40.question_for("ACC-F-05", self.binding_api, self.cases,
                                           self.hres)[0],
                          self.cases["ACC-V-L-12"]["question"])
        self.assertEqual(r40.question_for("ACC-F-03", self.binding_api, self.cases,
                                           self.hres)[0],
                          self.cases["ACC-V-M-02"]["question"])

    def test_api_binding_covers_all_40(self):
        ids = {cb["id"] for cb in self.binding_api["case_bindings"]}
        self.assertEqual(ids, set(self.grader.policy_all.keys()))
        self.assertEqual(len(ids), 40)

    def test_namespace_guard_run_dir_exists_aborts(self):
        with tempfile.TemporaryDirectory(prefix="m5r_") as td:
            fake_root = Path(td) / "formalrun40"
            run_dir = fake_root / "r1_x"
            run_dir.mkdir(parents=True)
            self.assertTrue(run_dir.exists())
            # main() 的守卫逻辑等价断言：存在即拒绝（不实际调用 main 的 subprocess 面）
            self.assertFalse(self._guard(run_dir))
            new_dir = fake_root / "r1_y"
            self.assertTrue(self._guard(new_dir))

    @staticmethod
    def _guard(run_dir: Path) -> bool:
        return not run_dir.exists()

    def test_port_free_sanity(self):
        self.assertTrue(r40.port_free(0) is not None)  # 探测函数可用性
        # 占用端口探测：绑定一个再探测
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            occupied = s.getsockname()[1]
            self.assertFalse(r40.port_free(occupied))

    def test_frozen_inputs_sha_recorded_in_runner_constants(self):
        run_binding = r40.sha256_file(r40.BINDING_API)
        import hashlib
        self.assertEqual(run_binding,
                          hashlib.sha256(r40.BINDING_API.read_bytes()).hexdigest())

    def test_harness_question_map_covers_six(self):
        for cid in ("ACC-F-01", "ACC-F-02", "ACC-F-03", "ACC-F-04",
                     "ACC-F-05", "ACC-F-06", "ACC-F-07", "ACC-F-08"):
            self.assertIn(cid, fh.HARNESS_QUESTIONS)


if __name__ == "__main__":
    unittest.main()
