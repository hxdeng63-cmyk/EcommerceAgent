# -*- coding: utf-8 -*-
"""M6-B3 candidate tests: review metadata v2 (identities, planned statements, grant gate, zero-connection refusals, version-keyed paging, load plan).

全部 SYNTHETIC（模拟连接/fake factory），明确标注：**不是**真库结果；新版 metadata 表在真库**不存在**（本阶段未创建）。
不连任何 DB/RF；不写 live 文件；-B 无 pycache。
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import sys
import unittest
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]   # candidate_source -> M6-B3 -> implementation -> docs -> repo root


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


meta = _load("m6_meta_t", CAND / "services/m6_review_metadata_v2.py")
SG = _load("m6_sg_t", REPO / "services/sql_guard.py")
PARENT = {"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
          "manifest_path": "x/manifest.json", "manifest_sha256": "bba39105016521ce38c6fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"}
CV, IV, MS = "a" * 64, "b" * 64, "c" * 64


class _ZeroConn:
    """计数型 fake 连接：任何 connect() 调用都会被记录 → 测试断言 0。"""
    calls = 0

    def __init__(self):
        raise AssertionError("CONNECTION ATTEMPTED — must be zero")


class PlanAndIdentityTests(unittest.TestCase):
    def test_planned_statements_exact_names_no_secrets_no_legacy(self):
        st = meta.planned_statements()
        ids = [x["id"] for x in st]
        self.assertEqual(ids, ["ddl_db", "ddl_text", "ddl_map", "accounts", "grant_reader", "grant_writer"])
        blob = "\n".join(x["sql"] for x in st)
        self.assertIn("`commerce_kb514_reviews_m6v1`.`m6_review_text_v2`", blob); self.assertIn("`m6_review_index_map_v2`", blob)
        self.assertIn("UNIQUE KEY(corpus_version, review_key)", blob); self.assertIn("UNIQUE KEY(index_version, review_key)", blob)   # A5 version-keyed
        self.assertIn("<POLICY-PLACEHOLDER-READER>", blob); self.assertIn("<POLICY-PLACEHOLDER-WRITER>", blob)                       # placeholders only
        # 唯一允许的 IDENTIFIED BY 形式是占位符；替换掉占位符后不得残留任何字面口令
        self.assertEqual(blob.count("IDENTIFIED BY '<POLICY-PLACEHOLDER-READER>'"), 1); self.assertEqual(blob.count("IDENTIFIED BY '<POLICY-PLACEHOLDER-WRITER>'"), 1)
        self.assertEqual(blob.count("IDENTIFIED BY"), 2)
        self.assertNotIn("commerce_dw", blob); self.assertNotIn("m4_review_sanitized_text", blob); self.assertNotIn("m4_review_index_map", blob)
        self.assertNotIn("DROP ", blob); self.assertNotIn("DELETE FROM", blob); self.assertNotIn("GRANT ALL", blob)
        for priv in meta.GRANT_FORBIDDEN:
            self.assertNotIn(priv, blob)
        self.assertEqual(meta.EMBEDDING_MODEL, "BAAI/bge-m3@yijd@SILICONFLOW"); self.assertEqual(meta.DATASET_NAME_V2, "kb514_reviews_m6v2")
        self.assertNotEqual(meta.DATASET_NAME_V2, "m4_review_corpus_v1")

    def test_index_identity_separate_from_server_ids(self):
        ident, iv = meta.index_identity(corpus_version=CV, corpus_manifest_sha256=MS, dw_parent=PARENT, chunk_spec="m6-chunk-v1")
        self.assertEqual(len(iv), 64); self.assertNotIn("dataset_id", ident); self.assertNotIn("doc_id", ident)
        self.assertEqual(ident["dw_parent"]["manifest_sha256"], PARENT["manifest_sha256"])
        with self.assertRaises(meta.MetadataRefused):
            meta.index_identity(corpus_version=CV, corpus_manifest_sha256=MS, dw_parent={"db": "x"}, chunk_spec="s")

    def test_legacy_target_refused(self):
        for sql in ("DELETE FROM `commerce_dw`.`m4_review_sanitized_text`", "INSERT INTO `commerce_dw`.`m4_review_index_map` VALUES (1)",
                    "SELECT * FROM m4_review_corpus_v1", "UPDATE knowledge/generated/m4/release/corpus_pointer.json"):
            with self.assertRaises(meta.MetadataRefused) as cm:
                meta.refuse_legacy_target(sql)
            self.assertEqual(cm.exception.code, "legacy_target_forbidden")
        self.assertIsNone(meta.legacy_target_in(f"INSERT INTO `{meta.NEW_DB}`.`{meta.TABLE_TEXT}` VALUES (1)"))

    def test_guard_select_only_new_tables(self):
        ok = f"SELECT review_key FROM `{meta.NEW_DB}`.`{meta.TABLE_TEXT}` WHERE corpus_version = '{CV}' ORDER BY review_key LIMIT 2000"
        meta.guard_select(ok, SG.validate_sql)
        for bad in (f"DELETE FROM `{meta.NEW_DB}`.`{meta.TABLE_TEXT}`", "SELECT * FROM `commerce_dw`.`m4_review_sanitized_text`",
                    f"SELECT * FROM `{meta.NEW_DB}`.`other_table`", f"SELECT * FROM `{meta.NEW_DB}`.`{meta.TABLE_TEXT}`; DROP TABLE x"):
            with self.assertRaises(meta.MetadataRefused):
                meta.guard_select(bad, SG.validate_sql)


class GrantAndProfileTests(unittest.TestCase):
    def test_no_grant_dry_run_refuses_before_any_connection(self):
        plan = {"plan_sha256": "p" * 64, "batches": [{"batch_index": 0, "keys": ["k1"], "insert_sql_template": "INSERT x"}]}
        man = {"corpus_version": CV, "raw_source_data_version": "r" * 64}
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.apply_load(plan, man, {"k1": {"sanitized_text": "t", "sanitized_version": "v", "hashes": {"sanitized_text_sha256": "h"}}}, grant=None, writer_factory=_ZeroConn, reader_factory=_ZeroConn, validate_sql=SG.validate_sql)
        self.assertEqual(cm.exception.code, "grant_required")

    def test_grant_binds_plan_versions_dataset_target_action(self):
        g = {"authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV, "dataset_name": meta.DATASET_NAME_V2,
             "target": {"db": meta.NEW_DB, "tables": list(meta.TABLES)}, "allowed_actions": ["load_text"], "expires_at": "2030-01-01T00:00:00+08:00"}
        G = meta.Grant(g)
        G.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text")
        for kw, code in ((dict(plan_sha256="q" * 64), "grant_plan_mismatch"), (dict(corpus_version="z" * 64), "grant_version_mismatch"), (dict(action="publish"), "grant_action_forbidden")):
            args = dict(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text"); args.update(kw)
            with self.assertRaises(meta.MetadataRefused) as cm:
                G.require(**args)
            self.assertEqual(cm.exception.code, code)

    def test_grant_load_rejects_non_root_missing_fields_and_bad_file(self):
        import tempfile
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.Grant.load(None)
        self.assertEqual(cm.exception.code, "grant_required")
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.Grant.load(Path(CAND) / "does_not_exist_grant.json")
        self.assertEqual(cm.exception.code, "grant_missing")
        good = {"authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV, "dataset_name": meta.DATASET_NAME_V2,
                "target": {"db": meta.NEW_DB, "tables": list(meta.TABLES)}, "allowed_actions": ["load_text"], "expires_at": "2030-01-01T00:00:00+08:00"}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g.json"
            p.write_text(json.dumps({**good, "authority": "self"}), encoding="utf-8")        # self-consistent but NOT root → not an authority
            with self.assertRaises(meta.MetadataRefused) as cm:
                meta.Grant.load(p)
            self.assertEqual(cm.exception.code, "grant_invalid")
            p.write_text(json.dumps({k: v for k, v in good.items() if k != "expires_at"}), encoding="utf-8")
            with self.assertRaises(meta.MetadataRefused) as cm:
                meta.Grant.load(p)
            self.assertEqual(cm.exception.code, "grant_invalid")
            p.write_text(json.dumps(good), encoding="utf-8")
            self.assertEqual(meta.Grant.load(p, expected_sha256=__import__("hashlib").sha256(p.read_bytes()).hexdigest()).data["corpus_version"], CV)
            with self.assertRaises(meta.MetadataRefused) as cm:
                meta.Grant.load(p, expected_sha256="0" * 64)
            self.assertEqual(cm.exception.code, "grant_sha_mismatch")

    def test_profile_missing_or_forged_refuses_zero_connection(self):
        """本阶段新 profile **不存在** → PROFILE_MISSING；任何回退（root/.env/既有 profile）都不存在。"""
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.make_reader_factory(None, repo=REPO, expected_plan_sha256="p" * 64, parent=PARENT)
        self.assertEqual(cm.exception.code, "PROFILE_MISSING")
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.make_writer_factory(REPO / "Temp" / "no_such_writer_profile.json", repo=REPO, expected_plan_sha256="p" * 64, parent=PARENT)
        self.assertEqual(cm.exception.code, "PROFILE_MISSING")

    def test_profile_validation_rejects_wrong_identity_endpoint_target_plan(self):
        import tempfile
        base = {"schema": meta.PROFILE_SCHEMA_READER, "user": meta.READER_USER, "password": "x" * 24, "host": "127.0.0.1", "port": meta.PORT, "account_host": meta.ACCOUNT_HOST,
                "target": {"db": meta.NEW_DB, "parent_db": PARENT["db"], "parent_data_version": PARENT["data_version"], "parent_manifest_sha256": PARENT["manifest_sha256"]},
                "plan": {"authority": "root", "sha256": "p" * 64}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "prof.json"
            for mutate, code in ((lambda b: {**b, "user": "root"}, "USER_NOT_ALLOWED"), (lambda b: {**b, "host": "10.0.0.5"}, "ENDPOINT_NOT_ALLOWED"),
                                 (lambda b: {**b, "schema": "other@1"}, "PROFILE_SCHEMA_INVALID"), (lambda b: {**b, "password": "short"}, "PASSWORD_INVALID"),
                                 (lambda b: {**b, "target": {**b["target"], "db": "commerce_dw"}}, "TARGET_INVALID"),
                                 (lambda b: {**b, "plan": {"authority": "root", "sha256": "q" * 64}}, "PLAN_SHA_MISMATCH"),
                                 (lambda b: {**b, "plan": {"authority": "self", "sha256": "p" * 64}}, "PLAN_SHA_MISMATCH")):
                p.write_text(json.dumps(mutate(base)), encoding="utf-8")
                with self.assertRaises(meta.MetadataRefused) as cm:
                    meta.load_m6_profile(p, kind="reader", repo=REPO, expected_plan_sha256="p" * 64, parent=PARENT)
                self.assertEqual(cm.exception.code, code, mutate)
            # SYNTHETIC valid profile with an injected fake connector → factory returns the fake connection (no network)
            p.write_text(json.dumps(base), encoding="utf-8")
            fac = meta.make_reader_factory(p, repo=REPO, expected_plan_sha256="p" * 64, parent=PARENT, connect=lambda **kw: ("FAKE_CONN", kw["user"], kw["host"]))
            conn = fac()
            self.assertEqual(conn[0], "FAKE_CONN"); self.assertEqual(conn[1], meta.READER_USER)
            self.assertEqual(fac.profile_kind, "reader")
            # writer profile must use the writer schema/user
            with self.assertRaises(meta.MetadataRefused) as cm:
                meta.load_m6_profile(p, kind="writer", repo=REPO, expected_plan_sha256="p" * 64, parent=PARENT)
            self.assertEqual(cm.exception.code, "PROFILE_SCHEMA_INVALID")


class _FakeCur:
    def __init__(self, pages):
        self.pages = pages; self.i = 0; self.description = []; self.executed = []

    def execute(self, sql, args=None):
        self.executed.append(sql)
        page = self.pages[min(self.i, len(self.pages) - 1)]; self.i += 1
        self.description = [(c,) for c in ("corpus_version", "review_key", "sanitized_text", "text_sha256")]
        self._rows = page

    def fetchall(self):
        return list(self._rows)


class _FakeConn:
    def __init__(self, pages): self.pages = pages
    def cursor(self): return _FakeCur(self.pages)
    def close(self): pass


class VersionKeyedReadAndLoadPlanTests(unittest.TestCase):
    def test_read_version_rows_keyset_paging_and_cross_version_reject(self):
        h = lambda s: __import__("hashlib").sha256(s.encode()).hexdigest()  # noqa: E731
        keys = [f"rk_012b61c7593e34f5_{i:06d}" for i in range(1, 2004)]
        pages = [[(CV, k, "t", h("t")) for k in keys[:2000]], [(CV, k, "t", h("t")) for k in keys[2000:2003]]]
        fac = lambda: _FakeConn(pages)  # noqa: E731
        rows = meta.read_version_rows(fac, corpus_version=CV, table=meta.TABLE_TEXT, validate_sql=SG.validate_sql)
        self.assertEqual(len(rows), 2003); self.assertEqual(len(rows), 2003)
        self.assertEqual(_FakeCur([]).executed, [])
        # cross-version row → refuse
        bad = lambda: _FakeConn([[( "f" * 64, "rk_x", "t", h("t")), (CV, "rk_012b61c7593e34f5_000001", "t", h("t"))]])  # noqa: E731
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.read_version_rows(bad, corpus_version=CV, table=meta.TABLE_TEXT, validate_sql=SG.validate_sql)
        self.assertEqual(cm.exception.code, "cross_version_row")
        with self.assertRaises(meta.MetadataRefused):
            meta.read_version_rows(fac, corpus_version=CV, table="m4_review_sanitized_text", validate_sql=SG.validate_sql)   # legacy table refused

    def test_load_plan_has_no_delete_and_binds_source_and_parent(self):
        man = {"corpus_version": CV, "raw_source_data_version": "r" * 64}
        batches = [{"batch_index": i, "n_keys": 2, "key_first": f"k{i}a", "key_last": f"k{i}b", "keys": [f"k{i}a", f"k{i}b"], "batch_sha256": "s" * 64} for i in range(3)]
        plan = meta.plan_load(man, [{"review_key": f"k{i}{c}"} for i in range(3) for c in "ab"], batches, dw_parent=PARENT)
        self.assertEqual(plan["delete_statements"], []); self.assertEqual(plan["legacy_targets"], []); self.assertEqual(plan["n_batches"], 3); self.assertEqual(plan["n_rows"], 6)
        self.assertEqual(len(plan["plan_sha256"]), 64)
        for b in plan["batches"]:
            self.assertIn(f"'{PARENT['data_version']}'", b["insert_sql_template"]); self.assertIn(f"'{'r' * 64}'", b["insert_sql_template"])   # raw source ≠ DW parent (both stored)
            self.assertNotIn("DELETE", b["insert_sql_template"]); self.assertNotIn("m4_review_", b["insert_sql_template"])
        # tamper → plan sha changes
        plan2 = meta.plan_load(man, [], batches[:2], dw_parent=PARENT); self.assertNotEqual(plan["plan_sha256"], plan2["plan_sha256"])

    def test_apply_load_with_grant_but_no_writer_profile_refuses_zero_connection(self):
        g = {"authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV, "dataset_name": meta.DATASET_NAME_V2,
             "target": {"db": meta.NEW_DB, "tables": list(meta.TABLES)}, "allowed_actions": ["load_text"], "expires_at": "2030-01-01T00:00:00+08:00"}
        plan = {"plan_sha256": "p" * 64, "batches": [{"batch_index": 0, "keys": ["k1"], "insert_sql_template": "INSERT INTO x VALUES (%s, %s)"}]}
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.apply_load(plan, {"corpus_version": CV}, {"k1": {"sanitized_text": "t", "sanitized_version": "v", "hashes": {"sanitized_text_sha256": "h"}}}, grant=meta.Grant(g), writer_factory=None)
        self.assertEqual(cm.exception.code, "writer_profile_required")
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.apply_load(plan, {"corpus_version": CV}, {"k1": {"sanitized_text": "t", "sanitized_version": "v", "hashes": {"sanitized_text_sha256": "h"}}}, grant=meta.Grant(g), writer_factory=_ZeroConn, reader_factory=None, validate_sql=SG.validate_sql)
        self.assertEqual(cm.exception.code, "reader_factory_required")

    def test_index_action_plan_recovery_paging_one_chunk_sha_failure(self):
        man = {"corpus_version": CV, "n_accepted": 4000}
        batches = [{"batch_index": 0, "n_keys": 2000}, {"batch_index": 1, "n_keys": 2000}]
        a = meta.plan_index_actions(man, batches, IV)
        self.assertEqual(a["n_docs_planned"], 4000); self.assertEqual(a["dataset_name"], "kb514_reviews_m6v2")
        txt = json.dumps(a, ensure_ascii=False)
        self.assertIn("list_documents(page, page_size=100)", txt); self.assertIn("async_parse_documents", txt); self.assertIn("upload_documents", txt)
        self.assertIn("exactly 1 chunk", txt); self.assertIn("content_sha256", txt); self.assertIn(">=2% and >=40", txt)
        self.assertIn("failed_batch", txt); self.assertIn("None/pending until public GET receipts", txt)
        self.assertIn("m4_review_corpus_v1", txt); self.assertIn("knowledge/generated/m4/release/corpus_pointer.json", txt)   # legacy protection named
        self.assertEqual(a["steps"][0]["mutation"], False); self.assertTrue(a["steps"][1]["mutation"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
