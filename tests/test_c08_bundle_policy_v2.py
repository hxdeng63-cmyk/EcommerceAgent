"""Offline unit tests for C08 V2 composition bundle authorization policy."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from services import commerce_default_bundle_policy_v2 as P2


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


class TestBundlePolicyV2(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="c08_v2_")
        self.repo = Path(self._tmp.name)
        self.product_files: dict[str, str] = {}
        self.test_files: dict[str, str] = {}
        for i in range(P2.MIN_PRODUCT_FILES):
            rel = f"services/mod_{i:02d}.py"
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            raw = f"# product module {i}\nVALUE = {i}\n".encode()
            p.write_bytes(raw)
            self.product_files[rel] = _sha(raw)
        for i in range(P2.MIN_TEST_FILES):
            rel = f"tests/test_mod_{i:02d}.py"
            p = self.repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            raw = f"# test module {i}\n".encode()
            p.write_bytes(raw)
            self.test_files[rel] = _sha(raw)
        self.bundle_tuple = {
            "dw": {
                "db": "commerce_dw_cand_g514423729791",
                "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
                "manifest_sha256": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2",
            },
            "kb": {
                "kb_version": "commerce-kb-514-v2",
                "dataset_id": "094684126c9e4cdfbeda147baa8dc981",
                "dataset_name": "commerce_kb_514_commerce-kb-514-v2",
                "entry_count": 93,
            },
            "index": {
                "corpus_version": "8da92c5398564fcfc6044ae0f122374c0b9da9ca5e4180cc03acd714f463389e",
                "index_version": "8a31199bb3ef87d98ef2c91dd545177d663e4f1371c6fa910455f0df4c76ee70",
                "dataset_id": "0cd2be53fae6430f989352b96b6cacbe",
                "dataset_name": "kb514_reviews_m6v2",
            },
        }

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_record_and_registry(self) -> tuple[dict, dict]:
        rec = {
            "schema": P2.POLICY_V2_SCHEMA,
            "bundle_tuple": self.bundle_tuple,
            "provenance": {
                "author_session": "antigravity/author-session-1",
                "author_model": "gemini-neon-medium",
                "reviewer_session": "antigravity/reviewer-session-2",
                "reviewer_model": "gemini-neon-medium",
                "review_verdict": "PASS",
            },
            "product_files": dict(self.product_files),
            "test_files": dict(self.test_files),
        }
        sha = P2.record_digest(rec)
        rec["record_sha256"] = sha
        reg = {
            "schema": "commerce-bundle-registry@2",
            "enabled": True,
            "records": [{"record_sha256": sha, "bundle_tuple": self.bundle_tuple, "revoked": False}],
        }
        return rec, reg

    def test_qualify_candidate_passes_and_never_activates(self) -> None:
        rec, reg = self._make_record_and_registry()
        res = P2.qualify_candidate(self.repo, rec, reg, expected_tuple=self.bundle_tuple)
        self.assertTrue(res["qualified"])
        self.assertFalse(res["activated"])
        self.assertEqual(res["counts"], {"product_files": 29, "test_files": 4})

    def test_refuses_unregistered_record(self) -> None:
        rec, reg = self._make_record_and_registry()
        reg["records"] = []
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.qualify_candidate(self.repo, rec, reg)
        self.assertEqual(ctx.exception.code, "POLICY_V2_UNREGISTERED")

    def test_refuses_same_author_and_reviewer(self) -> None:
        rec, reg = self._make_record_and_registry()
        rec["provenance"]["reviewer_session"] = rec["provenance"]["author_session"]
        rec["record_sha256"] = P2.record_digest(rec)
        reg["records"][0]["record_sha256"] = rec["record_sha256"]
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.qualify_candidate(self.repo, rec, reg)
        self.assertEqual(ctx.exception.code, "POLICY_V2_IDENTITY_INVALID")

    def test_refuses_source_drift(self) -> None:
        rec, reg = self._make_record_and_registry()
        (self.repo / "services/mod_00.py").write_bytes(b"# tampered\n")
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.qualify_candidate(self.repo, rec, reg)
        self.assertEqual(ctx.exception.code, "POLICY_V2_SOURCE_DRIFT")

    def test_refuses_tuple_mismatch(self) -> None:
        rec, reg = self._make_record_and_registry()
        other = {**self.bundle_tuple, "kb": {**self.bundle_tuple["kb"], "kb_version": "commerce-kb-514-v1"}}
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.qualify_candidate(self.repo, rec, reg, expected_tuple=other)
        self.assertEqual(ctx.exception.code, "POLICY_V2_TUPLE_MISMATCH")

    def test_cas_switch_concurrent_refusal_and_rollback(self) -> None:
        rec, _ = self._make_record_and_registry()
        ptr = self.repo / "runtime/bundle_pointer_v2.json"
        s1 = P2.switch_pointer_cas(
            ptr,
            expected_generation=0,
            new_bundle_id="commerce-v2-cand",
            new_record_sha256=rec["record_sha256"],
            bundle_tuple=self.bundle_tuple,
            actor_session="session-a",
        )
        self.assertEqual(s1["generation"], 1)
        # Stale concurrent writer using gen 0 must be refused
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.switch_pointer_cas(
                ptr,
                expected_generation=0,
                new_bundle_id="commerce-v2-stale",
                new_record_sha256=rec["record_sha256"],
                bundle_tuple=self.bundle_tuple,
                actor_session="session-b",
            )
        self.assertEqual(ctx.exception.code, "POLICY_V2_CAS_CONFLICT")
        # Rollback restores v1_legacy at generation 2
        rb = P2.rollback_pointer_cas(ptr, expected_generation=1, actor_session="session-a")
        self.assertEqual(rb["generation"], 2)
        self.assertEqual(rb["state"]["active_bundle_id"], "v1_legacy")
        # Stale rollback with old generation 1 must be refused
        with self.assertRaises(P2.PolicyV2Refused) as ctx2:
            P2.rollback_pointer_cas(ptr, expected_generation=1, actor_session="session-b")
        self.assertEqual(ctx2.exception.code, "POLICY_V2_CAS_CONFLICT")

    def test_refuses_windows_drive_backslash_and_parent_traversal(self) -> None:
        for bad_path in ("C:/Windows/win.ini", "\\etc\\passwd", "../outside.py", "services\\mod_00.py"):
            rec, reg = self._make_record_and_registry()
            rec["product_files"][bad_path] = "0" * 64
            rec["record_sha256"] = P2.record_digest(rec)
            reg["records"][0]["record_sha256"] = rec["record_sha256"]
            with self.assertRaises(P2.PolicyV2Refused) as ctx:
                P2.qualify_candidate(self.repo, rec, reg)
            self.assertEqual(ctx.exception.code, "POLICY_V2_PATH_INVALID")

    def test_refuses_undercount_revoked_disabled_and_non_pass(self) -> None:
        # Undercount
        rec, reg = self._make_record_and_registry()
        rec["product_files"].pop("services/mod_00.py")
        rec["record_sha256"] = P2.record_digest(rec)
        reg["records"][0]["record_sha256"] = rec["record_sha256"]
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.qualify_candidate(self.repo, rec, reg)
        self.assertEqual(ctx.exception.code, "POLICY_V2_SOURCE_SCOPE_INCOMPLETE")

        # Revoked = True and Revoked = None (fail-closed)
        for bad_revoked in (True, None):
            rec, reg = self._make_record_and_registry()
            reg["records"][0]["revoked"] = bad_revoked
            with self.assertRaises(P2.PolicyV2Refused) as ctx:
                P2.qualify_candidate(self.repo, rec, reg)
            self.assertEqual(ctx.exception.code, "POLICY_V2_REVOKED")

        # Disabled registry
        rec, reg = self._make_record_and_registry()
        reg["enabled"] = False
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.qualify_candidate(self.repo, rec, reg)
        self.assertEqual(ctx.exception.code, "POLICY_V2_REGISTRY_DISABLED")

        # Non-PASS verdict
        rec, reg = self._make_record_and_registry()
        rec["provenance"]["review_verdict"] = "NEEDS_REPAIR"
        rec["record_sha256"] = P2.record_digest(rec)
        reg["records"][0]["record_sha256"] = rec["record_sha256"]
        with self.assertRaises(P2.PolicyV2Refused) as ctx:
            P2.qualify_candidate(self.repo, rec, reg)
        self.assertEqual(ctx.exception.code, "POLICY_V2_REVIEW_NOT_PASSED")


if __name__ == "__main__":
    unittest.main()
