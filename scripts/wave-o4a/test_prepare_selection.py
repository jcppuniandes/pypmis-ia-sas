"""Pure selector/normalization tests; no SQL, browser or final artifacts."""

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import prepare_selection as selection


class PrepareSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="o4a-selection-unit-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.qa = self.root / "qa"
        self.qa.mkdir()
        for name, value in (("ROOT", self.root), ("QA", self.qa)):
            guard = patch.object(selection, name, value)
            guard.start()
            self.addCleanup(guard.stop)

    def test_case_observations_preserve_a_recorded_failure(self):
        path = self.qa / "junit.xml"
        path.write_text('<testsuite><testcase classname="tests.test_example" name="test_rule[a]"/>'
                        '<testcase classname="tests.test_example" name="test_rule[b]"><failure/></testcase></testsuite>',
                        encoding="utf-8")
        selector = "backend/tests/test_example.py::test_rule"
        result = selection.observe_tests([path], [selector])[selector]
        self.assertFalse(result["passed"])
        self.assertEqual(result["observations"][0]["matched_cases"], 2)
        self.assertEqual(result["observations"][0]["failures"], 1)

    def test_missing_case_does_not_inherit_suite_success(self):
        path = self.qa / "junit.xml"
        path.write_text('<testsuite tests="10" failures="0"><testcase classname="other" name="test_other"/></testsuite>',
                        encoding="utf-8")
        result = selection.observe_tests([path], ["backend/tests/test_example.py::test_missing"])
        self.assertFalse(result["backend/tests/test_example.py::test_missing"]["passed"])

    def test_frontend_requires_matching_file_and_exact_case(self):
        case = {"file": "frontend/src/unit.test.tsx", "name": "uses a real contract"}
        unit = {"testResults": [{"name": str(self.root / case["file"]),
                                 "assertionResults": [{"title": case["name"], "status": "passed"}]}]}
        self.assertTrue(selection.observe_frontend(unit, [case])[case["name"]]["passed"])
        unit["testResults"][0]["name"] = str(self.root / "frontend/src/unrelated.test.tsx")
        self.assertFalse(selection.observe_frontend(unit, [case])[case["name"]]["passed"])

    def performance(self):
        reads = []
        for query in selection.ec.PERFORMANCE:
            reads.append({"name": query.replace("_", " ").title(), "median_ms": 2.0, "no_sla_declared": True,
                          "samples": [{"status": 200, "dml_count": 0, "elapsed_ms": value,
                                       "response_bytes": 100 + index, "sql_count": 20 + index,
                                       "sql_elapsed_ms": value / 2} for index, value in enumerate((1.0, 2.0, 3.0))]})
        origin = self.qa / "lifecycle.json"
        document = {"performance_reads": reads}
        origin.write_text(json.dumps(document), encoding="utf-8")
        return document, origin

    def test_performance_is_derived_from_each_actual_sample(self):
        document, origin = self.performance()
        normalized = selection.normalize_performance(document, origin)
        self.assertEqual(normalized["status"], "PASS")
        self.assertIs(normalized["sla_claimed"], False)
        self.assertEqual(normalized["reads"][0]["samples_ms"], [1.0, 2.0, 3.0])
        self.assertEqual(normalized["reads"][0]["response_bytes"], [100, 101, 102])
        self.assertEqual(normalized["reads"][0]["sql_statements"], [20, 21, 22])
        self.assertEqual(normalized["reads"][0]["median_ms"], 2.0)

    def test_missing_samples_or_dml_or_sla_claim_prevents_performance_pass(self):
        document, origin = self.performance()
        variants = []
        broken = copy.deepcopy(document)
        broken["performance_reads"][0]["samples"].pop()
        variants.append(broken)
        broken = copy.deepcopy(document)
        broken["performance_reads"][0]["samples"][0]["dml_count"] = 1
        variants.append(broken)
        broken = copy.deepcopy(document)
        broken["performance_reads"][0]["no_sla_declared"] = False
        variants.append(broken)
        for value in variants:
            self.assertNotEqual(selection.normalize_performance(value, origin)["status"], "PASS")

    def test_manual_inspection_requires_explicit_approval_and_note(self):
        name = "inspection:canonical_asset_authority"
        checks = selection.observed_checks({}, {}, {}, {}, {}, {}, {})
        self.assertNotIn(name, checks)
        checks = selection.observed_checks({}, {}, {}, {}, {}, {}, {"checks": {name: {"approved": True}}})
        self.assertFalse(checks[name]["passed"])
        checks = selection.observed_checks({}, {}, {}, {}, {}, {}, {"checks": {name: {"approved": True, "note": "Reviewed the identity/version authority"}}})
        self.assertTrue(checks[name]["passed"])

    def test_manual_review_cannot_promote_a_failed_observed_guard(self):
        checks = selection.observed_checks({}, {}, {}, {}, {}, {}, {
            "checks": {"boundaries:get_no_writes": {"approved": True, "note": "Do not override actual missing evidence"}}})
        self.assertFalse(checks["boundaries:get_no_writes"]["passed"])

    def test_contract_fail_closed_does_not_assert_native_acceptance(self):
        proof = {"negative_cases": [{"case": "contract_acceptance_authority_unavailable", "status": 422,
                                      "code": "ASSET_NATIVE_CONTRACT_ACCEPTANCE_AUTHORITY_UNAVAILABLE"}]}
        result = selection.observed_checks(proof, {}, {}, {}, {}, {}, {})
        entry = result["targeted:contract_acceptance_unsupported_422"]
        self.assertTrue(entry["passed"])
        self.assertIn("not a successful native integration", entry["detail"])

    def test_existing_cut_cannot_be_replaced(self):
        (self.qa / "existing").mkdir()
        with self.assertRaises(FileExistsError):
            selection.prepare(SimpleNamespace(cut="existing"))

    def test_path_escape_rejected(self):
        outside = self.root / "outside.json"
        outside.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            selection.bounded(outside)

    def test_driver_writes_only_a_fresh_pending_selection_when_proofs_are_incomplete(self):
        def write(relative, data):
            path = self.qa / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")

        failed = {"status": "FAIL", "counts": {"tests": 1, "failures": 1, "errors": 0, "skipped": 0},
                  "source_unchanged": False, "exit_code": 1, "source_sha256": {}}
        for name in ("postgres", "policy", "regression"):
            write(f"{name}/result.json", failed)
            (self.qa / name / "junit.xml").write_text('<testsuite><testcase classname="unrelated" name="test_nope"><failure/></testcase></testsuite>', encoding="utf-8")
        write("postgres/lifecycle-evidence.json", {})
        write("frontend/result.json", {"status": "PASS"})
        write("frontend/unit.json", {"testResults": []})
        write("browser/result.json", {"status": "FAIL", "checks": [], "artifacts": []})
        write("review.json", {"date": "28 de noviembre de 2026", "checks": {}, "rows": {}})
        for name, path in selection.DEFAULTS.items():
            data = {"tables": [], "routes": []} if name == "inventory" else {}
            write(path, data)
        minimal = [{"id": 1, "policy_tests": [], "postgres_tests": [], "frontend_cases": [],
                    "required_checks": ["inspection:missing"], "required_gates": ["postgres"],
                    "implementation": ["source.py"], "scope_note": "", "classification": "SOURCE_ONLY"}]
        args = SimpleNamespace(cut="new-selection", postgres_cut="postgres", policy_cut="policy", regression_cut="regression",
                               frontend_cut="frontend", browser_proof="browser", review_json="review.json")
        with patch.object(selection.cc, "catalog", return_value=minimal), patch.object(selection.ec, "ROOT", self.root), \
                patch.object(selection.ec, "QA", self.qa), redirect_stdout(io.StringIO()):
            context = selection.prepare(args)
        self.assertEqual(context["qa"]["postgres"]["status"], "FAIL")
        self.assertEqual(context["release"]["status"], "EN VALIDACIÓN")
        self.assertEqual(context["requirement_validation"]["1"]["status"], "PENDIENTE")
        self.assertEqual({path.name for path in (self.qa / args.cut).iterdir()}, {
            "observations.json", "normalized-performance.json", "defect-review.json", "gate-observations.json",
            "coverage-catalog.json", "manifest.json", "context.json", "review-queue.json"})


if __name__ == "__main__":
    unittest.main()
