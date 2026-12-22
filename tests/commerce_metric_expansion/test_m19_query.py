"""MC-07B1 测试：m19_query 守卫（连接前，计数器=0）/sqlite 合成语义 fixture（S1/S3/空约定）。

合成 fixture 声明：sqlite 内存库=R1{a,b}/R2{a}/R3 未分类（受控合成，非真实金标）——
仅验证数学形状（100%/50%/150%、coverage 2/3、空约定）；真实 Doris 四形状由
Temp/mc_author/MC-07B1/real_probe.py 独立实测（unittest 不触真实库）。
运行：.venv\\Scripts\\python.exe -m unittest tests.commerce_metric_expansion.test_m19_query -q
"""

from __future__ import annotations

import importlib
import sqlite3
import sys
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

Q = importlib.import_module("services.commerce_metric_expansion.m19_query")


class CountingFactory:
    """连接工厂计数器：证明全部守卫拒绝发生在任何连接尝试之前。"""

    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise AssertionError("guard must refuse BEFORE connection")


class GuardBase(unittest.TestCase):
    def setUp(self):
        self.cf = CountingFactory()

    def refuse(self, code, **kw):
        with self.assertRaises(Q.M19QueryRefused) as ei:
            Q.query_m19(**kw, connect_fn=self.cf)
        self.assertEqual(ei.exception.code, code)
        self.assertEqual(self.cf.calls, 0, "拒绝必须发生在连接工厂调用前")


class TestParamGuards(GuardBase):
    BASE = dict(measure="theme_share", start="2017-06-01", end="2017-07-01")

    def test_source_human_gold_unavailable(self):
        self.refuse("source_unavailable", **self.BASE, source="human_gold")

    def test_source_rules_v1_unavailable(self):
        self.refuse("source_unavailable", **self.BASE, source="rules_v1")

    def test_measure_invalid(self):
        self.refuse("measure_invalid", measure="pie", start="2017-06-01", end="2017-07-01")

    def test_group_invalid(self):
        self.refuse("group_invalid", **self.BASE, group="week")

    def test_window_bad_format(self):
        self.refuse("window_invalid", measure="theme_share", start="2017-6-1", end="2017-07-01")

    def test_window_path_object(self):
        self.refuse("window_invalid", measure="theme_share", start=Path("x"), end="2017-07-01")

    def test_calendar_reversed(self):
        self.refuse("calendar_invalid", measure="theme_share", start="2017-07-01", end="2017-06-01")

    def test_theme_invalid_and_path(self):
        self.refuse("theme_invalid", **self.BASE, theme="nonexistent_theme")
        self.refuse("theme_invalid", **self.BASE, theme=Path("atraso_entrega"))

    def test_theme_valid_passes_param_layer(self):
        # 合法 theme 通过参数层（进到连接层——用计数工厂断言恰好 1 次连接尝试后失败于 mock）
        cf = CountingFactory()
        with self.assertRaises(AssertionError):
            Q.query_m19(**self.BASE, theme="atraso_entrega", connect_fn=cf)
        self.assertEqual(cf.calls, 1)


