# -*- coding: utf-8 -*-
"""M6-B3 candidate r4 tests: services/m6_review_provisioning_v2.py — root anchor, provisioning driver (fake admin + faithful connector quoting), atomic/immutable publication.

标注：SYNTHETIC fake admin（**忠实模拟 mysql.connector 参数替换**：%s → 'escaped'）+ MemoryProfileStore（零 OS 文件）+ **mock ACL**（零 icacls / 零子进程，调用数如实计数）；
**绝不**调用 engine.default_connection_factory 或任何真实连接；真实 root anchor 只做拒绝断言（registries=null → 一切拒绝）；不创建真实 registry/authority/owned receipt。
所有 scratch 只在 Temp/kb514_author/M6-B3/execution_implementation_r2/scratch（作者允许输出目录内）。
"""
from __future__ import annotations

import hashlib as _hl
import importlib.util as _ilu
import json
import os
import re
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


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


def _tmp():
    return tempfile.TemporaryDirectory(dir=SCRATCH)


P = _load("m6_prov_t2", CAND / "services/m6_review_provisioning_v2.py")
E = _load("m6_exec_t2", CAND / "services/m6_review_execution_v2.py")
META = _load("m6_meta_t2p", CAND / "services/m6_review_metadata_v2.py")
PARENT = {"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0", "manifest_path": "x", "manifest_sha256": "bba39105016521ce38c6fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"}


# ------------------------------------------------------------------ faithful mysql.connector parameter substitution (str → 'escaped', backslash escapes)
def connector_substitute(sql: str, args: list) -> str:
    def quote(v):
        if v is None: return "NULL"
        if isinstance(v, bool): return "1" if v else "0"
        if isinstance(v, int): return str(v)
        s = str(v).replace("\\", "\\\\").replace("\x00", "\\0").replace("\n", "\\n").replace("\r", "\\r").replace("\x1a", "\\Z").replace("'", "\\'")
        return "'" + s + "'"
    out, parts = [], sql.split("%s")
    for i, part in enumerate(parts):
        out.append(part)
        if i < len(args): out.append(quote(args[i]))
    return "".join(out)


class _FakeAdmin:
    """内存 Doris 管理面：CREATE/GRANT 生效；SHOW ALL GRANTS 返回 **Doris 表格形状**（dictionary cursor 行）；记录 connector 替换后的最终 SQL。"""
    def __init__(self):
        self.calls = []; self.final_sql = []
        self.existing = {"db": [], "tables": [], "users": []}
        self.privs = {"commerce_kb514_m6ro": [], "commerce_kb514_m6rw": []}
        self.users = {}
        self.fail_on = None

    def __call__(self, sql, args):
        args = list(args or [])
        assert "?" not in sql, "placeholder mix"
        assert sql.count("%s") == len(args), f"placeholder count {sql.count('%s')} != {len(args)}"
        assert "'%s'" not in sql, "quoted placeholder would double-quote under mysql.connector"
        assert sql.count(";") == 1, "one statement per action"
        final = connector_substitute(sql, args); self.calls.append((sql, args)); self.final_sql.append(final)
        if self.fail_on and sql.startswith(self.fail_on): raise RuntimeError("admin down")
        u = sql.upper()
        if sql.startswith("SHOW DATABASES"): return [{"Database (LIKE)": r[0]} if isinstance(r, (list, tuple)) else r for r in self.existing["db"]]
        if sql.startswith("SHOW TABLES"): return [{"Tables_in_" + P.PLANNED_NEW_DB: r[0]} if isinstance(r, (list, tuple)) else r for r in self.existing["tables"]]
        if "FROM mysql.user" in sql: return [{"user": r[0] if isinstance(r, (list, tuple)) else r.get("user"), "host": "172.20.0.1"} for r in self.existing["users"]]
        if sql.startswith("CREATE DATABASE"): self.existing["db"].append((P.PLANNED_NEW_DB,)); return []
        if sql.startswith("CREATE TABLE"):
            m = re.search(r"`(\w+)` `$`?(\w+)", sql) or re.search(r"`\w+`\.`(\w+)`", sql); self.existing["tables"].append((m.group(1) if m else "?",)); return []
        if sql.startswith("CREATE USER"):
            m = re.match(r"CREATE USER '(\w+)'@'[\d.]+' IDENTIFIED BY (.+);$", final)          # parse the FINAL (connector-substituted) SQL
            user = m.group(1); secret_literal = m.group(2)
            assert secret_literal.startswith("'") and secret_literal.endswith("'") and not secret_literal.startswith("''"), "connector must quote the secret exactly once"
            self.users[user] = args[0]; self.existing["users"].append({"user": user, "host": "172.20.0.1"}); return []
        if sql.startswith("GRANT "):
            m = re.match(r"GRANT (\w+) ON `(\w+)`\.`(\w+)` TO '(\w+)'@'[\d.]+';$", sql)
            self.privs[m.group(4)].append({"UserIdent": f"'{m.group(4)}'@'172.20.0.1'", "Grantor": "'root'@'%'", "Privilege": m.group(1), "CatalogName": "internal",
                                           "DbName": m.group(2), "TableName": m.group(3), "TableNameList": "", "ColumnTableName": "", "ColumnName": "", "IsGrantable": "false"}); return []
        m = re.match(r"SHOW ALL GRANTS FOR '(\w+)'@'[\d.]+';$", sql)
        if m: return [dict(r) for r in self.privs[m.group(1)]]
        raise AssertionError("fake admin got unexpected SQL: " + sql[:60])


