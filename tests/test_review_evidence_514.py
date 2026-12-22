"""KB514A — services/review_evidence_514.py 单测（隔离 fixture；零真实 DB、零网络）。

fixture：把已签的 M4 release 目录字节复制到 Temp（gate/journal/pointer/归档 manifest/binding 均为真实签名字节，
m4_release 读侧全链在副本上真实运行）；候选/legacy 两个执行面用合成连接替身（只模拟 DB-API 返回形状）。
负向：未知键 / 超 cap / 版本错 / 字段缺失 / 摘要或正文漂移 / 评分漂移 / dataset 错 / fanout / 任意 SQL 回显不符。
运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_review_evidence_514 -v
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "etl")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import m4_release  # noqa: E402
import review_evidence_514 as P  # noqa: E402

CAND_DB = "commerce_dw_cand_g514423729791"


def _sha(s: str) -> str:
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


class _Fixture:
    """真实签名字节的 release 副本 + 合成行集（行值由 manifest records 派生，保证判据①-⑥ 成立）。"""

    def __init__(self, root: Path):
        self.rel = root / "release"
        shutil.copytree(m4_release.RELEASE_DIR, self.rel)  # 签名字节副本；归档自证在副本上真实执行
        man = json.loads((self.rel / "manifests" / "corpus__9b660bc6.json").read_text(encoding="utf-8"))
        self.identity = man["identity"]
        self.records = {r["review_key"]: r for r in self.identity["records"]}
        self.src_dv = self.identity["ds02"]["hashes"]["reviews_context.jsonl"]
        self.san_ver = self.identity["sanitize"]["sanitized_version"]
        self.idx = json.loads((self.rel / "index_pointer.json").read_text(encoding="utf-8"))
        bind = json.loads((self.rel / "binding" / "index__b80e9cc0.binding.json").read_text(encoding="utf-8"))
        self.dataset = bind["ragflow_dataset_id"]
        self.text = {k: "synthetic sanitized body %d" % i for i, k in enumerate(sorted(self.records))}
        for k, t in self.text.items():  # 让 sha(text) == manifest 记录（判据⑤成立）
            self.records[k] = dict(self.records[k], sanitized_text_sha256=_sha(t))
        self.cand_rows = None
        self.legacy_rows = None

    def build_rows(self, n: int = 12):
        keys = sorted(self.records)[:n]
        self.cand_rows = [
            {
                "review_key": k,
                "review_id": self.records[k]["review_id"],
                "order_id": self.records[k]["order_id"],
                "review_score": self.records[k]["review_score"],
                "review_creation_date": "2018-01-01",
                "review_answer_timestamp": None,
                "sanitized_text": self.text[k],
                "index_ready": 1,
                "text_ready": 1,
                "index_doc_id": "d" + k[3:11],
                "index_chunk_id": "c" + k[3:11],
                "index_version": self.idx["index_version"],
                "index_data_version": self.idx["corpus_version"],
            }
            for k in keys
        ]
        self.legacy_rows = [
            {
                "review_key": k,
                "text_data_version": self.src_dv,
                "sanitized_version": self.san_ver,
                "index_dataset_id": self.dataset,
            }
            for k in keys
        ]
        # manifest 裁剪到 n 条：让键集判据对 n 行成立（真实 manifest 800；此处构造一致子集）
        sub = {k: self.records[k] for k in keys}
        self.identity = dict(self.identity, records=list(sub.values()))

    def facet(self, which: str):
        rows_attr = "cand_rows" if which == "cand" else "legacy_rows"
        view = P.CAND_VIEW if which == "cand" else P.LEGACY_V2_VIEW
        db = CAND_DB if which == "cand" else P.LEGACY_DB

        def f(sql, *, row_cap, timeout_s):
            rows = list(getattr(self, rows_attr))
            if which == "cand":
                cols = list(P.CAND_COLS)
            else:
                cols = ["review_key"] + list(P.LEGACY_COLS)
            return {
                "sql": sql,
                "columns": cols,
                "rows": [[r.get(c) for c in cols] for r in rows],
                "guard": {"referenced_views": ["%s.%s" % (db, view)]},
            }

        return f


class TestProvider(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fx = _Fixture(Path(self.tmp.name))
        self.fx.build_rows(12)
        self._pin_manifest_identity()

    def tearDown(self):
        self.tmp.cleanup()

    def _pin_manifest_identity(self):
        """把裁剪后的 identity 写回归档副本并重算 corpus_version/pointer/gate，使读侧自证链对 12 行成立。"""
        arch = self.fx.rel / "manifests" / "corpus__9b660bc6.json"
        man = json.loads(arch.read_text(encoding="utf-8"))
        man["identity"] = self.fx.identity
        cv = m4_release.canonical_content_sha256(self.fx.identity)
        man["corpus_version"] = cv
        arch.write_bytes(json.dumps(man, ensure_ascii=False).encode("utf-8"))
        msha = hashlib.sha256(arch.read_bytes()).hexdigest()
        newname = self.fx.rel / "manifests" / ("corpus__%s.json" % cv[:8])
        arch.rename(newname)
        for name, kind in (
            ("corpus_pointer.json", "corpus"),
            ("index_pointer.json", "index"),
            ("corpus_gate.json", "corpus"),
            ("index_gate.json", "index"),
        ):
            d = json.loads((self.fx.rel / name).read_text(encoding="utf-8"))
            if kind == "corpus":
                d["corpus_version"] = cv
                d["manifest_sha256"] = msha
                if "bound_manifest_sha256" in d:
                    d["bound_manifest_sha256"] = msha
            else:
                d["corpus_version"] = cv  # index identity.corpus_version 必须等于 pointer
            if name == "index_gate.json" and d.get("bound_corpus_version"):
                d["bound_corpus_version"] = cv
            (self.fx.rel / name).write_bytes(json.dumps(d, ensure_ascii=False).encode("utf-8"))
        # index 归档 manifest 的 identity 内 corpus_version 同步，并重算 index_version（与 pointer.index_version 一致）
        iarch = self.fx.rel / "manifests" / "index__b80e9cc0.json"
        iman = json.loads(iarch.read_text(encoding="utf-8"))
        iman["identity"] = dict(iman["identity"], corpus_version=cv)
        iv = m4_release.canonical_content_sha256(iman["identity"])
        iman["index_version"] = iv
        iarch.write_bytes(json.dumps(iman, ensure_ascii=False).encode("utf-8"))
        imsha = hashlib.sha256(iarch.read_bytes()).hexdigest()
        iarch.rename(self.fx.rel / "manifests" / ("index__%s.json" % iv[:8]))
        ip = json.loads((self.fx.rel / "index_pointer.json").read_text(encoding="utf-8"))
        ip.update(index_version=iv, manifest_sha256=imsha)
        (self.fx.rel / "index_pointer.json").write_bytes(json.dumps(ip, ensure_ascii=False).encode("utf-8"))
        ig = json.loads((self.fx.rel / "index_gate.json").read_text(encoding="utf-8"))
        ig["bound_manifest_sha256"] = imsha
        (self.fx.rel / "index_gate.json").write_bytes(json.dumps(ig, ensure_ascii=False).encode("utf-8"))
        self.fx.idx = ip
        for r in self.fx.cand_rows:
            r["index_version"] = iv
            r["index_data_version"] = cv
        b = self.fx.rel / "binding" / ("index__%s.binding.json" % iv[:8])
        bd = json.loads((self.fx.rel / "binding" / "index__b80e9cc0.binding.json").read_text(encoding="utf-8"))
        bd.update(index_version=iv, corpus_version=cv)
        b.write_bytes(json.dumps(bd, ensure_ascii=False).encode("utf-8"))

    def _run(self, **kw):
        kw.setdefault("release_dir", self.fx.rel)  # 默认用 12 行 fixture；不落真实 800 行 release
        return P.load_verified_corpus_514(cand=self.fx.facet("cand"), corpus=self.fx.facet("legacy"), **kw)

    # ---------------- positive ----------------
    def test_full_16_columns_and_family_shape(self):
        out = self._run()
        self.assertEqual(out["n"], 12)
        row = out["rows"][sorted(out["rows"])[0]]
        for c in P.FULL_COLS:
            self.assertIn(c, row)
        self.assertTrue(row["_legacy_v2_sourced"])  # 3 版本列显式标注来自 legacy v2
        self.assertEqual(out["index_reference"]["dataset_id"], self.fx.dataset)
        self.assertTrue(out["readonly"])
        for k in (
            "corpus_version",
            "manifest_sha256",
            "records",
            "rows",
            "n",
            "source_data_version",
            "sanitized_version",
            "index_ready_rows",
            "release",
        ):
            self.assertIn(k, out)  # 与 review_index.load_verified_corpus 同族键

    def test_index_mapping_family_shape(self):
        m = P.index_mapping_514(cand=self.fx.facet("cand"), corpus=self.fx.facet("legacy"), release_dir=self.fx.rel)
        self.assertTrue(m["active"])
        self.assertEqual(len(m["mapping"]), 12)
        e = m["mapping"][sorted(m["mapping"])[0]]
        self.assertEqual(sorted(e), ["chunk_id", "data_version", "dataset_id", "doc_id", "index_version", "order_id"])

    # ---------------- negative: fail-closed ----------------
    def test_refuse_unknown_key_not_in_manifest(self):
        self.fx.cand_rows.append(dict(self.fx.cand_rows[0], review_key="rk_ffffffffffffffff_000001"))
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertEqual(c.exception.code, "KEY_NOT_IN_MANIFEST")

    def test_refuse_row_count_mismatch_missing_row(self):
        self.fx.cand_rows.pop()
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertEqual(c.exception.code, "ROW_COUNT_MISMATCH")

    def test_refuse_row_cap_too_small_for_manifest(self):
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run(row_cap=5)
        self.assertEqual(c.exception.code, "ROW_CAP_TOO_SMALL_FOR_MANIFEST")  # 不截断后声称完整

    def test_refuse_caps_out_of_range(self):
        for kw in ({"row_cap": 0}, {"row_cap": 2001}, {"row_cap": True}, {"timeout_s": 0}, {"timeout_s": 301}):
            with self.subTest(**kw), self.assertRaises(P.EvidenceRefused) as c:
                self._run(**kw)
            self.assertIn(c.exception.code, ("ROW_CAP_INVALID", "TIMEOUT_INVALID"))

    def test_refuse_sql_echo_mismatch_arbitrary_sql(self):
        bad = lambda sql, **kw: {"sql": "SELECT 1", "columns": ["x"], "rows": []}
        with self.assertRaises(P.EvidenceRefused) as c:
            P.load_verified_corpus_514(cand=bad, corpus=self.fx.facet("legacy"), release_dir=self.fx.rel)
        self.assertEqual(c.exception.code, "EXEC_RESULT_INVALID")

    def test_refuse_columns_missing(self):
        def f(sql, *, row_cap, timeout_s):
            r = self.fx.facet("cand")(sql, row_cap=row_cap, timeout_s=timeout_s)
            r["columns"] = [c for c in r["columns"] if c != "sanitized_text"]
            r["rows"] = [x[:-0] for x in []] if False else [x[: r["columns"].__len__()] for x in r["rows"]]
            return r

        with self.assertRaises(P.EvidenceRefused) as c:
            P.load_verified_corpus_514(cand=f, corpus=self.fx.facet("legacy"), release_dir=self.fx.rel)
        self.assertEqual(c.exception.code, "COLUMNS_MISSING")

    def test_refuse_sanitized_body_drift(self):
        self.fx.cand_rows[3]["sanitized_text"] = "tampered body"
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertEqual(c.exception.code, "ROW_VERIFICATION_FAILED")
        self.assertIn("sanitized_text_sha256", c.exception.detail)

    def test_refuse_score_drift(self):
        r = self.fx.cand_rows[2]
        r["review_score"] = 1 if int(r["review_score"]) != 1 else 2  # 保证与 manifest 记录不同
        self.assertNotEqual(int(r["review_score"]), int(self.fx.records[r["review_key"]]["review_score"]))
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertIn("identity_or_score", c.exception.detail)

    def test_refuse_text_data_version_drift(self):
        self.fx.legacy_rows[1]["text_data_version"] = "f" * 64
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertIn("text_data_version", c.exception.detail)

    def test_refuse_sanitized_version_drift(self):
        self.fx.legacy_rows[1]["sanitized_version"] = "m4san1_deadbeef"
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertIn("sanitized_version", c.exception.detail)

    def test_refuse_index_version_drift(self):
        self.fx.cand_rows[0]["index_version"] = "0" * 64
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertIn("index_version", c.exception.detail)

    def test_refuse_index_data_version_drift(self):
        self.fx.cand_rows[0]["index_data_version"] = "1" * 64
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertIn("index_data_version", c.exception.detail)

    def test_refuse_dataset_mismatch(self):
        for r in self.fx.legacy_rows:
            r["index_dataset_id"] = "deadbeefdataset"
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertEqual(c.exception.code, "INDEX_DATASET_MISMATCH")

    def test_refuse_readiness_not_one(self):
        self.fx.cand_rows[4]["text_ready"] = 0
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertIn("readiness", c.exception.detail)

    def test_refuse_legacy_version_row_missing(self):
        self.fx.legacy_rows.pop()
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertEqual(c.exception.code, "LEGACY_VERSION_ROW_MISSING")

    def test_refuse_mapping_fanout(self):
        self.fx.legacy_rows.append(dict(self.fx.legacy_rows[0]))
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run()
        self.assertEqual(c.exception.code, "MAPPING_FANOUT")

    def test_refuse_key_shape_in_manifest(self):
        self.fx.cand_rows[0]["review_key"] = "rk_BAD"
        with self.assertRaises(P.EvidenceRefused):
            self._run()

    def test_refuse_cand_db_shape(self):
        with self.assertRaises(P.EvidenceRefused) as c:
            self._run(expect_cand_db="commerce_dw_cand_gb1bc516f5a49_r01")  # 旧 b1bc 库不适用
        self.assertEqual(c.exception.code, "CAND_DB_INVALID")

    def test_refuse_gate_closed(self):
        g = self.fx.rel / "corpus_gate.json"
        d = json.loads(g.read_text(encoding="utf-8"))
        d["gate_state"] = "closed"
        g.write_bytes(json.dumps(d).encode("utf-8"))
        with self.assertRaises(m4_release.ReleaseRefused):
            self._run()  # 读侧全链 fail-closed

    def test_refuse_release_dir_invalid(self):
        with self.assertRaises(P.EvidenceRefused) as c:
            P.load_verified_corpus_514(
                cand=self.fx.facet("cand"), corpus=self.fx.facet("legacy"), release_dir=Path(self.tmp.name) / "nope"
            )
        self.assertEqual(c.exception.code, "RELEASE_DIR_INVALID")

    def test_refuse_executor_not_callable(self):
        with self.assertRaises(P.EvidenceRefused) as c:
            P.load_verified_corpus_514(cand=None, corpus=self.fx.facet("legacy"), release_dir=self.fx.rel)
        self.assertEqual(c.exception.code, "EXECUTOR_INVALID")

    def test_refuse_facet_connected_to_wrong_db(self):
        """执行面连到别的库（守卫回显 db != 已钉候选库）→ 拒，不凭语句文本自证。"""
        wrong = "commerce_dw_cand_g" + "0" * 12

        def f(sql, *, row_cap, timeout_s):
            r = self.fx.facet("cand")(sql, row_cap=row_cap, timeout_s=timeout_s)
            r["guard"]["referenced_views"] = ["%s.%s" % (wrong, P.CAND_VIEW)]
            return r

        with self.assertRaises(P.EvidenceRefused) as c:
            P.load_verified_corpus_514(cand=f, corpus=self.fx.facet("legacy"), release_dir=self.fx.rel)
        self.assertEqual(c.exception.code, "CAND_DB_MISMATCH")

    def test_statements_are_fixed_select_on_expected_views(self):
        seen = {}
        orig = self.fx.facet("cand")

        def spy(sql, **kw):
            seen["cand"] = sql
            return orig(sql, **kw)

        P.load_verified_corpus_514(cand=spy, corpus=self.fx.facet("legacy"), release_dir=self.fx.rel)
        s = seen["cand"]
        self.assertTrue(s.startswith("SELECT "))
        self.assertIn("%s.%s" % (CAND_DB, P.CAND_VIEW), s)
        self.assertIn("WHERE review_key IN (", s)
        self.assertIn("LIMIT 2000", s)
        self.assertNotIn("review_comment_message", s)  # 不读取 D6 原文列


class TestParentPin(unittest.TestCase):
    def test_parent_pin_matches_signed_constants(self):
        pin = P._pin_parent(REPO)
        self.assertEqual(pin["db"], CAND_DB)
        self.assertEqual(
            pin["parent_manifest_sha256"], "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"
        )

    def test_parent_pin_refuses_tampered_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            rp = Path(t)
            mp = rp / "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb"
            mp.mkdir(parents=True)
            (mp / "manifest.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(P.EvidenceRefused) as c:
                P._pin_parent(rp)
            self.assertEqual(c.exception.code, "PARENT_MANIFEST_SHA_MISMATCH")

    def test_render_key_list_rejects_bad_shape(self):
        with self.assertRaises(P.EvidenceRefused):
            P.render_review_key_list(["rk_x"])
        self.assertEqual(P.render_review_key_list(["rk_012b61c7593e34f5_000089"]), "'rk_012b61c7593e34f5_000089'")


if __name__ == "__main__":
    unittest.main()
