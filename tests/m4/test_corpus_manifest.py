"""M4-03 corpus manifest identity 离线单测：稳定性/排他字段/记录基/键形态。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_corpus_common as cc  # noqa: E402


def _identity() -> dict:
    rec = {
        "review_key": "rk_012b61c7593e34f5_000123",
        "order_id": "o1",
        "source_ordinal": 123,
        "review_id": "r1",
        "review_score": 4,
        "is_representative_d04": True,
        "raw_title_sha256": "a" * 64,
        "raw_message_sha256": "b" * 64,
        "pt_title_sha256": "c" * 64,
        "pt_message_sha256": "d" * 64,
        "sanitized_text_sha256": "e" * 64,
        "sanitized_version": cc.SANITIZED_VERSION,
    }
    return cc.build_identity(
        selection_rule_id=cc.SELECTION_RULE_ID,
        seed=cc.SEED,
        n_target=1,
        strata_def={"x": "y"},
        phases_cfg={"p1": 1},
        source9={"reviews.csv": "0" * 64},
        ds02={"transform_version": "v"},
        d6={"data_version": "dv"},
        contracts={"m4": "m"},
        help_center_kb={"index_sha256": "h", "cards": 7},
        sanitize={"sanitized_version": cc.SANITIZED_VERSION},
        population={"pool_eligible": 1},
        records=[cc.identity_records_base(rec)],
    )


class TestIdentity(unittest.TestCase):
    def test_stable_and_order_insensitive(self):
        i1 = _identity()
        i2 = _identity()
        i2["records"] = list(reversed(i2["records"]))
        self.assertEqual(cc.content_sha256(i1), cc.content_sha256(i2))

    def test_any_change_changes_hash(self):
        i1 = _identity()
        i2 = _identity()
        i2["seed"] = "other-seed"
        self.assertNotEqual(cc.content_sha256(i1), cc.content_sha256(i2))
        i3 = _identity()
        i3["records"][0]["review_score"] = 5
        self.assertNotEqual(cc.content_sha256(i1), cc.content_sha256(i3))

    def test_identity_excludes_forbidden_fields(self):
        ident = _identity()

        def walk(node, path=""):
            if isinstance(node, dict):
                for k, v in node.items():
                    self.assertNotIn(k, cc.EXCLUDE_IDENTITY_KEYS, f"identity 混入排他字段 {path}.{k}")
                    walk(v, f"{path}.{k}")
            elif isinstance(node, list):
                for idx, v in enumerate(node):
                    walk(v, f"{path}[{idx}]")

        walk(ident)

    def test_identity_records_base_fields(self):
        rec = {
            "review_key": "k",
            "order_id": "o",
            "source_ordinal": 0,
            "review_id": "r",
            "review_score": 3,
            "is_representative_d04": False,
            "raw_title_sha256": "0",
            "raw_message_sha256": "0",
            "pt_title_sha256": "0",
            "pt_message_sha256": "0",
            "sanitized_text_sha256": "0",
            "sanitized_version": "s",
            "sanitized_text": "SHOULD NOT LEAK",
            "pii": {"mask_tokens": {}},
        }
        base = cc.identity_records_base(rec)
        self.assertNotIn("sanitized_text", base)
        self.assertNotIn("pii", base)
        self.assertEqual(
            set(base),
            {
                "review_key",
                "order_id",
                "source_ordinal",
                "review_id",
                "review_score",
                "is_representative_d04",
                "raw_title_sha256",
                "raw_message_sha256",
                "pt_title_sha256",
                "pt_message_sha256",
                "sanitized_text_sha256",
                "sanitized_version",
            },
        )

    def test_review_key_shape(self):
        self.assertTrue(cc.REVIEW_KEY_RE.match("rk_012b61c7593e34f5_000123"))
        self.assertFalse(cc.REVIEW_KEY_RE.match("rk_UPPER_000123"))
        self.assertFalse(cc.REVIEW_KEY_RE.match("rk_012b61c7593e34f5_123"))
        self.assertFalse(cc.REVIEW_KEY_RE.match("other_012b61c7593e34f5_000123"))


if __name__ == "__main__":
    unittest.main()
