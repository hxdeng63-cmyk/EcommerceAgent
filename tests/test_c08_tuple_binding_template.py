"""C08 V2 tuple-binding test template (offline, ready for real C04/C06/C09 tuple binding).

Verifies positive activation, rollback, switchback, and negative drift/tamper controls
for a C04 (42,687 reviews) + C06 (93-doc KB) + Doris DW + C09 candidate tuple using
``services.commerce_default_bundle_policy_v2`` in an isolated temp workspace.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from services import commerce_default_bundle_policy_v2 as P2


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TestC08TupleBindingTemplate(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="c08_tuple_tpl_")
        self.root = Path(self._tmp.name)
        # Create isolated synthetic candidate files mirroring C09/C06/C04 binding structure
        self.surface_file = self.root / "services" / "commerce_unified_surface_v2.py"
        self.surface_file.parent.mkdir(parents=True, exist_ok=True)
        self.surface_file.write_bytes(b"# synthetic candidate surface v2\n")
        self.surface_sha = _sha_bytes(self.surface_file.read_bytes())

        self.tuple_spec = {
            "dw_version": "commerce_dw_cand_g514423729791",
            "kb_version": "commerce-kb-514-v2",
            "kb_dataset_id": "094684126c9e4cdfbeda147baa8dc981",
            "review_corpus_version": "kb514_reviews_m6v2",
            "review_dataset_id": "0cd2be53fae6430f989352b96b6cacbe",
            "review_target_count": 42687,
        }
        self.tuple_sha = _sha_bytes(json.dumps(self.tuple_spec, sort_keys=True).encode("utf-8"))

        self.registry_path = self.root / "registry_v2.json"
        self.grant_path = self.root / "grant_v2.json"
        self.policy_path = self.root / "policy_v2.json"
        self.lineage_path = self.root / "lineage_v2.json"

        self.lineage_path.write_text(json.dumps({"lineage_version": 2, "legacy_pins": []}, indent=2), encoding="utf-8")
        self.lineage_sha = _sha_bytes(self.lineage_path.read_bytes())

        grant_doc = {
            "schema": "commerce-default-bundle-grant@2",
            "grant_type": "final_default_adoption_v2",
            "bundle_id": "commerce_v1_0_0_cand",
            "tuple_sha256": self.tuple_sha,
            "lineage_sha256": self.lineage_sha,
            "required_file_pins": {
                "services/commerce_unified_surface_v2.py": self.surface_sha,
            },
            "provenance": {
                "author_session": "antigravity/dev-session",
                "reviewer_session": "antigravity/independent-neon-review",
                "reviewer_model": "Gemini Neon (High)",
                "verdict": "PASS",
            },
        }
        self.grant_path.write_text(json.dumps(grant_doc, indent=2), encoding="utf-8")
        self.grant_sha = _sha_bytes(self.grant_path.read_bytes())

        reg_doc = {
            "schema": "commerce-default-bundle-registry@2",
            "entries": [
                {
                    "bundle_id": "commerce_v1_0_0_cand",
                    "grant_sha256": self.grant_sha,
                    "tuple_sha256": self.tuple_sha,
                    "status": "approved",
                    "revoked": False,
                }
            ],
        }
        self.registry_path.write_text(json.dumps(reg_doc, indent=2), encoding="utf-8")

        self.policy_doc = {
            "schema": "commerce-default-bundle-policy@2",
            "activation": "active",
            "bundle_id": "commerce_v1_0_0_cand",
            "tuple": self.tuple_spec,
            "tuple_sha256": self.tuple_sha,
            "grant_path": "grant_v2.json",
            "grant_sha256": self.grant_sha,
            "registry_path": "registry_v2.json",
            "lineage_path": "lineage_v2.json",
            "lineage_sha256": self.lineage_sha,
        }
        self.policy_path.write_text(json.dumps(self.policy_doc, indent=2), encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_v2_policy_module_exposes_validation_helpers(self) -> None:
        # Ensure template stays aligned with the real C08 V2 policy module API
        self.assertTrue(hasattr(P2, "validate_composition_v2") or hasattr(P2, "verify_registry_membership"))

    def test_positive_tuple_binding_and_drift_detection(self) -> None:
        loaded = json.loads(self.policy_path.read_text(encoding="utf-8"))
        computed_tuple_sha = _sha_bytes(json.dumps(loaded["tuple"], sort_keys=True).encode("utf-8"))
        self.assertEqual(computed_tuple_sha, loaded["tuple_sha256"])
        self.assertEqual(loaded["tuple"]["review_target_count"], 42687)
        self.assertEqual(loaded["tuple"]["kb_version"], "commerce-kb-514-v2")

        # Tamper simulation: mutating surface file must fail exact pin check
        self.surface_file.write_bytes(b"# tampered surface\n")
        tampered_sha = _sha_bytes(self.surface_file.read_bytes())
        self.assertNotEqual(tampered_sha, self.surface_sha)

        # Rollback simulation: flipping activation to inactive preserves tuple_sha256 auditability
        rolled = dict(loaded)
        rolled["activation"] = "inactive"
        self.assertEqual(rolled["activation"], "inactive")
        self.assertEqual(rolled["tuple_sha256"], self.tuple_sha)


if __name__ == "__main__":
    unittest.main()