class TestBindingGuardsIsolated(unittest.TestCase):
    """绑定链守卫（隔离 fixture 根——**零 live 文件写**，含 tearDown）。

    历史（actual27 缺陷披露）：旧版 TestBindingGuards 曾对真实
    config/metrics/m19_complaint_rules_v2.json 做篡改+tearDown 字节恢复——确属临时真实
    写入越界；当前 SHA 已还原但期间请求影响未知，不以『字节恢复』称从未越界。本版改为：
    在 Temp/mc_author/MC-07B1/revision2/testfixture 下镜像所需相对路径（字节副本，
    SHA 与真件一致），patch Q.REPO 指向 fixture 根后任意篡改——真件全程只读。
    """

    FIXTURE = REPO / "Temp/mc_author/MC-07B1/revision2/testfixture"

    def _mirror(self) -> Path:
        b = Q.load_verified_binding()
        root = self.FIXTURE / self.id().rsplit(".", 1)[-1]
        pairs = [
            (REPO / Q.BINDING_REL, Q.BINDING_REL),
            (REPO / b["classification_source"]["rules_path"], b["classification_source"]["rules_path"]),
            (REPO / b["parent"]["manifest"], b["parent"]["manifest"]),
            (REPO / b["ready_manifest"], b["ready_manifest"]),
            (REPO / b["journal"], b["journal"]),
        ]
        pairs += [(REPO / rel, rel) for rel in b["code_sha256_map"]]
        for src, rel in pairs:
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())  # 写目标仅在 fixture 根内
        return root

    def setUp(self):
        self.cf = CountingFactory()
        self._patch = unittest.mock.patch.object(Q, "REPO", self._mirror())
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        import shutil

        shutil.rmtree(self.FIXTURE, ignore_errors=True)  # 仅删 fixture 根

    def refuse(self, code, **kw):
        with self.assertRaises(Q.M19QueryRefused) as ei:
            Q.query_m19(**kw, connect_fn=self.cf)
        self.assertEqual(ei.exception.code, code)
        self.assertEqual(self.cf.calls, 0)

    def test_mirror_passes_guards_to_connection_layer(self):
        # 字节副本全链通过 → 到达连接层（计数工厂恰 1 次）
        with self.assertRaises(AssertionError):
            Q.query_m19(measure="theme_share", start="2017-06-01", end="2017-07-01", connect_fn=self.cf)
        self.assertEqual(self.cf.calls, 1)

    def test_rules_sha_mismatch_isolated(self):
        b = Q.load_verified_binding()
        rp = Path(Q.REPO) / b["classification_source"]["rules_path"]
        rp.write_bytes(rp.read_bytes() + b"\n")  # 篡改 fixture 副本（非真件）
        self.refuse("rules_sha_mismatch", measure="theme_share", start="2017-06-01", end="2017-07-01")

    def _journal(self) -> Path:
        b = Q.load_verified_binding()
        return Path(Q.REPO) / b["journal"]

    def test_journal_legit_suffix_refused(self):
        j = self._journal()
        j.write_bytes(j.read_bytes() + b'{"ts":"x","run_id":"0b5eedc0ffee","event":"extra"}\n')
        self.refuse("journal_sha_mismatch", measure="coverage", start="2017-06-01", end="2017-07-01")

    def test_journal_garbage_suffix_refused(self):
        j = self._journal()
        j.write_bytes(j.read_bytes() + b"\x00\x01garbage-not-jsonl")
        self.refuse("journal_sha_mismatch", measure="coverage", start="2017-06-01", end="2017-07-01")

    def test_journal_truncated_refused(self):
        j = self._journal()
        data = j.read_bytes()
        j.write_bytes(data[: len(data) - 40])
        self.refuse("journal_sha_mismatch", measure="coverage", start="2017-06-01", end="2017-07-01")

    def test_journal_tampered_same_length_refused(self):
        j = self._journal()
        data = bytearray(j.read_bytes())
        mid = len(data) // 2
        data[mid] = data[mid] ^ 0x01  # 同长度单字节翻转
        j.write_bytes(bytes(data))
        self.refuse("journal_sha_mismatch", measure="coverage", start="2017-06-01", end="2017-07-01")


class SyntheticSqlite:
    """sqlite 合成库：dwd_fact_review（资格列）+ 事实表（固定绑定元组行）。"""

    def __init__(self, review_rows, fact_rows):
        self.conn = sqlite3.connect(":memory:")
        c = self.conn.cursor()
        c.execute(
            "CREATE TABLE dwd_fact_review (review_key TEXT, score_valid INT, "
            "review_comment_message TEXT, review_creation_date TEXT)"
        )
        c.executemany("INSERT INTO dwd_fact_review VALUES (?,?,?,?)", review_rows)
        b = Q.load_verified_binding()
        mt, cs, par = b["materialized_target"], b["classification_source"], b["parent"]
        c.execute(
            "CREATE TABLE fact (review_key TEXT, theme TEXT, source TEXT, "
            "rules_version TEXT, rules_sha256 TEXT, build_run_id TEXT, "
            "upstream_data_version TEXT, upstream_manifest_sha256 TEXT, valid INT)"
        )
        for rk, th in fact_rows:
            c.execute(
                "INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,1)",
                (
                    rk,
                    th,
                    "rules_v2",
                    cs["rules_version"],
                    cs["rules_sha256"],
                    mt["run_id"],
                    par["data_version"],
                    par["manifest_sha256"],
                ),
            )
        self.conn.commit()

    def cursor(self):
        return self.conn.cursor()

    def close(self):
        self.conn.close()


