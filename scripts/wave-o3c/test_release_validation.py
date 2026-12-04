"""Pure guard tests only: no application imports, database, or release command."""

import importlib.util
import json
import sys
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

import pytest

SCRIPT = Path(__file__).with_name("release_validation.py")
sys.path.insert(0, str(SCRIPT.parent))
SPEC = importlib.util.spec_from_file_location("o3c_release_gate_unit", SCRIPT)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


@pytest.fixture(autouse=True)
def isolated_files(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    monkeypatch.setattr(gate, "QA", tmp_path / "qa")
    monkeypatch.setattr(gate, "OUT", tmp_path / "out")
    monkeypatch.setattr(gate, "OBSERVED_HASHES", None)
    gate.QA.mkdir()
    gate.OUT.mkdir()
    yield
    assert not list(tmp_path.rglob("release-decision.json")), (
        "Unit guards must never execute the release command"
    )


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def source_snapshot():
    files = [
        gate.ROOT / "backend/app/example.py",
        gate.ROOT / "backend/tests/test_systems_completion_example.py",
        gate.ROOT / "backend/alembic/versions/example_0082.sql",
    ]
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("exact source\n", encoding="utf-8")
    return {str(path.relative_to(gate.ROOT)): gate.digest(path) for path in files}


def test_gate_rejects_evidence_outside_the_explicit_qa_boundary():
    write(gate.ROOT / "outside.json", {})
    with pytest.raises(gate.GateError, match="escapes"):
        gate.bounded(gate.QA, "../outside.json")


def test_evidence_reference_requires_its_exact_hash():
    write(gate.QA / "proof.json", {"status": "PASS"})
    with pytest.raises(gate.GateError, match="hash differs"):
        gate.linked({"path": "proof.json", "sha256": "0" * 64}, gate.QA)


def test_full_source_snapshot_cannot_omit_a_file_or_ignore_a_new_file():
    values = source_snapshot()
    assert (
        gate.source_cut({"source_unchanged": True, "source_sha256": values}, gate.ROOT)
        == values
    )
    missing = dict(values)
    missing.pop(next(iter(missing)))
    with pytest.raises(gate.GateError, match="omitted"):
        gate.source_cut({"source_unchanged": True, "source_sha256": missing}, gate.ROOT)
    (gate.ROOT / "backend/app/new.py").write_text("new file", encoding="utf-8")
    with pytest.raises(gate.GateError, match="new source"):
        gate.source_cut({"source_unchanged": True, "source_sha256": values}, gate.ROOT)


def test_a_passing_source_snapshot_is_stale_after_a_runtime_edit():
    values = source_snapshot()
    (gate.ROOT / "backend/app/example.py").write_text("changed", encoding="utf-8")
    with pytest.raises(gate.GateError, match="stale"):
        gate.source_cut({"source_unchanged": True, "source_sha256": values}, gate.ROOT)


@pytest.mark.parametrize("tag", ["failure", "error", "skipped"])
def test_an_omitted_or_failed_junit_case_is_never_a_release_pass(tag):
    path = gate.QA / "junit.xml"
    path.write_text(
        f'<testsuite><testcase name="real"><{tag}/></testcase></testsuite>',
        encoding="utf-8",
    )
    with pytest.raises(gate.GateError, match="no errors/failures/skips"):
        gate.junit(path)


def test_junit_requires_real_cases_and_keeps_parameterized_names():
    path = gate.QA / "junit.xml"
    path.write_text('<testsuite tests="900"/>', encoding="utf-8")
    with pytest.raises(gate.GateError):
        gate.junit(path)
    path.write_text(
        '<testsuite><testcase classname="core" name="test_exact_pin[1]"/></testsuite>',
        encoding="utf-8",
    )
    result, names = gate.junit(path)
    assert result["tests"] == 1 and names == ["core::test_exact_pin[1]"]


def performance_proof():
    return {
        "no_sql_writes": True,
        "reads": [
            {
                "query": f"Read {index}",
                "samples_ms": [1, 2, 3],
                "bytes": [10, 10, 10],
                "rows": [1, 1, 1],
            }
            for index in range(11)
        ],
    }


@pytest.mark.parametrize(
    "change", ["dml", "less_reads", "two_samples", "nonfinite", "duplicate"]
)
def test_performance_requires_eleven_distinct_reads_three_real_samples_and_zero_dml(
    change,
):
    proof = performance_proof()
    if change == "dml":
        proof["no_sql_writes"] = False
    elif change == "less_reads":
        proof["reads"].pop()
    elif change == "two_samples":
        proof["reads"][0]["bytes"].pop()
    elif change == "nonfinite":
        proof["reads"][0]["samples_ms"][0] = float("nan")
    else:
        proof["reads"][0]["query"] = proof["reads"][1]["query"]
    write(gate.QA / "pg/performance.json", proof)
    with pytest.raises(gate.GateError):
        gate.performance(
            {"postgres": "pg/result.json", "performance": "pg/performance.json"}
        )


def test_performance_cannot_borrow_an_older_passing_postgres_attempt():
    write(gate.QA / "pg/performance.json", performance_proof())
    write(gate.QA / "old/performance.json", performance_proof())
    with pytest.raises(gate.GateError, match="another attempt"):
        gate.performance(
            {"postgres": "pg/result.json", "performance": "old/performance.json"}
        )
    assert (
        gate.performance(
            {"postgres": "pg/result.json", "performance": "pg/performance.json"}
        )["reads"]
        == 11
    )


def test_lifecycle_cannot_borrow_another_postgres_attempt_before_reading_its_claims():
    write(gate.QA / "pg/critical-lifecycle-evidence.json", {"status": "PASS"})
    write(gate.QA / "old/critical-lifecycle-evidence.json", {"status": "PASS"})
    with pytest.raises(gate.GateError, match="another attempt"):
        gate.lifecycle(
            {
                "postgres": "pg/result.json",
                "lifecycle": "old/critical-lifecycle-evidence.json",
            }
        )


def test_a_defect_is_not_closed_automatically_by_a_passing_test_name():
    rows = [
        {
            "id": f"O3C-S2-{index}",
            "severity": "S2",
            "state": "CORREGIDO_PENDIENTE_VALIDACION",
            "required_tests": [
                {"gate": "policy", "required_testcase": "test_exact_pin"}
            ],
        }
        for index in range(10)
    ]
    write(gate.QA / "defects.json", {"defects": rows})
    with pytest.raises(gate.GateError, match="explicit validated closure"):
        gate.defects({"policy": ["core::test_exact_pin[1]"]})
    closed = deepcopy(rows)
    for row in closed:
        row["state"] = "CORREGIDO_VALIDADO"
    write(gate.QA / "defects.json", {"defects": closed})
    assert gate.defects({"policy": ["core::test_exact_pin[1]"]})["open_S2"] == 0
    with pytest.raises(gate.GateError, match="regression missing"):
        gate.defects({"policy": ["core::test_unrelated"]})


def test_an_observed_json_cannot_change_during_one_validation(monkeypatch):
    monkeypatch.setattr(gate, "OBSERVED_HASHES", {})
    path = write(gate.QA / "proof.json", {"status": "PASS"})
    assert gate.read_path(path)["status"] == "PASS"
    write(path, {"status": "FAIL"})
    with pytest.raises(gate.GateError, match="changed while validating"):
        gate.read_path(path)


def reviewed_artifacts(chapters=49, sheets=21, requirements=104):
    document, workbook = gate.OUT / "report.docx", gate.OUT / "matrix.xlsx"
    paragraphs = '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr></w:p>' * chapters
    with ZipFile(document, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{paragraphs}</w:body></w:document>",
        )
    sheet_xml = '<sheet name="01_REQUIREMENTS"/>' + '<sheet name="other"/>' * (
        sheets - 1
    )
    with ZipFile(workbook, "w") as archive:
        archive.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"<sheets>{sheet_xml}</sheets></workbook>",
        )
        archive.writestr(
            "xl/sharedStrings.xml",
            "<strings>"
            + " ".join(f"O3C-{n:03d}" for n in range(1, requirements + 1))
            + "</strings>",
        )
    write(
        gate.QA / "word-qa.json",
        {
            "status": "PASS",
            "all_pages_reviewed": True,
            "chapters": 49,
            "pages": 30,
            "filename": document.name,
            "sha256": gate.digest(document),
        },
    )
    write(
        gate.QA / "matrix-qa.json",
        {
            "status": "PASS",
            "all_sheets_reviewed": True,
            "sheets": 21,
            "requirements": 104,
            "reimported_values_equal": True,
            "formula_error_matches": 0,
            "filename": workbook.name,
            "sha256": gate.digest(workbook),
        },
    )


@pytest.mark.parametrize(
    "changes", [{"chapters": 48}, {"sheets": 20}, {"requirements": 103}]
)
def test_final_artifacts_must_really_contain_the_reviewed_49_chapters_21_sheets_104_requirements(
    changes,
):
    reviewed_artifacts(**changes)
    with pytest.raises(gate.GateError):
        gate.artifacts({})


def test_final_artifact_hash_must_still_match_the_visually_reviewed_file():
    reviewed_artifacts()
    assert gate.artifacts({})["artifact_review_completed"] is True
    with (gate.OUT / "report.docx").open("ab") as stream:
        stream.write(b"modified after visual review")
    with pytest.raises(gate.GateError, match="changed after rendered visual QA"):
        gate.artifacts({})


@pytest.mark.parametrize(
    "name,expected",
    [
        ("tests.module::test_exact_guard", True),
        ("tests.module::test_exact_guard[MC]", True),
        ("tests.module::test_exact_guard_other", False),
        ("tests.module::prefix_test_exact_guard", False),
        ("tests.test_exact_guard::test_other", False),
    ],
)
def test_defect_closure_requires_the_exact_testcase_not_a_name_substring(
    name, expected
):
    assert gate.matches_testcase(name, "test_exact_guard") is expected