class RootAnchorTests(unittest.TestCase):
    """REAL protected anchor (read-only): derived repo, --repo redirection refused, registries null → refuse everything. No anchor-SHA pin in code (no hash cycle)."""

    def test_real_anchor_derives_repo_and_refuses_redirection(self):
        a = P.load_root_anchor()
        self.assertEqual(a.repo, REPO.resolve()); self.assertEqual(a.trusted_repository_root, REPO.resolve())
        self.assertIsNone(a.raw.get("execution_registry")); self.assertIsNone(a.raw.get("release_registry"))
        self.assertEqual(P.derived_repository_root(), REPO.resolve())
        self.assertEqual(P.load_root_anchor(str(REPO)).repo, REPO.resolve())                 # explicit equal repo is fine
        for bad in (str(CAND), str(REPO / "docs"), "E:/python/code/OtherRepo"):
            with self.assertRaises(P.ProvisioningRefused) as cm: P.load_root_anchor(bad)
            self.assertEqual(cm.exception.code, "repo_redirection_refused", bad)
        # documentary witness: the anchor file sha at review time is recorded but NEVER compared (root may evolve the anchor without a code change)
        self.assertEqual(a.anchor_file_sha256, _hl.sha256((REPO / P.ANCHOR_REL).read_bytes()).hexdigest()); self.assertEqual(P.ANCHOR_SHA256_AT_REVIEW, P.ANCHOR_SHA256)

    def test_nothing_is_approved_when_registries_null(self):
        a = P.load_root_anchor()
        self.assertIsNone(a.registry("execution")); self.assertIsNone(a.registry("release"))
        rec = _permit()
        for kind in ("execution", "release"):
            with self.assertRaises(P.ProvisioningRefused) as cm: a.approve_record(kind, rec, now=NOW)
            self.assertEqual(cm.exception.code, "registry_not_anchored")

    def test_registry_path_sandbox_sha_from_anchor_tuple_and_expiry(self):
        """SYNTHETIC anchor（内存对象，scratch 目录）：registry 路径必须在 runtime 目录、文件字节 SHA 来自 anchor、记录按 canonical SHA 批准、tuple/expiry 核、caller 替换拒绝；
        r4：缺 now → 真实时钟；release 记录 tuple 必须含 release_payload_sha256。"""
        with _tmp() as d:
            repo = Path(d).resolve(); rt = repo / "docs/implementation/runtime"; rt.mkdir(parents=True)
            rec = _permit(); sha = P.digest(rec)
            reg = {"record_type": "m6-execution-registry@1", "records": [{"sha256": sha, "tuple": {"corpus_version": "1" * 64, "index_version": "2" * 64}, "allowed_actions": ["initialize", "load_text"], "expires_at": EXP}]}
            rp = rt / "exec_registry.json"; rp.write_text(json.dumps(reg), encoding="utf-8")
            anchor = P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "docs/implementation/runtime/exec_registry.json", "sha256": _hl.sha256(rp.read_bytes()).hexdigest()}, "release_registry": None}, repo, rt / "anchor.json")
            loaded = anchor.registry("execution"); self.assertEqual(loaded["sha256"], _hl.sha256(rp.read_bytes()).hexdigest())
            self.assertEqual(anchor.approve_record("execution", rec, now=NOW), sha)                           # positive (SYNTHETIC registry)
            self.assertEqual(anchor.approve_record("execution", rec), sha)                                   # r4: real clock by default (EXP far in the future)
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", {**rec, "index_version": "3" * 64}, now=NOW)
            self.assertEqual(cm.exception.code, "record_not_approved")
            corrupt = P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "docs/implementation/runtime/exec_registry.json", "sha256": _hl.sha256(rp.read_bytes()).hexdigest()}, "release_registry": None}, repo, rt / "anchor.json")
            reg_bad = {"record_type": "m6-execution-registry@1", "records": [{"sha256": sha, "tuple": {"corpus_version": "1" * 64, "index_version": "9" * 64}, "allowed_actions": ["initialize"], "expires_at": EXP}]}
            rp.write_text(json.dumps(reg_bad), encoding="utf-8"); corrupt.raw["execution_registry"]["sha256"] = _hl.sha256(rp.read_bytes()).hexdigest()
            with self.assertRaises(P.ProvisioningRefused) as cm: corrupt.approve_record("execution", rec, now=NOW)
            self.assertEqual(cm.exception.code, "record_tuple_mismatch")
            with self.assertRaises(P.ProvisioningRefused) as cm: corrupt.approve_record("execution", rec, now=NOW, require_tuple_keys=("release_payload_sha256",))
            self.assertEqual(cm.exception.code, "record_tuple_unbound")                                       # release registry tuples must bind the payload digest
            rp.write_text(json.dumps(reg), encoding="utf-8")
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", {**rec, "allowed_actions": ["publish"]}, now=NOW)
            self.assertEqual(cm.exception.code, "record_not_approved")                                        # different record sha
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", rec, now=datetime(2030, 1, 1, 0, 0, 0, tzinfo=timezone(timedelta(hours=8))))
            self.assertEqual(cm.exception.code, "expired")
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", rec, now=datetime(2030, 1, 1))
            self.assertEqual(cm.exception.code, "clock_naive")                                                 # naive clock refused (no ambiguous expiry compare)
            anchor.raw["execution_registry"]["sha256"] = _hl.sha256(rp.read_bytes()).hexdigest()
            rp.write_text(json.dumps({**reg, "x": 1}), encoding="utf-8")
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.registry("execution")
            self.assertEqual(cm.exception.code, "registry_sha_mismatch")
            bad = P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "outside/registry.json", "sha256": "0" * 64}}, repo, rt / "anchor.json")
            with self.assertRaises(P.ProvisioningRefused) as cm: bad.registry("execution")
            self.assertEqual(cm.exception.code, "registry_path_invalid")


