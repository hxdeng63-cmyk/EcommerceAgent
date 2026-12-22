"""Execute query-limit regressions without importing LLM or database services."""

import ast
import sqlite3
import unittest
from pathlib import Path


def load_limit_helper():
    source = Path(__file__).resolve().parents[1] / "tools" / "db_tools.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    helpers = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in {"_sql_tokens", "_with_default_limit"}
    ]
    namespace = {}
    exec(compile(ast.Module(body=helpers, type_ignores=[]), str(source), "exec"), namespace)
    return namespace["_with_default_limit"]


class DefaultQueryLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.limit_query = staticmethod(load_limit_helper())

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE orders (order_id INTEGER)")
        self.db.executemany("INSERT INTO orders VALUES (?)", ((i,) for i in range(300)))

    def tearDown(self):
        self.db.close()

    def test_unlimited_queries_return_at_most_200_rows(self):
        queries = [
            "SELECT * FROM orders",
            "SELECT 'limit 1' AS marker, order_id FROM orders",
            "SELECT 'it''s LIMIT 1' AS marker, order_id FROM orders",
            "/* read-only LIMIT 1 */ SELECT * FROM orders",
            "-- LIMIT 1\nSELECT * FROM orders",
            "SELECT * FROM orders -- LIMIT 1",
            "SELECT * FROM orders; -- terminal comment",
            "SELECT * FROM orders /* trailing LIMIT 1 */;",
            "SELECT * FROM orders WHERE order_id IN (SELECT order_id FROM orders LIMIT 300)",
            "WITH picked AS (SELECT * FROM orders LIMIT 300) SELECT * FROM picked",
            "WITH RECURSIVE numbers(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM numbers WHERE n<300) SELECT n FROM numbers",
            "SELECT * FROM orders UNION ALL SELECT * FROM orders",
            "SELECT `limit` FROM (SELECT order_id AS `limit` FROM orders)",
        ]
        for query in queries:
            with self.subTest(query=query):
                self.assertEqual(len(self.db.execute(self.limit_query(query)).fetchall()), 200)

    def test_explicit_outer_limits_preserve_query_and_semantics(self):
        queries = [
            ("SELECT * FROM orders LIMIT 7", 7),
            ("/* header */ SELECT * FROM orders LIMIT 7; -- tail", 7),
            ("SELECT * FROM orders LIMIT 250", 250),
            ("SELECT * FROM orders LIMIT 7 OFFSET 2", 7),
            ("WITH picked AS (SELECT * FROM orders LIMIT 300) SELECT * FROM picked LIMIT 7", 7),
            ("SELECT * FROM orders UNION ALL SELECT * FROM orders LIMIT 7", 7),
        ]
        for query, expected in queries:
            with self.subTest(query=query):
                self.assertEqual(self.limit_query(query), query)
                self.assertEqual(len(self.db.execute(self.limit_query(query)).fetchall()), expected)

    def test_mysql_quoted_text_comments_and_parenthesized_expressions(self):
        for query in [
            "# LIMIT 1\nSELECT * FROM orders",
            "SELECT 'escaped\\' LIMIT 1' FROM orders",
            "(SELECT * FROM orders) UNION ALL (SELECT * FROM orders)",
        ]:
            with self.subTest(query=query):
                self.assertTrue(self.limit_query(query).endswith("LIMIT 200"))
        query = "(SELECT * FROM orders LIMIT 7)"
        self.assertEqual(self.limit_query(query), query)

    def test_non_select_statements_are_unchanged(self):
        for query in ["SHOW TABLES", "UPDATE orders SET order_id=1", "WITH picked AS (SELECT 1) DELETE FROM orders"]:
            with self.subTest(query=query):
                self.assertEqual(self.limit_query(query), query)

    def test_default_limit_keeps_outer_order_and_query_shape(self):
        query = "SELECT a.order_id, b.order_id FROM orders a JOIN orders b USING (order_id) ORDER BY a.order_id DESC"
        limited = self.limit_query(query)
        self.assertTrue(limited.startswith(query))
        rows = self.db.execute(limited).fetchall()
        self.assertEqual(len(rows), 200)
        self.assertEqual(rows[0], (299, 299))


if __name__ == "__main__":
    unittest.main()
