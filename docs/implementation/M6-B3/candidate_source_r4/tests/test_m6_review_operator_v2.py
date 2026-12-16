# -*- coding: utf-8 -*-
"""M6-B3 candidate r4 tests: services/m6_review_operator_v2.py — the ONE shared operator path (CLI + fixture fakes inject the SAME Operator class).

标注：全部 SYNTHETIC（fake admin/writer/reader/RF/profile/receipt 适配器 + 内存 registry 的合成 anchor）；**绝不**调用 engine.default_connection_factory、
review_retrieval._rf_client、mysql.connector.connect、requests 或任何真实连接；真实 root anchor 只做拒绝断言（registries=null → registry_not_anchored，
且在**任何适配器构造之前**）。RF 数据对象用**已安装 ragflow_sdk 0.26 的真实类**构造（Document.name / Chunk.content / ParserConfig.to_json 形状），
数据面由内存 FakeRfPort 提供；mysql 参数替换按 connector 语义（%s → 'escaped'）忠实模拟；icacls 永不调用（MemoryProfileStore / mock）。
所有 scratch 只在 Temp/kb514_author/M6-B3/execution_implementation_r2/scratch。
"""
from __future__ import annotations

import hashlib
import importlib.util as _ilu
import io
import json
import contextlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]
SCRATCH = REPO / "Temp/kb514_author/M6-B3/execution_implementation_r2/scratch"
SCRATCH.mkdir(parents=True, exist_ok=True)
NOW = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
EXP = "2030-01-01T00:00:00+08:00"
PARENT = {"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0", "manifest_path": "x", "manifest_sha256": "bba39105016521ce38c6fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"}
TARGET = {"db": "commerce_kb514_reviews_m6v1", "tables": ["m6_review_text_v2", "m6_review_index_map_v2"]}


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


def _tmp():
    return tempfile.TemporaryDirectory(dir=SCRATCH)


OP = _load("m6_op_t", CAND / "services/m6_review_operator_v2.py")
E, P, META, AUTH, REL = OP.EXEC, OP.PROV, OP.META, OP.AUTH, OP.REL
CLI = _load("m6_exec_cli_t", CAND / "ops/reviews/m6_execute_cli.py")
from ragflow_sdk.modules.document import Document  # noqa: E402  — real SDK 0.26 data classes (no network at import/construction)
from ragflow_sdk.modules.chunk import Chunk  # noqa: E402
from ragflow_sdk.modules.dataset import DataSet  # noqa: E402


# ------------------------------------------------------------------ synthetic corpus + plan (r4 sections: inputs / probe / subplan digests)
def _k(i):
    return f"rk_012b61c7593e34f5_{i:06d}"


def _records(n):
    out = {}
    for i in range(1, n + 1):
        txt = f"Bom {i}\nGostei {i}"
        out[_k(i)] = {"review_key": _k(i), "order_id": f"o{i}", "review_score": 5, "sanitized_text": txt, "sanitized_version": "m4san1_7548f8a6328430b99ff05fe5",
                      "hashes": {"sanitized_text_sha256": hashlib.sha256(txt.encode()).hexdigest()}}
    return out


def _entry(rec):
    header = f"review_key={rec['review_key']}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"
    content = header + "\n" + rec["sanitized_text"]
    return {"review_key": rec["review_key"], "order_id": rec["order_id"], "doc_name": "m6r_" + rec["review_key"], "header": header, "header_sha256": hashlib.sha256(header.encode()).hexdigest(),
            "body_sha256": rec["hashes"]["sanitized_text_sha256"], "content_sha256": hashlib.sha256(content.encode()).hexdigest(), "content_bytes": len(content.encode()),
            "doc_id": None, "chunk_id": None, "dataset_id": None, "status": "pending"}


