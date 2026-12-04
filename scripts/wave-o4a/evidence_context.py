"""Assemble an O4A report context from explicitly selected, hashed evidence.

This module performs no database, browser or network work. The manifest is an
index, not evidence: a claimed PASS needs JSON-pointer assertions against proof
files whose SHA-256 is pinned in ``proofs``. Missing evidence remains pending.

Manifest contract (paths in ``proofs`` are relative to QA):
  proofs: {alias: {path, sha256}}
  gates: {gate: {proof, status_pointer?, status_value?, assertions: [...]}}
  source_bindings: {gate: [{proof, pointer: "/source_sha256", base: "."|"frontend"}]}
  coverage: {group: {required_slug: [assertion, ...]}}
  requirement_validation: {"1": {implementation, detail, status, assertions}}
  row_validation: {sheet: {stable_row_key: {status, assertions}}}
  lifecycle_proof, project14_before_proof, project14_after_proof, defects_proof,
  performance_proof, date, baseline_commit, repository, technical_debt.
An assertion is {proof: alias, pointer: "/path/0/state", equals: value}.
Use a specifically recorded case/result, not a generic suite PASS, for row claims.

Additional gate assertions are mandatory for non-suite gates. Chromium needs
both backend and frontend source snapshots bound to its selected run. Artifact
review is explicit evidence, never inferred from the existence of DOCX/XLSX.
"""

import argparse
import hashlib
import json
import math
import re
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from build_matrix_data import SHEETS

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
MARKER = "WAVE_O4A_ASSET_INFORMATION_OPERATIONS_READINESS_CMMS_HANDOVER_FOUNDATION_RELEASE_VALIDATED"
GATES = ("policy", "regression", "migration", "postgres", "frontend", "chromium", "project14",
         "performance", "preservation", "artifacts")
NEGATIVES = (
    "cross_tenant", "cross_workspace", "turnover_stale", "turnover_superseded", "required_class",
    "duplicate_code", "duplicate_serial", "location_cycle", "asset_cycle", "invalid_uom",
    "required_attribute", "unresolved_conflict", "stale_cde", "wrong_engineering_tag",
    "wrong_procurement_equipment", "criticality_self_approval", "asset_self_activation",
    "cmms_required_field", "target_enumeration", "cmms_duplicate_hierarchy_key", "stale_etag",
    "idempotency_misuse", "asset_actor_procurement_write", "asset_actor_cost_write",
    "asset_actor_p6_write", "asset_actor_work_order",
)
REGRESSIONS = ("o1", "engineering", "procurement", "contracts", "field", "quality", "o3c", "awp",
               "progress", "cost", "forecast", "schedule_p6", "cde")
TEMPORAL = ("observed_at", "effective_at", "version_hash", "supersession", "no_future_historical_activation")
CHAINS = ("asset_activation", "operations_acceptance", "cmms_handover")
BOUNDARIES = ("get_no_writes", "no_automatic_activation", "no_external_cmms_write", "no_work_orders",
              "populated_downgrade_refused", "o3c_preserved", "project14_readonly")
GROUPS = {"negatives": NEGATIVES, "regressions": REGRESSIONS, "temporal": TEMPORAL,
          "chains": CHAINS, "boundaries": BOUNDARIES}
PERFORMANCE = ("asset_dashboard", "functional_location_register", "asset_register", "asset_detail",
               "technical_data", "readiness", "operations_readiness", "cmms_handover_register",
               "cmms_validation", "trace")