def _permit(actions=("initialize",)):
    return {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "a" * 64, "corpus_version": "1" * 64, "index_version": "2" * 64,
            "dataset_name": "kb514_reviews_m6v2", "target": {"db": P.PLANNED_NEW_DB, "tables": list(P.PLANNED_TABLES)}, "allowed_actions": list(actions), "expires_at": EXP}


def _anchor(d, permit=None, *, allowed=("initialize",), exp=EXP):
    rec = permit or _permit(); sha = P.digest(rec)
    repo = Path(d).resolve(); rt = repo / "docs/implementation/runtime"; rt.mkdir(parents=True, exist_ok=True)
    reg = {"record_type": "m6-execution-registry@1", "records": [{"sha256": sha, "tuple": {"corpus_version": "1" * 64, "index_version": "2" * 64}, "allowed_actions": list(allowed), "expires_at": exp}]}
    rp = rt / "exec_registry.json"; rp.write_text(json.dumps(reg), encoding="utf-8")
    return P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "docs/implementation/runtime/exec_registry.json", "sha256": _hl.sha256(rp.read_bytes()).hexdigest()}, "release_registry": None}, repo, rt / "anchor.json")


class _MockAcl:
    """mock ACL 限制器：零 OS 子进程；如实计数。"""
    def __init__(self): self.calls = []
    def __call__(self, p): self.calls.append(Path(p).name); return {"mode": "mock_acl"}