def _batches(records, per=4):
    keys = sorted(records); out = []
    for i in range(0, len(keys), per):
        chunk = keys[i:i + per]; entries = [_entry(records[k]) for k in chunk]
        out.append({"batch_index": i // per, "n_keys": len(chunk), "key_first": chunk[0], "key_last": chunk[-1], "keys": chunk, "entries": entries, "batch_sha256": E.digest(entries)})
    return out


def _plan(records, batches, *, cv="1" * 64, iv="2" * 64, raw="3" * 64):
    probe = E.select_probe_keys(batches, 3)
    plan = {"record_type": "m6_execution_plan@4", "corpus_version": cv, "index_version": iv, "dataset_name": META.DATASET_NAME_V2, "new_db": META.NEW_DB, "tables": list(META.TABLES),
            "load": {"batch_size": 2000, "n_batches": len(batches), "n_rows": len(records), "delete_statements": []},
            "index_actions": {"steps": [], "pagination": {"completion": "short page"}},
            "index_identity": {"index_rule": "m6-index-identity-v2", "corpus_version": cv, "index_manifest_sha256": "c" * 64, "dw_parent": PARENT, "dataset_name_planned": META.DATASET_NAME_V2,
                               "embedding_model": META.EMBEDDING_MODEL, "parser_config": dict(META.PARSER_CONFIG), "doc_naming": E.DOC_NAMING},
            "planned_statements": META.planned_statements(),
            "inputs": {"corpus_version": cv, "corpus_manifest_sha256": "c" * 64, "accepted_keys_sha256": "a" * 64, "sanitized_reviews_sha256": "s" * 64, "raw_source_data_version": raw,
                       "n_accepted": len(records), "n_batches": len(batches), "batches": [{"batch_index": b["batch_index"], "file": f"batches/batch_{b['batch_index']:04d}.json", "n_keys": b["n_keys"], "batch_sha256": b["batch_sha256"]} for b in batches]},
            "probe": {"n": len(probe), "rule": E.PROBE_RULE, "keys": probe, "batch_index": 0},
            "spot_check": {"seed": "m6-spot-check-v1", "fraction": 0.02, "minimum": 40}, "live_source_witnesses": {}}
    plan["subplan_digests"] = E.subplan_digests(plan)
    return plan


def _plan_state(tmp: Path, plan: dict) -> dict:
    p = tmp / "execution_plan.json"; p.write_text(json.dumps(plan, sort_keys=True), encoding="utf-8")
    return E.load_execution_plan(p, expected_file_sha256=E.file_sha256(p))


def _permit(st, actions=("initialize", "probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), exp=EXP, **over):
    return {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": st["plan_file_sha256"], "corpus_version": st["corpus_version"],
            "index_version": st["index_version"], "dataset_name": st["dataset_name"], "target": TARGET, "allowed_actions": list(actions), "expires_at": exp, **over}


def _synthetic_anchor(tmp: Path, *, permits=(), authorities=()):
    """合成 anchor（内存对象 + scratch 目录内的 registry 文件）：registry 记录 = canonical sha + tuple + allowed_actions + expiry；registries 由 root 持有。"""
    repo = tmp / "repo"; rt = repo / "docs/implementation/runtime"; rt.mkdir(parents=True, exist_ok=True)
    def write(name, rtype, records):
        body = {"record_type": rtype, "records": records}
        p = rt / name; p.write_text(json.dumps(body), encoding="utf-8")
        return {"path": f"docs/implementation/runtime/{name}", "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    ex = write("exec_registry.json", "m6-execution-registry@1", [{"sha256": P.digest(g), "tuple": {"corpus_version": g["corpus_version"], "index_version": g["index_version"], "execution_plan_sha256": g["execution_plan_sha256"]},
                                                                    "allowed_actions": list(g["allowed_actions"]), "expires_at": g["expires_at"]} for g in permits]) if permits else None
    rl = write("release_registry.json", "m6-release-registry@1", [{"sha256": P.digest(a), "tuple": {"corpus_version": a["corpus_version"], "index_version": a["index_version"], "release_payload_sha256": a["release_payload_sha256"]},
                                                                    "expires_at": a["expires_at"]} for a in authorities]) if authorities else None
    return P.RootAnchor({"trusted_repository_root": str(repo.resolve()), "execution_registry": ex, "release_registry": rl}, repo.resolve(), rt / "anchor.json")


# ------------------------------------------------------------------ faithful fake adapters (lowest-level IO only)
def _sub(sql, args):                                    # mysql.connector string quoting semantics
    def q(v):
        if isinstance(v, int): return str(v)
        return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"
    out, parts = [], sql.split("%s")
    for i, part in enumerate(parts):
        out.append(part)
        if i < len(args): out.append(q(args[i]))
    return "".join(out)


class FakeDb:
    """内存 Doris 两表（dictionary 行）；writer executemany(%s)；reader execute(%s) → dict rows；记录最终 SQL。"""
    def __init__(self): self.text = {}; self.map = {}; self.calls = []; self.final = []; self.fail_on = None; self.corrupt = None
    def _check(self, sql, n):
        assert "?" not in sql and "'%s'" not in sql and sql.count("%s") == n, (sql.count("%s"), n)
    def writer(self, sql, rows):
        self._check(sql, len(rows[0])); self.calls.append(("writer", sql)); self.final.extend(_sub(sql, list(r)) for r in rows)
        if self.fail_on == "writer": raise RuntimeError("writer down")
        tbl, key = (self.text, 1) if "m6_review_text_v2" in sql else (self.map, 2)
        for r in rows: tbl[r[key]] = r
        return len(rows)
    def reader(self, sql, args):
        self._check(sql, len(args)); self.calls.append(("reader", sql)); self.final.append(_sub(sql, list(args)))
        assert sql.upper().startswith("SELECT")
        tbl = self.text if "m6_review_text_v2" in sql else self.map
        if "COUNT(*)" in sql:
            keys = set(args[2:]); return [{"n": len([k for k in tbl if k in keys]), "nd": len({k for k in tbl if k in keys})}]
        cols = [c.strip() for c in sql[sql.index("SELECT") + 6:sql.index(" FROM")].split(",")]
        keys = set(args[1:]) if "corpus_version = %s AND review_key IN" in sql else set(args[2:])
        rows = []
        for k in sorted(keys):
            r = tbl.get(k)
            if r is None: continue
            d = {"corpus_version": r[0], "review_key": r[1], "sanitized_text": r[2], "sanitized_version": r[3], "text_sha256": r[4], "source_data_version": r[5], "dw_parent_data_version": r[6], "batch_index": r[7]} if tbl is self.text else \
                {"index_version": r[0], "corpus_version": r[1], "review_key": r[2], "order_id": r[3], "doc_id": r[4], "chunk_id": r[5], "dataset_id": r[6], "status": r[7]}
            if self.corrupt and k == sorted(keys)[0]: d = {**d, self.corrupt: "bad"}
            rows.append({c: d[c] for c in cols})
        return rows


class FakeRfPort(OP.RfPort):
    """内存 RF 数据面，返回**真实 SDK 类**对象（Document/Chunk/DataSet）；list-only 分页；polls_to_done 控制解析完成时机；可注入故障。"""
    def __init__(self):
        super().__init__(rf=object()); self.datasets = {}; self.docs = {}; self.chunks = {}; self.calls = []; self.polls_to_done = 1; self.fail_parse = False
        self.corrupt_content = None; self.extra_chunks = 0; self._n = 0; self.page_size_seen = []
    def list_datasets(self, *, page, page_size):
        self.calls.append(("list_datasets", page)); items = sorted(self.datasets.values(), key=lambda d: d.id); return items[(page - 1) * page_size: page * page_size]
    def create_dataset(self, *, name, embedding_model, chunk_method, permission, parser_config):
        self.calls.append(("create_dataset", name)); self._n += 1
        assert isinstance(parser_config, dict)
        DataSet.ParserConfig(self, parser_config).to_json()                 # SDK 0.26 shape: create_dataset calls parser_config.to_json()
        ds = DataSet(None, {"id": f"ds{self._n:032x}", "name": name, "embedding_model": embedding_model, "chunk_method": chunk_method, "permission": permission})
        self.datasets[ds.id] = ds; return ds
    def dataset(self, dataset_id):
        return self.datasets[str(dataset_id)]
    def upload(self, ds, items):
        self.calls.append(("upload", len(items))); out = []
        for it in items:
            self._n += 1; did = f"doc{self._n:032x}"
            d = Document(None, {"id": did, "name": it["display_name"], "dataset_id": ds.id, "run": "0", "progress": 0.0, "chunk_count": 0, "size": len(it["blob"])})
            self.docs[did] = d; self.chunks[did] = {"content": it["blob"].decode("utf-8"), "parsed": False, "items": None}; out.append(d)
        return out
    def list_documents(self, ds, *, page, page_size):
        self.page_size_seen.append(page_size); self.calls.append(("list_documents", page))
        items = sorted((d for d in self.docs.values() if d.dataset_id == ds.id), key=lambda d: d.id)
        for d in items:                                                     # simulate server-side completion after polls_to_done polls
            st = self.chunks[d.id]
            if st["parsed"] and st["items"] is None:
                st["polls"] = st.get("polls", 0) + 1
                if st["polls"] >= self.polls_to_done:
                    if self.fail_parse: d.run = "FAIL"
                    else:
                        content = st["content"] if self.corrupt_content is None else st["content"] + self.corrupt_content
                        st["items"] = [Chunk(None, {"id": f"chk_{d.id}", "content": content, "document_id": d.id})] + [Chunk(None, {"id": f"chkx{i}_{d.id}", "content": "x"}) for i in range(self.extra_chunks)]
                        d.run = "DONE"; d.progress = 1.0; d.chunk_count = len(st["items"])
        return items[(page - 1) * page_size: page * page_size]
    def async_parse(self, ds, ids):
        self.calls.append(("async_parse", len(ids)))
        for i in ids: self.chunks[i]["parsed"] = True
    def list_chunks(self, doc, *, page, page_size):
        self.calls.append(("list_chunks", doc.id)); items = self.chunks[doc.id]["items"] or []
        return items[(page - 1) * page_size: page * page_size]


class FakeAdmin:
    def __init__(self): self.calls = []; self.privs = {"commerce_kb514_m6ro": [], "commerce_kb514_m6rw": []}
    def __call__(self, sql, args):
        assert sql.count("%s") == len(args) and "'%s'" not in sql and sql.count(";") == 1
        self.calls.append(sql)
        if sql.startswith("SHOW DATABASES") or sql.startswith("SHOW TABLES") or "FROM mysql.user" in sql: return []
        if sql.startswith("GRANT "):
            import re
            m = re.match(r"GRANT (\w+) ON `(\w+)`\.`(\w+)` TO '(\w+)'@", sql)
            self.privs[m.group(4)].append({"UserIdent": f"'{m.group(4)}'@'172.20.0.1'", "Grantor": "'root'@'%'", "Privilege": m.group(1), "CatalogName": "internal", "DbName": m.group(2),
                                           "TableName": m.group(3), "TableNameList": "", "ColumnTableName": "", "ColumnName": "", "IsGrantable": "false"}); return []
        import re
        m = re.match(r"SHOW ALL GRANTS FOR '(\w+)'@", sql)
        if m: return list(self.privs[m.group(1)])
        return []


def _adapters(*, db=None, rf=None, clock=None, fail_on=None):
    db = db or FakeDb(); rf = rf or FakeRfPort()
    A = OP.Adapters(label="fixture", admin_exec=FakeAdmin(), writer_exec=db.writer, reader_exec=db.reader, rf=rf, profile_store=P.MemoryProfileStore(), receipt_store=P.MemoryReceiptStore(),
                    publish_version=P.publish_version_dir, clock=clock or (lambda: NOW), sleep=lambda s: None)
    A.db, A.rf_port = db, rf
    return A


class _MockAcl:
    """mock ACL 限制器（零 icacls / 零子进程；调用如实计数）。"""
    def __init__(self): self.calls = []
    def __call__(self, p): self.calls.append(Path(p).name); return {"mode": "mock_acl"}


def _full_chain(A, anchor, st, batches, records, permit):
    """load(full) + index(full) through the SAME operator path with the given anchored permit."""
    op = OP.Operator(adapters=A, anchor=anchor)
    r_load = op.load(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=records)
    r_idx = op.index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=records)
    return op, permit, r_load, r_idx


# ======================================================================================
class CanonicalAndSdkShapeTests(unittest.TestCase):
    def test_canonical_names_shared_across_all_modules(self):
        C = OP.CANONICAL
        self.assertEqual(META.GRANT_RECORD_TYPE, C["permit_record_type"]); self.assertEqual(AUTH.GRANT_RECORD_TYPE, C["permit_record_type"]); self.assertEqual(P.PERMIT_RECORD_TYPE, C["permit_record_type"])
        self.assertEqual(AUTH.AUTHORITY_RECORD_TYPE, C["authority_record_type"]); self.assertEqual(P.AUTHORITY_RECORD_TYPE, C["authority_record_type"])
        self.assertEqual(REL.issue_authority(kind="index", corpus_version="1" * 64, index_version="2" * 64, dataset_name="d", target=TARGET, expires_at=EXP)["record_type"], C["authority_record_type"])
        self.assertEqual(P.ANCHOR_SCHEMA, C["anchor_schema"]); self.assertEqual(P.REGISTRY_RECORD_TYPE_EXEC, C["execution_registry_type"]); self.assertEqual(P.REGISTRY_RECORD_TYPE_REL, C["release_registry_type"])
        self.assertEqual(tuple(OP.ACTIONS), C["actions"]); self.assertEqual(E.RELEASE_PAYLOAD_RULE, C["release_payload_rule"]); self.assertEqual(P.ACTION_INITIALIZE, "initialize")
        self.assertEqual(REL._m6_sha_obj({"b": 1, "a": 2}), AUTH.record_sha256({"b": 1, "a": 2})); self.assertEqual(P.digest({"b": 1, "a": 2}), AUTH.record_sha256({"b": 1, "a": 2}))   # one canonical hash rule
        self.assertEqual(AUTH.record_sha256({"a": 1, "record_sha256": "x", "sha256": "y"}), P.digest({"a": 1, "record_sha256": "x", "sha256": "y"}))   # both self-hash keys excluded
        M = CLI.modules()                                                                                                                    # the production CLI loads the same canonical names
        self.assertEqual(M["prov"].PERMIT_RECORD_TYPE, C["permit_record_type"]); self.assertEqual(M["meta"].GRANT_RECORD_TYPE, C["permit_record_type"]); self.assertEqual(M["auth"].CANONICAL, C)
        self.assertEqual(M["op"].CANONICAL, C); self.assertEqual(M["exec"].RELEASE_PAYLOAD_RULE, C["release_payload_rule"])

    def test_installed_sdk_shapes_match_operator_assumptions(self):
        d = Document(None, {"id": "d1", "name": "m6r_x.txt", "run": "0", "progress": 0.0, "chunk_count": 0, "dataset_id": "ds"})
        self.assertEqual(OP.RfPort.doc_name(d), "m6r_x.txt"); self.assertFalse(hasattr(d, "display_name"))                   # returned object exposes .name, NOT display_name
        self.assertEqual(E.run_state(Document(None, {"run": "DONE"})), ("done", "DONE")); self.assertEqual(E.run_state(Document(None, {"run": "1", "progress": 1.0}))[0], "done")
        self.assertEqual(E.run_state(Document(None, {"run": "FAIL"}))[0], "failed"); self.assertEqual(E.run_state(Document(None, {"run": "0"}))[0], "pending")
        self.assertEqual(OP.RfPort.chunk_content(Chunk(None, {"id": "c", "content": "x"})), "x")
        pc = DataSet.ParserConfig(None, {"chunk_token_num": 512, "raptor": {"use_raptor": False}}).to_json()
        self.assertEqual(pc["chunk_token_num"], 512); self.assertEqual(pc["raptor"].to_json() if hasattr(pc["raptor"], "to_json") else pc["raptor"], {"use_raptor": False})
        for cls, m in ((DataSet, "upload_documents"), (DataSet, "list_documents"), (DataSet, "async_parse_documents"), (Document, "list_chunks")):
            self.assertTrue(callable(getattr(cls, m)), m)
        import inspect
        self.assertIn("display_name", inspect.getsource(DataSet.upload_documents))                                              # upload takes display_name …
        self.assertIn("res[\"data\"]", inspect.getsource(DataSet.upload_documents))                                              # … and returns Document objects built from the response
        self.assertEqual(inspect.signature(DataSet.list_documents).parameters["page_size"].default, 30)                        # list-only (returns list; no total)


class ProvisionViaOperatorTests(unittest.TestCase):
    def test_provision_positive_fake_admin_and_real_anchor_refusal(self):
        with _tmp() as d:
            st = _plan_state(Path(d), _plan(_records(4), _batches(_records(4)))); permit = _permit(st, ("initialize",))
            anchor = _synthetic_anchor(Path(d), permits=[permit]); A = _adapters()
            op = OP.Operator(adapters=A, anchor=anchor); res = op.provision(plan_state=st, permit=permit)
            self.assertEqual(res["status"], "provisioned_pending_root_adoption"); self.assertEqual(res["profile_validation"], "metadata_factory_ok")
            self.assertEqual(len(A.receipt_store.list("owned_initialization")), 1); self.assertEqual(sorted(A.profile_store.bodies), ["reader", "writer"])
            self.assertNotIn("password", json.dumps(A.receipt_store.items))
            with self.assertRaises(OP.OperatorRefused) as cm: op.provision(plan_state=st, permit=None)
            self.assertEqual(cm.exception.code, "permit_required")
            with self.assertRaises(OP.OperatorRefused) as cm: op.provision(plan_state=st, permit=_permit(st, ("load_text",)))          # action 'initialize' not allowed by this permit
            self.assertEqual(cm.exception.code, "permit_action_forbidden")
            with self.assertRaises(OP.OperatorRefused) as cm: op.provision(plan_state=st, permit=_permit(st, ("initialize", "load_text")))   # different record → not in the anchored registry
            self.assertEqual(cm.exception.code, "record_not_approved")
            A_real = _adapters()                                                                                                     # fresh fake admin: the REAL anchor must refuse before any statement
            real = OP.Operator(adapters=A_real, anchor=P.load_root_anchor())                                           # REAL anchor: registries null
            with self.assertRaises(OP.OperatorRefused) as cm: real.provision(plan_state=st, permit=permit)
            self.assertEqual(cm.exception.code, "registry_not_anchored"); self.assertEqual(A_real.admin_exec.calls, []); self.assertEqual(A_real.profile_store.calls, [])

    def test_b3_provisioned_file_profile_feeds_reader_and_writer_factories_with_injected_connector(self):
        """review8 B-3 正向 fixture：provisioning 写出的 profile（含 parent 三元组 + plan sha）经**实际** make_reader_factory / make_writer_factory 装载，
        注入 connector 收到固定 user/host/port；缺 parent 三元组的 r3 形状 → TARGET_INVALID。ACL 为 mock（零 icacls）。"""
        with _tmp() as d:
            st = _plan_state(Path(d), _plan(_records(4), _batches(_records(4)))); permit = _permit(st, ("initialize",))
            anchor = _synthetic_anchor(Path(d), permits=[permit]); acl = _MockAcl()
            A = _adapters(); A.profile_store = P.FileProfileStore(Path(d) / "profiles", acl_restrict=acl)
            OP.Operator(adapters=A, anchor=anchor).provision(plan_state=st, permit=permit)
            seen = {}
            def fake_connect(**kw): seen.clear(); seen.update(kw); return object()
            META.make_reader_factory(A.profile_store.path_for("reader"), repo=None, expected_plan_sha256=st["plan_file_sha256"], parent=PARENT, connect=fake_connect)()
            self.assertEqual((seen["user"], seen["host"], seen["port"], seen["account_host"] if "account_host" in seen else P.ACCOUNT_HOST), (P.READER_USER, "127.0.0.1", 9030, P.ACCOUNT_HOST))
            self.assertGreaterEqual(len(seen["password"]), 32)
            META.make_writer_factory(A.profile_store.path_for("writer"), repo=None, expected_plan_sha256=st["plan_file_sha256"], parent=PARENT, connect=fake_connect)()
            self.assertEqual(seen["user"], P.WRITER_USER)
            self.assertEqual(acl.calls, [P.PROFILE_FILES["reader"], P.PROFILE_FILES["writer"]])                  # mock ACL: zero icacls, counted truthfully
            bad = json.loads(A.profile_store.path_for("reader").read_text(encoding="utf-8")); bad["target"] = {"db": META.NEW_DB, "tables": list(META.TABLES)}   # the r3 defect shape
            (Path(d) / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(META.MetadataRefused) as cm:
                META.make_reader_factory(Path(d) / "bad.json", repo=None, expected_plan_sha256=st["plan_file_sha256"], parent=PARENT, connect=fake_connect)()
            self.assertEqual(cm.exception.code, "TARGET_INVALID")


class LoadViaOperatorTests(unittest.TestCase):
    def test_probe_then_full_resume_through_same_operator(self):
        recs = _records(8); batches = _batches(recs, per=4)
        with _tmp() as d:
            st = _plan_state(Path(d), _plan(recs, batches)); permit = _permit(st, ("probe", "load_text")); anchor = _synthetic_anchor(Path(d), permits=[permit])
            A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor)
            r = op.load(plan_state=st, permit=permit, stage="probe", batches=batches, records_by_key=recs)
            self.assertEqual((r["status"], r["stage"]), ("all_loaded_unpublished", "probe")); self.assertEqual(r["receipts"][0]["rows_inserted"], 3)
            self.assertEqual(sorted(A.db.text), sorted(st["plan"]["probe"]["keys"]))
            with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=_permit(st, ("load_text",)), stage="probe", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "permit_action_forbidden")                                                         # probe needs its own allowed action (and its own anchored record)
            r2 = op.load(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(r2["status"], "all_loaded_unpublished"); self.assertEqual([x["preexisting_verified"] for x in r2["receipts"]], [3, 0])
            self.assertEqual(len(A.db.text), 8); self.assertEqual(sum(c[0] == "writer" for c in A.db.calls), 3)                       # probe insert + batch0 remainder + batch1
            self.assertTrue(all("%s" not in f for f in A.db.final))                                                                                 # fully substituted SQL, no leftover placeholders
            self.assertTrue(all(f.startswith("INSERT INTO `commerce_kb514_reviews_m6v1`.`m6_review_text_v2`") for f in A.db.final if f.startswith("INSERT")))
            self.assertEqual(len(A.receipt_store.list("load_batch")), 3)
            # readback corruption → failed_readback, nothing published (fresh store; receipts retained with the true attempt state)
            recs2 = _records(4); b2 = _batches(recs2, per=4); st2 = _plan_state(Path(d), _plan(recs2, b2)); p2 = _permit(st2, ("load_text",)); an2 = _synthetic_anchor(Path(d) / "a2", permits=[p2])
            A2 = _adapters(); A2.db.corrupt = "text_sha256"
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A2, anchor=an2).load(plan_state=st2, permit=p2, stage="full", batches=b2, records_by_key=recs2)
            self.assertEqual(cm.exception.code, "failed_readback"); self.assertIn("content", " ".join(cm.exception.context["receipts"][0]["problems"]))
            self.assertEqual(len(A2.receipt_store.list("load_batch")), 1); self.assertEqual(A2.receipt_store.list("load_batch")[0]["status"], "failed_readback")
            # tampered pre-existing row → resume_mismatch, nothing mutated
            A2b = _adapters()
            A2b.db.text[_k(1)] = ("1" * 64, _k(1), "tampered", "v", "f" * 64, "3" * 64, PARENT["data_version"], 0)
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A2b, anchor=an2).load(plan_state=st2, permit=p2, stage="full", batches=b2, records_by_key=recs2)
            self.assertEqual(cm.exception.code, "resume_mismatch"); self.assertEqual([c for c in A2b.db.calls if c[0] == "writer"], [])
            # expiry: clock crosses the permit expiry before batch 1's mutation → stopped_expired (batch 0 loaded, nothing else mutated)
            recs3 = _records(8); b3 = _batches(recs3, per=4); exp = (NOW + timedelta(seconds=1)).isoformat()
            st3 = _plan_state(Path(d), _plan(recs3, b3)); p3 = _permit(st3, ("load_text",), exp=exp); an3 = _synthetic_anchor(Path(d) / "a3", permits=[p3])
            clock = [NOW]; n = {"c": 0}
            def tick():
                n["c"] += 1
                if n["c"] >= 3: clock[0] = NOW + timedelta(seconds=2)                                      # gate calls: #1 permit, #2 before batch 0, #3 before batch 1
                return clock[0]
            A3 = _adapters(clock=tick)
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A3, anchor=an3).load(plan_state=st3, permit=p3, stage="full", batches=b3, records_by_key=recs3)
            self.assertEqual(cm.exception.code, "stopped_expired"); self.assertEqual(cm.exception.context["failed"]["batch_index"], 1); self.assertEqual(len(A3.db.text), 4)
            self.assertEqual([r["status"] for r in A3.receipt_store.list("load_batch")], ["loaded_unpublished"])                    # true attempt state retained
            # plan binding: permit binding another plan sha / CV / IV → permit_plan_mismatch (expected values come from the plan, never the permit)
            for over, code in (({"execution_plan_sha256": "f" * 64}, "permit_plan_mismatch"), ({"corpus_version": "9" * 64}, "permit_plan_mismatch"),
                               ({"target": {"db": "other", "tables": []}}, "permit_plan_mismatch"), ({"dataset_name": "other"}, "permit_plan_mismatch")):
                with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=_permit(st, ("load_text",), **over), stage="full", batches=batches, records_by_key=recs)
                self.assertEqual(cm.exception.code, code)
            with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=_permit(st, ("probe",)), stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "permit_action_forbidden")
            with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key={k: v for k, v in recs.items() if k != _k(8)})
            self.assertEqual(cm.exception.code, "batch_records_missing")
            # foreign receipts (another plan) are never adopted (index/release read receipts; a receipt of another plan → foreign_receipt before any RF call)
            A.receipt_store.append("dataset_created", {"plan_sha256": "0" * 64, "corpus_version": "x", "index_version": "y"})
            p_all = _permit(st); an_all = _synthetic_anchor(Path(d) / "all", permits=[p_all])
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A, anchor=an_all).index(plan_state=st, permit=p_all, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "foreign_receipt"); self.assertEqual(A.rf_port.calls, [])
            # (review8 B-5) adapter exception in a later batch → controlled refusal; receipts of both batches retained with the true attempt state
            recs4 = _records(8); b4 = _batches(recs4, per=4); st4 = _plan_state(Path(d), _plan(recs4, b4)); p4 = _permit(st4, ("load_text",)); an5 = _synthetic_anchor(Path(d) / "a5", permits=[p4])
            A5 = _adapters(); inner = A5.db.writer; n = {"c": 0}
            def boom(sql, rows):
                n["c"] += 1
                if n["c"] == 2: raise RuntimeError("writer down")
                return inner(sql, rows)
            A5.writer_exec = boom
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A5, anchor=an5).load(plan_state=st4, permit=p4, stage="full", batches=b4, records_by_key=recs4)
            self.assertEqual(cm.exception.code, "failed_batch"); self.assertEqual(cm.exception.context["loaded_batches"], [0])
            self.assertEqual([x["status"] for x in A5.receipt_store.list("load_batch")], ["loaded_unpublished", "failed_batch"]); self.assertEqual(len(A5.db.text), 4)


