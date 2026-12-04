"""Source-only unit checks for conservative O4A evidence selection; no database."""

import copy
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import evidence_context as ec


class EvidenceContextTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="o4a-evidence-unit-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.qa = self.root / "qa"
        self.qa.mkdir()
        self.out = self.root / "outputs/wave-o4a-asset-information-20261127"
        self.out.mkdir(parents=True)
        for name, value in (("ROOT", self.root), ("QA", self.qa), ("OUT", self.out)):
            guard = patch.object(ec, name, value)
            guard.start()
            self.addCleanup(guard.stop)
        self.source = self.root / "backend/app/unit.py"
        self.source.parent.mkdir(parents=True)
        self.source.write_text("SOURCE = 1\n", encoding="utf-8")
        self.frontend = self.root / "frontend/src/unit.ts"
        self.frontend.parent.mkdir(parents=True)
        self.frontend.write_text("export const source = 1;\n", encoding="utf-8")
        guard = patch.object(ec, "backend_paths", lambda: {self.source})
        guard.start()
        self.addCleanup(guard.stop)
        self.manifest = {"proofs": {}}

    def proof(self, alias, document):
        path = self.qa / f"{alias}.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        self.manifest["proofs"][alias] = {"path": path.name, "sha256": ec.sha256(path)}
        return document

    def test_empty_manifest_never_releases(self):
        context = ec.assemble({})
        self.assertEqual(context["release"]["status"], "EN VALIDACIÓN")
        self.assertEqual(len(context["qa"]), 10)
        self.assertTrue(all(row["status"] == "PENDIENTE" for row in context["qa"].values()))
        self.assertEqual(len(context["mandatory_coverage"]["negatives"]), 26)
        self.assertEqual(len(context["mandatory_coverage"]["regressions"]), 13)
        self.assertEqual(len(context["requirement_validation"]), 100)

    def test_pinned_proof_sha_cannot_be_substituted(self):
        self.proof("example", {"status": "PASS"})
        (self.qa / "example.json").write_text("{}", encoding="utf-8")
        evidence = ec.Evidence(self.manifest)
        self.assertNotIn("example", evidence.paths)
        self.assertIn("Pinned SHA-256 mismatch", evidence.errors[0])

    def test_path_escape_rejected(self):
        outside = self.root / "outside.json"
        outside.write_text("{}", encoding="utf-8")
        self.manifest["proofs"]["escape"] = {"path": "../outside.json", "sha256": ec.sha256(outside)}
        evidence = ec.Evidence(self.manifest)
        self.assertFalse(evidence.paths)
        self.assertTrue(evidence.errors)

    def test_assertions_require_exact_type_pointer_and_value(self):
        self.proof("case", {"passed": True, "values": [{"hash/key": "abc"}]})
        evidence = ec.Evidence(self.manifest)
        self.assertTrue(evidence.assertions([{"proof": "case", "pointer": "/passed", "equals": True}]))
        self.assertFalse(evidence.assertions([{"proof": "case", "pointer": "/passed", "equals": 1}]))
        self.assertTrue(evidence.assertions([{"proof": "case", "pointer": "/values/0/hash~1key", "equals": "abc"}]))
        self.assertFalse(evidence.assertions([]))
        self.assertFalse(evidence.assertions([{"proof": "case", "pointer": "/absent", "equals": True}]))

    def test_row_claim_cannot_inherit_generic_pass(self):
        evidence = ec.Evidence(self.manifest)
        claim = evidence.claim({"status": "PASS", "evidence": "An unbound claim"})
        self.assertEqual(claim["status"], "PENDIENTE")
        self.proof("specific", {"cases": {"self_approval": "REJECTED"}})
        claim = ec.Evidence(self.manifest).claim({"status": "PASS", "assertions": [
            {"proof": "specific", "pointer": "/cases/self_approval", "equals": "REJECTED"}]})
        self.assertEqual(claim["status"], "PASS")
        self.assertEqual(claim["evidence"], "specific.json")

    def test_suite_counts_require_no_failures_errors_or_skips(self):
        valid = {"counts": {"tests": 3, "failures": 0, "errors": 0, "skipped": 0},
                 "source_unchanged": True, "exit_code": 0}
        self.assertTrue(ec.suite_counts(valid)[1])
        for key in ("failures", "errors", "skipped"):
            invalid = copy.deepcopy(valid)
            invalid["counts"][key] = 1
            self.assertFalse(ec.suite_counts(invalid)[1])
        valid["counts"]["tests"] = True
        self.assertFalse(ec.suite_counts(valid)[1])

    def test_current_source_hash_and_coverage_required(self):
        self.proof("source", {"source_sha256": {"backend/app/unit.py": ec.sha256(self.source)}})
        self.manifest["source_bindings"] = {"policy": [{"proof": "source"}],
                                            "chromium": [{"proof": "source"}]}
        evidence = ec.Evidence(self.manifest)
        self.assertTrue(evidence.fresh("policy"))
        self.assertFalse(evidence.fresh("chromium"))  # Frontend is not covered.
        self.source.write_text("SOURCE = 2\n", encoding="utf-8")
        self.assertFalse(evidence.fresh("policy"))

    def test_frontend_requires_all_checks_and_full_unit_count(self):
        proof = {"source_unchanged": True, "unit_counts": {"numTotalTests": 2, "numPassedTests": 2,
                                                         "numFailedTests": 0, "numPendingTests": 0},
                 "checks": [{"check": name, "exit_code": 0}
                            for name in ("typescript", "unit", "eslint", "prettier", "build")]}
        self.assertTrue(ec.suite_counts(proof, frontend=True)[1])
        proof["checks"].pop()
        self.assertFalse(ec.suite_counts(proof, frontend=True)[1])

    def test_one_missing_negative_stays_pending(self):
        self.proof("cases", {"passed": True})
        assertion = [{"proof": "cases", "pointer": "/passed", "equals": True}]
        self.manifest["coverage"] = {"negatives": {key: assertion for key in ec.NEGATIVES[:-1]}}
        result = ec.coverage(ec.Evidence(self.manifest))
        self.assertEqual(sum(row["status"] == "PASS" for row in result["negatives"].values()), 25)
        self.assertEqual(result["negatives"][ec.NEGATIVES[-1]]["status"], "PENDIENTE")

    def test_performance_requires_ten_reads_three_samples_and_no_sla(self):
        reads = [{"query": query, "samples_ms": [1.0, 2.0, 3.0], "median_ms": 2.0,
                  "response_bytes": [20, 20, 20], "sql_statements": [2, 2, 2]} for query in ec.PERFORMANCE]
        self.proof("performance", {"reads": reads, "sla_claimed": False})
        self.manifest["performance_proof"] = "performance"
        self.assertTrue(ec.performance(ec.Evidence(self.manifest))[0])
        reads[0]["samples_ms"] = [1.0]
        self.proof("performance", {"reads": reads, "sla_claimed": False})
        self.assertFalse(ec.performance(ec.Evidence(self.manifest))[0])

    def test_migration_requires_exact_round_trip_and_current_source(self):
        folder = self.root / "backend/alembic/versions"
        folder.mkdir(parents=True)
        for extension in ("py", "sql"):
            (folder / f"20261124_0083_asset_information.{extension}").write_text(extension, encoding="utf-8")
        document = {"ordinary_database_used": False, "empty_round_trip": [
            {"direction": direction, "revision": revision, "owned_tables": count, "guard_triggers": triggers,
             "native_table_counts_preserved": True, "status": "PASS"}
            for direction, revision, count, triggers in (("upgrade", "20261124_0083", 38, 71),
                                                        ("downgrade", "20261122_0082", 0, 0),
                                                        ("upgrade", "20261124_0083", 38, 71))]}
        document.update({f"migration_{extension}_sha256": ec.sha256(folder / f"20261124_0083_asset_information.{extension}")
                         for extension in ("py", "sql")})
        self.proof("migration", document)
        self.manifest["gates"] = {"migration": {"proof": "migration"}}
        self.assertTrue(ec.migration(ec.Evidence(self.manifest)))
        document["empty_round_trip"][1]["owned_tables"] = 1
        self.proof("migration", document)
        self.assertFalse(ec.migration(ec.Evidence(self.manifest)))

    def test_artifact_review_requires_every_page_and_preview(self):
        word, matrix = self.out / "report.docx", self.out / "matrix.xlsx"
        word.write_bytes(b"unit-mock-word")
        matrix.write_bytes(b"unit-mock-matrix")
        document = {"word": {"path": str(word.relative_to(self.root)), "sha256": ec.sha256(word),
                             "chapters": 48, "pages": 2, "reviewed_pages": [1, 2], "no_clipping": True,
                             "no_overflow": True},
                    "matrix": {"path": str(matrix.relative_to(self.root)), "sha256": ec.sha256(matrix),
                               "sheets": ec.SHEETS, "reviewed_sheets": ec.SHEETS, "previews": ["a.png", "b.png"],
                               "reviewed_previews": ["a.png", "b.png"], "reimported_values_equal": True,
                               "formula_errors": 0}}
        self.proof("artifacts", document)
        self.manifest["gates"] = {"artifacts": {"proof": "artifacts"}}
        self.assertTrue(ec.artifact_review(ec.Evidence(self.manifest)))
        document["matrix"]["reviewed_previews"] = ["a.png"]
        self.proof("artifacts", document)
        self.assertFalse(ec.artifact_review(ec.Evidence(self.manifest)))

    def test_defect_review_cannot_hide_an_open_s2(self):
        self.proof("defects", {"review_completed": True, "s1_open": 0, "s2_open": 0,
                               "records": [{"severity": "S2", "open": True}]})
        self.manifest["defects_proof"] = "defects"
        result = ec.assemble(self.manifest)
        self.assertIsNone(result["defects"]["s2_open"])
        self.assertNotEqual(result["release"]["status"], ec.MARKER)

    def test_native_artifact_schema_checks_all_render_hashes_and_sheet_order(self):
        word, matrix = self.out / "report.docx", self.out / "matrix.xlsx"
        namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        document = ET.Element(f"{{{namespace}}}document")
        body = ET.SubElement(document, f"{{{namespace}}}body")
        for number in range(1, 49):
            paragraph = ET.SubElement(body, f"{{{namespace}}}p")
            properties = ET.SubElement(paragraph, f"{{{namespace}}}pPr")
            ET.SubElement(properties, f"{{{namespace}}}pStyle", {f"{{{namespace}}}val": "Heading1"})
            ET.SubElement(ET.SubElement(paragraph, f"{{{namespace}}}r"), f"{{{namespace}}}t").text = f"{number:02} Heading"
        with ZipFile(word, "w") as archive:
            archive.writestr("word/document.xml", ET.tostring(document))
        workbook = ET.Element("workbook")
        sheets = ET.SubElement(workbook, "sheets")
        for name in ec.SHEETS:
            ET.SubElement(sheets, "sheet", {"name": name})
        with ZipFile(matrix, "w") as archive:
            archive.writestr("xl/workbook.xml", ET.tostring(workbook))
        render = self.qa / "matrix-render"
        render.mkdir()
        data = {name: {"rows": [[1] * 7] * (100 if name == "01_REQUIREMENTS" else 1)} for name in ec.SHEETS}
        (render / "data.json").write_text(json.dumps(data), encoding="utf-8")
        previews = {}
        for name, sheet in data.items():
            for start in range(1, len(sheet["rows"]) + 7, 15):
                path = render / f"{name}-{start:03}.png"
                path.write_bytes(b"unit-preview")
                previews[str(path.relative_to(self.qa))] = ec.sha256(path)
        pages = self.qa / "word-pages"
        pages.mkdir()
        page = pages / "page-1.png"
        page.write_bytes(b"unit-page")
        proof = {"all_pages_reviewed": True, "all_sheets_reviewed": True,
                 "word": {"filename": word.name, "sha256": ec.sha256(word), "pages": 1, "chapters": 48,
                          "render_sha256": {str(page.relative_to(self.qa)): ec.sha256(page)}},
                 "matrix": {"filename": matrix.name, "sha256": ec.sha256(matrix), "sheets": 23, "requirements": 100,
                            "reimported_values_equal": True, "formula_error_matches": 0, "render_sha256": previews}}
        self.assertTrue(ec.native_artifact_review(proof))
        page.write_bytes(b"changed")
        self.assertFalse(ec.native_artifact_review(proof))

    def test_selected_failure_is_not_relabelled_as_pending(self):
        self.proof("failure", {"status": "FAIL", "counts": {"tests": 4, "failures": 1, "errors": 0, "skipped": 0},
                               "source_unchanged": True, "exit_code": 1})
        self.manifest["gates"] = {"postgres": {"proof": "failure"}}
        self.assertEqual(ec.assemble(self.manifest)["qa"]["postgres"]["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
