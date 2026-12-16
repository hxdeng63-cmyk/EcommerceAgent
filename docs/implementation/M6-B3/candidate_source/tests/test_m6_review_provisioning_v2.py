# -*- coding: utf-8 -*-
"""M6-B3 candidate tests (revision3): services/m6_review_provisioning_v2.py — root anchor, provisioning driver (fake stores), atomic/immutable publication.

标注：SYNTHETIC fake admin/reader/writer + 临时目录 profile 存储；**绝不**调用 engine.default_connection_factory 或任何真实连接；
真实 root anchor 只做拒绝断言（registries=null → 一切拒绝）；不创建真实 registry/authority/owned receipt。
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


P = _load("m6_prov_t2", CAND / "services/m6_review_provisioning_v2.py")
E = _load("m6_exec_t2", CAND / "services/m6_review_execution_v2.py")
NOW = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
EXP = "2030-01-01T00:00:00+08:00"


class RootAnchorTests(unittest.TestCase):
    """REAL protected anchor (read-only): derived repo, --repo redirection refused, registries null → refuse everything."""

    def test_real_anchor_derives_repo_and_refuses_redirection(self):
        a = P.load_root_anchor()
        self.assertEqual(a.repo, REPO.resolve()); self.assertEqual(a.trusted_repository_root, REPO.resolve())
        self.assertIsNone(a.raw.get("execution_registry")); self.assertIsNone(a.raw.get("release_registry"))
        self.assertEqual(P.derived_repository_root(), REPO.resolve())
        self.assertEqual(P.load_root_anchor(str(REPO)).repo, REPO.resolve())                 # explicit equal repo is fine
        for bad in (str(CAND), str(REPO / "docs"), "E:/python/code/OtherRepo"):
            with self.assertRaises(P.ProvisioningRefused) as cm: P.load_root_anchor(bad)
            self.assertEqual(cm.exception.code, "repo_redirection_refused", bad)

    def test_nothing_is_approved_when_registries_null(self):
        a = P.load_root_anchor()
        self.assertIsNone(a.registry("execution")); self.assertIsNone(a.registry("release"))
        rec = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "a" * 64, "corpus_version": "1" * 64, "index_version": "2" * 64,
               "dataset_name": "kb514_reviews_m6v2", "target": {"db": P.PLANNED_NEW_DB, "tables": list(P.PLANNED_TABLES)}, "allowed_actions": ["initialize", "load_text"], "expires_at": EXP}
        for kind in ("execution", "release"):
            with self.assertRaises(P.ProvisioningRefused) as cm: a.approve_record(kind, rec, now=NOW)
            self.assertEqual(cm.exception.code, "registry_not_anchored")

    def test_registry_path_sandbox_and_sha_from_anchor(self):
        """SYNTHETIC anchor（内存对象，临时目录）：registry 路径必须在 runtime 目录、文件字节 SHA 来自 anchor、记录按 canonical SHA 批准、tuple/expiry 核、caller 替换拒绝。"""
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d).resolve(); rt = repo / "docs/implementation/runtime"; rt.mkdir(parents=True)
            rec = {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "a" * 64, "corpus_version": "1" * 64, "index_version": "2" * 64,
                   "dataset_name": "kb514_reviews_m6v2", "target": {"db": P.PLANNED_NEW_DB, "tables": list(P.PLANNED_TABLES)}, "allowed_actions": ["initialize", "load_text"], "expires_at": EXP}
            sha = P.digest(rec)
            reg = {"record_type": "m6-execution-registry@1", "records": [{"sha256": sha, "tuple": {"corpus_version": "1" * 64, "index_version": "2" * 64}, "allowed_actions": ["initialize", "load_text"], "expires_at": EXP}]}
            rp = rt / "exec_registry.json"; rp.write_text(json.dumps(reg), encoding="utf-8")
            anchor = P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "docs/implementation/runtime/exec_registry.json", "sha256": __import__("hashlib").sha256(rp.read_bytes()).hexdigest()}, "release_registry": None}, repo, rt / "anchor.json")
            loaded = anchor.registry("execution"); self.assertEqual(loaded["sha256"], __import__("hashlib").sha256(rp.read_bytes()).hexdigest())
            self.assertEqual(anchor.approve_record("execution", rec, now=NOW), sha)                           # positive (SYNTHETIC registry)
            # a record with a different index_version is a DIFFERENT record (different sha) → not approved; tuple mismatch is only reachable
            # for an anchored record whose registry tuple disagrees with the record itself (corrupt registry) — construct that explicitly:
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", {**rec, "index_version": "3" * 64}, now=NOW)
            self.assertEqual(cm.exception.code, "record_not_approved")
            corrupt = P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "docs/implementation/runtime/exec_registry.json", "sha256": __import__("hashlib").sha256(rp.read_bytes()).hexdigest()}, "release_registry": None}, repo, rt / "anchor.json")
            import hashlib as _h
            reg_bad = {"record_type": "m6-execution-registry@1", "records": [{"sha256": sha, "tuple": {"corpus_version": "1" * 64, "index_version": "9" * 64}, "allowed_actions": ["initialize"], "expires_at": EXP}]}
            rp.write_text(json.dumps(reg_bad), encoding="utf-8")
            corrupt.raw["execution_registry"]["sha256"] = _h.sha256(rp.read_bytes()).hexdigest()
            with self.assertRaises(P.ProvisioningRefused) as cm: corrupt.approve_record("execution", rec, now=NOW)
            self.assertEqual(cm.exception.code, "record_tuple_mismatch")
            rp.write_text(json.dumps(reg), encoding="utf-8")                           # restore
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", {**rec, "allowed_actions": ["publish"]}, now=NOW)
            self.assertEqual(cm.exception.code, "record_not_approved")                                           # different record sha
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.approve_record("execution", rec, now=datetime(2030, 1, 1, 0, 0, 0, tzinfo=timezone(__import__("datetime").timedelta(hours=8))))
            self.assertEqual(cm.exception.code, "expired")
            # registry file drift (byte change) → sha mismatch
            anchor.raw["execution_registry"]["sha256"] = __import__("hashlib").sha256(rp.read_bytes()).hexdigest()
            rp.write_text(json.dumps({**reg, "x": 1}), encoding="utf-8")
            with self.assertRaises(P.ProvisioningRefused) as cm: anchor.registry("execution")
            self.assertEqual(cm.exception.code, "registry_sha_mismatch")
            # path escape outside runtime → refuse
            bad = P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "outside/registry.json", "sha256": "0" * 64}}, repo, rt / "anchor.json")
            with self.assertRaises(P.ProvisioningRefused) as cm: bad.registry("execution")
            self.assertEqual(cm.exception.code, "registry_path_invalid")
            # the production loader never accepts a caller-supplied anchor body/sha: anchored constant is the only accepted file sha
            self.assertEqual(P.ANCHOR_SHA256, "d857252eef3b2140f70718e50c3fae96556c79da5872b0ab4d76f58cb6a45dfb")


class _FakeAdmin:
    def __init__(self): self.calls = []; self.existing = {"db": [], "tables": [], "users": []}; self.grants = {"reader": [], "writer": []}
    def __call__(self, sql, args):
        self.calls.append((sql[:60], args))
        if sql.startswith("GRANT SELECT_PRIV"): self.grants["reader"].append(sql.split(";")[0].strip()); self.grants["reader"].append(sql.split(";")[1].strip()); return []
        if sql.startswith("GRANT LOAD_PRIV"): self.grants["writer"].append(sql.split(";")[0].strip()); self.grants["writer"].append(sql.split(";")[1].strip()); return []
        if sql.startswith("SHOW DATABASES"): return list(self.existing["db"])
        if sql.startswith("SHOW TABLES"): return list(self.existing["tables"])
        if "FROM mysql.user" in sql: return list(self.existing["users"])
        if sql.startswith("SHOW ALL GRANTS FOR 'commerce_kb514_m6ro'"): return list(self.grants["reader"])
        if sql.startswith("SHOW ALL GRANTS FOR 'commerce_kb514_m6rw'"): return list(self.grants["writer"])
        return []


class ProvisioningDriverTests(unittest.TestCase):
    """SYNTHETIC: the provisioning driver runs end-to-end on a fake admin; the real engine factory is NEVER called."""

    def _permit(self):
        return {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": "a" * 64, "corpus_version": "1" * 64, "index_version": "2" * 64,
                "dataset_name": "kb514_reviews_m6v2", "target": {"db": P.PLANNED_NEW_DB, "tables": list(P.PLANNED_TABLES)}, "allowed_actions": ["initialize"], "expires_at": EXP}

    def _anchor(self, d):
        rec = self._permit(); sha = P.digest(rec)
        repo = Path(d).resolve(); rt = repo / "docs/implementation/runtime"; rt.mkdir(parents=True, exist_ok=True)
        reg = {"record_type": "m6-execution-registry@1", "records": [{"sha256": sha, "tuple": {"corpus_version": "1" * 64, "index_version": "2" * 64}, "allowed_actions": ["initialize"], "expires_at": EXP}]}
        rp = rt / "exec_registry.json"; rp.write_text(json.dumps(reg), encoding="utf-8")
        import hashlib
        return P.RootAnchor({"trusted_repository_root": str(repo), "execution_registry": {"path": "docs/implementation/runtime/exec_registry.json", "sha256": hashlib.sha256(rp.read_bytes()).hexdigest()}, "release_registry": None}, repo, rt / "anchor.json")

    def test_positive_provisioning_chain_on_fake_admin(self):
        with tempfile.TemporaryDirectory() as d:
            anchor = self._anchor(Path(d) / "repo"); adm = _FakeAdmin(); log = []
            res = P.run_provisioning(permit=self._permit(), anchor=anchor, admin_exec=adm, reader_exec=None, writer_exec=None, profile_base=Path(d) / "profiles", now=NOW, log=log)
            self.assertEqual(res["status"], "provisioned_pending_root_adoption")
            names = [tuple(c[0].split()[0:2]) for c in adm.calls]
            self.assertIn(("CREATE", "DATABASE"), names); self.assertEqual(sum(1 for c in adm.calls if c[0].startswith("CREATE TABLE")), 2)
            self.assertNotIn("IF NOT EXISTS", " ".join(c[0] for c in adm.calls))                         # no silent adoption
            self.assertIn(("GRANT", "SELECT_PRIV"), names); self.assertIn(("GRANT", "LOAD_PRIV"), names)
            # profiles written exclusively with restricted perms (0600), two files, no secret in receipts
            for f in res["profiles"]:
                self.assertTrue(Path(f).is_file())
                if os.name == "nt":
                    import subprocess, getpass
                    acl = subprocess.run(["icacls", f], capture_output=True, text=True, timeout=20, check=False).stdout
                    self.assertIn(getpass.getuser(), acl); self.assertNotIn("BUILTIN\\Users", acl); self.assertNotIn("Everyone", acl)   # inheritance removed; current user only
                else:
                    self.assertEqual(oct(os.stat(f).st_mode & 0o777), "0o600")
                body = json.loads(Path(f).read_text(encoding="utf-8")); self.assertGreaterEqual(len(body["password"]), 32); self.assertEqual(body["schema"], P.PROFILE_SCHEMA["reader"] if "readonly" in f else P.PROFILE_SCHEMA["writer"])
            self.assertNotIn("password", json.dumps(res["receipt"]))
            self.assertIn("PENDING ROOT ADOPTION", res["receipt"]["adoption"])                           # never self-claimed ownership
            # idempotent re-run on now-existing objects → foreign_existing_object (no owned receipt adopted)
            adm.existing = {"db": [("commerce_kb514_reviews_m6v1",)], "tables": [], "users": []}
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=self._permit(), anchor=anchor, admin_exec=adm, reader_exec=None, writer_exec=None, profile_base=Path(d) / "profiles2", now=NOW)
            self.assertEqual(cm.exception.code, "foreign_existing_object")
            # profiles already exist → exclusive creation refuses (never overwrite)
            adm.existing = {"db": [], "tables": [], "users": []}
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=self._permit(), anchor=anchor, admin_exec=adm, reader_exec=None, writer_exec=None, profile_base=Path(d) / "profiles", now=NOW)
            self.assertEqual(cm.exception.code, "profile_exists_refused")

    def test_foreign_object_wrong_privileges_permit_missing(self):
        with tempfile.TemporaryDirectory() as d:
            anchor = self._anchor(Path(d) / "repo"); adm = _FakeAdmin()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=None, anchor=anchor, admin_exec=adm, reader_exec=None, writer_exec=None, profile_base=Path(d) / "p", now=NOW)
            self.assertEqual(cm.exception.code, "permit_required")
            permit_no_init = {**self._permit(), "allowed_actions": ["load_text"]}
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=permit_no_init, anchor=anchor, admin_exec=adm, reader_exec=None, writer_exec=None, profile_base=Path(d) / "p", now=NOW)
            self.assertEqual(cm.exception.code, "record_not_approved")                                 # the registry lists only the 'initialize' record
            # privilege verification: writer accidentally gets SELECT_PRIV + wildcard → refuse
            adm.grants = {"reader": [f"GRANT SELECT_PRIV ON '{P.PLANNED_NEW_DB}'.'{P.PLANNED_TABLES[0]}' TO 'commerce_kb514_m6ro'@'172.20.0.1'", f"GRANT SELECT_PRIV ON '{P.PLANNED_NEW_DB}'.'{P.PLANNED_TABLES[1]}' TO 'commerce_kb514_m6ro'@'172.20.0.1'"],
                          "writer": [f"GRANT LOAD_PRIV ON *.* TO 'commerce_kb514_m6rw'@'172.20.0.1'"]}
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=self._permit(), anchor=anchor, admin_exec=adm, reader_exec=None, writer_exec=None, profile_base=Path(d) / "p", now=NOW)
            self.assertEqual(cm.exception.code, "privilege_wildcard_or_role")
            self.assertEqual(P.verify_privileges([f"GRANT SELECT_PRIV ON '{P.PLANNED_NEW_DB}'.'{t}' TO 'commerce_kb514_m6ro'@'172.20.0.1'" for t in P.PLANNED_TABLES],
                                                 [f"GRANT LOAD_PRIV ON '{P.PLANNED_NEW_DB}'.'{t}' TO 'commerce_kb514_m6rw'@'172.20.0.1'" for t in P.PLANNED_TABLES]),
                             {"reader": [("SELECT_PRIV", "m6_review_index_map_v2"), ("SELECT_PRIV", "m6_review_text_v2")],
                              "writer": [("LOAD_PRIV", "m6_review_index_map_v2"), ("LOAD_PRIV", "m6_review_text_v2")]})


class PublishVersionDirTests(unittest.TestCase):
    def test_full64_identity_prefix_collision_atomic_immutable_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "release"
            v1 = "a" * 64; v2 = "a" * 8 + "b" * 56                                   # same 8-char prefix, different full version → collision
            r = P.publish_version_dir(root, kind="corpus", full_version=v1, files={"manifest.json": b"{}"})
            self.assertEqual(r["status"], "published"); self.assertTrue((root / "versions" / f"corpus__{v1}" / "manifest.json").is_file())
            with self.assertRaises(P.ProvisioningRefused) as cm: P.publish_version_dir(root, kind="corpus", full_version=v2, files={"manifest.json": b"{}"})
            self.assertEqual(cm.exception.code, "prefix_collision")
            # same version + same bytes → idempotent; different bytes → immutable refusal (never overwrite)
            self.assertEqual(P.publish_version_dir(root, kind="corpus", full_version=v1, files={"manifest.json": b"{}"})["status"], "idempotent_same_bytes")
            with self.assertRaises(P.ProvisioningRefused) as cm: P.publish_version_dir(root, kind="corpus", full_version=v1, files={"manifest.json": b"{\"x\":1}"})
            self.assertEqual(cm.exception.code, "version_dir_immutable")
            with self.assertRaises(P.ProvisioningRefused) as cm: P.publish_version_dir(root, kind="corpus", full_version="short", files={"m": b"1"})
            self.assertEqual(cm.exception.code, "version_invalid")
            # atomic failure: a write error inside staging leaves no staging dir and no partial target; old version intact
            v3 = "c" * 64
            try:
                P.publish_version_dir(root, kind="corpus", full_version=v3, files={"m.json": b"1", "bad": None})   # None → TypeError during write
            except TypeError:
                pass
            self.assertFalse((root / "versions" / f"corpus__{v3}").exists())
            self.assertEqual([p.name for p in (root / "versions").iterdir() if p.name.startswith(".staging")], [])
            self.assertTrue((root / "versions" / f"corpus__{v1}" / "manifest.json").is_file())


class CombinedImportOrderTests(unittest.TestCase):
    """IC8/NB-R2-2：候选任何模块导入都**不**向 sys.path 插入路径；任意导入顺序都能通过；legacy bridge 显式。"""

    def test_no_candidate_module_inserts_sys_path_in_any_order(self):
        before = list(sys.path)
        order_a = ["m6_authority_v2.py", "m6_review_metadata_v2.py", "m4_release.py", "review_evidence_514.py", "knowledge_bundle_selector.py", "commerce_knowledge_v2.py", "m6_review_execution_v2.py", "m6_review_provisioning_v2.py"]
        order_b = list(reversed(order_a))
        for order in (order_a, order_b, order_a[3:] + order_a[:3]):
            for f in order:
                _load(f"m6_order_{abs(hash((f, tuple(order))))}_{f}", CAND / "services" / f)
            self.assertEqual(sys.path, before)                                          # nothing inserted, any order
            self.assertNotIn(str(CAND), sys.path)
        ev = _load("m6_ev_order", CAND / "services/review_evidence_514.py")
        self.assertTrue(callable(ev.load_corpus_v2_pinned)); self.assertTrue(hasattr(ev, "load_verified_corpus_514"))
        rel = _load("m6_rel_order", CAND / "services/m4_release.py")
        # legacy path without any sys.path insertion: stops at a controlled refusal (archive check, or D6 bridge if archives exist) — never imports live modules implicitly
        with self.assertRaises(rel.ReleaseRefused) as cm: rel.assert_corpus_readable(_tmp_release_dir(), d6_snapshot=None)
        self.assertIn(cm.exception.code, ("ARCHIVE_MANIFEST_MISSING", "D6_SNAPSHOT_REQUIRED"))
        self.assertNotIn(str(CAND), sys.path); self.assertNotIn(str(REPO / "services"), sys.path)
        # the three suites in one combined in-process run (the runner executes them; here just assert they are importable together)
        for t in ("test_m6_authority_v2.py", "test_m6_review_metadata_v2.py", "test_m4_multi_version_release.py", "test_m6_review_execution_v2.py", "test_m6_review_provisioning_v2.py"):
            self.assertTrue((CAND / "tests" / t).is_file(), t)


def _tmp_release_dir():
    """minimal legacy-shaped fixture (explicit release_dir; no archives) — the legacy reader stops at the archive check before the D6 bridge."""
    d = tempfile.mkdtemp(); (Path(d) / "corpus_gate.json").write_text('{"gate_state":"open","bound_release_seq":1,"bound_manifest_sha256":"' + "a" * 64 + '","d6_data_version":"x"}', encoding="utf-8")
    (Path(d) / "corpus_journal.json").write_text('{"state":"released","release_seq":1}', encoding="utf-8")
    (Path(d) / "corpus_pointer.json").write_text(json.dumps({"pointer_version": "m4-corpus-pointer-v1", "release_seq": 1, "kind": "corpus", "state": "released", "corpus_version": "a" * 64,
                                                             "d6_data_version": "x", "d6_physical_db": "y", "manifest_sha256": "a" * 64, "expected_counts": {"n": 1}, "released_at": "t"}), encoding="utf-8")
    return Path(d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