class IndexViaOperatorTests(unittest.TestCase):
    def test_full_index_chain_resume_and_refusals(self):
        recs = _records(8); batches = _batches(recs, per=4)
        with _tmp() as d:
            st = _plan_state(Path(d), _plan(recs, batches)); permit = _permit(st); anchor = _synthetic_anchor(Path(d), permits=[permit])
            A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor)
            r = op.index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(r["status"], "indexed_unpublished"); self.assertEqual((r["n_docs_enumerated"], r["n_uploaded"], r["n_chunked"]), (8, 8, 8))
            self.assertEqual([s["n_docs"] for s in r["subsets"]], [4, 4]); self.assertEqual(r["index_map"]["count"], 8); self.assertEqual(len(A.db.map), 8)
            self.assertEqual([c for c in A.rf_port.calls if c[0] == "create_dataset"], [("create_dataset", META.DATASET_NAME_V2)])
            self.assertEqual([c for c in A.rf_port.calls if c[0] == "upload"], [("upload", 8)])                                       # one RPC for 8 docs (<=40 per call)
            self.assertEqual(A.rf_port.page_size_seen[0], E.DOC_PAGE_SIZE)                                                            # explicit page size
            self.assertEqual({a["action"] for a in r["gate_log"]}, {"create_dataset", "upload", "parse", "load_index_map", "poll"})
            self.assertTrue(all(x["content_sha256"] == e["content_sha256"] for x in A.receipt_store.list("doc_chunked") for e in batches[0]["entries"] + batches[1]["entries"] if e["review_key"] == x["review_key"]))
            self.assertEqual(A.profile_store.calls, [])                                                                              # index never writes profiles
            # idempotent resume: second run creates/uploads/parses nothing; index map resumed_verified; receipts unchanged in count for uploads
            n_before = {k: len(A.receipt_store.list(k)) for k in ("doc_uploaded", "doc_parse_requested", "doc_chunked", "dataset_created")}; n_calls = len(A.rf_port.calls)
            r2 = op.index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(r2["index_map"]["status"], "resumed_verified"); self.assertEqual({k: len(A.receipt_store.list(k)) for k in n_before}, n_before)
            later = [c for c in A.rf_port.calls[n_calls:] if c[0] in ("upload", "create_dataset", "async_parse")]
            self.assertEqual(later, [])                                                                                              # reads + map readback only
    def test_index_negative_paths(self):
        recs = _records(8); batches = _batches(recs, per=4)
        cases = []
        with _tmp() as d:
            st = _plan_state(Path(d), _plan(recs, batches)); permit = _permit(st); anchor = _synthetic_anchor(Path(d), permits=[permit])
            # (1) foreign existing dataset (no owned receipt) → never adopted
            rf = FakeRfPort(); rf.datasets["dsforeign"] = DataSet(None, {"id": "dsforeign", "name": META.DATASET_NAME_V2, "embedding_model": META.EMBEDDING_MODEL})
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=_adapters(rf=rf), anchor=anchor).index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "foreign_existing_dataset"); cases.append(cm.exception.code)
            # (2) parse FAIL → parse_failed (receipt kept), nothing in the index map
            rf = FakeRfPort(); rf.fail_parse = True; A = _adapters(rf=rf)
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A, anchor=anchor).index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "parse_failed"); self.assertEqual(A.db.map, {}); self.assertEqual(len(A.receipt_store.list("doc_parse_failed")), 8); cases.append(cm.exception.code)
            # (3) server alters chunk content → chunk_content_sha_mismatch (one-chunk/body-SHA proof strict)
            rf = FakeRfPort(); rf.corrupt_content = " "; A = _adapters(rf=rf)
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A, anchor=anchor).index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "chunk_content_sha_mismatch"); cases.append(cm.exception.code)
            # (4) two chunks for a doc → chunk_count_mismatch
            rf = FakeRfPort(); rf.extra_chunks = 1
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=_adapters(rf=rf), anchor=anchor).index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "chunk_count_mismatch"); cases.append(cm.exception.code)
            # (5) same display_name under a different actual ID → duplicate_name_collision (not dedup)
            rf = FakeRfPort(); rf.docs["docforeign"] = Document(None, {"id": "docforeign", "name": OP.doc_display_name(_k(1)), "dataset_id": "ds00000000000000000000000000000001", "run": "0"})
            rf.chunks["docforeign"] = {"content": "foreign", "parsed": False, "items": None}
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=_adapters(rf=rf), anchor=anchor).index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertIn(cm.exception.code, ("foreign_existing_document", "duplicate_name_collision")); cases.append(cm.exception.code)
            # (6) permit lacking an index action → permit_action_forbidden (before any RF call)
            rf = FakeRfPort(); A = _adapters(rf=rf); p_no = _permit(st, ("create_dataset", "upload"))
            an_no = _synthetic_anchor(Path(d) / "no", permits=[p_no])
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A, anchor=an_no).index(plan_state=st, permit=p_no, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "permit_action_forbidden"); self.assertEqual(rf.calls, []); cases.append(cm.exception.code)
            # (7) expiry crossing before the first upload RPC → expired; no upload happened (create_dataset is the only mutation before)
            exp = (NOW + timedelta(seconds=1)).isoformat(); p_exp = _permit(st, exp=exp); an_exp = _synthetic_anchor(Path(d) / "exp", permits=[p_exp])
            clock = [NOW]; n = {"c": 0}
            def tick():
                n["c"] += 1
                if n["c"] >= 3: clock[0] = NOW + timedelta(seconds=2)                                           # #1 permit, #2 create_dataset gate, #3 upload gate
                return clock[0]
            rf = FakeRfPort(); A = _adapters(rf=rf, clock=tick)
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=A, anchor=an_exp).index(plan_state=st, permit=p_exp, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "expired"); self.assertFalse(any(c[0] == "upload" for c in rf.calls)); self.assertEqual(len(A.receipt_store.list("dataset_created")), 1); cases.append(cm.exception.code)
            # (8) content tampering between batch entry and record → doc_content_mismatch before upload
            bad = {**recs, _k(1): {**recs[_k(1)], "sanitized_text": "tampered"}}
            with self.assertRaises(OP.OperatorRefused) as cm: OP.Operator(adapters=_adapters(), anchor=anchor).index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=bad)
            self.assertEqual(cm.exception.code, "doc_content_mismatch"); cases.append(cm.exception.code)
            self.assertEqual(len(cases), 8)


