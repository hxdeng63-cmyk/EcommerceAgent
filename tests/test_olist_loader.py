"""Exercise loader publication and failure recovery without a database."""

import contextlib
import copy
import importlib.util
import io
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("olist_loader", ROOT / "big_data/load_olist_to_mysql.py")
loader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(loader)

NAMES = ("olist_order_items", "olist_products", "olist_category_translation")
TABLES = {name: (f"{name}.csv", f"CREATE TABLE {name} (\n id INT NOT NULL,\n PRIMARY KEY (id)\n)") for name in NAMES}


class FakeCursor:
    def __init__(self, connection):
        self.connection = connection
        self.result = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        conn = self.connection
        conn.events.append(("execute", sql, params))
        normalized = sql.strip().upper()
        if normalized.startswith("CREATE TABLE"):
            name = re.search(r"CREATE TABLE `([^`]+)`", sql, re.IGNORECASE).group(1)
            if name in conn.tables:
                raise loader.Error("table already exists")
            conn.tables[name] = []
        elif normalized.startswith("SELECT COUNT(*)"):
            name = re.search(r"FROM `([^`]+)`", sql).group(1)
            count = len(conn.tables[name])
            if conn.bad_count_for and name.endswith(conn.bad_count_for):
                count += 1
            self.result = [(count,)]
        elif "INFORMATION_SCHEMA.TABLES" in normalized:
            self.result = [(name,) for name in params[1:] if name in conn.tables]
        elif normalized.startswith("SELECT"):
            if conn.fail_smoke:
                raise loader.Error("smoke query failed")
            self.result = []
        elif normalized.startswith("RENAME TABLE"):
            if conn.fail_rename:
                raise loader.Error("rename failed")
            pairs = re.findall(r"`([^`]+)` TO `([^`]+)`", sql)
            renamed = dict(conn.tables)
            for source, target in pairs:
                if source not in renamed or target in renamed:
                    raise loader.Error("invalid rename")
                renamed[target] = renamed.pop(source)
            conn.tables = renamed
        elif normalized.startswith("DROP TABLE"):
            name = re.search(r"`([^`]+)`", sql).group(1)
            conn.tables.pop(name, None)
        else:
            raise AssertionError(f"Unexpected SQL: {sql}")

    def executemany(self, sql, rows):
        conn = self.connection
        conn.events.append(("executemany", sql, copy.deepcopy(rows)))
        name = re.search(r"INSERT INTO `([^`]+)`", sql).group(1)
        if conn.fail_insert_for and name.endswith(conn.fail_insert_for):
            raise loader.Error("insert failed")
        conn.tables[name].extend(rows)

    def fetchone(self):
        return self.result[0]

    def fetchall(self):
        return self.result


class FakeConnection:
    def __init__(self):
        self.originals = {name: [(f"old_{name}",)] for name in NAMES}
        self.originals["orders"] = [("demo",)]
        self.tables = copy.deepcopy(self.originals)
        self.events = []
        self.fail_insert_for = None
        self.bad_count_for = None
        self.fail_smoke = False
        self.fail_rename = False
        self.fail_rollback = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.events.append(("commit",))

    def rollback(self):
        self.events.append(("rollback",))
        if self.fail_rollback:
            raise loader.Error("rollback unavailable")


class LoaderPublicationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.csv_dir = Path(self.temporary.name)
        for name in NAMES:
            (self.csv_dir / f"{name}.csv").write_text("id\n1\n", encoding="utf-8")
        self.connection = FakeConnection()
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.addCleanup(self.temporary.cleanup)
        self.stack.enter_context(patch.object(loader, "TABLES", TABLES))
        self.stack.enter_context(patch.object(loader, "CSV_DIR", self.csv_dir))
        self.stack.enter_context(patch.object(loader, "get_db_config", return_value={"database": "deep_search"}))
        self.connect = self.stack.enter_context(patch.object(loader, "connect", return_value=self.connection))
        self.stack.enter_context(
            patch.object(loader.uuid, "uuid4", return_value=SimpleNamespace(hex="123456abcdef000000"))
        )
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def assert_originals_preserved(self):
        self.assertEqual(self.connection.tables, self.connection.originals)
        for event in self.connection.events:
            if event[0] == "execute" and event[1].strip().upper().startswith("DROP"):
                self.assertIn("`_olist_stage_123456abcdef_", event[1])

    def test_missing_source_does_not_connect_or_change_tables(self):
        (self.csv_dir / f"{NAMES[1]}.csv").unlink()
        with self.assertRaises(FileNotFoundError):
            loader.main()
        self.connect.assert_not_called()
        self.assert_originals_preserved()

    def test_malformed_source_does_not_connect_or_change_tables(self):
        (self.csv_dir / f"{NAMES[1]}.csv").write_text("id\n1,2\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            loader.main()
        self.connect.assert_not_called()
        self.assert_originals_preserved()

    def test_empty_source_does_not_replace_existing_data(self):
        (self.csv_dir / f"{NAMES[1]}.csv").write_text("id\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            loader.main()
        self.connect.assert_not_called()
        self.assert_originals_preserved()

    def test_insert_failure_cleans_staging_and_preserves_all_originals(self):
        self.connection.fail_insert_for = NAMES[1]
        with self.assertRaises(loader.Error):
            loader.main()
        self.assert_originals_preserved()
        self.assertFalse(
            any(event[0] == "execute" and event[1].startswith("RENAME") for event in self.connection.events)
        )

    def test_loading_parse_failure_cleans_previously_loaded_staging(self):
        with patch.object(loader, "rows_from_csv", side_effect=[(["id"], [("1",)]), ValueError("parse failed")]):
            with self.assertRaisesRegex(ValueError, "parse failed"):
                loader.main()
        self.assert_originals_preserved()

    def test_rollback_failure_still_cleans_staging_without_masking_insert_error(self):
        self.connection.fail_insert_for = NAMES[1]
        self.connection.fail_rollback = True
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(loader.Error, "insert failed"):
                loader.main()
        self.assert_originals_preserved()

    def test_count_mismatch_does_not_publish(self):
        self.connection.bad_count_for = NAMES[1]
        with self.assertRaises(ValueError):
            loader.main()
        self.assert_originals_preserved()

    def test_smoke_failure_does_not_publish(self):
        self.connection.fail_smoke = True
        with self.assertRaises(loader.Error):
            loader.main()
        self.assert_originals_preserved()

    def test_rename_failure_preserves_originals_and_demo_table(self):
        self.connection.fail_rename = True
        with self.assertRaises(loader.Error):
            loader.main()
        self.assert_originals_preserved()

    def test_success_publishes_once_after_all_validation_and_retains_backups(self):
        self.assertEqual(loader.main(), 0)
        statements = [event[1] for event in self.connection.events if event[0] == "execute"]
        renames = [sql for sql in statements if sql.startswith("RENAME TABLE")]
        self.assertEqual(len(renames), 1)
        self.assertEqual(statements[-1], renames[0])
        self.assertEqual(sum(sql.startswith("SELECT COUNT(*)") for sql in statements), len(NAMES))
        self.assertFalse(any(sql.startswith("DROP TABLE") for sql in statements))
        self.assertIn("`orders` TO `demo_orders_backup`", renames[0])
        for name in NAMES:
            self.assertEqual(self.connection.tables[name], [("1",)])
            self.assertEqual(
                self.connection.tables[f"_olist_backup_123456abcdef_{name}"], self.connection.originals[name]
            )
        self.assertEqual(self.connection.tables["demo_orders_backup"], [("demo",)])
        self.assertFalse(any(name.startswith("_olist_stage_") for name in self.connection.tables))


if __name__ == "__main__":
    unittest.main()
