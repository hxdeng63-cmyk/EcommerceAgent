# -*- coding: utf-8 -*-
"""M6-B3 candidate r4 tests (revision7 targeted repair): services/m6_review_provisioning_v2.py — root anchor, provisioning driver (faithful fake admin + connector quoting), atomic/immutable publication.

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
SCRATCH = REPO / "Temp/kb514_author/M6-B3/execution_implementation_r8/scratch"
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


DB = P.PLANNED_NEW_DB
PRIV_DISPLAY = {"SELECT_PRIV": "Select_priv", "LOAD_PRIV": "Load_priv"}


class UnknownDatabase(Exception):
    """忠实 adapter 语义：对不存在的库 SHOW TABLES 时服务端报错（ROOT-R6-P2）。"""


def official_grants_row(user, host, table_privs, *, db_privs="internal.information_schema: Select_priv\ninternal.mysql: Select_priv", global_privs=None, catalog_privs=None,
                        roles="", col_privs=None, resource_privs=None, wg="normal: Usage_priv", password="Yes", comment="", identity=None):
    """Doris **官方** SHOW GRANTS 聚合列 dict 行（3.x 文档形状；独立于实现常量手写）。table_privs = [(catalog, db, table, 'Select_priv'|...)]."""
    return {"UserIdentity": identity if identity is not None else f"'{user}'@'{host}'", "Comment": comment, "Password": password, "Roles": roles, "GlobalPrivs": global_privs,
            "CatalogPrivs": catalog_privs, "DatabasePrivs": db_privs, "TablePrivs": "\n".join(f"{c}.{d}.{t}: {pr}" for c, d, t, pr in table_privs),
            "ColPrivs": col_privs, "ResourcePrivs": resource_privs, "WorkloadGroupPrivs": wg}


def official_tuple_row(**kw):
    """同一官方行的 tuple 形式（按文档列序位置映射）。"""
    r = official_grants_row(**kw)
    return tuple(r[c] for c in ("UserIdentity", "Comment", "Password", "Roles", "GlobalPrivs", "CatalogPrivs", "DatabasePrivs", "TablePrivs", "ColPrivs", "ResourcePrivs", "WorkloadGroupPrivs"))


class _FakeAdmin:
    """内存 Doris 管理面（忠实 adapter 语义）：SHOW DATABASES LIKE 仅在库已建时返回；对不存在的库 SHOW TABLES 抛 UnknownDatabase；
    GRANT 以 (priv, table) 记录；SHOW GRANTS FOR 返回**官方聚合 dict 行**（`SHOW ALL GRANTS FOR` 被真实服务器拒绝 → fake 也拒绝）（含文档记载的隐式默认 information_schema/mysql SELECT + normal USAGE）；
    记录 connector 替换后的最终 SQL；query_fail_on 模拟预检查询被拒/失败（≠ 不存在）；grants_override 注入反例官方行。"""
    def __init__(self):
        self.calls = []; self.final_sql = []; self.db_created = False; self.tables = []; self.users = {}
        self.grants = {P.READER_USER: [], P.WRITER_USER: []}
        self.existing = {"db": False, "tables": [], "users": []}
        self.fail_on = None; self.query_fail_on = None; self.grants_override = None

    def __call__(self, sql, args):
        args = list(args or [])
        assert "?" not in sql, "placeholder mix"
        assert sql.count("%s") == len(args), f"placeholder count {sql.count('%s')} != {len(args)}"
        assert "'%s'" not in sql, "quoted placeholder would double-quote under mysql.connector"
        assert sql.count(";") == 1, "one statement per action"
        final = connector_substitute(sql, args); self.calls.append((sql, args)); self.final_sql.append(final)
        if self.fail_on and sql.startswith(self.fail_on): raise RuntimeError("admin down")
        if sql.startswith("SHOW DATABASES"):
            if self.query_fail_on == "db_exists": raise PermissionError("SHOW DATABASES denied")
            return [{"Database (LIKE)": DB}] if (self.db_created or self.existing["db"]) else []
        if sql.startswith("SHOW TABLES"):
            if self.query_fail_on == "tables_exist": raise PermissionError("SHOW TABLES denied")
            if not (self.db_created or self.existing["db"]): raise UnknownDatabase(DB)             # faithful: absent db → server error
            return [{"Tables_in_" + DB: t} for t in (self.tables + self.existing["tables"])]
        if "FROM mysql.user" in sql:
            if self.query_fail_on == "users_exist": raise PermissionError("mysql.user denied")
            return [{"user": u, "host": P.ACCOUNT_HOST} for u in list(self.users) + self.existing["users"]]
        if sql.startswith("CREATE DATABASE"): self.db_created = True; return []
        if sql.startswith("CREATE TABLE"):
            m = re.search(r"`\w+`\.`(\w+)`", sql); self.tables.append(m.group(1)); return []
        if sql.startswith("CREATE USER"):
            m = re.match(r"CREATE USER '(\w+)'@'[\d.]+' IDENTIFIED BY (.+);$", final)
            user = m.group(1); secret_literal = m.group(2)
            assert secret_literal.startswith("'") and secret_literal.endswith("'") and not secret_literal.startswith("''"), "connector must quote the secret exactly once"
            self.users[user] = args[0]; return []
        if sql.startswith("GRANT "):
            m = re.match(r"GRANT (\w+) ON `(\w+)`\.`(\w+)` TO '(\w+)'@'[\d.]+';$", sql)
            self.grants[m.group(4)].append((m.group(1), m.group(3))); return []
        if sql.startswith("SHOW ALL GRANTS"):
            raise RuntimeError("DatabaseError 1105 HY000")                 # faithful: the real server rejects `SHOW ALL GRANTS FOR` (V21) — the fake must NOT accept invalid syntax
        m = re.match(r"SHOW GRANTS FOR '(\w+)'@'[\d.]+';$", sql)
        if m:
            if self.grants_override: return self.grants_override(m.group(1))
            return [official_grants_row(m.group(1), P.ACCOUNT_HOST, [("internal", DB, t, PRIV_DISPLAY[pr]) for pr, t in self.grants[m.group(1)]])]
        raise AssertionError("fake admin got unexpected SQL: " + sql[:60])

    def sqls(self):
        return [sql for sql, _ in self.calls]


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
    """SYNTHETIC: provisioning driver on a faithful fake admin (official SHOW GRANTS shape, UnknownDatabase on absent db) + memory profiles + mock ACL;
    the real engine factory is NEVER called. revision7: ROOT-R6-P1 (official grants shape), P2 (conditional preflight), P3 (per-profile expiry gate)."""

    def test_p1_official_show_grants_dict_and_tuple_exact_with_implicit_defaults(self):
        reader = [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [("internal", DB, t, "Select_priv") for t in P.PLANNED_TABLES])]
        writer = [official_tuple_row(user=P.WRITER_USER, host=P.ACCOUNT_HOST, table_privs=[("internal", DB, t, "Load_priv") for t in P.PLANNED_TABLES])]
        exp = {"reader": [("SELECT_PRIV", "m6_review_index_map_v2"), ("SELECT_PRIV", "m6_review_text_v2")], "writer": [("LOAD_PRIV", "m6_review_index_map_v2"), ("LOAD_PRIV", "m6_review_text_v2")]}
        self.assertEqual(P.verify_privileges(reader, writer), exp)
        parsed = P.parse_show_grants(reader, user=P.READER_USER, allowed_priv="SELECT_PRIV")
        self.assertEqual(parsed["shape"], "doris_show_grants_official@3.x"); self.assertEqual(parsed["implicit_defaults"], ["internal.information_schema:SELECT_PRIV", "internal.mysql:SELECT_PRIV", "normal:USAGE_PRIV"])
        self.assertEqual(parsed["user_identities"], [f"'{P.READER_USER}'@'{P.ACCOUNT_HOST}'"])
        # documented case/NULL/empty normalization: UPPER privs, '; ' separators, no implicit defaults at all (absence is fine), Password/Comment varied
        row = official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [("internal", DB, t, "SELECT_PRIV") for t in P.PLANNED_TABLES], db_privs=None, wg="", password="No", comment="ops")
        row["TablePrivs"] = "; ".join(f"internal.{DB}.{t}: select_priv" for t in P.PLANNED_TABLES); row["Roles"] = None; row["GlobalPrivs"] = ""; row["CatalogPrivs"] = "NULL"
        self.assertEqual(P.verify_privileges([row], writer)["reader"], exp["reader"])
        self.assertEqual(P.parse_show_grants([row], user=P.READER_USER)["implicit_defaults"], [])
        self.assertEqual(P.SHOW_GRANTS_COLUMNS, ("UserIdentity", "Comment", "Password", "Roles", "GlobalPrivs", "CatalogPrivs", "DatabasePrivs", "TablePrivs", "ColPrivs", "ResourcePrivs", "WorkloadGroupPrivs"))
        # only SELECT on information_schema/mysql (not LOAD/other privs there) and only normal USAGE are implicit-allowed
        for bad_row, code in ((official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [], db_privs="internal.mysql: Load_priv"), "database_privilege"),
                              (official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [], db_privs="internal.other_schema: Select_priv"), "database_privilege"),
                              (official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [], wg="normal: Load_priv"), "workload_group_privilege"),
                              (official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [], wg="g1: Usage_priv"), "workload_group_privilege")):
            with self.assertRaises(P.ProvisioningRefused) as cm: P.verify_privileges([bad_row], writer)
            self.assertEqual(cm.exception.code, "privilege_wildcard_or_role"); self.assertTrue(any(x.startswith(code) for x in P.parse_show_grants([bad_row], user=P.READER_USER)["wildcards_or_roles"]), code)

    def test_p1_refuses_invented_shape_wildcard_other_db_table_suffix_roles_global_catalog_col_resource_unknown(self):
        good = [("internal", DB, t, "Select_priv") for t in P.PLANNED_TABLES]
        w = [official_tuple_row(user=P.WRITER_USER, host=P.ACCOUNT_HOST, table_privs=[("internal", DB, t, "Load_priv") for t in P.PLANNED_TABLES])]
        cases = [
            ("invented_shape_dict", [{"UserIdent": f"'{P.READER_USER}'@'{P.ACCOUNT_HOST}'", "Grantor": "'root'@'%'", "Privilege": "SELECT_PRIV", "CatalogName": "internal", "DbName": DB, "TableName": P.PLANNED_TABLES[0], "IsGrantable": "false"}], "row_shape:dict"),
            ("invented_shape_string", ["GRANT SELECT_PRIV ON x TO y"], "row_shape:str"),
            ("wildcard", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [("*", "*", "*", "Select_priv")])], "table_other_catalog"),
            ("other_db", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [("internal", DB + "_evil", P.PLANNED_TABLES[0], "Select_priv")])], "table_other_db"),
            ("suffix_collision", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good + [("internal", DB, P.PLANNED_TABLES[0] + "_v2", "Select_priv")])], "table_other"),
            ("extra_business_table", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good + [("internal", DB, "commerce_orders", "Select_priv")])], "table_other"),
            ("db_level_grant_on_planned_db", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good, db_privs=f"internal.{DB}: Select_priv")], "database_privilege"),
            ("global_priv", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good, global_privs="Node_priv")], "global_privilege"),
            ("grant_option_as_grant_priv", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good, global_privs="Grant_priv")], "global_privilege"),
            ("catalog_priv", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good, catalog_privs="internal: Select_priv")], "catalog_privilege"),
            ("column_priv", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good, col_privs=f"internal.{DB}.{P.PLANNED_TABLES[0]}.review_key: Select_priv")], "column_privilege"),
            ("resource_priv", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good, resource_privs="spark_resource: Usage_priv")], "resource_privilege"),
            ("explicit_role", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good, roles="commerce_admin_role")], "explicit_role"),
            ("unknown_priv", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [("internal", DB, t, "Super_priv") for t in P.PLANNED_TABLES])], "unknown_privilege"),
            ("wrong_table_priv", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [("internal", DB, t, "Load_priv") for t in P.PLANNED_TABLES])], "table_priv_forbidden"),
            ("catalog_missing", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, [("", "", t, "Select_priv") for t in []], identity=None) | {"TablePrivs": "\n".join(f"{DB}.{t}: Select_priv" for t in P.PLANNED_TABLES)}], "catalog_missing"),
            ("principal_other_host", [official_grants_row(P.READER_USER, "%", good)], "principal_mismatch"),
            ("principal_other_user", [official_grants_row(P.WRITER_USER, P.ACCOUNT_HOST, good)], "principal_mismatch"),
            ("two_part_scope_is_catalog_missing", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good) | {"TablePrivs": "internal." + DB + ": Select_priv"}], "catalog_missing"),
            ("malformed_no_scope", [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good) | {"TablePrivs": "Select_priv"}], "malformed_table_entry"),
            ("no_rows", [], "no_rows"),
        ]
        for name, rows, code in cases:
            with self.assertRaises(P.ProvisioningRefused) as cm: P.verify_privileges(rows, w)
            self.assertEqual(cm.exception.code, "privilege_wildcard_or_role", name)
            self.assertTrue(any(x.startswith(code) for x in P.parse_show_grants(rows, user=P.READER_USER, allowed_priv="SELECT_PRIV")["wildcards_or_roles"]), (name, cm.exception.detail))
        # the writer side is checked with its own identity/priv (LOAD_PRIV); reader rows presented as writer → principal mismatch
        with self.assertRaises(P.ProvisioningRefused) as cm: P.verify_privileges([official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good)], [official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good)])
        self.assertEqual(cm.exception.code, "privilege_wildcard_or_role")

    def test_positive_provisioning_chain_faithful_admin_memory_profiles_metadata_factory(self):
        with _tmp() as d:
            anchor = _anchor(Path(d) / "repo"); adm = _FakeAdmin(); store = P.MemoryProfileStore(); receipts = P.MemoryReceiptStore(); clock = [NOW]
            res = P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: clock[0], receipt_store=receipts)
            self.assertEqual(res["status"], "provisioned_pending_root_adoption")
            kinds = [c[0].split()[0:2] for c in adm.calls]
            self.assertIn(["CREATE", "DATABASE"], kinds); self.assertEqual(sum(1 for c in adm.calls if c[0].startswith("CREATE TABLE")), 2)
            self.assertNotIn("IF NOT EXISTS", " ".join(c[0] for c in adm.calls)); self.assertEqual(sum(1 for c in adm.calls if c[0].startswith("GRANT ")), 4)
            self.assertTrue(all(c[0].count(";") == 1 for c in adm.calls))
            cu = [(s, a) for s, a in adm.calls if s.startswith("CREATE USER")]
            self.assertEqual(len(cu), 2); self.assertTrue(all("IDENTIFIED BY %s;" in s for s, _ in cu))
            self.assertIn("IDENTIFIED BY '" + adm.users[P.READER_USER] + "';", adm.final_sql[adm.calls.index(cu[0])])
            with self.assertRaises(P.ProvisioningRefused) as cm: P.assert_connector_placeholders("CREATE USER 'u'@'h' IDENTIFIED BY '%s';", ["pw"])
            self.assertEqual(cm.exception.code, "placeholder_quoted"); self.assertEqual(connector_substitute("IDENTIFIED BY '%s'", ["pw"]), "IDENTIFIED BY ''pw''")
            self.assertEqual(res["steps"][-2]["phase"], "write_profiles"); self.assertEqual([s["object"] for s in res["steps"] if s.get("phase") == "write_profiles"], ["reader", "writer"])
            self.assertEqual(sorted(store.bodies), ["reader", "writer"]); self.assertEqual(len(store.calls), 2); self.assertEqual(res["profile_store_calls"], store.calls)
            for kind in ("reader", "writer"):
                prof = META.load_m6_profile(None, kind=kind, repo=None, expected_plan_sha256="a" * 64, parent=PARENT, store=store)
                self.assertEqual(prof["target"], {"db": P.PLANNED_NEW_DB, "tables": list(P.PLANNED_TABLES), "parent_db": PARENT["db"], "parent_data_version": PARENT["data_version"], "parent_manifest_sha256": PARENT["manifest_sha256"]})
                self.assertGreaterEqual(len(prof["password"]), 32)
            self.assertEqual(res["receipt"]["target"]["parent_manifest_sha256"], PARENT["manifest_sha256"])
            self.assertNotIn("password", json.dumps(res["receipt"])); self.assertNotIn(adm.users[P.READER_USER], json.dumps(res["receipt"]))
            self.assertIn("PENDING ROOT ADOPTION", res["receipt"]["adoption"])
            self.assertEqual(P.digest(receipts.list("owned_initialization")[0]), res["receipt_sha256"])
            with _tmp() as d2:
                adm2 = _FakeAdmin()
                with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=_anchor(Path(d2) / "repo"), admin_exec=adm2, parent={"db": "x"}, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW)
                self.assertEqual(cm.exception.code, "parent_invalid"); self.assertEqual(adm2.calls, [])
            with _tmp() as d3:
                acl = _MockAcl(); fps = P.FileProfileStore(Path(d3) / "profiles", acl_restrict=acl)
                body = P.profile_body("reader", user=P.READER_USER, password="s" * 40, host="127.0.0.1", port=9030, account_host=P.ACCOUNT_HOST, target=P.profile_target(PARENT), plan_sha256="a" * 64)
                p = fps.write_exclusive("reader", body); self.assertTrue(Path(p).is_file()); self.assertEqual(acl.calls, [Path(p).name])
                with self.assertRaises(P.ProvisioningRefused) as cm: fps.write_exclusive("reader", body)
                self.assertEqual(cm.exception.code, "profile_exists_refused"); self.assertEqual(len(acl.calls), 1)
                self.assertEqual(sorted(x.name for x in (Path(d3) / "profiles").rglob("*") if x.is_file()), [P.PROFILE_FILES["reader"]])

    def test_f2_unknown_nonempty_column_refused_fieldname_only_and_empty_extras_tolerated(self):
        """R7-F2（review10 blocking）：dict 行中官方 11 列之外的**非空**键必须在投影前拒绝（码只含字段名、不含值）；显式 NULL/空/空白的额外键按政策忽略；
        tuple 行超出官方 arity 的非空项拒绝；P1 其它拒绝条件不变。"""
        good = [("internal", DB, t, "Select_priv") for t in P.PLANNED_TABLES]
        w = [official_tuple_row(user=P.WRITER_USER, host=P.ACCOUNT_HOST, table_privs=[("internal", DB, t, "Load_priv") for t in P.PLANNED_TABLES])]
        base = official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good)
        # non-empty unknown column → refused; reason carries the field name only (never the value)
        row = {**base, "PipelinePrivs": "Secret_pipeline_value"}
        parsed = P.parse_show_grants([row], user=P.READER_USER, allowed_priv="SELECT_PRIV")
        self.assertIn("unknown_nonempty_column:PipelinePrivs", parsed["wildcards_or_roles"])
        self.assertFalse(any("Secret_pipeline_value" in x for x in parsed["wildcards_or_roles"]))
        with self.assertRaises(P.ProvisioningRefused) as cm: P.verify_privileges([row], w)
        self.assertEqual(cm.exception.code, "privilege_wildcard_or_role"); self.assertNotIn("Secret_pipeline_value", cm.exception.detail)
        # explicit NULL / empty / blank / 'NULL' / empty-list extras are tolerated
        for i, v in enumerate((None, "", "   ", "NULL", [], "null")):
            ok_row = {**base, f"FutureCol{i}": v}
            self.assertEqual(P.verify_privileges([ok_row], w)["reader"], [("SELECT_PRIV", "m6_review_index_map_v2"), ("SELECT_PRIV", "m6_review_text_v2")], repr(v))
        # an unknown column carrying only whitespace-ish non-NULL content is still non-empty → refused
        self.assertIn("unknown_nonempty_column:CloudPrivs", P.parse_show_grants([{**base, "CloudPrivs": "x"}], user=P.READER_USER)["wildcards_or_roles"])
        # tuple rows: arity is strict; a 12th non-empty positional item → refused (positional index, no value); empty 12th item tolerated
        t = official_tuple_row(user=P.READER_USER, host=P.ACCOUNT_HOST, table_privs=good)
        self.assertIn("unknown_nonempty_column:positional:#11", P.parse_show_grants([t + ("Something",)], user=P.READER_USER)["wildcards_or_roles"])
        self.assertIn("unknown_nonempty_column:positional:#11", P.parse_show_grants([t + (None,)], user=P.READER_USER)["wildcards_or_roles"])   # strict arity: extra NULL column refuses too
        self.assertIn("unknown_nonempty_column:positional:#11", P.parse_show_grants([t + ("",)], user=P.READER_USER)["wildcards_or_roles"])
        # known-column checks unchanged: the old invented 10-column shape is still refused (no fallback)
        inv = {"UserIdent": f"'{P.READER_USER}'@'{P.ACCOUNT_HOST}'", "Grantor": "'root'@'%'", "Privilege": "SELECT_PRIV", "CatalogName": "internal", "DbName": DB, "TableName": P.PLANNED_TABLES[0], "IsGrantable": "false"}
        self.assertIn("row_shape:dict", P.parse_show_grants([inv], user=P.READER_USER)["wildcards_or_roles"])

    def test_r12_2_real_16_key_named_dict_tolerates_null_added_fields_but_refuses_each_nonempty(self):
        """review12 R12-2 / scope condition 7：实库 SHOW GRANTS 返回 16 列（官方 11 + RequireSan/CloudClusterPrivs/CloudStagePrivs/StorageVaultPrivs/ComputeGroupPrivs）。
        生产 admin 为 dictionary=True → 16-key named dict：5 个新增字段全 NULL/'' 时**保留**原有精确权限规则并接受；任一新增字段非空 → 以字段名拒绝（无值）。
        旧 11-tuple 仍支持；16-tuple 按 scope **有意拒绝**（未实现显式版本化 tuple 形状）。"""
        good = [("internal", DB, t, "Select_priv") for t in P.PLANNED_TABLES]
        w = [official_tuple_row(user=P.WRITER_USER, host=P.ACCOUNT_HOST, table_privs=[("internal", DB, t, "Load_priv") for t in P.PLANNED_TABLES])]
        base = official_grants_row(P.READER_USER, P.ACCOUNT_HOST, good)
        added = ("RequireSan", "CloudClusterPrivs", "CloudStagePrivs", "StorageVaultPrivs", "ComputeGroupPrivs")
        row16 = {**base, **{k: None for k in added}}                                                   # the 16-column named dict observed by the preflight (added fields NULL)
        self.assertEqual(len(row16), 16)
        self.assertEqual(P.verify_privileges([row16], w)["reader"], [("SELECT_PRIV", "m6_review_index_map_v2"), ("SELECT_PRIV", "m6_review_text_v2")])
        for v in ("", "   ", "NULL"):
            self.assertEqual(P.verify_privileges([{**row16, **{k: v for k in added}}], w)["reader"], [("SELECT_PRIV", "m6_review_index_map_v2"), ("SELECT_PRIV", "m6_review_text_v2")], repr(v))
        for k in added:
            for v in ("Yes", "1", "normal: Usage_priv", "x"):
                parsed = P.parse_show_grants([{**row16, k: v}], user=P.READER_USER, allowed_priv="SELECT_PRIV")
                self.assertIn(f"unknown_nonempty_column:{k}", parsed["wildcards_or_roles"], (k, v)); self.assertFalse(any(x == v or v in x for x in parsed["wildcards_or_roles"]), (k, v))
                with self.assertRaises(P.ProvisioningRefused) as cm: P.verify_privileges([{**row16, k: v}], w)
                self.assertEqual(cm.exception.code, "privilege_wildcard_or_role"); self.assertNotIn(v, cm.exception.detail)
        # 16-tuple: positional rows are bounded by the official 11 arity → the 12th+ item refuses (no implicit versioned 16-tuple shape)
        t16 = tuple(row16[c] for c in P.SHOW_GRANTS_COLUMNS) + tuple(None for _ in added)
        self.assertIn("unknown_nonempty_column:positional:#11", P.parse_show_grants([t16], user=P.READER_USER)["wildcards_or_roles"])
        # the narrow privilege rules are unchanged on the 16-key shape: a business over-grant still refuses
        over = {**row16, "TablePrivs": row16["TablePrivs"] + f"\ninternal.{DB}.commerce_orders: Select_priv"}
        with self.assertRaises(P.ProvisioningRefused) as cm: P.verify_privileges([over], w)
        self.assertEqual(cm.exception.code, "privilege_wildcard_or_role")

    def test_p2_absent_db_never_shows_tables_and_query_failure_is_not_absence(self):
        with _tmp() as d:
            anchor = _anchor(Path(d) / "repo")
            adm = _FakeAdmin(); store = P.MemoryProfileStore()
            res = P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: NOW)
            self.assertEqual(res["status"], "provisioned_pending_root_adoption")
            sqls = adm.sqls()
            self.assertEqual(sqls[:2], [P.PREFLIGHT_STATEMENTS["db_exists"], P.PREFLIGHT_STATEMENTS["users_exist"]])   # no SHOW TABLES on the absent planned db
            self.assertFalse(any(s.startswith("SHOW TABLES") for s in sqls)); self.assertIn(P.PREFLIGHT_STATEMENTS["db_exists"], sqls)
            self.assertEqual([s for s in res["steps"] if s.get("object") == "planned_db"][0]["status"], "absent")
            # root-probe replay shape: a faithful adapter that raises UnknownDatabase on SHOW TABLES must never be asked
            class RaiseIfAsked:
                def __init__(self): self.calls = []
                def __call__(self, sql, args):
                    self.calls.append(sql[:30])
                    if sql.startswith("SHOW TABLES"): raise UnknownDatabase(DB)
                    return []
            probe_admin = RaiseIfAsked()
            with self.assertRaises(P.ProvisioningRefused) as cm:
                P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=probe_admin, parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW)   # no users/grants → stops later, never at SHOW TABLES
            self.assertNotIn("SHOW TABLES FROM", " ".join(probe_admin.calls)); self.assertNotEqual(cm.exception.code, "statement_failed"); self.assertEqual(cm.exception.code, "privilege_wildcard_or_role")
            # query failure ≠ absent: SHOW DATABASES denied → controlled preflight_query_failed, zero mutations, sanitized receipt
            adm = _FakeAdmin(); adm.query_fail_on = "db_exists"; receipts = P.MemoryReceiptStore()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: NOW, receipt_store=receipts)
            self.assertEqual(cm.exception.code, "preflight_query_failed"); self.assertIn("preflight.db_exists:PermissionError", cm.exception.detail)
            self.assertTrue(all(not s.startswith(("CREATE", "GRANT")) for s in adm.sqls())); self.assertEqual(len(receipts.list("provisioning_attempt_failed")), 1)
            # foreign existing db → tables are queried (db exists) and the foreign object refuses; tables query failure on an existing db → preflight_query_failed
            adm = _FakeAdmin(); adm.existing["db"] = True
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: NOW)
            self.assertEqual(cm.exception.code, "foreign_existing_object"); self.assertIn(P.PREFLIGHT_STATEMENTS["tables_exist"], adm.sqls())
            adm = _FakeAdmin(); adm.existing["db"] = True; adm.query_fail_on = "tables_exist"
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: NOW)
            self.assertEqual(cm.exception.code, "preflight_query_failed")
            # existing foreign user / table still refuse
            for ex in ({"db": False, "tables": [], "users": ["commerce_kb514_m6ro"]}, {"db": False, "tables": ["m6_review_text_v2"], "users": []}):
                adm = _FakeAdmin(); adm.existing = dict(ex)
                if ex["tables"]: adm.existing["db"] = True
                with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: NOW)
                self.assertEqual(cm.exception.code, "foreign_existing_object")

    def test_p3_permit_expiry_between_profile_writes_refuses_writer_with_partial_outcome(self):
        with _tmp() as d:
            exp = (NOW + timedelta(seconds=1)).isoformat(); permit = {**_permit(), "expires_at": exp}
            anchor = _anchor(Path(d) / "repo", permit=permit, exp=exp)
            clock = {"now": NOW}
            class AdvancingStore(P.MemoryProfileStore):
                def write_exclusive(self, kind, body):
                    out = super().write_exclusive(kind, body)
                    clock["now"] = NOW + timedelta(seconds=2)                   # permit expires right after the reader is written
                    return out
            store = AdvancingStore(); receipts = P.MemoryReceiptStore(); adm = _FakeAdmin()
            with self.assertRaises(P.ProvisioningRefused) as cm:
                P.run_provisioning(permit=permit, anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: clock["now"], receipt_store=receipts)
            self.assertEqual(cm.exception.code, "expired")
            self.assertEqual([c["kind"] for c in store.calls], ["reader"])                                        # writer NEVER written
            self.assertEqual(cm.exception.context["profiles_written"], [P.PROFILE_FILES["reader"]]); self.assertEqual(cm.exception.context["refused_action"], "write_profile.writer")
            st = {a["action"]: a["status"] for a in cm.exception.context["attempts"]}
            self.assertEqual((st["write_profile.reader"], st["write_profile.writer"]), ("ok", "failed"))
            failed = receipts.list("provisioning_attempt_failed")[0]
            self.assertEqual(failed["code"], "expired"); self.assertEqual(failed["profiles_written"], [P.PROFILE_FILES["reader"]])
            self.assertNotIn("password", json.dumps(failed)); self.assertNotIn(adm.users[P.READER_USER], json.dumps(failed))
            self.assertEqual(sorted(store.bodies), ["reader"])                                                   # partial outcome preserved, never deleted/overwritten
            # the permit expiring before the FIRST profile write → zero profiles
            clock2 = {"now": NOW}
            class ExpiringAdmin(_FakeAdmin):
                def __call__(self, sql, args):
                    out = super().__call__(sql, args)
                    if sql.startswith("SHOW GRANTS"): clock2["now"] = NOW + timedelta(seconds=2)
                    return out
            adm2 = ExpiringAdmin(); store2 = P.MemoryProfileStore()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=permit, anchor=anchor, admin_exec=adm2, parent=PARENT, profile_store=store2, now_fn=lambda: clock2["now"])
            self.assertEqual(cm.exception.code, "expired"); self.assertEqual(store2.calls, []); self.assertEqual(cm.exception.context["profiles_written"], [])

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
            # statement failure mid-way → statement_failed with partial attempts persisted (sanitized)
            adm = _FakeAdmin(); adm.fail_on = "CREATE TABLE"; receipts = P.MemoryReceiptStore()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=lambda: NOW, receipt_store=receipts)
            self.assertEqual(cm.exception.code, "statement_failed"); self.assertEqual(receipts.list("provisioning_attempt_failed")[-1]["attempts"][-1]["status"], "failed")
            self.assertEqual(cm.exception.context["profiles_written"], [])
            # privilege verification against the official shape: over-privileged writer (wildcard) → refuse
            adm = _FakeAdmin(); adm.grants_override = lambda user: [official_grants_row(user, P.ACCOUNT_HOST, [("*", "*", "*", "Load_priv")] if user == P.WRITER_USER else [("internal", DB, t, "Select_priv") for t in P.PLANNED_TABLES])]
            receipts = P.MemoryReceiptStore(); store = P.MemoryProfileStore()
            with self.assertRaises(P.ProvisioningRefused) as cm: P.run_provisioning(permit=_permit(), anchor=anchor, admin_exec=adm, parent=PARENT, profile_store=store, now_fn=lambda: NOW, receipt_store=receipts)
            self.assertEqual(cm.exception.code, "privilege_wildcard_or_role"); self.assertEqual(store.calls, []); self.assertEqual(len(receipts.list("provisioning_attempt_failed")), 1)
            # expiry rechecked with the (injected) clock before EVERY mutation: the 4th gate call crosses the expiry → stops after 3 statements
            exp = (NOW + timedelta(seconds=1)).isoformat(); permit_exp = {**_permit(), "expires_at": exp}
            anchor_exp = _anchor(Path(d) / "repo2", permit=permit_exp, exp=exp); adm = _FakeAdmin(); clock = [NOW]; n = {"t": 0}
            def tick():
                n["t"] += 1
                if n["t"] >= 4: clock[0] = NOW + timedelta(seconds=2)
                return clock[0]
            with self.assertRaises(P.ProvisioningRefused) as cm:
                P.run_provisioning(permit=permit_exp, anchor=anchor_exp, admin_exec=adm, parent=PARENT, profile_store=P.MemoryProfileStore(), now_fn=tick)
            self.assertEqual(cm.exception.code, "expired"); self.assertEqual(sum(1 for s in adm.sqls() if s.startswith(("CREATE", "GRANT"))), 2)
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
