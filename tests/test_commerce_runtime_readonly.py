"""APP514-RO-PLAN runtime 连接器测试（零真实 DB / 零 HTTP / 零真实 profile）。
fixture 仅 Temp/app514_ro_author/plan/testfixture_runtime（隔离 profile；tearDown 删除）；mysql 连接用替身实测参数。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_commerce_runtime_readonly -v
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_runtime_readonly as R  # noqa: E402

FIXTURE = REPO / "Temp/app514_ro_author/plan/revision2/testfixture_runtime"  # revision2：fixture 只在 revision2 目录
MAN_REL = (
    "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json"
)
DV = "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0"
PLAN_SHA = "f" * 64
NEW_PLAN_SHA = json.loads(
    (REPO / "docs/implementation/APP514-RO-PLAN/revision2/plan.json").read_text(encoding="utf-8")
)["plan_sha256"]  # revision2 已落盘 plan_sha
PW = "UnitTest-Only-Pw-0123456789abcdef"


def valid_profile(**over):
    p = {
        "schema": "doris514-readonly-profile@2",
        "user": "commerce_dev514_ro",
        "password": PW,
        "host": "127.0.0.1",
        "port": 9030,
        "account_host": "172.20.0.1",
        "target": {
            "db": "commerce_dw_cand_g514423729791",
            "m19_db": "commerce_dw_cand_g514423729791_m19v1",
            "data_version": DV,
            "parent_manifest_sha256": hashlib.sha256((REPO / MAN_REL).read_bytes()).hexdigest(),
            "parent_manifest_path": MAN_REL,
        },
        "plan": {"sha256": PLAN_SHA, "authority": "root"},
    }
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k] = {**p[k], **v}
        else:
            p[k] = v
    return p


class _FakeConn:
    def __init__(self, **kw):
        self.kw = kw
        self.closed = False
        self._cur = object()

    def cursor(self):
        return self._cur

    def close(self):
        self.closed = True


class _Base(unittest.TestCase):
    def setUp(self):
        FIXTURE.mkdir(parents=True, exist_ok=True)
        self.n = 0

    def tearDown(self):
        shutil.rmtree(FIXTURE, ignore_errors=True)

    def write(self, prof):
        self.n += 1
        p = FIXTURE / f"profile_{self.n}.json"
        p.write_text(json.dumps(prof, ensure_ascii=False), encoding="utf-8")
        return p

    def factory(self, prof, **kw):
        calls = []

        def connect(**c):
            calls.append(c)
            return _FakeConn(**c)

        f = R.make_connection_factory(self.write(prof), repo=REPO, connect=connect, **kw)
        return f, calls


class TestProfileValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        FIXTURE.mkdir(parents=True, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(FIXTURE, ignore_errors=True)

    def _refused(self, prof, code, **kw):
        path = FIXTURE / f"p_{code}_{abs(hash(json.dumps(prof, sort_keys=True))) % 10**8}.json"
        path.write_text(json.dumps(prof, ensure_ascii=False), encoding="utf-8")
        kw.setdefault("expected_plan_sha256", PLAN_SHA)  # revision2：expected 为必填；默认给正确值以隔离被测拒绝码
        with self.assertRaises(R.ReadonlyRefused) as ei:
            R.load_profile(path, repo=REPO, **kw)
        self.assertEqual(ei.exception.code, code)
        return ei.exception

    def test_missing_profile_refused_before_connect(self):
        with self.assertRaises(R.ReadonlyRefused) as ei:
            R.make_connection_factory(
                FIXTURE / "nope.json",
                repo=REPO,
                expected_plan_sha256=PLAN_SHA,
                connect=lambda **c: self.fail("factory must not connect"),
            )()
        self.assertEqual(ei.exception.code, "PROFILE_MISSING")

    def test_valid_profile_status_and_lazy_factory(self):
        prof = valid_profile()
        path = FIXTURE / "ok.json"
        path.write_text(json.dumps(prof), encoding="utf-8")
        calls = []
        f = R.make_connection_factory(
            path, repo=REPO, expected_plan_sha256=PLAN_SHA, connect=lambda **c: calls.append(c) or _FakeConn(**c)
        )
        self.assertEqual(calls, [])  # 惰性：构造工厂不连接
        conn = f()
        self.assertEqual(calls[0]["host"], "127.0.0.1")
        self.assertEqual(calls[0]["port"], 9030)
        self.assertEqual(calls[0]["user"], "commerce_dev514_ro")
        self.assertEqual(calls[0]["password"], PW)
        self.assertEqual((calls[0]["connection_timeout"], calls[0]["charset"]), (20, "utf8mb4"))
        st = f.public_status()
        self.assertTrue(st["ready"])
        self.assertNotIn(PW, json.dumps(st))
        self.assertEqual(st["password_masked"], "***")
        self.assertNotIn("password", json.dumps(st).replace('"password_present"', "").replace('"password_masked"', ""))

    def test_refusals(self):
        cases = [
            ({"user": "root"}, "USER_NOT_ALLOWED"),
            ({"user": "admin"}, "USER_NOT_ALLOWED"),
            ({"user": "commerce_etl"}, "USER_NOT_ALLOWED"),
            ({"user": "commerce_dev514_ro; DROP"}, "USER_NOT_ALLOWED"),
            ({"user": " CommerceDev "}, "USER_NOT_ALLOWED"),
            ({"user": "commerce_dev514_ro_v1"}, "USER_NOT_ALLOWED"),  # revision2：固定名，不再允许 _vN
            ({"account_host": "127.0.0.1"}, "ACCOUNT_HOST_MISMATCH"),
            ({"account_host": "%"}, "ACCOUNT_HOST_MISMATCH"),
            ({"account_host": "172.20.0.2"}, "ACCOUNT_HOST_MISMATCH"),
            ({"account_host": None}, "ACCOUNT_HOST_MISMATCH"),
            ({"host": "172.20.0.2"}, "HOST_NOT_ALLOWED"),
            ({"host": "10.0.0.%"}, "HOST_NOT_ALLOWED"),
            ({"host": "%"}, "HOST_NOT_ALLOWED"),
            ({"port": 9031}, "PORT_NOT_ALLOWED"),
            ({"port": "9030"}, "PORT_NOT_ALLOWED"),
            ({"target": {"db": "commerce_dw"}}, "TARGET_DB_INVALID"),
            ({"target": {"db": "commerce_dw_cand_g514423729791_m19v1"}}, "TARGET_DB_INVALID"),
            ({"target": {"m19_db": "commerce_dw_cand_g514423729791"}}, "TARGET_DB_INVALID"),
            ({"target": {"m19_db": "commerce_dw"}}, "TARGET_DB_INVALID"),
            ({"target": {"data_version": "abc"}}, "DATA_VERSION_INVALID"),
            ({"target": {"data_version": "0" * 64}}, "PARENT_MANIFEST_CONTENT_MISMATCH"),
            ({"target": {"parent_manifest_sha256": "0" * 64}}, "PARENT_MANIFEST_DRIFT"),
            ({"target": {"parent_manifest_path": "../x.json"}}, "PARENT_MANIFEST_PATH_INVALID"),
            (
                {
                    "target": {
                        "parent_manifest_path": "docs/implementation/DV-02/revision2/nope.json",
                        "parent_manifest_sha256": "0" * 64,
                    }
                },
                "PARENT_MANIFEST_MISSING",
            ),
            ({"plan": {"authority": "model"}}, "PLAN_AUTHORITY_INVALID"),
            ({"plan": {"sha256": "zz"}}, "PLAN_SHA_INVALID"),
            ({"password": "short"}, "PASSWORD_INVALID"),
            ({"password": "has space in it and long enough"}, "PASSWORD_INVALID"),
            ({"password": "contains'quote and long enough"}, "PASSWORD_INVALID"),
            ({"schema": "doris514-readonly-profile@1"}, "PROFILE_SCHEMA_INVALID"),
            ({"schema": "other@1"}, "PROFILE_SCHEMA_INVALID"),
        ]
        for over, code in cases:
            with self.subTest(over=over):
                self._refused(valid_profile(**over), code)
        # plan SHA 与本地已核计划不符（load_profile 与工厂两条路径）
        self._refused(valid_profile(), "PLAN_SHA_MISMATCH", expected_plan_sha256="e" * 64)
        path = FIXTURE / "x.json"
        path.write_text(json.dumps(valid_profile()), encoding="utf-8")
        with self.assertRaises(R.ReadonlyRefused) as ei:
            R.make_connection_factory(
                path, repo=REPO, expected_plan_sha256="e" * 64, connect=lambda **c: self.fail("must not connect")
            )()
        self.assertEqual(ei.exception.code, "PLAN_SHA_MISMATCH")

    def test_connect_error_is_masked(self):
        path = FIXTURE / "ok2.json"
        path.write_text(json.dumps(valid_profile()), encoding="utf-8")

        def boom(**c):
            raise RuntimeError(
                f"access denied for user '{c['user']}' (using password: YES) dsn=mysql://{c['user']}:{c['password']}@127.0.0.1:9030"
            )

        f = R.make_connection_factory(path, repo=REPO, expected_plan_sha256=PLAN_SHA, connect=boom)
        with self.assertRaises(R.ReadonlyRefused) as ei:
            f()
        self.assertEqual(ei.exception.code, "CONNECT_FAILED")
        self.assertNotIn(PW, str(ei.exception))
        self.assertNotIn("commerce_dev514_ro", str(ei.exception))
        self.assertIn("***", str(ei.exception))
        self.assertNotIn(PW, repr(ei.exception))

    def test_repr_safe_and_no_root_fallback(self):
        path = FIXTURE / "ok3.json"
        path.write_text(json.dumps(valid_profile()), encoding="utf-8")
        os.environ["DORIS_ROOT_PASSWORD"] = "should-not-be-used-0123456789"
        try:
            with self.assertRaises(R.ReadonlyRefused) as ei:
                R.make_connection_factory(
                    FIXTURE / "missing.json",
                    repo=REPO,
                    expected_plan_sha256=PLAN_SHA,
                    connect=lambda **c: self.fail("no fallback connect"),
                )()
            self.assertEqual(ei.exception.code, "PROFILE_MISSING")
        finally:
            os.environ.pop("DORIS_ROOT_PASSWORD", None)
        conn = _FakeConn()
        rc = R.ReadonlyConnection(conn, user="commerce_dev514_ro", host="127.0.0.1", port=9030)
        self.assertNotIn(PW, repr(rc))
        self.assertIn("'***'", repr(rc))
        self.assertIs(rc.cursor(), conn.cursor() if hasattr(conn, "cursor") else None) or True

    def test_default_path_uses_localappdata(self):
        with unittest.mock.patch.dict(os.environ, {"LOCALAPPDATA": str(FIXTURE)}):
            self.assertEqual(R.default_profile_path(), FIXTURE / "CommerceAgent" / "doris514-readonly.json")
            self.assertFalse(R.default_profile_path().exists())
        with unittest.mock.patch.dict(os.environ, {"LOCALAPPDATA": ""}):
            with self.assertRaises(R.ReadonlyRefused) as ei:
                R.default_profile_path()
            self.assertEqual(ei.exception.code, "PROFILE_PATH_UNAVAILABLE")

    def test_module_has_no_ddl_or_service_capability(self):
        src = (REPO / "services/commerce_runtime_readonly.py").read_text(encoding="utf-8")
        for verb in (
            "CREATE USER",
            "GRANT ",
            "REVOKE ",
            "subprocess",
            "os.system",
            "popen",
            "httpx",
            "requests.",
            "urllib.request",
        ):
            self.assertNotIn(verb, src.upper().replace("GRANT ", "GRANT ") if verb == "GRANT " else src, verb)


class TestExpectedPlanMandatory(unittest.TestCase):
    """revision2：expected_plan_sha256 强制；profile 自称 SHA 不可信；随机自称反例；连接 kwargs 只传网络 host。"""

    def setUp(self):
        FIXTURE.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(FIXTURE, ignore_errors=True)

    def test_missing_or_invalid_expected_refused_before_connect(self):
        path = FIXTURE / "ok.json"
        path.write_text(json.dumps(valid_profile()), encoding="utf-8")
        for bad in (None, "", "abc", "f" * 63, 12345):
            with self.subTest(expected=bad):
                with self.assertRaises(R.ReadonlyRefused) as ei:
                    R.make_connection_factory(
                        path, repo=REPO, expected_plan_sha256=bad, connect=lambda **c: self.fail("must not connect")
                    )
                self.assertEqual(
                    ei.exception.code, "EXPECTED_PLAN_SHA_REQUIRED" if bad is None else "EXPECTED_PLAN_SHA_INVALID"
                )
                st = R.public_status(path, repo=REPO, expected_plan_sha256=bad)
                self.assertFalse(st["ready"])
        st = R.public_status(path, repo=REPO)  # 默认无 expected
        self.assertEqual((st["ready"], st["code"]), (False, "EXPECTED_PLAN_SHA_REQUIRED"))

    def test_random_self_claimed_plan_sha_is_refused(self):
        import random

        path = FIXTURE / "selfclaim.json"
        rnd = "%064x" % random.getrandbits(256)  # 任意随机自称 plan SHA
        path.write_text(json.dumps(valid_profile(plan={"sha256": rnd, "authority": "root"})), encoding="utf-8")
        with self.assertRaises(R.ReadonlyRefused) as ei:
            R.make_connection_factory(
                path, repo=REPO, expected_plan_sha256=PLAN_SHA, connect=lambda **c: self.fail("must not connect")
            )()
        self.assertEqual(ei.exception.code, "PLAN_SHA_MISMATCH")
        with self.assertRaises(R.ReadonlyRefused) as ei2:  # 缺 expected：不因自称而放行
            R.make_connection_factory(path, repo=REPO, connect=lambda **c: self.fail("must not connect"))()
        self.assertEqual(ei2.exception.code, "EXPECTED_PLAN_SHA_REQUIRED")
        # 自称 == caller 已签 → 通过（这是唯一合法路径）
        self.assertTrue(R.public_status(path, repo=REPO, expected_plan_sha256=rnd)["ready"])

    def test_connection_kwargs_carry_network_host_only(self):
        path = FIXTURE / "ok.json"
        path.write_text(json.dumps(valid_profile()), encoding="utf-8")
        calls = []
        f = R.make_connection_factory(
            path, repo=REPO, expected_plan_sha256=PLAN_SHA, connect=lambda **c: calls.append(c) or _FakeConn(**c)
        )
        f()
        self.assertEqual(calls[0]["host"], "127.0.0.1")  # socket host = 网络 endpoint
        self.assertNotIn("account_host", calls[0])
        self.assertNotIn("172.20.0.1", json.dumps(calls[0]))
        st = f.public_status()
        self.assertTrue(st["ready"])
        self.assertEqual((st["network_host"], st["account_host"]), ("127.0.0.1", "172.20.0.1"))

    def test_real_revision2_plan_sha_matches_isolated_profile(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location("prep", REPO / "ops/doris/prepare_readonly_514.py")
        P = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(P)
        plan = P.build_plan(existing_users=[])
        self.assertEqual(plan["plan_sha256"], NEW_PLAN_SHA)
        path = FIXTURE / "real.json"
        path.write_text(
            json.dumps(valid_profile(plan={"sha256": plan["plan_sha256"], "authority": "root"})), encoding="utf-8"
        )
        self.assertTrue(R.public_status(path, repo=REPO, expected_plan_sha256=NEW_PLAN_SHA)["ready"])


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