OUT = ROOT / "outputs/wave-o4a-asset-information-20261127"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pointer(document, value):
    if value == "":
        return document
    if not isinstance(value, str) or not value.startswith("/"):
        raise ValueError("Expected a JSON pointer")
    for part in value[1:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        document = document[int(key)] if isinstance(document, list) else document[key]
    return document


def same(left, right):
    """Do not accept bool==int as evidence of the requested fact."""
    return type(left) is type(right) and left == right


def backend_paths():
    return {*ROOT.joinpath("backend/app").rglob("*.py"),
            *ROOT.joinpath("backend/tests").glob("*asset_information*.py"),
            *ROOT.joinpath("backend/alembic/versions").glob("*0083*")}


class Evidence:
    def __init__(self, manifest):
        self.manifest = manifest
        self.paths, self.documents, self.errors = {}, {}, []
        for alias, proof in manifest.get("proofs", {}).items():
            try:
                path = (QA / proof["path"]).resolve()
                if not path.is_relative_to(QA.resolve()) or not path.is_file():
                    raise ValueError("Proof must be an existing QA file")
                if sha256(path) != proof["sha256"]:
                    raise ValueError("Pinned SHA-256 mismatch")
                self.paths[alias] = path
            except (KeyError, TypeError, ValueError, OSError) as error:
                self.errors.append(f"{alias}: {error}")

    def document(self, alias):
        if alias not in self.documents:
            self.documents[alias] = json.loads(self.paths[alias].read_text("utf-8"))
        return self.documents[alias]

    def assertions(self, items):
        if not isinstance(items, list) or not items:
            return False
        try:
            return all(same(pointer(self.document(item["proof"]), item["pointer"]), item["equals"])
                       for item in items)
        except (KeyError, IndexError, TypeError, ValueError, OSError):
            return False

    def references(self, items):
        return "; ".join(sorted({str(self.paths[item["proof"]].relative_to(QA))
                                 for item in items if item.get("proof") in self.paths}))

    def fresh(self, gate):
        bindings = self.manifest.get("source_bindings", {}).get(gate, [])
        resolved = {}
        try:
            for binding in bindings:
                base = (ROOT / binding.get("base", ".")).resolve()
                if base not in {ROOT.resolve(), (ROOT / "frontend").resolve()}:
                    return False
                source_map = pointer(self.document(binding["proof"]), binding.get("pointer", "/source_sha256"))
                if not isinstance(source_map, dict) or not source_map:
                    return False
                for relative, expected in source_map.items():
                    path = (base / relative).resolve()
                    if not path.is_relative_to(ROOT.resolve()) or not path.is_file() or sha256(path) != expected:
                        return False
                    resolved[path] = expected
            required = set()
            if gate in {"policy", "regression", "postgres", "chromium", "performance"}:
                required |= {path.resolve() for path in backend_paths()}
            if gate in {"frontend", "chromium", "performance"}:
                required |= {path.resolve() for path in (ROOT / "frontend/src").rglob("*") if path.is_file()}
            return bool(required) and required.issubset(resolved)
        except (KeyError, IndexError, TypeError, ValueError, OSError):
            return False

    def claim(self, value):
        claim = dict(value) if isinstance(value, dict) else {}
        assertions = claim.pop("assertions", [])
        requested = claim.get("status", "PENDIENTE")
        if requested == "PASS":
            claim["status"] = "PASS" if self.assertions(assertions) else "PENDIENTE"
            claim["evidence"] = self.references(assertions) or "Sin evidencia específica seleccionada"
        else:
            claim["status"] = requested
        return claim


def suite_counts(proof, frontend=False):
    if frontend:
        unit = proof.get("unit_counts", {})
        counts = {"tests": unit.get("numTotalTests"), "failures": unit.get("numFailedTests"),
                  "errors": 0, "skipped": unit.get("numPendingTests")}
        checks = {row.get("check"): row.get("exit_code") for row in proof.get("checks", [])}
        checks_ok = all(checks.get(name) == 0 for name in ("typescript", "unit", "eslint", "prettier", "build"))
        checks_ok &= unit.get("numPassedTests") == counts["tests"]
    else:
        counts, checks_ok = proof.get("counts", {}), proof.get("exit_code") == 0
    valid = all(type(counts.get(key)) is int for key in ("tests", "failures", "errors", "skipped"))
    valid = valid and counts["tests"] > 0 and all(counts[key] == 0 for key in ("failures", "errors", "skipped"))
    return counts, bool(valid and checks_ok and proof.get("source_unchanged") is True)


def coverage(evidence):
    requested = evidence.manifest.get("coverage", {})
    return {group: {key: {"status": "PASS" if evidence.assertions(items := requested.get(group, {}).get(key))
                         else "PENDIENTE", "evidence": evidence.references(items or [])}
                    for key in keys} for group, keys in GROUPS.items()}


def performance(evidence):
    """Normalized proof: reads[{query,samples_ms,response_bytes,sql_statements,median_ms}]."""
    try:
        proof = evidence.document(evidence.manifest["performance_proof"])
        reads = proof["reads"]
        by_name = {row["query"]: row for row in reads}
        if len(by_name) != 10 or set(by_name) != set(PERFORMANCE) or proof.get("sla_claimed") is not False:
            return False, reads
        for row in reads:
            samples, sizes, sql = row["samples_ms"], row["response_bytes"], row["sql_statements"]
            if any(len(values) != 3 for values in (samples, sizes, sql)):
                return False, reads
            if not all(type(value) in {int, float} and math.isfinite(value) and value >= 0 for value in samples):
                return False, reads
            if not all(type(value) is int and value >= 0 for value in [*sizes, *sql]):
                return False, reads
            if not math.isclose(row["median_ms"], statistics.median(samples), rel_tol=1e-6, abs_tol=0.01):
                return False, reads
        return True, reads
    except (KeyError, IndexError, TypeError, ValueError, OSError):
        return False, []


def migration(evidence):
    """Require the actual empty round trip and the exact migration source."""
    try:
        proof = evidence.document(evidence.manifest["gates"]["migration"]["proof"])
        expected = (("upgrade", "20261124_0083", 38, 71), ("downgrade", "20261122_0082", 0, 0),
                    ("upgrade", "20261124_0083", 38, 71))
        steps = proof["empty_round_trip"]
        if len(steps) != 3 or proof.get("ordinary_database_used") is not False:
            return False
        for row, (direction, revision, tables, guards) in zip(steps, expected, strict=True):
            if (row.get("direction"), row.get("revision"), row.get("owned_tables"), row.get("guard_triggers")) != (
                    direction, revision, tables, guards):
                return False
            if row.get("status") != "PASS" or row.get("native_table_counts_preserved") is not True:
                return False
        for extension, key in (("py", "migration_py_sha256"), ("sql", "migration_sql_sha256")):
            path = ROOT / f"backend/alembic/versions/20261124_0083_asset_information.{extension}"
            if sha256(path) != proof[key]:
                return False
        return True
    except (KeyError, IndexError, TypeError, ValueError, OSError):
        return False


def artifact_review(evidence):
    """Require explicit page/tile review bound to the final native file hashes.

    Review proof shape: word{path,sha256,chapters,pages,reviewed_pages,
    no_clipping,no_overflow}; matrix{path,sha256,sheets,reviewed_sheets,previews,
    reviewed_previews,reimported_values_equal,formula_errors}.
    """
    try:
        proof = evidence.document(evidence.manifest["gates"]["artifacts"]["proof"])
        word, matrix = proof["word"], proof["matrix"]
        if "filename" in word:
            return native_artifact_review(proof)
        for part, extension in ((word, ".docx"), (matrix, ".xlsx")):
            path = (ROOT / part["path"]).resolve()
            if not path.is_relative_to(OUT.resolve()) or path.suffix.lower() != extension:
                return False
            if sha256(path) != part["sha256"]:
                return False
        if word.get("chapters") != 48 or type(word.get("pages")) is not int or word["pages"] <= 0:
            return False
        if word.get("reviewed_pages") != list(range(1, word["pages"] + 1)):
            return False
        if word.get("no_clipping") is not True or word.get("no_overflow") is not True:
            return False
        if matrix.get("sheets") != SHEETS or matrix.get("reviewed_sheets") != SHEETS:
            return False
        if not matrix.get("previews") or matrix.get("reviewed_previews") != matrix["previews"]:
            return False
        return matrix.get("reimported_values_equal") is True and type(matrix.get("formula_errors")) is int and matrix["formula_errors"] == 0
    except (KeyError, IndexError, TypeError, ValueError, OSError):
        return False


def native_artifact_review(proof):
    """Accept artifact_review.py's native schema with independent hash checks."""
    try:
        if proof.get("all_pages_reviewed") is not True or proof.get("all_sheets_reviewed") is not True:
            return False
        word, matrix = proof["word"], proof["matrix"]
        for part, extension in ((word, ".docx"), (matrix, ".xlsx")):
            filename = part["filename"]
            if Path(filename).name != filename or Path(filename).suffix.lower() != extension:
                return False
            if sha256(OUT / filename) != part["sha256"]:
                return False
        if word.get("chapters") != 48 or type(word.get("pages")) is not int or word["pages"] <= 0:
            return False
        if matrix.get("sheets") != 23 or matrix.get("requirements") != 100:
            return False
        if matrix.get("reimported_values_equal") is not True or type(matrix.get("formula_error_matches")) is not int:
            return False
        if matrix["formula_error_matches"] != 0:
            return False
        resolved = {}
        for label, part in (("word", word), ("matrix", matrix)):
            renders = part["render_sha256"]
            if not isinstance(renders, dict) or not renders:
                return False
            resolved[label] = []
            for relative, expected in renders.items():
                path = (QA / relative).resolve()
                if not path.is_relative_to(QA.resolve()) or path.suffix.lower() != ".png" or sha256(path) != expected:
                    return False
                resolved[label].append(path)
        if sorted(path.name for path in resolved["word"]) != sorted(f"page-{page}.png" for page in range(1, word["pages"] + 1)):
            return False
        parents = {path.parent for path in resolved["matrix"]}
        if len(parents) != 1:
            return False
        render = parents.pop()
        data = json.loads((render / "data.json").read_text("utf-8"))
        if list(data) != SHEETS or len(data["01_REQUIREMENTS"]["rows"]) != 100:
            return False
        expected = {f"{name}-{start:03}.png" for name, sheet in data.items()
                    for start in range(1, len(sheet["rows"]) + 7, 15)}
        if {path.name for path in resolved["matrix"]} != expected:
            return False
        with ZipFile(OUT / matrix["filename"]) as archive:
            names = [node.get("name") for node in ET.fromstring(archive.read("xl/workbook.xml")).iter()
                     if node.tag.split("}")[-1] == "sheet"]
        if names != SHEETS:
            return False
        with ZipFile(OUT / word["filename"]) as archive:
            document = ET.fromstring(archive.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        headings = []
        for paragraph in document.findall(".//w:p", ns):
            style = paragraph.find("w:pPr/w:pStyle", ns)
            if style is not None and style.get(f"{{{ns['w']}}}val") == "Heading1":
                text = "".join(node.text or "" for node in paragraph.findall(".//w:t", ns))
                match = re.match(r"^(\d{2}) ", text)
                headings.append(int(match[1]) if match else None)
        return headings == list(range(1, 49))
    except (KeyError, IndexError, TypeError, ValueError, OSError, BadZipFile, ET.ParseError):
        return False


def retain_pending(context, name):
    if context["qa"][name]["status"] == "PASS":
        context["qa"][name]["status"] = "PENDIENTE"


def assemble(manifest):
    evidence = Evidence(manifest)
    context = {key: manifest.get(key) for key in ("date", "baseline_commit")}
    context["repository"] = manifest.get("repository") or {}
    context["technical_debt"] = manifest.get("technical_debt") or []
    context["qa"], detail = {}, coverage(evidence)
    context["mandatory_coverage"] = detail
    for name in GATES:
        entry = manifest.get("gates", {}).get(name, {})
        gate = {"status": "PENDIENTE", "evidence": "Sin evidencia seleccionada"}
        try:
            proof = evidence.document(entry["proof"])
            gate["evidence"] = str(evidence.paths[entry["proof"]].relative_to(QA))
            okay = same(pointer(proof, entry.get("status_pointer", "/status")), entry.get("status_value", "PASS"))
            if name in {"policy", "regression", "postgres", "frontend"}:
                gate["counts"], counts_ok = suite_counts(proof, frontend=name == "frontend")
                okay &= counts_ok and evidence.fresh(name)
            elif name == "chromium":
                okay &= evidence.fresh(name)
            else:
                okay &= evidence.assertions(entry.get("assertions"))
            if entry.get("assertions"):
                okay &= evidence.assertions(entry["assertions"])
            failed = proof.get("status") == "FAIL" or proof.get("passed") is False
            if isinstance(proof.get("counts"), dict):
                failed |= any(type(proof["counts"].get(key)) is int and proof["counts"][key] > 0
                              for key in ("failures", "errors", "skipped"))
            gate["status"] = "PASS" if okay else "FAIL" if failed else "PENDIENTE"
            gate["summary"] = entry.get("summary", "")
        except (KeyError, IndexError, TypeError, ValueError, OSError):
            pass
        context["qa"][name] = gate
    try:
        lifecycle = evidence.document(manifest["lifecycle_proof"])
        native_ok = bool(lifecycle["native_before"]) and same(lifecycle["native_before"], lifecycle["native_after"])
        native_ok &= lifecycle.get("project_14_used") is False
        native_ok &= type(lifecycle.get("workspace_id")) is int and lifecycle["workspace_id"] > 0 and lifecycle["workspace_id"] != 14
        native_ok &= type(lifecycle.get("tenant_id")) is int and lifecycle["tenant_id"] > 0
        context["lifecycle_evidence"] = str(evidence.paths[manifest["lifecycle_proof"]].relative_to(QA))
    except (KeyError, TypeError, ValueError, OSError):
        native_ok = False
    try:
        before, after = [evidence.document(manifest[key]) for key in ("project14_before_proof", "project14_after_proof")]
        protected_ok = before.get("read_only") is True and after.get("read_only") is True
        protected_ok &= bool(before.get("observation")) and same(before.get("observation"), after.get("observation"))
    except (KeyError, TypeError, ValueError, OSError):
        protected_ok = False
    if not native_ok:
        retain_pending(context, "postgres")
    if not protected_ok:
        retain_pending(context, "project14")
    perf_ok, context["performance_reads"] = performance(evidence)
    if not perf_ok or not evidence.fresh("performance"):
        retain_pending(context, "performance")
    if not migration(evidence):
        retain_pending(context, "migration")
    if not artifact_review(evidence):
        retain_pending(context, "artifacts")
    for group, gate in (("negatives", "postgres"), ("temporal", "postgres"), ("chains", "postgres"),
                        ("regressions", "regression"), ("boundaries", "preservation")):
        if not all(item["status"] == "PASS" for item in detail[group].values()):
            retain_pending(context, gate)
    context["requirement_validation"] = {str(key): evidence.claim(manifest.get("requirement_validation", {}).get(str(key)))
                                         for key in range(1, 101)}
    context["row_validation"] = {sheet: {key: evidence.claim(value) for key, value in rows.items()}
                                 for sheet, rows in manifest.get("row_validation", {}).items()}
    try:
        defects = evidence.document(manifest["defects_proof"])
        context["defects"] = {key: defects.get(key) for key in ("s1_open", "s2_open", "summary")}
        context["defect_records"] = defects.get("records", [])
        if defects.get("review_completed") is not True:
            context["defects"]["s1_open"] = context["defects"]["s2_open"] = None
        else:
            for severity, key in (("S1", "s1_open"), ("S2", "s2_open")):
                critical = [row for row in context["defect_records"] if row.get("severity") == severity]
                # Explicit open flags avoid guessing dispositions from prose.
                if (any(type(row.get("open")) is not bool for row in critical)
                        or context["defects"][key] != sum(row["open"] for row in critical)):
                    context["defects"][key] = None
    except (KeyError, TypeError, ValueError, OSError):
        context["defects"] = {"s1_open": None, "s2_open": None, "summary": "Registro de defectos no acreditado"}
        context["defect_records"] = []
    critical_clear = all(type(context["defects"].get(key)) is int and context["defects"][key] == 0
                         for key in ("s1_open", "s2_open"))
    requirements_ok = all(row.get("status") == "PASS" for row in context["requirement_validation"].values())
    gates_ok = all(row["status"] == "PASS" for row in context["qa"].values())
    context["release"] = {"status": MARKER if gates_ok and critical_clear and requirements_ok and not evidence.errors
                          else "EN VALIDACIÓN", "artifact_review_completed": context["qa"]["artifacts"]["status"] == "PASS"}
    context["selection_errors"] = evidence.errors
    context["source_freshness"] = {gate: evidence.fresh(gate) for gate in (
        "policy", "regression", "postgres", "frontend", "chromium", "performance")}
    context["source_freshness_checked_against_current_files"] = all(context["source_freshness"].values())
    return context


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    source, output = Path(args.manifest).resolve(), Path(args.output).resolve()
    if not source.is_relative_to(QA.resolve()) or not output.is_relative_to(QA.resolve()):
        raise SystemExit("Manifest and context must stay inside the O4A QA directory")
    context = assemble(json.loads(source.read_text("utf-8")))
    with output.open("x", encoding="utf-8") as stream:
        json.dump(context, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"context": str(output), "status": context["release"]["status"],
                      "gates": {key: value["status"] for key, value in context["qa"].items()},
                      "selection_errors": len(context["selection_errors"])}))


if __name__ == "__main__":
    main()
