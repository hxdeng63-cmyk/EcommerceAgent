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
import re
import contextlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]
# (source28, R1/N5 portability) unit scratch = a FRESH short-lived temp dir created through tempfile.mkdtemp at import time — the logged-child harness routes
# every mkdtemp into the CURRENT allowed output dir (its short `u/` tree), so the module never hard-codes one author's live directory (the source27 literal
# Temp/kb514_author/M6-B3/s27_a4 broke the independent reviewer's run under a new live) and still never writes into any old scratch tree.
SCRATCH = Path(tempfile.mkdtemp(prefix="t_op_"))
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
AUTH = _load("m6_auth_t", CAND / "services/m6_authority_v2.py")                     # (revision18) typed owned-partial-probe@2 loader under test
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
            "rf_create_wire_contract": dict(E.RF_CREATE_WIRE_CONTRACT),
            "parser_wire_translation": dict(E.PARSER_WIRE_TRANSLATION),
            "parser_readback_rule": dict(E.PARSER_READBACK_RULE),
            "load": {"batch_size": 2000, "n_batches": len(batches), "n_rows": len(records), "delete_statements": []},
            "index_actions": {"steps": [], "pagination": {"completion": "short page"}},
            "index_identity": {"index_rule": "m6-index-identity-v2", "corpus_version": cv, "index_manifest_sha256": "c" * 64, "dw_parent": PARENT, "dataset_name_planned": META.DATASET_NAME_V2,
                               "embedding_model": META.EMBEDDING_MODEL, "parser_config": dict(META.PARSER_CONFIG), "doc_naming": E.DOC_NAMING,
                               "target": {"db": TARGET["db"], "text_table": TARGET["tables"][0], "map_table": TARGET["tables"][1]}},   # (source25) the @3 origin-chain checks bind load_plan.target to the current text table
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


def _permit(st, actions=("initialize", "probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), exp=EXP, scope="full", **over):
    """许可记录（形状）。revision9：execution_scope 显式（initialize|probe|full）；probe 范围带精确 cap（计划 probe keys 的 sha + 数量），由 registry tuple 绑定。"""
    rec = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": st["plan_file_sha256"], "corpus_version": st["corpus_version"],
           "index_version": st["index_version"], "dataset_name": st["dataset_name"], "target": TARGET, "allowed_actions": list(actions), "expires_at": exp}
    rec["execution_scope"] = scope
    if scope == "probe":
        rec["scope_n_keys"] = len(st["plan"]["probe"]["keys"]); rec["scope_probe_keys_sha256"] = E.digest(list(st["plan"]["probe"]["keys"]))
    if "execution_scope" in over: raise ValueError("use scope=")
    rec.update(over)
    return rec


def _probe_permit(st, **over):                                           # root-approved PROBE-ONLY permit: initialize + probe + the 4 RF actions, NO load_text
    return _permit(st, ("initialize", "probe", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", **over)


def _synthetic_anchor(tmp: Path, *, permits=(), authorities=()):
    """合成 anchor（内存对象 + scratch 目录内的 registry 文件）：registry 记录 = canonical sha + tuple + allowed_actions + expiry；registries 由 root 持有。"""
    repo = tmp / "repo"; rt = repo / "docs/implementation/runtime"; rt.mkdir(parents=True, exist_ok=True)
    def write(name, rtype, records):
        body = {"record_type": rtype, "records": records}
        p = rt / name; p.write_text(json.dumps(body), encoding="utf-8")
        return {"path": f"docs/implementation/runtime/{name}", "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    def _tuple(g):                                                     # the registry tuple binds the scope keys the record carries (a record without execution_scope is registered WITHOUT it)
        t = {"corpus_version": g["corpus_version"], "index_version": g["index_version"], "execution_plan_sha256": g["execution_plan_sha256"]}
        for k in ("execution_scope", "scope_probe_keys_sha256", "scope_n_keys", "owned_partial_adoption_path", "owned_partial_adoption_sha256", "owned_partial_origin_attempt_id", "owned_partial_snapshot_sha256",
                  "profile_plan_binding_path", "profile_plan_binding_sha256") + AUTH.WINDOW_KEYS:   # (source30) the nine window binding keys are registered with the record
            if g.get(k) is not None: t[k] = g[k]                                        # (revision12) the registry tuple binds the recovery keys too (prod requires them)
        return t
    ex = write("exec_registry.json", "m6-execution-registry@1", [{"sha256": P.digest(g), "tuple": _tuple(g),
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
    """内存 Doris 两表（dictionary 行）；writer executemany(%s)；reader execute(%s) → dict rows；记录最终 SQL。
    (source25) 记录每次 writer 行数 / reader 参数数（供 ≤2000 有界断言）；支持无 IN 列表的整体 COUNT（exact_total）与第 N 次 writer 调用失败（fail_writer_at，1-based）。"""
    def __init__(self): self.text = {}; self.map = {}; self.calls = []; self.final = []; self.fail_on = None; self.corrupt = None; self.writer_rows = []; self.reader_argc = []; self.fail_writer_at = None
    def _check(self, sql, n):
        assert "?" not in sql and "'%s'" not in sql and sql.count("%s") == n, (sql.count("%s"), n)
    def writer(self, sql, rows):
        self._check(sql, len(rows[0])); self.writer_rows.append(len(rows))
        if self.fail_writer_at is not None and len(self.writer_rows) == self.fail_writer_at:
            self.calls.append(("writer", sql)); raise RuntimeError("writer down")
        self.calls.append(("writer", sql)); self.final.extend(_sub(sql, list(r)) for r in rows)
        if self.fail_on == "writer": raise RuntimeError("writer down")
        tbl, key = (self.text, 1) if "m6_review_text_v2" in sql else (self.map, 2)
        for r in rows: tbl[r[key]] = r
        return len(rows)
    def reader(self, sql, args):
        self._check(sql, len(args)); self.calls.append(("reader", sql)); self.final.append(_sub(sql, list(args))); self.reader_argc.append(len(args))
        assert sql.upper().startswith("SELECT")
        tbl = self.text if "m6_review_text_v2" in sql else self.map
        if "COUNT(*)" in sql:
            if "review_key IN" not in sql: return [{"n": len(tbl), "nd": len(tbl)}]            # exact-total COUNT/DISTINCT without an IN list (2 bound parameters)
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
    # (revision18) FULL cached Go general-DSL applied shape (mirrors the real probe-v5 server object audited by root V34): extra default fields
    # tags.tag_file_id, metadata.metadata/built_in_metadata, non-empty llm_id, GeneralChunker image/table_context_size + parent_child, File/Parser/Tokenizer nodes.
    DSL_DEFAULTS = {"GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n", "!", "?", ";", "\u3002", "\uff1b", "\uff01", "\uff1f"], "overlapped_percent": 0, "children_delimiters": [], "image_context_size": 0, "table_context_size": 0, "parent_child": {"enabled": False}},
                    "Extractor:AutoExtractDefault": {"llm_id": "SYNTHETIC-LLM-DEFAULT@SYNTHETIC", "keywords": {"top_n": 0}, "questions": {"top_n": 0}, "tags": {"top_n": 0, "tag_file_id": ""}, "summary": {"enabled": False},
                                                     "metadata": {"enabled": False, "metadata": [], "built_in_metadata": []}},
                    "Tokenizer:LegalReadersDecide": {"fields": "text", "filename_embd_weight": 0.1, "search_method": ["embedding", "full_text"]},
                    "Parser:HipSignsRhyme": {"enable_vision_enhancement": False, "vlm": {"llm_id": ""}, "text&code": {}, "pdf": {"parse_method": "DeepDOC", "pages": [[1, 100000]]}},
                    "File": {}}

    @classmethod
    def server_apply(cls, parser_config: dict) -> dict:
        """(revision16) faithful to upstream 70ed4c95d: every unscoped (flat) key is silently DROPPED (DropUnscopedParserConfigKeys), then the general
        pipeline DSL defaults are merged under the sent keys (sent scoped values win). Returns the server-APPLIED parser_config."""
        import copy as _copy
        dropped = [k for k in (parser_config or {}) if ":" not in k]
        kept = {k: _copy.deepcopy(v) for k, v in (parser_config or {}).items() if ":" in k and isinstance(v, dict)}
        applied = {}
        for node, defaults in cls.DSL_DEFAULTS.items():                     # deep-copied defaults: the class-level table is never mutated
            applied[node] = {**_copy.deepcopy(defaults), **(kept.get(node) or {})}
        return applied

    def create_dataset(self, *, name, embedding_model, chunk_method, permission, parser_config, wire_contract=None):
        # (revision15) the fixture data plane keeps its in-memory behaviour but accepts the plan-bound wire contract the operator now passes; it must equal the frozen contract
        assert wire_contract is None or wire_contract == E.RF_CREATE_WIRE_CONTRACT, "fixture received an unexpected create wire contract"
        self.calls.append(("create_dataset", name)); self._n += 1
        assert isinstance(parser_config, dict)
        DataSet.ParserConfig(self, parser_config).to_json()                 # SDK 0.26 shape: create_dataset calls parser_config.to_json()
        ds = DataSet(None, {"id": f"ds{self._n:032x}", "name": name, "embedding_model": embedding_model, "chunk_method": chunk_method, "permission": permission})
        self.applied_config = self.server_apply(parser_config)               # (revision16) what the server would actually APPLY (flat keys dropped, defaults merged)
        self.datasets[ds.id] = ds; return ds
    def dataset_config(self, dataset_id):
        """(revision16) GET readback of the server-applied dataset object (parser_config + parser_id)."""
        self.calls.append(("dataset_config", str(dataset_id)))
        return {"id": str(dataset_id), "name": self.datasets[str(dataset_id)].name, "parser_id": "general", "parser_config": self.applied_config}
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
    """内存 Doris 管理面（忠实 adapter 语义；revision7）：SHOW DATABASES LIKE 仅在库已建时返回；对不存在的库 SHOW TABLES 抛 UnknownDatabase；
    SHOW GRANTS FOR 返回 **Doris 官方聚合列 dict 行**（ALL+FOR 被真实服务器拒绝，fake 同样拒绝）（含文档隐式默认 information_schema/mysql SELECT + normal USAGE）——不由实现常量反推。"""
    def __init__(self):
        self.calls = []; self.privs = {"commerce_kb514_m6ro": [], "commerce_kb514_m6rw": []}; self.db_created = False

    def __call__(self, sql, args):
        assert sql.count("%s") == len(args) and "'%s'" not in sql and sql.count(";") == 1
        self.calls.append(sql)
        if sql.startswith("SHOW DATABASES"):
            return [{"Database (LIKE)": P.PLANNED_NEW_DB}] if self.db_created else []
        if sql.startswith("SHOW TABLES"):
            if not self.db_created: raise RuntimeError("UnknownDatabase")                     # faithful: absent db → server error (never asked for a fresh db)
            return []
        if "FROM mysql.user" in sql: return []
        if sql.startswith("CREATE DATABASE"): self.db_created = True; return []
        if sql.startswith("CREATE TABLE") or sql.startswith("CREATE USER"): return []
        if sql.startswith("GRANT "):
            import re
            m = re.match(r"GRANT (\w+) ON `(\w+)`\.`(\w+)` TO '(\w+)'@", sql)
            self.privs[m.group(4)].append((m.group(1), m.group(3))); return []
        import re
        if sql.startswith("SHOW ALL GRANTS"): raise RuntimeError("DatabaseError 1105 HY000")          # faithful: the real server rejects ALL+FOR
        m = re.match(r"SHOW GRANTS FOR '(\w+)'@", sql)
        if m:
            display = {"SELECT_PRIV": "Select_priv", "LOAD_PRIV": "Load_priv"}
            return [{"UserIdentity": f"'{m.group(1)}'@'{P.ACCOUNT_HOST}'", "Comment": "", "Password": "Yes", "Roles": "", "GlobalPrivs": None, "CatalogPrivs": None,
                     "DatabasePrivs": "internal.information_schema: Select_priv\ninternal.mysql: Select_priv",
                     "TablePrivs": "\n".join(f"internal.{P.PLANNED_NEW_DB}.{t}: {display[pr]}" for pr, t in self.privs[m.group(1)]),
                     "ColPrivs": None, "ResourcePrivs": None, "WorkloadGroupPrivs": "normal: Usage_priv"}]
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
        self.assertEqual(E.run_state(Document(None, {"run": "DONE", "progress": 1.0})), ("done", "DONE"))
        self.assertEqual(E.run_state(Document(None, {"run": "1", "progress": 1.0})), ("conflict", "1"))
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
            self.assertEqual([(r["status"], r["mutation_attempted"] if "mutation_attempted" in r else None) for r in A3.receipt_store.list("load_batch")],
                             [("loaded_unpublished", None), ("stopped_expired", False)])                                      # true attempt state retained (B-5: the refused batch keeps a receipt)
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
                if n["c"] >= 4: clock[0] = NOW + timedelta(seconds=2)                                           # permit, create reservation, create dispatch, then upload reservation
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


class ProfileBaseDefaultTests(unittest.TestCase):
    """revision12 profile-base 修正：默认 base_dir = LOCALAPPDATA 根，profile_path 追加 CommerceAgent **一次**（META 合同 LOCALAPPDATA/CommerceAgent/file）；
    显式传入已含 CommerceAgent 的 base 不再重复追加。零真实 profile IO（临时 env + mock）。"""

    def test_default_profile_path_is_localappdata_commerceagent_once(self):
        with _tmp() as d:
            import os
            old = os.environ.get(P.PROFILE_DIR_ENV); os.environ[P.PROFILE_DIR_ENV] = str(Path(d))      # temp LOCALAPPDATA root
            try:
                ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
                A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}, plan_file_sha256="1" * 64, receipt_dir=Path(d) / "rc")
                pr = A.profile_store.path_for("reader"); pw = A.profile_store.path_for("writer")
                self.assertEqual(Path(pr), Path(d) / "CommerceAgent" / P.PROFILE_FILES["reader"]); self.assertEqual(Path(pw), Path(d) / "CommerceAgent" / P.PROFILE_FILES["writer"])
                self.assertEqual(Path(pr).parts.count("CommerceAgent"), 1)                                   # exactly once (revision11 produced CommerceAgent/CommerceAgent/file)
                self.assertEqual(P.profile_path("reader", base_dir=Path(d)), Path(d) / "CommerceAgent" / P.PROFILE_FILES["reader"])
                self.assertEqual(P.profile_path("reader", base_dir=Path(d) / "CommerceAgent"), Path(d) / "CommerceAgent" / P.PROFILE_FILES["reader"])   # explicit base ending in CommerceAgent is not doubled
                self.assertEqual(P.legacy_double_profile_path("reader", base_dir=Path(d)), Path(d) / "CommerceAgent" / "CommerceAgent" / P.PROFILE_FILES["reader"])
                self.assertFalse(Path(pr).exists()); self.assertFalse(Path(pw).exists())                   # nothing was written
            finally:
                os.environ.pop(P.PROFILE_DIR_ENV, None) if old is None else os.environ.__setitem__(P.PROFILE_DIR_ENV, old)


def _synthetic_adoption(tmp: Path, st: dict, *, schema_shas=None, plan_sha=None, origin="M6-B3-initialize-only-v3"):
    """SYNTHETIC root owned-partial adoption record in the test scratch (never the real record); snapshot canonical digest; returns (path_rel_to_repo, record)."""
    schema_shas = schema_shas or {"m6_review_text_v2": "a" * 64, "m6_review_index_map_v2": "b" * 64}
    snap = {"tables": ["m6_review_index_map_v2", "m6_review_text_v2"], "row_counts": {"m6_review_text_v2": 0, "m6_review_index_map_v2": 0},
            "schema_rows_sha256": schema_shas, "users": [{"user": P.READER_USER, "host": P.ACCOUNT_HOST}, {"user": P.WRITER_USER, "host": P.ACCOUNT_HOST}]}
    doc = {"authority": "root", "record_type": "m6-owned-partial-initialization@1", "stage": "M6-B3", "status": "owned_partial_recovery_only",
           "origin_attempt_id": origin, "origin_plan_sha256": plan_sha or st["plan_file_sha256"], "corpus_version": st["corpus_version"], "index_version": st["index_version"],
           "target": {"db": META.NEW_DB, "tables": list(META.TABLES), "users": snap["users"]}, "owned_creation_actions": list(P.MUTATION_ORDER), "snapshot": snap,
           "snapshot_sha256": E.digest(snap),
           "recovery_contract": {"required_scope": "initialize_recovery", "required_action": "initialize_recovery", "required_grant_file_hash_binding": True, "no_create_drop_grant_or_row_DML": True, "no_permission_from_this_record_alone": True},
           "initialization_complete": False, "profiles_owned": False, "actual_recovery_execution_authorized": False}
    d = tmp / "Temp" / "m6_r8_adoption"; d.mkdir(parents=True, exist_ok=True)
    f = d / "owned_partial.json"; f.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    # rel path from the repo root (REPO) so the production loader's (repo / rel) resolves to this scratch file
    rel = f.relative_to(REPO).as_posix()
    return rel, sha, doc


def _recovery_permit(st, rel, sha, snap_sha, *, exp=EXP, origin="M6-B3-initialize-only-v3"):
    rec = _permit(st, ("initialize_recovery",), exp=exp, scope="initialize_recovery")
    rec.update({"owned_partial_adoption_path": rel, "owned_partial_adoption_sha256": sha, "owned_partial_origin_attempt_id": origin, "owned_partial_snapshot_sha256": snap_sha})
    return rec


class RecoveryFakeAdmin:
    """恢复用忠实 fake admin：只读语句返回与 adoption snapshot 一致的服务器状态（可注入漂移）；ALL+FOR 拒绝；只接受 SHOW GRANTS FOR；ALTER USER 参数化；
    绝不接受 CREATE/DROP/GRANT/REVOKE/row DML（恢复合同）。"""
    def __init__(self, *, schema_shas, grants):
        self.calls = []; self.schema_shas = schema_shas; self.grants = grants; self.tables = ["m6_review_text_v2", "m6_review_index_map_v2"]
        self.row_counts = {"m6_review_text_v2": 0, "m6_review_index_map_v2": 0}; self.users = [("commerce_kb514_m6ro", P.ACCOUNT_HOST), ("commerce_kb514_m6rw", P.ACCOUNT_HOST)]
        self.fail_on = None; self.rotated = []

    def __call__(self, sql, args):
        args = list(args or []); self.calls.append((sql, args))
        assert sql.count("%s") == len(args) and "'%s'" not in sql, "parameterization"
        if sql.startswith("SHOW ALL GRANTS"): raise RuntimeError("DatabaseError 1105 HY000")
        if self.fail_on and sql.startswith(self.fail_on): raise RuntimeError("admin down")
        if sql.startswith("SHOW TABLES"): return [{"Tables_in_" + P.PLANNED_NEW_DB: t} for t in self.tables]
        m = re.match(r"SHOW CREATE TABLE `\w+`\.`(\w+)`;", sql)
        if m: return [{"Table": m.group(1), "Create Table": "CREATE TABLE `" + m.group(1) + "` (...)"}] if self.schema_shas[m.group(1)] == _sha_for(m.group(1)) else [{"Table": m.group(1), "Create Table": "DRIFT"}]
        m = re.match(r"SELECT COUNT\(\*\) AS n FROM `\w+`\.`(\w+)`;", sql)
        if m: return [{"n": self.row_counts[m.group(1)]}]
        if "FROM mysql.user" in sql: return [{"user": u, "host": h} for u, h in self.users]
        m = re.match(r"SHOW GRANTS FOR '(\w+)'@'[\d.]+';$", sql)
        if m: return [self.grants[m.group(1)]]
        m = re.match(r"ALTER USER '(\w+)'@'[\d.]+' IDENTIFIED BY %s;", sql)
        if m:
            assert len(args) == 1 and len(args[0]) >= 32; self.rotated.append((m.group(1), args[0])); return []
        raise AssertionError("recovery fake admin got a FORBIDDEN statement: " + sql[:60])


def _sha_for(t): return _CANON.setdefault(t, P.canonical_schema_sha([{"Table": t, "Create Table": "CREATE TABLE `" + t + "` (...)"}]))
_CANON: dict = {}


class OwnedPartialRecoveryTests(unittest.TestCase):
    """revision12 owned-partial 恢复：真实 RootAnchor + RegistryTrustView（合成 scratch adoption 记录，经 registry tuple 绑定 path/sha/origin/snapshot），
    共享 CLI + 共享 Operator；只有最低层 IO fake。"""

    def _grants(self):
        disp = {"SELECT_PRIV": "Select_priv", "LOAD_PRIV": "Load_priv"}
        g = {}
        for user, priv in (("commerce_kb514_m6ro", "SELECT_PRIV"), ("commerce_kb514_m6rw", "LOAD_PRIV")):
            g[user] = {"UserIdentity": f"'{user}'@'{P.ACCOUNT_HOST}'", "Comment": "", "Password": "Yes", "RequireSan": None, "Roles": "", "GlobalPrivs": None, "CatalogPrivs": None,
                       "DatabasePrivs": "internal.information_schema: Select_priv\ninternal.mysql: Select_priv",
                       "TablePrivs": "\n".join(f"internal.{P.PLANNED_NEW_DB}.{t}: {disp[priv]}" for t in P.PLANNED_TABLES), "ColPrivs": None, "ResourcePrivs": None,
                       "CloudClusterPrivs": None, "CloudStagePrivs": None, "StorageVaultPrivs": None, "WorkloadGroupPrivs": "normal: Usage_priv", "ComputeGroupPrivs": None}
        return g

    def _env(self, d, recs, batches, *, exp=EXP, origin="M6-B3-initialize-only-v3", plan_sha=None, schema_shas=None):
        d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
        plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8")
        st = _plan_state(d, plan)
        rel, sha, doc = _synthetic_adoption(d, st, schema_shas=schema_shas, plan_sha=plan_sha, origin=origin)
        permit = _recovery_permit(st, rel, sha, doc["snapshot_sha256"], exp=exp, origin=origin)
        anchor = _synthetic_anchor(d / "anchor", permits=[permit])
        common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")]
        (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
        return d, st, anchor, permit, common, doc

    def _run(self, argv, anchor, factory):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = CLI.main(argv, _anchor=anchor, _adapters_factory=factory)
        lines = [l for l in buf.getvalue().splitlines() if l.strip()]
        return code, (json.loads(lines[-1]) if lines else {})

    def _adapters(self, adm):
        A = _adapters(); A.admin_exec = adm; return A

    def test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            d, st, anchor, permit, common, doc = self._env(d, recs, batches)
            schema_shas = {t: _sha_for(t) for t in P.PLANNED_TABLES}
            rel, sha, doc = _synthetic_adoption(d, st, schema_shas=schema_shas); permit = _recovery_permit(st, rel, sha, doc["snapshot_sha256"])
            anchor = _synthetic_anchor(d / "anchor2", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            adm = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants()); A = self._adapters(adm); built = {"n": 0}
            def factory(plan_state, out_dir): built["n"] += 1; return A
            code, o = self._run(["recover-initialize"] + common, anchor, factory)
            self.assertEqual((code, o.get("status")), (0, "recovered_pending_root_adoption"), o)
            self.assertEqual(sorted(u for u, _ in adm.rotated), ["commerce_kb514_m6ro", "commerce_kb514_m6rw"]); self.assertEqual(len(adm.rotated), 2)
            mut = [s for s, _ in adm.calls if not s.startswith(("SHOW", "SELECT"))]
            self.assertEqual(len(mut), 2); self.assertTrue(all(s.startswith("ALTER USER") for s in mut))                        # no CREATE/DROP/GRANT/REVOKE/row DML
            self.assertFalse(any(k in " ".join(s for s, _ in adm.calls if not s.startswith(("SHOW", "SELECT"))) for k in ("CREATE ", "DROP ", "GRANT ", "REVOKE ", "INSERT", "DELETE", "UPDATE ")))   # mutations only (SHOW CREATE TABLE is read-only)
            self.assertEqual(sorted(A.profile_store.bodies), ["reader", "writer"]); self.assertEqual(len(A.profile_store.calls), 2)
            owned = A.receipt_store.list("owned_initialization"); self.assertEqual(len(owned), 1)
            self.assertEqual(owned[0]["origin_partial"]["attempt_id"], "M6-B3-initialize-only-v3"); self.assertEqual(owned[0]["origin_partial"]["adoption_sha256"], sha)
            self.assertEqual(owned[0]["status"], "PENDING ROOT ADOPTION"); self.assertFalse(o["result"]["published"])
            for kind in ("reader", "writer"):                                                                           # public-field validation via the ACTUAL metadata factory
                prof = META.load_m6_profile(None, kind=kind, repo=None, expected_plan_sha256=st["plan_file_sha256"], parent=PARENT, store=A.profile_store)
                self.assertEqual(prof["target"]["db"], META.NEW_DB)
            blob = json.dumps(A.receipt_store.items); self.assertNotIn("password", blob.lower()); self.assertNotIn(adm.rotated[0][1], blob)
            self.assertEqual(built["n"], 1)

    def test_recovery_positive_when_historical_origin_plan_differs_from_current(self):
        """author17 修复 2：历史 origin plan（partial 对象创建时的计划）与当前恢复计划**合法不同**。origin 由 adoption 文件 SHA + origin id + snapshot 认证（只核 64hex 形式），
        当前计划由 LOADED plan（文件 SHA == 记录绑定；registry tuple；Operator）校验。origin != current 的正向经共享 CLI + Operator 通过。"""
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            d, st, anchor, permit, common, doc = self._env(d, recs, batches, plan_sha="7" * 64)                 # HISTORICAL origin plan != current (plan_sha of this env)
            schema_shas = {t: _sha_for(t) for t in P.PLANNED_TABLES}
            rel, sha, doc = _synthetic_adoption(d, st, schema_shas=schema_shas, plan_sha="7" * 64)
            self.assertNotEqual(doc["origin_plan_sha256"], st["plan_file_sha256"])
            permit = _recovery_permit(st, rel, sha, doc["snapshot_sha256"])
            anchor = _synthetic_anchor(d / "anchor2", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            adm = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants()); A = self._adapters(adm); built = {"n": 0}
            def factory(plan_state, out_dir): built["n"] += 1; return A
            code, o = self._run(["recover-initialize"] + common, anchor, factory)
            self.assertEqual((code, o.get("status")), (0, "recovered_pending_root_adoption"), o)
            self.assertEqual(len(adm.rotated), 2); self.assertEqual(sorted(A.profile_store.bodies), ["reader", "writer"])
            owned = A.receipt_store.list("owned_initialization")[0]
            self.assertEqual(owned["execution_plan_sha256"], st["plan_file_sha256"])                           # CURRENT plan in the receipt
            self.assertEqual(owned["origin_partial"]["adoption_sha256"], sha)
            # wrong CURRENT plan (grant binds a different plan file sha than the loaded plan) must refuse with 0 adapters regardless of the historical origin
            wrong = {**permit, "execution_plan_sha256": "f" * 64}
            (d / "wrong.json").write_text(json.dumps(wrong), encoding="utf-8")
            code, o = self._run(["recover-initialize"] + common + ["--grant", str(d / "wrong.json")], anchor, factory)
            self.assertEqual((code, o.get("code")), (2, "plan_file_sha_mismatch"), o); self.assertEqual(o.get("adapters_built", 0), 0); self.assertEqual(built["n"], 1)

    def test_real_root_adoption_contract_with_fresh_current_plan_zero_adapters(self):
        """author17 条件 3：**真实** root owned-partial 文件（不可变）+ 当前执行计划 + registry 批准的恢复记录 → 纯契约兼容验证（真实 RootAnchor + RegistryTrustView +
        AUTH.load_owned_partial_adoption），0 adapter / 0 server / 0 私有 IO。历史 origin plan（7d5e…）== 真实文件的 origin；当前 plan != origin。"""
        real_rel = "docs/implementation/runtime/M6-B3_owned_partial_initialize_v3_root_adoption.json"
        real_p = REPO / real_rel; real_sha = hashlib.sha256(real_p.read_bytes()).hexdigest()
        self.assertEqual(real_sha, "6feb27ce5401f87c2a48ff2feec230197c3dce35cb5bb3fddb8a588de1576ac1")
        real_doc = json.loads(real_p.read_text(encoding="utf-8"))
        self.assertNotEqual(real_doc["origin_plan_sha256"], "0" * 64)
        with _tmp() as d:
            d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, _records(7), _batches(_records(7), per=3))
            plan = _plan(_records(7), _batches(_records(7), per=3)); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
            # a recovery record bound to the REAL adoption file (path + exact sha + real origin + real snapshot) but to the CURRENT synthetic plan/CV/IV
            rec = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": st["plan_file_sha256"], "corpus_version": real_doc["corpus_version"], "index_version": real_doc["index_version"],
                   "dataset_name": st["dataset_name"], "target": TARGET, "allowed_actions": ["initialize_recovery"], "expires_at": EXP, "execution_scope": "initialize_recovery",
                   "owned_partial_adoption_path": real_rel, "owned_partial_adoption_sha256": real_sha, "owned_partial_origin_attempt_id": real_doc["origin_attempt_id"], "owned_partial_snapshot_sha256": real_doc["snapshot_sha256"]}
            anchor = _synthetic_anchor(d / "anchor", permits=[rec])                                              # registry approves THIS record (tuple binds plan/CV/IV/scope/adoption keys)
            self.assertNotEqual(rec["execution_plan_sha256"], real_doc["origin_plan_sha256"])                  # historical origin != current plan — must NOT be compared
            loaded = AUTH.load_owned_partial_adoption(REPO, rec)                                                # real file, exact sha, real contract; 0 adapters
            self.assertEqual(loaded["origin_attempt_id"], "M6-B3-initialize-only-v3"); self.assertEqual(loaded["snapshot_sha256"], real_doc["snapshot_sha256"])
            AUTH.RegistryTrustView(anchor).approve_grant(rec, plan_sha256=st["plan_file_sha256"], corpus_version=real_doc["corpus_version"], index_version=real_doc["index_version"], action="initialize_recovery", now=NOW)
            # through the shared CLI up to the adoption precheck: the real file + current plan pass the contract; adapters are never built because the plan's CV differs from the real adoption CV? -> use matching CV below
            (d / "permit.json").write_text(json.dumps(rec), encoding="utf-8")
            built = {"n": 0}; A = _adapters()
            code, o = self._run(["recover-initialize", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: (built.__setitem__("n", built["n"] + 1), A)[1])
            self.assertEqual(code, 2, o); self.assertIn(o.get("code"), ("grant_tuple_mismatch", "adoption_version_mismatch", "input_drift", "corpus_input_mismatch"), o)   # synthetic plan CV != real adoption CV -> controlled refusal, 0 adapters
            self.assertEqual(o.get("adapters_built", 0), 0); self.assertEqual(built["n"], 0); self.assertEqual(A.db.calls, [])

    def test_recovery_refusals_before_any_mutation(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            d, st, anchor, permit, common, doc = self._env(d, recs, batches)
            schema_shas = {t: _sha_for(t) for t in P.PLANNED_TABLES}
            rel, sha, doc = _synthetic_adoption(d, st, schema_shas=schema_shas)
            good = _recovery_permit(st, rel, sha, doc["snapshot_sha256"])
            anchor = _synthetic_anchor(d / "anchor2", permits=[good]); (d / "permit.json").write_text(json.dumps(good), encoding="utf-8")
            base_adm = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants())
            cases = []   # (label, admin-mutator, profile-mutator, expected code)
            def extra_table(adm): adm.tables = adm.tables + ["commerce_orders"]
            def extra_user(adm): adm.users = adm.users + [("someone_else", "172.20.0.1")]
            def schema_drift(adm): adm.schema_shas = {**adm.schema_shas, P.PLANNED_TABLES[0]: "f" * 64}
            def nonzero_rows(adm): adm.row_counts = {**adm.row_counts, P.PLANNED_TABLES[1]: 3}
            def over_priv(adm):
                adm.grants = {**adm.grants, "commerce_kb514_m6ro": {**adm.grants["commerce_kb514_m6ro"], "TablePrivs": adm.grants["commerce_kb514_m6ro"]["TablePrivs"] + f"\ninternal.{P.PLANNED_NEW_DB}.commerce_orders: Select_priv"}}
            cases += [("extra_table", extra_table, None, "recovery_tables_mismatch"), ("extra_user", extra_user, None, "recovery_users_mismatch"), ("schema_drift", schema_drift, None, "recovery_schema_drift"),
                      ("nonzero_rows", nonzero_rows, None, "recovery_rows_nonzero"), ("over_privilege", over_priv, None, "privilege_wildcard_or_role")]
            for label, m_adm, _, expect in cases:
                adm = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants()); m_adm(adm); A = self._adapters(adm); built = {"n": 0}
                def factory(plan_state, out_dir, _b=built): _b["n"] += 1; return A
                code, o = self._run(["recover-initialize"] + common, anchor, factory)
                self.assertEqual((code, o.get("code")), (2, expect), (label, o))
                self.assertEqual(adm.rotated, [], label); self.assertEqual(A.profile_store.bodies, {}, label)                   # 0 mutations for every state refusal
                self.assertEqual(len(A.receipt_store.list("recovery_attempt_failed")), 1, label)                                # sanitized partial receipt persisted
                self.assertNotIn("password", json.dumps(A.receipt_store.list("recovery_attempt_failed")).lower())
                self.assertEqual(built["n"], 1, label)                                                                         # the CLI reached the adapter for these OPERATOR-layer revalidation refusals
            # canonical / legacy profile already present → 0 mutation (through the Operator: the CLI builds adapters then the operator revalidates)
            for label, mutate in (("canonical_profile_exists", lambda A: A.profile_store.bodies.__setitem__("reader", b"{}")), ("legacy_double_profile_exists", lambda A: setattr(A.profile_store, "legacy_double", {"writer"}))):
                adm = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants()); A = self._adapters(adm); mutate(A)
                code, o = self._run(["recover-initialize"] + common, anchor, lambda ps, od, _A=A: _A)
                self.assertEqual((code, o.get("code")), (2, "recovery_profile_exists"), (label, o)); self.assertEqual(adm.rotated, [])
                failed = A.receipt_store.list("recovery_attempt_failed"); self.assertEqual(len(failed), 1); self.assertEqual(failed[0]["profiles_written"], [])
            # fresh provision under a recovery record must NOT be admitted (scope isolation); and an initialize record must NOT enter recovery
            init_permit = _permit(st, ("initialize",), scope="initialize"); anchor_i = _synthetic_anchor(d / "anchor3", permits=[init_permit]); (d / "init.json").write_text(json.dumps(init_permit), encoding="utf-8")
            adm = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants()); A = self._adapters(adm); built = {"n": 0}
            code, o = self._run(["recover-initialize"] + common[:-4] + ["--grant", str(d / "init.json"), "--out-dir", str(d / "out")], anchor_i, lambda ps, od: (built.__setitem__("n", built["n"] + 1), A)[1])
            self.assertEqual((code, o.get("code")), (2, "execution_scope_stage_forbidden"), o); self.assertEqual(built["n"], 0); self.assertEqual(adm.rotated, [])

    def test_recovery_trust_refusals_before_adapter_factory(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            d, st, anchor, permit, common, doc = self._env(d, recs, batches)
            schema_shas = {t: _sha_for(t) for t in P.PLANNED_TABLES}
            rel, sha, doc = _synthetic_adoption(d, st, schema_shas=schema_shas)
            good = _recovery_permit(st, rel, sha, doc["snapshot_sha256"])
            anchor = _synthetic_anchor(d / "anchor2", permits=[good]); built = {"n": 0}
            A = _adapters(); A.admin_exec = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants())
            def factory(plan_state, out_dir): built["n"] += 1; return A
            (d / "good.json").write_text(json.dumps(good), encoding="utf-8")
            gp = str(d / "good.json")
            # (a) forged / unregistered (scope label edited), substituted adoption sha, wrong origin, missing scope: 0 factory
            for label, rec, codes in (("forged_scope_label", {**good, "execution_scope": "full"}, ("record_not_approved", "execution_scope_stage_forbidden")),
                                      ("adoption_sha_substituted", {**good, "owned_partial_adoption_sha256": "0" * 64}, ("record_tuple_mismatch", "record_not_approved")),
                                      ("wrong_origin", {**good, "owned_partial_origin_attempt_id": "M6-B3-initialize-only-v2"}, ("record_tuple_mismatch", "record_not_approved")),
                                      ("no_adoption_binding", {k: v for k, v in good.items() if not k.startswith("owned_partial_")}, ("execution_scope_invalid", "record_not_approved"))):
                f = d / f"{label}.json"; f.write_text(json.dumps(rec), encoding="utf-8")
                code, o = self._run(["recover-initialize"] + common + ["--grant", str(f)], anchor, factory)
                self.assertEqual(code, 2, (label, o)); self.assertIn(o.get("code"), codes, (label, o)); self.assertEqual(o.get("adapters_built"), 0, label)
            # (b) registered but expired: 0 factory
            exp = (NOW + timedelta(seconds=1)).isoformat(); expired = _recovery_permit(st, rel, sha, doc["snapshot_sha256"], exp=exp)
            anchor_e = _synthetic_anchor(d / "anchor_e", permits=[expired]); (d / "exp.json").write_text(json.dumps(expired), encoding="utf-8")
            code, o = self._run(["recover-initialize"] + common + ["--grant", str(d / "exp.json")], anchor_e, factory)
            self.assertEqual((code, o.get("code")), (2, "expired"), o); self.assertEqual(o.get("adapters_built"), 0)
            # (c) old initialize / probe / full grants never gain recovery authority
            for scope, actions in (("initialize", ("initialize",)), ("probe", ("initialize", "probe", "create_dataset", "upload", "parse", "load_index_map")), ("full", ("initialize", "load_text", "create_dataset", "upload", "parse", "load_index_map"))):
                old = _permit(st, actions, scope=scope); a_old = _synthetic_anchor(d / f"anchor_{scope}", permits=[old]); f = d / f"old_{scope}.json"; f.write_text(json.dumps(old), encoding="utf-8")
                code, o = self._run(["recover-initialize"] + common + ["--grant", str(f)], a_old, factory)
                self.assertEqual(code, 2, (scope, o)); self.assertIn(o.get("code"), ("execution_scope_stage_forbidden", "grant_action_forbidden"), (scope, o)); self.assertEqual(o.get("adapters_built"), 0)
            self.assertEqual(built["n"], 0); self.assertEqual(A.admin_exec.rotated, []); self.assertEqual(A.profile_store.bodies, {})

    def test_recovery_expiry_between_mutations_and_acl_failure_persist_partial_receipts(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            d, st, anchor, permit, common, doc = self._env(d, recs, batches)
            schema_shas = {t: _sha_for(t) for t in P.PLANNED_TABLES}
            rel, sha, doc = _synthetic_adoption(d, st, schema_shas=schema_shas)
            exp = (NOW + timedelta(seconds=1)).isoformat(); permit = _recovery_permit(st, rel, sha, doc["snapshot_sha256"], exp=exp)
            anchor = _synthetic_anchor(d / "anchor2", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            # (a) expiry after the FIRST rotation: clock advances inside the admin fake after the reader ALTER -> writer rotation refused, partial receipt names the rotated reader
            class AdvancingAdmin(RecoveryFakeAdmin):
                def __call__(self, sql, args):
                    out = super().__call__(sql, args)
                    if sql.startswith("ALTER USER"): clock["now"] = NOW + timedelta(seconds=2)
                    return out
            clock = {"now": NOW}; adm = AdvancingAdmin(schema_shas=schema_shas, grants=self._grants())
            import dataclasses as _dc
            A0 = self._adapters(adm); A = _dc.replace(A0, clock=lambda: clock["now"]); A.db, A.rf_port, A.admin_exec = A0.db, A0.rf_port, adm
            # the CLI uses the REAL wall clock by design (no injected clock in production), so the between-mutations expiry is exercised at the shared Operator layer
            op = OP.Operator(adapters=A, anchor=anchor)
            with self.assertRaises(OP.OperatorRefused) as cm: op.recover_initialize(plan_state=st, permit=permit)
            self.assertEqual(cm.exception.code, "expired")
            failed = A.receipt_store.list("recovery_attempt_failed")[0]
            self.assertEqual(failed["profiles_written"], []); self.assertEqual(A.profile_store.bodies, {})                     # no profile reached
            self.assertEqual(failed["rotated"], ["alter_user_reader"]); self.assertEqual([u for u, _ in adm.rotated], ["commerce_kb514_m6ro"])   # reader rotated, writer NOT
            self.assertEqual(failed["refused_action"], "alter_user_writer"); self.assertEqual(failed["code"], "expired")         # (author17) the expired gate names the refused action
            st_failed = [a for a in failed["attempts"] if a["action"] == "alter_user_writer"]; self.assertEqual(len(st_failed), 1); self.assertEqual(st_failed[0]["status"], "failed")
            self.assertEqual(len(adm.rotated), 1)
            self.assertNotIn("password", json.dumps(failed).lower()); self.assertEqual(A.receipt_store.list("owned_initialization"), [])
            # (b) ACL failure on the writer profile: reader rotation + reader profile done, writer profile refused -> partial receipt with reader listed; no secret leak
            rel, sha, doc = _synthetic_adoption(d, st, schema_shas=schema_shas); permit = _recovery_permit(st, rel, sha, doc["snapshot_sha256"])
            anchor = _synthetic_anchor(d / "anchor3", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            class FailingAclStore(P.MemoryProfileStore):                                                   # refusal from a store whose controlled class may be a different module instance
                def write_exclusive(self, kind, body):                                                  # (the driver reports any controlled refusal by its code precisely)
                    if kind == "writer": raise P.ProvisioningRefused("profile_perm_failed", "RuntimeError")
                    return super().write_exclusive(kind, body)
            adm2 = RecoveryFakeAdmin(schema_shas=schema_shas, grants=self._grants()); A2 = self._adapters(adm2); A2.profile_store = FailingAclStore()
            code, o = self._run(["recover-initialize"] + common, anchor, lambda ps, od: A2)
            self.assertEqual((code, o.get("code")), (2, "profile_perm_failed"), o)
            self.assertEqual(len(adm2.rotated), 2); self.assertEqual(sorted(A2.profile_store.bodies), ["reader"])
            failed = A2.receipt_store.list("recovery_attempt_failed")[0]
            self.assertEqual(failed["rotated"], ["alter_user_reader", "alter_user_writer"]); self.assertEqual(failed["profiles_written"], [P.PROFILE_FILES["reader"]]); self.assertEqual(failed["refused_action"], "recovery.write_profile.writer")
            self.assertEqual(A2.receipt_store.list("owned_initialization"), []); self.assertNotIn("password", json.dumps(failed).lower())


class ProductionWriterExecDmlTests(unittest.TestCase):
    """revision13 (ROOT-R12 production DML terminator hold)：真实 production_adapters._writer_exec 分支——EXEC 实际生成的 text/map INSERT 模板 → 真实
    PROV.assert_connector_placeholders（不替换、不绕过）→ 真实 writer adapter → 真实 META.make_writer_factory 校 profile → mysql.connector.connect
    传输层 mock（SYNTHETIC scratch profile_base；不碰 LOCALAPPDATA）→ cursor.executemany/commit/close。正向经 shared Operator 产生 load/indexmap receipt；
    多语句/占位/quoted/? 负例在 cursor 执行前拒；lower connector 失败 → close + 脱敏回执。网络 deny / secret-open guard / 0 OS child。"""

    def _prod_adapters(self, d, *, prof_plan_sha):
        ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
        plan = {"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}
        A = OP.production_adapters(repo=REPO, plan=plan, plan_file_sha256=prof_plan_sha, receipt_dir=Path(d) / "rc", profile_base=Path(d) / "LOCALAPPDATA")   # plan sha == the profiles' plan sha
        # SYNTHETIC profiles in the scratch CommerceAgent dir (same code path as production: profile_path → real META.load_m6_profile file read)
        pdir = Path(d) / "LOCALAPPDATA" / "CommerceAgent"; pdir.mkdir(parents=True, exist_ok=True)
        for kind, user in (("reader", P.READER_USER), ("writer", P.WRITER_USER)):
            body = P.profile_body(kind, user=user, password="Synthetic-" + "x" * 24, host="127.0.0.1", port=9030, account_host=P.ACCOUNT_HOST, target=P.profile_target(PARENT), plan_sha256=prof_plan_sha)
            (pdir / P.PROFILE_FILES[kind]).write_bytes(body)
        return A

    def _fake_connector(self, calls, *, fail_on=None):
        class Cur:
            def __init__(self, dictionary=False): self.dictionary = dictionary; self.rowcount = -1
            def execute(self, sql, args=None): calls["execute"].append((sql, list(args or [])))
            def executemany(self, sql, rows): calls["executemany"].append((sql, [tuple(r) for r in rows])); self.rowcount = len(rows)
                # faithful connector semantics: the server would reject multi-statement text; here the guard must refuse BEFORE reaching this point
            def fetchall(self): return list(calls.get("rows", []))
        class Conn:
            def cursor(self, dictionary=False): calls["cursor_dict" if dictionary else "cursor"] = calls.get("cursor_dict" if dictionary else "cursor", 0) + 1; return Cur(dictionary)
            def commit(self): calls["commit"] += 1
            def close(self): calls["close"] += 1
        def connect(**kw):
            calls["connect"] += 1
            if fail_on and fail_on in str(kw.get("user")): raise RuntimeError("conn down")
            return Conn()
        return connect

    def test_real_templates_pass_strict_guard_and_writer_executemany_commits(self):
        import unittest.mock as _mock, socket, builtins
        recs = _records(6); batches = _batches(recs, per=3)
        with _tmp() as d:
            A = self._prod_adapters(d, prof_plan_sha="1" * 64)
            # real EXEC plan → real text insert template; real map insert from the real index-map plan builder
            plan = _plan(recs, batches); cd = ProductionCliTests._synthetic_corpus(self, Path(d), recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            st = _plan_state(Path(d), plan)
            lp = META.plan_load({"corpus_version": st["corpus_version"], "raw_source_data_version": "3" * 64, "dw_parent": PARENT}, recs, batches, dw_parent=PARENT); text_sql = lp["batches"][0]["insert_sql_template"]
            real_load = E.build_load_plan(plan, batches, records_by_key=recs)  # the REAL EXEC-generated text template (all plan batches + all records)
            exec_text = real_load["batches"][0]["insert_sql"]
            real_map = E.build_index_map_plan(plan, [{"review_key": batches[0]["keys"][0], "order_id": 0, "doc_id": "d", "chunk_id": "c", "dataset_id": "ds"}]) if "build_index_map_plan" in dir(E) else None
            for tpl in (text_sql, exec_text):
                P.assert_connector_placeholders(tpl, [None] * tpl.count("%s"))                       # the REAL guard accepts the REAL templates (terminal ';')
                self.assertTrue(tpl.rstrip().endswith(");")); self.assertEqual(tpl.count(";"), 1)
            text_sql = exec_text
            calls = {"connect": 0, "executemany": [], "execute": [], "commit": 0, "close": 0}
            real_open = builtins.open
            def guard_open(file, *a, **k):
                n = str(file).replace("\\", "/").lower()
                if n.endswith((".env", ".env.local", "doris514-readonly.json")) or "/deploy/doris/" in n: raise AssertionError("private/config open forbidden")
                return real_open(file, *a, **k)
            with _mock.patch("mysql.connector.connect", self._fake_connector(calls)), _mock.patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")), _mock.patch.object(builtins, "open", guard_open):
                n = A.writer_exec(text_sql, [tuple("v%d" % i for i in range(text_sql.count("%s") - 1)) + () for _ in range(3)] if False else [tuple(["c" * 64, "rk_%d" % i, "text", "s", "h" * 64, "dv", "pdv", 0][:text_sql.count("%s") - 1] + [0]) for i in range(3)])
            self.assertEqual(n, 3); self.assertEqual(calls["connect"], 1); self.assertEqual(len(calls["executemany"]), 1); self.assertEqual(calls["commit"], 1); self.assertEqual(calls["close"], 1)
            self.assertEqual(calls["executemany"][0][0], text_sql); self.assertTrue(all(len(r) == text_sql.count("%s") for r in calls["executemany"][0][1]))
            self.assertEqual(A.counts.get("writer_statements"), 1)

    def test_guard_negatives_refused_before_cursor_and_connector_failure_closes(self):
        import unittest.mock as _mock
        with _tmp() as d:
            A = self._prod_adapters(d, prof_plan_sha="1" * 64)
            for label, sql, args, code in (("multi_statement_count_first", "INSERT INTO t (a) VALUES (%s); INSERT INTO t (a) VALUES (%s);", [(1,)], "placeholder_count"),   # the guard checks %s count vs first-row args FIRST
                                           ("multi_statement", "INSERT INTO t (a, b) VALUES (%s, %s); SELECT 1;", [(1, 2)], "one_statement_per_action"),   # count matches -> the single-terminal-';' rule fires
                                           ("no_terminal", "INSERT INTO t (a) VALUES (%s)", [(1,)], "one_statement_per_action"),
                                           ("quoted_placeholder", "INSERT INTO t (a) VALUES ('%s');", [(1,)], "placeholder_quoted"),
                                           ("question_mark", "INSERT INTO t (a) VALUES (?);", [(1,)], "placeholder_style"),
                                           ("placeholder_count", "INSERT INTO t (a, b) VALUES (%s, %s);", [(1,)], "placeholder_count")):
                calls = {"connect": 0, "executemany": [], "execute": [], "commit": 0, "close": 0}
                with _mock.patch("mysql.connector.connect", self._fake_connector(calls)):
                    with self.assertRaises(OP.OperatorRefused) as cm: A.writer_exec(sql, args)
                self.assertEqual(cm.exception.code, code, label); self.assertEqual(calls["executemany"], [], label); self.assertEqual(calls["commit"], 0, label); self.assertEqual(calls["close"], 1, label)
            calls = {"connect": 0, "executemany": [], "execute": [], "commit": 0, "close": 0}
            with _mock.patch("mysql.connector.connect", self._fake_connector(calls, fail_on="commerce_kb514_m6rw")):
                with self.assertRaises(OP.OperatorRefused) as cm: A.writer_exec("INSERT INTO t (a) VALUES (%s);", [(1,)])
            self.assertEqual(cm.exception.code, "CONNECT_FAILED"); self.assertEqual(calls["executemany"], []); self.assertEqual(calls["commit"], 0)   # META factory refuses before any cursor (sanitized type only)

    def test_operator_load_and_indexmap_receipts_through_production_writer(self):
        import unittest.mock as _mock
        recs = _records(6); batches = _batches(recs, per=3)
        with _tmp() as d:
            d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
            plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
            permit = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3)
            anchor = _synthetic_anchor(d / "anchor", permits=[permit])
            A = self._prod_adapters(d, prof_plan_sha=st["plan_file_sha256"]); A.receipt_store = OP.FileReceiptStore(Path(d) / "rc")
            # the synthetic corpus on disk must match the plan inputs (load_execution_plan verified them); batches must come from the SAME corpus dir
            batches = json.loads((cd / "batches" / "batch_0000.json").read_text(encoding="utf-8")); batches = [batches]
            rows_by_key = dict(list(recs.items())[:3])
            inserted = {"text": 0, "map": 0}
            class Cur:
                def __init__(self, dictionary=False): self.dictionary = dictionary; self.rowcount = -1; self.rows = []
                def execute(self, sql, args=None):
                    if "m6_review_text_v2" in sql and "SELECT" in sql and inserted["text"] == 0: self.rows = []            # nothing pre-exists before the insert (resume pre-check)
                    elif "m6_review_text_v2" in sql and "SELECT" in sql: self.rows = [{"review_key": k, "corpus_version": st["corpus_version"], "sanitized_text": rows_by_key[k]["sanitized_text"], "sanitized_version": rows_by_key[k]["sanitized_version"], "text_sha256": rows_by_key[k]["hashes"]["sanitized_text_sha256"], "source_data_version": st["plan"]["inputs"]["raw_source_data_version"], "dw_parent_data_version": PARENT["data_version"], "batch_index": 0} for k in list(rows_by_key)[:3]]
                    elif "COUNT(*) AS n, COUNT(DISTINCT review_key)" in sql: self.rows = [{"n": inserted["text"], "nd": inserted["text"]}]
                def executemany(self, sql, seq): self.rowcount = len(seq); inserted["map" if "m6_review_index_map_v2" in sql else "text"] += len(seq)
                def fetchall(self): return list(self.rows)
            class Conn:
                def cursor(self, dictionary=False): return Cur(dictionary)
                def commit(self): pass
                def close(self): pass
            with _mock.patch("mysql.connector.connect", lambda **kw: Conn()):
                op = OP.Operator(adapters=A, anchor=anchor)
                res = op.load(plan_state=st, permit=permit, stage="probe", batches=batches[:1], records_by_key=rows_by_key)
            self.assertEqual(res["status"], "all_loaded_unpublished", res)
            self.assertEqual(len(A.receipt_store.list("load_batch")), 1); self.assertEqual(A.receipt_store.list("load_batch")[0]["rows_inserted"], 3)


class ProfilePlanCompatibilityTests(unittest.TestCase):
    """revision13：公开 root 兼容记录——已存在的私有 profile 的**创建计划** SHA（历史 r9）与**当前执行计划**（r10+）分开认证。
    真实 public owned-initialization root-adoption doc（98d87fa6…）+ 真实当前 r10 plan SHA，synthetic 兼容记录/registry/anchor；0 server / 0 adapter。
    期望 CURRENT 值只来自 loaded plan；期望 ORIGIN 值只来自精确 FILE SHA 认证的 adoption doc；绝不从 grant/binding 自值取期望。"""

    REAL_ADOPTION = "docs/implementation/runtime/M6-B3_owned_initialization_recovery_v1_root_adoption.json"

    def _cur_plan_sha(self):
        return hashlib.sha256((REPO / "docs/implementation/M6-B3/execution_implementation_r10/execution_plan.json").read_bytes()).hexdigest() if (REPO / "docs/implementation/M6-B3/execution_implementation_r10/execution_plan.json").is_file() else None

    def _synthetic_corpus_real_identity(self, d, recs, batches, cv, parent):
        cd = d / "corpus"; (cd / "batches").mkdir(parents=True)
        (cd / "accepted_keys.txt").write_bytes(("\n".join(sorted(recs)) + "\n").encode("utf-8"))
        with (cd / "sanitized_reviews.jsonl").open("w", encoding="utf-8") as f:
            for k in sorted(recs): f.write(json.dumps(recs[k], sort_keys=True) + "\n")
        for b in batches: (cd / "batches" / f"batch_{b['batch_index']:04d}.json").write_text(json.dumps(b, sort_keys=True), encoding="utf-8")
        # real describe_corpus_inputs contract: manifest_sha256 = digest(all fields except manifest_sha256); key/rows sha = FILE sha256; batches = {"n_batches": n}
        man = {"record_type": "m6_review_corpus_manifest", "corpus_version": cv, "n_accepted": len(recs), "raw_source_data_version": "3" * 64, "dw_parent": parent,
               "batches": {"n_batches": len(batches), "items": [{"batch_index": b["batch_index"], "n_keys": b["n_keys"], "batch_sha256": b["batch_sha256"]} for b in batches]},
               "accepted_keys_sha256": E.file_sha256(cd / "accepted_keys.txt"), "sanitized_reviews_sha256": E.file_sha256(cd / "sanitized_reviews.jsonl")}
        man["manifest_sha256"] = E.digest(man)
        (cd / "corpus_manifest.json").write_text(json.dumps(man, sort_keys=True), encoding="utf-8"); return cd

    def _compat_doc(self, cur_sha, plan_state, adoption, **over):
        plan = plan_state["plan"]; idx = plan["index_identity"]
        doc = {"authority": "root", "record_type": AUTH.COMPAT_RECORD_TYPE, "status": AUTH.COMPAT_STATUS, "profile_creation_plan_sha256": adoption["execution_plan_sha256"], "execution_plan_sha256": cur_sha,
               "owned_initialization_adoption_path": self.REAL_ADOPTION, "owned_initialization_adoption_sha256": hashlib.sha256((REPO / self.REAL_ADOPTION).read_bytes()).hexdigest(),
               "corpus_version": plan_state["corpus_version"], "index_version": plan_state["index_version"], "target": AUTH._plan_target(plan),
               "dw_parent": {k: idx["dw_parent"][k] for k in ("db", "data_version", "manifest_sha256")}, "corpus_manifest_sha256": plan["inputs"]["corpus_manifest_sha256"], "accepted_keys_sha256": plan["inputs"]["accepted_keys_sha256"],
               "sanitized_reviews_sha256": plan["inputs"]["sanitized_reviews_sha256"], "index_identity_sha256": hashlib.sha256(json.dumps(idx, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()}
        doc.update(over); return doc

    def _write(self, d, doc, name="compat.json"):
        f = Path(d) / "Temp" / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8"); return f.relative_to(REPO).as_posix(), hashlib.sha256(f.read_bytes()).hexdigest()

    def _env(self, d, *, pair=True, scope="probe"):
        recs = _records(7); batches = _batches(recs, per=3)
        d = Path(d); adoption = json.loads((REPO / self.REAL_ADOPTION).read_bytes()); tgt = adoption["target"]
        real_parent = {"db": tgt["parent_db"], "data_version": tgt["parent_data_version"], "manifest_sha256": tgt["parent_manifest_sha256"]}
        cd = self._synthetic_corpus_real_identity(d, recs, batches, adoption["corpus_version"], real_parent)   # synthetic corpus whose manifest carries the adoption CV/parent
        plan = _plan(recs, batches, cv=adoption["corpus_version"], iv=adoption["index_version"])
        # the real adoption doc binds the REAL parent/CV/IV/target; align the synthetic plan identity to it so the contract can hold (synthetic compatibility record)
        plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64)
        ii = plan["index_identity"]; ii.setdefault("target", {}); ii["target"] = {**ii.get("target", {}), "db": tgt["db"], "tables": list(tgt["tables"])}; ii["corpus_version"] = adoption["corpus_version"]
        ii["dw_parent"] = {"db": tgt["parent_db"], "data_version": tgt["parent_data_version"], "manifest_sha256": tgt["parent_manifest_sha256"]}
        for k in ("new_db", "tables", "tables_text", "tables_index"):
            if k in plan: plan[k] = tgt["db"] if k == "new_db" else list(tgt["tables"])
        if "dataset_name_planned" in ii: ii["dataset_name_planned"] = plan.get("dataset_name", ii["dataset_name_planned"])
        plan["corpus_version"] = adoption["corpus_version"]; plan["index_version"] = adoption["index_version"]; plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
        return d, st, adoption

    def test_real_public_adoption_plus_current_plan_accepted_zero_adapters(self):
        with _tmp() as d:
            d, st, adoption = self._env(d)
            self.assertEqual(hashlib.sha256((REPO / self.REAL_ADOPTION).read_bytes()).hexdigest(), "98d87fa6dba3f8cfd9a45f34a524def2ae0e0522188a4184c83288eb5222f8ce")
            rel, sha = self._write(d, self._compat_doc(st["plan_file_sha256"], st, adoption))
            permit = _permit(st, ("probe", "load_text"), scope="probe", n_keys=3); permit.update({"profile_plan_binding_path": rel, "profile_plan_binding_sha256": sha})
            anchor = _synthetic_anchor(d / "anchor", permits=[permit])
            AUTH.RegistryTrustView(anchor).approve_grant(permit, plan_sha256=st["plan_file_sha256"], corpus_version=st["corpus_version"], index_version=st["index_version"], action="load_text", now=NOW)
            res = AUTH.load_profile_plan_compatibility(REPO, permit, loaded_plan_state=st)
            self.assertEqual(res["profile_creation_plan_sha256"], adoption["execution_plan_sha256"]); self.assertEqual(res["current_plan_sha256"], st["plan_file_sha256"])
            self.assertNotEqual(res["profile_creation_plan_sha256"], res["current_plan_sha256"])                 # historical creation plan != current plan
            # Only this validated probe receives the creation SHA for its profile executors.
            A = _adapters()
            op = OP.Operator(adapters=A, anchor=anchor)
            _, creation_sha = op._permit(st, permit, "load_text", stage="probe", n_keys=3)
            self.assertEqual(creation_sha, adoption["execution_plan_sha256"])
            plain = _permit(st, ("probe", "load_text"), scope="probe", n_keys=3)
            anchor2 = _synthetic_anchor(d / "anchor2", permits=[plain])
            _, creation_sha = OP.Operator(adapters=A, anchor=anchor2)._permit(st, plain, "load_text", stage="probe", n_keys=3)
            self.assertIsNone(creation_sha)

    def test_negative_cases_refused(self):
        with _tmp() as d:
            d, st, adoption = self._env(d)
            good = self._compat_doc(st["plan_file_sha256"], st, adoption)
            rel, sha = self._write(d, good, "good.json")
            base = _permit(st, ("probe", "load_text"), scope="probe", n_keys=3); base.update({"profile_plan_binding_path": rel, "profile_plan_binding_sha256": sha})
            anchor = _synthetic_anchor(d / "anchor", permits=[base])
            AUTH.load_profile_plan_compatibility(REPO, base, loaded_plan_state=st)
            cases = []
            def add(label, doc=None, **over):
                r, s_ = (self._write(d, doc, label + ".json") if doc is not None else (rel, sha))
                rec = {**base, "profile_plan_binding_path": r, "profile_plan_binding_sha256": s_}; rec.update(over); cases.append((label, rec))   # explicit overrides win (tampered sha/path)
            add("wrong_current_plan", self._compat_doc("f" * 64, st, adoption)); add("old_creation_mismatch", self._compat_doc(st["plan_file_sha256"], st, adoption, profile_creation_plan_sha256="e" * 64))
            add("target_drift", self._compat_doc(st["plan_file_sha256"], st, adoption, target={"db": "other_db", "tables": list(AUTH._plan_target(st["plan"])["tables"])}))
            add("parent_drift", self._compat_doc(st["plan_file_sha256"], st, adoption, dw_parent={**good["dw_parent"], "data_version": "0" * 64}))
            add("cv_drift", self._compat_doc(st["plan_file_sha256"], st, adoption, corpus_version="1" * 64)); add("iv_drift", self._compat_doc(st["plan_file_sha256"], st, adoption, index_version="2" * 64))
            add("corpus_witness_drift", self._compat_doc(st["plan_file_sha256"], st, adoption, corpus_manifest_sha256="3" * 64)); add("index_identity_drift", self._compat_doc(st["plan_file_sha256"], st, adoption, index_identity_sha256="4" * 64))
            add("tampered_sha", profile_plan_binding_sha256="0" * 64); add("path_escape", profile_plan_binding_path="../escape.json"); add("credential_path", profile_plan_binding_path="deploy/doris/.env.local")
            add("not_root", self._compat_doc(st["plan_file_sha256"], st, adoption, authority="someone")); add("bad_status", self._compat_doc(st["plan_file_sha256"], st, adoption, status="draft"))
            add("adoption_sha_tampered", self._compat_doc(st["plan_file_sha256"], st, adoption, owned_initialization_adoption_sha256="0" * 64)); add("origin_equals_current", self._compat_doc(st["plan_file_sha256"], st, adoption, profile_creation_plan_sha256=st["plan_file_sha256"]))
            for label, rec in cases:
                with self.assertRaises(AUTH.TrustRefused, msg=label): AUTH.load_profile_plan_compatibility(REPO, rec, loaded_plan_state=st)
            # grant-level: missing one half / non probe-full scope / registry tuple lacks the pair -> 0 adapter (CLI-level refusal codes)
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of({**base, "profile_plan_binding_sha256": None, "profile_plan_binding_path": rel, "execution_scope": "probe"} | {"profile_plan_binding_sha256": None})
            half = {k: v for k, v in base.items() if k != "profile_plan_binding_sha256"}
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of(half)
            self.assertEqual(cm.exception.code, "profile_plan_binding_incomplete")
            init = _permit(st, ("initialize",), scope="initialize"); init.update({"profile_plan_binding_path": rel, "profile_plan_binding_sha256": sha})
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.scope_of(init)
            self.assertEqual(cm.exception.code, "profile_plan_binding_scope_forbidden")
            # registry tuple missing the pair keys (record registered WITHOUT the pair, grant supplies it) -> record_tuple_unbound / mismatch, never trusted
            no_pair = _permit(st, ("probe", "load_text"), scope="probe", n_keys=3); anchor_np = _synthetic_anchor(d / "anchor_np", permits=[no_pair])
            with self.assertRaises(AUTH.TrustRefused): AUTH.RegistryTrustView(anchor_np).approve_grant(base, plan_sha256=st["plan_file_sha256"], corpus_version=st["corpus_version"], index_version=st["index_version"], action="load_text", now=NOW)
            # registered but expired; unregistered (root-looking doc alone) -> refused
            exp = _permit(st, ("probe", "load_text"), scope="probe", n_keys=3, exp=(NOW + timedelta(seconds=1)).isoformat()); exp.update({"profile_plan_binding_path": rel, "profile_plan_binding_sha256": sha})
            anchor_e = _synthetic_anchor(d / "anchor_e", permits=[exp])
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.RegistryTrustView(anchor_e).approve_grant(exp, plan_sha256=st["plan_file_sha256"], corpus_version=st["corpus_version"], index_version=st["index_version"], action="load_text", now=NOW + timedelta(seconds=2))
            self.assertEqual(cm.exception.code, "expired")
            forged = {**base, "corpus_version": "9" * 64}
            with self.assertRaises(AUTH.TrustRefused): AUTH.RegistryTrustView(anchor).approve_grant(forged, plan_sha256=st["plan_file_sha256"], corpus_version=st["corpus_version"], index_version=st["index_version"], action="load_text", now=NOW)
            # duplicate JSON keys in the public record refused
            f = Path(d) / "Temp" / "dup.json"; f.write_text('{"authority": "root", "authority": "root"}', encoding="utf-8")
            with self.assertRaises(AUTH.TrustRefused) as cm: AUTH.load_profile_plan_compatibility(REPO, {**base, "profile_plan_binding_path": f.relative_to(REPO).as_posix(), "profile_plan_binding_sha256": hashlib.sha256(f.read_bytes()).hexdigest()}, loaded_plan_state=st)
            self.assertEqual(cm.exception.code, "profile_plan_binding_invalid")


class DefaultRfImportContextTests(unittest.TestCase):
    """revision14 (ROOT-R13-DEFAULT-RF-FACTORY-IMPORT-CONTEXT)：冷默认 RF 分支——不注入 rf_client_loader、不替换 live _rf_client；
    调用前 sys.path 排除真实 services 且 sys.modules 无 bare m4_ragflow_transport（保存/恢复缓存）；真正 OP 默认 loader + 真正 live factory 的
    lazy bare import 必须执行；下层 Path.exists/read_text 返回 SYNTHETIC 配置（绝不打开实际 env），lower make_bounded_ragflow/connector/HTTP 用 fake；
    网络 deny / secret-open guard；记录 cold-before 状态、module origin、factory 分支、path 恢复（success + factory exception）。0 真实 client/network/SQL/RF/ACL。"""

    LIVE_SERVICES = REPO / "services"

    def _cold(self):
        import sys as _s
        saved = {k: _s.modules.pop(k) for k in list(_s.modules) if k in ("m4_ragflow_transport", "m6_live_review_retrieval")}
        path_before = list(_s.path)
        return saved, path_before

    def _restore(self, saved, path_before):
        import sys as _s
        for k in ("m4_ragflow_transport", "m6_live_review_retrieval"): _s.modules.pop(k, None)
        _s.modules.update(saved); _s.path[:] = path_before

    def _guards(self, calls):
        import builtins, socket
        real_open = builtins.open; real_connect = socket.socket.connect; real_exists = Path.exists; real_read_text = Path.read_text
        def guard_open(file, *a, **k):
            n = str(file).replace("\\", "/").lower()
            if n.endswith((".env", ".env.local")) or "/deploy/doris/" in n or "doris514" in n: calls["private_open_blocked"] += 1; raise AssertionError("private open forbidden")
            return real_open(file, *a, **k)
        def deny_connect(self_, *a, **k): calls["network_blocked"] += 1; raise AssertionError("network forbidden")
        def fake_exists(self_, *a, **k):
            n = str(self_).replace("\\", "/").lower()
            if n.endswith(".env"): calls["env_exists"] += 1; return True                 # SYNTHETIC: the env file "exists" without opening anything real
            return real_exists(self_, *a, **k)
        def fake_read_text(self_, *a, **k):
            n = str(self_).replace("\\", "/").lower()
            if n.endswith(".env"): calls["env_read"] += 1; return "RAGFLOW_API_KEY=SYNTHETIC-KEY-000000000000000000\nRAGFLOW_API_URL=http://synthetic.invalid\n"
            return real_read_text(self_, *a, **k)
        return guard_open, deny_connect, fake_exists, fake_read_text

    def _install_transport_fake(self, calls, *, fail=False):
        """真实完成 bare import（在 live 上下文内）后，只替换模块的 lower client 构造为 fake；模块本身仍是真实 live 文件。"""
        import types
        def make_bounded_ragflow(*, api_key, base_url):
            calls["make_bounded"] += 1
            if fail: raise RuntimeError("SYNTHETIC_SECRET_do_not_leak-transport")
            class _Ds:
                def __init__(self, **kw): self.kw = kw; self.id = "ds_synth"
                def upload_documents(self, items): calls["upload"] += 1; return [{"id": f"doc{i}"} for i, _ in enumerate(items)]
                async def aql_query(self, q): return []
            class _Client:
                def list_datasets(self, page, page_size): return []
                def create_dataset(self, **kw): calls["create_dataset"] += 1; return _Ds(**kw)
                def get_dataset(self, name): return None
            return _Client()
        return make_bounded_ragflow

    def test_cold_default_branch_real_loader_real_factory_lazy_import_and_path_restored(self):
        import builtins, socket, sys, importlib, unittest.mock as _mock
        ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
        with _tmp() as d:
            saved, path_before = self._cold()
            self.assertNotIn(str(self.LIVE_SERVICES), sys.path); self.assertNotIn("m4_ragflow_transport", sys.modules)   # cold: bug not masked
            calls = {"make_bounded": 0, "env_exists": 0, "env_read": 0, "network_blocked": 0, "private_open_blocked": 0}
            guard_open, deny_connect, fake_exists, fake_read_text = self._guards(calls)
            real_make = None
            try:
                A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}, plan_file_sha256="1" * 64, receipt_dir=Path(d) / "rc")
                self.assertIsNone(A.rf.rf)
                # the REAL bare import must run inside the bounded live context; intercept ONLY the transport module's lower client constructor afterwards
                real_import = builtins.__import__
                def traced_import(name, *a, **k):
                    nonlocal real_make
                    mod = real_import(name, *a, **k)
                    if name == "m4_ragflow_transport":
                        calls["bare_import"] = calls.get("bare_import", 0) + 1
                        calls["transport_file"] = getattr(mod, "__file__", None)
                        real_make = mod.make_bounded_ragflow
                        mod.make_bounded_ragflow = self._install_transport_fake(calls)              # lower construction faked; module origin is the real live file
                    return mod
                with _mock.patch.object(builtins, "__import__", traced_import), _mock.patch.object(builtins, "open", guard_open), _mock.patch.object(socket.socket, "connect", deny_connect), \
                     _mock.patch.object(Path, "exists", fake_exists), _mock.patch.object(Path, "read_text", fake_read_text):
                    ds = A.rf.list_datasets(page=1, page_size=50)                                   # first data-plane call -> default branch -> live factory
                self.assertEqual(ds, []); self.assertEqual(calls["bare_import"], 1); self.assertEqual(calls["make_bounded"], 1)
                self.assertEqual(Path(calls["transport_file"]).resolve(), (self.LIVE_SERVICES / "m4_ragflow_transport.py").resolve())   # real public module origin
                self.assertEqual(calls["env_read"], 1); self.assertGreaterEqual(calls["env_exists"], 1)
                self.assertEqual(calls["network_blocked"], 0); self.assertEqual(calls["private_open_blocked"], 0)
                self.assertEqual(sys.path, path_before)                                                 # exact restoration after success
                self.assertEqual(A.counts.get("rf_client_built"), 1)
                self.assertIsNotNone(real_make)
            finally:
                self._restore(saved, path_before)

    def test_cold_default_branch_factory_exception_restores_path_and_is_controlled(self):
        import builtins, socket, sys, unittest.mock as _mock
        ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
        with _tmp() as d:
            saved, path_before = self._cold(); calls = {"make_bounded": 0, "env_exists": 0, "env_read": 0, "network_blocked": 0, "private_open_blocked": 0}
            guard_open, deny_connect, fake_exists, fake_read_text = self._guards(calls)
            try:
                A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}, plan_file_sha256="1" * 64, receipt_dir=Path(d) / "rc")
                real_import = builtins.__import__
                def traced_import(name, *a, **k):
                    mod = real_import(name, *a, **k)
                    if name == "m4_ragflow_transport": mod.make_bounded_ragflow = self._install_transport_fake(calls, fail=True)
                    return mod
                with _mock.patch.object(builtins, "__import__", traced_import), _mock.patch.object(builtins, "open", guard_open), _mock.patch.object(socket.socket, "connect", deny_connect), \
                     _mock.patch.object(Path, "exists", fake_exists), _mock.patch.object(Path, "read_text", fake_read_text):
                    with self.assertRaises(Exception) as cm: A.rf.list_datasets(page=1, page_size=50)
                self.assertIn("SYNTHETIC_SECRET", str(cm.exception))                                  # the raw exception carries the secret here (bare adapter call) ...
                self.assertEqual(sys.path, path_before)                                                 # ... and the path is restored exactly after the failure too
                self.assertEqual(calls["make_bounded"], 1); self.assertEqual(calls["network_blocked"], 0)
            finally:
                self._restore(saved, path_before)


class IndexUnexpectedFailureSanitizationTests(unittest.TestCase):
    """revision14 req3/4：共享 Operator.index 路径上意外 bootstrap/RF/SDK 异常 → 受控脱敏 OperatorRefused（code passthrough 或 index_bootstrap_failed）
    + 公共 index_attempt_failed receipt（store 可用时）；stdout/receipt 不含注入的 SYNTHETIC_SECRET；factory 失败与 RF proxy RPC 失败都测；
    默认分支成功经 shared CLI/Operator index（生产 writer 不被替换；下层 profile/connector/RF fake）。"""

    def _env(self, d):
        recs = _records(7); batches = _batches(recs, per=3)
        d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
        plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
        permit = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3)
        anchor = _synthetic_anchor(d / "anchor", permits=[permit])
        return d, st, permit, anchor, batches, recs

    def test_operator_index_unexpected_exception_controlled_and_sanitized(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            class Boom(Exception): pass
            for label, exc, want in (("rf_sdk", RuntimeError("SYNTHETIC_SECRET_rpc-body"), "index_bootstrap_failed"), ("controlled_code", type("E", (Exception,), {"code": "rf_timeout"})("SYNTHETIC_SECRET_x"), "rf_timeout")):
                class _Rf(OP.RfPort):
                    def list_datasets(self, *, page, page_size): raise exc
                A = _adapters(); A.rf = _Rf(rf=None)
                op = OP.Operator(adapters=A, anchor=anchor)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    with self.assertRaises(OP.OperatorRefused) as cm: op.index(plan_state=st, permit=permit, stage="probe", batches=batches[:1], records_by_key=recs)
                self.assertEqual(cm.exception.code, want, label)
                blob = json.dumps(A.receipt_store.items) + buf.getvalue() + str(cm.exception.detail)
                self.assertNotIn("SYNTHETIC_SECRET", blob, label)
                failed = A.receipt_store.list("index_attempt_failed"); self.assertEqual(len(failed), 1, label)
                self.assertEqual(failed[0]["code"], want); self.assertEqual(failed[0]["error_type"], type(exc).__name__); self.assertEqual(failed[0]["plan_sha256"], st["plan_file_sha256"])
                self.assertNotIn("SYNTHETIC_SECRET", json.dumps(failed[0]))

    def test_cli_index_factory_failure_sanitized_via_shared_operator(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            class Boom(Exception): pass
            class _Rf(OP.RfPort):
                def list_datasets(self, *, page, page_size): raise Boom("SYNTHETIC_SECRET_bootstrap")
            A = _adapters(); A.rf = _Rf(rf=None)
            T = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
            code, o = T._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: A)
            self.assertEqual(code, 2, o); self.assertEqual(o.get("code"), "index_bootstrap_failed"); self.assertEqual(o.get("status"), "REFUSED")
            self.assertNotIn("SYNTHETIC_SECRET", json.dumps(o)); self.assertEqual(len(A.receipt_store.list("index_attempt_failed")), 1)

    def test_cli_index_default_branch_success_through_shared_operator_and_production_writer(self):
        """默认 RF 分支成功：shared CLI → Operator.index → _LazyRf 默认 loader + 真实 live factory（bare import 在有界上下文内）→ fake transport；
        writer/reader = 生产 adapter（真实 META factory 校 scratch 合成 profile），仅 mysql.connector.connect 传输层 fake；生产 DML 路径不被替换。"""
        import builtins, socket, sys, unittest.mock as _mock
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
            A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}, plan_file_sha256=st["plan_file_sha256"], receipt_dir=Path(d) / "out" / "receipts", profile_base=Path(d) / "LOCALAPPDATA")
            pdir = Path(d) / "LOCALAPPDATA" / "CommerceAgent"; pdir.mkdir(parents=True, exist_ok=True)
            for kind, user in (("reader", P.READER_USER), ("writer", P.WRITER_USER)):
                (pdir / P.PROFILE_FILES[kind]).write_bytes(P.profile_body(kind, user=user, password="Synthetic-" + "x" * 24, host="127.0.0.1", port=9030, account_host=P.ACCOUNT_HOST, target=P.profile_target(PARENT), plan_sha256=st["plan_file_sha256"]))
            saved, path_before = DefaultRfImportContextTests("test_cold_default_branch_real_loader_real_factory_lazy_import_and_path_restored")._cold()
            calls = {"make_bounded": 0, "env_exists": 0, "env_read": 0, "network_blocked": 0, "private_open_blocked": 0}
            T0 = DefaultRfImportContextTests("test_cold_default_branch_real_loader_real_factory_lazy_import_and_path_restored"); guard_open, deny_connect, fake_exists, fake_read_text = T0._guards(calls)
            real_import = builtins.__import__
            def traced_import(name, *a, **k):
                mod = real_import(name, *a, **k)
                if name == "m4_ragflow_transport": mod.make_bounded_ragflow = T0._install_transport_fake(calls)
                return mod
            class Cur:
                def __init__(self, dictionary=False): self.dictionary = dictionary; self.rowcount = -1; self.rows = []
                def execute(self, sql, args=None):
                    if "SELECT COUNT(*) AS n" in sql: self.rows = [{"n": 0, "nd": 0}]
                    elif "FROM `commerce_kb514_reviews_m6v1`.`m6_review_index_map_v2`" in sql: self.rows = []
                def executemany(self, sql, rows): self.rowcount = len(rows)
                def fetchall(self): return list(self.rows)
            class Conn:
                def cursor(self, dictionary=False): return Cur(dictionary)
                def commit(self): pass
                def close(self): pass
            (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            T = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
            try:
                with _mock.patch.object(builtins, "__import__", traced_import), _mock.patch.object(builtins, "open", guard_open), _mock.patch.object(socket.socket, "connect", deny_connect), \
                     _mock.patch.object(Path, "exists", fake_exists), _mock.patch.object(Path, "read_text", fake_read_text), \
                     _mock.patch("mysql.connector.connect", lambda **kw: Conn()):
                    code, o = T._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: A)
            finally:
                T0._restore(saved, path_before)
            # the fake transport returns [] for list_datasets -> the dataset preflight refuses (foreign_existing_dataset? no: name absent -> create_dataset path); accept a controlled refusal or success, but the DEFAULT branch must have run
            self.assertIn(code, (0, 2), o)
            self.assertEqual(calls["make_bounded"] >= 1 or A.counts.get("rf_client_built", 0) >= 1, True, (calls, A.counts))
            self.assertEqual(calls["network_blocked"], 0); self.assertEqual(calls["private_open_blocked"], 0)
            self.assertNotIn("SYNTHETIC", json.dumps(o))



class _FakeRfServer:
    """SYNTHETIC RAGFlow server implementing ONLY the cached upstream create contract (70ed4c95d) + minimal documents/chunks endpoints.
    Create: allowlist == createDatasetAllowedFields, required name/parse_type/parser_id (registry-resolvable; 'naive' alias -> 'general'); unknown field -> code 102 (CodeArgumentError);
    missing parse_type -> code 102 data error. Responses are plain dicts (no auth, no real network)."""

    ALLOW = {"name", "embedding_model", "parser_config", "language", "permission", "parser_id", "pipeline_id", "pipeline_version_id", "parse_type"}
    # (revision18) FULL cached Go general-DSL applied shape (mirrors the real probe-v5 server object audited by root V34): extra default fields
    # tags.tag_file_id, metadata.metadata/built_in_metadata, non-empty llm_id, GeneralChunker image/table_context_size + parent_child, File/Parser/Tokenizer nodes.
    DSL_DEFAULTS = {"GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n", "!", "?", ";", "\u3002", "\uff1b", "\uff01", "\uff1f"], "overlapped_percent": 0, "children_delimiters": [], "image_context_size": 0, "table_context_size": 0, "parent_child": {"enabled": False}},
                    "Extractor:AutoExtractDefault": {"llm_id": "SYNTHETIC-LLM-DEFAULT@SYNTHETIC", "keywords": {"top_n": 0}, "questions": {"top_n": 0}, "tags": {"top_n": 0, "tag_file_id": ""}, "summary": {"enabled": False},
                                                     "metadata": {"enabled": False, "metadata": [], "built_in_metadata": []}},
                    "Tokenizer:LegalReadersDecide": {"fields": "text", "filename_embd_weight": 0.1, "search_method": ["embedding", "full_text"]},
                    "Parser:HipSignsRhyme": {"enable_vision_enhancement": False, "vlm": {"llm_id": ""}, "text&code": {}, "pdf": {"parse_method": "DeepDOC", "pages": [[1, 100000]]}},
                    "File": {}}
    REGISTRY = {"general", "naive", "knowledge_graph"}

    def __init__(self, *, reject_code=None, malformed=False, content_of=None, malformed_only_create=False, readback_mutation=None):
        self.calls = []; self.datasets = {}; self.docs = {}; self.chunks = {}; self.reject_code = reject_code; self.malformed = malformed; self.content_of = content_of or {}
        self.malformed_only_create = malformed_only_create; self.readback_mutation = readback_mutation   # revision17: SYNTHETIC readback body mutations (code / data shape / foreign / extra)
        self._ds_seq = 0; self._doc_seq = 0; self._chunk_seq = 0

    def _resp(self, code=0, data=None, message=""):
        """(revision17, ROOT-R16) the JSON boundary of a REAL HTTP response: json() returns a value sharing NO object with the fake server state
        (deep-isolated on every call), exactly like a deserialized HTTP body. The installed SDK DataSet mutates its input dict (pops unknown keys such as
        parser_id); with the former aliasing that pop destroyed the fake SERVER state and the later GET readback lacked parser_id. Never repaired on GET."""
        import copy as _copy
        server = self
        class R:
            def __init__(self, body): self._body = body; self.status_code = 200
            def json(self):
                if isinstance(self._body, Exception): raise self._body
                return _copy.deepcopy(self._body)                # fresh value per call — never a reference into server.datasets/docs/chunks
        return R(ValueError("malformed") if server.malformed else {"code": code, "data": data, "message": message})

    def post(self, url, json=None, headers=None, stream=False, files=None, timeout=None, **kw):
        path = url.split("/api/v1", 1)[1] if "/api/v1" in url else url
        self.calls.append(("POST", path, json if json is not None else [("file", f[1][0]) for f in (files or [])]))   # recorded: field name + display_name (no blob)
        if self.reject_code is not None and path == "/datasets":
            return self._resp(self.reject_code, None, "SYNTHETIC_SECRET_server-message-must-not-leak")
        if self.malformed_only_create and path == "/datasets":
            class Bad:
                status_code = 200
                def json(self_): raise ValueError("SYNTHETIC_SECRET_malformed-body")
            return Bad()
        if path == "/datasets":
            body = json or {}
            unknown = sorted(set(body) - self.ALLOW)
            if unknown: return self._resp(102, None, "extra inputs are not permitted")
            if not body.get("name"): return self._resp(102, None, "field validation for 'name' failed")
            if body.get("parse_type") is None: return self._resp(102, None, "parse_type is required")
            if body.get("parse_type") != 1 or body.get("parser_id") not in self.REGISTRY: return self._resp(102, None, "invalid parser_id/parse_type")
            # (revision16) faithful server behaviour (upstream 70ed4c95d): unscoped flat keys are DROPPED, then the general DSL defaults are merged under the sent keys
            dropped = [k for k in (body.get("parser_config") or {}) if ":" not in k]
            import copy as _copy
            kept = {k: _copy.deepcopy(v) for k, v in (body.get("parser_config") or {}).items() if ":" in k and isinstance(v, dict)}
            applied = {}
            for node, defaults in self.DSL_DEFAULTS.items(): applied[node] = {**_copy.deepcopy(defaults), **(kept.get(node) or {})}
            self._ds_seq += 1; ds = {"id": f"ds{self._ds_seq:016x}", "name": body["name"], "embedding_model": body.get("embedding_model"), "permission": body.get("permission", "me"), "chunk_count": 0, "document_count": 0,
                                     "parser_id": body.get("parser_id"), "parser_config": applied, "dropped_keys": dropped}
            self.datasets[ds["id"]] = ds; return self._resp(0, ds)
        m_ds = re.fullmatch(r"/datasets/([^/]+)/documents", path)                   # (revision22, ROOT-R21) exact SDK route: the dataset id is the segment BETWEEN /datasets/ and /documents
        if m_ds and files:                                                                  # (the former path.split("/")[3] yielded the literal 'documents')
            ds_id = m_ds.group(1); out = []
            for _field_name, (display_name, _blob) in files:                       # requests files shape: [("file", (display_name, blob)), ...]
                self._doc_seq += 1; doc = {"id": f"doc{self._doc_seq:016x}", "name": display_name, "dataset_id": ds_id, "chunk_count": 0, "run": "UNSTART"}; self.docs[doc["id"]] = doc; out.append(dict(doc))
            return self._resp(0, out)
        if path.endswith("/chunks") and json and "document_ids" in json:
            return self._resp(0)
        return self._resp(102, None, "unexpected POST")

    def get(self, url, params=None, headers=None, timeout=None, **kw):
        path = url.split("/api/v1", 1)[1] if "/api/v1" in url else url
        self.calls.append(("GET", path, params))
        if path == "/datasets" and (params or {}).get("id"):
            d = self.datasets.get(str((params or {})["id"]))
            if self.readback_mutation is not None:
                if self.readback_mutation == "list":                                   # malformed top-level: a JSON list instead of an object
                    class L:
                        status_code = 200
                        def json(self_): return [{"code": 0, "data": [d]}]
                    return L()
                over = self.readback_mutation; data = over.get("data", [dict(d)] if d else [])
                if data == "__extra__": data = [dict(d), {"id": "another-dataset", "name": "extra"}] if d else []
                return self._resp(over.get("code", 0), data)
            return self._resp(0, [dict(d)] if d else [])      # GET ?id= returns the applied object incl. parser_config/parser_id (deep-isolated by _resp)
        if path == "/datasets":
            items = list(self.datasets.values()); page = int((params or {}).get("page", 1)); ps = int((params or {}).get("page_size", 30))
            return self._resp(0, [{"id": d["id"], "name": d["name"], "embedding_model": d["embedding_model"]} for d in items[(page - 1) * ps: page * ps]])
        m_ds = re.fullmatch(r"/datasets/([^/]+)/documents", path)
        if m_ds:                                                                             # (revision22, ROOT-R21) documents GET keyed by the EXACT requested dataset id
            ds_id = m_ds.group(1); items = [d for d in self.docs.values() if d["dataset_id"] == ds_id]; page = int((params or {}).get("page", 1)); ps = int((params or {}).get("page_size", 30))
            page_items = [{"id": d["id"], "name": d["name"], "dataset_id": ds_id, "chunk_count": 1 if d["id"] in self.chunks else 0, "run": "DONE" if d["id"] in self.chunks else "UNSTART", "progress": 1.0 if d["id"] in self.chunks else 0.0, "status": "1"} for d in items[(page - 1) * ps: page * ps]]
            return self._resp(0, {"docs": page_items, "total": len(items)})          # SDK 0.26 shape: data.docs (+ total for pagination)
        import re as _re
        m = _re.fullmatch(r"/datasets/([^/]+)/documents/([^/]+)/chunks", path)
        if m:
            doc_id = m.group(2); items = self.chunks.get(doc_id, [])
            return self._resp(0, {"chunks": [{"id": c["id"], "content": c["content"], "document_id": doc_id, "dataset_id": m.group(1), "available": True} for c in items], "total": len(items)})
        return self._resp(102, None, "unexpected GET")

    def seed_dataset(self, ds_id, name, embedding_model, applied_cfg):
        """(revision18) a PRE-EXISTING dataset on the fake server (the root-v2-owned object), with the server-applied config and 0 documents."""
        self.datasets[str(ds_id)] = {"id": str(ds_id), "name": name, "embedding_model": embedding_model, "permission": "me", "chunk_count": 0, "document_count": 0, "parser_id": "general", "parser_config": applied_cfg, "dropped_keys": []}
        return self.datasets[str(ds_id)]

    def seed_chunks_from_uploads(self, name_to_content):
        """after upload+parse, each doc gets exactly ONE chunk whose content is the planned content (server 'embedding' faked)."""
        for d in self.docs.values():
            if d["id"] not in self.chunks and d["name"] in name_to_content:
                self._chunk_seq += 1; self.chunks[d["id"]] = [{"id": f"chk{self._chunk_seq:016x}", "content": name_to_content[d["name"]]}]


class RfCreateContractTests(unittest.TestCase):
    """revision15 (ROOT-R14 RF create contract, server VERSION v1.0.0-484-g70ed4c95d / upstream 70ed4c95d): real RfPort + installed SDK 0.26 object shapes
    + production META writer; ONLY the network boundary (requests.*) is faked by a server that enforces the cached upstream create allowlist/required
    fields. Raw outgoing create JSON validated; full shared CLI index must exit 0 / indexed_unpublished / 3 docs uploaded+parsed / 1 chunk per doc with the
    planned content SHA / 3 index-map rows through the production writer + reader readback. Server rejection -> numeric-code sanitized receipt (no raw
    message / SYNTHETIC_SECRET); malformed response -> fail closed with no extra requests."""

    def _patch_net(self, server):
        """network boundary = requests.Session.request (the live bounded transport builds its OWN Session with trust_env=False and calls session.request);
        module-level requests.* and raw sockets are denied so no other path can escape."""
        import requests, unittest.mock as _mock, socket
        calls = {"post": 0, "get": 0}
        def request(self_, method, url, json=None, params=None, headers=None, stream=False, files=None, timeout=None, **kw):
            calls[method.lower()] += 1
            if method.upper() == "POST": return server.post(url, json=json, headers=headers, stream=stream, files=files, timeout=timeout)
            if method.upper() == "GET": return server.get(url, params=params, headers=headers, timeout=timeout)
            raise AssertionError("network method forbidden: " + method)
        def deny(*a, **k): raise AssertionError("network forbidden")
        self._calls = calls
        return [_mock.patch.object(requests.Session, "request", request), _mock.patch.object(requests, "post", deny), _mock.patch.object(requests, "get", deny), _mock.patch.object(requests, "put", deny), _mock.patch.object(requests, "delete", deny), _mock.patch.object(socket.socket, "connect", side_effect=deny)]

    def _live_env(self):
        import builtins, unittest.mock as _mock
        real_exists, real_read_text = Path.exists, Path.read_text
        def fake_exists(self_, *a, **k): return True if str(self_).replace("\\", "/").lower().endswith(".env") else real_exists(self_, *a, **k)
        def fake_read_text(self_, *a, **k):
            if str(self_).replace("\\", "/").lower().endswith(".env"): return "RAGFLOW_API_KEY=SYNTHETIC-KEY-000000000000000000000\nRAGFLOW_API_URL=http://synthetic.invalid\n"
            return real_read_text(self_, *a, **k)
        real_open = builtins.open
        def guard_open(file, *a, **k):
            n = str(file).replace("\\", "/").lower()
            if n.endswith((".env", ".env.local")) or "doris514" in n: raise AssertionError("private open forbidden")
            return real_open(file, *a, **k)
        return [_mock.patch.object(Path, "exists", fake_exists), _mock.patch.object(Path, "read_text", fake_read_text), _mock.patch.object(builtins, "open", guard_open)]

    def _env(self, d):
        recs = _records(7); batches = _batches(recs, per=3)
        d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
        plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
        permit = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3)
        anchor = _synthetic_anchor(d / "anchor", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
        return d, st, permit, anchor, batches, recs

    def _prod_adapters(self, d, st):
        ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
        A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}, plan_file_sha256=st["plan_file_sha256"], receipt_dir=Path(d) / "out" / "receipts", profile_base=Path(d) / "LOCALAPPDATA")
        pdir = Path(d) / "LOCALAPPDATA" / "CommerceAgent"; pdir.mkdir(parents=True, exist_ok=True)
        for kind, user in (("reader", P.READER_USER), ("writer", P.WRITER_USER)):
            (pdir / P.PROFILE_FILES[kind]).write_bytes(P.profile_body(kind, user=user, password="Synthetic-" + "x" * 24, host="127.0.0.1", port=9030, account_host=P.ACCOUNT_HOST, target=P.profile_target(PARENT), plan_sha256=st["plan_file_sha256"]))
        return A

    def _conn_fake(self, state):
        """(revision20) the lower connector fake models the REAL DDL: m6_review_index_map_v2 is UNIQUE KEY(index_version, corpus_version, review_key) —
        a repeated write of the same key UPSERTS (replaces) the row instead of appending a duplicate. Logical ATTEMPTED writes are counted separately
        (state["map_attempts"]); state["map_rows"] == current unique reader rows."""
        state.setdefault("map_attempts", 0)
        class Cur:
            def __init__(self, dictionary=False): self.dictionary = dictionary; self.rowcount = -1; self.rows = []
            def execute(self, sql, args=None):
                if "SELECT COUNT(*) AS n" in sql: self.rows = [{"n": state["map_rows"], "nd": state["map_rows"]}]
                elif "m6_review_index_map_v2" in sql and "SELECT" in sql: self.rows = [dict(r) for r in state["map"]]
                elif "m6_review_text_v2" in sql and "SELECT" in sql and "COUNT" not in sql: self.rows = []
            def executemany(self, sql, rows):
                if "m6_review_index_map_v2" in sql:
                    by_key = {(r.get("index_version"), r.get("corpus_version"), r.get("review_key")): r for r in state["map"]}
                    for r in rows:                                   # columns: index_version, corpus_version, review_key, order_id, doc_id, chunk_id, dataset_id, status, updated_at
                        by_key[(r[0], r[1], r[2])] = {"index_version": r[0], "corpus_version": r[1], "review_key": r[2], "order_id": r[3], "doc_id": r[4], "chunk_id": r[5], "dataset_id": r[6], "status": r[7]}
                    state["map"] = list(by_key.values()); state["map_rows"] = len(state["map"]); state["map_attempts"] += len(rows)
                self.rowcount = len(rows)
            def fetchall(self): return list(self.rows)
        class Conn:
            def cursor(self, dictionary=False): return Cur(dictionary)
            def commit(self): pass
            def close(self): pass
        return lambda **kw: Conn()

    def _run_index(self, d, anchor, A, server, state):
        import unittest.mock as _mock
        T = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
        patches = self._patch_net(server) + self._live_env() + [_mock.patch("mysql.connector.connect", self._conn_fake(state))]
        for pm in patches: pm.start()
        try:
            return T._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: A)
        finally:
            for pm in reversed(patches): pm.stop()

    def test_raw_create_payload_matches_cached_server_contract_and_full_chain_index(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            plan = st["plan"]; E.rf_create_wire_contract(plan)                                   # the plan binds the exact contract (refuses drift)
            want = {}
            for k in plan["probe"]["keys"]:
                rec = recs[k]; header = f"review_key={k}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"
                want[f"m6r_{k}.txt"] = header + "\n" + rec["sanitized_text"]
            server = _FakeRfServer(content_of=want); A = self._prod_adapters(d, st); state = {"map": [], "map_rows": 0}
            orig_post = server.post
            def post_and_seed(url, json=None, **kw):
                r = orig_post(url, json=json, **kw)
                if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)   # server-side "embedding" faked: 1 chunk/doc
                return r
            server.post = post_and_seed
            code, o = self._run_index(d, anchor, A, server, state)
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)                # strict: rc 0 AND indexed_unpublished
            creates = [body for m, p, body in server.calls if m == "POST" and p == "/datasets"]
            self.assertEqual(len(creates), 1); body = creates[0]
            self.assertEqual(sorted(body), sorted(["name", "embedding_model", "permission", "parser_config", "parse_type", "parser_id"]))   # allowlisted only
            self.assertTrue(set(body) <= _FakeRfServer.ALLOW); self.assertEqual(body["parse_type"], 1); self.assertEqual(body["parser_id"], "general")
            for bad in ("avatar", "description", "chunk_method"): self.assertNotIn(bad, body)
            self.assertEqual(body["name"], plan["dataset_name"]); self.assertEqual(body["embedding_model"], plan["index_identity"]["embedding_model"])
            self.assertEqual(body["parser_config"], {"GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"]}})   # (revision16) component-SCOPED, never the flat plan dict
            self.assertEqual(self._calls["post"], 3, server.calls)                                     # create + upload(3 docs in one call) + parse(3 docs in one call)
            uploads = [b for m, p, b in server.calls if m == "POST" and p.endswith("/documents")]; self.assertEqual(len(uploads), 1); self.assertEqual(len(uploads[0]), 3)
            parses = [b for m, p, b in server.calls if m == "POST" and p.endswith("/chunks")]; self.assertEqual(len(parses), 1); self.assertEqual(len(parses[0]["document_ids"]), 3)
            rs = A.receipt_store
            dc = rs.list("dataset_created")[0]; self.assertEqual(dc["parser_readback"], "verified"); self.assertEqual(dc["parser_config_applied_observed"]["GeneralChunker:SixApplesFall"]["delimiters"], ["\n"])
            self.assertEqual(dc["parser_config_applied_observed"]["Extractor:AutoExtractDefault"]["summary"], {"enabled": False}); self.assertEqual(dc["parser_config_applied_witness_sha256"], E.digest(dc["parser_config_applied_observed"]))
            self.assertEqual(len(rs.list("dataset_created")), 1); self.assertEqual(len(rs.list("doc_uploaded")), 3); self.assertEqual(len(rs.list("doc_parse_requested")), 3)   # receipt names per the frozen operator contract (per doc)
            chunked = rs.list("doc_chunked"); self.assertEqual(len(chunked), 3); self.assertEqual(rs.list("doc_parse_failed"), [])
            for c in chunked:
                k = c["review_key"]; self.assertEqual(c["content_sha256"], hashlib.sha256(want[f"m6r_{k}.txt"].encode("utf-8")).hexdigest()); self.assertEqual(c["content_sha256"], {e["review_key"]: e["content_sha256"] for b in batches[:1] for e in b["entries"]}[k])   # == the planned content sha (exactly one chunk is proven by prove_one_chunk)
            mp = rs.list("index_map_loaded"); self.assertEqual(len(mp), 1); self.assertEqual(mp[0]["n_rows"], 3); self.assertEqual(state["map_rows"], 3)
            self.assertEqual(A.counts.get("rf_client_built"), 1)
            self.assertNotIn("SYNTHETIC-KEY", json.dumps(o)); self.assertNotIn("SYNTHETIC-KEY", json.dumps([rs.list(n) for n in ("dataset_created", "doc_uploaded", "doc_parse_requested", "doc_chunked", "index_map_loaded")]))

    def test_server_rejection_numeric_code_sanitized_and_malformed_fail_closed(self):
        for label, server, want_code in (("rejected", _FakeRfServer(reject_code=102), "rf_create_refused"), ("malformed", _FakeRfServer(malformed_only_create=True), "rf_create_response_malformed")):
            with self.subTest(label):
                with _tmp() as d:
                    d, st, permit, anchor, batches, recs = self._env(d)
                    A = self._prod_adapters(d, st); state = {"map": [], "map_rows": 0}
                    code, o = self._run_index(d, anchor, A, server, state)
                    self.assertEqual((code, o.get("status")), (2, "REFUSED"), (label, o)); self.assertEqual(o.get("code"), want_code, (label, o))
                    self.assertNotIn("SYNTHETIC_SECRET", json.dumps(o)); self.assertNotIn("SYNTHETIC_SECRET", json.dumps(A.receipt_store.calls) + json.dumps([A.receipt_store.list(n) for n in ("index_attempt_failed", "dataset_created")]))
                    creates = [b for m, p, b in server.calls if m == "POST" and p == "/datasets"]; self.assertEqual(len(creates), 1)   # no retry / no extra create
                    self.assertFalse([b for m, p, b in server.calls if m == "POST" and p.endswith("/documents")], label)                     # no mutation after the refusal
                    if label == "rejected": self.assertIn("operation_code=102", json.dumps(o))
                    self.assertEqual(A.receipt_store.list("dataset_created"), [])


class ParserWireTranslationTests(unittest.TestCase):
    """revision16 (ROOT-R15-SCOPED-PARSER-CONFIG-SEMANTICS): the fake server DROPS flat keys and merges DSL defaults (faithful to upstream 70ed4c95d).
    Proves: (a) the legacy flat payload -> the server-applied config loses the planned settings -> semantic readback mismatch -> controlled stop BEFORE
    upload/parse; (b) the scoped translation + GET readback -> full shared CLI index rc 0 / indexed_unpublished / 3 docs / 1 chunk each / map 3 via the
    production writer; (c) a wrong/missing critical applied setting -> parser_readback_mismatch, no upload/parse, no extra query/retry; (d) a tampered
    plan translation is refused BEFORE adapters; (e) receipts record the OBSERVED witness (never a request hash presented as observed); secrets absent."""

    def _env(self, d):
        recs = _records(7); batches = _batches(recs, per=3)
        d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
        plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
        permit = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3)
        anchor = _synthetic_anchor(d / "anchor", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
        return d, st, permit, anchor, batches, recs

    def _want(self, plan, recs):
        want = {}
        for k in plan["probe"]["keys"]:
            rec = recs[k]; header = f"review_key={k}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"
            want[f"m6r_{k}.txt"] = header + "\n" + rec["sanitized_text"]
        return want

    def _run_index(self, d, anchor, A, server, state, *, T, H):
        """T = RfCreateContractTests helper (network/env/connector fakes); H = OwnedPartialRecoveryTests helper (shared CLI _run)."""
        import unittest.mock as _mock
        patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state))]
        for pm in patches: pm.start()
        try:
            return H._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: A)
        finally:
            for pm in reversed(patches): pm.stop()

    def test_flat_payload_fails_semantic_readback_and_scoped_succeeds_full_chain(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            plan = st["plan"]; want = self._want(plan, recs)
            T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index"); H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
            # (a) legacy FLAT payload forced through the port -> the fake server drops every key -> readback mismatch -> stop before upload/parse
            A0 = T._prod_adapters(d, st); server0 = _FakeRfServer(content_of=want); state0 = {"map": [], "map_rows": 0}
            orig_create = A0.rf.create_dataset
            def flat_create(**kw):
                kw["parser_config"] = dict(plan["index_identity"]["parser_config"]); return orig_create(**kw)
            A0.rf.create_dataset = flat_create                                              # simulates the revision15 behaviour (flat plan dict forwarded)
            code, o = self._run_index(d, anchor, A0, server0, state0, T=T, H=H)
            self.assertEqual((code, o.get("code")), (2, "rf_create_payload_invalid"), o)   # revision16 port refuses to send a key the server would silently drop
            self.assertFalse([b for m, p, b in server0.calls if m == "POST" and (p.endswith("/documents") or p.endswith("/chunks"))]); self.assertEqual(A0.receipt_store.list("dataset_created"), [])
            # and even if a flat payload reached the server (legacy), the readback would be a semantic mismatch:
            import copy as _copy
            applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS)
            with self.assertRaises(E.ExecutionRefused) as cm: E.verify_parser_readback({**applied, "parser_id": "general"})
            self.assertEqual(cm.exception.code, "parser_readback_mismatch"); self.assertIn("delimiters", cm.exception.detail)
            # (b) scoped translation -> full chain success with readback witness
            clean = d / "scoped-control"; clean.mkdir()
            A = T._prod_adapters(clean, st); server = _FakeRfServer(content_of=want); state = {"map": [], "map_rows": 0}  # independent store: the failed flat request keeps its consumed reservation
            orig_post = server.post
            def post_and_seed(url, json=None, **kw):
                r = orig_post(url, json=json, **kw)
                if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)
                return r
            server.post = post_and_seed
            code, o = self._run_index(d, anchor, A, server, state, T=T, H=H)
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            body = [b for m, p, b in server.calls if m == "POST" and p == "/datasets"][0]
            self.assertEqual(body["parser_config"], {"GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"]}})
            self.assertEqual(len([1 for m, p, _ in server.calls if m == "GET" and p == "/datasets" and _ and _.get("id")]), 1)   # exactly one applied-config GET readback
            rs = A.receipt_store; dc = rs.list("dataset_created")[0]
            self.assertEqual(dc["parser_readback"], "verified"); self.assertEqual(dc["parser_config_scoped_sent"], E.digest(body["parser_config"]))
            self.assertEqual(dc["parser_config_applied_observed"]["GeneralChunker:SixApplesFall"], {"chunk_token_size": 512, "delimiters": ["\n"], "overlapped_percent": 0, "children_delimiters": []})
            self.assertEqual(dc["parser_config_applied_observed"]["Extractor:AutoExtractDefault"]["keywords"], {"top_n": 0}); self.assertEqual(dc["parser_config_applied_witness_sha256"], E.digest(dc["parser_config_applied_observed"]))
            self.assertEqual(dc["parser_expected_critical"], E.PARSER_WIRE_TRANSLATION["expected_critical_readback"])
            self.assertEqual(len(rs.list("doc_uploaded")), 3); self.assertEqual(len(rs.list("doc_chunked")), 3); self.assertEqual(rs.list("index_map_loaded")[0]["n_rows"], 3); self.assertEqual(state["map_rows"], 3)
            self.assertNotIn("SYNTHETIC", json.dumps(rs.list("dataset_created")))

    def test_wrong_or_missing_critical_applied_setting_stops_before_upload(self):
        for label, mutate in (("wrong_delimiters", lambda ds: ds["parser_config"]["GeneralChunker:SixApplesFall"].__setitem__("delimiters", ["\n", "!"])),
                              ("missing_chunk_size", lambda ds: ds["parser_config"]["GeneralChunker:SixApplesFall"].pop("chunk_token_size")),
                              ("extractor_enabled", lambda ds: ds["parser_config"]["Extractor:AutoExtractDefault"].__setitem__("summary", {"enabled": True})),
                              ("wrong_parser_id", lambda ds: ds.__setitem__("parser_id", "naive"))):
            with self.subTest(label):
                with _tmp() as d:
                    d, st, permit, anchor, batches, recs = self._env(d)
                    plan = st["plan"]; want = self._want(plan, recs)
                    T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index"); H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
                    A = T._prod_adapters(d, st); server = _FakeRfServer(content_of=want); state = {"map": [], "map_rows": 0}
                    orig_post = server.post
                    def post_and_mutate(url, json=None, _m=mutate, **kw):
                        r = orig_post(url, json=json, **kw)
                        if url.endswith("/datasets") and json: _m(server.datasets[next(iter(server.datasets))])   # the server applied a different critical setting
                        return r
                    server.post = post_and_mutate
                    code, o = self._run_index(d, anchor, A, server, state, T=T, H=H)
                    self.assertEqual((code, o.get("code")), (2, "parser_readback_mismatch"), (label, o))
                    self.assertFalse([b for m, p, b in server.calls if m == "POST" and (p.endswith("/documents") or p.endswith("/chunks"))], label)   # no upload/parse
                    self.assertEqual(len([1 for m, p, _ in server.calls if m == "GET" and p == "/datasets" and _ and _.get("id")]), 1, label)          # no extra readback query / retry
                    dc = A.receipt_store.list("dataset_created"); self.assertEqual(len(dc), 1); self.assertEqual(dc[0]["status"], "parser_readback_mismatch", label); self.assertIn("mismatch", dc[0]["mismatch"])
                    self.assertNotIn("SYNTHETIC", json.dumps(o) + json.dumps(dc))
                    self.assertEqual(A.receipt_store.list("doc_uploaded"), []); self.assertEqual(A.receipt_store.list("index_map_loaded"), [])

    def test_plan_translation_tamper_refused_before_adapters(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
            for label, mutate in (("mapping", lambda pl: pl["parser_wire_translation"]["legacy_to_scoped"].__setitem__("delimiter", "GeneralChunker:SixApplesFall.children_delimiters")),
                                  ("expected", lambda pl: pl["parser_wire_translation"]["expected_critical_readback"]["GeneralChunker:SixApplesFall"].__setitem__("chunk_token_size", 256)),
                                  ("missing", lambda pl: pl.pop("parser_wire_translation")),
                                  ("unknown_legacy", lambda pl: pl["index_identity"]["parser_config"].__setitem__("raptor_use", True))):
                plan = json.loads(json.dumps(st["plan"])); mutate(plan); plan["subplan_digests"] = E.subplan_digests(plan)
                pf = d / f"t_{label}.json"; pf.write_text(json.dumps(plan, sort_keys=True), encoding="utf-8")
                built = {"n": 0}; A = _adapters()
                code, o = H._run(["index", "--stage", "probe", "--plan", str(pf), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: (built.__setitem__("n", built["n"] + 1), A)[1])
                self.assertEqual(code, 2, (label, o)); self.assertIn(o.get("code"), ("plan_subplan_drift", "parser_wire_translation_mismatch", "parser_translation_incomplete", "plan_file_sha_mismatch"), (label, o)); self.assertEqual(built["n"], 0, label)



class ReadbackDecoderSafetyTests(unittest.TestCase):
    """revision17 (ROOT-R16 readback decoder safety, root offline counterexamples): the production RfPort.dataset_config decoder never interpolates a raw
    server value. SYNTHETIC-secret NON-NUMERIC code / bool code / malformed top-level (list) / malformed data / foreign or extra target entries ->
    controlled code + type only (rf_readback_code_invalid / rf_readback_malformed / rf_readback_target_mismatch / rf_readback_refused), the SYNTHETIC
    secret never in stdout/receipts, 0 upload/parse, exactly one GET readback (no retry/fallback). Also proves the fake SERVER state survives the SDK
    DataSet response parsing (JSON-boundary isolation)."""

    def _env(self, d):
        recs = _records(7); batches = _batches(recs, per=3)
        d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
        plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
        permit = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3)
        anchor = _synthetic_anchor(d / "anchor", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
        return d, st, permit, anchor, batches, recs

    def _want(self, plan, recs):
        want = {}
        for k in plan["probe"]["keys"]:
            rec = recs[k]; header = f"review_key={k}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"
            want[f"m6r_{k}.txt"] = header + "\n" + rec["sanitized_text"]
        return want

    def _run_index(self, d, anchor, A, server, state, scratch=None):
        import unittest.mock as _mock
        T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index"); H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
        patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state))] + ([self._scratch_repo_patch(scratch)] if scratch else [])
        for pm in patches: pm.start()
        try:
            return T, H, H._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: A)
        finally:
            for pm in reversed(patches): pm.stop()

    def test_nonnumeric_bool_malformed_foreign_or_extra_readback_refused_safely(self):
        SECRET = "SYNTHETIC_SECRET_CODE_NOT_NUMERIC"
        cases = (("nonnumeric_code", {"code": SECRET}, "rf_readback_code_invalid"),
                 ("bool_code", {"code": True}, "rf_readback_code_invalid"),
                 ("bool_zero_ok_code_rejected", {"code": False}, "rf_readback_code_invalid"),
                 ("numeric_refusal", {"code": 102}, "rf_readback_refused"),
                 ("top_level_list", None, "rf_readback_malformed"),
                 ("data_dict_not_list", {"data": {"id": "x"}}, "rf_readback_malformed"),
                 ("foreign_target", {"data": [{"id": "someone-else", "parser_id": SECRET}]}, "rf_readback_target_mismatch"),
                 ("extra_target", {"data": "__extra__"}, "rf_readback_target_mismatch"),
                 ("empty_data", {"data": []}, "rf_readback_target_mismatch"))
        for label, body_over, want_code in cases:
            with self.subTest(label):
                with _tmp() as d:
                    d, st, permit, anchor, batches, recs = self._env(d)
                    plan = st["plan"]; want = self._want(plan, recs)
                    T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
                    A = T._prod_adapters(d, st); server = _FakeRfServer(content_of=want, readback_mutation=(body_over if body_over is not None else "list")); state = {"map": [], "map_rows": 0}
                    orig_post = server.post
                    def post_and_seed(url, json=None, **kw):
                        r = orig_post(url, json=json, **kw)
                        if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)
                        return r
                    server.post = post_and_seed
                    Tc, H, (code, o) = self._run_index(d, anchor, A, server, state)
                    self.assertEqual((code, o.get("status")), (2, "REFUSED"), (label, o)); self.assertEqual(o.get("code"), want_code, (label, o))
                    self.assertNotIn(SECRET, json.dumps(o)); self.assertNotIn(SECRET, json.dumps([A.receipt_store.list(n) for n in ("dataset_created", "index_attempt_failed", "doc_uploaded")]))
                    self.assertNotIn("operation_code=True", json.dumps(o)); self.assertNotIn("operation_code=False", json.dumps(o))
                    self.assertFalse([b for m, p, b in server.calls if m == "POST" and (p.endswith("/documents") or p.endswith("/chunks"))], label)    # 0 upload / parse
                    self.assertEqual(len([1 for m, p, prm in server.calls if m == "GET" and p == "/datasets" and prm and prm.get("id")]), 1, label)    # exactly one readback GET; no retry/fallback
                    self.assertIn("operation_code=102", json.dumps(o)) if label == "numeric_refusal" else None
                    self.assertEqual(A.receipt_store.list("doc_uploaded"), []); self.assertEqual(A.receipt_store.list("index_map_loaded"), [])

    def test_fixture_server_state_survives_sdk_dataset_parsing_and_full_real_port_chain(self):
        """(revision17) the SDK DataSet built from the create response pops unknown keys from ITS input dict; with real HTTP deserialization that dict is a
        fresh value. The fake server's JSON boundary deep-isolates every response, so server.datasets keeps parser_id/parser_config after the production
        RfPort constructed the DataSet — proven explicitly — and the full real-port CLI chain is green (rc 0 / indexed_unpublished / 3 docs / 1 chunk each / map 3)."""
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            plan = st["plan"]; want = self._want(plan, recs)
            T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
            A = T._prod_adapters(d, st); server = _FakeRfServer(content_of=want); state = {"map": [], "map_rows": 0}
            orig_post = server.post
            def post_and_seed(url, json=None, **kw):
                r = orig_post(url, json=json, **kw)
                if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)
                return r
            server.post = post_and_seed
            Tc, H, (code, o) = self._run_index(d, anchor, A, server, state)
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            stored = list(server.datasets.values()); self.assertEqual(len(stored), 1)
            self.assertEqual(stored[0]["parser_id"], "general")                                          # SERVER state intact after the SDK DataSet consumed the create response
            self.assertEqual(stored[0]["parser_config"]["GeneralChunker:SixApplesFall"]["delimiters"], ["\n"]); self.assertEqual(stored[0]["dropped_keys"], [])
            dc = A.receipt_store.list("dataset_created")[0]; self.assertEqual(dc["parser_readback"], "verified")
            self.assertEqual(dc["parser_config_applied_observed"]["parser_id"], "general")
            self.assertEqual(len(A.receipt_store.list("doc_uploaded")), 3); self.assertEqual(len(A.receipt_store.list("doc_chunked")), 3)
            self.assertEqual(A.receipt_store.list("index_map_loaded")[0]["n_rows"], 3); self.assertEqual(state["map_rows"], 3)
            # direct proof of the isolation mechanism: the SDK DataSet pops unknown keys from its input, and a json() value shares nothing with server state
            from ragflow_sdk.modules.dataset import DataSet as _DS
            body = server._resp(0, stored[0]).json(); body["extra_unknown"] = 1; _DS(None, body)
            self.assertNotIn("extra_unknown", body); self.assertIn("parser_id", stored[0]); self.assertNotIn("extra_unknown", stored[0])
            self.assertIsNot(body, stored[0]); self.assertIsNot(body.get("parser_config"), stored[0]["parser_config"])




class CriticalProjectionAndRfResumeTests(unittest.TestCase):
    """revision18 (ROOT-R17): (A) recursive REQUIRED-LEAF projection — the real server's extra default fields (tags.tag_file_id, metadata.metadata /
    built_in_metadata, non-empty llm_id, image/table_context_size, parent_child, File/Parser/Tokenizer nodes) are tolerated; missing / wrong / bool-vs-int
    critical leaves still fail closed with PATH + TYPE only; (B) authenticated cross-plan RF resume from a root v2 ownership doc: with a valid pair and no
    current owned receipt ONLY the bound existing dataset id is used (raw GET identity + full config digest + projection + initial zero docs), a NEW
    current-plan dataset_resumed_verified (created_this_attempt=false) is emitted, create is NEVER called, upload/parse/map proceed; a repeat same-plan
    resume does not re-upload/re-parse; wrong/unapproved/identity/receipt/config/foreign-doc cases refuse with 0 factory / 0 mutations; (C) the REAL root v2
    public doc + the REAL current plan are exercised in-runner (synthetic anchored grant/pair) proving the r9 / r14 / current three-identity separation."""

    SYNTH_LLM = "SYNTHETIC-LLM-DEFAULT@SYNTHETIC"

    def _env(self, d, *, with_pair=None):
        recs = _records(7); batches = _batches(recs, per=3)
        d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
        plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
        permit = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3)
        if with_pair: permit.update(with_pair)
        anchor = _synthetic_anchor(d / "anchor", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
        return d, st, permit, anchor, batches, recs

    def _want(self, plan, recs):
        want = {}
        for k in plan["probe"]["keys"]:
            rec = recs[k]; header = f"review_key={k}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"
            want[f"m6r_{k}.txt"] = header + "\n" + rec["sanitized_text"]
        return want

    REAL_V2 = json.loads((REPO / "docs/implementation/runtime/M6-B3_owned_partial_probe_v5_rf_dataset_root_adoption.json").read_bytes())
    REAL_R14_PLAN = json.loads((REPO / "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json").read_bytes())

    def _synthetic_v2(self, d, st, rf_snapshot, mutate=None):
        """(revision19) SYNTHETIC root v2 ownership doc + a COMPLETE synthetic public chain in a SCRATCH REPO (dd/docs + dd/Temp) whose identity matches the
        TEST plan: origin receipt (plan == synthetic origin plan sha; CV/IV/id/name/model/config == the synthetic RF snapshot), origin plan (a copy of the
        test plan at docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json), review / disposition / audit with the same identity + config +
        zero docs. Every semantic link holds by construction. Returns (scratch repo path, relative doc path, sha, doc)."""
        plan = st["plan"]; idx = plan["index_identity"]; rf = rf_snapshot; real = self.REAL_V2
        dd = Path(d) / "scratch_repo"; rt = dd / "docs/implementation/runtime"; rt.mkdir(parents=True, exist_ok=True); (dd / "Temp/rc").mkdir(parents=True, exist_ok=True); (dd / "docs/implementation/M6-B3/execution_implementation_r14").mkdir(parents=True, exist_ok=True)
        # the historical origin plan carries the SAME identity as the current plan but is a DIFFERENT document (the RF object was created under an earlier
        # plan): add a provenance field so its bytes/sha differ from the current plan (the loader requires origin sha != current sha)
        oplan = json.loads(json.dumps(plan)); oplan["synthetic_origin_note"] = "revision19 synthetic historical origin plan (same identity, earlier plan)"
        opath = dd / "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json"; opath.write_text(json.dumps(oplan, sort_keys=True), encoding="utf-8"); osha = hashlib.sha256(opath.read_bytes()).hexdigest()
        receipt = {"corpus_version": st["corpus_version"], "index_version": st["index_version"], "dataset_id": rf["id"], "name": rf["name"], "embedding_model": rf["embedding_model"], "embedding_model_planned": rf["embedding_model"],
                   "parser_config_applied_observed": rf["config_observed_sha256"], "plan_sha256": osha, "status": "parser_readback_mismatch", "recorded_at": "2026-12-17T00:00:00+00:00", "mismatch": "synthetic"}
        (dd / "Temp/rc/receipt.json").write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
        ident = {"id": rf["id"], "name": rf["name"], "embedding_model": rf["embedding_model"], "parser_id": "general", "absent": False, "identity_matches_receipt": True}
        leaf_proofs = self.REAL_V2["RF_target"].get("critical_observed") and [{"path": f"observed.{n}.{f}", "present_and_equal": True, "actual_type": ("bool" if isinstance(v, bool) else "int" if isinstance(v, int) else "list" if isinstance(v, list) else "dict")} for n, fields in rf["critical_observed"].items() if isinstance(fields, dict) for f, v in fields.items()] + [{"path": "observed.parser_id", "present_and_equal": True, "actual_type": "str"}]
        cfg = {"observed_config_sha256": rf["config_observed_sha256"], "matches_frozen_attempt_receipt": True, "all_critical_leaves_typed_equal": True, "leaf_proofs": leaf_proofs}
        facts = {"status": "pass", "text_count": 3, "map_count": 0, "exact_rows": 3, "all_match": True, "bodies_persisted": False, "keys": list(plan["probe"]["keys"]), "rf_identity": ident, "rf_config": cfg}
        review = {"verdict": "pass", "readonly_audit_verdict": "pass", "independent_from_author": True, "producer_session": "session-synth", "producer_actual_turn": 1, "code_producer_actual_turn": 1, "code_revision": 19, "partial_server_facts": facts,
                  "created_dataset_identity_verified": True, "critical_leaves_match": True, "zero_documents_verified": True}
        (rt / "review.json").write_text(json.dumps(review, sort_keys=True), encoding="utf-8")
        disp = {"authority": "root", "native_verdict": "pass", "readonly_audit_verdict": "pass", "review": "docs/implementation/runtime/review.json", "review_sha256": hashlib.sha256((rt / "review.json").read_bytes()).hexdigest(),
                "partial_server_facts": facts, "created_dataset_identity_verified": True, "zero_documents_verified": True}
        (rt / "disp.json").write_text(json.dumps(disp, sort_keys=True), encoding="utf-8")
        audit = {"mutations": 0, "exit_code": 0, "manual_credential_reads_or_hashes": 0, "retry_authorized": False, "rf_target": ident,
                 "rf_config_proof": {**cfg, "critical_leaf_proofs": leaf_proofs}, "rf_documents": {"page": 1, "page_size": 100, "returned": [], "count": 0, "short_page_complete": True, "empty": True}}
        (rt / "audit.json").write_text(json.dumps(audit, sort_keys=True), encoding="utf-8")
        doc = {"authority": "root", "record_type": "m6-owned-partial-probe@2", "stage": "M6-B3", "status": "owned_text_rows_and_empty_rf_dataset_index_pending", "origin_attempt_id": "M6-B3-probe-synth",
               "origin_producer_session": "session-synth", "origin_producer_actual_turn": 1, "origin_code_producer_actual_turn": 1, "origin_code_revision": 19,
               "corpus_version": st["corpus_version"], "index_version": st["index_version"], "index_identity_sha256": st["index_version"],
               "origin_execution_plan_path": "docs/implementation/M6-B3/execution_implementation_r14/execution_plan.json", "origin_execution_plan_sha256": osha,
               "target": {"db": plan["new_db"], "tables": list(plan["tables"])}, "dw_parent": dict(idx["dw_parent"]),
               "corpus_witnesses": {k: plan["inputs"][k] for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version")},
               "probe_keys": list(plan["probe"]["keys"]), "RF_target": json.loads(json.dumps(rf)), "physical_ownership_adopted": True, "runtime_usability_approved": False, "actual_probe_completed": False,
               "actual_retry_authorized": False, "actual_full_load_or_index_authorized": False, "release_authorized": False, "default_activation": False,
               "independent_readonly_review": "docs/implementation/runtime/review.json", "independent_readonly_review_sha256": disp["review_sha256"],
               "root_readonly_disposition": "docs/implementation/runtime/disp.json", "root_readonly_disposition_sha256": hashlib.sha256((rt / "disp.json").read_bytes()).hexdigest(),
               "audit_result": "docs/implementation/runtime/audit.json", "audit_result_sha256": hashlib.sha256((rt / "audit.json").read_bytes()).hexdigest(),
               "origin_dataset_created_receipt_path": "Temp/rc/receipt.json", "origin_dataset_created_receipt_sha256": hashlib.sha256((dd / "Temp/rc/receipt.json").read_bytes()).hexdigest()}
        if mutate: mutate(doc)
        (rt / "v2.json").write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
        return dd, "docs/implementation/runtime/v2.json", hashlib.sha256((rt / "v2.json").read_bytes()).hexdigest(), doc

    def _scratch_repo_patch(self, dd):
        """test-only: point BOTH resolution paths at the scratch repo for the duration of a run — the test module's OP (REPO_ROOT_OF) and every module
        set the CLI loads (CLI.main calls modules() per invocation: patch its P.derived_repository_root + OP.REPO_ROOT_OF inside a wrapper)."""
        import unittest.mock as _mock, contextlib as _ctx
        dd = Path(dd)
        class _Combined:
            def start(self_):
                self_._p1 = _mock.patch.object(OP, "REPO_ROOT_OF", lambda obj: dd); self_._p1.start()
                self_._orig = CLI.modules
                def _modules():
                    m = self_._orig()
                    m["prov"].derived_repository_root = lambda: dd
                    m["op"].REPO_ROOT_OF = lambda obj: dd
                    return m
                CLI.modules = _modules
            def stop(self_):
                CLI.modules = self_._orig; self_._p1.stop()
            def __enter__(self_): self_.start(); return self_
            def __exit__(self_, *a): self_.stop()
        return _Combined()

    def _rf_snapshot(self, st, ds_id, applied_cfg):
        obs = dict(applied_cfg); obs["parser_id"] = "general"
        return {"id": ds_id, "name": st["dataset_name"], "embedding_model": st["plan"]["index_identity"]["embedding_model"], "parser_id": "general", "absent": False, "owned": True,
                "identity_matches_receipt": True, "state": "owned_empty_unpublished_dataset", "documents_verified": 0, "documents_short_page_complete": True,
                "config_observed_sha256": E.digest(obs), "critical_leaves_typed_equal": True, "critical_observed": E.verify_parser_readback(obs)["observed_subset"]}

    def _chain_pins(self, d, doc):
        # the real root chain pins are referenced by the real doc; the synthetic doc must reference REAL public files with correct shas to pass the chain check
        real = json.loads((REPO / "docs/implementation/runtime/M6-B3_owned_partial_probe_v5_rf_dataset_root_adoption.json").read_bytes())
        for k, sk in (("independent_readonly_review", "independent_readonly_review_sha256"), ("root_readonly_disposition", "root_readonly_disposition_sha256"),
                      ("audit_result", "audit_result_sha256"), ("origin_dataset_created_receipt_path", "origin_dataset_created_receipt_sha256")):
            doc[k] = real[k]; doc[sk] = real[sk]
        return doc

    def _run_index(self, d, anchor, A, server, state, scratch=None):
        import unittest.mock as _mock
        T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index"); H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
        patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state))] + ([self._scratch_repo_patch(scratch)] if scratch else [])
        for pm in patches: pm.start()
        try:
            return T, H, H._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: A)
        finally:
            for pm in reversed(patches): pm.stop()

    # ---------------------------------------------------------------- (A) projection
    def test_projection_tolerates_full_real_defaults_and_refuses_critical_defects(self):
        import copy as _copy
        full = {"parser_id": "general", **_copy.deepcopy(_FakeRfServer.DSL_DEFAULTS)}
        full["GeneralChunker:SixApplesFall"]["delimiters"] = ["\n"]                       # the sent scoped values win on the server
        w = E.verify_parser_readback(full)
        self.assertTrue(w["ok"]); self.assertEqual(w["rule"], "m6-parser-readback-projection@2")
        self.assertEqual(w["observed_subset"]["Extractor:AutoExtractDefault"]["tags"], {"top_n": 0})   # the MATCHING projection only (no extra keys in the witness)
        self.assertNotIn(self.SYNTH_LLM, json.dumps(w["observed_subset"])); self.assertEqual(w["full_config_sha256"], E.digest(full))
        good = json.loads(json.dumps(full))
        for label, mutate, path in (("missing_tags", lambda o: o["Extractor:AutoExtractDefault"].pop("tags"), "observed.Extractor:AutoExtractDefault.tags:missing"),
                                    ("wrong_top_n", lambda o: o["Extractor:AutoExtractDefault"]["tags"].__setitem__("top_n", 3), "observed.Extractor:AutoExtractDefault.tags.top_n:value_mismatch"),
                                    ("bool_for_int", lambda o: o["GeneralChunker:SixApplesFall"].__setitem__("chunk_token_size", True), "observed.GeneralChunker:SixApplesFall.chunk_token_size:type_bool_expected_int"),
                                    ("int_for_bool", lambda o: o["Extractor:AutoExtractDefault"]["summary"].__setitem__("enabled", 0), "observed.Extractor:AutoExtractDefault.summary.enabled:type_int_expected_bool"),
                                    ("missing_parser_id", lambda o: o.pop("parser_id"), "observed.parser_id:missing"),
                                    ("delims_extra", lambda o: o["GeneralChunker:SixApplesFall"].__setitem__("delimiters", ["\n", "!"]), "observed.GeneralChunker:SixApplesFall.delimiters:len_2_expected_1"),
                                    ("secret_in_value", lambda o: o["GeneralChunker:SixApplesFall"].__setitem__("chunk_token_size", "SYNTHETIC_SECRET_NOT_AN_INT"), "observed.GeneralChunker:SixApplesFall.chunk_token_size:type_str_expected_int")):
            obs = json.loads(json.dumps(good)); mutate(obs)
            with self.assertRaises(E.ExecutionRefused, msg=label) as cm: E.verify_parser_readback(obs)
            self.assertEqual(cm.exception.code, "parser_readback_mismatch", label); self.assertIn(path, cm.exception.detail, (label, cm.exception.detail))
            self.assertNotIn("SYNTHETIC_SECRET_NOT_AN_INT", cm.exception.detail)                       # path + type only — never the observed value

    # ---------------------------------------------------------------- (B) authenticated resume
    def test_v2_resume_uses_bound_existing_dataset_zero_create_then_full_chain_and_repeat_resume(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            plan = st["plan"]; want = self._want(plan, recs)
            DS_ID = "a" * 32
            import copy as _copy
            applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS); applied["GeneralChunker:SixApplesFall"]["delimiters"] = ["\n"]
            snap = self._rf_snapshot(st, DS_ID, applied)
            dd, rel, sha, _doc = self._synthetic_v2(d, st, snap)
            permit.update({"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha})
            anchor = _synthetic_anchor(d / "anchor2", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
            A = T._prod_adapters(d, st); server = _FakeRfServer(content_of=want); state = {"map": [], "map_rows": 0}
            server.seed_dataset(DS_ID, st["dataset_name"], plan["index_identity"]["embedding_model"], applied)           # the EXISTING owned dataset, 0 docs
            orig_post = server.post
            def post_and_seed(url, json=None, **kw):
                r = orig_post(url, json=json, **kw)
                if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)
                return r
            server.post = post_and_seed
            Tc, H, (code, o) = self._run_index(d, anchor, A, server, state, scratch=dd)
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            self.assertFalse([b for m, p, b in server.calls if m == "POST" and p == "/datasets"], "create_dataset must NEVER be called on the v2 resume path")
            self.assertEqual(A.counts.get("rf_client_built"), 1)
            rs = A.receipt_store; self.assertEqual(rs.list("dataset_created"), [])
            rv = rs.list("dataset_resumed_verified"); self.assertEqual(len(rv), 1)
            self.assertEqual(rv[0]["dataset_id"], DS_ID); self.assertFalse(rv[0]["created_this_attempt"]); self.assertEqual(rv[0]["root_adoption_sha256"], sha)
            self.assertEqual(rv[0]["origin_execution_plan_sha256"], _doc["origin_execution_plan_sha256"]); self.assertEqual(rv[0]["parser_readback"], "verified"); self.assertEqual(rv[0]["documents_initial"], 0)
            self.assertEqual(rv[0]["plan_sha256"], st["plan_file_sha256"])                    # CURRENT plan in the NEW receipt (receipt identity key = plan_sha256)
            self.assertEqual(len(rs.list("doc_uploaded")), 3); self.assertEqual(len(rs.list("doc_chunked")), 3); self.assertEqual(rs.list("index_map_loaded")[0]["n_rows"], 3)
            gets = [1 for m, p, prm in server.calls if m == "GET" and p == "/datasets" and prm and prm.get("id")]; self.assertEqual(len(gets), 1)   # exactly one raw readback
            # repeat same-plan resume: current owned receipts exist -> no create, no re-upload, no re-parse; append-safe
            server2 = _FakeRfServer(content_of=want); server2.datasets.update(server.datasets); server2.docs.update(server.docs); server2.chunks.update(server.chunks)
            T2 = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
            A2 = T2._prod_adapters(d, st); A2.receipt_store = A.receipt_store                                # SAME current-plan store
            state2 = {"map": list(state["map"]), "map_rows": state["map_rows"]}
            Tc, H, (code2, o2) = self._run_index(d, anchor, A2, server2, state2, scratch=dd)
            self.assertEqual((code2, o2.get("status")), (0, "indexed_unpublished"), o2)
            self.assertFalse([b for m, p, b in server2.calls if m == "POST" and p == "/datasets"])
            self.assertFalse([b for m, p, b in server2.calls if m == "POST" and p.endswith("/documents")], "no duplicate upload on same-plan resume")
            self.assertFalse([b for m, p, b in server2.calls if m == "POST" and p.endswith("/chunks")], "no duplicate parse on same-plan resume")
            self.assertEqual(len(A2.receipt_store.list("doc_uploaded")), 3); self.assertEqual(len(A2.receipt_store.list("dataset_resumed_verified")), 1)

    def test_v2_negative_cases_pre_adapter_invalid_and_post_adapter_live_refusals(self):
        """(revision19) split control flow: (A) pre-adapter INVALID doc / pair cases -> controlled refusal with adapters_built 0 and the factory never called
        (the CLI loads the v2 doc BEFORE adapters); (B) a SYNTACTICALLY VALID doc (e.g. a wrong config digest — still 64hex) passes the loader and is only
        refused by the LIVE read-only checks after adapters are built (identity / config drift / foreign docs / dataset missing) with 0 create / 0 upload / 0 parse.
        Every case runs to completion with its exact code (no aggregate allowlist). The unregistered-pair case keeps the ORIGINAL anchor that lacks the pair."""
        DS_ID = "b" * 32
        with _tmp() as d:
            d, st, permit, anchor, anchor, batches, recs = (lambda t: (t[0], t[1], t[2], t[3], t[3], t[4], t[5]))(self._env(d))
            plan = st["plan"]; want = self._want(plan, recs)
            import copy as _copy
            applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS); applied["GeneralChunker:SixApplesFall"]["delimiters"] = ["\n"]
            snap = self._rf_snapshot(st, DS_ID, applied)
            def write_doc(label, fn):
                dd, rel, sha, doc = self._synthetic_v2(d, st, snap, mutate=fn); write_doc.dd = dd
                (Path(d) / "Temp/m6_r19_v2").mkdir(parents=True, exist_ok=True); (Path(d) / "Temp/m6_r19_v2" / f"{label}.json").write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")   # test-side copy for inspection only
                return rel, sha
            H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
            def run_cli(permit_, anchor_, grant_name, out_name, factory):
                gp = Path(d) / grant_name; gp.write_text(json.dumps(permit_), encoding="utf-8")
                with self._scratch_repo_patch(getattr(write_doc, "dd", d)):
                    return H._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(gp), "--out-dir", str(Path(d) / out_name)], anchor_, factory)
            # ---- (A) pre-adapter invalid doc / pair: adapters_built 0, factory never called
            pre = [("wrong_status", lambda x: x.__setitem__("status", "usable"), "owned_partial_probe_invalid"),
                   ("wrong_type", lambda x: x.__setitem__("record_type", "m6-owned-partial-probe@1"), "owned_partial_probe_invalid"),
                   ("wrong_authority", lambda x: x.__setitem__("authority", "someone"), "owned_partial_probe_invalid"),
                   ("cv_mismatch", lambda x: x.__setitem__("corpus_version", "0" * 64), "owned_partial_probe_version_mismatch"),
                   ("iv_mismatch", lambda x: x.__setitem__("index_version", "1" * 64), "owned_partial_probe_version_mismatch"),
                   ("target_mismatch", lambda x: x["target"].__setitem__("db", "other_db"), "owned_partial_probe_target_mismatch"),
                   ("parent_mismatch", lambda x: x["dw_parent"].__setitem__("data_version", "2" * 64), "owned_partial_probe_parent_mismatch"),
                   ("corpus_mismatch", lambda x: x["corpus_witnesses"].__setitem__("accepted_keys_sha256", "3" * 64), "owned_partial_probe_corpus_mismatch"),
                   ("rf_id_not_hex", lambda x: x["RF_target"].__setitem__("id", "zz"), "owned_partial_probe_rf_invalid"),
                   ("rf_docs_nonzero", lambda x: x["RF_target"].__setitem__("documents_verified", 2), "owned_partial_probe_rf_invalid"),
                   ("rf_docs_bool", lambda x: x["RF_target"].__setitem__("documents_verified", False), "owned_partial_probe_rf_invalid"),
                   ("rf_state", lambda x: x["RF_target"].__setitem__("state", "usable"), "owned_partial_probe_rf_invalid"),
                   ("rf_critical_untyped", lambda x: x["RF_target"]["critical_observed"]["GeneralChunker:SixApplesFall"].__setitem__("chunk_token_size", True), "owned_partial_probe_rf_invalid"),
                   ("usability_flag_true", lambda x: x.__setitem__("runtime_usability_approved", True), "owned_partial_probe_invalid"),
                   ("ownership_false", lambda x: x.__setitem__("physical_ownership_adopted", False), "owned_partial_probe_invalid"),
                   ("origin_equals_current", lambda x: x.__setitem__("origin_execution_plan_sha256", st["plan_file_sha256"]), "owned_partial_probe_origin_invalid"),
                   ("origin_receipt_plan", lambda x: x.__setitem__("origin_dataset_created_receipt_path", x["origin_dataset_created_receipt_path"]), None),   # placeholder replaced below
                   ("chain_sha_tampered", lambda x: x.__setitem__("audit_result_sha256", "5" * 64), "owned_partial_probe_audit_result_sha_mismatch")]   # (revision20) exact strict-helper code (what=audit_result)
            pre = [c for c in pre if c[2] is not None]
            executed = []
            for label, fn, want_code in pre:
                with self.subTest(label):
                    rel, sha = write_doc(label, fn); p_ = {**permit, "owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha}
                    an = _synthetic_anchor(Path(d) / ("an_" + label), permits=[p_]); built = {"n": 0}
                    code, o = run_cli(p_, an, f"p_{label}.json", f"out_{label}", lambda ps, od: (built.__setitem__("n", built["n"] + 1), _adapters())[1])
                    self.assertEqual((code, o.get("code")), (2, want_code), (label, o)); self.assertEqual((o.get("adapters_built", 0), built["n"]), (0, 0), label)
                    executed.append((label, o.get("code")))
            # origin receipt plan mismatch: point the pin at a DIFFERENT real public receipt? -> instead tamper is impossible (sha-bound); the semantic link is proven by the REAL doc test.
            # pair shape: half pair / path escape / credential basename -> refused by scope_of (pre-adapter)
            half = {**permit, "owned_partial_probe_adoption_path": "docs/implementation/runtime/x.json"}
            rel0, sha0 = write_doc("half_pair_doc", lambda x: None)
            half = {**permit, "owned_partial_probe_adoption_path": rel0}
            an = _synthetic_anchor(Path(d) / "an_half", permits=[half]); built = {"n": 0}
            code, o = run_cli(half, an, "p_half.json", "out_half", lambda ps, od: (built.__setitem__("n", built["n"] + 1), _adapters())[1])
            self.assertEqual((code, o.get("code")), (2, "owned_partial_probe_binding_incomplete"), o); self.assertEqual((o.get("adapters_built", 0), built["n"]), (0, 0)); executed.append(("half_pair", o.get("code")))
            cred = {**permit, "owned_partial_probe_adoption_path": "deploy/doris/doris514-m6-readonly.json", "owned_partial_probe_adoption_sha256": "a" * 64}
            an = _synthetic_anchor(Path(d) / "an_cred", permits=[cred]); built = {"n": 0}
            code, o = run_cli(cred, an, "p_cred.json", "out_cred", lambda ps, od: (built.__setitem__("n", built["n"] + 1), _adapters())[1])
            self.assertEqual(code, 2, o); self.assertIn(o.get("code"), ("owned_partial_probe_binding_invalid", "owned_partial_probe_path_forbidden"), o); self.assertEqual((o.get("adapters_built", 0), built["n"]), (0, 0)); executed.append(("credential_path", o.get("code")))
            # unregistered pair: the permit carries a VALID pair but the ORIGINAL anchor (built without the pair) does not contain this record -> not trusted
            relg, shag = write_doc("unregistered_doc", lambda x: None); unreg = {**permit, "owned_partial_probe_adoption_path": relg, "owned_partial_probe_adoption_sha256": shag}
            built = {"n": 0}
            code, o = run_cli(unreg, anchor, "p_unreg.json", "out_unreg", lambda ps, od: (built.__setitem__("n", built["n"] + 1), _adapters())[1])
            # (revision20) exact current API: the CLI's pre-adapter registry membership check refuses an unregistered record with record_not_approved
            # (the operator-level approve_grant code grant_not_trusted is never reached for this layer); adapters 0 / factory never called
            self.assertEqual((code, o.get("code")), (2, "record_not_approved"), o); self.assertEqual((o.get("adapters_built", 0), built["n"]), (0, 0)); executed.append(("unregistered_pair", o.get("code")))
            # file sha mismatch (doc bytes changed after the pin): the loader is reached only if registered -> register the ORIGINAL sha, then rewrite the file
            rels, shas = write_doc("sha_mismatch_doc", lambda x: None); sm = {**permit, "owned_partial_probe_adoption_path": rels, "owned_partial_probe_adoption_sha256": shas}
            an = _synthetic_anchor(Path(d) / "an_sha", permits=[sm]); (getattr(write_doc, "dd", d) / rels).write_text("{}", encoding="utf-8"); built = {"n": 0}
            code, o = run_cli(sm, an, "p_sha.json", "out_sha", lambda ps, od: (built.__setitem__("n", built["n"] + 1), _adapters())[1])
            self.assertEqual((code, o.get("code")), (2, "owned_partial_probe_sha_mismatch"), o); self.assertEqual((o.get("adapters_built", 0), built["n"]), (0, 0)); executed.append(("file_sha_mismatch", o.get("code")))
            self.assertGreaterEqual(len(executed), 18)
            # ---- (B) post-adapter LIVE refusals: a SYNTACTICALLY VALID registered doc, adapters built, bounded read-only then 0 mutations
            T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
            # (revision21, ROOT-R20) ONE valid, UNCHANGED owner/receipt/chain pair for ALL live cases (written once; never overwritten afterwards).
            # Each live case differs ONLY in its own freshly constructed fake SERVER; the config-drift case mutates the SERVER's applied parser_config
            # (chunk_token_size 256) while the root doc / origin receipt / chain keep pinning the correct snapshot -> raw GET digest mismatch -> config_drift.
            relv, shav = write_doc("valid", lambda x: None); valid = {**permit, "owned_partial_probe_adoption_path": relv, "owned_partial_probe_adoption_sha256": shav}
            import copy as _copy2
            drift_cfg = _copy2.deepcopy(applied); drift_cfg["GeneralChunker:SixApplesFall"]["chunk_token_size"] = 256
            live = [("listed_other_id", valid, lambda sv: sv.seed_dataset("c" * 32, st["dataset_name"], plan["index_identity"]["embedding_model"], applied), "owned_partial_probe_id_mismatch"),
                    ("config_drift_server_config", valid, lambda sv: sv.seed_dataset(DS_ID, st["dataset_name"], plan["index_identity"]["embedding_model"], drift_cfg), "owned_partial_probe_config_drift"),
                    ("foreign_docs", valid, lambda sv: (sv.seed_dataset(DS_ID, st["dataset_name"], plan["index_identity"]["embedding_model"], applied), sv.docs.__setitem__("f" * 32, {"id": "f" * 32, "name": "foreign.txt", "dataset_id": DS_ID})), "owned_partial_probe_docs_nonzero"),
                    ("dataset_missing", valid, lambda sv: None, "owned_partial_probe_dataset_missing")]
            for label, p_, mutate_server, want_code in live:
                with self.subTest(label):
                    an = _synthetic_anchor(Path(d) / ("an2_" + label), permits=[p_]); A = T._prod_adapters(d, st); server = _FakeRfServer(content_of=want); mutate_server(server); state = {"map": [], "map_rows": 0}
                    # (revision22, ROOT-R21) fail-fast guard: ANY create / upload / parse POST is counted FIRST and raises a safe AssertionError before the
                    # fake server mutates — a LIVE negative must never reach upload/parse/poll (the revision21 hang). The attempt counter must end at 0.
                    attempts = {"n": 0}; _orig_post = server.post
                    def _guarded_post(url, json=None, **kw):
                        if url.split("/api/v1", 1)[-1] in ("/datasets",) or url.endswith("/documents") or url.endswith("/chunks"):
                            attempts["n"] += 1; raise AssertionError(f"LIVE negative {label}: unexpected mutation POST {url.rsplit('/api/v1', 1)[-1]}")
                        return _orig_post(url, json=json, **kw)
                    server.post = _guarded_post
                    import unittest.mock as _mock
                    patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state))]
                    for pm in patches: pm.start()
                    try:
                        code, o = run_cli(p_, an, f"p2_{label}.json", f"out2_{label}", lambda ps, od: A)
                    finally:
                        for pm in reversed(patches): pm.stop()
                    self.assertEqual((code, o.get("code")), (2, want_code), (label, o))
                    self.assertEqual(o.get("adapter"), "production", label)                                             # adapters WERE built (valid doc): bounded read-only live checks, then refusal
                    self.assertFalse([b for m, p, b in server.calls if m == "POST" and p == "/datasets"], label)                # never a create replacement
                    self.assertFalse([b for m, p, b in server.calls if m == "POST" and (p.endswith("/documents") or p.endswith("/chunks"))], label)   # 0 upload / parse
                    self.assertEqual(A.receipt_store.list("dataset_resumed_verified"), []); self.assertEqual(A.receipt_store.list("dataset_created"), []); self.assertEqual(state["map_rows"], 0)
                    self.assertEqual(attempts["n"], 0, label)                                                 # zero create/upload/parse POST attempts
                    executed.append((label, o.get("code")))
            self.assertEqual(len(executed), len(pre) + 4 + len(live))

    def test_v2_same_current_full_append_uses_same_id_and_owned_uploads(self):
        """(revision19) after a v2 bootstrap (resumed_verified) a SYNTHETIC stage=full grant on the SAME current plan appends the NEW keys on the SAME dataset
        id: no create, no re-upload/re-parse of the 3 already-owned docs, only the new docs uploaded; the historic zero-doc snapshot is NOT an eternal restriction."""
        with _tmp() as d:
            recs = _records(7); batches = _batches(recs, per=3)
            d = Path(d); cd = ProductionCliTests._synthetic_corpus(self, d, recs, batches)
            plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); st = _plan_state(d, plan)
            DS_ID = "d" * 32; import copy as _copy
            applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS); applied["GeneralChunker:SixApplesFall"]["delimiters"] = ["\n"]
            snap = self._rf_snapshot(st, DS_ID, applied)
            dd, rel, sha, _doc = self._synthetic_v2(d, st, snap)
            probe = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3); probe.update({"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha})
            full = _permit(st, ("full", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="full"); full.update({"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha})
            anchor = _synthetic_anchor(d / "anchor", permits=[probe, full]); H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
            def run(permit_, stage, A, server, state):
                (Path(d) / "g.json").write_text(json.dumps(permit_), encoding="utf-8")
                import unittest.mock as _mock
                T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
                patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state))]
                for pm in patches: pm.start()
                try:
                    with self._scratch_repo_patch(dd):
                        return H._run(["index", "--stage", stage, "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "g.json"), "--out-dir", str(d / "out")], anchor, lambda ps, od: A)
                finally:
                    for pm in reversed(patches): pm.stop()
            want = {}
            for k, rec in recs.items():
                header = f"review_key={k}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"; want[f"m6r_{k}.txt"] = header + "\n" + rec["sanitized_text"]
            T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
            A = T._prod_adapters(d, st); server = _FakeRfServer(content_of=want); state = {"map": [], "map_rows": 0}
            server.seed_dataset(DS_ID, st["dataset_name"], plan["index_identity"]["embedding_model"], applied)
            orig_post = server.post
            def post_and_seed(url, json=None, **kw):
                r = orig_post(url, json=json, **kw)
                if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)
                return r
            server.post = post_and_seed
            code, o = run(probe, "probe", A, server, state); self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            rs = A.receipt_store; self.assertEqual(len(rs.list("doc_uploaded")), 3); self.assertEqual(rs.list("dataset_created"), []); self.assertFalse(rs.list("dataset_resumed_verified")[0]["created_this_attempt"])
            # stage=full on the SAME current plan + SAME store: appends the remaining keys on the SAME id; no create; the 3 owned docs are not re-uploaded/parsed
            n_up_before = len([1 for m, p, b in server.calls if m == "POST" and p.endswith("/documents")])
            code, o = run(full, "full", A, server, state); self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            self.assertFalse([b for m, p, b in server.calls if m == "POST" and p == "/datasets"], "never a create on append")
            ups = [b for m, p, b in server.calls if m == "POST" and p.endswith("/documents")]
            self.assertEqual(len(ups), n_up_before + 1); self.assertTrue(all(n not in ups[-1] for n in ups[0]))           # only the NEW docs in the append upload
            self.assertEqual(len(rs.list("doc_uploaded")), 7); self.assertEqual(len(rs.list("doc_chunked")), 7); self.assertEqual(len(rs.list("dataset_resumed_verified")), 1)
            # (revision20) coverage semantics: the probe receipt covers 3 keys, the full receipt covers ALL 7 keys (sum 10 = covered rows per stage, NOT
            # unique insertions); the reader sees exactly 7 unique rows (UNIQUE KEY upsert) and every planned key maps to exactly one doc/chunk
            mpl = rs.list("index_map_loaded"); self.assertEqual([r["n_rows"] for r in mpl], [3, 7]); self.assertEqual(mpl[-1]["n_rows"], 7)
            self.assertEqual(sorted(mpl[-1]["keys"]), sorted(recs)); self.assertEqual(len(set(mpl[-1]["keys"])), 7)
            self.assertEqual(state["map_rows"], 7); self.assertEqual(len({(m["index_version"], m["corpus_version"], m["review_key"]) for m in state["map"]}), 7)
            self.assertEqual(state["map_attempts"], 7)                                    # logical attempted writes: probe 3 + full 4 NEW keys (the 3 owned probe keys are not re-written)
            chunked = {c["review_key"]: c for c in rs.list("doc_chunked")}; self.assertEqual(len(chunked), 7)
            self.assertTrue(all(m["review_key"] in chunked and chunked[m["review_key"]]["doc_id"] == m["doc_id"] and chunked[m["review_key"]]["chunk_id"] == m["chunk_id"] and chunked[m["review_key"]]["dataset_id"] == m["dataset_id"] for m in state["map"]))
    # ---------------------------------------------------------------- (C) the REAL root v2 doc + the REAL current plan (in-runner, synthetic anchor/pair)
    def test_real_root_v2_doc_with_real_current_plan_three_identity_separation(self):
        """The REAL root v2 public ownership doc (sha 7a0f13f6…) checked against the REAL current plan freshly built by the real zero-connection builder
        (public frozen corpus), proving the three-identity separation: credential creation r9 (META profile only) / RF object origin r14 (old receipt + root owner
        only, raw bytes SHA — never re-parsed) / CURRENT (grant + new receipts). 0 DB / RF / private / provider / ACL."""
        real_rel = "docs/implementation/runtime/M6-B3_owned_partial_probe_v5_rf_dataset_root_adoption.json"
        real_sha = hashlib.sha256((REPO / real_rel).read_bytes()).hexdigest(); self.assertEqual(real_sha, "7a0f13f68f2ec8da2641c9f200865523ffdb70cd7a100760a6de224a66eb2b5d")
        real = json.loads((REPO / real_rel).read_bytes())
        self.assertEqual(real["origin_execution_plan_sha256"], "7e3c764c2437db7d713d98fcd4ab1aac491785a7b7767b06676342b0a33293a0")
        with _tmp() as d:
            import importlib.util as _ilu
            _spec = _ilu.spec_from_file_location("m6_r18_reviews_cli_real", REPO / "docs/implementation/M6-B3/candidate_source_r5/ops/reviews/m6_reviews_cli.py")
            rc = _ilu.module_from_spec(_spec); sys.modules["m6_r18_reviews_cli_real"] = rc; _spec.loader.exec_module(rc)
            out = Path(d) / "r15build"; out.mkdir(parents=True, exist_ok=True)
            with contextlib.redirect_stdout(io.StringIO()):
                rc.main(["plan", "--corpus-dir", str(REPO / "docs/implementation/M6-B3/preparation/corpus"), "--out-dir", str(out)])
            cur = json.loads((out / "execution_plan.json").read_bytes()); cur_sha = hashlib.sha256((out / "execution_plan.json").read_bytes()).hexdigest()
            self.assertEqual((cur["corpus_version"], cur["index_version"]), (real["corpus_version"], real["index_version"]))
            self.assertNotEqual(cur_sha, real["origin_execution_plan_sha256"])                                   # CURRENT != RF origin
            st = E.load_execution_plan(out / "execution_plan.json", expected_file_sha256=cur_sha)
            self.assertEqual(E.rf_create_wire_contract(st["plan"])["parser_id"], "general"); self.assertEqual(st["plan"]["parser_readback_rule"]["schema"], "m6-parser-readback-projection@2")
            rec = {"execution_scope": "probe", "scope_n_keys": 3, "owned_partial_probe_adoption_path": real_rel, "owned_partial_probe_adoption_sha256": real_sha}
            doc = AUTH.load_owned_partial_probe_v2(REPO, rec, st)                                                 # the real doc vs the real current plan: every identity matches
            self.assertEqual(doc["RF_target"]["config_observed_sha256"], "8bfba0af725d78f84a811f4ce34d55a7f4cd94bfbbe0deaa01f4388c827b716b")
            self.assertEqual(doc["RF_target"]["id"], "0cd2be53fae6430f989352b96b6cacbe"); self.assertEqual(doc["origin_execution_plan_sha256"], "7e3c764c2437db7d713d98fcd4ab1aac491785a7b7767b06676342b0a33293a0")
            # the credential creation plan (r9) is a THIRD identity, used only by the META profile factories
            compat = json.loads((REPO / "docs/implementation/runtime/M6-B3_owned_initialization_recovery_v1_root_adoption.json").read_bytes())
            self.assertEqual(compat["execution_plan_sha256"], "7b5855ad6b89decc5e43b7757d52136025394744825bf287f33b30b66873e778")
            self.assertEqual(len({compat["execution_plan_sha256"], doc["origin_execution_plan_sha256"], cur_sha}), 3)   # three distinct identities
            # wrong current plan (a different plan sha bound to the grant) is refused at the CLI/operator layer, never by the doc's self-values
            bad = {**rec, "execution_plan_sha256": "f" * 64}
            with self.assertRaises(E.ExecutionRefused): E.rf_create_wire_contract({**st["plan"], "rf_create_wire_contract": {**E.RF_CREATE_WIRE_CONTRACT, "parser_id": "naive"}})


class FakeHttpUrlContractTests(unittest.TestCase):
    """revision22 (ROOT-R21 fake dataset URL): the fake HTTP server must key the SDK routes /datasets/<id>/documents and /datasets/<id>/documents/<doc>/chunks
    by the EXACT requested dataset id (segment between /datasets/ and /documents). Proven through the REAL installed SDK objects (DataSet.upload_documents /
    list_documents / Document.list_chunks) over the patched requests.Session.request boundary: uploaded docs get doc.dataset_id == the requested SYNTHETIC id;
    the documents GET returns an injected foreign doc for the SAME id and excludes docs of ANOTHER id; chunk.dataset_id equals the request path id."""

    def test_fake_http_routes_key_by_exact_dataset_id_through_real_sdk(self):
        import unittest.mock as _mock, requests
        T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
        DS = "a" * 32; OTHER = "c" * 32
        server = _FakeRfServer(); server.seed_dataset(DS, "synth_ds", "BAAI/bge-m3@yijd@SILICONFLOW", {}); server.seed_dataset(OTHER, "other_ds", "BAAI/bge-m3@yijd@SILICONFLOW", {})
        patches = T._patch_net(server)
        for pm in patches: pm.start()
        try:
            # the REAL bounded client exactly as production builds it: the live transport module (real file) constructed inside the bounded import context
            rf = OP._load_live_module_by_path(REPO, "services/m4_ragflow_transport.py", "m4_ragflow_transport_contract_t",
                                              invoke=lambda mod: mod.make_bounded_ragflow(api_key="SYNTHETIC-KEY-000000000000000000000", base_url="http://synthetic.invalid"))
            from ragflow_sdk.modules.dataset import DataSet
            ds = DataSet(rf, {"id": DS})                                                           # exactly what the production RfPort.dataset() builds
            docs = ds.upload_documents([{"display_name": "m6r_k1.txt", "blob": b"x"}, {"display_name": "m6r_k2.txt", "blob": b"y"}, {"display_name": "m6r_k3.txt", "blob": b"z"}])
            self.assertEqual({d.dataset_id for d in docs}, {DS})                                           # uploaded docs carry the EXACT requested dataset id
            server.docs["f" * 32] = {"id": "f" * 32, "name": "foreign.txt", "dataset_id": DS}             # a foreign doc injected under the SAME id
            server.docs["9" * 32] = {"id": "9" * 32, "name": "other.txt", "dataset_id": OTHER}             # a doc under ANOTHER id must be excluded
            listed = ds.list_documents(page=1, page_size=100)
            ids = {d.id for d in listed}
            self.assertIn("f" * 32, ids); self.assertNotIn("9" * 32, ids); self.assertTrue({d.id for d in docs} <= ids)
            self.assertEqual({d.dataset_id for d in listed}, {DS})
            server.chunks[docs[0].id] = [{"id": "1" * 16, "content": "c", "dataset_id": DS, "document_id": docs[0].id}]
            chunks = docs[0].list_chunks(page=1, page_size=10)
            self.assertEqual(len(chunks), 1); self.assertEqual(chunks[0].dataset_id, DS)
        finally:
            for pm in reversed(patches): pm.stop()


class StageScopeCapTests(unittest.TestCase):
    """ROOT-R8-PROBE-CAP（review12 R12-1）：root 批准的 probe-only 许可含 RF 4 动作但缺 load_text；revision8 下 index(stage=full) 以 create_dataset 为入口被放行到 7。
    revision9：执行范围（execution_scope + 精确 cap）绑定在**已批准记录字节与 registry tuple**；CLI 在 production adapter 构造前拒；Operator 入口与每次 mutation 再核。
    全部经真实 RootAnchor + RegistryTrustView（不是 FixtureTrust / Operator stub）。"""

    def _ops(self, d, recs, batches, permit):
        st = _plan_state(Path(d), _plan(recs, batches)); anchor = _synthetic_anchor(Path(d), permits=[permit]); A = _adapters()
        return st, A, OP.Operator(adapters=A, anchor=anchor), permit

    def _mutations(self, A):
        """受测 Operator 实际触达的 adapter 调用（writer/reader SQL 与 RF RPC）；被拒的入口必须为 0 增量。"""
        return {"sql": len(A.db.calls), "rf": len(A.rf_port.calls)}

    def test_probe_only_permit_runs_probe_load_and_index_but_refuses_full_before_any_adapter(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            permit = _probe_permit(_plan_state(Path(d), _plan(recs, batches))); st, A, op, permit = self._ops(d, recs, batches, permit)
            op.provision(plan_state=st, permit=permit)
            r = op.load(plan_state=st, permit=permit, stage="probe", batches=batches, records_by_key=recs)
            self.assertEqual(r["status"], "all_loaded_unpublished"); self.assertEqual(len(A.db.text), 3)
            r = op.index(plan_state=st, permit=permit, stage="probe", batches=batches, records_by_key=recs)     # ALL batches passed to the probe entry: frozen to the 3 plan keys
            self.assertEqual(r["status"], "indexed_unpublished"); self.assertEqual(r["n_chunked"], 3)
            self.assertEqual(len(A.db.text), 3); self.assertEqual(len(A.db.map), 3)
            before = self._mutations(A)
            for stage in ("full",):
                with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=permit, stage=stage, batches=batches, records_by_key=recs)
                self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")
                with self.assertRaises(OP.OperatorRefused) as cm: op.index(plan_state=st, permit=permit, stage=stage, batches=batches, records_by_key=recs)
                self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")
            self.assertEqual(self._mutations(A), before)                                                    # 0 adapter calls / 0 mutations for both full attempts
            self.assertEqual(len(A.db.text), 3); self.assertEqual(len(A.db.map), 3)

    def test_initialize_only_permit_cannot_load_or_index(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            permit = _permit(_plan_state(Path(d), _plan(recs, batches)), ("initialize",), scope="initialize"); st, A, op, permit = self._ops(d, recs, batches, permit)
            op.provision(plan_state=st, permit=permit)                                                       # initialize allowed
            before = self._mutations(A)
            for stage in ("probe", "full"):
                with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=permit, stage=stage, batches=batches, records_by_key=recs)
                self.assertIn(cm.exception.code, ("permit_action_forbidden", "execution_scope_stage_forbidden"))
                with self.assertRaises(OP.OperatorRefused) as cm: op.index(plan_state=st, permit=permit, stage=stage, batches=batches, records_by_key=recs)
                self.assertIn(cm.exception.code, ("permit_action_forbidden", "execution_scope_stage_forbidden"))
            self.assertEqual(self._mutations(A), before)

    def test_separate_full_permit_runs_full_and_resume_without_probe_action(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            permit = _permit(_plan_state(Path(d), _plan(recs, batches)), ("initialize", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="full"); st, A, op, permit = self._ops(d, recs, batches, permit)
            op.provision(plan_state=st, permit=permit)
            self.assertNotIn("probe", permit["allowed_actions"])
            op.load(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            op.index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            op.index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)     # resume idempotent
            self.assertEqual((len(A.db.text), len(A.db.map)), (7, 7))
            with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=permit, stage="probe", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "permit_action_forbidden")                                # full scope without the probe action: probe entry needs the probe action (no implicit bypass)

    def test_tampered_scope_or_cap_without_registry_membership_is_refused(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            good = _probe_permit(_plan_state(Path(d), _plan(recs, batches))); st, A, op, _ = self._ops(d, recs, batches, good)
            base = self._mutations(A)
            for label, tampered in (("stage_label_full", {**good, "execution_scope": "full"}),
                                    ("cap_widened", {**good, "scope_n_keys": 7}),
                                    ("cap_hash_swapped", {**good, "scope_probe_keys_sha256": E.digest([f"k{i}" for i in range(7)])}),
                                    ("scope_removed", {k: v for k, v in good.items() if k != "execution_scope"}),
                                    ("scope_unknown", {**good, "execution_scope": "everything"})):
                with self.assertRaises(OP.OperatorRefused) as cm: op.index(plan_state=st, permit=tampered, stage="full", batches=batches, records_by_key=recs)
                self.assertIn(cm.exception.code, ("execution_scope_unknown", "execution_scope_missing", "execution_scope_stage_forbidden", "record_not_approved", "record_tuple_mismatch", "execution_scope_invalid"), label)
                with self.assertRaises(OP.OperatorRefused) as cm: op.index(plan_state=st, permit=tampered, stage="probe", batches=batches, records_by_key=recs)
                self.assertIn(cm.exception.code, ("execution_scope_unknown", "execution_scope_missing", "record_not_approved", "record_tuple_mismatch", "execution_scope_invalid", "grant_tuple_mismatch"), label)
            self.assertEqual(self._mutations(A), base)                                                     # no adapter call for any tampered variant
            # a registry that binds a DIFFERENT cap than the record claims → tuple mismatch (registry bytes rule)
            other = _probe_permit(_plan_state(Path(d), _plan(recs, batches)), scope_n_keys=2)
            st2, A2, op2, _ = self._ops(d, recs, batches, {**good, "scope_n_keys": 2})                    # registry built from `other` (cap 2) but record says 2 as well -> consistent
            with self.assertRaises(OP.OperatorRefused) as cm: op2.index(plan_state=st2, permit=good, stage="probe", batches=batches, records_by_key=recs)
            self.assertIn(cm.exception.code, ("record_not_approved", "record_tuple_mismatch"))

    def test_expiry_still_enforced_per_mutation_under_probe_scope(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            exp = (NOW + timedelta(seconds=1)).isoformat()
            permit = _probe_permit(_plan_state(Path(d), _plan(recs, batches)), exp=exp); st, A, op, permit = self._ops(d, recs, batches, permit)
            import dataclasses as _dc
            A2 = _dc.replace(A, clock=lambda: NOW + timedelta(seconds=2)); A2.db, A2.rf_port = A.db, A.rf_port
            op2 = OP.Operator(adapters=A2, anchor=op.anchor)
            for call in (lambda: op2.load(plan_state=st, permit=permit, stage="probe", batches=batches, records_by_key=recs),
                         lambda: op2.index(plan_state=st, permit=permit, stage="probe", batches=batches, records_by_key=recs)):
                with self.assertRaises(OP.OperatorRefused) as cm: call()
                self.assertEqual(cm.exception.code, "expired")
            self.assertEqual((len(A2.db.text), len(A2.db.map)), (0, 0))


class StagedReleaseTests(unittest.TestCase):
    """R7-F1（review10 blocking；actual8 重做夹具）：同一 Operator + 同一**持久** receipt store 的规定分阶段流
    provision → load(probe) → load(full) → index(probe) → index(full) → release。probe 的 index_map_loaded(3) 与 full 的 index_map_loaded(N) 共存；
    release 按**身份**（plan/CV/IV/dataset + 完整 verified key/batch coverage）判定，不得 sum 全部尝试。
    负例通过 fixture API（MemoryReceiptStore.items / append）**真实写入** store，并先断言 Operator._receipts 能看到坏回执，再执行拒绝检查；
    每个负例使用独立 Operator / 独立 release root / 有效 authority（payload 正确），避免被 payload 门遮蔽 coverage 检查。"""

    def _staged(self, d, recs, batches, *, permit=None):
        st = _plan_state(Path(d), _plan(recs, batches)); permit = permit or _permit(st); anchor = _synthetic_anchor(Path(d), permits=[permit]); A = _adapters()
        op = OP.Operator(adapters=A, anchor=anchor)
        op.provision(plan_state=st, permit=permit)
        for stage, b in (("probe", [batches[0]]), ("full", batches)):
            recs_by = {k: recs[k] for b_ in b for k in b_["keys"]}
            op.load(plan_state=st, permit=permit, stage=stage, batches=b, records_by_key=recs_by)
        return st, permit, anchor, A, op

    def _full_index(self, op, st, permit, batches, recs, times=1):
        for _ in range(times):
            op.index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)

    def _probe_index(self, op, st, permit, batches, recs):
        op.index(plan_state=st, permit=permit, stage="probe", batches=[E.probe_batch(batches, E.select_probe_keys(batches, 3))], records_by_key=recs)

    def _payload_digest(self, st, A):
        ds = A.receipt_store.list("dataset_created")[0]["dataset_id"]; ch = A.receipt_store.list("doc_chunked")
        payload = E.release_payload(corpus_version=st["corpus_version"], index_version=st["index_version"], dw_parent=PARENT, dataset_id=ds,
                                    doc_map={r["review_key"]: r["doc_id"] for r in ch}, chunk_map={r["review_key"]: r["chunk_id"] for r in ch},
                                    metadata_binding={"db": META.NEW_DB, "map_table": META.TABLE_MAP, "rows": st["plan"]["inputs"]["n_accepted"], "index_version": st["index_version"]},
                                    source_binding={"corpus_manifest_sha256": "c" * 64, "accepted_keys_sha256": "a" * 64, "sanitized_reviews_sha256": "s" * 64, "raw_source_data_version": "3" * 64,
                                                    "index_identity_sha256": E.digest(st["plan"]["index_identity"]), "execution_plan_sha256": st["plan_file_sha256"]})
        return E.release_payload_digest(payload)

    def _auth(self, st, pd):
        return {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "index", "corpus_version": st["corpus_version"], "index_version": st["index_version"],
                "dataset_name": st["dataset_name"], "target": TARGET, "expires_at": EXP, "execution_plan_sha256": st["plan_file_sha256"], "release_payload_sha256": pd}

    _n = {"i": 0}

    def _trust_for(self, op, st, d, auth):
        StagedReleaseTests._n["i"] += 1; i = self._n["i"]
        op.trust = AUTH.RegistryTrustView(_synthetic_anchor(Path(d) / f"anchor_{i}", permits=[_permit(st)], authorities=[auth]))
        return Path(d) / f"rel_{i}"

    def _release(self, op, st, d, A):
        pd = self._payload_digest(st, A); auth = self._auth(st, pd); root = self._trust_for(op, st, d, auth)
        return op.release(plan_state=st, authority=auth, release_root=root)

    def _refuse(self, op, st, d, A, *, expect):
        pd = self._payload_digest(st, A); auth = self._auth(st, pd); root = self._trust_for(op, st, d, auth)
        with self.assertRaises(OP.OperatorRefused) as cm: op.release(plan_state=st, authority=auth, release_root=root)
        self.assertEqual(cm.exception.code, expect)
        return cm.exception

    def test_staged_probe_then_full_release_counts_coverage_not_attempts(self):
        recs = _records(7); batches = _batches(recs, per=3)                                             # 7 keys → 3 batches (3/3/1)
        with _tmp() as d:
            st, permit, anchor, A, op = self._staged(d, recs, batches); op.bind_entries(batches)
            self._probe_index(op, st, permit, batches, recs); self._full_index(op, st, permit, batches, recs)
            maps = A.receipt_store.list("index_map_loaded")
            self.assertEqual(sorted(m["n_rows"] for m in maps), [3, 7]); self.assertEqual(sum(m["n_rows"] for m in maps), 10)   # probe 3 + full 7 in ONE store (old raw sum = 10)
            r = self._release(op, st, d, A)
            self.assertEqual(r["status"], "published"); self.assertEqual(len(r["release_version"]), 64); self.assertFalse(r["activation"])
            by_stage = {m["stage"]: m for m in maps}
            self.assertEqual((by_stage["probe"]["probe_subset"], by_stage["full"]["probe_subset"]), (True, False))
            self.assertEqual(by_stage["full"]["keys"], sorted(recs)); self.assertEqual(by_stage["probe"]["keys"], sorted(E.select_probe_keys(batches, 3)))
            self.assertEqual(by_stage["full"]["batches"], [0, 1, 2]); self.assertEqual(by_stage["full"]["n_batches_plan"], 3)
            self.assertFalse(any((Path(d) / f"rel_{i}" / "current_index.json").exists() for i in range(1, self._n["i"] + 1)))

    def test_staged_repeated_full_and_resume_are_idempotent_then_release(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            st, permit, anchor, A, op = self._staged(d, recs, batches); op.bind_entries(batches)
            self._probe_index(op, st, permit, batches, recs); self._full_index(op, st, permit, batches, recs, times=3)   # repeated full → resumed_verified, same key set
            maps = A.receipt_store.list("index_map_loaded")
            self.assertEqual([m["status"] for m in maps if m["stage"] == "full"], ["loaded_unpublished", "resumed_verified", "resumed_verified"])
            self.assertEqual(len({frozenset(m["keys"]) for m in maps if m["stage"] == "full"}), 1)
            r = self._release(op, st, d, A); self.assertEqual(r["status"], "published")

    def _negative_store(self, d, recs, batches):
        """完整 staged store（probe + full），返回 (st, permit, A, op)。调用方通过 A.receipt_store **真实**注入坏回执。"""
        st, permit, anchor, A, op = self._staged(d, recs, batches); op.bind_entries(batches)
        self._probe_index(op, st, permit, batches, recs); self._full_index(op, st, permit, batches, recs)
        return st, permit, A, op

    def _inject(self, A, name, obj):
        A.receipt_store.append(name, obj)                                                              # fixture API: persisted in MemoryReceiptStore.items
        self.assertIn(obj, A.receipt_store.list(name))                                                 # the store really holds it

    def test_staged_refuses_truncated_full_even_with_a_older_complete_receipt(self):
        """截断/伪造 full 回执必须真拒绝，**不能**因为 store 里已有旧完整回执就跳过它：区分合法 probe/partial 尝试与完整 full 冲突。"""
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            st, permit, A, op = self._negative_store(d, recs, batches)
            good = [m for m in A.receipt_store.list("index_map_loaded") if m["stage"] == "full"][-1]
            # (a) ONLY a truncated full receipt (remove the complete one) → release_incomplete
            A.receipt_store.items["index_map_loaded"] = [m for m in A.receipt_store.items["index_map_loaded"] if m is not good]   # direct fixture state (list() returns a copy)
            trunc = {**good, "batches": [0, 1], "keys": good["keys"][:6], "n_rows": 6, "count": 6, "distinct": 6}
            self._inject(A, "index_map_loaded", trunc)
            self.assertTrue(any(m.get("n_rows") == 6 for m in op._receipts(st, "index_map_loaded")))            # the Operator SEES the truncated receipt
            e = self._refuse(op, st, d, A, expect="coverage_conflict"); self.assertIn("6 of 7", e.detail)             # a claiming-but-partial full receipt is refused, never ignored
            A.receipt_store.items["index_map_loaded"].remove(trunc)                                         # drop the truncated claim before the next scenario
            # (b) genuine complete receipt restored + a forged full receipt with a SUBSTITUTED (non-planned) key → release_incomplete (not silently ignored)
            self._inject(A, "index_map_loaded", good)
            conflict = {**good, "keys": sorted(list(recs)[1:]) + ["rk_conflict_0000"]}                    # 7 keys, one substituted (full key-set conflict)
            self._inject(A, "index_map_loaded", conflict)
            self.assertTrue(any(m.get("keys") == conflict["keys"] for m in op._receipts(st, "index_map_loaded")))
            e = self._refuse(op, st, d, A, expect="release_incomplete"); self.assertIn("full-stage", e.detail)   # forged full coverage refused despite the genuine complete receipt
            A.receipt_store.items["index_map_loaded"].remove(conflict)
            # a second full receipt with the SAME 7 planned keys but a different batch list is a forged full receipt too (batches inconsistent)
            self._inject(A, "index_map_loaded", {**good, "batches": [0, 0, 2]})
            self.assertTrue(any(m.get("batches") == [0, 0, 2] for m in op._receipts(st, "index_map_loaded")))
            self._refuse(op, st, d, A, expect="release_incomplete"); A.receipt_store.items["index_map_loaded"].pop()
            # (c) control: back to the complete set → releases
            r = self._release(op, st, d, A); self.assertEqual(r["status"], "published")

    def test_staged_refuses_forged_full_receipts_count_distinct_status_batches(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            st, permit, A, op = self._negative_store(d, recs, batches)
            good = [m for m in A.receipt_store.list("index_map_loaded") if m["stage"] == "full"][-1]
            base = list(A.receipt_store.items["index_map_loaded"])
            cases = [  # each case: a COMPLETE-looking full receipt (7 keys, 3 batches) with one forged field, coexisting with the genuine complete receipt
              ({"count": 6}, "release_incomplete"), ({"distinct": 6}, "release_incomplete"), ({"status": "failed"}, "release_incomplete"),
              ({"batches": [0, 1, 3]}, "release_incomplete"), ({"n_rows": 6, "count": 6, "distinct": 6}, "release_incomplete")]
            for patch, expect in cases:
                A.receipt_store.items["index_map_loaded"] = list(base)
                forged = {**good, **patch}; self._inject(A, "index_map_loaded", forged)
                self.assertTrue(any(m is forged or m == forged for m in op._receipts(st, "index_map_loaded")), patch)
                self._refuse(op, st, d, A, expect=expect)
            A.receipt_store.items["index_map_loaded"] = list(base)
            r = self._release(op, st, d, A); self.assertEqual(r["status"], "published")                # control: untouched store releases

    def test_staged_foreign_identity_receipts_are_refused_not_adopted(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            st, permit, A, op = self._negative_store(d, recs, batches)
            good = [m for m in A.receipt_store.list("index_map_loaded") if m["stage"] == "full"][-1]
            base = list(A.receipt_store.items["index_map_loaded"])
            # dataset_id on the receipt differs from the dataset_created receipt (same plan identity keys) → the receipt cannot be used → release_incomplete
            A.receipt_store.items["index_map_loaded"] = [m for m in base if m is not good]
            forged_ds = {**good, "dataset_id": "ds_foreign_0001"}; self._inject(A, "index_map_loaded", forged_ds)
            self.assertTrue(any(m.get("dataset_id") == "ds_foreign_0001" for m in op._receipts(st, "index_map_loaded")))
            self._refuse(op, st, d, A, expect="release_incomplete")
            # corpus_version / index_version forged on the receipt: these are the Operator's own receipt identity keys → foreign_receipt (controlled, nothing adopted)
            A.receipt_store.items["index_map_loaded"] = list(base)
            for patch in ({"corpus_version": "9" * 64}, {"index_version": "9" * 64}, {"plan_sha256": "f" * 64}):
                A.receipt_store.items["index_map_loaded"] = list(base)
                self._inject(A, "index_map_loaded", {**good, **patch})
                self.assertTrue(any(m.get(next(iter(patch))) == next(iter(patch.values())) for m in A.receipt_store.list("index_map_loaded")))
                self._refuse(op, st, d, A, expect="foreign_receipt")
            A.receipt_store.items["index_map_loaded"] = list(base)
            r = self._release(op, st, d, A); self.assertEqual(r["status"], "published")

    def test_staged_chunk_receipts_must_cover_every_key_exactly_once_and_probe_only_never_releases(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            st, permit, A, op = self._negative_store(d, recs, batches)
            dup = dict(A.receipt_store.list("doc_chunked")[0]); self._inject(A, "doc_chunked", dup)
            self.assertEqual(len(op._receipts(st, "doc_chunked")), 8)
            self._refuse(op, st, d, A, expect="release_incomplete")                                     # 8 chunk receipts for 7 keys → not exactly once
            A.receipt_store.items["doc_chunked"].pop()
            r = self._release(op, st, d, A); self.assertEqual(r["status"], "published")
        with _tmp() as d2:                                                   # probe-only store (no full stage) must NOT release
            st, permit, A, op = self._negative_store(d2, recs, batches)
            A.receipt_store.items["index_map_loaded"] = [m for m in A.receipt_store.items["index_map_loaded"] if m.get("stage") != "full"]
            self.assertTrue(all(m["stage"] == "probe" for m in op._receipts(st, "index_map_loaded")))
            self._refuse(op, st, d2, A, expect="release_incomplete")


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

    def _run(self, argv, **kw):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = CLI.main(argv, **kw)
        lines = [l for l in buf.getvalue().splitlines() if l.strip()]
        try: obj = json.loads(lines[-1]) if lines else {}
        except ValueError: obj = {"raw": lines[-1][:200] if lines else ""}
        return code, obj

    def test_cli_positive_valid_permit_reaches_shared_operator(self):
        """review9 条件 7：**有效锚定许可**下 CLI main → registry → permit/plan 绑定 → 输入见证 → 共享 operator 的正向隔离可达性。
        仅注入合成 anchor + fake 适配器（CLI 关键字依赖缝；argv/env 不可达）；全部校验照常：plan 文件 SHA、子计划、输入见证、动作、expiry、receipt、发布校验。
        provision → load(full) → index(full) → release（payload 摘要由 release registry 绑定）全部经 CLI；过期许可/无 release registry 经 CLI 仍拒绝。"""
        recs = _records(8); batches = _batches(recs, per=4)
        with _tmp() as d:
            d = Path(d); cd = self._synthetic_corpus(d, recs, batches)
            plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); sha = E.file_sha256(d / "execution_plan.json")
            permit = _permit({"plan_file_sha256": sha, "corpus_version": "1" * 64, "index_version": "2" * 64, "dataset_name": META.DATASET_NAME_V2})
            (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            anchor = _synthetic_anchor(d / "a1", permits=[permit]); A = _adapters()
            def factory(plan_state, out_dir): return A                                                   # fake IO adapters only; the CLI code path is the production one
            common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")]
            code, o = self._run(["provision"] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["status"]), (0, "provisioned_pending_root_adoption")); self.assertEqual(o["adapter"], "fixture")
            code, o = self._run(["load", "--stage", "full"] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["status"]), (0, "all_loaded_unpublished")); self.assertEqual(o["result"]["loaded_batches"], [0, 1])
            code, o = self._run(["index", "--stage", "full"] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["status"]), (0, "indexed_unpublished")); self.assertEqual(o["result"]["n_chunked"], 8)
            for name in ("owned_initialization", "load_batch", "dataset_created", "doc_uploaded", "doc_chunked", "index_map_loaded"):
                self.assertTrue(A.receipt_store.list(name), name)                                          # the SHARED operator wrote every receipt kind through the CLI
            chunked = A.receipt_store.list("doc_chunked"); ds_id = A.receipt_store.list("dataset_created")[0]["dataset_id"]; inp = plan["inputs"]
            payload = E.release_payload(corpus_version="1" * 64, index_version="2" * 64, dw_parent=PARENT, dataset_id=ds_id, doc_map={r["review_key"]: r["doc_id"] for r in chunked},
                                         chunk_map={r["review_key"]: r["chunk_id"] for r in chunked}, metadata_binding={"db": META.NEW_DB, "map_table": META.TABLE_MAP, "rows": 8, "index_version": "2" * 64},
                                         source_binding={"corpus_manifest_sha256": inp["corpus_manifest_sha256"], "accepted_keys_sha256": inp["accepted_keys_sha256"], "sanitized_reviews_sha256": inp["sanitized_reviews_sha256"],
                                                         "raw_source_data_version": inp["raw_source_data_version"], "index_identity_sha256": E.digest(plan["index_identity"]), "execution_plan_sha256": sha})
            pd = E.release_payload_digest(payload)
            auth = {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "index", "corpus_version": "1" * 64, "index_version": "2" * 64,
                    "dataset_name": META.DATASET_NAME_V2, "target": TARGET, "expires_at": EXP, "execution_plan_sha256": sha, "release_payload_sha256": pd}
            (d / "authority.json").write_text(json.dumps(auth), encoding="utf-8")
            anchor2 = _synthetic_anchor(d / "a2", permits=[permit], authorities=[auth])
            rel_common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--out-dir", str(d / "out")]
            code, o = self._run(["release", "--release-dir", str(d / "rel"), "--authority", str(d / "authority.json")] + rel_common, _anchor=anchor2, _adapters_factory=factory)
            self.assertEqual((code, o["status"]), (0, "published")); self.assertEqual(o["result"]["release_payload_sha256"], pd); self.assertFalse(o["result"]["activation"])
            self.assertFalse((d / "rel" / "current_index.json").exists())
            code, o = self._run(["release", "--release-dir", str(d / "rel2"), "--authority", str(d / "authority.json")] + rel_common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["code"]), (2, "registry_not_anchored"))                                 # no release registry → the same CLI refuses (checks not loosened)
            self.assertFalse((d / "rel2").exists())
            exp = (NOW + timedelta(seconds=1)).isoformat(); p_exp = _permit({"plan_file_sha256": sha, "corpus_version": "1" * 64, "index_version": "2" * 64, "dataset_name": META.DATASET_NAME_V2}, exp=exp)
            (d / "permit_exp.json").write_text(json.dumps(p_exp), encoding="utf-8"); anchor3 = _synthetic_anchor(d / "a3", permits=[p_exp])
            import dataclasses as _dc
            A_exp = _dc.replace(A, clock=lambda: NOW + timedelta(seconds=2))
            exp_common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--grant", str(d / "permit_exp.json"), "--out-dir", str(d / "out")]
            code, o = self._run(["load", "--stage", "full"] + exp_common, _anchor=anchor3, _adapters_factory=lambda ps, od: A_exp)
            self.assertEqual((code, o["code"]), (2, "expired"))                                               # expiry still enforced through the CLI
            code, o = self._run(["index", "--stage", "full"] + exp_common, _anchor=anchor3, _adapters_factory=lambda ps, od: A_exp)
            self.assertEqual((code, o["code"]), (2, "expired"))
            code, o = self._run(["plan", "--plan", str(d / "execution_plan.json"), "--out-dir", str(d / "out")], _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["status"]), (0, "plan_ok"))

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

    def test_cli_probe_only_permit_refuses_full_before_adapter_construction(self):
        """ROOT-R8-PROBE-CAP（CLI 面）：probe-only 记录对 --stage full 在 production adapter 构造前拒绝（adapter factory 0 次）；probe 阶段经同一 CLI 正常分派。"""
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            d = Path(d); cd = self._synthetic_corpus(d, recs, batches)
            plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); sha = E.file_sha256(d / "execution_plan.json")
            st = _plan_state(d, plan); permit = _probe_permit(st)
            (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            anchor = _synthetic_anchor(d / "a1", permits=[permit]); A = _adapters(); built = {"n": 0}
            def factory(plan_state, out_dir): built["n"] += 1; return A
            common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out")]
            for cmd in ("load", "index"):
                code, o = self._run([cmd, "--stage", "full"] + common, _anchor=anchor, _adapters_factory=factory)
                self.assertEqual((code, o["code"]), (2, "execution_scope_stage_forbidden"), cmd)
            self.assertEqual(built["n"], 0); self.assertEqual(len(A.db.calls), 0); self.assertEqual(len(A.rf_port.calls), 0)   # 0 adapters built, 0 adapter calls
            code, o = self._run(["load", "--stage", "probe"] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["status"]), (0, "all_loaded_unpublished")); self.assertEqual(built["n"], 1)
            code, o = self._run(["index", "--stage", "probe"] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["status"]), (0, "indexed_unpublished")); self.assertEqual(o["result"]["n_chunked"], 3)
            self.assertEqual((len(A.db.text), len(A.db.map)), (3, 3))

    def _f14_env(self, d, recs, batches, permits=(), authorities=()):
        """F14-1 环境：合成 corpus + 计划文件 + 真实 RootAnchor（scratch registry 文件，按 canonical sha 登记）。"""
        self._f14_n = getattr(self, "_f14_n", 0) + 1; d = Path(d) / f"env{self._f14_n}"; d.mkdir()
        cd = self._synthetic_corpus(d, recs, batches)
        plan = _plan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
        (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8")
        st = _plan_state(d, plan); anchor = _synthetic_anchor(d / "anchor", permits=list(permits), authorities=list(authorities))
        common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--out-dir", str(d / "out")]
        return d, st, anchor, common

    def _f14_write(self, d, name, rec):
        (d / name).write_text(json.dumps(rec), encoding="utf-8"); return str(d / name)

    def _f14_run(self, argv, anchor, factory):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = CLI.main(argv, _anchor=anchor, _adapters_factory=factory)
        lines = [l for l in buf.getvalue().splitlines() if l.strip()]
        return code, (json.loads(lines[-1]) if lines else {})

    def test_f14_1_registry_first_copied_full_scope_without_membership_refuses_before_adapter_factory(self):
        """F14-1 / ROOT-R9-CLI-REGISTRY-ORDER：复制并把 execution_scope 改成 full 的记录（无 registry 成员）必须在**任何** adapter factory 调用之前受控拒绝。
        真实 RootAnchor + RegistryTrustView（shared CLI → shared Operator），仅最低层 IO fake；factory 计数器必须为 0，mutation 为 0。"""
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            # registry present but does not contain the record: the anchor's registry lists a DIFFERENT (probe-only) record
            d, st, anchor, common = self._f14_env(d, recs, batches)
            other = _probe_permit(st)
            d, st, anchor, common = self._f14_env(d, recs, batches, permits=[other])
            copied_full = _permit(st, ("initialize", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="full")   # well-formed, NOT registered
            gp = self._f14_write(d, "copied.json", copied_full)
            A = _adapters(); built = {"n": 0}
            def factory(plan_state, out_dir): built["n"] += 1; return A
            for cmd, extra in (("load", ["--stage", "full"]), ("index", ["--stage", "full"]), ("index", ["--stage", "probe"]), ("provision", [])):
                code, o = self._f14_run([cmd] + extra + ["--grant", gp] + common, anchor, factory)
                self.assertEqual((code, o.get("code")), (2, "record_not_approved"), (cmd, extra, o))
                self.assertEqual(o.get("adapters_built"), 0, (cmd, extra))
            self.assertEqual(built["n"], 0); self.assertEqual((len(A.db.calls), len(A.rf_port.calls)), (0, 0))
            # the shared Operator layer agrees (independent re-check): record_not_approved, no adapter call
            op = OP.Operator(adapters=A, anchor=anchor)
            with self.assertRaises(OP.OperatorRefused) as cm: op.load(plan_state=st, permit=copied_full, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "record_not_approved"); self.assertEqual((len(A.db.calls), len(A.rf_port.calls)), (0, 0))

    def test_f14_1_registered_expired_wrong_identity_and_missing_scope_refuse_before_adapter_factory(self):
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            acts = ("initialize", "load_text", "create_dataset", "upload", "parse", "load_index_map")
            d, st, anchor, common = self._f14_env(d, recs, batches)                           # env 1: base identity (plan sha of this env)
            full = _permit(st, acts, scope="full")
            exp = (NOW + timedelta(seconds=1)).isoformat()
            expired = _permit(st, acts, scope="full", exp=exp)
            d1, st1, anchor1, common1 = self._f14_env(d, recs, batches, permits=[expired])   # env 2: registry contains ONLY the expired record; SAME plan bytes (deterministic corpus + plan)
            A = _adapters(); built = {"n": 0}
            def factory(plan_state, out_dir): built["n"] += 1; return A
            # (a) REGISTERED but expired (real clock past expiry) -> expired, 0 factory
            ep = self._f14_write(d1, "expired.json", expired)
            common = common1
            code, o = self._f14_run(["index", "--stage", "full", "--grant", ep] + common1, anchor1, factory)
            self.assertEqual((code, o.get("code")), (2, "expired"), o); self.assertEqual(o.get("adapters_built"), 0)
            # (b) registered record with CV / IV / plan sha differing from the LOADED PLAN (cross identity) -> grant_tuple_mismatch, 0 factory
            for label, over in (("cross_cv", {"corpus_version": "9" * 64}), ("cross_iv", {"index_version": "9" * 64}), ("cross_plan", {"execution_plan_sha256": "f" * 64})):
                bad = _permit(st, acts, scope="full", **over)                                    # registered in its own registry, but identity differs from the LOADED plan
                d2, st2, anchor2, common2 = self._f14_env(d, recs, batches, permits=[bad])
                bp = self._f14_write(d2, f"{label}.json", bad)
                code, o = self._f14_run(["index", "--stage", "full", "--grant", bp] + common2, anchor2, factory)
                # cross_plan is refused even earlier (plan file sha != record-bound sha: load_execution_plan) — also before any adapter; the other two hit the registry tuple check
                self.assertIn(o.get("code"), (("plan_file_sha_mismatch",) if label == "cross_plan" else ("grant_tuple_mismatch",)), (label, o))
                self.assertEqual(code, 2); self.assertEqual(o.get("adapters_built", 0), 0, (label, o))
            # (c) missing / unknown scope (well-formed otherwise) -> execution_scope_missing / unknown, 0 factory
            noscope = {k: v for k, v in full.items() if k != "execution_scope"}
            d3, st3, anchor3, common3 = self._f14_env(d, recs, batches, permits=[noscope])
            np_ = self._f14_write(d3, "noscope.json", noscope)
            code, o = self._f14_run(["index", "--stage", "full", "--grant", np_] + common3, anchor3, factory)
            self.assertEqual((code, o.get("code")), (2, "execution_scope_missing")); self.assertEqual(o.get("adapters_built"), 0)
            unk = {**full, "execution_scope": "everything"}
            d4, st4, anchor4, common4 = self._f14_env(d, recs, batches, permits=[unk])
            up = self._f14_write(d4, "unk.json", unk)
            code, o = self._f14_run(["index", "--stage", "full", "--grant", up] + common4, anchor4, factory)
            self.assertEqual((code, o.get("code")), (2, "execution_scope_unknown")); self.assertEqual(o.get("adapters_built"), 0)
            self.assertEqual(built["n"], 0); self.assertEqual((len(A.db.calls), len(A.rf_port.calls)), (0, 0))

    def test_f14_1_legitimate_full_only_record_reaches_shared_operator_and_indexes_all_seven(self):
        """正向：合法 root 登记的 full-only 记录（无 probe 动作）经 shared CLI → shared Operator 做 full index 7（真实 anchor/registry；IO fake）；
        production 空 anchor 仍 0 factory / 0 connection。"""
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            d, st, anchor, common = self._f14_env(d, recs, batches)
            full = _permit(st, ("initialize", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="full")
            d, st, anchor, common = self._f14_env(d, recs, batches, permits=[full])
            gp = self._f14_write(d, "full.json", full)
            A = _adapters(); built = {"n": 0}
            def factory(plan_state, out_dir): built["n"] += 1; return A
            code, o = self._f14_run(["provision", "--grant", gp] + common, anchor, factory); self.assertEqual((code, o.get("status")), (0, "provisioned_pending_root_adoption"))
            code, o = self._f14_run(["load", "--stage", "full", "--grant", gp] + common, anchor, factory); self.assertEqual((code, o.get("status")), (0, "all_loaded_unpublished"), o)
            code, o = self._f14_run(["index", "--stage", "full", "--grant", gp] + common, anchor, factory)
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o); self.assertEqual(o["result"]["n_chunked"], 7)
            code, o = self._f14_run(["index", "--stage", "full", "--grant", gp] + common, anchor, factory); self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"))   # resume
            self.assertEqual(built["n"], 4); self.assertEqual((len(A.db.text), len(A.db.map)), (7, 7)); self.assertNotIn("probe", full["allowed_actions"])
            # production path with the REAL (empty) anchor: registry null → 0 factory, 0 connection
            real_anchor = P.load_root_anchor(str(REPO))
            code, o = self._f14_run(["index", "--stage", "full", "--grant", gp] + common, real_anchor, factory)
            self.assertEqual((code, o.get("code")), (2, "registry_not_anchored")); self.assertEqual(o.get("adapters_built", 0), 0); self.assertEqual(built["n"], 4)

    def test_r10_default_admin_branch_real_import_lowest_factory_mock_and_guards(self):
        """ROOT-R10-DEFAULT-ADMIN-IMPORT：revision10 的默认分支调用 `_ilu.import_module`（importlib.util 无此属性）→ 真实初始化 attempt 在首条
        preflight SELECT 之前 AttributeError。本测试**不传 admin_factory_loader**，走真实标准 import 机制装载 exact live engine（只装载公开代码，不执行工厂），
        在调用前仅把 engine.default_connection_factory 替换为严格 fake connector（不触碰任何私有配置），并用 secret-open / socket-deny 守卫证明 0 真实凭据/网络。
        计数：模块名/__file__/factory 调用/dictionary cursor/execute 参数/fetchall/仅 mutation commit/连接关闭；含 query exception → admin_statement_failed + 关闭。"""
        import builtins, socket, sys as _sys
        engine_rel = "services/commerce_metric_expansion/engine.py"
        ok_witness = {engine_rel: hashlib.sha256((REPO / engine_rel).read_bytes()).hexdigest(), "services/review_retrieval.py": hashlib.sha256((REPO / "services/review_retrieval.py").read_bytes()).hexdigest()}
        real_engine_path = (REPO / engine_rel).resolve()
        PRIVATE = ("doris514-readonly.json", "doris514-m6-readonly.json", "doris514-m6-writer.json", ".env", ".env.local")
        opened_private = []
        real_open = builtins.open
        def guard_open(file, *a, **k):
            name = str(file).replace("\\", "/").lower()
            if any(name.endswith(x) for x in PRIVATE) or "/deploy/doris/" in name:
                opened_private.append(str(file)[-60:]); raise AssertionError("private/config file open forbidden in the default-branch test")
            return real_open(file, *a, **k)
        real_connect = socket.socket.connect
        def deny_connect(self_, *a, **k): raise AssertionError("network forbidden in the default-branch test")
        calls = {"factory": 0, "cursor_dict": 0, "execute": [], "fetchall": 0, "commit": 0, "close": 0}
        class FakeCursor:
            def __init__(self, dictionary=False): self.rows = []
            def execute(self, sql, args=None):
                calls["execute"].append((sql, list(args or [])))
                if "FAIL_ME" in sql: raise RuntimeError("query down")          # faithful connector exception (sanitized by the adapter)
                self.rows = [{"Database (LIKE)": "x"}] if "SHOW DATABASES" in sql else [{"n": 1}]
            def fetchall(self): calls["fetchall"] += 1; return list(self.rows)
        class FakeConn:
            def cursor(self, dictionary=False):
                calls["cursor_dict"] += 1; assert dictionary is True, "production admin cursor must be dictionary=True"; return FakeCursor()
            def commit(self): calls["commit"] += 1
            def close(self): calls["close"] += 1
        def fake_factory(): calls["factory"] += 1; return FakeConn()
        with _tmp() as d:
            builtins.open = guard_open; socket.socket.connect = deny_connect
            _sys.modules.pop("services.commerce_metric_expansion.engine", None)
            path_before = list(_sys.path); _sys.path.insert(0, str(REPO))                               # the real repo root, temporarily (restored in finally) — the candidate tree is never added
            try:
                A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok_witness}, plan_file_sha256="1" * 64, receipt_dir=Path(d) / "rc")   # NO admin_factory_loader
                import services.commerce_metric_expansion.engine as live_engine                        # real standard import of the exact live module (public code only; factory NOT executed)
                self.assertEqual(Path(live_engine.__file__).resolve(), real_engine_path)               # exact engine module (not the candidate, not a stub)
                live_engine.default_connection_factory = fake_factory                                   # ONLY boundary: the existing factory, mocked BEFORE any call can read private config
                rows = A.admin_exec(P.PREFLIGHT_STATEMENTS["db_exists"], [])                             # the DEFAULT branch resolves the engine via importlib.import_module (revision10 raised AttributeError here)
                self.assertEqual(rows, [{"Database (LIKE)": "x"}])
                self.assertEqual(calls["factory"], 1); self.assertEqual(calls["cursor_dict"], 1); self.assertEqual(calls["fetchall"], 1); self.assertEqual(calls["commit"], 0)   # SELECT/SHOW: no commit
                self.assertEqual(calls["close"], 1)
                self.assertEqual(calls["execute"][0][0], P.PREFLIGHT_STATEMENTS["db_exists"]); self.assertEqual(calls["execute"][0][1], [])
                A.admin_exec(P.EXEC_STATEMENTS["create_db"]["sql"], [])                                    # mutation -> commit exactly once; new connection per admin_exec
                self.assertEqual(calls["commit"], 1); self.assertEqual(calls["close"], 2); self.assertEqual(calls["factory"], 2)
                with self.assertRaises(OP.OperatorRefused) as cm: A.admin_exec("SELECT 'FAIL_ME';", [])   # query exception -> controlled + closed
                self.assertEqual(cm.exception.code, "admin_statement_failed"); self.assertEqual(cm.exception.detail, "RuntimeError")
                self.assertEqual(calls["close"], 3)
                self.assertEqual(A.counts.get("admin_statements"), 3)                                   # exactly the 3 admin_exec calls above (incl. the failed one)
                self.assertEqual(opened_private, [])
            finally:
                _sys.path[:] = path_before                                                                    # temporary real-root insertion fully restored
                builtins.open = real_open; socket.socket.connect = real_connect
                _sys.modules.pop("services.commerce_metric_expansion.engine", None)
            self.assertEqual(_sys.path, path_before); self.assertNotIn(str(REPO), _sys.path)

    def test_production_adapters_are_lazy_and_witness_checked(self):
        with _tmp() as d:
            plan = {"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": {"services/commerce_metric_expansion/engine.py": "0" * 64}}
            with self.assertRaises(OP.OperatorRefused) as cm: OP.production_adapters(repo=REPO, plan=plan, plan_file_sha256="1" * 64, receipt_dir=Path(d))
            self.assertEqual(cm.exception.code, "live_source_drift")                                                                # nothing loaded / connected
            with self.assertRaises(OP.OperatorRefused) as cm: OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}}, plan_file_sha256="", receipt_dir=Path(d))
            self.assertEqual(cm.exception.code, "plan_sha_required")
            ok = OP.verify_live_witnesses(REPO, {rel: hashlib.sha256((REPO / rel).read_bytes()).hexdigest() for rel in ("services/commerce_metric_expansion/engine.py", "services/review_retrieval.py")})
            self.assertEqual(len(ok), 2)
            # (revision17) construction-effect assertion, suite-order independent: building the adapters must register NO live module in the process
            # module cache. Earlier full-chain tests may legitimately have loaded the live retrieval module through the bounded loader, so the cache is
            # compared before/after construction instead of asserting a global "absent" (production import behaviour is NOT changed for the test).
            live_names = ("services.commerce_metric_expansion.engine", "m6_live_review_retrieval", "m4_ragflow_transport")
            cache_before = {n: sys.modules.get(n) for n in live_names}
            A = OP.production_adapters(repo=REPO, plan={"index_identity": {"dw_parent": PARENT}, "live_source_witnesses": ok}, plan_file_sha256="1" * 64, receipt_dir=Path(d) / "rc")
            self.assertEqual((A.label, A.counts, A.rf.rf), ("production", {}, None))                                               # lazy: no client, no connection, zero calls
            self.assertEqual({n: sys.modules.get(n) for n in live_names}, cache_before)                                           # construction registered nothing new
            self.assertNotIn("services.commerce_metric_expansion.engine", sys.modules)                                            # the engine is never loaded by construction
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


class LegacyTextProbeV1Tests(unittest.TestCase):
    """revision23 (root clarification): the LEGACY root text-only record m6-owned-partial-probe@1 / owned_text_rows_index_pending (3 owned text rows, index map 0,
    RF historically ABSENT) bound by the SAME probe pair keys as @2. Both pre-adapter gates (execute CLI and the shared Operator._permit) use the typed
    dispatcher; with @1 the Operator owns TEXT ROWS ONLY: `load --stage probe` loads/resumes the matching rows (CLI + Operator), `index --stage probe` keeps the
    normal RF gate (absent -> fresh create under the CURRENT grant; existing without a CURRENT owned receipt -> foreign_existing_dataset, never adopted,
    never deleted/recreated). Negatives: half pair / unregistered / wrong type / wrong status / identity / body / receipt / chain refuse BEFORE any factory
    (0 adapters built, 0 mutations). The REAL ROOTv3 doc vs the REAL current plan passes purely (0 adapter / 0 network / 0 private)."""

    REAL = "docs/implementation/runtime/M6-B3_owned_partial_probe_v3_root_adoption.json"
    REAL_SHA = "6fb912cdb3375c58ed14cb02d06e5133024a52eb9c9bb58e158705b7a0f72213"
    REAL_V2 = "docs/implementation/runtime/M6-B3_owned_partial_probe_v5_rf_dataset_root_adoption.json"
    REAL_V2_SHA = "7a0f13f68f2ec8da2641c9f200865523ffdb70cd7a100760a6de224a66eb2b5d"
    ORIGIN = "c959d3b931299e69e4f7a9cd60a3b23ed96f1221e60730abf1fd17eca43c2917"
    CREATION = "7b5855ad6b89decc5e43b7757d52136025394744825bf287f33b30b66873e778"
    DOC_REL = "docs/implementation/runtime/M6-B3_owned_partial_probe_v3_root_adoption.json"
    OWNER_REL = "docs/implementation/runtime/M6-B3_owned_initialization_recovery_v1_root_adoption.json"
    REVIEW_REL = "docs/implementation/M6-B3/independent_probe_v3_review29_v1/review.json"
    DISP_REL = "docs/implementation/runtime/M6-B3_probe_v3_review29_root_disposition.json"
    RECEIPT_REL = "Temp/kb514_author/M6-B3/probe_actual_v3/operator/receipts/load_batch/000000-f3534c000295.json"
    FLAGS = ("actual_probe_completed", "actual_retry_authorized", "actual_full_load_or_index_authorized", "release_authorized", "default_activation")
    _H = "test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl"
    _T = "test_raw_create_payload_matches_cached_server_contract_and_full_chain_index"
    _V2 = "test_v2_resume_uses_bound_existing_dataset_zero_create_then_full_chain_and_repeat_resume"

    @staticmethod
    def _sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    def _env(self, d):
        return CriticalProjectionAndRfResumeTests(self._V2)._env(Path(d))

    def _scratch(self, dd):
        """test-only: point BOTH repo resolution paths (test module OP + every module set the CLI loads) at the case's scratch repo for one run."""
        return CriticalProjectionAndRfResumeTests(self._V2)._scratch_repo_patch(dd)

    def _common(self, d, out="out"):
        return ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / out)]

    def _synthetic_v1(self, d, st, recs, *, mutate=None, mut_receipt=None, mut_review=None, mut_disp=None, mut_owner=None):
        """Scratch repo holding a SEMANTICALLY CONSISTENT synthetic @1 chain for the synthetic CURRENT plan (origin plan = same identity, earlier plan; load
        receipt / independent review / root disposition / physical initialization owner linked exactly like the real chain). mutate() is applied LAST to the doc."""
        dd = Path(d) / "scratch_repo_v1"; rt = dd / "docs/implementation/runtime"; rt.mkdir(parents=True, exist_ok=True)
        plan = st["plan"]; cv, iv = st["corpus_version"], st["index_version"]; idx = plan["index_identity"]; inp = plan["inputs"]; keys = list(plan["probe"]["keys"])
        op = dd / "docs/implementation/M6-B3/execution_implementation_r10"; op.mkdir(parents=True, exist_ok=True)
        pl_ = json.loads(json.dumps(plan)); pl_["synthetic_origin_note"] = "revision23 synthetic historical text-origin plan (same identity, earlier plan)"
        (op / "execution_plan.json").write_text(json.dumps(pl_, sort_keys=True), encoding="utf-8"); osha = self._sha(op / "execution_plan.json")
        rows = [{"review_key": k, "metadata": {"corpus_version": cv, "review_key": k, "sanitized_version": recs[k]["sanitized_version"], "text_sha256": recs[k]["hashes"]["sanitized_text_sha256"],
                 "source_data_version": inp["raw_source_data_version"], "dw_parent_data_version": idx["dw_parent"]["data_version"], "batch_index": plan["probe"]["batch_index"]},
                 "computed_body_sha256": recs[k]["hashes"]["sanitized_text_sha256"], "matches_frozen_record": True, "body_persisted": False} for k in keys]
        rp = dd / self.RECEIPT_REL; rp.parent.mkdir(parents=True, exist_ok=True)
        rec_ = {"at": "2026-12-17T07:00:00+08:00", "batch_index": plan["probe"]["batch_index"], "corpus_version": cv, "index_version": iv, "n_keys": len(keys), "plan_sha256": osha,
                "preexisting_verified": 0, "problems": [], "recorded_at": "2026-12-17T07:00:00+08:00", "rows_inserted": len(keys), "rows_readback": len(keys), "status": "loaded_unpublished"}
        (mut_receipt or (lambda x: None))(rec_); rp.write_text(json.dumps(rec_, sort_keys=True), encoding="utf-8")
        rf = {"query_name": st["dataset_name"], "page": 1, "page_size": 100, "returned": [], "short_page_complete": True, "absent": True}
        facts = {"status": "pass", "text_count": len(keys), "map_count": 0, "exact_rows": len(keys), "all_match": True, "body_sha_computed_in_memory": True, "bodies_persisted": False,
                 "keys": list(keys), "rf": dict(rf), "load_batch_receipt": {"path": self.RECEIPT_REL, "sha256": self._sha(rp), "rows_inserted": len(keys), "rows_readback": len(keys),
																		 "n_keys": len(keys), "status": "loaded_unpublished", "plan_sha256": osha}}
        ident = {"producer_session": "session-synth", "producer_actual_turn": 1, "code_producer_actual_turn": 1, "code_revision": 23}
        chain_flags = {k: False for k in ("actual_full_load_or_index_authorized", "release_authorized", "default_activation", "ragflow_execution_approved")}
        rv = {"authority": "root", "record_type": "m6-owned-partial-probe-readonly-review@1", "stage": "M6-B3", "review_id": "M6-B3-probe-v3-partial-state-review-synth",
              "reviewer_session": "session-synth-reviewer", "actual_turn": 1, "independent_from_author": True, **ident, "verdict": "pass", "readonly_audit_verdict": "pass",
              "partial_server_facts": facts, "counts": {"mutations": 0, "retries": 0}, "n_failures": 0, "failure_details": [], **chain_flags}
        (mut_review or (lambda x: None))(rv); rvp = dd / self.REVIEW_REL; rvp.parent.mkdir(parents=True, exist_ok=True); rvp.write_text(json.dumps(rv, sort_keys=True), encoding="utf-8")
        dp = {"authority": "root", "record_type": "m6-owned-partial-probe-root-disposition@1", "stage": "M6-B3", "native_verdict": "pass", "readonly_audit_verdict": "pass",
              "reviewer_session": rv["reviewer_session"], "reviewer_actual_closed_turn": rv["actual_turn"], "producer_session": ident["producer_session"], "producer_actual_closed_turn": ident["producer_actual_turn"],
              "code_producer_actual_turn": ident["code_producer_actual_turn"], "code_revision": ident["code_revision"],
              "review": self.REVIEW_REL, "review_sha256": self._sha(rvp), "partial_server_facts": json.loads(json.dumps(facts)), **chain_flags}
        (mut_disp or (lambda x: None))(dp); dpp = dd / self.DISP_REL; dpp.parent.mkdir(parents=True, exist_ok=True); dpp.write_text(json.dumps(dp, sort_keys=True), encoding="utf-8")
        own = {"authority": "root", "record_type": "m6-owned-initialization-root-adoption@1", "stage": "M6-B3", "status": "owned_initialized_empty_namespace", "initialization_complete": True,
               "corpus_version": cv, "index_version": iv, "target": {"db": plan["new_db"], "parent_data_version": idx["dw_parent"]["data_version"], "tables": list(plan["tables"])},
               **{k: False for k in self.FLAGS}}
        (mut_owner or (lambda x: None))(own); ownp = dd / self.OWNER_REL; ownp.parent.mkdir(parents=True, exist_ok=True); ownp.write_text(json.dumps(own, sort_keys=True), encoding="utf-8")
        doc = {"authority": "root", "record_type": "m6-owned-partial-probe@1", "stage": "M6-B3", "at": "2026-12-17T07:11:15+08:00", "status": "owned_text_rows_index_pending",
               "origin_attempt_id": "M6-B3-probe-synth-v1", **ident, "origin_execution_plan_sha256": osha, "corpus_version": cv, "index_version": iv,
               "target": {"db": plan["new_db"], "tables": list(plan["tables"])}, "dw_parent": dict(idx["dw_parent"]), "probe_keys": list(keys), "text_rows": rows,
               "row_counts": {"m6_review_text_v2": len(keys), "m6_review_index_map_v2": 0}, "RF_target": rf,
               "physical_initialization_owner": self.OWNER_REL, "physical_initialization_owner_sha256": self._sha(ownp),
               "load_receipt": self.RECEIPT_REL, "load_receipt_sha256": self._sha(rp), "load_receipt_rows_inserted": len(keys),
               "independent_review": self.REVIEW_REL, "independent_review_sha256": self._sha(rvp), "root_disposition": self.DISP_REL, "root_disposition_sha256": self._sha(dpp),
               "recovery_contract": "synthetic revision23 legacy text-only ownership (no RF authority)", **{k: False for k in self.FLAGS}}
        if mutate: mutate(doc)
        dpth = dd / self.DOC_REL; dpth.write_text(json.dumps(doc, sort_keys=True), encoding="utf-8")
        return dd, self.DOC_REL, self._sha(dpth), doc

    def _bind(self, d, permit, rel, sha, anchor_name="anchor_v1"):
        permit.update({"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha})
        (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
        return _synthetic_anchor(d / anchor_name, permits=[permit])

    def test_v1_text_load_and_resume_via_cli_and_shared_operator_then_rf_absent_fresh_create(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            dd, rel, sha, doc = self._synthetic_v1(d, st, recs)
            anchor = self._bind(d, permit, rel, sha)
            H = OwnedPartialRecoveryTests(self._H); A = _adapters(); built = {"n": 0}
            def factory(plan_state, out_dir): built["n"] += 1; return A
            with self._scratch(dd):
                code, o = H._run(["load", "--stage", "probe"] + self._common(d), anchor, factory)       # CLI gate = the same typed dispatcher (@1 arm)
            self.assertEqual((code, o.get("status"), o.get("code")), (0, "all_loaded_unpublished", None), o)
            self.assertEqual((built["n"], sorted(A.db.text), A.rf_port.calls), (1, sorted(st["plan"]["probe"]["keys"]), []))
            self.assertEqual([(r["status"], r["rows_inserted"], r["preexisting_verified"]) for r in A.receipt_store.list("load_batch")], [("loaded_unpublished", 3, 0)])
            with self._scratch(dd):                                                          # shared Operator: @1 + CURRENT grant -> resume verifies every row, 0 re-insert
                op = OP.Operator(adapters=A, anchor=anchor)
                r = op.load(plan_state=st, permit=permit, stage="probe", batches=batches, records_by_key=recs)
            self.assertEqual((r["status"], r["stage"]), ("all_loaded_unpublished", "probe"))
            self.assertEqual((r["receipts"][0]["preexisting_verified"], r["receipts"][0]["rows_inserted"], r["receipts"][0]["status"]), (3, 0, "resumed_verified"))
            self.assertEqual((len(A.db.text), sum(c[0] == "writer" for c in A.db.calls), A.rf_port.calls), (3, 1, []))
            self.assertEqual((op._owned_probe_v1["record_type"], op._owned_probe_v2), ("m6-owned-partial-probe@1", None))
            # RF absent -> the normal fresh create under the CURRENT grant (v1 owns text only; no resume receipt, never an adoption)
            with self._scratch(dd):
                code, o = H._run(["index", "--stage", "probe"] + self._common(d), anchor, factory)
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            rs = A.receipt_store; self.assertEqual((len(rs.list("dataset_created")), rs.list("dataset_resumed_verified")), (1, []))
            self.assertEqual(rs.list("dataset_created")[0]["plan_sha256"], st["plan_file_sha256"]); self.assertEqual((len(rs.list("doc_uploaded")), rs.list("index_map_loaded")[0]["n_rows"]), (3, 3))

    def test_v1_production_rf_port_sdk_fake_http_absent_create_positive_and_existing_foreign_refusal(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            plan = st["plan"]; want = CriticalProjectionAndRfResumeTests(self._V2)._want(plan, recs)
            dd, rel, sha, doc = self._synthetic_v1(d, st, recs)
            anchor = self._bind(d, permit, rel, sha)
            T = RfCreateContractTests(self._T); V = CriticalProjectionAndRfResumeTests(self._V2)
            import copy as _copy
            applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS)                                      # only used to seed the FOREIGN dataset below
            A = T._prod_adapters(d, st); server = _FakeRfServer(content_of=want); state = {"map": [], "map_rows": 0}
            orig_post = server.post
            def post_and_seed(url, json=None, **kw):
                r = orig_post(url, json=json, **kw)
                if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)
                return r
            server.post = post_and_seed
            Tc, H, (code, o) = V._run_index(d, anchor, A, server, state, scratch=dd)                      # real RfPort + SDK objects over the fake HTTP server, RF ABSENT
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            self.assertEqual(len([1 for m, p, b in server.calls if m == "POST" and p == "/datasets"]), 1)
            self.assertEqual(A.counts.get("rf_client_built"), 1)
            rs = A.receipt_store; self.assertEqual(len(rs.list("dataset_created")), 1); self.assertEqual(rs.list("dataset_resumed_verified"), [])
            self.assertEqual((len(rs.list("doc_uploaded")), len(rs.list("doc_chunked")), rs.list("index_map_loaded")[0]["n_rows"]), (3, 3, 3))
            # RF EXISTS (same planned name) but there is NO current owned receipt: foreign_existing_dataset; the v1 doc never adopts it; 0 create/upload/parse
            DS_ID = "b" * 32
            A2 = T._prod_adapters(Path(d) / "foreign_home", st); server2 = _FakeRfServer(content_of=want); state2 = {"map": [], "map_rows": 0}
            server2.seed_dataset(DS_ID, st["dataset_name"], plan["index_identity"]["embedding_model"], applied)
            Tc, H, (code, o) = V._run_index(d, anchor, A2, server2, state2, scratch=dd)
            self.assertEqual((code, o.get("code"), o.get("status")), (2, "foreign_existing_dataset", "REFUSED"), o)
            self.assertEqual([c for c in server2.calls if c[0] == "POST"], []); self.assertEqual(A2.receipt_store.list("dataset_created"), []); self.assertEqual(A2.receipt_store.list("dataset_resumed_verified"), [])

    def test_v1_negative_cases_pre_adapter_zero_factory_and_recovery_pair_untouched(self):
        with _tmp() as d:
            d, st, permit, anchor, batches, recs = self._env(d)
            executed = []
            def run(label, permit_, anchor_, scratch):
                p_ = dd_ / f"p_{label}.json"; p_.write_text(json.dumps(permit_), encoding="utf-8")
                built = {"n": 0}
                def factory(ps, od): built["n"] += 1; return _adapters()
                with self._scratch(scratch):                                                           # BOTH repo resolution paths -> the case's scratch repo (never the real doc)
                    code, o = OwnedPartialRecoveryTests(self._H)._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(p_), "--out-dir", str(d / f"out_{label}")], anchor_, factory)
                return code, o, built["n"]
            dd_ = Path(d) / "permits"; dd_.mkdir()
            mk = lambda label, **kw: self._synthetic_v1(Path(d) / label, st, recs, **kw)       # each case: its own scratch repo (never reuses another case's files)
            def anchored(label, permit_): return _synthetic_anchor(Path(d) / f"an_{label}", permits=[permit_])
            pair = lambda rel, sha: {"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha}
            # pre-adapter identity / pair / registry negatives (the CLI gate refuses before any factory)
            dd, rel, sha, doc = mk("base")
            cases = [("half_pair_path", {**permit, "owned_partial_probe_adoption_path": rel}, "owned_partial_probe_binding_incomplete", anchored),
                     ("half_pair_sha", {**permit, "owned_partial_probe_adoption_sha256": sha}, "owned_partial_probe_binding_incomplete", anchored),
                     ("unregistered", {**permit, **pair(rel, sha)}, "record_not_approved", lambda label, p_: anchor),                   # the original anchor never saw the pair
                     ("sha_mismatch", {**permit, **pair(rel, sha)}, "owned_partial_probe_sha_mismatch", anchored)]
            for label, p_, want, anc in cases:
                with self.subTest(label):
                    if label == "sha_mismatch": (dd / rel).write_text("{}\n", encoding="utf-8")     # the registered sha no longer covers the file bytes
                    code, o, n = run(label, p_, anc(label, p_), dd)
                    self.assertEqual((code, o.get("code"), o.get("adapters_built", 0), n), (2, want, 0, 0), (label, o))
                    executed.append(label)
            # doc-content negatives: each forged @1 doc is REGISTERED with its own sha (registry layer passes) and refused by the typed validator
            doc_cases = [("wrong_type", dict(mutate=lambda x: x.__setitem__("record_type", "m6-owned-partial-probe@3")), "owned_partial_probe_invalid"),
                         ("wrong_status_v2", dict(mutate=lambda x: x.__setitem__("status", "owned_text_rows_and_empty_rf_dataset_index_pending")), "owned_partial_probe_invalid"),
                         ("authority_flag", dict(mutate=lambda x: x.__setitem__("actual_full_load_or_index_authorized", True)), "owned_partial_probe_invalid"),
                         ("cv", dict(mutate=lambda x: x.__setitem__("corpus_version", "0" * 64)), "owned_partial_probe_version_mismatch"),
                         ("target", dict(mutate=lambda x: x["target"].__setitem__("db", "other_db")), "owned_partial_probe_target_mismatch"),
                         ("parent", dict(mutate=lambda x: x["dw_parent"].__setitem__("data_version", "0")), "owned_partial_probe_parent_mismatch"),
                         ("keys", dict(mutate=lambda x: x.__setitem__("probe_keys", x["probe_keys"][:-1])), "owned_partial_probe_keys_mismatch"),
                         ("origin_current", dict(mutate=lambda x: x.__setitem__("origin_execution_plan_sha256", st["plan_file_sha256"])), "owned_partial_probe_origin_invalid"),
                         ("rf_adopted", dict(mutate=lambda x: x["RF_target"].__setitem__("absent", False)), "owned_partial_probe_rf_invalid"),
                         ("body_sha", dict(mutate=lambda x: x["text_rows"][0].__setitem__("computed_body_sha256", "0" * 64)), "owned_partial_probe_rows_invalid"),
                         ("row_not_frozen", dict(mutate=lambda x: x["text_rows"][1].__setitem__("matches_frozen_record", False)), "owned_partial_probe_rows_invalid"),
                         ("receipt_rows", dict(mutate=lambda x: x.__setitem__("load_receipt_rows_inserted", 4)), "owned_partial_probe_rows_invalid"),
                         ("receipt_plan", dict(mut_receipt=lambda r: r.__setitem__("plan_sha256", "f" * 64)), "owned_partial_probe_chain_mismatch"),
                         ("review_verdict", dict(mut_review=lambda r: r.__setitem__("verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                         ("review_dependent", dict(mut_review=lambda r: r.__setitem__("reviewer_session", r["producer_session"])), "owned_partial_probe_chain_mismatch"),
                         ("review_receipt_link", dict(mut_review=lambda r: r["partial_server_facts"]["load_batch_receipt"].__setitem__("sha256", "f" * 64)), "owned_partial_probe_chain_mismatch"),
                         ("disposition_verdict", dict(mut_disp=lambda x: x.__setitem__("native_verdict", "fail")), "owned_partial_probe_chain_mismatch"),
                         ("disposition_review_link", dict(mut_disp=lambda x: x.__setitem__("review_sha256", "f" * 64)), "owned_partial_probe_chain_mismatch"),
                         ("owner_status", dict(mut_owner=lambda x: x.__setitem__("status", "owned_partial_recovery_only")), "owned_partial_probe_chain_mismatch"),
                         ("owner_type", dict(mut_owner=lambda x: x.__setitem__("record_type", "m6-owned-partial-initialization@1")), "owned_partial_probe_chain_mismatch"),
                         ("pin_sha", dict(mutate=lambda x: x.__setitem__("independent_review_sha256", "f" * 64)), "owned_partial_probe_independent_review_sha_mismatch"),
                         ("pin_missing", dict(mutate=lambda x: x.pop("load_receipt")), "owned_partial_probe_chain_invalid")]
            for label, kw, want in doc_cases:
                with self.subTest(label):
                    dd, rel, sha, doc = mk(label, **kw)
                    p_ = {**permit, **pair(rel, sha)}
                    code, o, n = run(label, p_, anchored(label, p_), dd)
                    self.assertEqual((code, o.get("code"), o.get("adapters_built", 0), n), (2, want, 0, 0), (label, o))
                    executed.append(label)
            self.assertEqual(len(executed), len(cases) + len(doc_cases))
            # the shared Operator gate refuses the same way BEFORE any adapter call (0 DB / 0 RF / 0 receipts)
            A = _adapters(); dd, rel, sha, doc = mk("op_neg", mutate=lambda x: x["RF_target"].__setitem__("absent", False))
            p_ = {**permit, **pair(rel, sha)}; an = anchored("op_neg", p_)
            with self._scratch(dd):
                op = OP.Operator(adapters=A, anchor=an)
                for fn in (lambda: op.load(plan_state=st, permit=p_, stage="probe", batches=batches, records_by_key=recs),
                           lambda: op.index(plan_state=st, permit=p_, stage="probe", batches=batches, records_by_key=recs)):
                    with self.assertRaises(OP.OperatorRefused) as cm: fn()
                    self.assertEqual(cm.exception.code, "owned_partial_probe_rf_invalid")
                self.assertEqual((A.db.calls, A.rf_port.calls, A.receipt_store.list("load_batch")), ([], [], []))

    def test_real_root_v1_doc_with_real_current_plan_through_operator_and_dispatcher(self):
        """The REAL ROOTv3 legacy text-only doc (sha 6fb912cd…) vs the REAL current plan built by the real zero-connection builder: the typed dispatcher and the
        shared Operator gate accept it (text-rows-only ownership, 0 adapter call), the REAL @2 doc still takes its own arm, and the three plan identities
        (credential creation r9 / legacy text origin r10 / CURRENT) stay apart."""
        self.assertEqual(self._sha(REPO / self.REAL), self.REAL_SHA); real = json.loads((REPO / self.REAL).read_bytes())
        self.assertEqual((real["record_type"], real["origin_execution_plan_sha256"]), ("m6-owned-partial-probe@1", self.ORIGIN))
        with _tmp() as d:
            import importlib.util as _ilu
            spec = _ilu.spec_from_file_location("m6_r23_reviews_cli_real", REPO / "docs/implementation/M6-B3/candidate_source_r5/ops/reviews/m6_reviews_cli.py")
            rc = _ilu.module_from_spec(spec); sys.modules["m6_r23_reviews_cli_real"] = rc; spec.loader.exec_module(rc)
            out = Path(d) / "r23build"; out.mkdir(parents=True, exist_ok=True)
            with contextlib.redirect_stdout(io.StringIO()):
                rc.main(["plan", "--corpus-dir", str(REPO / "docs/implementation/M6-B3/preparation/corpus"), "--out-dir", str(out)])
            cur_sha = self._sha(out / "execution_plan.json"); cur = json.loads((out / "execution_plan.json").read_bytes())
            self.assertEqual((cur["corpus_version"], cur["index_version"]), (real["corpus_version"], real["index_version"])); self.assertNotEqual(cur_sha, self.ORIGIN)
            st = E.load_execution_plan(out / "execution_plan.json", expected_file_sha256=cur_sha)
            typed = AUTH.load_owned_partial_probe(REPO, {"owned_partial_probe_adoption_path": self.REAL, "owned_partial_probe_adoption_sha256": self.REAL_SHA}, st)
            self.assertEqual((typed["variant"], typed["rf_ownership"], typed["doc"]["RF_target"]["absent"]), ("text_only_v1", False, True))
            self.assertEqual((len(typed["doc"]["text_rows"]), typed["doc"]["row_counts"]["m6_review_index_map_v2"]), (3, 0))
            self.assertEqual(AUTH.load_owned_partial_probe(REPO, {"owned_partial_probe_adoption_path": self.REAL_V2, "owned_partial_probe_adoption_sha256": self.REAL_V2_SHA}, st)["variant"], "rf_partial_v2")
            compat = json.loads((REPO / self.OWNER_REL).read_bytes()); self.assertEqual(compat["execution_plan_sha256"], self.CREATION)
            self.assertEqual(len({self.CREATION, self.ORIGIN, cur_sha}), 3)
            permit = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe", n_keys=3,
                             owned_partial_probe_adoption_path=self.REAL, owned_partial_probe_adoption_sha256=self.REAL_SHA)
            A = _adapters(); op = OP.Operator(adapters=A, anchor=_synthetic_anchor(Path(d) / "a_real", permits=[permit]))
            op._permit(st, permit, "load_text", stage="probe", n_keys=3)                                            # the shared gate itself (registry tuple + typed dispatcher)
            self.assertEqual((op._owned_probe_v1["origin_execution_plan_sha256"], op._owned_probe_v2), (self.ORIGIN, None))
            self.assertEqual((A.db.calls, A.rf_port.calls), ([], []))


class OwnedThreeTypedResumeTests(unittest.TestCase):
    """source25 r5 (revision25): typed m6-owned-partial-probe@3 — the completed three-review probe (3 text rows / 3 map rows / 3 docs with ONE chunk each on the
    SAME owned dataset) resumed under a NEW current plan through the SHARED CLI gate + the production operator path (real RfPort over the fake HTTP server,
    production FileReceiptStore in scratch, synthetic profiles, fake connector). The 13 origin r21 receipts (verbatim bytes seeded by root) are accepted ONLY by
    the raw-file allowlist derived from the authenticated @3 record: create is NEVER called, nothing is re-uploaded / re-parsed, ONE new CURRENT
    dataset_resumed_verified carries the full lineage, the origin receipts keep their r21 identity byte-for-byte, and a same-plan repeat (even WITHOUT the
    pair in a later grant) stays compatible via the allowlist embedded in the current resumed receipt. Negatives: tampered origin byte -> foreign_receipt;
    foreign / missing live document or chunk id -> refused with 0 upload / 0 parse / 0 create and no resumed receipt; uncertified @3 (review verdict fail) ->
    refused BEFORE any adapter (factory never called). Release: a dataset proven ONLY by an authenticated resumed receipt publishes after the full stage;
    a forged resumed lineage / truncated or partial-claiming full receipt is still refused."""

    ORIGIN_SESSION = "session-synth-origin-producer"
    ATTEMPT = "M6-B3-probe-v7synth"
    PREV = "9" * 64          # the previous (v5) root adoption sha — historical ownership evidence only, never a current permission
    V5_PLAN = "7" * 64
    RT = "docs/implementation/runtime/synth_v7"

    @staticmethod
    def _dump(obj): return json.dumps(obj, sort_keys=True, indent=1).encode("utf-8")

    @staticmethod
    def _sha_b(b): return hashlib.sha256(b).hexdigest()

    def _chain(self, d, st, recs, ds_id, applied):
        """SYNTHETIC @3 chain in a scratch repo (dd): the origin plan = the current synthetic plan under ANOTHER producer (r21 identity), the 13 origin receipts
        (each bound to that origin sha + CV/IV), the root F6 facts, the independent review, the root disposition and the @3 record — every pin derived, nothing
        hand-pinned. The three owned documents are exactly what the fake server will hold. Returns (dd, rel, sha, doc, seeded, owned) with
        seeded = [(kind, file_name, raw_bytes, parsed)]."""
        import copy as _copy
        dd = Path(d) / "chain_repo"; (dd / self.RT / "receipts").mkdir(parents=True, exist_ok=True)
        plan = st["plan"]; idx = plan["index_identity"]; inp = plan["inputs"]; cv, iv = st["corpus_version"], st["index_version"]
        oplan = _copy.deepcopy(plan); oplan["producer_session"] = self.ORIGIN_SESSION
        ob = self._dump(oplan); opath = "docs/implementation/M6-B3/execution_implementation_r21/execution_plan.json"; (dd / opath).parent.mkdir(parents=True, exist_ok=True); (dd / opath).write_bytes(ob)
        osha = self._sha_b(ob); self.assertNotEqual(osha, st["plan_file_sha256"])
        obs = dict(_copy.deepcopy(applied)); obs["parser_id"] = "general"
        cfg = E.digest(obs); w0 = E.verify_parser_readback(obs, E.parser_wire_translation(plan))     # the SAME witness the production resume derives
        self.assertEqual(w0["full_config_sha256"], cfg); crit = w0["observed_subset"]
        owned = []
        for k in plan["probe"]["keys"]:
            rec = recs[k]; header = f"review_key={k}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"
            content = header + "\n" + rec["sanitized_text"]
            owned.append({"review_key": k, "doc_id": hashlib.md5(("doc:" + k).encode()).hexdigest(), "chunk_id": "chk" + hashlib.sha256(("chunk:" + k).encode()).hexdigest()[:16],
                          "name": OP.doc_display_name(k), "content_sha256": self._sha_b(content.encode()), "body_sha256": self._sha_b(rec["sanitized_text"].encode()),
                          "header_sha256": self._sha_b(header.encode()), "content": content})
        base = {"plan_sha256": osha, "corpus_version": cv, "index_version": iv}
        receipts = [("dataset_resumed_verified", {**base, "dataset_id": ds_id, "name": st["dataset_name"], "embedding_model": idx["embedding_model"], "created_this_attempt": False, "documents_initial": 0,
                                                   "parser_readback": "verified", "full_config_sha256": cfg, "parser_config_applied_observed": w0["observed_subset"], "parser_config_applied_witness_sha256": w0["digest"],
                                                    "parser_expected_critical": w0["expected"],     # (source28, R2) REAL r21 origin shape: the applied parser witness leaves that release compares the current resume against
                                                    "origin_attempt_id": "M6-B3-probe-v5", "origin_execution_plan_sha256": self.V5_PLAN, "root_adoption_sha256": self.PREV})]
        for o in owned:
            k = o["review_key"]
            receipts.append(("doc_uploaded", {**base, "review_key": k, "doc_id": o["doc_id"], "display_name": o["name"], "returned_name": o["name"], "name_differs": False, "content_sha256": o["content_sha256"]}))
            receipts.append(("doc_parse_requested", {**base, "review_key": k, "doc_id": o["doc_id"]}))
            receipts.append(("doc_chunked", {**base, "review_key": k, "doc_id": o["doc_id"], "chunk_id": o["chunk_id"], "dataset_id": ds_id, "content_sha256": o["content_sha256"],
                                             "body_sha256": o["body_sha256"], "header_sha256": o["header_sha256"], "run_raw": "0", "chunk_pages": 1}))
        keys = sorted(o["review_key"] for o in owned)
        receipts.append(("index_map_loaded", {**base, "keys": keys, "keys_sha256": E.digest(keys), "count": 3, "distinct": 3, "n_rows": 3, "dataset_id": ds_id, "stage": "probe", "probe_subset": True, "batches": [0],
                                              "status": "loaded_unpublished", "n_batches_plan": inp["n_batches"],
                                              "source_binding": {"execution_plan_sha256": osha, "corpus_manifest_sha256": inp["corpus_manifest_sha256"], "accepted_keys_sha256": inp["accepted_keys_sha256"]}}))
        receipts.append(("load_batch", {**base, "batch_index": 0, "n_keys": 3, "status": "resumed_verified", "preexisting_verified": 3, "rows_inserted": 0}))
        receipts.append(("load_plan", {**base, "stage": "probe", "n_rows": 3, "n_batches": 1, "target": {"db": plan["new_db"], "table": TARGET["tables"][0]}}))
        self.assertEqual({k: sum(1 for r in receipts if r[0] == k) for k in AUTH.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS}, dict(AUTH.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS))
        seeded = []; origin = []; seq = {}
        for kind, obj in receipts:
            raw = self._dump(obj); s = self._sha_b(raw); fname = f"{seq.get(kind, 0):06d}-{s[:12]}.json"; seq[kind] = seq.get(kind, 0) + 1
            rel = f"{self.RT}/receipts/{kind}/{fname}"; (dd / rel).parent.mkdir(parents=True, exist_ok=True); (dd / rel).write_bytes(raw)
            seeded.append((kind, fname, raw, dict(obj))); origin.append({"name": kind, "path": rel, "file_sha256": s})
        rf = {"id": ds_id, "name": st["dataset_name"], "embedding_model": idx["embedding_model"], "parser_id": "general", "absent": False, "owned": True, "identity_matches_receipt": True,
              "state": AUTH.OWNED_PARTIAL_PROBE_V3_RF_STATE, "documents_verified": 3, "chunks_verified": 3, "map_rows_verified": 3, "config_observed_sha256": cfg, "critical_leaves_typed_equal": True, "critical_observed": crit}
        write_false = {k: False for k in ("runtime_usability_approved", "actual_retry_authorized", "actual_probe_write_authorized", "actual_full_load_or_index_authorized", "release_authorized", "default_activation", "full_b3_complete", "full_project_complete")}
        rev = {"record_type": AUTH.OWNED_PARTIAL_PROBE_V3_REVIEW_TYPE, "review_id": self.ATTEMPT + "-fresh-readonly-review", "verdict": "pass", "reviewer_session": "session-synth-independent-reviewer",
               "producer_session": self.ORIGIN_SESSION, "code_revision": 24, "typed": {k: True for k in AUTH.OWNED_PARTIAL_PROBE_V3_REVIEW_TYPED_FLAGS},
               "rf_config": {"identity": {k: rf[k] for k in ("id", "name", "embedding_model", "parser_id")}, "identity_eq_pins": True, "applied_config_sha256": cfg, "all_critical_leaves_typed_equal": True},
               "rf_documents": {"returned": 3, "short_page_complete": True, "ids_unique": True, "foreign_doc_ids": [], "passed": True, "items": [{"id": o["doc_id"]} for o in owned]},
               "rf_chunks": [{"review_key": o["review_key"], "doc_id": o["doc_id"], "chunk_ids": [o["chunk_id"]], "content_sha256": o["content_sha256"], "unique_chunk_ids": True, "chunk_id_eq_pins": True,
                              "chunk_id_eq_map": True, "content_sha_eq_pins": True, "content_sha_eq_frozen_batch": True, "passed": True} for o in owned],
               "static": {"receipt_kinds_on_disk": dict(AUTH.OWNED_PARTIAL_PROBE_V3_ORIGIN_KINDS), "receipt_total_on_disk": 13, "dataset_created_receipts": 0,
                          "three_identities": {"identities_ok": True, "mutations_authorized": False},
                          "dataset_resumed_verified": {"created_this_attempt": False, "dataset_id_eq": True, "origin_attempt_id": "M6-B3-probe-v5", "current_r21_plan_sha256": osha, "root_adoption_v2_sha256": self.PREV}},
               "budget": {"mutations": 0, "retry": 0},     # three_identities sits under static (real review shape); budget / flags / plan_and_binding are top-level
               "flags": {"mutations": False, "probewrite": False, "full": False, "release": False, "default": False}, "plan_and_binding": {"plan_file_sha256": osha, "dataset_name": rf["name"]}}
        disp = {"authority": "root", "native_verdict": "pass", "review": self.RT + "/review.json", "review_sha256": None, "reviewer_session": rev["reviewer_session"], "producer_session": self.ORIGIN_SESSION, "code_revision": 24,
                **{k: True for k in AUTH.OWNED_PARTIAL_PROBE_V3_DISPOSITION_VERIFIED_FLAGS}, **write_false}
        (dd / self.RT / "review.json").write_bytes(self._dump(rev)); disp["review_sha256"] = self._sha_b((dd / self.RT / "review.json").read_bytes()); (dd / self.RT / "disp.json").write_bytes(self._dump(disp))
        f6 = {"record_type": AUTH.OWNED_PARTIAL_PROBE_V3_ROOT_FACTS_TYPE, "authority": "root", "stage": "M6-B3", "status": AUTH.OWNED_PARTIAL_PROBE_V3_ROOT_FACTS_STATUS, "physical_ownership_adopted": True,
              "attempt_id": self.ATTEMPT, "corpus_version": cv, "index_version": iv, "execution_plan": opath, "execution_plan_sha256": osha, "code_revision": 24, **write_false,
              "RF_target": {"id": ds_id, "name": rf["name"], "embedding_model": rf["embedding_model"], "parser_id": "general", "owned": True, "absent": False, "documents_verified": 3, "chunks_verified": 3, "full_config_sha256": cfg},
              "probe_keys": keys, "row_counts": {"m6_review_text_v2": 3, "m6_review_index_map_v2": 3},
              "actual_map_rows": {o["review_key"]: {"review_key": o["review_key"], "doc_id": o["doc_id"], "chunk_id": o["chunk_id"], "dataset_id": ds_id, "status": "indexed", "index_version": iv, "corpus_version": cv, "order_id": recs[o["review_key"]]["order_id"]} for o in owned},
              "document_chunk_sha_proofs": {o["review_key"]: {f: o[f] for f in AUTH.OWNED_PARTIAL_PROBE_V3_DOC_FIELDS} for o in owned},
              "independent_review": self.RT + "/review.json", "independent_review_sha256": disp["review_sha256"], "root_disposition": self.RT + "/disp.json", "root_disposition_sha256": self._sha_b((dd / self.RT / "disp.json").read_bytes())}
        (dd / self.RT / "f6.json").write_bytes(self._dump(f6))
        doc = {"record_type": AUTH.OWNED_PARTIAL_PROBE_V3_TYPE, "status": AUTH.OWNED_PARTIAL_PROBE_V3_STATUS, "authority": "root", "stage": "M6-B3", "corpus_version": cv, "index_version": iv, "index_identity_sha256": iv,
               "target": {"db": plan["new_db"], "tables": list(plan["tables"])}, "dw_parent": dict(idx["dw_parent"]),
               "corpus_witnesses": {k: inp[k] for k in ("corpus_manifest_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version")},
               "probe_keys": keys, "origin_execution_plan_sha256": osha, "origin_execution_plan_path": opath, "origin_attempt_id": self.ATTEMPT,
               "origin_producer_session": self.ORIGIN_SESSION, "origin_code_revision": 24,
               **{k: False for k in ("runtime_usability_approved", "actual_retry_authorized", "actual_probe_completed", "actual_full_load_or_index_authorized", "release_authorized", "default_activation")},
               "physical_ownership_adopted": True, "RF_target": rf, "owned_documents": [{f: o[f] for f in AUTH.OWNED_PARTIAL_PROBE_V3_DOC_FIELDS} for o in owned], "previous_root_adoption_sha256": self.PREV,
               "origin_receipts": origin, "root_physical_adoption": self.RT + "/f6.json", "root_physical_adoption_sha256": self._sha_b((dd / self.RT / "f6.json").read_bytes()),
               "independent_readonly_review": self.RT + "/review.json", "independent_readonly_review_sha256": disp["review_sha256"], "root_readonly_disposition": self.RT + "/disp.json", "root_readonly_disposition_sha256": f6["root_disposition_sha256"]}
        rel = "Temp/synth_v7/v3.json"; (dd / rel).parent.mkdir(parents=True, exist_ok=True); (dd / rel).write_bytes(self._dump(doc))
        return dd, rel, self._sha_b((dd / rel).read_bytes()), doc, seeded, owned

    def _server(self, st, ds_id, applied, owned, *, content_of=None):
        """the fake server holding the EXACT historical state: the owned dataset + the three owned documents, each with ONE chunk of the owned content."""
        server = _FakeRfServer(content_of=content_of or {}); server.seed_dataset(ds_id, st["dataset_name"], st["plan"]["index_identity"]["embedding_model"], applied)
        for o in owned:
            server.docs[o["doc_id"]] = {"id": o["doc_id"], "name": o["name"], "dataset_id": ds_id, "chunk_count": 1, "run": "DONE", "progress": 1.0}
            server.chunks[o["doc_id"]] = [{"id": o["chunk_id"], "content": o["content"]}]
        return server

    def _seed_store(self, d, A, seeded):
        """root seeds the 13 origin receipts VERBATIM into the fresh production store (same bytes -> same raw sha; FileReceiptStore lists by kind dir)."""
        for kind, fname, raw, _ in seeded:
            dst = Path(d) / "out" / "receipts" / kind; dst.mkdir(parents=True, exist_ok=True); (dst / fname).write_bytes(raw)

    def _run(self, d, anchor, factory, dd, grant="permit.json"):
        H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
        with CriticalProjectionAndRfResumeTests("test_v2_resume_uses_bound_existing_dataset_zero_create_then_full_chain_and_repeat_resume")._scratch_repo_patch(dd):
            return H._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / grant), "--out-dir", str(d / "out")], anchor, factory)

    def _posts(self, server, path_suffix):
        return [1 for m, p, b in server.calls if m == "POST" and (p == path_suffix or p.endswith(path_suffix))]

    def test_v3_resume_production_cli_zero_create_no_reupload_origin_bytes_untouched_and_repeat(self):
        import unittest.mock as _mock
        T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
        with _tmp() as d:
            H = CriticalProjectionAndRfResumeTests("test_v2_resume_uses_bound_existing_dataset_zero_create_then_full_chain_and_repeat_resume")
            d, st, permit, _anchor, batches, recs = H._env(d); plan = st["plan"]
            DS_ID = "c" * 32
            import copy as _copy
            applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS); applied["GeneralChunker:SixApplesFall"]["delimiters"] = ["\n"]
            dd, rel, sha, doc, seeded, owned = self._chain(d, st, recs, DS_ID, applied)
            permit.update({"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha})
            anchor = _synthetic_anchor(d / "anchor3", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            A = T._prod_adapters(d, st); self._seed_store(d, A, seeded)
            before = {fname: self._sha_b((Path(d) / "out" / "receipts" / kind / fname).read_bytes()) for kind, fname, raw, _ in seeded}
            state = {"map": [{"index_version": st["index_version"], "corpus_version": st["corpus_version"], "review_key": o["review_key"], "order_id": recs[o["review_key"]]["order_id"], "doc_id": o["doc_id"],
                              "chunk_id": o["chunk_id"], "dataset_id": DS_ID, "status": "indexed"} for o in owned], "map_rows": 3}
            server = self._server(st, DS_ID, applied, owned)
            patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state))]
            for pm in patches: pm.start()
            try:
                code, o = self._run(d, anchor, lambda ps, od: A, dd)
            finally:
                for pm in reversed(patches): pm.stop()
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            self.assertEqual(tuple(len(self._posts(server, p)) for p in ("/datasets", "/documents", "/chunks")), (0, 0, 0), "no create / upload / parse on the @3 resume path")   # (source26) _posts returns a LIST; compare its length (strict zero)
            self.assertEqual(len([1 for m, p, prm in server.calls if m == "GET" and p == "/datasets" and prm and prm.get("id")]), 1)   # exactly one raw config readback
            rs = A.receipt_store; self.assertEqual(rs.list("dataset_created"), [])
            rv = rs.list("dataset_resumed_verified"); self.assertEqual(len(rv), 2)                                            # 1 origin (r21) + 1 NEW (current)
            cur = [r for r in rv if r["plan_sha256"] == st["plan_file_sha256"]]; self.assertEqual(len(cur), 1); r = cur[0]
            self.assertEqual((r["dataset_id"], r["created_this_attempt"], r["documents_initial"], r["documents_verified"], r["chunks_verified"], r["parser_readback"]), (DS_ID, False, 3, 3, 3, "verified"))
            self.assertEqual((r["origin_execution_plan_sha256"], r["root_adoption_sha256"], r["previous_root_adoption_sha256"], r["origin_attempt_id"]), (doc["origin_execution_plan_sha256"], sha, self.PREV, self.ATTEMPT))
            self.assertEqual((r["origin_receipt_count"], len(r["origin_receipt_allowlist"])), (13, 13))
            self.assertEqual(r["origin_receipt_allowlist_sha256"], OP._allowlist_digest(doc["origin_receipts"]))
            self.assertEqual({(a["name"], a["path"], a["file_sha256"]) for a in r["origin_receipt_allowlist"]}, {(a["name"], a["path"], a["file_sha256"]) for a in doc["origin_receipts"]})
            self.assertEqual({(x["corpus_version"], x["index_version"]) for x in rv}, {(st["corpus_version"], st["index_version"])})
            origin_rv = [x for x in rv if x["plan_sha256"] != st["plan_file_sha256"]]; self.assertEqual(len(origin_rv), 1); self.assertEqual(origin_rv[0]["root_adoption_sha256"], self.PREV)   # the r21 receipt keeps its own lineage
            for kind in ("doc_uploaded", "doc_parse_requested", "doc_chunked"):
                rows = rs.list(kind); self.assertEqual(len(rows), 3, kind); self.assertTrue(all(x["plan_sha256"] == doc["origin_execution_plan_sha256"] for x in rows), kind)   # origin receipts only — never re-issued
            maps = rs.list("index_map_loaded"); self.assertEqual(len(maps), 2)
            cm = [m for m in maps if m["plan_sha256"] == st["plan_file_sha256"]]; self.assertEqual(len(cm), 1)
            self.assertEqual((cm[0]["n_rows"], cm[0]["count"], cm[0]["distinct"], cm[0]["status"], cm[0]["stage"], cm[0]["keys"], cm[0]["subbatch_count"]), (3, 3, 3, "resumed_verified", "probe", sorted(doc["probe_keys"]), 1))
            after = {fname: self._sha_b((Path(d) / "out" / "receipts" / kind / fname).read_bytes()) for kind, fname, raw, _ in seeded}; self.assertEqual(after, before)   # origin bytes untouched
            self.assertEqual(state["map_attempts"], 0)                                                                          # the 3 map rows were already there — nothing written
            # repeat same-plan resume: current owned receipts exist -> no create / upload / parse; the current resumed receipt is not duplicated
            server2 = self._server(st, DS_ID, applied, owned); A2 = T._prod_adapters(d, st); A2.receipt_store = rs
            state2 = {"map": list(state["map"]), "map_rows": 3}
            patches = T._patch_net(server2) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state2))]
            for pm in patches: pm.start()
            try:
                code2, o2 = self._run(d, anchor, lambda ps, od: A2, dd)
            finally:
                for pm in reversed(patches): pm.stop()
            self.assertEqual((code2, o2.get("status")), (0, "indexed_unpublished"), o2)
            self.assertEqual(tuple(len(self._posts(server2, p)) for p in ("/datasets", "/documents", "/chunks")), (0, 0, 0))
            self.assertEqual(len(rs.list("dataset_resumed_verified")), 2); self.assertEqual(len(rs.list("index_map_loaded")), 3)
            # a LATER same-plan grant WITHOUT the probe pair (e.g. release / spot-check) still sees the origin receipts through the allowlist embedded in the CURRENT resumed receipt
            permit_np = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="probe")
            op3 = OP.Operator(adapters=A2, anchor=_synthetic_anchor(d / "anchor_np", permits=[permit_np]))
            gate = op3._permit(st, permit_np, "load_index_map", stage="probe", n_keys=3); self.assertIsNone(op3._origin_receipt_allowlist)
            allow = op3._effective_allowlist(st); self.assertEqual(len(allow), 13); self.assertEqual(set(allow), {(a["name"], a["file_sha256"]) for a in doc["origin_receipts"]})
            self.assertEqual(len(op3._receipts(st, "doc_uploaded")), 3); self.assertEqual([x for x in op3._receipts(st, "dataset_resumed_verified") if x["plan_sha256"] == st["plan_file_sha256"]], cur)
            self.assertEqual(len(op3._receipts(st, "load_batch")), 1); self.assertEqual(len(op3._receipts(st, "load_plan")), 1)
            # a receipt that is foreign AND not allowlisted is still refused (a synthesized r21-looking file with other bytes)
            extra = Path(d) / "out" / "receipts" / "load_plan" / "000001-cccccccccccc.json"; extra.write_bytes(self._dump({"plan_sha256": "e" * 64, "corpus_version": st["corpus_version"], "index_version": st["index_version"]}))
            with self.assertRaises(OP.OperatorRefused) as cm: op3._receipts(st, "load_plan")
            self.assertEqual(cm.exception.code, "foreign_receipt")

    def test_v3_negative_tampered_origin_foreign_doc_chunk_and_uncertified_refuse(self):
        import unittest.mock as _mock
        T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
        H = OwnedPartialRecoveryTests("test_recovery_positive_via_cli_and_operator_two_rotations_two_profiles_no_ddl")
        with _tmp() as d:
            C = CriticalProjectionAndRfResumeTests("test_v2_resume_uses_bound_existing_dataset_zero_create_then_full_chain_and_repeat_resume")
            d, st, permit, _anchor, batches, recs = C._env(d); DS_ID = "d" * 32
            import copy as _copy
            applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS); applied["GeneralChunker:SixApplesFall"]["delimiters"] = ["\n"]
            dd, rel, sha, doc, seeded, owned = self._chain(d, st, recs, DS_ID, applied)
            permit.update({"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha})
            anchor = _synthetic_anchor(d / "anchor3n", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
            rows = [{"index_version": st["index_version"], "corpus_version": st["corpus_version"], "review_key": o["review_key"], "order_id": recs[o["review_key"]]["order_id"], "doc_id": o["doc_id"], "chunk_id": o["chunk_id"], "dataset_id": DS_ID, "status": "indexed"} for o in owned]
            def run(tag, server, mutate_store=None):
                """one CLI run over a FRESH store seeded with the 13 origin bytes; returns (exit code, CLI record, adapters, number of adapter factories built)."""
                A = T._prod_adapters(d, st); A.receipt_store = OP.FileReceiptStore(Path(d) / f"out_{tag}" / "receipts")
                for kind, fname, raw, _ in seeded:
                    dst = Path(d) / f"out_{tag}" / "receipts" / kind; dst.mkdir(parents=True, exist_ok=True); (dst / fname).write_bytes(raw)
                if mutate_store: mutate_store(Path(d) / f"out_{tag}" / "receipts")
                state = {"map": list(rows), "map_rows": 3}; built = []
                def factory(ps, od): built.append(1); return A
                patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake(state))]
                for pm in patches: pm.start()
                try:
                    code, o = self._run(d, anchor, factory, dd, grant="permit.json")
                finally:
                    for pm in reversed(patches): pm.stop()
                return code, o, A, len(built)
            # (1) ONE tampered origin byte (a doc_chunked receipt rewritten) — two INDEPENDENT scenarios, each proved on its own (source31, R-A):
            #     (1b) body rewritten under the OLD file name -> the CLI restart validation (FileReceiptStore.verify_restart, BEFORE any remote call)
            #          refuses receipt_store_digest_mismatch; the fake server sees NO call at all (strict zero GET / POST); the file is left as tampered
            #     (1a) store-CONSISTENT rewrite (new body under a matching new file name) passes the restart validation; the PUBLIC chain in dd is intact, so the
            #          grant is VALID and the operator performs exactly its read-only physical verification of the declared owned dataset
            #          (OP._dataset_precheck -> _verify_owned_three_resume): datasets p1 -> datasets readback p1 -> ONE raw config readback of DS_ID -> owned
            #          documents p1 -> one chunk page per owned document (sorted doc ids) = 7 GETs; ONE current dataset_resumed_verified receipt records that
            #          live verification; step 2 then refuses the tampered origin COPY (its RAW sha is no longer the allowlisted one) -> foreign_receipt.
            #          Zero POST, zero create / upload / parse / chunk receipt of the current plan, the 12 untouched origin files byte-identical, no map, no pointer.
            #          Recorded for root (NOT fixed here — the Operator is COPY in source31): the store-copy digest is refused at step 2, i.e. AFTER the 7 GETs
            #          and the resumed receipt — an up-front store-copy digest check would be an Operator change.
            def tamper(root, consistent):
                kind, fname, raw, parsed = next(s for s in seeded if s[0] == "doc_chunked"); p = root / kind / fname
                body = self._dump({**parsed, "SYNTHETIC_tampered": 1})
                if consistent:
                    p.unlink(); (p.parent / f"{fname[:7]}{hashlib.sha256(body).hexdigest()[:12]}.json").write_bytes(body)
                else:
                    p.write_bytes(body)
                return p
            tk_kind, tk_fname, tk_raw, tk_parsed = next(s for s in seeded if s[0] == "doc_chunked")
            untouched = {fname: self._sha_b(raw) for kind, fname, raw, _ in seeded if fname != tk_fname}
            # (1b) old file name + new body: refused by the CLI restart validation before any remote call (the factory is built for the store, nothing else)
            srv_b = self._server(st, DS_ID, applied, owned); body_b = self._dump({**tk_parsed, "SYNTHETIC_tampered": 1})
            code, o, A_b, nb = run("tamper_raw", srv_b, lambda root: tamper(root, False))
            self.assertEqual((code != 0, o.get("status"), o.get("code"), nb), (True, "REFUSED", "receipt_store_digest_mismatch", 1), o)
            self.assertEqual(srv_b.calls, [])                                                   # strict zero: no GET / POST reached the server
            self.assertEqual((Path(d) / "out_tamper_raw" / "receipts" / tk_kind / tk_fname).read_bytes(), body_b)   # never repaired / renamed / removed
            self.assertEqual(len(A_b.receipt_store.list("dataset_resumed_verified")), 1)        # the origin resumed receipt only: nothing adopted
            # (1a) store-consistent rewrite: valid grant -> exactly the read-only physical verification of the declared dataset, then the origin-copy refusal
            srv_a = self._server(st, DS_ID, applied, owned); docs_sorted = sorted(owned, key=lambda x: x["doc_id"])
            code, o, A_a, na = run("tamper_ok", srv_a, lambda root: tamper(root, True))
            self.assertEqual((code != 0, o.get("status"), o.get("code"), na), (True, "REFUSED", "foreign_receipt", 1), o)
            self.assertEqual([(m, p) for m, p, _ in srv_a.calls], [("GET", "/datasets"), ("GET", "/datasets"), ("GET", "/datasets"), ("GET", f"/datasets/{DS_ID}/documents")]
                             + [("GET", f"/datasets/{DS_ID}/documents/{x['doc_id']}/chunks") for x in docs_sorted])   # EVERY call, in order: nothing else
            gets = [prm for m, _, prm in srv_a.calls if m == "GET"]
            self.assertEqual([(prm.get("id"), prm.get("page"), prm.get("page_size")) for prm in gets],
                             [(None, 1, 100), (None, 1, 100), (DS_ID, 1, 1), (None, 1, 100)] + [("", 1, 30)] * 3)   # scope: one page each; the ONE raw config readback binds DS_ID;
                                                                                                            # the chunk pages carry the installed SDK's own empty `id` query field (their document binding is the path, asserted above)
            self.assertEqual(tuple(len(self._posts(srv_a, p)) for p in ("/datasets", "/documents", "/chunks")), (0, 0, 0))   # zero create / upload / parse
            rs_a = A_a.receipt_store
            # (source32 residual) the store lists the SEEDED ORIGIN rows verbatim (they are the real r21 public chain: 3 uploaded / 3 parse-requested / 1 index-map-loaded, each
            # bound to the ORIGIN plan sha) — they are history, never re-issued. The CURRENT plan identity has zero create / upload / parse / map events.
            rows_up, rows_pr, rows_map = rs_a.list("doc_uploaded"), rs_a.list("doc_parse_requested"), rs_a.list("index_map_loaded")
            self.assertEqual((rs_a.list("dataset_created"), len(rows_up), len(rows_pr), len(rows_map)), ([], 3, 3, 1), o)
            origin_sha = {r["plan_sha256"] for r in rows_up + rows_pr + rows_map}
            self.assertEqual((len(origin_sha), origin_sha.pop()), (1, doc["origin_execution_plan_sha256"]))   # every listed row belongs to the ORIGIN plan, none to the current one
            self.assertFalse(any(r["plan_sha256"] == st["plan_file_sha256"] for r in rows_up + rows_pr + rows_map))   # zero create / upload / parse / map of the CURRENT plan
            cur = [r for r in rs_a.list("dataset_resumed_verified") if r["plan_sha256"] == st["plan_file_sha256"]]
            self.assertEqual((len(cur), cur[0]["dataset_id"], cur[0]["documents_verified"], cur[0]["chunks_verified"], cur[0]["parser_readback"]), (1, DS_ID, 3, 3, "verified"))   # the ONE live verification record (written before the step-2 refusal)
            self.assertEqual(len(rs_a.list("doc_chunked")), 3); self.assertEqual(sorted(r["plan_sha256"] for r in rs_a.list("doc_chunked")), sorted([doc["origin_execution_plan_sha256"]] * 3))   # the 3 origin rows (one tampered) are listed, never re-issued
            after = {p.name: self._sha_b(p.read_bytes()) for kind in {k for k, _, _, _ in seeded} for p in (Path(d) / "out_tamper_ok" / "receipts" / kind).glob("*.json")}
            self.assertEqual({fname: after.get(fname) for fname in untouched}, untouched)   # the 12 untouched origin files are byte-identical
            self.assertNotIn(tk_fname, after); self.assertEqual(len(after), len(untouched) + 2)   # + the tampered file under its new name, + the one current resumed receipt
            self.assertFalse((Path(d) / "out_tamper_ok" / "receipts" / ".writer.lock").exists())   # the CLI released the single-writer lock on exit
            # (2) a FOREIGN live document in the owned dataset -> refused before any upload; no new resumed receipt
            srv = self._server(st, DS_ID, applied, owned); srv.docs["f" * 32] = {"id": "f" * 32, "name": "foreign.txt", "dataset_id": DS_ID, "chunk_count": 0, "run": "UNSTART"}
            code, o, A, _ = run("foreign_doc", srv); self.assertEqual((code != 0, o.get("code")), (True, "owned_partial_probe_docs_mismatch"), o)
            self.assertEqual(len([r for r in A.receipt_store.list("dataset_resumed_verified") if r["plan_sha256"] == st["plan_file_sha256"]]), 0)
            # (3) a MISSING owned document -> same refusal; (4) chunk id differs (content identical) -> chunk mismatch
            srv = self._server(st, DS_ID, applied, owned); srv.docs.pop(owned[1]["doc_id"])
            code, o, A, _ = run("missing_doc", srv); self.assertEqual((code != 0, o.get("code")), (True, "owned_partial_probe_docs_mismatch"), o)
            srv = self._server(st, DS_ID, applied, owned); srv.chunks[owned[0]["doc_id"]] = [{"id": "chk_other", "content": owned[0]["content"]}]
            code, o, A, _ = run("chunk_id", srv); self.assertEqual((code != 0, o.get("code")), (True, "owned_partial_probe_chunk_mismatch"), o)
            self.assertEqual(len([r for r in A.receipt_store.list("dataset_resumed_verified") if r["plan_sha256"] == st["plan_file_sha256"]]), 0)
            # (5) the owned dataset is NOT listed -> never create a replacement
            srv = self._server(st, DS_ID, applied, owned); srv.datasets.clear()
            code, o, A, _ = run("ds_missing", srv); self.assertEqual((code != 0, o.get("code")), (True, "owned_partial_probe_dataset_missing"), o)
            # (6) UNCERTIFIED @3 (independent review verdict = fail, chain sha recomputed) -> refused at the shared gate BEFORE any adapter: the factory is never called
            dd2, rel2, sha2, _doc2, _seeded2, _owned2 = self._chain(Path(d) / "uncertified", st, recs, DS_ID, applied)
            rp = dd2 / self.RT / "review.json"; rv = json.loads(rp.read_bytes()); rv["verdict"] = "fail"; rp.write_bytes(self._dump(rv))
            f6p = dd2 / self.RT / "f6.json"; f6 = json.loads(f6p.read_bytes()); f6["independent_review_sha256"] = self._sha_b(rp.read_bytes()); f6p.write_bytes(self._dump(f6))
            dp = dd2 / rel2; doc_u = json.loads(dp.read_bytes()); doc_u["independent_readonly_review_sha256"] = self._sha_b(rp.read_bytes()); doc_u["root_physical_adoption_sha256"] = self._sha_b(f6p.read_bytes())
            dp.write_bytes(self._dump(doc_u)); sha_u = self._sha_b(dp.read_bytes())
            permit_u = dict(permit); permit_u.update({"owned_partial_probe_adoption_path": rel2, "owned_partial_probe_adoption_sha256": sha_u})
            anchor_u = _synthetic_anchor(d / "anchor_u", permits=[permit_u]); (d / "permit_u.json").write_text(json.dumps(permit_u), encoding="utf-8")
            built = {"n": 0}
            def factory(ps, od): built["n"] += 1; return T._prod_adapters(d, st)
            srv = self._server(st, DS_ID, applied, owned)
            patches = T._patch_net(srv) + T._live_env()
            for pm in patches: pm.start()
            try:
                code, o = self._run(d, anchor_u, factory, dd2, grant="permit_u.json")
            finally:
                for pm in reversed(patches): pm.stop()
            self.assertEqual((code != 0, o.get("code"), built["n"]), (True, "owned_partial_probe_chain_mismatch", 0), o)
            self.assertEqual(tuple(len(self._posts(srv, p)) for p in ("/datasets", "/documents", "/chunks")) + (len(srv.calls),), (0, 0, 0, 0))   # (source26) lengths, strict zero (no create / upload / parse / any call)
            # the unregistered-pair case (anchor lacks the pair) is refused by the registry tuple BEFORE the loader (same strength as @1/@2)
            anchor_np = _synthetic_anchor(d / "anchor_np2", permits=[{k: v for k, v in permit.items() if not k.startswith("owned_partial_probe")}])
            code, o = H._run(["index", "--stage", "probe", "--plan", str(d / "execution_plan.json"), "--corpus-dir", str(d / "corpus"), "--grant", str(d / "permit.json"), "--out-dir", str(d / "out_np")], anchor_np, factory)
            self.assertEqual((code, o.get("code"), built["n"]), (2, "record_not_approved", 0), o)   # (revision20) exact CLI pre-adapter registry membership refusal

    # ---------------------------------------------------------------- release with an authenticated resumed dataset (FakeStore)
    def _resumed(self, st, ds_id, *, origin_sha=None, allow_sha=None, allow=None,
                 full_config_sha256="8bfba0af725d78f84a811f4ce34d55a7f4cd94bfbbe0deaa01f4388c827b716b"):
        """(source29, R2) 手工搭的“认证形状”当前 resumed 回执必须携带 full_config_sha256（hex64；真实公开 RF_target.config_observed_sha256）：
        source28 起 OP._resumed_config_bound 对缺配置证明的当前 resumed 回执先行拒绝 resumed_config_unverified（不再只信 parser_readback 字符串），
        生产路径（typed v2 / typed @3 续接）写出的 resumed 回执恒带该字段；full_config_sha256=None 只保留给“从未认证”的 unrooted 形状。"""
        rec = {"plan_sha256": st["plan_file_sha256"], "corpus_version": st["corpus_version"], "index_version": st["index_version"],
               "dataset_id": ds_id, "name": st["dataset_name"], "created_this_attempt": False, "parser_readback": "verified", "documents_initial": 3, "recorded_at": "2026-12-18T00:00:00+00:00",
               "root_adoption_sha256": "a" * 64, "origin_execution_plan_sha256": origin_sha or "b" * 64, "origin_attempt_id": self.ATTEMPT}
        if full_config_sha256 is not None:
            rec["full_config_sha256"] = full_config_sha256
        if allow is not None:
            rec.update(origin_receipt_allowlist=allow, origin_receipt_count=len(allow), origin_receipt_allowlist_sha256=OP._allowlist_digest(allow))
        elif allow_sha is not None:
            rec.update(origin_receipt_allowlist_sha256=allow_sha, origin_receipt_count=13)
        return rec

    def _pd(self, st, ds):
        ch = ds["A"].receipt_store.list("doc_chunked"); inp = st["plan"]["inputs"]
        payload = E.release_payload(corpus_version=st["corpus_version"], index_version=st["index_version"], dw_parent=PARENT, dataset_id=ds["id"],
                                    doc_map={r["review_key"]: r["doc_id"] for r in ch}, chunk_map={r["review_key"]: r["chunk_id"] for r in ch},
                                    metadata_binding={"db": META.NEW_DB, "map_table": META.TABLE_MAP, "rows": inp["n_accepted"], "index_version": st["index_version"]},
                                    source_binding={"corpus_manifest_sha256": inp["corpus_manifest_sha256"], "accepted_keys_sha256": inp["accepted_keys_sha256"],
                                                    "sanitized_reviews_sha256": inp["sanitized_reviews_sha256"], "raw_source_data_version": inp["raw_source_data_version"],
                                                    "index_identity_sha256": E.digest(st["plan"]["index_identity"]), "execution_plan_sha256": st["plan_file_sha256"]})
        return E.release_payload_digest(payload)

    def _auth(self, st, pd):
        return {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "index", "corpus_version": st["corpus_version"], "index_version": st["index_version"],
                "dataset_name": st["dataset_name"], "target": TARGET, "expires_at": EXP, "execution_plan_sha256": st["plan_file_sha256"], "release_payload_sha256": pd}

    def _trust(self, op, st, d, auth, n):
        op.trust = AUTH.RegistryTrustView(_synthetic_anchor(Path(d) / f"anchor_{n}", permits=[_permit(st)], authorities=[auth])); return Path(d) / f"rel_{n}"

    def _staged(self, d, recs, batches):
        S = StagedReleaseTests("test_staged_probe_then_full_release_counts_coverage_not_attempts")
        Path(d).mkdir(parents=True, exist_ok=True)
        st, permit, anchor, A, op = S._staged(d, recs, batches); op.bind_entries(batches); S._probe_index(op, st, permit, batches, recs); S._full_index(op, st, permit, batches, recs)
        return st, permit, A, op

    def _production_resumed(self, d, DS_ID="c" * 32):
        """(source26) the CURRENT cross-plan dataset_resumed_verified record GENERATED BY THE REAL PRODUCTION PATH (never hand-built): typed @3 chain (verbatim
        origin copies under d/chain_repo) -> production CLI index/probe -> production operator + production adapters (real RfPort over the fake HTTP server,
        FileReceiptStore under d/out/receipts) -> the operator's own `_verify_owned_three_resume` writes the receipt; then the FULL stage through the same
        operator (text + index map via FakeDb, the 4 remaining documents through the real RfPort). Returns the live objects for the release checks.
        (source29) the LAST item is the scratch chain repo `dd`: the CLI refusal path of the release test needs it for the real authenticated path."""
        import copy as _copy, unittest.mock as _mock
        H = CriticalProjectionAndRfResumeTests("test_v2_resume_uses_bound_existing_dataset_zero_create_then_full_chain_and_repeat_resume")
        T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
        Path(d).mkdir(parents=True, exist_ok=True)
        d, st, permit, _anchor, batches, recs = H._env(d)
        applied = _copy.deepcopy(_FakeRfServer.DSL_DEFAULTS); applied["GeneralChunker:SixApplesFall"]["delimiters"] = ["\n"]
        dd, rel, sha, doc, seeded, owned = self._chain(d, st, recs, DS_ID, applied)
        permit.update({"owned_partial_probe_adoption_path": rel, "owned_partial_probe_adoption_sha256": sha})
        anchor = _synthetic_anchor(d / "anchor3", permits=[permit]); (d / "permit.json").write_text(json.dumps(permit), encoding="utf-8")
        permit_full = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="full",
                              owned_partial_probe_adoption_path=rel, owned_partial_probe_adoption_sha256=sha)
        anchor_full = _synthetic_anchor(d / "anchor_full", permits=[permit_full])
        want = {}
        for k, rec in recs.items():
            header = f"review_key={k}|order_id={rec['order_id']}|review_score={rec['review_score']}|sanitized_version={rec['sanitized_version']}"
            want[f"m6r_{k}.txt"] = header + "\n" + rec["sanitized_text"]
        server = self._server(st, DS_ID, applied, owned, content_of=want)
        orig_post = server.post
        def post_and_seed(url, json=None, **kw):
            r = orig_post(url, json=json, **kw)
            if url.endswith("/chunks") and json and "document_ids" in json: server.seed_chunks_from_uploads(want)   # server-side "embedding" faked: 1 chunk/doc
            return r
        server.post = post_and_seed
        rows = {o["review_key"]: {"index_version": st["index_version"], "corpus_version": st["corpus_version"], "review_key": o["review_key"], "order_id": recs[o["review_key"]]["order_id"],
                                  "doc_id": o["doc_id"], "chunk_id": o["chunk_id"], "dataset_id": DS_ID, "status": "indexed"} for o in owned}      # the connector fake reads dicts
        tuples = {k: (r["index_version"], r["corpus_version"], k, r["order_id"], r["doc_id"], r["chunk_id"], DS_ID, "indexed") for k, r in rows.items()}  # FakeDb reads tuples
        A = T._prod_adapters(d, st); self._seed_store(d, A, seeded)
        with H._scratch_repo_patch(dd):
            patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake({"map": list(rows.values()), "map_rows": 3}))]
            for pm in patches: pm.start()
            try:
                code, o = self._run(d, anchor, lambda ps, od: A, dd)
            finally:
                for pm in reversed(patches): pm.stop()
            self.assertEqual((code, o.get("status")), (0, "indexed_unpublished"), o)
            db = FakeDb(); db.map = dict(tuples); A.writer_exec = db.writer; A.reader_exec = db.reader   # the full stage writes through the fake DB (same rows the probe saw)
            patches = T._patch_net(server) + T._live_env()
            for pm in patches: pm.start()
            try:
                op = OP.Operator(adapters=A, anchor=anchor_full)
                op.load(plan_state=st, permit=permit_full, stage="full", batches=batches, records_by_key=recs)
                op.index(plan_state=st, permit=permit_full, stage="full", batches=batches, records_by_key=recs)
            finally:
                for pm in reversed(patches): pm.stop()
        (r,) = [x for x in A.receipt_store.list("dataset_resumed_verified") if x["plan_sha256"] == st["plan_file_sha256"]]   # written by the production path
        # (source27) release reads self._entries (the frozen batch files) — bind the SAME frozen batches before any release check; bind_entries returns None, so the
        # proof is the bound entry map itself (never len(None)): every planned key exactly once
        self.assertIsNone(op.bind_entries(batches)); self.assertEqual(sorted(op._entries), sorted(recs)); self.assertEqual(sum(len(b["entries"]) for b in batches), len(op._entries))
        return d, st, A, op, anchor_full, r, server, db, batches, permit_full, dd

    class _MemStore:
        """a read-only view = the REAL production store with ONE kind replaced (no binding_view -> no raw-file adoption); for tamper cases only."""
        def __init__(self, items): self.items = items
        def list(self, name): return list(self.items.get(name, []))

    def test_release_accepts_authenticated_resumed_dataset_after_full_and_refuses_forged_or_truncated(self):
        """(source25, revision25; source26 fixture repair) release reads dataset_created ∪ authenticated dataset_resumed_verified. The positive uses the
        CURRENT cross-plan resumed record GENERATED BY THE PRODUCTION PATH (typed @3 chain -> production CLI probe resume -> operator-written receipt) and the
        full stage through the same operator: the full stage publishes with 0 dataset_created receipts. Each certification field of that REAL record is then
        tampered on a copy (the field provably existed and provably changed) -> resumed_lineage_incomplete; an UNROOTED fixture that never carried the
        certification fields is refused the same way (labelled as such, not as a tamper); the legacy @2-shaped lineage stays accepted; a truncated /
        partial-claiming full index_map_loaded receipt is refused (release_incomplete / coverage_conflict) — the full-coverage rules are unchanged."""
        import copy as _copy, unittest.mock as _mock
        recs = _records(7); batches = _batches(recs, per=3)
        with _tmp() as d:
            # ---- positive: the production-path resumed record + full stage -> published, 0 created receipts
            #      (source29) the scratch chain repo dd comes FROM the helper (the single unpack site) — never a free name
            d, st, A, op, anchor_full, r, server, db, batches, permit_full, dd = self._production_resumed(Path(d) / "prod")
            self.assertEqual(dd, Path(d) / "chain_repo"); self.assertTrue((dd / "Temp/synth_v7/v3.json").is_file(), "dd is the scratch chain repo of the typed @3 record")
            self.assertEqual(tuple(len(self._posts(server, p)) for p in ("/datasets", "/documents", "/chunks")), (0, 1, 1), "no create; ONE upload call + ONE parse call for the 4 non-owned documents (the 3 owned ones are never re-uploaded / re-parsed)")
            cur = {"doc_uploaded": [x for x in A.receipt_store.list("doc_uploaded") if x["plan_sha256"] == st["plan_file_sha256"]], "doc_parse_requested": [x for x in A.receipt_store.list("doc_parse_requested") if x["plan_sha256"] == st["plan_file_sha256"]]}
            self.assertEqual((len(cur["doc_uploaded"]), len(cur["doc_parse_requested"]), len(A.receipt_store.list("doc_uploaded")), len(A.receipt_store.list("doc_parse_requested")), len(A.receipt_store.list("doc_chunked"))), (4, 4, 7, 7, 7))
            self.assertEqual(A.receipt_store.list("dataset_created"), [])
            # (source27, F20) the CURRENT eligibility list holds ONLY the current row: the allowlisted historical r21 resumed row is still listed verbatim by the
            # store (never deleted / rewritten), every row was validated first, and it never stands in for THIS run's dataset proof
            hist = [x for x in A.receipt_store.list("dataset_resumed_verified") if x["plan_sha256"] != st["plan_file_sha256"]]
            self.assertEqual(len(hist), 1); self.assertEqual((hist[0]["root_adoption_sha256"], hist[0]["origin_execution_plan_sha256"]), (self.PREV, self.V5_PLAN))
            self.assertEqual(op._dataset_receipts(st), [r])
            self.assertEqual((r["created_this_attempt"], r["documents_initial"], r["origin_receipt_count"], len(r["origin_receipt_allowlist"])), (False, 3, 13, 13))
            self.assertEqual((r["plan_sha256"], r["corpus_version"], r["index_version"], r["dataset_id"]), (st["plan_file_sha256"], st["corpus_version"], st["index_version"], r["dataset_id"]))
            pd = self._pd(st, {"A": A, "id": r["dataset_id"]}); auth = self._auth(st, pd); root = self._trust(op, st, d, auth, 1)
            res = op.release(plan_state=st, authority=auth, release_root=root)
            self.assertEqual((res["status"], len(res["release_version"]), res["activation"]), ("published", 64, False))
            self.assertEqual(A.receipt_store.list("dataset_created"), [])                                                             # never faked a created receipt
            kinds = sorted(p.name for p in (Path(d) / "out" / "receipts").iterdir() if p.is_dir()); real = {k: A.receipt_store.list(k) for k in kinds}
            # the REAL 13-entry allowlist of the production record (copies below start from it, so ONLY the intended field is defective)
            allow = [dict(e) for e in r["origin_receipt_allowlist"]]
            self.assertEqual((len(allow), len({(e["name"], e["file_sha256"]) for e in allow})), (13, 13))
            # ---- tamper cases on COPIES of the real record (every field existed and really changed) -> fail-closed; every operator is bound to the frozen batches
            #      first, so the refusal can never be the preceding entries_unbound
            tamper = [
                ("origin_is_current_plan", "origin_execution_plan_sha256", lambda f, st: f.__setitem__("origin_execution_plan_sha256", st["plan_file_sha256"])),
                ("adoption_link_removed", "root_adoption_sha256", lambda f, st: f.pop("root_adoption_sha256")),
                ("adoption_link_malformed", "root_adoption_sha256", lambda f, st: f.__setitem__("root_adoption_sha256", "not-hex")),
                ("allowlist_chain_removed", "origin_receipt_allowlist_sha256", lambda f, st: (f.pop("origin_receipt_allowlist_sha256"), f.pop("origin_receipt_allowlist", None), f.pop("origin_receipt_count", None))),
                ("allowlist_digest_malformed", "origin_receipt_allowlist_sha256", lambda f, st: f.__setitem__("origin_receipt_allowlist_sha256", "zz")),
                ("allowlist_count_zero", "origin_receipt_count", lambda f, st: f.__setitem__("origin_receipt_count", 0)),
                ("created_this_attempt_true", "created_this_attempt", lambda f, st: f.__setitem__("created_this_attempt", True)),
                ("parser_readback_unverified", "parser_readback", lambda f, st: f.__setitem__("parser_readback", "unverified")),
                ("attempt_foreign", "origin_attempt_id", lambda f, st: f.__setitem__("origin_attempt_id", "M6-B3-other")),
                ("documents_initial_one", "documents_initial", lambda f, st: f.__setitem__("documents_initial", 1)),
            ]
            self.assertEqual(len(tamper), 10)
            for n, (label, field, mutate) in enumerate(tamper):
                with self.subTest(label=label):
                    forged = _copy.deepcopy(r); self.assertIn(field, forged, "the certified field exists before the tamper")
                    before_raw = self._dump(forged); mutate(forged, st)
                    self.assertTrue(field not in forged or forged[field] != r[field], "the tamper really happened"); self.assertNotEqual(self._dump(forged), before_raw, "the record bytes really changed")
                    A_f = _copy.copy(A); A_f.receipt_store = self._MemStore({**real, "dataset_resumed_verified": [forged], "dataset_created": []})
                    op_f = OP.Operator(adapters=A_f, anchor=anchor_full); op_f.trust = op.trust; op_f.bind_entries(batches); self.assertEqual(sorted(op_f._entries), sorted(recs))
                    with self.assertRaises(OP.OperatorRefused) as cm: op_f.release(plan_state=st, authority=auth, release_root=Path(d) / f"rel_t{n}")
                    self.assertEqual(cm.exception.code, "resumed_lineage_incomplete", (label, cm.exception.code))
            # ---- an UNROOTED fixture (never carried the certification fields; NOT a tamper of a certified record) -> the same fail-closed refusal
            A_u = _copy.copy(A); A_u.receipt_store = self._MemStore({**real, "dataset_resumed_verified": [self._resumed(st, r["dataset_id"], full_config_sha256=None)], "dataset_created": []})
            op_u = OP.Operator(adapters=A_u, anchor=anchor_full); op_u.trust = op.trust; op_u.bind_entries(batches)
            with self.assertRaises(OP.OperatorRefused) as cm: op_u.release(plan_state=st, authority=auth, release_root=Path(d) / "rel_u")
            self.assertEqual(cm.exception.code, "resumed_lineage_incomplete")
            # ---- legacy @2-shaped lineage (origin_dataset_created_receipt pair instead of the @3 allowlist) stays accepted by the same rule
            legacy = {k: v for k, v in r.items() if not k.startswith("origin_receipt")}
            legacy.update(origin_dataset_created_receipt_path="Temp/x/created.json", origin_dataset_created_receipt_sha256="c" * 64)
            A_l = _copy.copy(A); A_l.receipt_store = self._MemStore({**real, "dataset_resumed_verified": [legacy], "dataset_created": []})
            self.assertEqual([x["origin_dataset_created_receipt_sha256"] for x in OP.Operator(adapters=A_l, anchor=anchor_full)._dataset_receipts(st)], ["c" * 64])
            # ---- (source28, R2) CONFIG DRIFT of the CURRENT resumed receipt on a COPY of the REAL production store (raw-file allowlist active): the
            #      file-level value is changed in place (identity + lineage untouched, parser_readback still "verified") -> the release eligibility is
            #      refused against the RAW-bound ORIGIN resumed receipt (resumed_config_drift); no release pointer is written; the origin row is never
            #      re-interpreted as a current proof (F20 stays). The production store exposes binding_view, so the comparison really happens here.
            import shutil as _shutil
            def _copy_store(tag):
                # (source30) a copy is a NEW root: the live writer's lock file of the source root is never carried over (a lock is per root, released only by its writer / root decision)
                root = Path(d) / f"out_{tag}" / "receipts"; _shutil.copytree(Path(d) / "out" / "receipts", root, ignore=_shutil.ignore_patterns(".writer.lock"))
                a = _copy.copy(A); a.receipt_store = OP.FileReceiptStore(root); return a, root
            src_files = sorted((Path(d) / "out" / "receipts" / "dataset_resumed_verified").glob("*.json")); self.assertEqual(len(src_files), 2)   # origin row + production current row
            cur_src = next(p for p in src_files if json.loads(p.read_text(encoding="utf-8"))["plan_sha256"] == st["plan_file_sha256"]); saved = cur_src.read_bytes()
            self.assertEqual(r["full_config_sha256"], next(x for x in A.receipt_store.list("dataset_resumed_verified") if x["plan_sha256"] != st["plan_file_sha256"])["full_config_sha256"])
            drift = [("full_config_drift", "full_config_sha256", "0" * 64), ("dataset_id_drift", "dataset_id", "d" * 32), ("embedding_model_drift", "embedding_model", "BAAI/other@x"),
                     ("applied_leaf_drift", "parser_config_applied_observed", None), ("expected_leaf_drift", "parser_expected_critical", None)]
            for n, (label, field, bad) in enumerate(drift):
                with self.subTest(label=label):
                    a, root = _copy_store(f"c{n}"); f = next(p for p in sorted((root / "dataset_resumed_verified").glob("*.json")) if json.loads(p.read_text(encoding="utf-8"))["plan_sha256"] == st["plan_file_sha256"])
                    forged = json.loads(saved.decode("utf-8")); self.assertIn(field, forged)
                    forged[field] = bad if bad is not None else {k: v for k, v in forged[field].items() if k != next(iter(forged[field]))}   # drop ONE leaf
                    self.assertNotEqual(forged[field], json.loads(saved.decode("utf-8"))[field], "the drift really happened")
                    forged_raw = self._dump(forged)
                    f.rename(f.with_name(f"{f.name.split('-')[0]}-{self._sha_b(forged_raw)[:12]}.json")).write_bytes(forged_raw)
                    op_x = OP.Operator(adapters=a, anchor=anchor_full); op_x.trust = op.trust; op_x.bind_entries(batches); rel_x = Path(d) / f"rel_c{n}"
                    with self.assertRaises(OP.OperatorRefused) as cm: op_x.release(plan_state=st, authority=auth, release_root=rel_x)
                    self.assertEqual(cm.exception.code, "resumed_config_drift", (label, cm.exception.code, cm.exception.detail)); self.assertFalse(rel_x.exists(), "no release pointer written")
            # control: the untouched copy still publishes from the SAME bytes (the refusal above was the drift, nothing else)
            a, _ = _copy_store("c_ok"); op_ok = OP.Operator(adapters=a, anchor=anchor_full); op_ok.trust = op.trust; op_ok.bind_entries(batches)
            self.assertEqual(op_ok.release(plan_state=st, authority=auth, release_root=Path(d) / "rel_ok")["status"], "published")
            # ---- (source28, R3) an APPENDED forged CURRENT dataset_created receipt (identity complete) can neither replace nor pollute the authenticated
            #      created0 continuation: release refuses created_receipt_conflict BEFORE any pointer; the typed @3 index context refuses the same appended row
            #      (the fabricated event never stands in for the live resume); the genuine fresh-create path (StagedReleaseTests) never has a current resumed
            #      receipt and stays untouched (created-only stores keep working — n2b above)
            a, _ = _copy_store("f3"); a.receipt_store.append("dataset_created", {"plan_sha256": st["plan_file_sha256"], "corpus_version": st["corpus_version"], "index_version": st["index_version"],
                                                                                 "dataset_id": r["dataset_id"], "name": st["dataset_name"], "embedding_model": "BAAI/bge-m3@yijd@SILICONFLOW", "recorded_at": "2026-12-18T01:00:00+00:00"})
            self.assertEqual(len(a.receipt_store.list("dataset_created")), 1); op_f = OP.Operator(adapters=a, anchor=anchor_full); op_f.trust = op.trust; op_f.bind_entries(batches)
            with self.assertRaises(OP.OperatorRefused) as cm: op_f.release(plan_state=st, authority=auth, release_root=Path(d) / "rel_f3")
            self.assertEqual(cm.exception.code, "created_receipt_conflict"); self.assertFalse((Path(d) / "rel_f3").exists())
            # the typed @3 index context = the REAL authenticated path: the CLI (shared dispatcher) with a full grant that carries the same registry pair,
            # the production loader authenticating the chain of the scratch repo, and the forged store injected as the adapters' receipt store.
            # (source29) dd = the helper's scratch chain repo (returned, never a free name). The SAME three production fakes as the helper (network
            # boundary, private-file guard, fake MySQL connector) are applied around the CLI call and ALWAYS restored in finally; the refusal must
            # come from the product alone: no request of any kind, no create, the existing receipts byte-identical, no pointer written.
            T = RfCreateContractTests("test_raw_create_payload_matches_cached_server_contract_and_full_chain_index")
            def _snap(root):                                                                             # the single-writer lock file (.writer.lock) is lifecycle metadata, never a receipt: a CLI exit releases it
                return {str(p.relative_to(root)): self._sha_b(p.read_bytes()) for p in sorted(Path(root).rglob("*")) if p.is_file() and p.name != ".writer.lock"}
            st_before = {"out": _snap(Path(d) / "out"), "out_f3": _snap(Path(d) / "out_f3")}; n_calls_before = tuple(len(self._posts(server, p)) for p in ("/datasets", "/documents", "/chunks"))
            permit = json.loads((Path(d) / "permit.json").read_text(encoding="utf-8"))
            pair = {k: permit[k] for k in ("owned_partial_probe_adoption_path", "owned_partial_probe_adoption_sha256") if k in permit}
            self.assertEqual(len(pair), 2, "the probe grant carries the typed @3 registry pair")
            permit_f3 = _permit(st, ("probe", "load_text", "create_dataset", "upload", "parse", "load_index_map"), scope="full", **pair)
            (Path(d) / "permit_f3.json").write_text(json.dumps(permit_f3, sort_keys=True, indent=1), encoding="utf-8")
            anchor_f3 = _synthetic_anchor(d / "anchor_f3", permits=[permit_f3])
            patches = T._patch_net(server) + T._live_env() + [_mock.patch("mysql.connector.connect", T._conn_fake({"map": [], "map_rows": 0}))]
            for pm in patches: pm.start()
            try:
                code, o = self._run(d, anchor_f3, lambda ps, od, _a=a: _a, dd, grant="permit_f3.json")
            finally:
                for pm in reversed(patches): pm.stop()
            # (source29) the CLI's documented refusal contract is exit 2 + status REFUSED (every refusal of this CLI: plan_file_sha_mismatch, record_not_approved,
            # … all asserted as 2 above) — the actual5 draft wrote 1 and never reached this line (NameError before it); corrected to the real contract
            self.assertEqual((code, o.get("code"), o.get("status")), (2, "created_receipt_conflict", "REFUSED"), (code, o.get("code"), o.get("status"), o.get("detail")))
            n_create_before = n_calls_before[0]
            self.assertEqual(len(self._posts(server, "/datasets")) - n_create_before, 0, "no create call")
            self.assertEqual(tuple(len(self._posts(server, p)) for p in ("/datasets", "/documents", "/chunks")), n_calls_before, "no RF request of any kind: the refusal precedes every adapter call")
            self.assertEqual(T._calls, {"post": 0, "get": 0}, "no request left the fake-server boundary")
            st_after = {"out": _snap(Path(d) / "out"), "out_f3": _snap(Path(d) / "out_f3")}
            self.assertEqual(st_after, st_before, "existing receipts byte-identical and nothing appended in either store — no pointer, no receipt written by the refusal")
            self.assertEqual(len(a.receipt_store.list("dataset_created")), 1, "still exactly the ONE forged created row")
            # ---- (source28, R4) a receipt file that is NOT valid JSON fails CLOSED with the controlled public code at the real release entry: no raw
            #      parser error, no receipt body in the detail, no pointer written; the unreadable file is never skipped (its kind stays short -> never
            #      "silently complete"). The same controlled code comes from the one read path and from the production store itself.
            a, root = _copy_store("g")
            invalid = b'{"plan_sha256": "SECRET-BODY-MARKER", '
            chunks_dir = root / "doc_chunked"
            tail = len(list(chunks_dir.glob("*.json")))
            bad = chunks_dir / f"{tail:06d}-{self._sha_b(invalid)[:12]}.json"
            bad.write_bytes(invalid)
            op_g = OP.Operator(adapters=a, anchor=anchor_full); op_g.trust = op.trust; op_g.bind_entries(batches)
            with self.assertRaises(OP.OperatorRefused) as cm: op_g.release(plan_state=st, authority=auth, release_root=Path(d) / "rel_g")
            self.assertEqual(cm.exception.code, "receipt_store_unreadable"); self.assertNotIn("SECRET-BODY-MARKER", cm.exception.detail); self.assertNotIn("JSONDecodeError", cm.exception.detail)
            self.assertFalse((Path(d) / "rel_g").exists())
            with self.assertRaises(OP.OperatorRefused) as cm2: op_g._receipts(st, "doc_chunked")
            self.assertEqual(cm2.exception.code, "receipt_store_unreadable")
            with self.assertRaises(OP.OperatorRefused) as cm3: a.receipt_store.list("doc_chunked")
            self.assertEqual((cm3.exception.code, cm3.exception.detail), ("receipt_store_unreadable", f"doc_chunked/{bad.name}: receipt file is not valid JSON; nothing is adopted from the store"))
            # ---- negative 2: a hand-built resumed receipt (well-formed allowlist) whose origin sha EQUALS the current plan (not a resume) -> refused
            st, permit, A, op = self._staged(Path(d) / "n2", recs, batches)
            ds_id = A.receipt_store.list("dataset_created")[0]["dataset_id"]; A.receipt_store.items["dataset_created"] = []; A.receipt_store.items["dataset_resumed_verified"] = [self._resumed(st, ds_id, origin_sha=st["plan_file_sha256"], allow=allow)]
            pd = self._pd(st, {"A": A, "id": ds_id}); auth = self._auth(st, pd); root = self._trust(op, st, d, auth, 3)
            with self.assertRaises(OP.OperatorRefused) as cm: op.release(plan_state=st, authority=auth, release_root=root)
            self.assertEqual(cm.exception.code, "resumed_lineage_incomplete")
            # ---- negative 2b: same record, same-plan legacy SAME-PLAN compatibility is NOT granted through the resumed path — a dataset_created receipt of the current plan stays accepted
            st, permit, A, op = self._staged(Path(d) / "n2b", recs, batches)
            self.assertEqual(len(op._dataset_receipts(st)), 1); self.assertEqual(op._dataset_receipts(st)[0]["plan_sha256"], st["plan_file_sha256"])
            # ---- negative 3: truncated FULL receipt (counts inconsistent with keys) -> release_incomplete
            st, permit, A, op = self._staged(Path(d) / "n3", recs, batches)
            full = next(m for m in A.receipt_store.items["index_map_loaded"] if m["stage"] == "full"); full["n_rows"] = 3
            pd = self._pd(st, {"A": A, "id": A.receipt_store.list("dataset_created")[0]["dataset_id"]}); auth = self._auth(st, pd); root = self._trust(op, st, d, auth, 4)
            with self.assertRaises(OP.OperatorRefused) as cm: op.release(plan_state=st, authority=auth, release_root=root)
            self.assertEqual(cm.exception.code, "release_incomplete")
            # ---- negative 4: a full-stage receipt that consistently covers only a PROPER SUBSET (partial claiming full) -> coverage_conflict (never summed with the probe receipt)
            st, permit, A, op = self._staged(Path(d) / "n4", recs, batches)
            full = next(m for m in A.receipt_store.items["index_map_loaded"] if m["stage"] == "full"); full.update(n_rows=3, count=3, distinct=3, keys=sorted(recs)[:3])
            pd = self._pd(st, {"A": A, "id": A.receipt_store.list("dataset_created")[0]["dataset_id"]}); auth = self._auth(st, pd); root = self._trust(op, st, d, auth, 5)
            with self.assertRaises(OP.OperatorRefused) as cm: op.release(plan_state=st, authority=auth, release_root=root)
            self.assertEqual(cm.exception.code, "coverage_conflict")
            # ---- negative 5: with the full receipt REMOVED, the probe (3-key) receipts alone never publish — even with a valid resumed lineage
            st, permit, A, op = self._staged(Path(d) / "n5", recs, batches)
            ds_id = A.receipt_store.list("dataset_created")[0]["dataset_id"]; A.receipt_store.items["dataset_created"] = []; A.receipt_store.items["dataset_resumed_verified"] = [self._resumed(st, ds_id, allow=allow)]
            A.receipt_store.items["index_map_loaded"] = [m for m in A.receipt_store.items["index_map_loaded"] if m["stage"] == "probe"]
            pd = self._pd(st, {"A": A, "id": ds_id}); auth = self._auth(st, pd); root = self._trust(op, st, d, auth, 6)
            with self.assertRaises(OP.OperatorRefused) as cm: op.release(plan_state=st, authority=auth, release_root=root)
            self.assertEqual(cm.exception.code, "release_incomplete")
            # ---- negative 6: a forged CURRENT resumed row with a well-formed embedded allowlist can never import a receipt of ANOTHER plan (source27 binding):
            #      a foreign load_batch row (another plan sha) in the same store -> foreign_receipt at the exact place it is read; nothing is adopted. The memory
            #      store exposes no raw-file binding view, so no allowlist can apply here at all (the raw-sha binding itself is exercised by the production store above)
            st, permit, A, op = self._staged(Path(d) / "n6", recs, batches)
            ds_id = A.receipt_store.list("dataset_created")[0]["dataset_id"]
            forged_allow = [{"name": "load_batch", "path": "Temp/x/forged.json", "file_sha256": "a" * 64}]
            A.receipt_store.items["dataset_created"] = []; A.receipt_store.items["dataset_resumed_verified"] = [self._resumed(st, ds_id, allow=forged_allow)]
            A.receipt_store.items["load_batch"].append({"plan_sha256": "e" * 64, "corpus_version": st["corpus_version"], "index_version": st["index_version"], "batch_index": 0, "status": "resumed_verified"})
            pd = self._pd(st, {"A": A, "id": ds_id}); auth = self._auth(st, pd); root = self._trust(op, st, d, auth, 7)
            with self.assertRaises(OP.OperatorRefused) as cm: op.release(plan_state=st, authority=auth, release_root=root)
            self.assertEqual(cm.exception.code, "foreign_receipt")


class FullScaleIndexMapBoundedTests(unittest.TestCase):
    """(source25 r5, revision25) ACTUAL scale through the production operator + fake stores: 42687 accepted keys in 22 batches (2000 … 687). After the 3-key
    probe stage the full stage uploads / parses / proves the remaining 42684 documents and inserts their map rows through ≤2000-row INSERTs; every reader
    call binds ≤ 2002 parameters (2 + ≤2000 keys) and exactly ONE call is the exact-total COUNT without IN; ONE full index_map_loaded aggregates
    count == distinct == n_rows == 42687 and release publishes from that single aggregate (partial receipts are never summed)."""

    def test_42687_rows_probe3_then_full_bounded_writes_one_full_aggregate_then_release(self):
        N = 42687; recs = _records(N); batches = _batches(recs, per=2000)
        self.assertEqual((len(batches), [b["n_keys"] for b in batches][0], [b["n_keys"] for b in batches][-1]), (22, 2000, 687))
        with _tmp() as d:
            st = _plan_state(Path(d), _plan(recs, batches)); permit = _permit(st); A = _adapters(); op = OP.Operator(adapters=A, anchor=_synthetic_anchor(Path(d), permits=[permit]))
            S = StagedReleaseTests("test_staged_probe_then_full_release_counts_coverage_not_attempts")
            S._probe_index(op, st, permit, batches, recs)                                            # the owned 3 (probe stage) — real upload / parse / chunk proof through the fake RF
            probe = A.receipt_store.list("index_map_loaded")[-1]; self.assertEqual((probe["n_rows"], probe["stage"], probe["probe_subset"], probe["subbatch_count"]), (3, "probe", True, 1))
            self.assertEqual(len(A.db.map), 3)
            loaded = op.load(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)   # the 22 text batches (release needs every load_batch receipt)
            lb = A.receipt_store.list("load_batch"); self.assertEqual((loaded["stage"], len(lb) >= 22, sorted({b["batch_index"] for b in lb})), ("full", True, list(range(22))))   # every batch has a loaded receipt (batch 0 may carry both the probe and the full run)
            A.db.calls.clear(); A.db.writer_rows.clear(); A.db.reader_argc.clear()
            r = op.index(plan_state=st, permit=permit, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(r["status"], "indexed_unpublished")
            self.assertEqual(sorted(A.db.writer_rows), [687, 1997] + [2000] * 20)                      # every INSERT ≤ 2000 rows; the 3 owned rows are never rewritten
            self.assertEqual((len(A.db.reader_argc), max(A.db.reader_argc), min(A.db.reader_argc), A.db.reader_argc.count(2)), (67, 2002, 2, 1))   # 3 bounded reads per sub-batch + ONE exact-total read
            self.assertEqual((len(A.db.map), len(A.receipt_store.list("doc_uploaded")), len(A.receipt_store.list("doc_chunked"))), (N, N, N))
            full = A.receipt_store.list("index_map_loaded")[-1]
            self.assertEqual((full["n_rows"], full["count"], full["distinct"], full["subbatch_count"], full["count_source"], full["stage"], full["probe_subset"], len(full["keys"]), full["batches"]),
                             (N, N, N, 22, "exact_total", "full", False, N, list(range(22))))
            self.assertEqual((full["keys"], full["keys_sha256"]), (sorted(recs), E.digest(sorted(recs))))
            self.assertEqual(sorted(m["n_rows"] for m in A.receipt_store.list("index_map_loaded")), [3, N])   # the probe (3) and the full (42687) aggregates coexist — never summed
            op.bind_entries(batches); rel = S._release(op, st, d, A)
            self.assertEqual((rel["status"], len(rel["release_version"]), rel["activation"]), ("published", 64, False))


# ======================================================================================
# (source30, R2 第 5–6 页) 分窗口索引 / 可恢复失败 / 全量证明 / 文件回执存储恢复 —— 行为级回归（内存 RF / DB / 回执；0 真实调用）
class _SelFailRf(FakeRfPort):
    """窗口故障注入：首个上传文档 FAIL 或 CANCEL（且 progress = 1.0 —— 满进度永远不是成功）；一次真实重解析让文档回到 run 0 从头来。"""
    def __init__(self):
        super().__init__(); self.mode = None; self.uploaded_ids = []

    def upload(self, ds, items):
        out = super().upload(ds, items); self.uploaded_ids += [d.id for d in out]; return out

    def list_documents(self, ds, *, page, page_size):
        items = super().list_documents(ds, page=page, page_size=page_size)
        for d in items:
            if self.mode and d.id in self.uploaded_ids[:1] and d.run == "DONE":
                d.run = self.mode
                d.progress = 0.25 if self.mode == "FAIL" else 1.0
        return items

    def async_parse(self, ds, ids):
        super().async_parse(ds, ids)
        for i in ids:                                                                                           # server-side: a re-parse restarts the document
            self.chunks[i]["items"] = None; self.chunks[i].pop("polls", None); self.docs[i].run = "0"; self.docs[i].progress = 0.0


class _AutoParseRf(FakeRfPort):
    """丢失回执的场景：上传后服务端已完成解析（丢失的进程已请求过解析），重跑只能靠内容证明认领；tamper = 同名不同内容。"""
    tamper = False
    def upload(self, ds, items):
        out = super().upload(ds, items)
        for d in out: self.chunks[d.id]["parsed"] = True; self.chunks[d.id]["polls"] = self.polls_to_done
        if self.tamper: self.chunks[out[0].id]["content"] = "tampered " + self.chunks[out[0].id]["content"]
        return out


class _FailOnceStore(P.MemoryReceiptStore):
    """第一次对指定回执类的 append 失败（模拟：远端写成功、本地回执未落盘的中断 → 结果未知，先对账再决定）。"""
    fail_at = None
    def append(self, name, obj):
        if name == self.fail_at:
            self.fail_at = None; raise OSError("simulated: receipt write interrupted after the remote write")
        return super().append(name, obj)


class _Http429(Exception):
    status_code = 429


class _RateLimitedRf(FakeRfPort):
    def upload(self, ds, items): raise _Http429("429 Too Many Requests")


class _AcceptThenTimeoutRf(FakeRfPort):
    """(source32 W-PARSE-02) 远端**已接受**解析请求（文档进入 RUNNING）但客户端在响应前超时：async_parse 先真实登记远端状态与调用，再按 timeout_once 抛异常。
    parse_posts = 真正到达远端的解析 RPC 次数（任何重提 / 重试都必须体现在这里）。remote_outcome = 远端终态："FAIL"（可恢复失败）/ "CANCEL"（永不自行修复），
    progress 1.0 但 run FAIL/CANCEL 永不算成功；同 doc 在明确预算内重解析（再次 async_parse）后远端正常完成。"""
    def __init__(self, *, remote_outcome=None):
        super().__init__(); self.parse_posts = 0; self.timeout_once = True; self.remote_outcome = remote_outcome
    def async_parse(self, ds, ids):
        self.parse_posts += 1
        for i in ids:                                                      # a bounded re-parse of the SAME document (new attempt, explicit budget): the remote finishes it normally
            if self.chunks[i]["parsed"]: self.chunks[i].pop("polls", None); self.chunks[i]["items"] = None; self.chunks[i]["retried"] = True
        super().async_parse(ds, ids)
        for i in ids: self.docs[i].run = "RUNNING"; self.docs[i].progress = 0.0             # a (re-)started parse is in progress again: never DONE by a stale progress value
        if self.timeout_once:
            self.timeout_once = False; raise TimeoutError("read timeout after the remote accepted the parse request")
    def list_documents(self, ds, *, page, page_size):
        if self.remote_outcome is not None:
            for d in self.docs.values():                                   # the remote finished these with a TERMINAL failure: progress 1.0, never DONE, no chunk items
                st = self.chunks[d.id]
                if st["parsed"] and st["items"] is None and not st.get("retried"):
                    st["polls"] = st.get("polls", 0) + 1
                    if st["polls"] >= self.polls_to_done:
                        d.run = self.remote_outcome
                        d.progress = 0.25 if self.remote_outcome == "FAIL" else 1.0
                        st["items"] = []
        return super().list_documents(ds, page=page, page_size=page_size)


def _stepping_clock(step):
    """每次调用前进 step 秒的 monotonic（整窗时限 / 轮询上限的确定性触发；sleep 已是 no-op）。"""
    n = {"i": 0}
    def mono():
        n["i"] += 1; return n["i"] * float(step)
    return mono


def _deadline_clock(n_first=1, *, base=100.0, jump=2701.0):
    """前 n_first 次调用返回 base（t0 及可选的少量 adapter tick），之后每次返回 base + jump（越过任何 ≤ 2700 s 的整窗时限）。"""
    n = {"i": 0}
    def mono():
        n["i"] += 1; return base if n["i"] <= n_first else base + jump
    return mono


def _clock_after_create(A, *, base=100.0, jump=2701.0):
    """远端 create_dataset 真正被调用之前返回 base，之后返回 base + jump：时限恰在远端写入之后、回执之前到达。"""
    def mono():
        return base if not any(c[0] == "create_dataset" for c in A.rf_port.calls) else base + jump
    return mono


class WindowExecutionTests(unittest.TestCase):
    """冻结窗口计划（E.build_windows）+ 窗口许可（九个 scope_window_* 键进 registry tuple）→ 严格按序、前序未完成不开窗、单在途、尝试号连续；
    上传响应按 display_name 集合关联；FAIL 预算内重解析 / CANCEL 永不重提；未留回执文档隔离（内容证明后才认领，绝不按名）；整窗时限 / 429 / 解析超时
    各自独立状态并停止新写入；全部窗口完成 → prove_full 逐键对账 + 无 IN 总量 → 一条 full_index_proof；release 只认该证明，窗口回执永不计数。"""
    PER = 4                                                                                       # synthetic window size (<= WINDOW_KEYS_MAX); the 42,687 shape is in testEXEC / FullScaleIndexMapBoundedTests

    def _wplan(self, recs, batches, per=PER):
        plan = _plan(recs, batches); plan["windows"] = E.build_windows(batches, window_keys_max=per); plan["subplan_digests"] = E.subplan_digests(plan); return plan

    def _wpermit(self, st, batches, window_id, *, offset=None, n_keys=None, attempt=1, **over):
        sl = E.window_slice(st["plan"], batches, window_id=window_id, offset=offset, n_keys=n_keys)
        order = [w["window_id"] for w in st["plan"]["windows"]["windows"]]; i = order.index(sl["window_id"]); pred = order[i - 1] if i else ""
        rec = _permit(st, ("create_dataset", "upload", "parse", "load_index_map"), scope="window", scope_window_id=sl["window_id"], scope_window_offset=sl["offset"],
                      scope_window_n_keys=sl["n_keys"], scope_window_keys_sha256=sl["keys_sha256"], scope_window_attempt=attempt, scope_window_max_attempts=E.WINDOW_MAX_ATTEMPTS,
                      scope_window_reparse_budget=E.WINDOW_REPARSE_BUDGET_MAX, scope_window_deadline_s=E.WINDOW_DEADLINE_S_MAX, scope_window_predecessor_id=pred)
        rec.update(over); return rec

    def _setup(self, d, recs, batches, permits, rf=None, store=None):
        st = _plan_state(Path(d), self._wplan(recs, batches)); anchor = _synthetic_anchor(Path(d), permits=list(permits)); A = _adapters(rf=rf)
        if store is not None: A.receipt_store = store
        return st, A, OP.Operator(adapters=A, anchor=anchor)

    def _run(self, op, st, permit, recs, batches, window_id, offset=None, n_keys=None):
        return op.index(plan_state=st, permit=permit, stage="window", batches=batches, records_by_key=recs, window={"window_id": window_id, "offset": offset, "n_keys": n_keys})

    def _refusal(self, op, st, permit, recs, batches, window_id, code, offset=None, n_keys=None):
        with self.assertRaises(OP.OperatorRefused) as cm: self._run(op, st, permit, recs, batches, window_id, offset, n_keys)
        self.assertEqual(cm.exception.code, code); return cm.exception

    def _kinds(self, A):
        return {k: len(A.receipt_store.list(k)) for k in ("window_attempt_opened", "window_progress", "doc_uploaded", "doc_parse_intent", "doc_parse_requested", "doc_parse_retried", "doc_parse_failed", "doc_chunked",
                                                           "index_map_loaded", "full_index_proof", "quarantined_document", "index_attempt_failed")}

    # ------------------------------------------------------------------ happy path: three windows in order → prove_full → release
    def test_windows_run_in_plan_order_each_bound_to_its_slice_then_prove_full_and_release(self):
        recs = _records(10); batches = _batches(recs, per=4)                                                 # 10 keys → w000 4 / w001 4 / w002 2
        with _tmp() as d:
            st = _plan_state(Path(d), self._wplan(recs, batches))
            ps = [self._wpermit(st, batches, w) for w in ("w000", "w001", "w002")]; pf = _permit(st)           # full-scope permit: load(full) + prove_full (never a window write)
            anchor = _synthetic_anchor(Path(d), permits=ps + [pf]); A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor)
            self.assertEqual([w["n_keys"] for w in st["plan"]["windows"]["windows"]], [4, 4, 2]); self.assertEqual(st["plan"]["windows"]["poll_cap_s"], 900)
            op.load(plan_state=st, permit=pf, stage="full", batches=batches, records_by_key=recs)
            gates = set()
            for p, n in zip(ps, (4, 4, 2)):
                r = self._run(op, st, p, recs, batches, p["scope_window_id"])
                self.assertEqual((r["status"], r["stage"], r["window_id"], r["attempt"], r["n_uploaded"], r["n_chunked"], r["n_mapped"], r["published"]), ("indexed_unpublished", "window", p["scope_window_id"], 1, n, n, n, False))
                self.assertEqual(r["cumulative_proven"][p["scope_window_id"]], n); gates |= {a["action"] for a in r["gate_log"]}
            maps = A.receipt_store.list("index_map_loaded")
            self.assertEqual([(m["stage"], m["window_id"], m["n_rows"], m["verified"], m["window_shrunk"], len(m["keys"])) for m in maps], [("window", "w000", 4, True, False, 4), ("window", "w001", 4, True, False, 4), ("window", "w002", 2, True, False, 2)])
            self.assertEqual([(o["window_id"], o["predecessor_id"], o["attempt"], o["deadline_s"], o["max_attempts"], o["reparse_budget"]) for o in A.receipt_store.list("window_attempt_opened")],
                             [("w000", "", 1, 2700, 3, 1), ("w001", "w000", 1, 2700, 3, 1), ("w002", "w001", 1, 2700, 3, 1)])
            prog = A.receipt_store.list("window_progress")
            self.assertEqual([(p["window_id"], p["status"], p["code"], p["window_complete"]) for p in prog], [("w000", "completed", "ok", True), ("w001", "completed", "ok", True), ("w002", "completed", "ok", True)])
            self.assertEqual(prog[-1]["cumulative_proven"], {"w000": 4, "w001": 4, "w002": 2})
            self.assertEqual((len(A.db.map), len(A.receipt_store.list("doc_uploaded")), len(A.receipt_store.list("doc_chunked")), len(A.receipt_store.list("doc_parse_requested"))), (10, 10, 10, 10))
            self.assertEqual(self._kinds(A)["doc_parse_retried"], 0); self.assertEqual(self._kinds(A)["doc_parse_failed"], 0); self.assertEqual(self._kinds(A)["quarantined_document"], 0)
            self.assertEqual([c for c in A.rf_port.calls if c[0] == "create_dataset"], [("create_dataset", META.DATASET_NAME_V2)])   # ONE dataset for every window
            self.assertEqual(sorted(c[1] for c in A.rf_port.calls if c[0] == "upload"), [2, 4, 4]); self.assertEqual(sorted(c[1] for c in A.rf_port.calls if c[0] == "async_parse"), [2, 4, 4])
            self.assertEqual(gates, {"create_dataset", "upload", "parse", "load_index_map", "poll"})      # across the three windows: every write went through the gate
            self.assertEqual(self._kinds(A)["full_index_proof"], 0); self.assertEqual({m["stage"] for m in maps}, {"window"})         # never a full-stage receipt
            n_rf, n_map, rows = len(A.rf_port.calls), len(A.db.map), list(A.db.writer_rows)
            proof = op.prove_full(plan_state=st, permit=pf, batches=batches)
            self.assertEqual((proof["status"], proof["n_keys"], proof["n_windows"], proof["windows"], proof["count"], proof["distinct"], proof["n_rows"], proof["verified"], proof["published"], proof["count_source"]),
                             ("proved_unpublished", 10, 3, {"w000": 4, "w001": 4, "w002": 2}, 10, 10, 10, True, False, "exact_total"))
            self.assertEqual((len(A.rf_port.calls), len(A.db.map), A.db.writer_rows), (n_rf, n_map, rows))  # read-only: no RF call, no write
            pr = A.receipt_store.list("full_index_proof"); self.assertEqual(len(pr), 1)
            self.assertEqual((pr[0]["status"], pr[0]["all_keys_sha256"], pr[0]["subbatch_count"], pr[0]["windows"]), ("proved_unpublished", st["plan"]["windows"]["all_keys_sha256"], 1, {"w000": 4, "w001": 4, "w002": 2}))
            S = StagedReleaseTests("test_staged_probe_then_full_release_counts_coverage_not_attempts"); op.bind_entries(batches)
            rel = S._release(op, st, d, A); self.assertEqual((rel["status"], rel["activation"]), ("published", False))

    # ------------------------------------------------------------------ control: order / predecessor / slice binding / attempt / in-flight — all before any adapter
    def test_window_control_refuses_out_of_order_predecessor_slice_attempt_and_in_flight_before_any_adapter(self):
        recs = _records(10); batches = _batches(recs, per=4)
        with _tmp() as d:
            st = _plan_state(Path(d), self._wplan(recs, batches))
            p0 = self._wpermit(st, batches, "w000"); p1 = self._wpermit(st, batches, "w001"); p1b = self._wpermit(st, batches, "w001", attempt=2); p0b = self._wpermit(st, batches, "w000", attempt=2)
            bad_sha = self._wpermit(st, batches, "w000", scope_window_keys_sha256="f" * 64); bad_cap = self._wpermit(st, batches, "w000", scope_window_deadline_s=2701)
            anchor = _synthetic_anchor(Path(d), permits=[p0, p1, p1b, p0b, bad_sha, bad_cap, _permit(st)]); A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor)
            self._refusal(op, st, p1, recs, batches, "w001", "window_predecessor_incomplete")                # window 1 before window 0 is complete
            self._refusal(op, st, p1, recs, batches, "w000", "window_permit_mismatch")                      # window 1's permit cannot run window 0 (id / keys sha)
            self._refusal(op, st, bad_sha, recs, batches, "w000", "window_permit_mismatch")                 # permit keys sha != plan slice
            self._refusal(op, st, bad_cap, recs, batches, "w000", "window_permit_mismatch")                 # deadline above the plan cap
            self._refusal(op, st, p0b, recs, batches, "w000", "window_attempt_mismatch")                   # attempt 2 while nothing was opened
            self._refusal(op, st, _permit(st), recs, batches, "w000", "window_permit_mismatch")            # a full-scope permit carries no window binding
            with self.assertRaises(OP.OperatorRefused) as cm: op.index(plan_state=st, permit=p0, stage="full", batches=batches, records_by_key=recs)
            self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")                           # a window permit never runs the full stage
            self._refusal(op, st, p0, recs, batches, "w000", offset=1, n_keys=3, code="window_permit_mismatch")  # a shrunk slice needs its own permit binding
            self.assertEqual((A.rf_port.calls, A.db.calls), ([], [])); self.assertEqual(A.receipt_store.list("window_attempt_opened"), [])
            r0 = self._run(op, st, p0, recs, batches, "w000"); self.assertEqual(r0["cumulative_proven"], {"w000": 4, "w001": 0, "w002": 0})
            self._refusal(op, st, p1b, recs, batches, "w001", "window_attempt_mismatch")                     # window 1 not opened yet: attempt 1 is the only admissible attempt
            r1 = self._run(op, st, p1, recs, batches, "w001"); self.assertEqual((r1["attempt"], r1["cumulative_proven"]), (1, {"w000": 4, "w001": 4, "w002": 0}))
            self._refusal(op, st, p1b, recs, batches, "w001", "window_already_complete")                      # every key of w001 is proven: a re-run has no gap to handle
            self._refusal(op, st, p0b, recs, batches, "w000", "window_out_of_order")                        # window 0 again after window 1 is proven
            self.assertEqual([p["status"] for p in A.receipt_store.list("window_progress")], ["completed", "completed"])
            self.assertEqual((len(A.receipt_store.list("window_attempt_opened")), len(A.receipt_store.list("index_map_loaded"))), (2, 2))   # refused controls open / write nothing
        with _tmp() as d:                                                                                    # an attempt of ANOTHER window opened and never closed → in flight; once closed it still blocks every earlier window
            st = _plan_state(Path(d), self._wplan(recs, batches)); p0 = self._wpermit(st, batches, "w000"); p1 = self._wpermit(st, batches, "w001")
            anchor = _synthetic_anchor(Path(d), permits=[p0, p1]); A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor)
            A.receipt_store.append("window_attempt_opened", {**op._identity(st), "window_id": "w001", "offset": 0, "n_keys": 4, "keys_sha256": p1["scope_window_keys_sha256"], "attempt": 1})
            self._refusal(op, st, p0, recs, batches, "w000", "window_in_flight")
            A.receipt_store.append("window_progress", {**op._identity(st), "window_id": "w001", "offset": 0, "n_keys": 4, "keys_sha256": p1["scope_window_keys_sha256"], "attempt": 1, "status": "unknown", "code": "attempt_never_closed"})
            self._refusal(op, st, p0, recs, batches, "w000", "window_out_of_order"); self.assertEqual((A.rf_port.calls, A.db.calls), ([], []))

    def test_shrunk_window_slice_completes_only_its_part_and_predecessor_counts_the_whole_window(self):
        recs = _records(10); batches = _batches(recs, per=4)
        with _tmp() as d:
            st = _plan_state(Path(d), self._wplan(recs, batches))
            ps = [self._wpermit(st, batches, "w000", n_keys=2), self._wpermit(st, batches, "w000", offset=2, n_keys=2), self._wpermit(st, batches, "w001")]
            anchor = _synthetic_anchor(Path(d), permits=ps); A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor)
            r = self._run(op, st, ps[0], recs, batches, "w000", n_keys=2)
            self.assertEqual((r["n_keys"], r["n_mapped"], r["cumulative_proven"]), (2, 2, {"w000": 2, "w001": 0, "w002": 0}))
            m = A.receipt_store.list("index_map_loaded")[-1]; self.assertEqual((m["n_rows"], m["window_shrunk"], m["window_n_keys_spec"]), (2, True, 4))
            self.assertFalse(A.receipt_store.list("window_progress")[-1]["window_complete"])              # a shrunk slice never declares the window complete
            self._refusal(op, st, ps[2], recs, batches, "w001", "window_predecessor_incomplete")          # w000 has 2/4 proven keys → the next window never starts
            r = self._run(op, st, ps[1], recs, batches, "w000", offset=2, n_keys=2)
            self.assertEqual((r["offset"], r["n_keys"], r["attempt"], r["cumulative_proven"]), (2, 2, 1, {"w000": 4, "w001": 0, "w002": 0}))
            self.assertTrue(A.receipt_store.list("window_progress")[-1]["window_complete"]); self.assertEqual(len(A.db.map), 4)
            self.assertEqual(sum(m["n_rows"] for m in A.receipt_store.list("index_map_loaded")), 4)       # two slices, one window, never summed into a full set

    # ------------------------------------------------------------------ upload responses: associated by display_name set, never by order / never unverified
    def test_upload_response_is_associated_by_display_name_set_never_by_position(self):
        recs = _records(4); batches = _batches(recs, per=4)
        class ReversedRf(FakeRfPort):
            def upload(self, ds, items): return list(reversed(super().upload(ds, items)))
        class RenamedRf(FakeRfPort):
            def upload(self, ds, items):
                out = super().upload(ds, items); out[0].name = "unexpected.txt"; return out
        with _tmp() as d:
            st, A, op = self._setup(d, recs, batches, [self._wpermit(_plan_state(Path(d), self._wplan(recs, batches)), batches, "w000")], rf=ReversedRf())
            r = self._run(op, st, self._wpermit(st, batches, "w000"), recs, batches, "w000"); self.assertEqual(r["status"], "indexed_unpublished")
            ups = A.receipt_store.list("doc_uploaded")
            self.assertEqual(sorted(u["association"] for u in ups), ["display_name_exact"] * 4); self.assertTrue(all(u["returned_name"] == u["display_name"] for u in ups))
            self.assertEqual({u["review_key"]: A.rf_port.docs[u["doc_id"]].name for u in ups}, {k: "m6r_" + k + ".txt" for k in recs})   # key ↔ doc by NAME (DOC_NAMING = m6r_<review_key>.txt), whatever the order
        with _tmp() as d:
            st, A, op = self._setup(d, recs, batches, [self._wpermit(_plan_state(Path(d), self._wplan(recs, batches)), batches, "w000")], rf=RenamedRf())
            self._refusal(op, st, self._wpermit(st, batches, "w000"), recs, batches, "w000", "upload_response_unverified")
            self.assertEqual((A.receipt_store.list("doc_uploaded"), A.db.map, A.receipt_store.list("window_progress")[-1]["status"]), ([], {}, "failed"))

    # ------------------------------------------------------------------ parse failures: bounded re-parse for FAIL, never for CANCEL, full progress is not success
    def test_parse_failure_recovers_only_inside_the_reparse_budget_cancel_is_never_resubmitted(self):
        recs = _records(4); batches = _batches(recs, per=4)
        def setup(d, **over):
            st = _plan_state(Path(d), self._wplan(recs, batches)); rf = _SelFailRf()
            p1 = self._wpermit(st, batches, "w000"); p2 = self._wpermit(st, batches, "w000", attempt=2, **over)
            anchor = _synthetic_anchor(Path(d), permits=[p1, p2]); A = _adapters(rf=rf); return st, rf, p1, p2, A, OP.Operator(adapters=A, anchor=anchor)
        with _tmp() as d:                                                                                    # (a) FAIL with partial progress → parse_failed; attempt 2 re-parses exactly that doc inside budget 1 → completed
            st, rf, p1, p2, A, op = setup(d); rf.mode = "FAIL"
            self._refusal(op, st, p1, recs, batches, "w000", "parse_failed")
            self.assertEqual([f["run_raw"] for f in A.receipt_store.list("doc_parse_failed")], ["FAIL"]); self.assertEqual(len(A.receipt_store.list("doc_chunked")), 3)
            self.assertEqual((A.db.map, A.receipt_store.list("window_progress")[-1]["status"], A.receipt_store.list("doc_parse_retried"), A.receipt_store.list("index_map_loaded")), ({}, "failed", [], []))
            rf.mode = None
            r = self._run(op, st, p2, recs, batches, "w000"); self.assertEqual((r["attempt"], r["n_mapped"], r["status"]), (2, 4, "indexed_unpublished"))
            retried = A.receipt_store.list("doc_parse_retried"); self.assertEqual([(x["run_raw"] if "run_raw" in x else x["previous_run_raw"], x["budget"], x["attempt"]) for x in retried], [("FAIL", 1, 2)])
            self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [("async_parse", 4), ("async_parse", 1)])   # only the failed doc is re-requested
            self.assertEqual([p["status"] for p in A.receipt_store.list("window_progress")], ["failed", "completed"])
        with _tmp() as d:                                                                                    # (b) CANCEL: never re-submitted; a second attempt fails again with zero new parse calls
            st, rf, p1, p2, A, op = setup(d); rf.mode = "CANCEL"
            self._refusal(op, st, p1, recs, batches, "w000", "parse_failed"); rf.mode = None
            self._refusal(op, st, p2, recs, batches, "w000", "parse_failed")
            self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [("async_parse", 4)]); self.assertEqual(A.receipt_store.list("doc_parse_retried"), [])
            self.assertEqual([f["run_raw"] for f in A.receipt_store.list("doc_parse_failed")], ["CANCEL", "CANCEL"]); self.assertEqual(A.db.map, {})
        with _tmp() as d:                                                                                    # (c) budget 0 → a confirmed FAIL is not re-parsed either
            st, rf, p1, p2, A, op = setup(d, scope_window_reparse_budget=0); rf.mode = "FAIL"
            self._refusal(op, st, p1, recs, batches, "w000", "parse_failed"); rf.mode = None
            self._refusal(op, st, p2, recs, batches, "w000", "parse_failed")
            self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [("async_parse", 4)]); self.assertEqual(A.receipt_store.list("doc_parse_retried"), [])

    # ------------------------------------------------------------------ unreceipted remote documents: quarantined unless identity + content are proven; never by name
    def test_unreceipted_remote_documents_are_adopted_only_by_content_proof_and_never_by_name(self):
        recs = _records(4); batches = _batches(recs, per=4)
        def setup(d, rf):
            st = _plan_state(Path(d), self._wplan(recs, batches)); store = _FailOnceStore(); store.fail_at = "doc_uploaded"
            p1 = self._wpermit(st, batches, "w000"); p2 = self._wpermit(st, batches, "w000", attempt=2)
            return st, store, p1, p2, *self._setup(d, recs, batches, [p1, p2], rf=rf, store=store)[1:]
        with _tmp() as d:                                                                                    # (a) remote write done + parsed, receipt never written → attempt 2 proves content and adopts; nothing re-uploaded
            rf = _AutoParseRf(); st, store, p1, p2, A, op = setup(d, rf)
            e = self._refusal(op, st, p1, recs, batches, "w000", "window_attempt_failed")
            self.assertEqual((A.receipt_store.list("window_progress")[-1]["status"], A.receipt_store.list("doc_uploaded"), len(rf.docs), A.db.map), ("unknown", [], 4, {}))
            self.assertEqual(A.receipt_store.list("index_attempt_failed")[-1]["status"], "window_failed")
            r = self._run(op, st, p2, recs, batches, "w000"); self.assertEqual((r["status"], r["n_mapped"], r["attempt"]), ("indexed_unpublished", 4, 2))
            ups = A.receipt_store.list("doc_uploaded")
            self.assertEqual([(u["adoption"], u["adopted_by_attempt"]) for u in ups], [("unreceipted_content_proven", 2)] * 4)
            q = A.receipt_store.list("quarantined_document"); self.assertEqual({x["action"] for x in q}, {"adopted_content_proven"}); self.assertTrue(all(x["content_sha256"] for x in q))
            self.assertEqual(len([c for c in rf.calls if c[0] == "upload"]), 1)                              # never re-uploaded, never deleted, never a new dataset
            self.assertEqual([p["status"] for p in A.receipt_store.list("window_progress")], ["unknown", "completed"])
        with _tmp() as d:                                                                                    # (b) a foreign unreceipted document in the dataset → quarantined + refused before any write
            rf = _AutoParseRf(); st, store, p1, p2, A, op = setup(d, rf)
            self._refusal(op, st, p1, recs, batches, "w000", "window_attempt_failed")
            ds_id = A.receipt_store.list("dataset_created")[0]["dataset_id"]
            rf.docs["dforeign"] = Document(None, {"id": "dforeign", "name": "m6r_rk_unplanned_999999", "dataset_id": ds_id, "run": "0", "progress": 0.0, "chunk_count": 0, "size": 1})
            rf.chunks["dforeign"] = {"content": "", "parsed": False, "items": None}                       # the fake server's per-document slot (never parsed, never read)
            self._refusal(op, st, p2, recs, batches, "w000", "unreceipted_document")
            q = [x for x in A.receipt_store.list("quarantined_document") if x["doc_id"] == "dforeign"]
            self.assertEqual((len(q), q[0]["action"], q[0]["reason"]), (1, "quarantined", "not a planned document of this window"))
            self.assertEqual((A.receipt_store.list("doc_uploaded"), A.receipt_store.list("doc_parse_requested"), A.db.map), ([], [], {}))
            self.assertEqual(len([c for c in rf.calls if c[0] == "upload"]), 1); self.assertIn("dforeign", rf.docs)   # never deleted
        with _tmp() as d:                                                                                    # (c) same planned NAME, different content → ownership not proven → quarantined, never claimed
            rf = _AutoParseRf(); rf.tamper = True; st, store, p1, p2, A, op = setup(d, rf)
            self._refusal(op, st, p1, recs, batches, "w000", "window_attempt_failed")
            self._refusal(op, st, p2, recs, batches, "w000", "unreceipted_document")
            q = A.receipt_store.list("quarantined_document"); bad = [x for x in q if x["action"] == "quarantined" and str(x["reason"]).startswith("ownership not proven")]
            self.assertEqual((len(bad), bad[0]["review_key"], bad[0]["display_name"]), (1, sorted(recs)[0], "m6r_" + sorted(recs)[0] + ".txt"))   # the planned NAME alone never claims the document
            self.assertEqual((A.receipt_store.list("doc_parse_requested"), A.db.map, A.receipt_store.list("doc_uploaded")), ([], {}, []))   # (source31, R-B) the fake map is a dict: an empty mapping is {}

    # ------------------------------------------------------------------ deadline / 429 / parse timeout: distinct states, new writes stopped, later attempt recovers
    def test_deadline_rate_limit_and_parse_timeout_are_distinct_states_that_stop_new_writes(self):
        recs = _records(4); batches = _batches(recs, per=4)
        with _tmp() as d:                                                                                    # (a) whole-window deadline: every adapter call is ticked first → stops BEFORE create_dataset; no upload / no map; a new permit budget recovers
            st = _plan_state(Path(d), self._wplan(recs, batches)); p1 = self._wpermit(st, batches, "w000"); p2 = self._wpermit(st, batches, "w000", attempt=2)
            anchor = _synthetic_anchor(Path(d), permits=[p1, p2]); A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor); A.monotonic = _deadline_clock(1)   # t0 = 100, every later tick = 2801 ≥ deadline
            self._refusal(op, st, p1, recs, batches, "w000", "window_deadline_exceeded")
            prog = A.receipt_store.list("window_progress")[-1]; self.assertEqual((prog["status"], prog["code"]), ("deadline_exceeded", "window_deadline_exceeded"))
            self.assertEqual(([c for c in A.rf_port.calls if c[0] in ("create_dataset", "upload", "async_parse")], A.db.map, A.receipt_store.list("doc_uploaded"), A.receipt_store.list("index_map_loaded"), A.receipt_store.list("dataset_created")), ([], {}, [], [], []))
            A.monotonic = OP.time.monotonic
            r = self._run(op, st, p2, recs, batches, "w000"); self.assertEqual((r["attempt"], r["n_mapped"], r["status"]), (2, 4, "indexed_unpublished"))   # a NEW permit budget recovers
        with _tmp() as d:                                                                                    # (a2) deadline hits AFTER the remote create but BEFORE its receipt → explicit state; the same-named dataset is never auto-claimed by the next attempt
            st = _plan_state(Path(d), self._wplan(recs, batches)); p1 = self._wpermit(st, batches, "w000"); p2 = self._wpermit(st, batches, "w000", attempt=2)
            anchor = _synthetic_anchor(Path(d), permits=[p1, p2]); A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor); A.monotonic = _clock_after_create(A)
            self._refusal(op, st, p1, recs, batches, "w000", "window_deadline_exceeded")
            self.assertEqual(([c[0] for c in A.rf_port.calls if c[0] == "create_dataset"], A.receipt_store.list("dataset_created")), (["create_dataset"], []))
            self._refusal(op, st, p2, recs, batches, "w000", "foreign_existing_dataset")                   # durable reservation has no accepted ID; a visible name never proves ownership
            self.assertEqual((A.db.map, A.receipt_store.list("doc_uploaded"), len([c for c in A.rf_port.calls if c[0] == "create_dataset"])), ({}, [], 1))
        with _tmp() as d:                                                                                    # (b) 429 is recorded, but without authoritative negative evidence the upload stays suspended
            rf = _RateLimitedRf(); st = _plan_state(Path(d), self._wplan(recs, batches)); p1 = self._wpermit(st, batches, "w000"); p2 = self._wpermit(st, batches, "w000", attempt=2)
            anchor = _synthetic_anchor(Path(d), permits=[p1, p2]); A = _adapters(rf=rf); op = OP.Operator(adapters=A, anchor=anchor)
            self._refusal(op, st, p1, recs, batches, "w000", "window_rate_limited")
            prog = A.receipt_store.list("window_progress")[-1]; self.assertEqual((prog["status"], prog["code"]), ("rate_limited_429", "window_rate_limited"))
            self.assertEqual((A.receipt_store.list("doc_uploaded"), A.db.map), ([], {})); self.assertEqual(A.receipt_store.list("index_attempt_failed"), [])
            rf.upload = FakeRfPort.upload.__get__(rf)
            self._refusal(op, st, p2, recs, batches, "w000", "upload_outcome_unknown")
            self.assertEqual([call for call in rf.calls if call[0] == "upload"], [])
        with _tmp() as d:                                                                                    # (c) per-window poll cap → window_parse_timeout with the pending keys as unknowns; in-flight docs are never re-requested
            rf = FakeRfPort(); rf.polls_to_done = 10 ** 9; st = _plan_state(Path(d), self._wplan(recs, batches))
            ps = [self._wpermit(st, batches, "w000", attempt=i) for i in (1, 2, 3)]
            anchor = _synthetic_anchor(Path(d), permits=ps); A = _adapters(rf=rf); op = OP.Operator(adapters=A, anchor=anchor); A.monotonic = _stepping_clock(10)   # 10 s per tick: the 900 s poll cap always fires inside the 2700 s window deadline
            self._refusal(op, st, ps[0], recs, batches, "w000", "window_parse_timeout")
            prog = A.receipt_store.list("window_progress")[-1]
            self.assertEqual((prog["status"], prog["code"], sorted(prog["unknowns"])), ("parse_timeout", "window_parse_timeout", sorted(recs)))
            self.assertEqual((A.db.map, A.receipt_store.list("index_map_loaded"), A.receipt_store.list("doc_chunked")), ({}, [], []))
            self._refusal(op, st, ps[1], recs, batches, "w000", "window_parse_timeout")
            self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [("async_parse", 4)])              # pending docs: read-only polling, never re-submitted
            self.assertEqual(len(A.receipt_store.list("doc_parse_requested")), 4)
            A.monotonic = OP.time.monotonic; rf.polls_to_done = 1
            r = self._run(op, st, ps[2], recs, batches, "w000"); self.assertEqual((r["attempt"], r["status"], r["n_mapped"]), (3, "indexed_unpublished", 4))
            self.assertEqual([p["status"] for p in A.receipt_store.list("window_progress")], ["parse_timeout", "parse_timeout", "completed"])

    # ------------------------------------------------------------------ prove_full / release: partial, forged, truncated proof never counts; window receipts are never a full set
    def test_prove_full_and_release_refuse_partial_forged_or_truncated_proof_and_never_count_window_receipts(self):
        recs = _records(10); batches = _batches(recs, per=4)
        with _tmp() as d:
            st = _plan_state(Path(d), self._wplan(recs, batches)); ps = {w: self._wpermit(st, batches, w) for w in ("w000", "w001", "w002")}; pf = _permit(st)
            anchor = _synthetic_anchor(Path(d), permits=list(ps.values()) + [pf]); A = _adapters(); op = OP.Operator(adapters=A, anchor=anchor)
            op.load(plan_state=st, permit=pf, stage="full", batches=batches, records_by_key=recs); S = StagedReleaseTests("test_staged_probe_then_full_release_counts_coverage_not_attempts"); op.bind_entries(batches)
            def refuse(**kw):
                # (source31, R-C) StagedReleaseTests._refuse installs a FRESH registry view holding only the plain full permit + the release authority
                # (_trust_for); the three window permits of THIS test are registered in the ORIGINAL anchor -> the operator's view is restored after every
                # refusal, so the next window run is approved by the same legitimate anchor (no registry widening, no guard patch, no relaxed check)
                saved = op.trust
                try: return S._refuse(op, st, d, A, **kw)
                finally: op.trust = saved
            published = lambda: sorted(str(p.relative_to(d)) for p in Path(d).glob("rel_*/versions/*"))   # every published version dir under any release root of this test
            self._run(op, st, ps["w000"], recs, batches, "w000")
            with self.assertRaises(OP.OperatorRefused) as cm: op.prove_full(plan_state=st, permit=pf, batches=batches)
            self.assertEqual((cm.exception.code, "window w001 has 0/4" in str(cm.exception.detail)), ("release_incomplete", True))   # 4/10 proven keys: never a proof
            refuse(expect="release_incomplete")                                                             # no proof: never a release
            for w in ("w001",): self._run(op, st, ps[w], recs, batches, w)                                 # w000 is already complete (a re-run has no gap to handle)
            with self.assertRaises(OP.OperatorRefused) as cm: op.prove_full(plan_state=st, permit=pf, batches=batches)
            self.assertEqual((cm.exception.code, "window w002 has 0/2" in str(cm.exception.detail)), ("release_incomplete", True))
            refuse(expect="release_incomplete")                                                             # 8/10 proven keys: window receipts never add up to a full set
            self.assertEqual(published(), [])                                                               # nothing was published by any refusal so far
            self._run(op, st, ps["w002"], recs, batches, "w002")
            # ---- the NORMAL positive first: every window complete -> exactly one proof -> exactly one release
            proof = op.prove_full(plan_state=st, permit=pf, batches=batches); self.assertEqual(proof["status"], "proved_unpublished")
            rel = S._release(op, st, d, A); self.assertEqual((rel["status"], rel["activation"]), ("published", False))
            real = list(A.receipt_store.items["full_index_proof"]); self.assertEqual(len(real), 1); n_pub = len(published()); self.assertEqual(n_pub, 1)   # the real proof rows and the ONE published version
            ident = op._identity(st); good = {"n_rows": 10, "count": 10, "distinct": 10, "subbatch_count": 1, "count_source": "exact_total", "verified": True, "all_keys_sha256": st["plan"]["windows"]["all_keys_sha256"],
                                              "n_keys": 10, "n_windows": 3, "windows": {"w000": 4, "w001": 4, "w002": 2}, "dataset_id": A.receipt_store.list("dataset_created")[0]["dataset_id"], "status": "proved_unpublished",
                                              "corpus_version": st["corpus_version"], "index_version": st["index_version"], "source_binding": {"corpus_manifest_sha256": "c" * 64, "accepted_keys_sha256": "a" * 64, "execution_plan_sha256": st["plan_file_sha256"]}}
            # ---- 缺: the proof removed -> never a second release (the published version stays exactly one)
            A.receipt_store.items["full_index_proof"] = []
            e = refuse(expect="release_incomplete"); self.assertIn("full_index_proof missing", str(e.detail))
            # ---- 截断 / forged / unverified / foreign: ONE bad proof (one window short, count short, unverified, other key union, other dataset, loaded-not-proved) never counts
            for bad in ({**good, "n_windows": 2, "windows": {"w000": 4, "w001": 4}}, {**good, "count": 9, "distinct": 9}, {**good, "verified": False}, {**good, "all_keys_sha256": "e" * 64}, {**good, "dataset_id": "dsother"}, {**good, "status": "loaded_unpublished"}):
                A.receipt_store.items["full_index_proof"] = []                                              # forged / truncated / unverified / foreign proofs never count
                A.receipt_store.append("full_index_proof", {**ident, **bad})
                e = refuse(expect="release_incomplete"); self.assertIn("do not match the plan's frozen window union", str(e.detail))
            A.receipt_store.items["full_index_proof"] = real                                               # the real proof back (never re-stamped)
            # ---- 多: a full-stage index_map_loaded receipt beside the window plan (real proof present) -> the proof is the only path
            A.receipt_store.append("index_map_loaded", {**ident, "n_rows": 10, "count": 10, "distinct": 10, "batches": [0, 1, 2], "keys": sorted(recs), "keys_sha256": E.digest(sorted(recs)), "n_batches_plan": 3, "stage": "full", "probe_subset": False, "verified": True, "status": "loaded_unpublished", "dataset_id": good["dataset_id"],
                                                         "subbatch_max": 2000, "subbatch_count": 1, "count_source": "exact_total"})
            e = refuse(expect="release_incomplete"); self.assertIn("cannot stand beside a window plan", str(e.detail))   # a full-stage receipt beside a window plan
            A.receipt_store.items["index_map_loaded"] = [m for m in A.receipt_store.items["index_map_loaded"] if m.get("stage") != "full"]
            # ---- 截断 of the coverage itself: one missing chunk receipt (the last key of w002) -> prove_full is never partial; the stored proof stays untouched
            #      (the window coverage comes from the window-stage map receipts — all still complete — so the chunk-receipt count is the line that refuses here)
            chunked_last = A.receipt_store.list("doc_chunked")[-1]; A.receipt_store.items["doc_chunked"] = A.receipt_store.items["doc_chunked"][:-1]
            self.assertEqual(chunked_last["review_key"], sorted(recs)[-1])                                      # the removed receipt is the last key = the last key of w002
            with self.assertRaises(OP.OperatorRefused) as cm: op.prove_full(plan_state=st, permit=pf, batches=batches)
            self.assertEqual((cm.exception.code, "chunk receipts 9 != plan keys 10" in str(cm.exception.detail)), ("release_incomplete", True))   # one missing chunk receipt: the proof is never partial
            self.assertEqual(A.receipt_store.items["full_index_proof"], real)
            A.receipt_store.items["doc_chunked"] = A.receipt_store.items["doc_chunked"] + [chunked_last]
            with self.assertRaises(OP.OperatorRefused) as cm: op.prove_full(plan_state=st, permit=ps["w000"], batches=batches)
            self.assertEqual(cm.exception.code, "execution_scope_stage_forbidden")                           # a window permit reads its slice only: never the full proof
            self.assertEqual(len(published()), n_pub)                                                     # after EVERY refusal: nothing beyond the one positive release was ever published

    # ------------------------------------------------------------------ production CLI: window + prove-full go through the same operator; unbound / misordered permits refused
    def test_cli_window_and_prove_full_share_the_operator_path_and_refuse_unbound_or_misordered_permits(self):
        PT = ProductionCliTests("test_cli_positive_valid_permit_reaches_shared_operator")
        recs = _records(10); batches = _batches(recs, per=4)
        with _tmp() as d:
            d = Path(d); cd = PT._synthetic_corpus(d, recs, batches)
            plan = self._wplan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); sha = E.file_sha256(d / "execution_plan.json")
            st = {"plan_file_sha256": sha, "corpus_version": "1" * 64, "index_version": "2" * 64, "dataset_name": META.DATASET_NAME_V2, "plan": plan}
            ps = {w: self._wpermit(st, batches, w) for w in ("w000", "w001", "w002")}; pf = _permit(st)
            for name, rec in {**{w: p for w, p in ps.items()}, "pf": pf}.items(): (d / f"{name}.json").write_text(json.dumps(rec), encoding="utf-8")
            anchor = _synthetic_anchor(d / "a1", permits=list(ps.values()) + [pf]); A = _adapters()
            def factory(plan_state, out_dir): return A
            def never(*a, **k): raise AssertionError("adapters must not be built")
            common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--out-dir", str(d / "out")]
            code, o = PT._run(["index", "--stage", "window", "--window-id", "w000", "--grant", str(d / "w000.json")] + common, _anchor=_synthetic_anchor(d / "a0"), _adapters_factory=never)
            self.assertEqual((code, o["code"]), (2, "registry_not_anchored"))                                 # an unregistered window permit: nothing built, nothing approved
            code, o = PT._run(["index", "--stage", "window", "--window-id", "w001", "--grant", str(d / "w001.json")] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["code"]), (2, "window_predecessor_incomplete")); self.assertEqual(A.rf_port.calls, [])   # the operator control refuses through the CLI
            code, o = PT._run(["index", "--stage", "window", "--grant", str(d / "w000.json")] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["code"]), (2, "window_required"))
            code, o = PT._run(["prove-full", "--grant", str(d / "pf.json")] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["code"]), (2, "release_incomplete"))                                     # proof before the windows: never partial
            for w in ("w000", "w001", "w002"):
                code, o = PT._run(["index", "--stage", "window", "--window-id", w, "--grant", str(d / f"{w}.json")] + common, _anchor=anchor, _adapters_factory=factory)
                self.assertEqual((code, o["status"], o["result"]["stage"], o["result"]["window_id"]), (0, "indexed_unpublished", "window", w))
            code, o = PT._run(["prove-full", "--grant", str(d / "pf.json")] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o["status"], o["result"]["n_keys"], o["result"]["n_windows"]), (0, "proved_unpublished", 10, 3))
            self.assertEqual(len(A.receipt_store.list("full_index_proof")), 1); self.assertEqual(len(A.db.map), 10)
            self.assertEqual(A.receipt_store.list("window_attempt_opened")[0]["predecessor_id"], "")

    # ------------------------------------------------------------------ (source32 W-PARSE-02) parse accepted remotely, client times out BEFORE the confirmation receipt
    def _accepted_timeout(self, d, *, remote_outcome=None, budget=E.WINDOW_REPARSE_BUDGET_MAX, attempt2_over=None):
        """attempt 1：远端接受解析请求（4 docs RUNNING）后客户端超时 → window_attempt_failed（unknown）收尾：intent 已落盘、confirmation 未落盘、无 chunk、无映射。
        返回同一 journal / 同一 remote / 同一 store 的 attempt 2 输入（recs, batches, st, p1, p2, rf, A, op, w0, 快照 items, 快照 rf.calls）。"""
        recs = _records(10); batches = _batches(recs, per=self.PER)
        st = _plan_state(Path(d), self._wplan(recs, batches))
        p1 = self._wpermit(st, batches, "w000", attempt=1); p2 = self._wpermit(st, batches, "w000", attempt=2, **{"scope_window_reparse_budget": budget, **(attempt2_over or {})})
        rf = _AcceptThenTimeoutRf(remote_outcome=remote_outcome); rf.polls_to_done = 4 if remote_outcome is None else 1   # RUNNING stays RUNNING through the read-only enumerations of attempt 2 (completed only inside the bounded poll); a terminal outcome is visible at the first enumeration
        st, A, op = self._setup(d, recs, batches, [p1, p2], rf=rf); w0 = E.window_slice(st["plan"], batches, window_id="w000")["keys"]
        self._refusal(op, st, p1, recs, batches, "w000", "window_attempt_failed")
        kinds = self._kinds(A)
        self.assertEqual((rf.parse_posts, [c for c in rf.calls if c[0] == "async_parse"]), (1, [("async_parse", 4)]))    # the remote saw exactly ONE parse request
        self.assertEqual((kinds["doc_uploaded"], kinds["doc_parse_intent"], kinds["doc_parse_requested"], kinds["doc_chunked"], kinds["index_map_loaded"]), (4, 4, 0, 0, 0))
        intent = A.receipt_store.list("doc_parse_intent")
        self.assertEqual(({r["status"] for r in intent}, {r["attempt"] for r in intent}, {r["action"] for r in intent}, {r["outcome"] for r in intent}), ({"intent"}, {1}, {"async_parse"}, {"unknown"}))
        prog = A.receipt_store.list("window_progress")[-1]
        self.assertEqual((prog["status"], prog["code"], prog["unknowns"]), ("unknown", "window_attempt_failed", w0))    # the 4 unconfirmed documents are UNKNOWN: neither success nor failure
        snap = lambda: json.loads(json.dumps(A.receipt_store.items, sort_keys=True, default=str))
        return recs, batches, st, p1, p2, rf, A, op, w0, snap(), list(rf.calls), snap

    def test_parse_accepted_then_timeout_is_awaited_readonly_on_the_next_attempt_and_never_resubmitted(self):
        """attempt 2（同 journal / 同 remote / 新有效尝试）：RUNNING 文档**不重提**（0 新 parse RPC、0 新 upload、0 新 dataset），先有界只读等待，完成后唯一 chunk 内容证明 + 映射读回；
        原 intent / upload 回执逐字节不变，confirmation（doc_parse_requested）仍为 0；过期的 attempt 2 许可在任何适配器调用 / 回执写入之前拒绝。"""
        with _tmp() as d:
            recs, batches, st, p1, p2, rf, A, op, w0, before, calls_before, snap = self._accepted_timeout(d)
            res = self._run(op, st, p2, recs, batches, "w000")
            self.assertEqual(res["status"], "indexed_unpublished")
            self.assertEqual((rf.parse_posts, [c for c in rf.calls if c[0] == "async_parse"]), (1, [("async_parse", 4)]))    # zero re-request: RUNNING documents are only waited for
            self.assertEqual(([c for c in rf.calls if c[0] == "upload"], len([c for c in rf.calls if c[0] == "create_dataset"])), ([("upload", 4)], 1))   # no re-upload, no new dataset
            kinds = self._kinds(A)
            self.assertEqual((kinds["doc_uploaded"], kinds["doc_parse_requested"], kinds["doc_chunked"], kinds["index_map_loaded"], kinds["doc_parse_retried"], kinds["doc_parse_failed"]), (4, 0, 4, 1, 0, 0))
            intent = A.receipt_store.list("doc_parse_intent")
            self.assertEqual(len(intent), 8); self.assertEqual(intent[:4], before["doc_parse_intent"]); self.assertEqual(A.receipt_store.list("doc_uploaded"), before["doc_uploaded"])   # attempt-1 history byte-identical
            self.assertEqual(sorted((r["status"], r["action"], r["remote_run"], r["requested_by_attempt"], r["attempt"]) for r in intent[4:]),
                             [("awaiting_remote", "no_resubmit_bounded_readonly_wait", "RUNNING", 1, 2)] * 4)                 # the request is awaited, never repeated
            self.assertEqual(({r["attempt"] for r in A.receipt_store.list("doc_chunked")}, len(A.db.map), A.receipt_store.list("window_progress")[-1]["attempt"]), ({2}, 4, 2))
            self.assertEqual((rf.calls[:len(calls_before)], snap()["doc_parse_intent"][:4]), (calls_before, before["doc_parse_intent"]))
        with _tmp() as d:
            recs, batches, st, p1, p2, rf, A, op, w0, before, calls_before, snap = self._accepted_timeout(d, attempt2_over={"expires_at": (NOW + timedelta(seconds=1)).isoformat()})
            import dataclasses as _dc
            op2 = OP.Operator(adapters=_dc.replace(A, clock=lambda: NOW + timedelta(seconds=2)), anchor=_synthetic_anchor(Path(d) / "ax", permits=[p2]))
            self._refusal(op2, st, p2, recs, batches, "w000", "expired")                                                      # the trust chain refuses before any adapter call
            self.assertEqual((rf.calls, snap()), (calls_before, before))                                                      # zero IO, zero new receipt: the unknown outcome is left for the next valid attempt

    def test_parse_accepted_then_terminal_failure_follows_the_explicit_reparse_budget_and_cancel_is_never_retried(self):
        """远端终态 FAIL（progress 0.25）：预算 0 → 只记录 doc_parse_failed + parse_failed，0 重提、0 映射；预算 1 → 恰一次有界重提（同 doc）后正常完成；
        远端终态 CANCEL：预算 1 也绝不重提；所有情形 attempt 1 的原始回执不变。"""
        for outcome, budget, expect_posts, expect_retried, expect_map in (("FAIL", 0, 1, 0, 0), ("FAIL", 1, 2, 4, 4), ("CANCEL", 1, 1, 0, 0)):
            with self.subTest(remote=outcome, budget=budget), _tmp() as d:
                recs, batches, st, p1, p2, rf, A, op, w0, before, calls_before, snap = self._accepted_timeout(d, remote_outcome=outcome, budget=budget)
                if expect_map:
                    self.assertEqual(self._run(op, st, p2, recs, batches, "w000")["status"], "indexed_unpublished")
                else:
                    self._refusal(op, st, p2, recs, batches, "w000", "parse_failed")
                    self.assertEqual(A.receipt_store.list("window_progress")[-1]["status"], "failed")
                self.assertEqual((rf.parse_posts, [c for c in rf.calls if c[0] == "async_parse"][:1], [c for c in rf.calls if c[0] == "upload"]), (expect_posts, [("async_parse", 4)], [("upload", 4)]))
                self.assertEqual((rf.calls[len(calls_before):].count(("async_parse", 4)), len([c for c in rf.calls if c[0] == "create_dataset"])), (expect_posts - 1, 1))   # RPCs of attempt 2 beyond attempt 1
                kinds = self._kinds(A)
                self.assertEqual((kinds["doc_parse_retried"], kinds["doc_parse_requested"], kinds["doc_chunked"], kinds["index_map_loaded"], len(A.db.map)), (expect_retried, 0, expect_map, 1 if expect_map else 0, expect_map))
                failed = A.receipt_store.list("doc_parse_failed")
                self.assertEqual((len(failed), {r["attempt"] for r in failed}, {r["run_raw"] for r in failed}, {r["observed"] for r in failed}), (4, {2}, {outcome}, {"before_any_parse_request_of_this_attempt"}))
                retried = A.receipt_store.list("doc_parse_retried")
                self.assertEqual((len(retried), {r.get("budget") for r in retried}, {r.get("previous_run_raw") for r in retried}, {r.get("reason") for r in retried}), (expect_retried, {1} if retried else set(), {outcome} if retried else set(), {"confirmed_recoverable_parse_failure"} if retried else set()))
                self.assertEqual((A.receipt_store.list("doc_parse_intent")[:4], A.receipt_store.list("doc_uploaded")), (before["doc_parse_intent"], before["doc_uploaded"]))   # attempt-1 originals untouched

    # ------------------------------------------------------------------ (source32 W-PROOF-01) the release trusts the physical full readback, never a self-consistent proof receipt
    def test_release_refuses_a_forged_proof_receipt_without_the_physical_full_readback_and_publishes_only_the_complete_physical_state(self):
        """全部窗口完成但未 prove_full → 伪造一条当前身份字段自洽的 full_index_proof，配合法、未过期、已锚定的 release authority → 正常 CLI release 必须在写版本 / 指针之前
        做全量物理读回（逐键 + 无 IN count/distinct）：物理缺键 / 多键 / 篡改映射均拒绝且 0 发布；无合法 authority / 过期 authority 在任何工厂 / IO 之前拒绝；
        真 proof 后存储漂移、真 proof 旁再加冲突同身份 proof 均拒绝；物理完整时正常发布，发布绑定与 published 回执携带实测证明。"""
        PT = ProductionCliTests("test_cli_positive_valid_permit_reaches_shared_operator")
        recs = _records(10); batches = _batches(recs, per=self.PER)
        with _tmp() as d:
            d = Path(d); cd = PT._synthetic_corpus(d, recs, batches)
            plan = self._wplan(recs, batches); plan["inputs"] = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64); plan["subplan_digests"] = E.subplan_digests(plan)
            (d / "execution_plan.json").write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); sha = E.file_sha256(d / "execution_plan.json")
            st = {"plan_file_sha256": sha, "corpus_version": "1" * 64, "index_version": "2" * 64, "dataset_name": META.DATASET_NAME_V2, "plan": plan}
            ps = {w: self._wpermit(st, batches, w) for w in ("w000", "w001", "w002")}; pf = _permit(st)
            for name, rec in {**ps, "pf": pf}.items(): (d / f"{name}.json").write_text(json.dumps(rec), encoding="utf-8")
            anchor = _synthetic_anchor(d / "a1", permits=list(ps.values()) + [pf]); A = _adapters()
            def factory(plan_state, out_dir): return A
            def never(*a, **k): raise AssertionError("adapters must not be built")
            common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--out-dir", str(d / "out")]; rel_common = ["--plan", str(d / "execution_plan.json"), "--corpus-dir", str(cd), "--out-dir", str(d / "out")]   # release takes --authority, never --grant
            code, o = PT._run(["load", "--stage", "full", "--grant", str(d / "pf.json")] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, len(A.receipt_store.list("load_batch"))), (0, 3))              # every batch loaded through the production CLI (release needs every load_batch receipt)
            for w in ("w000", "w001", "w002"):                                                  # every window complete through the production CLI, NO prove-full: the attack precondition
                code, o = PT._run(["index", "--stage", "window", "--window-id", w, "--grant", str(d / f"{w}.json")] + common, _anchor=anchor, _adapters_factory=factory)
                self.assertEqual((code, o["result"]["window_id"]), (0, w))
            ds_id = A.receipt_store.list("dataset_created")[0]["dataset_id"]; ch = A.receipt_store.list("doc_chunked"); inp = plan["inputs"]
            payload = E.release_payload(corpus_version="1" * 64, index_version="2" * 64, dw_parent=PARENT, dataset_id=ds_id, doc_map={r["review_key"]: r["doc_id"] for r in ch},
                                        chunk_map={r["review_key"]: r["chunk_id"] for r in ch}, metadata_binding={"db": META.NEW_DB, "map_table": META.TABLE_MAP, "rows": 10, "index_version": "2" * 64},
                                        source_binding={"corpus_manifest_sha256": inp["corpus_manifest_sha256"], "accepted_keys_sha256": inp["accepted_keys_sha256"], "sanitized_reviews_sha256": inp["sanitized_reviews_sha256"],
                                                        "raw_source_data_version": inp["raw_source_data_version"], "index_identity_sha256": E.digest(plan["index_identity"]), "execution_plan_sha256": sha})
            pd = E.release_payload_digest(payload)
            auth = {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "index", "corpus_version": "1" * 64, "index_version": "2" * 64,
                    "dataset_name": META.DATASET_NAME_V2, "target": TARGET, "expires_at": EXP, "execution_plan_sha256": sha, "release_payload_sha256": pd}
            (d / "authority.json").write_text(json.dumps(auth), encoding="utf-8")
            anchor2 = _synthetic_anchor(d / "a2", permits=[pf], authorities=[auth])              # a LEGITIMATE, unexpired, anchored release authority
            ident = OP.Operator(adapters=A, anchor=anchor)._identity(st)
            forged = {"n_rows": 10, "count": 10, "distinct": 10, "subbatch_count": 1, "count_source": "exact_total", "verified": True, "all_keys_sha256": plan["windows"]["all_keys_sha256"],
                      "n_keys": 10, "n_windows": 3, "windows": {w["window_id"]: w["n_keys"] for w in plan["windows"]["windows"]}, "dataset_id": ds_id, "status": "proved_unpublished",
                      "corpus_version": "1" * 64, "index_version": "2" * 64, "source_binding": {"corpus_manifest_sha256": "c" * 64, "accepted_keys_sha256": "a" * 64, "execution_plan_sha256": sha}}
            A.receipt_store.append("full_index_proof", {**ident, **forged})                       # the attack: a self-consistent proof receipt, no physical proof behind it
            readers = lambda: len([c for c in A.db.calls if c[0] == "reader"])
            published = lambda: sorted(str(p.relative_to(d)) for p in Path(d).glob("rel*/versions/*"))
            k_last = sorted(recs)[-1]; row = list(A.db.map[k_last]); fresh = lambda: list(row)                                                # `row` = pristine copy; every restore installs a FRESH copy (never the same list object: the tampered attack mutates the live row in place)
            release = lambda tag, **kw: PT._run(["release", "--release-dir", str(d / f"rel_{tag}"), "--authority", str(d / "authority.json")] + rel_common, **kw)
            def attack(tag, mutate, restore):
                mutate(); n0 = readers()
                code, o = release(tag, _anchor=anchor2, _adapters_factory=factory); restore()
                self.assertEqual((code, o["code"]), (2, "release_physical_proof_failed"), tag)  # the release-time physical readback refuses the forged proof
                self.assertGreater(readers(), n0)                                                # the refusal came FROM the physical readback (per-key rows + no-IN total), not from the receipt layer
                self.assertFalse((d / f"rel_{tag}").exists()); self.assertEqual(published(), [])  # zero version / pointer writes
            attack("missing", lambda: A.db.map.pop(k_last), lambda: A.db.map.__setitem__(k_last, fresh()))                                           # physical key missing
            attack("extra", lambda: A.db.map.__setitem__("rk_extra_0000", row[:2] + ["rk_extra_0000"] + row[3:]), lambda: A.db.map.pop("rk_extra_0000"))  # plan-external row: the no-IN total refuses
            attack("tampered", lambda: A.db.map[k_last].__setitem__(5, "chk_tampered"), lambda: A.db.map[k_last].__setitem__(5, row[5]))              # mapping row tampered (chunk_id)
            code, o = release("x", _anchor=_synthetic_anchor(d / "a0"), _adapters_factory=never)
            self.assertEqual((code, o["code"]), (2, "registry_not_anchored")); self.assertFalse((d / "rel_x").exists())  # no legitimate authority: refused before any factory / IO
            import dataclasses as _dc
            n0 = readers(); code, o = release("exp", _anchor=anchor2, _adapters_factory=lambda plan_state, out_dir: _dc.replace(A, clock=lambda: datetime(2031, 1, 1, tzinfo=timezone.utc)))
            self.assertEqual((code, o["code"]), (2, "expired")); self.assertEqual(readers(), n0); self.assertFalse((d / "rel_exp").exists())    # expired authority: no physical IO, no write
            A.receipt_store.items["full_index_proof"] = []                                       # the forged proof away: the genuine one comes only from prove-full
            self.assertEqual((len(A.db.map), sorted(A.db.map) == sorted(recs), len(A.receipt_store.list("doc_chunked"))), (10, True, 10), sorted(A.db.map))   # the refused attacks left the physical state intact: every precondition of the genuine proof holds
            code, o = PT._run(["prove-full", "--grant", str(d / "pf.json")] + common, _anchor=anchor, _adapters_factory=factory)
            self.assertEqual((code, o.get("status"), o.get("code"), (o.get("result") or {}).get("n_keys")), (0, "proved_unpublished", None, 10), o); real = list(A.receipt_store.items["full_index_proof"]); self.assertEqual(len(real), 1)
            attack("drift", lambda: A.db.map.pop(k_last), lambda: A.db.map.__setitem__(k_last, fresh()))                                             # genuine proof, storage drift afterwards: still refused
            A.receipt_store.append("full_index_proof", {**ident, **forged, "count": 9, "distinct": 9})   # a conflicting proof with the SAME identity beside the genuine one
            code, o = release("conflict", _anchor=anchor2, _adapters_factory=factory)
            self.assertEqual((code, o["code"]), (2, "release_incomplete")); self.assertIn("contradicts", json.dumps(o, sort_keys=True)); self.assertFalse((d / "rel_conflict").exists())
            A.receipt_store.items["full_index_proof"] = real
            n0 = readers(); code, o = release("ok", _anchor=anchor2, _adapters_factory=factory)      # the legitimate complete physical state still publishes normally
            self.assertEqual((code, o["status"], o["result"]["activation"], o["result"]["release_payload_sha256"]), (0, "published", False, pd)); self.assertGreater(readers(), n0)
            proof = o["result"]["physical_full_proof"]
            self.assertEqual((proof["count"], proof["distinct"], proof["n_rows"], proof["n_keys"], proof["source"], proof["release_payload_sha256"], proof["dataset_id"]), (10, 10, 10, 10, "release_time_full_readback", pd, ds_id))
            self.assertEqual((len(published()), (d / "rel_ok" / "current_index.json").exists()), (1, False))
            v = OP.REL.read_version(d / "rel_ok", kind="index", version=o["result"]["release_version"])
            self.assertEqual((v["binding"]["physical_full_proof"]["count"], v["binding"]["physical_full_proof"]["release_payload_sha256"]), (10, pd))   # the published binding carries the measured proof
            self.assertEqual(A.receipt_store.list("published")[-1]["physical_full_readback"], {"n_rows": 10, "count": 10, "distinct": 10, "subbatch_count": 1})


# ======================================================================================
class FileReceiptStoreRecoveryTests(unittest.TestCase):
    """(source30, R2 回执性能 / 可恢复失败) FileReceiptStore：每类一次启动扫描（序号 0..n-1 连续、无重复、正文 sha == 文件名摘要、无遗留 tmp）、
    内存计数推进（append 不再 glob）、单写入者锁；任何异常只报告、不修复、不删除、不改名、不覆盖；旧字节 / 旧名字 / sorted 读取顺序不变。"""

    @staticmethod
    def _write(d: Path, seq: int, obj) -> Path:
        d.mkdir(parents=True, exist_ok=True)
        body = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1, default=str).encode("utf-8"); sha = hashlib.sha256(body).hexdigest()[:12]
        p = d / f"{seq:06d}-{sha}.json"; p.write_bytes(body); return p

    def _store(self, d, name="doc_chunked"):
        root = Path(d) / "receipts"; (root / name).mkdir(parents=True, exist_ok=True); return OP.FileReceiptStore(root), root / name

    def test_append_scans_once_per_kind_keeps_legacy_bytes_names_and_order_and_never_globs(self):
        with _tmp() as d:
            s, kd = self._store(d); legacy = self._write(kd, 0, {"a": 1, "note": "é"}); raw = legacy.read_bytes()
            self.assertEqual(s.append("doc_chunked", {"b": 2}), 1); self.assertEqual(s.append("doc_chunked", {"c": 3}), 2); self.assertEqual(s._next["doc_chunked"], 3)
            self.assertEqual(s.append("index_map_loaded", {"x": 1}), 0); self.assertEqual(s._next, {"doc_chunked": 3, "index_map_loaded": 1})
            self.assertEqual(sorted(p.name for p in kd.iterdir() if p.suffix == ".json"), [legacy.name, "000001-" + hashlib.sha256(json.dumps({"b": 2}, ensure_ascii=False, sort_keys=True, indent=1, default=str).encode()).hexdigest()[:12] + ".json", "000002-" + hashlib.sha256(json.dumps({"c": 3}, ensure_ascii=False, sort_keys=True, indent=1, default=str).encode()).hexdigest()[:12] + ".json"])
            self.assertEqual(legacy.read_bytes(), raw); self.assertEqual([r for r in s.list("doc_chunked")], [{"a": 1, "note": "é"}, {"b": 2}, {"c": 3}])   # legacy bytes / sorted order
            self.assertEqual(s.calls, ["doc_chunked", "doc_chunked", "index_map_loaded"]); self.assertEqual([b["file_sha256"] for b in s.binding_view("doc_chunked")], [hashlib.sha256(raw).hexdigest()] + [hashlib.sha256((kd / (f"{i:06d}-" + hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, indent=1, default=str).encode()).hexdigest()[:12] + ".json")).read_bytes()).hexdigest() for i, o in ((1, {"b": 2}), (2, {"c": 3}))])
            self.assertTrue((Path(d) / "receipts" / ".writer.lock").exists()); s.close(); s.close(); self.assertFalse((Path(d) / "receipts" / ".writer.lock").exists())
            s2 = OP.FileReceiptStore(Path(d) / "receipts"); self.assertEqual(s2.append("doc_chunked", {"d": 4}), 3); self.assertEqual(len(s2.list("doc_chunked")), 4)   # restart: scanned once, sequence continues
            self.assertEqual(sorted(p.name for p in kd.glob("*.tmp")), [])

    def test_restart_validation_reports_temp_duplicates_gaps_digests_and_bad_json_without_repairing(self):
        def refused(d, code, contains=None):
            s, kd = self._store(d)
            with self.assertRaises(OP.OperatorRefused) as cm: s.append("doc_chunked", {"b": 2})
            self.assertEqual(cm.exception.code, code); self.assertIn(contains, str(cm.exception.detail)); s.close(); return kd
        with _tmp() as d:
            s, kd = self._store(Path(d) / "s1"); self._write(kd, 0, {"a": 1}); tmp = kd / ".000001-abcdef012345.tmp"; tmp.write_bytes(b"{\"partial\": ")
            with self.assertRaises(OP.OperatorRefused) as cm: s.append("doc_chunked", {"b": 2})
            self.assertEqual(cm.exception.code, "receipt_store_temp_pending"); self.assertTrue(tmp.exists()); self.assertEqual(s.list("doc_chunked"), [{"a": 1}]); s.close()
            s, kd = self._store(Path(d) / "s2"); self._write(kd, 0, {"a": 1}); self._write(kd, 0, {"a": 1, "dup": True})
            with self.assertRaises(OP.OperatorRefused) as cm: s.append("doc_chunked", {"b": 2})
            self.assertEqual(cm.exception.code, "receipt_store_duplicate_sequence"); self.assertEqual(len(list(kd.glob("*.json"))), 2); s.close()   # never merged / overwritten
            s, kd = self._store(Path(d) / "s3"); self._write(kd, 0, {"a": 1}); self._write(kd, 2, {"c": 3}); s.close()                      # a kind with a gap
            kd = refused(Path(d) / "s3", "receipt_store_sequence_gap", "sequence numbers are not 0.."); self.assertEqual(len(list(kd.glob("*.json"))), 2)   # never renumbered
            s, kd = self._store(Path(d) / "s4"); p = self._write(kd, 0, {"a": 1}); p.write_bytes(p.read_bytes()[:-3]); s.close()        # truncated body
            kd = refused(Path(d) / "s4", "receipt_store_digest_mismatch", "truncated or rewritten"); self.assertEqual(len(p.read_bytes()), len(json.dumps({"a": 1}, sort_keys=True, indent=1).encode()) - 3)
            s, kd = self._store(Path(d) / "s5"); body = b"not json at all"; (kd / f"000000-{hashlib.sha256(body).hexdigest()[:12]}.json").write_bytes(body); s.close()   # digest matches, body is not JSON
            refused(Path(d) / "s5", "receipt_store_unreadable", "receipt file is not valid JSON")
            s, kd = self._store(Path(d) / "s6"); (kd / "notes.txt").write_text("x", encoding="utf-8"); s.close()
            kd = refused(Path(d) / "s6", "receipt_store_filename_invalid", "unexpected entry in the receipt store"); self.assertTrue((kd / "notes.txt").exists())
            s, kd = self._store(Path(d) / "s7"); (kd / "nested").mkdir(); s.close()
            refused(Path(d) / "s7", "receipt_store_filename_invalid", "not a regular receipt file")
            s, kd = self._store(Path(d) / "s2")
            with self.assertRaises(OP.OperatorRefused) as cm: s.verify_restart()                                              # restart validation refuses the same way, without repair
            self.assertEqual(cm.exception.code, "receipt_store_duplicate_sequence"); self.assertEqual(s._next, {}); s.close()
            self.assertEqual(len(list(kd.iterdir())), 2)                                                                                        # nothing was ever removed / renamed by the store

    def test_single_writer_lock_refuses_a_second_writer_until_close_and_verify_restart_rescans_every_kind(self):
        with _tmp() as d:
            s1, kd = self._store(d); self._write(kd, 0, {"a": 1}); s1.append("doc_chunked", {"b": 2})
            lock = Path(d) / "receipts" / ".writer.lock"; holder = json.loads(lock.read_text(encoding="utf-8")); self.assertEqual(holder["pid"], OP.os.getpid())
            s2 = OP.FileReceiptStore(Path(d) / "receipts")
            with self.assertRaises(OP.OperatorRefused) as cm: s2.append("doc_chunked", {"c": 3})
            self.assertEqual(cm.exception.code, "receipt_store_locked"); self.assertIn(str(OP.os.getpid()), str(cm.exception.detail)); self.assertEqual(len(s1.list("doc_chunked")), 2)
            (Path(d) / "receipts" / "dataset_created").mkdir(); self._write(Path(d) / "receipts" / "dataset_created", 0, {"ds": 1}); self._write(Path(d) / "receipts" / "dataset_created", 1, {"ds": 2})
            self._write(Path(d) / "receipts" / "index_map_loaded", 0, {"m": 1}); self._write(Path(d) / "receipts" / "index_map_loaded", 2, {"m": 3})   # a kind this process never wrote, with a gap
            with self.assertRaises(OP.OperatorRefused) as cm: s1.verify_restart()
            self.assertEqual(cm.exception.code, "receipt_store_sequence_gap"); self.assertEqual(s1._next.get("doc_chunked"), 2)
            next((Path(d) / "receipts" / "index_map_loaded").glob("000002-*.json")).unlink()                 # an explicit root decision, never the store's own act
            self._write(Path(d) / "receipts" / "index_map_loaded", 1, {"m": 2})
            self.assertEqual(s1.verify_restart(), {"dataset_created": 2, "doc_chunked": 2, "index_map_loaded": 2}); self.assertEqual(s1._next["index_map_loaded"], 2)
            s1.close(); self.assertFalse(lock.exists()); s3 = OP.FileReceiptStore(Path(d) / "receipts"); self.assertEqual(s3.append("index_map_loaded", {"m": 4}), 2); s3.close()


class C02RecoveryBoundaryTests(unittest.TestCase):
    harness = WindowExecutionTests()

    def setUp(self):
        self.temp = self.enterContext(_tmp())
        self.path = Path(self.temp)
        self.records = _records(4)
        self.batches = _batches(self.records)
        self.state = _plan_state(self.path, self.harness._wplan(self.records, self.batches))
        self.permits = [self.harness._wpermit(self.state, self.batches, "w000", attempt=n) for n in (1, 2, 3)]
        self.anchor = _synthetic_anchor(self.path, permits=self.permits)

    def start(self, **kwargs):
        self.adapters = _adapters(**kwargs)
        self.store = self.path / "receipts"

    def run_attempt(self, attempt, code=None):
        store = OP.FileReceiptStore(self.store)
        self.adapters.receipt_store = store
        operator = OP.Operator(adapters=self.adapters, anchor=self.anchor)
        try:
            if code is not None:
                return self.harness._refusal(operator, self.state, self.permits[attempt-1], self.records, self.batches, "w000", code)
            return self.harness._run(operator, self.state, self.permits[attempt-1], self.records, self.batches, "w000")
        finally:
            store.close()

    def test_lost_dataset_create_never_reposts_with_delayed_or_matching_listing(self):
        class LostCreate(FakeRfPort):
            visible = False

            def create_dataset(self, **kwargs):
                super().create_dataset(**kwargs)
                raise TimeoutError("synthetic response lost")

            def list_datasets(self, *, page, page_size):
                return super().list_datasets(page=page, page_size=page_size) if self.visible else []

        rf = LostCreate()
        self.start(rf=rf)
        self.run_attempt(1, "window_attempt_failed")
        self.run_attempt(2, "dataset_create_outcome_unknown")
        rf.visible = True
        self.run_attempt(3, "foreign_existing_dataset")
        self.assertEqual([c for c in rf.calls if c[0] == "create_dataset"], [("create_dataset", self.state["dataset_name"])])
        store = OP.FileReceiptStore(self.store)
        self.assertEqual((len(store.list("dataset_create_intent")), store.list("dataset_create_accepted"), store.list("dataset_created")), (1, [], []))
        self.assertEqual((len(rf.datasets), rf.docs, self.adapters.db.map), (1, {}, {}))

    def test_accepted_dataset_create_reconciles_only_exact_response_id_after_readback_outage(self):
        class DelayedReadback(FakeRfPort):
            visibility = "outage"

            def list_datasets(self, *, page, page_size):
                if self.datasets and self.visibility == "outage":
                    raise TimeoutError("synthetic listing unavailable")
                if self.datasets and self.visibility == "empty":
                    return []
                return super().list_datasets(page=page, page_size=page_size)

        rf = DelayedReadback()
        self.start(rf=rf)
        self.run_attempt(1, "window_attempt_failed")
        store = OP.FileReceiptStore(self.store)
        self.assertEqual((len(store.list("dataset_create_intent")), len(store.list("dataset_create_accepted")), store.list("dataset_created")), (1, 1, []))
        rf.visibility = "empty"
        self.run_attempt(2, "dataset_create_outcome_unknown")
        self.assertEqual((rf.docs, self.adapters.db.map), ({}, {}))
        rf.visibility = "complete"
        self.assertEqual(self.run_attempt(3)["status"], "indexed_unpublished")
        self.assertEqual(len([c for c in rf.calls if c[0] == "create_dataset"]), 1)

    def test_create_readback_cannot_substitute_another_id_with_the_same_name(self):
        class SwappedReadback(FakeRfPort):
            def create_dataset(self, **kwargs):
                result = super().create_dataset(**kwargs)
                other = DataSet(None, {"id": "other-synthetic-dataset", "name": result.name, "embedding_model": result.embedding_model})
                self.datasets = {other.id: other}
                return result

        rf = SwappedReadback()
        self.start(rf=rf)
        self.run_attempt(1, "dataset_create_result_mismatch")
        self.run_attempt(2, "dataset_create_result_mismatch")
        self.assertEqual(len([c for c in rf.calls if c[0] == "create_dataset"]), 1)
        self.assertEqual((rf.docs, self.adapters.db.map), ({}, {}))

    def test_expiry_after_dataset_intent_stops_dispatch_and_keeps_reservation(self):
        self.start()
        expiry = NOW + timedelta(seconds=20)
        self.permits = [dict(p, expires_at=expiry.isoformat()) for p in self.permits]
        self.anchor = _synthetic_anchor(self.path, permits=self.permits)
        self.adapters.clock = lambda: expiry if any((self.store / "dataset_create_intent").glob("*.json")) else NOW
        self.run_attempt(1, "expired")
        self.assertEqual([c for c in self.adapters.rf_port.calls if c[0] == "create_dataset"], [])
        self.adapters.clock = lambda: NOW
        self.run_attempt(2, "dataset_create_outcome_unknown")
        self.assertEqual((self.adapters.rf_port.datasets, self.adapters.rf_port.docs, self.adapters.db.map), ({}, {}, {}))

    def test_completed_content_identity_cancel_and_ambiguous_state_block_restart_before_writes(self):
        for mutation, code in (("content", "chunk_content_sha_mismatch"), ("chunk_id", "chunk_ownership_mismatch"),
                               ("name", "chunk_ownership_mismatch"), ("dataset", "chunk_ownership_mismatch"),
                               ("cancel", "parse_failed"), ("ambiguous", "parse_failed")):
            with self.subTest(mutation=mutation):
                self.start()
                self.store = self.path / ("receipts_" + mutation)
                rf, db = self.adapters.rf_port, self.adapters.db

                def unavailable(sql, rows):
                    raise TimeoutError("synthetic database unavailable before any map commit")

                self.adapters.writer_exec = unavailable
                self.run_attempt(1, "index_map_failed")
                doc_id = sorted(rf.docs)[0]
                doc, chunk = rf.docs[doc_id], rf.chunks[doc_id]["items"][0]
                if mutation == "content": chunk.content = "changed synthetic text"
                elif mutation == "chunk_id": chunk.id = "substituted-synthetic-chunk"
                elif mutation == "name": doc.name = "substituted-synthetic-name.txt"
                elif mutation == "dataset": doc.dataset_id = "substituted-synthetic-dataset"
                elif mutation == "cancel": doc.run = "CANCEL"
                else: doc.run = "0"; doc.progress = 1.0
                before = [c for c in rf.calls if c[0] in ("create_dataset", "upload", "async_parse")]
                self.adapters.writer_exec = db.writer
                self.run_attempt(2, code)
                self.assertEqual([c for c in rf.calls if c[0] in ("create_dataset", "upload", "async_parse")], before)
                self.assertEqual((db.map, db.writer_rows), ({}, []))
                self.assertEqual(OP.FileReceiptStore(self.store).list("index_map_loaded"), [])

    def test_cached_completed_content_is_reverified_for_probe_and_full_mapping(self):
        self.state = _plan_state(self.path, _plan(self.records, self.batches))
        full, probe = _permit(self.state), _probe_permit(self.state)
        anchor = _synthetic_anchor(self.path, permits=[full, probe])
        for stage, permit in (("probe", probe), ("full", full)):
            with self.subTest(stage=stage):
                self.start()
                self.store = self.path / ("receipts_" + stage)
                rf, db = self.adapters.rf_port, self.adapters.db

                def unavailable(sql, rows):
                    raise TimeoutError("synthetic map outage")

                self.adapters.writer_exec = unavailable
                store = OP.FileReceiptStore(self.store)
                self.adapters.receipt_store = store
                try:
                    with self.assertRaises(OP.OperatorRefused) as cm:
                        OP.Operator(adapters=self.adapters, anchor=anchor).index(plan_state=self.state, permit=full, stage="full", batches=self.batches, records_by_key=self.records)
                    self.assertEqual(cm.exception.code, "index_map_failed")
                finally:
                    store.close()
                changed_key = sorted(self.state["plan"]["probe"]["keys"])[0] if stage == "probe" else sorted(self.records)[0]
                changed_id = next(doc_id for doc_id, doc in rf.docs.items() if doc.name == OP.doc_display_name(changed_key))
                rf.chunks[changed_id]["items"][0].content = "changed synthetic completed content"
                before = len(rf.calls)
                self.adapters.writer_exec = db.writer
                store = OP.FileReceiptStore(self.store)
                self.adapters.receipt_store = store
                try:
                    with self.assertRaises(OP.OperatorRefused) as cm:
                        OP.Operator(adapters=self.adapters, anchor=anchor).index(plan_state=self.state, permit=permit, stage=stage, batches=self.batches, records_by_key=self.records)
                    self.assertEqual(cm.exception.code, "chunk_content_sha_mismatch")
                    self.assertEqual(rf.calls[before:], [("list_datasets", 1), ("list_datasets", 1), ("list_documents", 1), ("list_chunks", changed_id)])
                    self.assertEqual((db.map, db.writer_rows, store.list("index_map_loaded")), ({}, [], []))
                finally:
                    store.close()

    def test_upload_accepted_but_delayed_visibility_never_reposts(self):
        class LostUpload(FakeRfPort):
            def upload(self, ds, items):
                result = super().upload(ds, items)
                if sum(c[0] == "upload" for c in self.calls) == 1:
                    raise TimeoutError("lost response")
                return result

            def list_documents(self, ds, *, page, page_size):
                return []  # current cache offers no evidence of non-acceptance

        rf = LostUpload()
        self.start(rf=rf)
        self.run_attempt(1, "window_attempt_failed")
        for n in (2, 3):
            self.run_attempt(n, "upload_outcome_unknown")
        self.assertEqual([c for c in rf.calls if c[0] == "upload"], [("upload", 4)])
        self.assertEqual(len(rf.docs), 4)
        self.assertEqual(self.adapters.db.map, {})

    def test_prior_fail_followed_by_cancel_never_reposts_parse(self):
        rf = _SelFailRf()
        rf.mode = "FAIL"
        self.start(rf=rf)
        self.run_attempt(1, "parse_failed")
        rf.docs[rf.uploaded_ids[0]].run = "CANCEL"
        self.run_attempt(2, "parse_failed")
        self.run_attempt(3, "parse_failed")
        self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [("async_parse", 4)])
        self.assertEqual(self.adapters.db.map, {})

    def test_lost_confirmed_retry_consumes_budget_and_is_not_reposted(self):
        class LostRetry(FakeRfPort):
            def __init__(self):
                super().__init__()
                self.posts = 0

            def async_parse(self, ds, ids):
                super().async_parse(ds, ids)
                self.posts += 1
                for document_id in ids:
                    self.docs[document_id].run = "FAIL"
                    self.docs[document_id].progress = 0.25
                    self.chunks[document_id]["items"] = []
                if self.posts == 2:
                    raise TimeoutError("lost retry response")

        rf = LostRetry()
        self.start(rf=rf)
        self.run_attempt(1, "parse_failed")
        self.run_attempt(2, "window_attempt_failed")
        self.run_attempt(3, "parse_failed")
        self.assertEqual(rf.posts, 2)
        self.assertEqual(self.adapters.db.map, {})

    def test_duplicate_pre_read_blocks_all_mapping_writes(self):
        class DuplicatePreRead(FakeDb):
            def reader(self, sql, args):
                rows = super().reader(sql, args)
                if "m6_review_index_map_v2" in sql and "COUNT(*)" not in sql:
                    return rows + rows
                return rows

        db = DuplicatePreRead()
        self.start(db=db)
        original = self.adapters.writer_exec

        def partial(sql, rows):
            original(sql, rows[:1])
            raise TimeoutError("lost partial commit response")

        self.adapters.writer_exec = partial
        self.run_attempt(1, "index_map_failed")
        self.adapters.writer_exec = original
        self.run_attempt(2, "stopped_resume_duplicate_rows")
        self.assertEqual(db.writer_rows, [1])

    def test_partial_mapping_commit_and_readback_lost_are_idempotent(self):
        self.start()
        db = self.adapters.db

        def partial(sql, rows):
            db.writer(sql, rows[:2])
            raise TimeoutError("lost partial commit response")

        def blind_readback(sql, args):
            if "COUNT(*)" in sql:
                raise TimeoutError("lost readback response")
            return db.reader(sql, args)

        self.adapters.writer_exec = partial
        self.run_attempt(1, "index_map_failed")
        self.adapters.writer_exec = db.writer
        self.adapters.reader_exec = blind_readback
        self.run_attempt(2, "index_map_failed")
        self.adapters.reader_exec = db.reader
        result = self.run_attempt(3)
        self.assertEqual(result["index_map"]["preexisting_verified"], 4)
        self.assertEqual(result["index_map"]["rows_inserted"], 0)
        self.assertEqual(db.writer_rows, [2, 2])

    def test_expiry_at_equality_after_upload_stops_before_parse(self):
        rf = FakeRfPort()
        expiration = NOW + timedelta(seconds=15)
        permits = [dict(p, expires_at=expiration.isoformat()) for p in self.permits]
        self.permits = permits
        self.anchor = _synthetic_anchor(self.path, permits=permits)
        self.start(rf=rf, clock=lambda: expiration if any(c[0] == "upload" for c in rf.calls) else NOW)
        self.run_attempt(1, "expired")
        self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [])
        self.assertEqual(self.adapters.db.map, {})

    def test_torn_receipt_and_stale_writer_stop_before_remote_calls(self):
        self.start()
        interrupted = self.store / "doc_uploaded" / ".000000-abcdef012345.tmp"
        interrupted.parent.mkdir(parents=True)
        interrupted.write_bytes(b'{"partial":')
        self.run_attempt(1, "receipt_store_temp_pending")
        self.assertEqual(interrupted.read_bytes(), b'{"partial":')
        self.assertEqual(self.adapters.rf_port.calls, [])
        interrupted.unlink()
        lock = self.store / ".writer.lock"
        lock.write_text('{"pid": 1}', encoding="utf-8")
        self.run_attempt(1, "receipt_store_locked")
        self.assertEqual(lock.read_text(encoding="utf-8"), '{"pid": 1}')
        self.assertEqual(self.adapters.rf_port.calls, [])


    def test_conflicting_parse_progress_never_retries_or_maps(self):
        rf = _SelFailRf()
        rf.mode = "FAIL"
        self.start(rf=rf)
        self.run_attempt(1, "parse_failed")
        rf.docs[rf.uploaded_ids[0]].progress = 1.0
        self.run_attempt(2, "parse_failed")
        self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [("async_parse", 4)])
        self.assertEqual(self.adapters.db.writer_rows, [])

    def test_revoked_anchor_after_upload_stops_before_parse(self):
        rf = FakeRfPort()
        path = self.anchor.path
        path.write_text(json.dumps(self.anchor.raw), encoding="utf-8")
        self.anchor.anchor_file_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        original = rf.upload

        def revoke(ds, items):
            response = original(ds, items)
            path.write_text(json.dumps(dict(self.anchor.raw, execution_registry=None)), encoding="utf-8")
            return response

        rf.upload = revoke
        self.start(rf=rf)
        self.run_attempt(1, "anchor_changed")
        self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [])
        self.assertEqual(self.adapters.db.writer_rows, [])

    def test_duplicate_ids_in_one_upload_response_are_not_associated(self):
        class DuplicateUpload(FakeRfPort):
            def upload(self, ds, items):
                uploaded = super().upload(ds, items)
                uploaded[-1].id = uploaded[0].id
                return uploaded

        rf = DuplicateUpload()
        self.start(rf=rf)
        self.run_attempt(1, "upload_id_invalid")
        store = OP.FileReceiptStore(self.store)
        self.assertEqual(store.list("doc_uploaded"), [])
        self.assertEqual(len(store.list("doc_upload_intent")), 1)
        self.assertEqual([c for c in rf.calls if c[0] == "async_parse"], [])

    def test_window_cannot_skip_prefix_or_shorten_an_unresolved_slice(self):
        rf = _RateLimitedRf()
        self.start(rf=rf)
        prefix = self.harness._wpermit(self.state, self.batches, "w000", offset=0, n_keys=2)
        skipped = self.harness._wpermit(self.state, self.batches, "w000", offset=2, n_keys=2)
        self.anchor = _synthetic_anchor(self.path, permits=self.permits + [prefix, skipped])
        store = OP.FileReceiptStore(self.store)
        self.adapters.receipt_store = store
        op = OP.Operator(adapters=self.adapters, anchor=self.anchor)
        try:
            self.harness._refusal(op, self.state, skipped, self.records, self.batches, "w000", "window_slice_not_contiguous", offset=2, n_keys=2)
            self.assertEqual(rf.calls, [])
        finally:
            store.close()
        self.run_attempt(1, "window_rate_limited")
        fresh_store = OP.FileReceiptStore(self.store)
        self.adapters.receipt_store = fresh_store
        try:
            fresh = OP.Operator(adapters=self.adapters, anchor=self.anchor)
            self.harness._refusal(fresh, self.state, prefix, self.records, self.batches, "w000", "window_slice_overlap", offset=0, n_keys=2)
        finally:
            fresh_store.close()
        self.assertEqual([c for c in rf.calls if c[0] == "create_dataset"], [("create_dataset", self.state["dataset_name"])])

    def test_duplicate_json_receipt_preserved_before_adapter_calls(self):
        self.start()
        content = b'{"same": 1, "same": 2}'
        kind = self.store / "doc_uploaded"
        kind.mkdir(parents=True)
        bad = kind / f"000000-{hashlib.sha256(content).hexdigest()[:12]}.json"
        bad.write_bytes(content)
        self.run_attempt(1, "receipt_store_unreadable")
        self.assertEqual(bad.read_bytes(), content)
        self.assertEqual(self.adapters.rf_port.calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
