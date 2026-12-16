# -*- coding: utf-8 -*-
"""DV-04 新增适配模块测试：M4/KB 派生重绑定身份公式 + CLI 命名空间/路径守卫。"""
from __future__ import annotations
import json, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "etl"), str(REPO / "etl/dwd_rep_d04"), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import dwd_rep_d04.dv04_binding as DB4  # noqa: E402
import dwd_rep_d04.dv04_cli as CLI  # noqa: E402

OLD_CV = "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f"
OLD_IV = "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe"
NEW_DV = "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0"
OLD_BINDING_SHA = "57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73"


class TestBindingRebind(unittest.TestCase):
    """身份公式：corpus_version/index_version = canonical_content_sha256(identity)，identity 内嵌 d6。"""

    def test_old_identity_self_attests(self):
        art = DB4.load_old_artifacts(REPO)
        self.assertEqual(DB4.verify_corpus_identity(art["corpus_manifest"]), OLD_CV)
        self.assertEqual(DB4.verify_index_identity(art["index_manifest"]), OLD_IV)
        self.assertEqual(art["binding"]["doc_id_map_sha256"][:8], "a530e2b3")

    def test_rebind_changes_corpus_version_content_reused(self):
        art = DB4.load_old_artifacts(REPO)
        new_cm, new_cv = DB4.rebind_corpus_manifest(art["corpus_manifest"], NEW_DV, DB4.NEW_DB)
        self.assertNotEqual(new_cv, OLD_CV)                       # d6 变 → identity 变 → corpus_version 变
        self.assertEqual(DB4.verify_corpus_identity(new_cm), new_cv)  # 新身份自证
        self.assertEqual(new_cm["identity"]["d6"]["data_version"], NEW_DV)
        self.assertEqual(len(new_cm["identity"]["records"]), 800)      # 内容复用
        # 内容 records 逐条不变（除 d6 外 identity 其余键一致）
        old_recs = art["corpus_manifest"]["identity"]["records"]
        self.assertEqual(new_cm["identity"]["records"], old_recs)

    def test_rebind_changes_index_version_and_binding(self):
        art = DB4.load_old_artifacts(REPO)
        new_cm, new_cv = DB4.rebind_corpus_manifest(art["corpus_manifest"], NEW_DV, DB4.NEW_DB)
        new_im, new_iv = DB4.rebind_index_manifest(art["index_manifest"], new_cv, "x" * 64, NEW_DV, DB4.NEW_DB)
        self.assertNotEqual(new_iv, OLD_IV)
        self.assertEqual(DB4.verify_index_identity(new_im), new_iv)
        self.assertEqual(new_im["identity"]["corpus_version"], new_cv)
        self.assertEqual(new_im["identity"]["d6"]["physical_db"], DB4.NEW_DB)
        self.assertEqual(new_im["identity"]["dataset_name"], "m4_review_corpus_v1")  # 复用
        self.assertEqual(new_im["identity"]["expected_doc_count"], 800)              # 复用
        # binding 复用 doc_id_map + dataset，仅 index_version/bound_at 变
        new_binding = DB4.rebind_binding_manifest(art["binding"], new_cv, new_iv, "2026-12-13T00:00:00+08:00")
        self.assertEqual(new_binding["doc_id_map_sha256"], art["binding"]["doc_id_map_sha256"])
        self.assertEqual(new_binding["ragflow_dataset_id"], DB4.M4_DATASET_ID)
        self.assertEqual(new_binding["index_version"], new_iv)

    def test_derive_artifacts_self_consistent_and_registry_count(self):
        r = DB4.derive_m4_kb_artifacts(NEW_DV, DB4.NEW_DB, "2026-12-13T00:00:00+08:00", "2026-12-13T00:00:00Z", REPO)
        d = r["derived"]
        self.assertEqual(d["registry_count"], 6)
        self.assertEqual(d["reused"]["ragflow_dataset_id"], DB4.M4_DATASET_ID)
        self.assertEqual(d["reused"]["corpus_records"], 800)
        self.assertEqual(d["reused"]["kb_entries"], 28)
        # KB content_binding 不变（内容复用），manifest_sha 变（data_version 变）
        self.assertEqual(d["kb_content_binding_sha256"], "00068f186220a956447f881b95673ed8975c7eeb5509e01fec2d91517542af88")
        # 归档 manifest 文件名前缀与 version 强绑定
        self.assertIn("knowledge/generated/m4/release/manifests/corpus__" + d["new_corpus_version"][:8] + ".json", r["files"])
        self.assertIn("knowledge/generated/m4/release/manifests/index__" + d["new_index_version"][:8] + ".json", r["files"])


class TestCliGuards(unittest.TestCase):
    """DV-04 CLI：命名空间/路径守卫 + 默认只读预检。"""

    def test_view_db_misuse_refused(self):
        for bad in ("commerce_dw", "commerce_dw_dv03_rehearsal", "commerce_dw_cand_g514423729791"):
            with self.assertRaises(CLI.GuardError):
                CLI.assert_view_db(bad)
        self.assertEqual(CLI.assert_view_db("commerce_dw_dv04_rehearsal"), "commerce_dw_dv04_rehearsal")

    def test_state_dir_scope_refused(self):
        # 允许根内
        sd = CLI.assert_state_dir_scope(REPO / "docs/implementation/DV-04/rehearsal")
        self.assertIn("DV-04", str(sd))
        CLI.assert_state_dir_scope(REPO / "Temp/dv_author/DV-04/rehearsal")
        # 根外拒绝
        for bad in ("docs/implementation/DV-03/rehearsal", "Temp/dv_author/other", "docs/implementation/D06"):
            with self.assertRaises(CLI.GuardError):
                CLI.assert_state_dir_scope(REPO / bad)

    def test_write_requires_execute(self):
        with self.assertRaises(CLI.GuardError):
            CLI._require_execute(type("A", (), {"execute": False})(), "publish")

    def test_build_ns_only_dv04(self):
        ns = CLI.build_ns(REPO / "docs/implementation/DV-04/rehearsal", "commerce_dw_dv04_rehearsal")
        self.assertEqual(ns.view_db, "commerce_dw_dv04_rehearsal")
        self.assertEqual(ns.mode, "rehearsal")


if __name__ == "__main__":
    unittest.main(verbosity=2)