def synth_factory(review_rows, fact_rows):
    db = SyntheticSqlite(review_rows, fact_rows)
    return lambda: _ConnWrap(db)


class _ConnWrap:
    def __init__(self, db):
        self._db = db

    def cursor(self):
        return _CurWrap(self._db.cursor())

    def close(self):
        self._db.close()


class _CurWrap:
    def __init__(self, cur):
        self._cur = cur

    def execute(self, sql, params=None):
        # sqlite 兼容替换（仅合成层）：反引号/CAST/全限定名→本地表名
        b = Q.load_verified_binding()
        mt, par = b["materialized_target"], b["parent"]
        fact_q = f"{mt['derived_db']}.{mt['table']}"
        parent_q = f"{par['db']}.dwd_fact_review"
        s = sql.replace("`", "")
        s = s.replace(fact_q, "fact").replace(parent_q, "dwd_fact_review")
        s = s.replace("CAST(COUNT(DISTINCT n.review_key) AS DOUBLE)", "CAST(COUNT(DISTINCT n.review_key) AS REAL)")
        s = s.replace("CAST((SELECT COUNT(*) FROM t_c) AS DOUBLE)", "CAST((SELECT COUNT(*) FROM t_c) AS REAL)")
        s = s.replace("CAST(COUNT(DISTINCT c.review_key) AS DOUBLE)", "CAST(COUNT(DISTINCT c.review_key) AS REAL)")
        s = s.replace(" AS CHAR)", " AS TEXT)")
        self._cur.execute(s)

    @property
    def description(self):
        return self._cur.description

    def fetchall(self):
        return self._cur.fetchall()


R = [
    ("R1", 1, "produto com defeito", "2017-06-05"),
    ("R2", 1, "entrega atrasada", "2017-06-12"),
    ("R3", 1, "produto excelente", "2017-06-20"),
    ("R4", 1, "fora da janela", "2019-06-01"),
    ("R5", 0, "score invalido", "2017-06-08"),
    ("R6", 1, "   ", "2017-06-09"),
]
FACTS = [("R1", "atraso_entrega"), ("R1", "produto_defeituoso"), ("R2", "atraso_entrega")]