class ReleaseAndSpotCheckTests(unittest.TestCase):
    def test_release_positive_idempotent_and_replays(self):
        recs = _records(8); batches = _batches(recs, per=4)
        with _tmp() as d:
            st = _plan_state(Path(d), _plan(recs, batches)); permit = _permit(st); anchor = _synthetic_anchor(Path(d), permits=[permit])
            A = _adapters(); op, permit, _, _ = _full_chain(A, anchor, st, batches, recs, permit); op.bind_entries(batches)
            # receipts → actual payload digest (what root must approve)
            payload_from_receipts = E.release_payload(corpus_version=st["corpus_version"], index_version=st["index_version"], dw_parent=PARENT, dataset_id=A.receipt_store.list("dataset_created")[0]["dataset_id"],
                                                      doc_map={r["review_key"]: r["doc_id"] for r in A.receipt_store.list("doc_chunked")}, chunk_map={r["review_key"]: r["chunk_id"] for r in A.receipt_store.list("doc_chunked")},
                                                      metadata_binding={"db": META.NEW_DB, "map_table": META.TABLE_MAP, "rows": 8, "index_version": st["index_version"]},
                                                      source_binding={"corpus_manifest_sha256": "c" * 64, "accepted_keys_sha256": "a" * 64, "sanitized_reviews_sha256": "s" * 64, "raw_source_data_version": "3" * 64,
                                      "index_identity_sha256": E.digest(st["plan"]["index_identity"]), "execution_plan_sha256": st["plan_file_sha256"]})
            pd = E.release_payload_digest(payload_from_receipts)
            with self.assertRaises(OP.OperatorRefused) as cm: op.release(plan_state=st, authority={"record_type": "m6-release-authority", "release_payload_sha256": pd}, release_root=Path(d) / "rel")
            self.assertEqual(cm.exception.code, "registry_not_anchored")                                                            # release registry not anchored → nothing approved
            def auth(pd_=pd, exp=EXP):
                return {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "index", "corpus_version": st["corpus_version"], "index_version": st["index_version"],
                        "dataset_name": st["dataset_name"], "target": TARGET, "expires_at": exp, "execution_plan_sha256": st["plan_file_sha256"], "release_payload_sha256": pd_}
            anchor2 = _synthetic_anchor(Path(d) / "r2", permits=[permit], authorities=[auth()]); op2 = OP.Operator(adapters=A, anchor=anchor2); op2.bind_entries(batches)
            with self.assertRaises(OP.OperatorRefused) as cm: op2.release(plan_state=st, authority=auth(pd_="f" * 64), release_root=Path(d) / "rel")                # different payload than actual
            self.assertEqual(cm.exception.code, "release_payload_mismatch")
            rel_root = Path(d) / "candidate_release"; r = op2.release(plan_state=st, authority=auth(), release_root=rel_root)
            self.assertEqual(r["status"], "published"); self.assertEqual(r["release_payload_sha256"], pd); self.assertFalse(r["activation"])
            self.assertEqual(len(r["release_version"]), 64); self.assertTrue((rel_root / "versions" / f"index__{r['release_version']}" / "binding.json").is_file())
            self.assertFalse((rel_root / "current_index.json").exists())                                                              # NO activation (B5 decides)
            v = REL.read_version_with_authority(rel_root, auth(), kind="index", version=r["release_version"], trust=AUTH.RegistryTrustView(anchor2), now=NOW)
            self.assertEqual(REL.payload_digest_of(v["manifest"], v["binding"]), pd)
            with self.assertRaises(REL.ReleaseRefused) as cm: REL.read_version_with_authority(rel_root, auth(), kind="index", version=r["release_version"], trust=AUTH.RegistryTrustView(anchor), now=NOW)
            self.assertEqual(cm.exception.code, "registry_not_anchored")
            r2 = op2.release(plan_state=st, authority=auth(), release_root=rel_root)                                                # same payload + same authority → idempotent
            self.assertEqual(r2["status"], "idempotent_same_bytes"); self.assertEqual(r2["release_version"], r["release_version"])
            exp_auth = auth(exp=(NOW + timedelta(seconds=1)).isoformat())
            anchor3 = _synthetic_anchor(Path(d) / "r3", permits=[permit], authorities=[exp_auth])
            import dataclasses as _dc
            op3 = OP.Operator(adapters=_dc.replace(A, clock=lambda: NOW + timedelta(seconds=2)), anchor=anchor3)        # SAME receipts; real clock past the authority expiry
            with self.assertRaises(OP.OperatorRefused) as cm: op3.release(plan_state=st, authority=exp_auth, release_root=Path(d) / "rel3")
            self.assertEqual(cm.exception.code, "entries_unbound")                                                                  # entries must be bound from the frozen batch files first
            op3.bind_entries(batches)
            with self.assertRaises(OP.OperatorRefused) as cm: op3.release(plan_state=st, authority=exp_auth, release_root=Path(d) / "rel3")
            self.assertEqual(cm.exception.code, "expired"); self.assertFalse((Path(d) / "rel3").exists())
            # root replay: registry tuple lacking release_payload_sha256 → record_tuple_unbound (release registry must lock the actual payload)
            repo = Path(d) / "r4/docs/implementation/runtime"; repo.mkdir(parents=True)
            body = {"record_type": "m6-release-registry@1", "records": [{"sha256": P.digest(auth()), "tuple": {"corpus_version": st["corpus_version"], "index_version": st["index_version"]}, "expires_at": EXP}]}
            (repo / "release_registry.json").write_text(json.dumps(body), encoding="utf-8")
            an4 = P.RootAnchor({"trusted_repository_root": str((Path(d) / "r4").resolve()), "execution_registry": None,
                                "release_registry": {"path": "docs/implementation/runtime/release_registry.json", "sha256": hashlib.sha256((repo / "release_registry.json").read_bytes()).hexdigest()}}, (Path(d) / "r4").resolve(), repo / "a.json")
            op4 = OP.Operator(adapters=A, anchor=an4); op4.bind_entries(batches)
            with self.assertRaises(OP.OperatorRefused) as cm: op4.release(plan_state=st, authority=auth(), release_root=Path(d) / "rel4")
            self.assertEqual(cm.exception.code, "record_tuple_unbound")
            # spot check (read-only): deterministic sample; tampered chunk receipt detected
            s = op2.spot_check(plan_state=st, batches=batches, records_by_key=recs)
            self.assertEqual(s["status"], "spot_check_ok"); self.assertEqual((s["n_sampled"], s["n_checked"]), (8, 8))          # max(40, 2%) of 8 keys → all 8
            A.receipt_store.list("doc_chunked")[0]["content_sha256"] = "0" * 64
            self.assertEqual(op2.spot_check(plan_state=st, batches=batches, records_by_key=recs)["status"], "spot_check_failed")
            self.assertEqual(len(E.spot_check_keys([f"k{i}" for i in range(42687)], seed="m6-spot-check-v1")), 854)                      # 2% of 42687 → 854
            self.assertEqual(len(E.spot_check_keys([f"k{i}" for i in range(1000)], seed="m6-spot-check-v1")), 40)


