"""Synthetic SQL schema reconciliation through the scorer, runner API, and runner CLI."""

import copy
import json
import unittest

from tests.m7.test_m7_runner import (
    cases_of,
    cli,
    dump_exact,
    err_code,
    make_scratch,
    mini_fixture,
    mini_pack_doc,
    runner,
    sql_doc,
)

COLUMNS = [
    {"name": "ym", "type": "DATE"},
    {"name": "revenue", "type": "DECIMAL"},
    {"name": "orders", "type": "BIGINT"},
]


class TypedEmptySqlTests(unittest.TestCase):
    def setUp(self):
        self.scratch = make_scratch(self.addCleanup)

    def test_core_checks_explicit_schemas_and_validates_declared_contracts(self):
        spec = {
            "doris_rows": [],
            "mysql_rows": [],
            "doris_columns": COLUMNS,
            "mysql_columns": COLUMNS,
            "decimal_columns": ["revenue"],
            "sort_contract": [["ym", "asc"]],
        }
        report = runner.m7.equivalence_report(spec)
        self.assertTrue(report["equivalent"])
        self.assertEqual(report["columns"], ["orders", "revenue", "ym"])
        self.assertEqual((report["row_count_doris"], report["row_count_mysql"]), (0, 0))
        self.assertEqual(report["ordering"]["satisfied"], {"doris": True, "mysql": True})

        wrong_type = [COLUMNS[0] | {"type": "DATETIME"}, *COLUMNS[1:]]
        for changes, reason in (
            ({"mysql_columns": wrong_type}, "COLUMN_SCHEMA_MISMATCH"),
            ({"mysql_columns": list(reversed(COLUMNS))}, "COLUMN_SCHEMA_MISMATCH"),
            ({"doris_columns": None}, "BAD_COLUMN_SCHEMA"),
            ({"mysql_columns": COLUMNS + [COLUMNS[0] | {"name": "YM"}]}, "BAD_COLUMN_SCHEMA"),
            ({"mysql_columns": [{"name": "ym", "type": "invalid"}]}, "BAD_COLUMN_SCHEMA"),
            ({"decimal_columns": ["ym"]}, "BAD_DECIMAL_COLUMNS"),
            ({"decimal_columns": ["undefinedcol"]}, "BAD_DECIMAL_COLUMNS"),
            ({"decimal_columns": {}}, "BAD_DECIMAL_COLUMNS"),
            ({"sort_contract": [["undefinedcol", "asc"]]}, "BAD_SORT_CONTRACT"),
            ({"doris_truncated": True}, "INCOMPLETE_SQL_RESULT"),
        ):
            with self.subTest(changes=changes), self.assertRaises(runner.m7.M7Error) as ctx:
                runner.m7.equivalence_report(spec | changes)
            self.assertEqual(ctx.exception.code, reason)

        missing = {k: v for k, v in spec.items() if k != "mysql_columns"}
        with self.assertRaises(runner.m7.M7Error) as ctx:
            runner.m7.equivalence_report(missing)
        self.assertEqual(ctx.exception.code, "MISSING_COLUMN_SCHEMA")

        legacy = {"doris_rows": [], "mysql_rows": [], "decimal_columns": [], "sort_contract": None}
        self.assertTrue(runner.m7.equivalence_report(legacy)["equivalent"])
        with self.assertRaises(runner.m7.M7Error) as ctx:
            runner.m7.equivalence_report({"doris_rows": [{"ym": "2020"}], "mysql_rows": [{"other": "2020"}]})
        self.assertEqual(ctx.exception.code, "COLUMN_MISMATCH")
        with self.assertRaises(runner.m7.M7Error) as ctx:
            runner.m7.equivalence_report({"doris_rows": [{"ym": "2020"}], "mysql_rows": [{"ym": "2020", 4: "x"}]})
        self.assertEqual(ctx.exception.code, "BAD_ROW_COLUMNS")
        with self.assertRaises(runner.m7.M7Error) as ctx:
            runner.m7.equivalence_report(
                {"doris_rows": [{"ym": "2020"}], "mysql_rows": [{"ym": "2020"}], "mysql_columns": COLUMNS}
            )
        self.assertEqual(ctx.exception.code, "COLUMN_SCHEMA_MISMATCH")
        self.assertTrue(
            runner.m7.equivalence_report(
                {"doris_rows": [{"ym": "2020"}], "mysql_rows": [{"ym": "2020"}], "mysql_columns": COLUMNS[:1]}
            )["equivalent"]
        )

    def test_runner_api_and_cli_keep_all_invalid_results_and_report_the_valid_ones(self):
        good = {
            "status": "ok",
            "rows": [],
            "columns": COLUMNS,
            "sql": ["SELECT ym, revenue, orders FROM v_synthetic"],
            "truncated": False,
        }

        def without(key):
            return {k: v for k, v in good.items() if k != key}

        changed_type = [COLUMNS[0], COLUMNS[1] | {"type": "VARCHAR"}, COLUMNS[2]]
        scenarios = [
            (False, True, good, "PASS", None),
            (True, True, good, "PASS", None),
            (False, True, without("columns"), "ERROR", "MISSING_COLUMN_SCHEMA"),
            (False, False, good, "ERROR", "MISSING_COLUMN_SCHEMA"),
            (True, True, good | {"columns": changed_type}, "FAIL", "COLUMN_SCHEMA_MISMATCH"),
            (False, True, good | {"columns": None}, "ERROR", "BAD_COLUMN_SCHEMA"),
            (False, True, good | {"truncated": True}, "ERROR", "INCOMPLETE_SQL_RESULT"),
            (True, True, good | {"truncated": "false"}, "FAIL", "INCOMPLETE_SQL_RESULT"),
            (False, True, without("rows"), "ERROR", "rows_missing"),
            (False, True, good | {"rows": {}}, "ERROR", "rows_malformed"),
            (False, True, {"status": "error", "error_code": "UNAVAILABLE"}, "ERROR", "UNAVAILABLE"),
            (False, True, good, "PASS", None),
        ]
        questions, responses = [], {}
        for i, (joint, typed, response, _, _) in enumerate(scenarios):
            qid = f"TY-{i:02d}"
            question = sql_doc(qid, "TG-TY", [], ["revenue"], joint=joint)
            spec = question["gold_expected"]["items"][0] if joint else question["gold_expected"]
            spec["sort_contract"] = [["ym", "asc"]]
            if typed:
                spec["expected_columns"] = COLUMNS
            questions.append(question)
            responses[qid] = response

        pack = mini_pack_doc(questions)
        fixture = mini_fixture(responses)
        pack_path = dump_exact(pack, self.scratch / "pack.json")
        fixture_path = dump_exact(fixture, self.scratch / "fixture.json")
        api = runner.run_evaluation(
            runner.validate_pack(pack),
            runner.FakeAdapter(fixture),
            self.scratch / "api",
            False,
            self.scratch / "apifeedback.json",
        )
        code, stdout, stderr = cli(
            "run",
            "--pack",
            pack_path,
            "--adapter",
            "fake",
            "--fake-responses",
            fixture_path,
            "--output-dir",
            self.scratch / "cli",
            "--feedback-out",
            self.scratch / "clifeedback.json",
        )
        self.assertEqual((code, stderr), (0, ""))
        terminal = json.loads(stdout)

        for summary, output in ((api, "api"), (terminal, "cli")):
            self.assertFalse(summary["counts_toward_m7"])
            self.assertEqual((summary["success"]["numerator"], summary["success"]["denominator"]), (3, len(scenarios)))
            self.assertEqual(summary["by_expected_type"]["sql_result_equivalence"]["denominator"], 9)
            self.assertEqual(summary["by_expected_type"]["joint_scored_items"]["denominator"], 3)
            records = cases_of(self.scratch / output)
            self.assertEqual(len(records), len(scenarios))
            self.assertEqual(records["TY-00"]["response"]["columns"], COLUMNS)
            for i, (joint, _, _, expected, reason) in enumerate(scenarios):
                with self.subTest(i=i, output=output):
                    record = records[f"TY-{i:02d}"]
                    self.assertEqual(record["status"], expected)
                    self.assertTrue(record["completed"])
                    if reason:
                        score = record["score"]["items"][0] if joint else record["score"]
                        self.assertEqual(score.get("reason", score.get("error_code")), reason)
            feedback = (self.scratch / f"{output}feedback.json").read_text(encoding="utf-8")
            self.assertEqual(json.loads(feedback), summary["feedback"])
            for value in ("revenue", "DECIMAL", "BIGINT", good["sql"][0]):
                self.assertNotIn(value, feedback)
                self.assertNotIn(value, json.dumps(summary))

    def test_protected_column_values_are_not_released_by_the_real_cli(self):
        for source in ("gold", "adapter"):
            with self.subTest(source=source):
                # Place the collision exclusively in the source under test. Mismatched columns still count as a case.
                collision = [{"name": "markercontext", "type": "DATE"}]
                neutral = [{"name": "ym", "type": "DATE"}]
                question = sql_doc("TY-KX", "TG-TY", [], [])
                question["gold_expected"]["expected_columns"] = collision if source == "gold" else neutral
                response = {
                    "status": "ok",
                    "sql": ["SELECT date_key FROM v_synthetic"],
                    "rows": [],
                    "columns": collision if source == "adapter" else neutral,
                }
                pack, fixture = mini_pack_doc([question]), mini_fixture({"TY-KX": response})
                pack["evaluation_context"]["kb_version"] = "markercontext"
                fixture["evaluation_context"] = copy.deepcopy(pack["evaluation_context"])
                pack_path = dump_exact(pack, self.scratch / f"{source}pack.json")
                fixture_path = dump_exact(fixture, self.scratch / f"{source}fixture.json")
                feedback = self.scratch / f"{source}feedback.json"
                code, stdout, stderr = cli(
                    "run",
                    "--pack",
                    pack_path,
                    "--adapter",
                    "fake",
                    "--fake-responses",
                    fixture_path,
                    "--output-dir",
                    self.scratch / source,
                    "--feedback-out",
                    feedback,
                )
                self.assertEqual((code, stdout), (3, ""))
                self.assertEqual(err_code(stderr)["code"], "FORBIDDEN_CONTENT_LEAK")
                self.assertNotIn("markercontext", stderr)
                self.assertFalse(feedback.exists())

    def test_successful_typed_rows_guard_serialized_feedback_keys(self):
        collision = [{"name": "generated_by", "type": "DATE"}]
        question = sql_doc("TY-GN", "TG-TY", [], [])
        question["gold_expected"]["expected_columns"] = collision
        response = {"sql": ["SELECT day_key FROM v_synthetic"], "rows": [], "columns": collision}
        pack, fixture = mini_pack_doc([question]), mini_fixture({"TY-GN": response})
        feedback = self.scratch / "feedback.json"
        out = self.scratch / "api"

        with self.assertRaises(runner.RunnerError) as ctx:
            runner.run_evaluation(runner.validate_pack(pack), runner.FakeAdapter(fixture), out, False, feedback)
        self.assertEqual(ctx.exception.code, "FORBIDDEN_CONTENT_LEAK")
        self.assertEqual(cases_of(out)["TY-GN"]["status"], "PASS")
        self.assertFalse(feedback.exists())

        pack_path = dump_exact(pack, self.scratch / "pack.json")
        fixture_path = dump_exact(fixture, self.scratch / "fixture.json")
        code, stdout, stderr = cli(
            "run",
            "--pack",
            pack_path,
            "--adapter",
            "fake",
            "--fake-responses",
            fixture_path,
            "--output-dir",
            self.scratch / "cli",
            "--feedback-out",
            feedback,
        )
        self.assertEqual((code, stdout), (3, ""))
        self.assertEqual(err_code(stderr)["code"], "FORBIDDEN_CONTENT_LEAK")
        self.assertNotIn("generated_by", stderr)
        self.assertFalse(feedback.exists())

    def test_cli_refuses_before_feedback_when_only_the_fixture_has_protected_schema_tokens(self):
        question = sql_doc("TY-XZ", "TG-TY", [], [])
        observed = {"sql": ["SELECT day_key FROM v_synthetic"], "rows": []}
        fixture_only = {"status": "unavailable", "columns": [{"name": "generated_by", "type": "DATE"}]}
        pack = dump_exact(mini_pack_doc([question]), self.scratch / "pack.json")
        fixture = dump_exact(mini_fixture({"TY-XZ": observed, "TY-NZ": fixture_only}), self.scratch / "fixture.json")
        feedback = self.scratch / "feedback.json"
        code, stdout, stderr = cli(
            "run",
            "--pack",
            pack,
            "--adapter",
            "fake",
            "--fake-responses",
            fixture,
            "--output-dir",
            self.scratch / "cli",
            "--feedback-out",
            feedback,
        )
        self.assertEqual((code, stdout), (3, ""))
        self.assertEqual(err_code(stderr)["code"], "FORBIDDEN_CONTENT_LEAK")
        self.assertFalse(feedback.exists())