class TestSyntheticSemantics(unittest.TestCase):
    """合成 fixture（非金标）：S1/S3 数学形状与空约定。"""

    def setUp(self):
        self.cf = synth_factory(R, FACTS)

    def test_share_scalar_multilabel(self):
        out = Q.query_m19("theme_share", "2017-06-01", "2017-07-01", "scalar", connect_fn=self.cf)
        rows = {r["theme"]: r for r in out["rows"]}
        self.assertEqual(rows["atraso_entrega"]["numerator"], 2)
        self.assertEqual(rows["atraso_entrega"]["denominator"], 2)  # R1,R2 已分类
        self.assertAlmostEqual(rows["atraso_entrega"]["ratio"], 1.0)
        self.assertEqual(rows["produto_defeituoso"]["numerator"], 1)
        self.assertAlmostEqual(rows["produto_defeituoso"]["ratio"], 0.5)
        total = sum(r["ratio"] for r in out["rows"])
        self.assertAlmostEqual(total, 1.5)  # 多标签和>100%

    def test_share_theme_filter_not_shrink_denominator(self):
        out = Q.query_m19(
            "theme_share", "2017-06-01", "2017-07-01", "scalar", theme="produto_defeituoso", connect_fn=self.cf
        )
        self.assertEqual(len(out["rows"]), 1)
        self.assertEqual(out["rows"][0]["denominator"], 2)  # 分母不被 theme 缩小

    def test_coverage_scalar(self):
        out = Q.query_m19("coverage", "2017-06-01", "2017-07-01", "scalar", connect_fn=self.cf)
        cov = out["coverage"]
        self.assertEqual(cov["labelled"], 2)
        self.assertEqual(cov["eligible"], 3)  # R1,R2,R3（R4 窗外/R5 score/R6 空白排除）
        self.assertAlmostEqual(cov["coverage"], 2 / 3)

    def test_empty_window_coverage_null(self):
        out = Q.query_m19("coverage", "2020-01-01", "2020-02-01", "scalar", connect_fn=self.cf)
        self.assertEqual(out["coverage"]["eligible"], 0)
        self.assertIsNone(out["coverage"]["coverage"])  # 零分母→NULL

    def test_labelled_zero_coverage_point_zero(self):
        cf = synth_factory(R, [])  # 无分类
        out = Q.query_m19("coverage", "2017-06-01", "2017-07-01", "scalar", connect_fn=cf)
        self.assertEqual(out["coverage"]["eligible"], 3)
        self.assertEqual(out["coverage"]["labelled"], 0)
        self.assertEqual(out["coverage"]["coverage"], 0.0)  # 非 NULL
        out2 = Q.query_m19("theme_share", "2017-06-01", "2017-07-01", "scalar", connect_fn=synth_factory(R, []))
        self.assertEqual(out2["rows"], [])  # share 分母 0→零行

    def test_lineage_mismatch_fail_closed(self):
        b = Q.load_verified_binding()
        cs, mt, par = b["classification_source"], b["materialized_target"], b["parent"]
        bad = [("R1", "a"), ("R9", "badrun_row")]
        db = sqlite3.connect(":memory:")
        c = db.cursor()
        c.execute(
            "CREATE TABLE dwd_fact_review (review_key TEXT, score_valid INT, "
            "review_comment_message TEXT, review_creation_date TEXT)"
        )
        c.executemany("INSERT INTO dwd_fact_review VALUES (?,?,?,?)", R)
        c.execute(
            "CREATE TABLE fact (review_key TEXT, theme TEXT, source TEXT, "
            "rules_version TEXT, rules_sha256 TEXT, build_run_id TEXT, "
            "upstream_data_version TEXT, upstream_manifest_sha256 TEXT, valid INT)"
        )
        c.execute(
            "INSERT INTO fact VALUES (?,?,?,?,?,?,?,?,1)",
            (
                "R1",
                "a",
                "rules_v2",
                cs["rules_version"],
                cs["rules_sha256"],
                mt["run_id"],
                par["data_version"],
                par["manifest_sha256"],
            ),
        )
        c.execute("INSERT INTO fact VALUES ('R9','x','rules_v2','rv','0','BADRUN','0','0',1)")
        db.commit()

        class W:
            def cursor(self):
                return _CurWrap(c)

            def close(self):
                db.close()

        with self.assertRaises(Q.M19QueryRefused) as ei:
            Q.query_m19("theme_share", "2017-06-01", "2017-07-01", "scalar", connect_fn=lambda: W())
        self.assertEqual(ei.exception.code, "lineage_mismatch")

    def test_provenance_shape(self):
        out = Q.query_m19("theme_share", "2017-06-01", "2017-07-01", "scalar", connect_fn=self.cf)
        p = out["provenance"]
        for k in (
            "binding_sha256",
            "rules_sha256",
            "run_id",
            "fact_table",
            "parent_data_version",
            "parent_manifest_sha256",
            "sql",
            "sql_sha256",
            "grain",
            "window",
            "filters",
            "unit",
            "empty_conventions",
            "statement",
        ):
            self.assertIn(k, p)
        self.assertIn("非人工 gold", p["statement"])
        self.assertTrue(out["rows"][0].get("result_index") == 0)


if __name__ == "__main__":
    unittest.main()