class ProvisioningDriverTests(unittest.TestCase):
    """SYNTHETIC: the provisioning driver runs end-to-end on a faithful fake admin + memory profile store + mock ACL; the real engine factory is NEVER called."""

    def test_positive_provisioning_chain_fake_admin_memory_profiles_metadata_factory(self):
        with _tmp() as d:
            anchor = _anchor(Path(d) / "repo"); adm = _FakeAdmin(); store = P.MemoryProfileStore(); receipts = P.MemoryReceiptStore(); clock = [NOW]
            res = P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: clock[0], receipt_store=receipts)
            self.assertEqual(res["status"], "provisioned_pending_root_adoption")
            kinds = [c[0].split()[0:2] for c in adm.calls]
            self.assertIn(["CREATE", "DATABASE"], kinds); self.assertEqual(sum(1 for c in adm.calls if c[0].startswith("CREATE TABLE")), 2)
            self.assertNotIn("IF NOT EXISTS", " ".join(c[0] for c in adm.calls))                         # no silent adoption
            self.assertEqual(sum(1 for c in adm.calls if c[0].startswith("GRANT ")), 4)                 # ONE statement per action (4 grants, not 2 multi-statements)
            self.assertTrue(all(c[0].count(";") == 1 for c in adm.calls))
            # IDENTIFIED BY %s (unquoted placeholder) → the connector quotes the secret exactly once; '%s' would have produced ''secret''
            cu = [(s, a) for s, a in adm.calls if s.startswith("CREATE USER")]
            self.assertEqual(len(cu), 2); self.assertTrue(all("IDENTIFIED BY %s;" in s for s, _ in cu))
            self.assertIn("IDENTIFIED BY '" + adm.users[P.READER_USER] + "';", adm.final_sql[adm.calls.index(cu[0])])
            with self.assertRaises(P.ProvisioningRefused) as cm: P.assert_connector_placeholders("CREATE USER 'u'@'h' IDENTIFIED BY '%s';", ["pw"])
            self.assertEqual(cm.exception.code, "placeholder_quoted"); self.assertEqual(connector_substitute("IDENTIFIED BY '%s'", ["pw"]), "IDENTIFIED BY ''pw''")
            self.assertEqual(P.verify_privileges(adm(P.EXEC_STATEMENTS["show_grants_reader"]["sql"], []), adm(P.EXEC_STATEMENTS["show_grants_writer"]["sql"], [])),
                             {"reader": [("SELECT_PRIV", "m6_review_index_map_v2"), ("SELECT_PRIV", "m6_review_text_v2")], "writer": [("LOAD_PRIV", "m6_review_index_map_v2"), ("LOAD_PRIV", "m6_review_text_v2")]})
            # exactly two NEW profiles in the store (exclusive); no OS file written; mock ACL never invoked here (memory store) — truthful accounting
            self.assertEqual(sorted(store.bodies), ["reader", "writer"]); self.assertEqual(len(store.calls), 2); self.assertEqual(res["profile_store_calls"], store.calls)
            for kind in ("reader", "writer"):
                prof = META.load_m6_profile(None, kind=kind, repo=None, expected_plan_sha256="a" * 64, parent=PARENT, store=store)   # ACTUAL metadata factory validates the PUBLIC fields
                self.assertEqual(prof["target"], {"db": P.PLANNED_NEW_DB, "tables": list(P.PLANNED_TABLES), "parent_db": PARENT["db"], "parent_data_version": PARENT["data_version"], "parent_manifest_sha256": PARENT["manifest_sha256"]})
                self.assertGreaterEqual(len(prof["password"]), 32)
            self.assertEqual(res["receipt"]["target"]["parent_manifest_sha256"], PARENT["manifest_sha256"]); self.assertEqual(res["receipt"]["target"].get("parent_db"), PARENT["db"])
            self.assertNotIn("password", json.dumps(res["receipt"])); self.assertNotIn(adm.users[P.READER_USER], json.dumps(res["receipt"]))
            self.assertIn("PENDING ROOT ADOPTION", res["receipt"]["adoption"])
            self.assertEqual(P.digest(receipts.list("owned_initialization")[0]), res["receipt_sha256"])
            # parent trio missing → parent_invalid BEFORE any statement (profile target needs it)
            with _tmp() as d2:
                adm2 = _FakeAdmin()
                with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=_anchor(Path(d2) / "repo"), admin_exec=adm2, parent={"db": "x"}, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW)
                self.assertEqual(cm.exception.code, "parent_invalid"); self.assertEqual(adm2.calls, [])
            # FileProfileStore with a MOCK ACL restrictor (no icacls / no subprocess); exclusive; existing → refused
            with _tmp() as d3:
                acl = _MockAcl(); fps = P.FileProfileStore(Path(d3) / "profiles", acl_restrict=acl)
                body = P.profile_body("reader", user=P.READER_USER, password="s" * 40, host="127.0.0.1", port=9030, account_host=P.ACCOUNT_HOST, target=P.profile_target(PARENT), plan_sha256="a" * 64)
                p = fps.write_exclusive("reader", body); self.assertTrue(Path(p).is_file()); self.assertEqual(acl.calls, [Path(p).name])
                with self.assertRaises(P.ProvisioningRefused) as cm: fps.write_exclusive("reader", body)
                self.assertEqual(cm.exception.code, "profile_exists_refused"); self.assertEqual(len(acl.calls), 1)
                self.assertTrue(os.stat(p).st_mode & 0o200)                                                   # writable by owner; the ACL itself is the restrictor's job (mocked here; real icacls only in production)
                self.assertEqual(sorted(x.name for x in (Path(d3) / "profiles").rglob("*") if x.is_file()), [P.PROFILE_FILES["reader"]])

    def test_resume_foreign_objects_privileges_expiry_and_per_action_receipts(self):
        with _tmp() as d:
            anchor = _anchor(Path(d) / "repo")
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=None, anchor=anchor, admin_exec=_FakeAdmin(), parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW)
            self.assertEqual(cm.exception.code, "permit_required")
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit={"record_type": "x"}, anchor=anchor, admin_exec=_FakeAdmin(), parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW)
            self.assertEqual(cm.exception.code, "permit_invalid")
            adm = _FakeAdmin()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit={**_permit(), "allowed_actions": ["load_text"]}, anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW)
            self.assertEqual(cm.exception.code, "record_not_approved"); self.assertEqual(adm.calls, [])
            # foreign existing object → refused after preflight reads only (no mutation)
            adm.existing = {"db": [("commerce_kb514_reviews_m6v1",)], "tables": [], "users": []}
            receipts = P.MemoryReceiptStore()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW, receipt_store=receipts)
            self.assertEqual(cm.exception.code, "foreign_existing_object"); self.assertEqual(cm.exception.context["status"], "provisioning_failed")
            self.assertTrue(all(not s.upper().startswith(("CREATE", "GRANT")) for s, _ in adm.calls))
            self.assertEqual(len(receipts.list("provisioning_attempt_failed")), 1); self.assertNotIn("password", json.dumps(receipts.list("provisioning_attempt_failed")))
            # statement failure mid-way → statement_failed with partial attempts persisted (sanitized)
            adm = _FakeAdmin(); adm.fail_on = "CREATE TABLE"; receipts = P.MemoryReceiptStore()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW, receipt_store=receipts)
            self.assertEqual(cm.exception.code, "statement_failed"); self.assertEqual(receipts.list("provisioning_attempt_failed")[-1]["attempts"][-1]["status"], "failed")
            # privilege verification: writer accidentally gets a wildcard grant → refuse; extra unknown privilege (role-like) → refuse; grant option → refuse
            for bad_rows, code in (([{"Privilege": "LOAD_PRIV", "DbName": "*", "TableName": "*"}], "privilege_wildcard_or_role"),
                                   ([{"Privilege": "commerce_admin_role", "DbName": P.PLANNED_NEW_DB, "TableName": ""}], "privilege_wildcard_or_role"),
                                   ([{"Privilege": "LOAD_PRIV", "DbName": P.PLANNED_NEW_DB, "TableName": P.PLANNED_TABLES[0], "IsGrantable": "true"}], "privilege_wildcard_or_role"),
                                   ([{"Privilege": "ADMIN_PRIV", "DbName": P.PLANNED_NEW_DB, "TableName": ""}], "privilege_wildcard_or_role"),
                                   ([{"Privilege": "SELECT_PRIV", "DbName": P.PLANNED_NEW_DB, "TableName": P.PLANNED_TABLES[0]}], "privilege_mismatch")):
                with self.assertRaises(P.ProvisioningRefused) as cm: P.verify_privileges([{"Privilege": "SELECT_PRIV", "DbName": P.PLANNED_NEW_DB, "TableName": t} for t in P.PLANNED_TABLES], bad_rows)
                self.assertEqual(cm.exception.code, code, bad_rows)
            self.assertEqual(P.parse_show_grants(["GRANT SELECT_PRIV ON x TO y"])["wildcards_or_roles"], ["row_shape:str"])   # MySQL-style statement rows are NOT the Doris shape → flagged
            # expiry rechecked with the (injected) clock before EVERY mutation: the 4th gate call crosses the expiry → stops after 3 statements
            exp = (NOW + timedelta(seconds=1)).isoformat(); permit_exp = {**_permit(), "expires_at": exp}
            anchor_exp = _anchor(Path(d) / "repo2", permit=permit_exp, exp=exp); adm = _FakeAdmin(); clock = [NOW]; n = {"t": 0}
            def tick():
                n["t"] += 1
                if n["t"] >= 4: clock[0] = NOW + timedelta(seconds=2)        # gate #1 = permit, #2.. = before each mutation
                return clock[0]
            with self.assertRaises(P.ProvisioningRefused) as cm:
                P.run_provisioning(permit=permit_exp, anchor=anchor_exp, admin_exec=adm, parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=tick)
            self.assertEqual(cm.exception.code, "expired"); self.assertEqual(sum(1 for s, _ in adm.calls if s.startswith(("CREATE", "GRANT"))), 2)
            # permit whose plan sha differs from the approved plan → refused at the operator layer (tuple mismatch); registry tuple is the lock
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", {**_permit(), "execution_plan_sha256": "f" * 64}, now=NOW)
            self.assertEqual(cm.exception.code, "record_not_approved")


