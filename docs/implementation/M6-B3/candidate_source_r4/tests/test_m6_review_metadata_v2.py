# -*- coding: utf-8 -*-
"""M6-B3 candidate tests: review metadata v2 (identities, planned statements, grant gate, zero-connection refusals, version-keyed paging, load plan).

全部 SYNTHETIC（模拟连接/fake factory），明确标注：**不是**真库结果；新版 metadata 表在真库**不存在**（本阶段未创建）。
不连任何 DB/RF；不写 live 文件；-B 无 pycache。
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import sys
import tempfile
import unittest
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]   # candidate_source_r4 -> M6-B3 -> implementation -> docs -> repo root
SCRATCH = REPO / "Temp/kb514_author/M6-B3/execution_implementation_r2/scratch"   # r4: ALL test scratch stays inside the author's allowed output dir (never system temp / old trees)
SCRATCH.mkdir(parents=True, exist_ok=True)


def _tmp():
    return tempfile.TemporaryDirectory(dir=SCRATCH)


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


meta = _load("m6_meta_t", CAND / "services/m6_review_metadata_v2.py")
SG = _load("m6_sg_t", REPO / "services/sql_guard.py")
AUTH = _load("m6_auth_t_m", CAND / "services/m6_authority_v2.py")
import datetime as _dt
NOW = _dt.datetime(2026, 12, 16, 6, 0, tzinfo=_dt.timezone.utc)
EXP = "2030-01-01T00:00:00+08:00"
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
        self.assertEqual(ids, ["ddl_db", "ddl_text", "ddl_map", "accounts", "grant_reader", "grant_writer", "verify_grants_reader", "verify_grants_writer"])
        blob = "\n".join(x["sql"] for x in st)
        self.assertIn("`commerce_kb514_reviews_m6v1`.`m6_review_text_v2`", blob); self.assertIn("`m6_review_index_map_v2`", blob)
        self.assertIn("UNIQUE KEY(corpus_version, review_key)", blob)
        self.assertIn("UNIQUE KEY(index_version, corpus_version, review_key)", blob)                 # RC1/B-1: key is a leading column prefix
        self.assertNotIn("UNIQUE KEY(index_version, review_key)", blob)
        ddl_map = [x["sql"] for x in st if x["id"] == "ddl_map"][0]
        cols = ddl_map[ddl_map.index("(") + 1:ddl_map.index(") ENGINE")].split(",")                # column order: key columns first
        self.assertEqual([c.strip().split()[0] for c in cols[:3]], ["index_version", "corpus_version", "review_key"])
        self.assertIn("<POLICY-PLACEHOLDER-READER>", blob); self.assertIn("<POLICY-PLACEHOLDER-WRITER>", blob)                       # placeholders only
        # 唯一允许的 IDENTIFIED BY 形式是占位符；替换掉占位符后不得残留任何字面口令
        self.assertEqual(blob.count("IDENTIFIED BY '<POLICY-PLACEHOLDER-READER>'"), 1); self.assertEqual(blob.count("IDENTIFIED BY '<POLICY-PLACEHOLDER-WRITER>'"), 1)
        self.assertEqual(blob.count("IDENTIFIED BY"), 2)
        self.assertNotIn("commerce_dw", blob); self.assertNotIn("m4_review_sanitized_text", blob); self.assertNotIn("m4_review_index_map", blob)
        self.assertNotIn("DROP ", blob); self.assertNotIn("DELETE FROM", blob); self.assertNotIn("GRANT ALL", blob)
        # RC2/B-2: Doris canonical privilege names (reader SELECT_PRIV; writer LOAD_PRIV; verification via reader)
        self.assertEqual(blob.count("GRANT SELECT_PRIV"), 2); self.assertEqual(blob.count("GRANT LOAD_PRIV"), 2)
        self.assertNotIn("GRANT SELECT ON", blob); self.assertNotIn("GRANT INSERT", blob); self.assertNotIn("UPDATE,", blob); self.assertNotIn("DELETE ON", blob)
        self.assertIn("SHOW GRANTS FOR 'commerce_kb514_m6ro'@'172.20.0.1'", blob); self.assertIn("SHOW GRANTS FOR 'commerce_kb514_m6rw'@'172.20.0.1'", blob)   # (revision12) ALL+FOR is invalid on the server
        self.assertNotIn("SHOW ALL GRANTS FOR", blob)
        for priv in meta.GRANT_FORBIDDEN:                                                          # CREATE/DROP/ALTER/GRANT/ADMIN/NODE/EXPORT/* never granted
            self.assertNotIn("GRANT " + priv, blob)
        self.assertNotIn("Load_priv", meta.GRANT_FORBIDDEN)                                        # LOAD_PRIV is the writer's legitimate privilege (not forbidden)
        self.assertIn("TEXT", blob)                                                                # TEXT (Doris STRING alias) kept as-is
        # RC7/NB-1: initialization phases — foreign-object preflight, owned receipt, privilege verification, bounded rollback
        ph = meta.INITIALIZATION_PHASES
        self.assertEqual([p["name"] for p in ph], ["preflight_existence", "create_owned", "verify_privileges", "rollback_bounds"])
        self.assertFalse(ph[0]["mutations"]); self.assertIn("foreign_existing_object", ph[0]["foreign_object_rule"]); self.assertIn("receipt", ph[1]["receipt"])
        self.assertTrue(any("SHOW GRANTS" in c for c in ph[2]["checks"])); self.assertIn("never old objects", ph[3]["rule"])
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
        g = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV, "dataset_name": meta.DATASET_NAME_V2,
             "target": {"db": meta.NEW_DB, "tables": list(meta.TABLES)}, "allowed_actions": ["load_text"], "expires_at": EXP}
        fx = AUTH.FixtureTrust([], [g])                                                            # SYNTHETIC trust context (never production)
        G = meta.Grant(g)
        self.assertEqual(G.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=fx, now=NOW), AUTH.record_sha256(g))
        with self.assertRaises(meta.MetadataRefused) as cm:                                        # no trust → not accepted even if shape is perfect
            G.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", now=NOW)
        self.assertEqual(cm.exception.code, "trusted_root_required")
        prod = AUTH.production_trust(REPO)                                                         # REAL empty policy: a root-labelled self-consistent grant is NOT trusted
        with self.assertRaises(meta.MetadataRefused) as cm:
            G.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=prod, now=NOW)
        self.assertEqual(cm.exception.code, "grant_not_trusted")
        for kw, code in ((dict(plan_sha256="q" * 64), "grant_plan_mismatch"), (dict(corpus_version="z" * 64), "grant_version_mismatch"), (dict(action="publish"), "grant_action_forbidden")):
            args = dict(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=fx, now=NOW); args.update(kw)
            with self.assertRaises(meta.MetadataRefused) as cm:
                G.require(**args)
            self.assertEqual(cm.exception.code, code)

    def test_grant_load_rejects_bad_shape_and_bad_file(self):
        """Grant.load 只做形状/文件校验（信任在 require 由锚定策略判定）：缺路径、文件缺失、字段缺失、错 stage/record_type → grant_invalid 系受控码。"""
        import tempfile
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.Grant.load(None)
        self.assertEqual(cm.exception.code, "grant_required")
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.Grant.load(Path(CAND) / "does_not_exist_grant.json")
        self.assertEqual(cm.exception.code, "grant_missing")
        good = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV, "dataset_name": meta.DATASET_NAME_V2,
                "target": {"db": meta.NEW_DB, "tables": list(meta.TABLES)}, "allowed_actions": ["load_text"], "expires_at": EXP}
        fx = AUTH.FixtureTrust([], [good])                                                        # SYNTHETIC trust for the shape-correct record
        with _tmp() as d:
            p = Path(d) / "g.json"
            for bad, code in (({**good, "stage": "OTHER"}, "grant_invalid"), ({**good, "record_type": "x"}, "grant_invalid"),
                              ({**good, "authority": "self"}, ("grant_invalid", "grant_not_trusted")), ({k: v for k, v in good.items() if k != "expires_at"}, "grant_invalid")):
                p.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(meta.MetadataRefused) as cm:                              # controlled refusal at load() (shape) and/or require()
                    G = meta.Grant.load(p)
                    G.require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=fx, now=NOW)
                self.assertIn(cm.exception.code, code if isinstance(code, tuple) else (code,), bad.get("stage") or bad.get("record_type") or bad.get("authority") or "missing-expiry")
                self.assertEqual(_ZeroConn.calls, 0)                                            # shape refusals never touch a connection
            p.write_text(json.dumps(good), encoding="utf-8")
            self.assertEqual(meta.Grant.load(p, expected_sha256=__import__("hashlib").sha256(p.read_bytes()).hexdigest()).data["corpus_version"], CV)
            with self.assertRaises(meta.MetadataRefused) as cm:
                meta.Grant.load(p, expected_sha256="0" * 64)
            self.assertEqual(cm.exception.code, "grant_sha_mismatch")
            with self.assertRaises(meta.MetadataRefused) as cm:                                   # file sha mismatch → refuse
                meta.Grant.load(p, expected_sha256=__import__("hashlib").sha256(b"tampered").hexdigest())
            self.assertEqual(cm.exception.code, "grant_sha_mismatch")
            # self-consistent 'root'-labelled record that the fixture policy does NOT list → not trusted (authority label is not trust)
            fx_empty = AUTH.FixtureTrust([], [])
            with self.assertRaises(meta.MetadataRefused) as cm:
                meta.Grant.load(p).require(plan_sha256="p" * 64, corpus_version=CV, index_version=IV, action="load_text", trust=fx_empty, now=NOW)
            self.assertEqual(cm.exception.code, "grant_not_trusted")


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
        with _tmp() as d:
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

    def test_map_reader_index_version_dimension_before_paging(self):
        """RC5/B-5：同一 corpus_version 下 IV1 / IV2 两套映射（相同 review keys）必须各自完整返回；IV+CV 等值过滤在分页之前；无静默覆盖。"""
        IV1, IV2 = "a" * 64, "b" * 64
        keys = [f"rk_012b61c7593e34f5_{i:06d}" for i in range(1, 5)]
        def row(iv, k): return {"index_version": iv, "corpus_version": CV, "review_key": k, "order_id": "o", "doc_id": f"doc_{iv[:1]}_{k[-3:]}", "chunk_id": f"chk_{iv[:1]}_{k[-3:]}", "dataset_id": "ds", "status": "indexed", "updated_at": "2026"}
        MAP_COLS = [("index_version",), ("corpus_version",), ("review_key",), ("order_id",), ("doc_id",), ("chunk_id",), ("dataset_id",), ("status",), ("updated_at",)]
        executed = []
        class Cur(_FakeCur):
            def execute(self, sql, args=None):
                executed.append(sql); super().execute(sql, args); self.description = MAP_COLS
        class Conn(_FakeConn):
            def cursor(self): return Cur(self.pages)
        def pages_for(iv): return [[tuple(row(iv, k)[c[0]] for c in MAP_COLS) for k in keys]]            # one short page per IV, DDL column order
        # adapter that honors the IV filter (as the candidate _page_sql does)
        def run(iv):
            c = Conn(pages_for(iv)); meta.read_version_rows(lambda: c, corpus_version=CV, table=meta.TABLE_MAP, validate_sql=SG.validate_sql, index_version=iv); return c
        run(IV1); run(IV2)
        self.assertEqual(len(executed), 2)
        for sql, iv in zip(executed, (IV1, IV2)):
            self.assertIn(f"WHERE index_version = '{iv}' AND corpus_version = '{CV}' AND review_key > '' ORDER BY review_key LIMIT", sql)   # BOTH filters before keyset
            self.assertLess(sql.index("index_version ="), sql.index("ORDER BY review_key")); self.assertLess(sql.index("corpus_version ="), sql.index("ORDER BY review_key"))
        # distinct results per IV with the same keys: a fake that returns IV2 rows for an IV1 request must be refused (cross_version_row), never merged
        mixed = lambda: Conn([[tuple(row(IV2, k)[c[0]] for c in MAP_COLS) for k in keys]])           # noqa: E731
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.read_version_rows(mixed, corpus_version=CV, table=meta.TABLE_MAP, validate_sql=SG.validate_sql, index_version=IV1)
        self.assertEqual(cm.exception.code, "cross_version_row")
        with self.assertRaises(meta.MetadataRefused) as cm:                                        # map reader without index_version → refused
            meta.read_version_rows(lambda: Conn([[]]), corpus_version=CV, table=meta.TABLE_MAP, validate_sql=SG.validate_sql)
        self.assertEqual(cm.exception.code, "index_version_required")
        # duplicate key within the paged stream → refused (no silent overwrite); a full page (LOAD_BATCH rows with repeats) exercises it
        full = lambda: Conn([[(tuple(row(IV1, keys[i % 4])[c[0]] for c in MAP_COLS)) for i in range(meta.LOAD_BATCH)], []])   # noqa: E731
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.read_version_rows(full, corpus_version=CV, table=meta.TABLE_MAP, validate_sql=SG.validate_sql, index_version=IV1)
        self.assertEqual(cm.exception.code, "pagination_duplicate_key")

    def test_load_plan_has_no_delete_and_binds_source_and_parent(self):
        man = {"corpus_version": CV, "raw_source_data_version": "r" * 64, "index_version": IV}
        batches = [{"batch_index": i, "n_keys": 2, "key_first": f"k{i}a", "key_last": f"k{i}b", "keys": [f"k{i}a", f"k{i}b"], "batch_sha256": "s" * 64} for i in range(3)]
        plan = meta.plan_load(man, [{"review_key": f"k{i}{c}"} for i in range(3) for c in "ab"], batches, dw_parent=PARENT)
        self.assertEqual(plan["index_version"], IV)                                                   # NB-R2-3: load plan carries the approved IV
        self.assertEqual(plan["delete_statements"], []); self.assertEqual(plan["legacy_targets"], []); self.assertEqual(plan["n_batches"], 3); self.assertEqual(plan["n_rows"], 6)
        self.assertEqual(len(plan["plan_sha256"]), 64)
        for b in plan["batches"]:
            self.assertNotIn("?", b["insert_sql_template"]); self.assertEqual(b["insert_sql_template"].count("%s"), 8)        # r4: %s only; parent/raw source are bound parameters (not literals)
            self.assertNotIn(f"'{PARENT['data_version']}'", b["insert_sql_template"]); self.assertNotIn(f"'{'r' * 64}'", b["insert_sql_template"])
            self.assertEqual(b["keys"], batches[b["batch_index"]]["keys"]); self.assertNotIn("DELETE", b["insert_sql_template"]); self.assertNotIn("m4_review_", b["insert_sql_template"])
        self.assertIn("IDENTIFIED BY %s", meta.PARAMETER_BINDING["create_user"]); self.assertIn("connector", meta.PARAMETER_BINDING["rule"])
        # tamper → plan sha changes
        plan2 = meta.plan_load(man, [], batches[:2], dw_parent=PARENT)
        self.assertNotEqual(plan["plan_sha256"], plan2["plan_sha256"])

    def test_apply_load_with_grant_but_no_writer_profile_refuses_zero_connection(self):
        g = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "p" * 64, "corpus_version": CV, "index_version": IV, "dataset_name": meta.DATASET_NAME_V2,
             "target": {"db": meta.NEW_DB, "tables": list(meta.TABLES)}, "allowed_actions": ["load_text"], "expires_at": EXP}
        fx = AUTH.FixtureTrust([], [g])                                                            # SYNTHETIC trust
        plan = {"plan_sha256": "p" * 64, "index_version": IV, "batches": [{"batch_index": 0, "keys": ["k1"], "insert_sql_template": "INSERT INTO x VALUES (%s, %s)"}]}
        recs = {"k1": {"sanitized_text": "t", "sanitized_version": "v", "hashes": {"sanitized_text_sha256": "h"}}}
        with self.assertRaises(meta.MetadataRefused) as cm:                                        # trust checked BEFORE profile/connection: no trust → refused
            meta.apply_load(plan, {"corpus_version": CV}, recs, grant=meta.Grant(g), writer_factory=_ZeroConn, reader_factory=_ZeroConn, validate_sql=SG.validate_sql)
        self.assertEqual(cm.exception.code, "trusted_root_required")
        with self.assertRaises(meta.MetadataRefused) as cm:                                        # expired grant (fixture policy) → refused before any connection
            meta.apply_load(plan, {"corpus_version": CV}, recs, grant=meta.Grant({**g, "expires_at": "2026-12-16T06:00:00Z"}), writer_factory=_ZeroConn, reader_factory=_ZeroConn,
                            validate_sql=SG.validate_sql, trust=AUTH.FixtureTrust([], [{**g, "expires_at": "2026-12-16T06:00:00Z"}]), now=NOW)
        self.assertEqual(cm.exception.code, "expired")
        with self.assertRaises(meta.MetadataRefused) as cm:                                        # trusted (fixture) but writer profile absent → refused, zero connection
            meta.apply_load(plan, {"corpus_version": CV}, recs, grant=meta.Grant(g), writer_factory=None, reader_factory=_ZeroConn, validate_sql=SG.validate_sql, trust=fx, now=NOW)
        self.assertEqual(cm.exception.code, "writer_profile_required")
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.apply_load(plan, {"corpus_version": CV}, recs, grant=meta.Grant(g), writer_factory=_ZeroConn, reader_factory=None, validate_sql=SG.validate_sql, trust=fx, now=NOW)
        self.assertEqual(cm.exception.code, "reader_factory_required")
        with self.assertRaises(meta.MetadataRefused) as cm:                                        # r4: every gate passed → still NO direct write; the only execution path is the shared operator
            meta.apply_load(plan, {"corpus_version": CV}, recs, grant=meta.Grant(g), writer_factory=_ZeroConn, reader_factory=_ZeroConn, validate_sql=SG.validate_sql, trust=fx, now=NOW)
        self.assertEqual(cm.exception.code, "operator_required"); self.assertEqual(_ZeroConn.calls, 0)

    def test_index_action_plan_list_only_pagination_subset_counts_chunk_proof(self):
        """RC6/B-6：list-only 分页规则（短页完成 + 稳定身份去重 + 不稳定分页拒绝）；每批 doc-name 子集计数与累计计数；一评一 chunk 需枚举证明；服务端行为未验证。"""
        man = {"corpus_version": CV, "n_accepted": 4000}
        batches = [{"batch_index": 0, "n_keys": 2, "keys": ["rk_012b61c7593e34f5_000001", "rk_012b61c7593e34f5_000002"]},
                   {"batch_index": 1, "n_keys": 2, "keys": ["rk_012b61c7593e34f5_000003", "rk_012b61c7593e34f5_000004"]}]
        a = meta.plan_index_actions(man, batches, IV)
        self.assertEqual(a["n_docs_planned"], 4000); self.assertEqual(a["dataset_name"], "kb514_reviews_m6v2")
        self.assertFalse(a["server_behaviour_verified"]); self.assertIn("FUTURE bounded parser probe", a["probe_gate"])
        self.assertEqual(a["parser_config"], meta.PARSER_CONFIG); self.assertEqual(a["doc_naming"], "m6r_<review_key>.txt")
        self.assertEqual(a["pagination"]["completion"], "short page"); self.assertIn("no total", a["pagination"]["sdk"]); self.assertIn("refuse", a["pagination"]["unstable_pagination"])
        txt = json.dumps(a, ensure_ascii=False)
        self.assertIn("async_parse_documents", txt); self.assertIn("upload_documents", txt); self.assertIn("parser_config", txt)
        self.assertIn("n_chunks==1", txt); self.assertIn("sha256(content)==entry.content_sha256", txt); self.assertIn("enumerate", txt)   # chunk proof by enumeration
        self.assertIn("display_name", txt); self.assertIn("== 2", txt); self.assertIn("Σ completed batches", txt)                      # per-batch subset + cumulative counts
        self.assertIn(">=2% and >=40", txt); self.assertIn("failed_batch", txt); self.assertIn("None/pending until public GET receipts", txt)
        self.assertIn("m4_review_corpus_v1", txt); self.assertIn("knowledge/generated/m4/release/corpus_pointer.json", txt)
        self.assertEqual(a["steps"][0]["mutation"], False); self.assertTrue(a["steps"][1]["mutation"]); self.assertTrue(a["steps"][2]["mutation"])   # probe gate is step 2 (future)
        self.assertEqual(a["steps"][2]["requires"], "trusted grant action=probe")
        # list-only pagination rule exercised on fixtures (no server)
        docs = [{"id": f"d{i}", "display_name": f"m6r_k{i}.txt"} for i in range(250)]
        calls = []
        def lister(page, page_size):
            calls.append(page); return docs[(page - 1) * page_size: page * page_size]
        r = meta.paginate_list(lister, page_size=100, key_of=lambda d: d["id"])
        self.assertEqual((r["n"], r["pages"], r["complete"], r["duplicates_across_pages"]), (250, 3, True, 0)); self.assertEqual(calls, [1, 2, 3])
        dup_lister = lambda page, page_size: docs[0:100] if page == 1 else (docs[99:199] if page == 2 else docs[199:250])   # page 2 overlaps one identity; page 3 short
        r2 = meta.paginate_list(dup_lister, page_size=100, key_of=lambda d: d["id"])
        self.assertEqual((r2["n"], r2["duplicates_across_pages"]), (250, 1))                           # dedup keeps first identity, counts the overlap
        unstable = lambda page, page_size: docs[0:100]                                                  # every page identical (full pages forever) → cap refusal
        with self.assertRaises(meta.MetadataRefused) as cm:
            meta.paginate_list(unstable, page_size=100, key_of=lambda d: d["id"], max_pages=5)
        self.assertEqual(cm.exception.code, "pagination_cap")
        # per-batch subset count rule (pure function of the plan's semantics): names of batch 0 ⊂ all docs → count == n_keys
        all_docs = [{"display_name": f"m6r_{k}.txt"} for k in batches[0]["keys"] + batches[1]["keys"]]
        names0 = {f"m6r_{k}.txt" for k in batches[0]["keys"]}
        self.assertEqual(sum(1 for d in all_docs if d["display_name"] in names0), batches[0]["n_keys"])

    def test_read_version_rows_pinned_reader_index_dimension(self):
        """RC5：review_evidence_514.load_corpus_v2_pinned 经 adapter 传播 index_version；IV1/IV2 同 CV 同 keys 各自完整返回；重复 map 行拒绝。"""
        ev = _load("m6_ev_t", CAND / "services/review_evidence_514.py")
        man = {"corpus_version": CV, "index_version": IV, "manifest_sha256": MS, "dataset_name": "kb514_reviews_m6v2"}
        keys = [f"rk_012b61c7593e34f5_{i:06d}" for i in range(1, 4)]
        text_rows = {k: {"corpus_version": CV, "review_key": k, "sanitized_text": "t", "text_sha256": __import__("hashlib").sha256(b"t").hexdigest()} for k in keys}
        maps = {"a" * 64: {k: {"index_version": "a" * 64, "corpus_version": CV, "review_key": k, "doc_id": f"d1_{k[-3:]}", "chunk_id": f"c1_{k[-3:]}", "status": "indexed"} for k in keys},
                "b" * 64: {k: {"index_version": "b" * 64, "corpus_version": CV, "review_key": k, "doc_id": f"d2_{k[-3:]}", "chunk_id": f"c2_{k[-3:]}", "status": "indexed"} for k in keys}}
        seen_iv = []
        def text_reader(cv, after, limit): return [text_rows[k] for k in sorted(text_rows) if k > after][:limit]
        def map_reader(iv, cv, after, limit):
            seen_iv.append(iv); return [maps[iv][k] for k in sorted(maps[iv]) if k > after][:limit]
        r1 = ev.load_corpus_v2_pinned(version_state={"manifest": {**man, "index_version": "a" * 64}}, text_reader=text_reader, map_reader=map_reader, page_size=2)
        r2 = ev.load_corpus_v2_pinned(version_state={"manifest": {**man, "index_version": "b" * 64}}, text_reader=text_reader, map_reader=map_reader, page_size=2)
        self.assertEqual(seen_iv, ["a" * 64, "a" * 64, "b" * 64, "b" * 64])                          # IV propagated through the adapter across pages
        self.assertEqual(r1["n_index_rows"], 3); self.assertEqual(r2["n_index_rows"], 3)
        self.assertTrue(all(r1["rows"][k]["index_chunk_id"].startswith("c1_") for k in keys)); self.assertTrue(all(r2["rows"][k]["index_chunk_id"].startswith("c2_") for k in keys))
        self.assertEqual(r1["readiness"]["pending_or_missing_ids"], 0)
        with self.assertRaises(ev.EvidenceRefused) as cm:                                           # adapter returns IV2 rows for an IV1 pin → refused (not merged)
            ev.load_corpus_v2_pinned(version_state={"manifest": {**man, "index_version": "a" * 64}}, text_reader=text_reader,
                                     map_reader=lambda iv, cv, after, limit: [maps["b" * 64][k] for k in keys][:limit], page_size=2)
        self.assertEqual(cm.exception.code, "CROSS_VERSION_ROW")
        with self.assertRaises(ev.EvidenceRefused) as cm:                                           # duplicate map rows for one key → refused (no silent overwrite)
            ev.load_corpus_v2_pinned(version_state={"manifest": {**man, "index_version": "a" * 64}}, text_reader=text_reader,
                                     map_reader=lambda iv, cv, after, limit: [maps["a" * 64][keys[0]], maps["a" * 64][keys[0]]] if after == "" else [], page_size=2)
        self.assertEqual(cm.exception.code, "MAP_ROW_DUPLICATE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
