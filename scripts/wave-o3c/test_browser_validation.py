"""Pure regression tests for browser evidence guards; never start a browser/DB."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from browser_validation import (
    contained,
    junit_counts,
    load_passing_proof,
    validate_summary,
)


def valid_summary():
    return {
        "passed": True,
        "errors": [],
        "console_errors": [],
        "steps": [{"status": 201}],
        "api_responses": [{"status": 200}],
        "visited_views": [
            {"mode": mode} for mode in ("ADMIN", "completion", "commissioning")
        ],
        "observed": {
            key: index + 1
            for index, key in enumerate(
                (
                    "system",
                    "completion_package",
                    "mc",
                    "rfc",
                    "rfsu",
                    "turnover_package",
                    "dossier",
                    "turnover_acceptance",
                )
            )
        },
    }


class BrowserEvidenceGuards(unittest.TestCase):
    def test_full_observed_summary_can_pass(self):
        self.assertTrue(validate_summary(valid_summary()))

    def test_absent_or_failed_summary_cannot_pass(self):
        self.assertFalse(validate_summary({}))
        summary = valid_summary()
        summary["passed"] = False
        self.assertFalse(validate_summary(summary))

    def test_http_error_cannot_pass_even_if_script_marked_passed(self):
        for kind in ("steps", "api_responses"):
            summary = valid_summary()
            summary[kind].append({"status": 409})
            self.assertFalse(validate_summary(summary))

    def test_js_or_console_error_cannot_pass(self):
        for kind in ("errors", "console_errors"):
            summary = valid_summary()
            summary[kind].append("Observed JS failure")
            self.assertFalse(validate_summary(summary))

    def test_admin_and_both_user_modes_required(self):
        for mode in ("ADMIN", "completion", "commissioning"):
            summary = valid_summary()
            summary["visited_views"] = [
                row for row in summary["visited_views"] if row["mode"] != mode
            ]
            self.assertFalse(validate_summary(summary))

    def test_certificate_ids_must_be_actual_positive_integers(self):
        for invalid in (None, False, True, 0, -1, "12"):
            summary = valid_summary()
            summary["observed"]["mc"] = invalid
            self.assertFalse(validate_summary(summary))

    def test_evidence_cannot_escape_qa_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            self.assertEqual(
                contained(directory / "proof.json", directory), directory / "proof.json"
            )
            with self.assertRaises(ValueError):
                contained(directory / ".." / "proof.json", directory)

    def test_junit_reads_actual_outcomes_not_process_exit_alone(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "junit.xml"
            self.assertEqual(junit_counts(path)["tests"], 0)
            path.write_text(
                '<testsuites><testsuite tests="2" failures="1" errors="0" skipped="1"/></testsuites>',
                encoding="utf-8",
            )
            self.assertEqual(
                junit_counts(path),
                {"tests": 2, "failures": 1, "errors": 0, "skipped": 1},
            )

    def test_stable_pg_proof_requires_actual_isolated_postgres_suite(self):
        proof = {
            "status": "PASS",
            "source_unchanged": True,
            "source_sha256": {"source.py": "123"},
            "suite": "postgres",
            "database": "o3c@127.0.0.1:5569/o3c",
            "ordinary_database_used": False,
            "counts": {"tests": 17, "failures": 0, "errors": 0, "skipped": 0},
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "proof.json"
            path.write_text(json.dumps(proof), encoding="utf-8")
            self.assertEqual(
                load_passing_proof(path, "backend", proof["source_sha256"]), proof
            )
            for key, value in (
                ("suite", "policy"),
                ("database", "ordinary"),
                ("ordinary_database_used", True),
                ("source_unchanged", False),
            ):
                invalid = copy.deepcopy(proof)
                invalid[key] = value
                path.write_text(json.dumps(invalid), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_passing_proof(path, "backend", proof["source_sha256"])
            path.write_text(json.dumps(proof), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_passing_proof(path, "backend", {"source.py": "changed"})


if __name__ == "__main__":
    unittest.main()