class PublishVersionDirTests(unittest.TestCase):
    def test_full64_identity_prefix_collision_atomic_immutable_idempotent(self):
        with _tmp() as d:
            root = Path(d) / "release"
            v1 = "a" * 64; v2 = "a" * 8 + "b" * 56                                   # same 8-char prefix, different full version → collision
            r = P.publish_version_dir(root, kind="corpus", full_version=v1, files={"manifest.json": b"{}"})
            self.assertEqual(r["status"], "published"); self.assertTrue((root / "versions" / f"corpus__{v1}" / "manifest.json").is_file())
            with self.assertRaises(P.ProvisioningRefused) as cm: P.publish_version_dir(root, kind="corpus", full_version=v2, files={"manifest.json": b"{}"})
            self.assertEqual(cm.exception.code, "prefix_collision")
            self.assertEqual(P.publish_version_dir(root, kind="corpus", full_version=v1, files={"manifest.json": b"{}"})["status"], "idempotent_same_bytes")
            with self.assertRaises(P.ProvisioningRefused) as cm: P.publish_version_dir(root, kind="corpus", full_version=v1, files={"manifest.json": b"{\"x\":1}"})
            self.assertEqual(cm.exception.code, "version_dir_immutable")
            with self.assertRaises(P.ProvisioningRefused) as cm: P.publish_version_dir(root, kind="corpus", full_version="short", files={"m": b"1"})
            self.assertEqual(cm.exception.code, "version_invalid")
            v3 = "c" * 64
            with self.assertRaises(TypeError): P.publish_version_dir(root, kind="corpus", full_version=v3, files={"m.json": b"1", "bad": None})   # atomic failure inside staging
            self.assertFalse((root / "versions" / f"corpus__{v3}").exists())
            self.assertEqual([p.name for p in (root / "versions").iterdir() if p.name.startswith(".staging")], [])
            self.assertTrue((root / "versions" / f"corpus__{v1}" / "manifest.json").is_file())