class ProductionCliTests(unittest.TestCase):
    """生产 CLI（真实 anchor，registries=null）：任何变更命令在适配器构造之前拒绝；plan/spotcheck 零连接；--repo 重定向拒绝；无 sys.path 污染。"""

    def _synthetic_corpus(self, d: Path, recs, batches):
        cd = d / "corpus"; (cd / "batches").mkdir(parents=True)
        (cd / "accepted_keys.txt").write_bytes(("\n".join(sorted(recs)) + "\n").encode("utf-8"))
        with (cd / "sanitized_reviews.jsonl").open("w", encoding="utf-8") as f:
            for k in sorted(recs): f.write(json.dumps(recs[k], sort_keys=True) + "\n")
        for b in batches: (cd / "batches" / f"batch_{b['batch_index']:04d}.json").write_text(json.dumps(b, sort_keys=True), encoding="utf-8")
        man = {"record_type": "m6_review_corpus_manifest", "corpus_version": "1" * 64, "n_accepted": len(recs), "raw_source_data_version": "3" * 64, "dw_parent": PARENT, "batches": {"n_batches": len(batches)},
               "accepted_keys_sha256": E.file_sha256(cd / "accepted_keys.txt"), "sanitized_reviews_sha256": E.file_sha256(cd / "sanitized_reviews.jsonl")}
        man["manifest_sha256"] = E.digest(man); (cd / "corpus_manifest.json").write_text(json.dumps(man, sort_keys=True), encoding="utf-8")
        return cd

    def _run(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = CLI.main(argv)
        return code, json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_cli_production_refuses_before_adapters_and_delegates_only_under_anchor(self):
        recs = _records(8); batches = _batches(recs, per=4)
        with _tmp() as d:
            d = Path(d); cd = self._synthetic_corpus(d, recs, batches)
            plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8")
            out = d / "out"; before = list(sys.path)
            code, o = self._run(["plan", "--repo", str(REPO), "--plan", str(d / "execution_plan.json"), "--out-dir", str(out)])
            self.assertEqual((code, o["status"]), (0, "plan_ok")); self.assertEqual(o["connections_opened"], 0); self.assertTrue((out / "plan_receipt.json").is_file())
            code, o = self._run(["plan", "--repo", str(CAND), "--plan", str(d / "execution_plan.json"), "--out-dir", str(out)])
            self.assertEqual((code, o["code"]), (2, "repo_redirection_refused"))
            sha = E.file_sha256(d / "execution_plan.json"); (d / "permit.json").write_text(json.dumps(_permit({"plan_file_sha256": sha, "corpus_version": "1" * 64, "index_version": "2" * 64, "dataset_name": META.DATASET_NAME_V2, "plan": plan})), encoding="utf-8")
            common = ["--repo", str(REPO), "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--grant", str(d / "permit.json"), "--out-dir", str(out)]
            for cmd, extra in (("provision", []), ("load", ["--stage", "full"]), ("index", ["--stage", "probe"]), ("release", ["--release-dir", str(d / "rel"), "--authority", str(d / "permit.json")])):
                code, o = self._run([cmd] + common + extra)
                self.assertEqual(code, 2, cmd); self.assertEqual(o["code"], "registry_not_anchored", cmd); self.assertEqual(o["connections_opened"], 0)
                self.assertNotIn("real_adapter_calls", o)                                                                          # refused BEFORE production adapters were built
            code, o = self._run(["load", "--repo", str(REPO), "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--out-dir", str(out), "--stage", "full"])
            self.assertEqual((code, o["code"]), (2, "registry_not_anchored"))                                                      # registry gate precedes the grant check (null → nothing approved, with or without a grant)
            code, o = self._run(["spotcheck", "--repo", str(REPO), "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--out-dir", str(out)])
            self.assertEqual((code, o["status"]), (2, "spot_check_failed"))                                                        # no receipts → every sampled key fails; zero connections
            code, o = self._run(["spotcheck", "--repo", str(REPO), "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d), "--out-dir", str(out)])
            self.assertEqual((code, o["code"]), (2, "corpus_input_missing"))                                                       # --corpus-dir pointing elsewhere → input witness refuses
            self.assertEqual(sys.path, before); self.assertFalse(any("candidate_source" in q for q in sys.path))
            # legacy output path refusal
            code, o = self._run(["plan", "--repo", str(REPO), "--plan", str(d / "execution_plan.json"), "--out-dir", str(REPO / "docs/implementation/M6-B3/execution_implementation/never_written")])
            self.assertEqual((code, o["code"]), (2, "PATH_FORBIDDEN"))

    def test_production_adapters_are_lazy_and_witness_checked(self):
        with _tmp() as d:
            plan = {"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": {"services/commerce_metric_expansion/engine.py": "0" * 64}}
            with self.assertRaises(OP.OperatorRefused) as cm: OP.production_adapters(repo=REPO, plan=plan, plan_file_sha256="1" * 64, receipt_dir=Path(d))
            self.assertEqual(cm.exception.code, "live_source_drift")                                                                # nothing loaded / connected
            with self.assertRaises(OP.OperatorRefused) as cm: OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}}, plan_file_sha256="", receipt_dir=Path(d))
            self.assertEqual(cm.exception.code, "plan_sha_required")
            ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
            self.assertEqual(len(ok), 2)
            A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}, plan_file_sha256="1" * 64, receipt_dir=Path(d) / "rc")
            self.assertEqual((A.label, A.counts, A.rf.rf), ("production", {}, None))                                               # lazy: no client, no connection, zero calls
            self.assertNotIn("services.commerce_metric_expansion.engine", sys.modules); self.assertNotIn("m6_live_review_retrieval", sys.modules)
            self.assertEqual(A.profile_store.path_for("reader").name, P.PROFILE_FILES["reader"])
            # legacy bridge restores sys.path after loading a live module that inserts its own paths at import
            mod_dir = Path(d) / "lm"; mod_dir.mkdir(); (mod_dir / "fake_live.py").write_text("import sys\nsys.path.insert(0, '/tmp/should_be_restored')\nX = 1\n", encoding="utf-8")
            before = list(sys.path); m = OP._load_live_module_by_path(d, "lm/fake_live.py", "m6_fake_live_t")
            self.assertEqual((m.X, sys.path), (1, before))
            # FileReceiptStore: atomic append, sorted listing, sanitized JSON
            fr = OP.FileReceiptStore(Path(d) / "rc"); fr.append("load_batch", {"a": 1}); fr.append("load_batch", {"b": 2})
            self.assertEqual([x.get("a", x.get("b")) for x in fr.list("load_batch")], [1, 2]); files = sorted(p.name for p in (Path(d) / "rc/load_batch").iterdir())
            self.assertEqual([f[:6] for f in files], ["000000", "000001"]); self.assertTrue(all(f.endswith(".json") and not f.startswith(".") for f in files))
            with self.assertRaises(OP.OperatorRefused): fr.append("../escape", {"x": 1})


if __name__ == "__main__":
    unittest.main(verbosity=2)