class CombinedImportOrderTests(unittest.TestCase):
    """IC8/NB-R2-2：候选任何模块导入都**不**向 sys.path 插入路径；任意导入顺序都能通过；legacy bridge 显式（r4 新增 operator 模块亦然）。"""

    def test_no_candidate_module_inserts_sys_path_in_any_order(self):
        before = list(sys.path)
        order_a = ["m6_authority_v2.py", "m6_review_metadata_v2.py", "m4_release.py", "review_evidence_514.py", "knowledge_bundle_selector.py", "commerce_knowledge_v2.py",
                   "m6_review_execution_v2.py", "m6_review_provisioning_v2.py", "m6_review_operator_v2.py"]
        order_b = list(reversed(order_a))
        for order in (order_a, order_b, order_a[3:] + order_a[:3]):
            for f in order:
                _load(f"m6_order_{abs(hash((f, tuple(order))))}_{f}", CAND / "services" / f)
            self.assertEqual(sys.path, before)                                          # nothing inserted, any order
            self.assertNotIn(str(CAND), sys.path)
        ev = _load("m6_ev_order", CAND / "services/review_evidence_514.py")
        self.assertTrue(callable(ev.load_corpus_v2_pinned)); self.assertTrue(hasattr(ev, "load_verified_corpus_514"))
        rel = _load("m6_rel_order", CAND / "services/m4_release.py")
        with self.assertRaises(rel.ReleaseRefused) as cm: rel.assert_corpus_readable(_tmp_release_dir(), d6_snapshot=None)
        self.assertIn(cm.exception.code, ("ARCHIVE_MANIFEST_MISSING", "D6_SNAPSHOT_REQUIRED"))
        self.assertNotIn(str(CAND), sys.path); self.assertNotIn(str(REPO / "services"), sys.path)
        op = _load("m6_op_order", CAND / "services/m6_review_operator_v2.py")
        self.assertEqual(op.CANONICAL["actions"], op.AUTH.CANONICAL["actions"]); self.assertEqual(op.META.GRANT_RECORD_TYPE, op.CANONICAL["permit_record_type"])
        self.assertEqual(op.PROV.PERMIT_RECORD_TYPE, op.CANONICAL["permit_record_type"]); self.assertEqual(op.PROV.ANCHOR_SCHEMA, op.CANONICAL["anchor_schema"])
        self.assertEqual(op.PROV.REGISTRY_RECORD_TYPE_EXEC, op.CANONICAL["execution_registry_type"]); self.assertEqual(op.PROV.REGISTRY_RECORD_TYPE_REL, op.CANONICAL["release_registry_type"])
        self.assertEqual(op.PROV.AUTHORITY_RECORD_TYPE, op.CANONICAL["authority_record_type"]); self.assertEqual(op.AUTH.AUTHORITY_RECORD_TYPE, op.CANONICAL["authority_record_type"])
        for t in ("test_m6_authority_v2.py", "test_m6_review_metadata_v2.py", "test_m4_multi_version_release.py", "test_m6_review_execution_v2.py", "test_m6_review_provisioning_v2.py", "test_m6_review_operator_v2.py"):
            self.assertTrue((CAND / "tests" / t).is_file(), t)


def _tmp_release_dir():
    """minimal legacy-shaped fixture (explicit release_dir; no archives) — the legacy reader stops at the archive check before the D6 bridge. scratch-only; auto-cleaned."""
    d = tempfile.mkdtemp(dir=SCRATCH); atexit_register(lambda: _rmtree(Path(d)))
    (Path(d) / "corpus_gate.json").write_text('{"gate_state":"open","bound_release_seq":1,"bound_manifest_sha256":"' + "a" * 64 + '","d6_data_version":"x"}', encoding="utf-8")
    (Path(d) / "corpus_journal.json").write_text('{"state":"released","release_seq":1}', encoding="utf-8")
    (Path(d) / "corpus_pointer.json").write_text(json.dumps({"pointer_version": "m4-corpus-pointer-v1", "release_seq": 1, "kind": "corpus", "state": "released", "corpus_version": "a" * 64,
                                                             "d6_data_version": "x", "d6_physical_db": "y", "manifest_sha256": "a" * 64, "expected_counts": {"n": 1}, "released_at": "t"}), encoding="utf-8")
    return Path(d)


def atexit_register(fn):
    import atexit; atexit.register(fn)


def _rmtree(p: Path):
    import shutil
    shutil.rmtree(p, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
