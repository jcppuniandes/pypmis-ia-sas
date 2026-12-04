"""Compose O4A UI evidence without SQL, HTTP, browser actions, or rebaselining.

The 52 domain commands belong to A3+A4, not to the final read-only cut. Historical
failed attempts retain their status. PASS additionally requires the current full
source inventory to match the cut's immutable before/after snapshots.

Examples (from any working directory)::

    backend/.venv/Scripts/python scripts/wave-o4a/browser_summary.py --self-test
    backend/.venv/Scripts/python scripts/wave-o4a/browser_summary.py \
        --cut chromium-attempt08-readonly-final-20261128 \
        --output outputs/.qa/wave-o4a-20261124/browser-composed-final/result.json

An existing output is never overwritten. Defaults deliberately name A7; after a
test-source change that cut must fail current-context freshness, not be rebased.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import unittest
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
QA_RELATIVE = Path("outputs/.qa/wave-o4a-20261124")
DATABASE = "o4a@127.0.0.1:5571/o4a"
READ_METHODS = {"GET", "HEAD", "OPTIONS"}
REQUIRED_ACTIONS = (
    "Crear AssetProfile",
    "Publicar AssetProfile independiente",
    "Crear clase de activo",
    "Definir atributo de clase",
    "Publicar clase independiente",
    "Preparar ubicación funcional",
    "Aprobar ubicación independiente",
    "Preparar candidato",
    "Vincular fuente exacta",
    "Proponer datos técnicos",
    "Adoptar datos técnicos",
    "Evaluar criticidad",
    "Aprobar criticidad independiente",
    "Definir requisito documental",
    "Vincular documento CDE",
    "Someter candidato",
    "Validar candidato",
    "Registrar evaluación explícita",
    "Activar activo por decisión explícita",
    "Preparar garantía",
    "Definir repuesto recomendado",
    "Vincular material de repuesto",
    "Preparar BOM versionada",
    "Preparar estrategia",
    "Preparar tarea plantilla",
    "Preparar plan plantilla",
    "Aprobar definición independiente",
    "Marcar plantilla lista para CMMS",
    "Definir capacitación",
    "Registrar evidencia de capacitación",
    "Preparar procedimiento operativo",
    "Preparar metadatos del medidor",
    "Preparar capacidad de roles",
    "Preparar aceptación operacional",
    "Aceptar entrega operacional independiente",
    "Crear perfil CMMS",
    "Definir mapping de campo CMMS",
    "Publicar contrato CMMS independiente",
    "Preparar paquete CMMS",
    "Validar campos del paquete",
    "Evaluar campos y registrar validación CMMS",
    "Marcar paquete listo",
    "Aprobar paquete independiente",
    "Generar exportación (no importación)",
    "Registrar adopción externa explícita",
)
EXPECTED_ACTION_COUNTS = Counter({name: 1 for name in REQUIRED_ACTIONS})
EXPECTED_ACTION_COUNTS.update(
    {
        "Vincular fuente exacta": 1,
        "Definir requisito documental": 1,
        "Vincular documento CDE": 1,
        "Registrar evaluación explícita": 2,
        "Aprobar definición independiente": 2,
    }
)
MOBILE_VIEWS = {
    "mobile_assets_Asset Register": "05-mobile-assets-asset-register.png",
    "mobile_assets_Documents": "05-mobile-assets-documents.png",
    "mobile_operations_Operations Acceptance": "05-mobile-operations-operations-acceptance.png",
    "mobile_operations_CMMS Packages": "05-mobile-operations-cmms-packages.png",
    "mobile_operations_External Adoption": "05-mobile-operations-external-adoption.png",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compact_hash(value: dict) -> str:
    # Preserve stored insertion order: the browser already sorted with JS
    # localeCompare, which is not Python's lexicographic sort order.
    return sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    )


def map_delta(expected: dict, actual: dict) -> dict:
    return {
        "added": sorted(actual.keys() - expected.keys()),
        "removed": sorted(expected.keys() - actual.keys()),
        "changed": sorted(
            key
            for key in expected.keys() & actual.keys()
            if expected[key] != actual[key]
        ),
    }


def clean_log(value: str) -> str:
    return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)


def activation_response(log: str) -> dict:
    match = re.search(
        r"Error: LOCATION_CANDIDATE/Activar activo por decisión explícita: (\{[^\r\n]+\})",
        clean_log(log),
    )
    if match is None:
        raise ValueError(
            "A3 must retain its actual activation response in the original failed assertion log"
        )
    return json.loads(match.group(1))


def domain_commands(receipts: list[dict]) -> list[dict]:
    return [
        item
        for item in receipts
        if item.get("method") not in READ_METHODS
        and str(item.get("path", "")).startswith("/api/v1/asset-information/")
    ]


def receipt_counts(receipts: list[dict]) -> Counter:
    return Counter(
        (item.get("method", "POST"), item.get("path"), item.get("status"))
        for item in receipts
    )


def allowed_ui_request(item: dict, workspace: int) -> bool:
    if item.get("method") in READ_METHODS:
        return True
    if item.get("method") != "POST" or item.get("status") != 200:
        return False
    if item.get("path") == "/api/v1/auth/login":
        return True
    return item.get("path") == f"/api/v1/workspaces/{workspace}/open" and item.get(
        "route"
    ) in {
        f"/workspaces/{workspace}/asset-information",
        f"/workspaces/{workspace}/operations-readiness-cmms",
    }


def source_inventory(root: Path) -> set[str]:
    paths: set[Path] = set()
    for relative in ("backend/app", "frontend/src"):
        for item in (root / relative).rglob("*"):
            if (
                item.is_file()
                and not {"__pycache__", ".pytest_cache"}.intersection(item.parts)
                and item.suffix != ".pyc"
            ):
                paths.add(item)
    paths.update(
        item
        for item in (root / "backend/tests").iterdir()
        if item.is_file()
        and re.fullmatch(r"(?:test_)?asset_information.*\.py", item.name)
    )
    paths.update(
        root / relative
        for relative in (
            "backend/alembic/versions/20261124_0083_asset_information.py",
            "backend/alembic/versions/20261124_0083_asset_information.sql",
            "frontend/e2e/asset-information.spec.ts",
        )
    )
    return {item.relative_to(root).as_posix() for item in paths}


class Evidence:
    """Read and pin explicit artifacts; no writes except the caller's new report."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.qa = self.root / QA_RELATIVE
        self.inputs: dict[Path, tuple[bytes, str]] = {}
        self.checks: list[dict] = []

    def check(self, name: str, condition: bool, detail=None) -> bool:
        result = {"check": name, "passed": bool(condition)}
        if detail is not None:
            result["detail"] = detail
        self.checks.append(result)
        return bool(condition)

    def artifact(self, value: str | Path) -> Path:
        item = Path(value)
        if not item.is_absolute():
            item = (
                self.root / item
                if item.parts and item.parts[0] == "outputs"
                else self.qa / item
            )
        item = item.resolve()
        item.relative_to(
            self.qa.resolve()
        )  # Refuse artifact-directed reads outside this task's QA area.
        return item

    def summary(self, value: str | Path) -> Path:
        item = self.artifact(value)
        return item / "summary.json" if item.is_dir() else item

    def read(self, value: str | Path) -> bytes:
        item = self.artifact(value)
        if item not in self.inputs:
            data = item.read_bytes()
            self.inputs[item] = (data, sha256(data))
        return self.inputs[item][0]

    def digest(self, value: str | Path) -> str:
        item = self.artifact(value)
        self.read(item)
        return self.inputs[item][1]

    def json(self, value: str | Path):
        return json.loads(self.read(value).decode("utf-8-sig"))

    def traces(self, value: str | Path) -> list[dict]:
        receipts = []
        with zipfile.ZipFile(io.BytesIO(self.read(value))) as archive:
            for member in archive.namelist():
                if not member.endswith(".network"):
                    continue
                for line in archive.read(member).decode("utf-8").splitlines():
                    if not line.strip():
                        continue
                    snapshot = json.loads(line).get("snapshot", {})
                    request = snapshot.get("request", {})
                    url = urlsplit(request.get("url", ""))
                    if request.get("method") in READ_METHODS or not url.path.startswith(
                        "/api/v1/asset-information/"
                    ):
                        continue
                    headers = request.get("headers", [])
                    if isinstance(headers, list):
                        headers = {
                            item["name"].lower(): item["value"] for item in headers
                        }
                    else:
                        headers = {key.lower(): value for key, value in headers.items()}
                    key = headers.get("idempotency-key", "")
                    receipts.append(
                        {
                            "method": request.get("method"),
                            "path": url.path,
                            "status": snapshot.get("response", {}).get("status"),
                            "local_origin": url.hostname == "127.0.0.1"
                            and url.port in {5528, 8868},
                            "if_match": headers.get("if-match"),
                            "idempotency_present": isinstance(key, str)
                            and 8 <= len(key) <= 160,
                        }
                    )
        return receipts

    def input_index(self) -> list[dict]:
        return [
            {
                "path": item.relative_to(self.root).as_posix(),
                "sha256": digest,
                "bytes": len(data),
            }
            for item, (data, digest) in sorted(
                self.inputs.items(), key=lambda entry: str(entry[0])
            )
        ]


def compose(args: argparse.Namespace) -> dict:
    proof = Evidence(args.root)
    fixture_path = proof.artifact(args.fixture)
    a3_path, a4_path, cut_path = (
        proof.summary(value) for value in (args.attempt3, args.attempt4, args.cut)
    )
    native_path = proof.artifact(args.native_after)
    fixture, a3, a4, cut, native = (
        proof.json(item)
        for item in (fixture_path, a3_path, a4_path, cut_path, native_path)
    )
    workspace, tenant = fixture["project_workspace_id"], fixture["tenant_id"]
    prefix = f"/api/v1/asset-information/projects/{workspace}"
    observed3, observed4, current = a3["observed"], a4["observed"], cut["observed"]
    guard4, guard = a4["resume_guard"], cut["guard"]
    fixture_hash = proof.digest(fixture_path)
    a3_log, a4_log = (
        a3_path.parent / "playwright.log",
        a4_path.parent / "playwright.log",
    )

    proof.check(
        "isolated_fixture_scope",
        fixture["database"] == DATABASE
        and fixture["ordinary_database_used"] is False
        and fixture["o4a_facts_precreated"] is False
        and fixture["asset_profile_precreated"] is False
        and workspace != 14
        and fixture["legacy_project_id"] != 14,
    )
    proof.check(
        "original_zero_fact_baselines",
        bool(fixture["asset_counts_before_browser"])
        and bool(observed3["initial_counts"])
        and all(value == 0 for value in fixture["asset_counts_before_browser"].values())
        and all(value == 0 for value in observed3["initial_counts"].values()),
    )
    proof.check(
        "all_attempts_same_scope",
        all(
            item["tenant_id"] == tenant and item["project_workspace_id"] == workspace
            for item in (a3, a4, cut)
        ),
    )
    proof.check(
        "historical_failed_statuses_preserved",
        a3["passed"] is False
        and a4["passed"] is False
        and a3["stage"] == "LOCATION_CANDIDATE"
        and a4["stage"] == "MOBILE_LAYOUT",
    )
    proof.check(
        "successful_read_only_cut",
        cut["passed"] is True
        and cut["read_only_continuation"] is True
        and cut["stage"] == "READ_ONLY_MOBILE_LAYOUT",
    )
    proof.check(
        "a4_provenance_pins",
        guard4["fixture_sha256"] == fixture_hash
        and proof.artifact(guard4["source_summary"]) == a3_path
        and guard4["source_summary_sha256"] == proof.digest(a3_path)
        and guard4["source_log_sha256"] == proof.digest(a3_log),
    )
    proof.check(
        "cut_provenance_pins",
        guard["fixture_sha256"] == fixture_hash
        and proof.artifact(guard["source_summary"]) == a4_path
        and guard["source_summary_sha256"] == proof.digest(a4_path)
        and guard["source_log_sha256"] == proof.digest(a4_log)
        and guard["source_original_summary_sha256"] == proof.digest(a3_path),
    )

    activation = activation_response(proof.read(a3_log).decode("utf-8-sig"))
    provenance, authoring = a4["provenance_steps"], a4["steps"]
    all_steps = provenance + authoring
    last = provenance[-1]
    proof.check(
        "source_a3_steps_not_rewritten",
        len(a3["steps"]) == 21
        and len(provenance) == 22
        and provenance[:-1] == a3["steps"],
    )
    proof.check(
        "activation_receipt_is_actual_201",
        activation["status"] == "ACTIVE"
        and activation["tenant_id"] == tenant
        and activation["project_workspace_id"] == workspace
        and last["id"] == activation["id"]
        and last["role"] == "asset_approver"
        and last["action"] == "Activar activo por decisión explícita"
        and last["path"]
        == f"{prefix}/candidates/{activation['activated_candidate_id']}/activate"
        and last["status"] == 201,
    )
    proof.check(
        "exact_52_multiattempt_steps",
        len(authoring) == 30
        and len(all_steps) == 52
        and cut["prior_ui_steps"] == all_steps
        and guard["prior_ui_mutation_count"] == 52,
    )
    proof.check(
        "all_required_ui_actions_exact_cardinality",
        Counter(item["action"] for item in all_steps) == EXPECTED_ACTION_COUNTS,
    )
    proof.check(
        "all_ui_commands_bounded_success",
        all(
            item["status"] in {200, 201}
            and (
                item["path"].startswith(prefix + "/")
                or item["path"].startswith("/api/v1/asset-information/admin/")
            )
            for item in all_steps
        ),
    )
    trace_receipts = []
    for label, source, summary_path, expected_steps in (
        ("a3", a3, a3_path, provenance),
        ("a4", a4, a4_path, authoring),
    ):
        receipts = proof.traces(summary_path.parent / "trace.zip")
        actual_http = domain_commands(source["api_responses"])
        expected = [dict(item, method="POST") for item in expected_steps]
        proof.check(
            label + "_actual_trace_and_http_receipts",
            receipt_counts(receipts) == receipt_counts(expected)
            and receipt_counts(actual_http) == receipt_counts(expected),
            {"trace": len(receipts), "http": len(actual_http)},
        )
        trace_receipts.extend(receipts)
    proof.check(
        "52_actual_concurrent_idempotent_requests",
        len(trace_receipts) == 52
        and all(
            item["local_origin"]
            and re.fullmatch(r'"\d+"', item["if_match"] or "")
            and item["idempotency_present"]
            for item in trace_receipts
        ),
    )

    historical_errors = [
        item for item in a3["api_responses"] if not 200 <= item["status"] < 300
    ]
    proof.check(
        "historical_errors_explicitly_bounded",
        len(historical_errors) == 2
        and all(
            item["method"] == "GET"
            and item["path"] == prefix + "/reference-targets"
            and item["status"] == 500
            for item in historical_errors
        )
        and len(a3["console_errors"]) == 2
        and a3["errors"] == [],
    )
    repaired_pickers = {
        kind: any(
            item["method"] == "GET"
            and item["path"] == prefix + "/reference-targets"
            and item["status"] == 200
            and item.get("query") == "?target_kind=" + kind
            for item in a4["api_responses"]
        )
        for kind in ("FACILITY", "GEOGRAPHIC_WORKSPACE")
    }
    proof.check(
        "historical_picker_500s_closed",
        all(repaired_pickers.values())
        and observed4["facility_geography_regression_retested_200_without_mutation"]
        is True,
    )
    proof.check(
        "a4_and_final_cut_http_clean",
        all(
            200 <= item["status"] < 300
            for source in (a4, cut)
            for item in source["api_responses"]
        )
        and a4["console_errors"] == []
        and a4["errors"] == []
        and cut["console_errors"] == []
        and cut["errors"] == [],
    )

    for view, previous_key in (
        ("Asset Register", "asset"),
        ("Operations Acceptance", "operations_acceptance"),
        ("External Adoption", "cmms_adoption"),
        ("CMMS Exports", "cmms_export"),
    ):
        proof.check(
            "unchanged_ui_record_" + previous_key,
            current[view] == observed4[previous_key],
        )
    asset, acceptance, adoption = (
        current[name]
        for name in ("Asset Register", "Operations Acceptance", "External Adoption")
    )
    package, export = current["CMMS Packages"], current["CMMS Exports"]
    proof.check(
        "actual_active_asset_identity",
        asset["id"] == activation["id"]
        and asset["activated_candidate_id"] == activation["activated_candidate_id"]
        and asset["source_hash"] == activation["source_hash"]
        and asset["current_version_id"] == activation["current_version_id"]
        and asset["status"] == "ACTIVE"
        and asset["tenant_id"] == tenant
        and asset["project_workspace_id"] == workspace,
    )
    proof.check(
        "accepted_and_adopted_exact_current_subject",
        acceptance["asset_id"] == asset["id"]
        and adoption["status"] == "ADOPTED"
        and package["status"] == "ADOPTED"
        and package["id"] == adoption["package_id"] == export["package_id"]
        and package["snapshot_hash"]
        == adoption["package_snapshot_hash"]
        == export["snapshot_hash"]
        and package["profile_id"]
        == adoption["profile_id"]
        == observed4["cmms_profile"]["id"]
        and package["version"] == adoption["package_version"] + 1
        and package["tenant_id"] == tenant
        and package["project_workspace_id"] == workspace,
    )
    users = fixture["user_ids"]
    proof.check(
        "independent_operational_decisions",
        asset["activated_by"] == users["asset_approver"]
        and acceptance["prepared_by"] == users["operations_preparer"]
        and acceptance["accepted_by"] == users["operations_acceptor"]
        and acceptance["prepared_by"] != acceptance["accepted_by"]
        and package["prepared_by"] == users["cmms_preparer"]
        and package["approved_by"] == users["cmms_approver"]
        and package["prepared_by"] != package["approved_by"]
        and adoption["created_by"] == users["cmms_adopter"]
        and adoption["created_by"] != package["prepared_by"],
    )
    artifact = cut_path.parent / "cmms-existing-controlled-export.json"
    artifact_json = proof.json(artifact)
    proof.check(
        "unchanged_controlled_export_not_import",
        proof.digest(artifact) == export["sha256"]
        and len(proof.read(artifact)) == export["byte_count"]
        and artifact_json["import_success"] is False
        and current["export_did_not_import"] is True
        and observed4["export_did_not_import"] is True,
    )
    proof.check(
        "explicit_not_automatic_boundaries",
        observed4["assessment_did_not_activate"] is True
        and observed4["readiness_did_not_accept_operations"] is True
        and observed4["OPERATIONS_readiness"] == "READY"
        and observed4["CMMS_readiness"] == "READY",
    )

    receipts = cut["api_responses"]
    opens = [
        item
        for item in receipts
        if item["method"] == "POST"
        and item["path"] == f"/api/v1/workspaces/{workspace}/open"
    ]
    auth = [
        item
        for item in receipts
        if item["method"] == "POST" and item["path"] == "/api/v1/auth/login"
    ]
    proof.check(
        "final_cut_zero_o4a_commands",
        domain_commands(receipts) == [] and current["no_domain_mutations"] is True,
    )
    proof.check(
        "only_explicit_ui_bookkeeping_writes",
        len(opens) == 8
        and len(auth) == 1
        and all(allowed_ui_request(item, workspace) for item in receipts)
        and opens == current["ui_navigation_bookkeeping"],
    )
    proof.check(
        "66_advertised_views_from_a4_not_reinvented",
        len(observed4["assets_advertised_views_reviewed"]) == 38
        and len(set(observed4["assets_advertised_views_reviewed"])) == 38
        and len(observed4["operations_advertised_views_reviewed"]) == 28
        and len(set(observed4["operations_advertised_views_reviewed"])) == 28,
    )
    mobile = {key: current.get(key) for key in MOBILE_VIEWS}
    proof.check(
        "five_current_mobile_views_no_horizontal_overflow",
        all(value == {"width": 390, "scroll": 390} for value in mobile.values()),
    )
    for view, filename in MOBILE_VIEWS.items():
        data = proof.read(cut_path.parent / filename)
        proof.check(
            "png_evidence_" + view,
            data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) > 1000,
        )
    mobile_failure_path = proof.summary(args.mobile_failure)
    mobile_failure = proof.json(mobile_failure_path)
    overflow_log = clean_log(
        proof.read(mobile_failure_path.parent / "playwright.log").decode("utf-8-sig")
    )
    proof.check(
        "historical_real_overflow_preserved_and_closed",
        mobile_failure["passed"] is False
        and mobile_failure["stage"] == "READ_ONLY_MOBILE_LAYOUT"
        and "horizontal overflow" in overflow_log
        and re.search(r"Received:\s+787", overflow_log) is not None
        and all(value == {"width": 390, "scroll": 390} for value in mobile.values()),
    )
    proof.check(
        "trace_and_history_current_ui_queries",
        any(
            item["method"] == "GET"
            and item["path"] == prefix + "/trace"
            and item["status"] == 200
            for item in receipts
        )
        and any(
            item["method"] == "GET"
            and item["path"] == prefix + "/history"
            and item["status"] == 200
            for item in receipts
        )
        and {item["view"] for item in cut["visited_views"]}.issuperset(
            {"Trace", "History"}
        ),
    )
    junit = ET.fromstring(proof.read(cut_path.parent / "junit.xml"))
    cases = list(junit.iter("testcase"))
    proof.check(
        "final_cut_real_runner_pass",
        len(cases) == 1
        and not any(
            list(case.iter(tag))
            for case in cases
            for tag in ("failure", "error", "skipped")
        )
        and re.search(
            r"\b1 passed\b",
            clean_log(
                proof.read(cut_path.parent / "playwright.log").decode("utf-8-sig")
            ),
        )
        is not None,
    )

    before, after = (
        proof.json(cut_path.parent / name)
        for name in ("source-hashes-before.json", "source-hashes-after.json")
    )
    proof.check(
        "source_snapshot_integrity",
        before["file_count"]
        == len(before["files"])
        == after["file_count"]
        == len(after["files"])
        and compact_hash(before["files"]) == before["sha256"]
        and compact_hash(after["files"]) == after["sha256"]
        and before["files"] == after["files"]
        and before["sha256"] == after["sha256"]
        and cut["source_snapshot_before_sha256"] == before["sha256"]
        and cut["source_snapshot_after_sha256"] == after["sha256"]
        and cut["source_snapshot_file_count"] == before["file_count"],
    )
    scope = source_inventory(proof.root)
    inventory_delta = {
        "unrecorded_current_files": sorted(scope - after["files"].keys()),
        "missing_current_files": sorted(after["files"].keys() - scope),
    }
    current_files = {}
    for relative in after["files"]:
        filename = (proof.root / relative).resolve()
        filename.relative_to(proof.root)
        current_files[relative] = (
            sha256(filename.read_bytes()) if filename.is_file() else None
        )
    changes = map_delta(after["files"], current_files)
    proof.check(
        "strict_current_source_inventory",
        not any(inventory_delta.values()),
        inventory_delta,
    )
    proof.check(
        "strict_current_source_hashes_no_rebaseline", not any(changes.values()), changes
    )
    source_text = (proof.root / "frontend/e2e/asset-information.spec.ts").read_text(
        "utf-8"
    )
    banned = [
        pattern
        for pattern in (
            r"\b(?:page|context)\.request\b",
            r"\brequest\.(?:post|put|patch|delete)\s*\(",
            r"\.route\s*\(",
            r"\blocalStorage\.setItem\s*\(",
            r"\bfetch\s*\(",
        )
        if re.search(pattern, source_text)
    ]
    proof.check(
        "pinned_browser_spec_has_no_api_shortcut_or_route_mock", not banned, banned
    )

    expected_native = fixture["native_signatures_before_browser"]
    proof.check(
        "native_sql_read_only_proof_scope",
        native["status"] == "PASS"
        and native["read_only"] is True
        and native["database"] == DATABASE
        and native["ordinary_database_used"] is False
        and native["tenant_id"] == tenant
        and native["workspace_id"] == workspace
        and native["fixture_sha256"] == fixture_hash,
    )
    proof.check(
        "all_68_native_tables_unchanged",
        len(expected_native) == 68
        and native["native_before"] == expected_native
        and native["native_after"] == expected_native
        and native["changed_tables"] == []
        and native["native_unchanged"] is True,
    )
    proof.check(
        "native_after_is_after_domain_chain",
        datetime.fromisoformat(native["observed_at"])
        >= datetime.fromisoformat(a4["finished_at"]),
    )
    proof.check(
        "all_consumed_artifacts_still_immutable",
        all(
            sha256(item.read_bytes()) == digest
            for item, (_, digest) in proof.inputs.items()
        ),
    )
    passed = all(item["passed"] for item in proof.checks)
    return {
        "status": "PASS" if passed else "FAIL",
        "observed_at": datetime.now(UTC).isoformat(),
        "read_only_composer": True,
        "sql_connections_opened": 0,
        "network_calls": 0,
        "composer_source_sha256": sha256(Path(__file__).read_bytes()),
        "tenant_id": tenant,
        "workspace_id": workspace,
        "database": DATABASE,
        "ordinary_database_used": False,
        "method": "Multi-attempt UI chain: A3 authored 22 actual domain commands (21 logged steps plus the real activation201 receipt), A4 authored30. The final cut issued0 O4A commands. Historical attempts remain failed; no fresh52-command pass is invented.",
        "authoring": {
            "a3_domain_commands": 22,
            "a4_domain_commands": 30,
            "total": len(all_steps),
            "required_distinct_actions": len(REQUIRED_ACTIONS),
            "actual_concurrency_receipts": trace_receipts,
        },
        "final_read_only_cut": {
            "path": cut_path.relative_to(proof.root).as_posix(),
            "finished_at": cut["finished_at"],
            "new_o4a_commands": len(domain_commands(receipts)),
            "ui_authentication_posts": len(auth),
            "ui_workspace_open_posts": len(opens),
            "bookkeeping_is_not_all_get": True,
            "http_errors": [
                item for item in receipts if not 200 <= item["status"] < 300
            ],
            "mobile": mobile,
        },
        "current_state": {
            "asset_id": asset["id"],
            "asset_status": asset["status"],
            "asset_current_version_id": asset["current_version_id"],
            "operations_acceptance_id": acceptance["id"],
            "cmms_package_id": package["id"],
            "cmms_package_status": package["status"],
            "adoption_id": adoption["id"],
            "export_sha256": export["sha256"],
            "export_import_success_flag": artifact_json["import_success"],
        },
        "historical_issues": [
            {
                "attempt": a3_path.parent.name,
                "passed": False,
                "http_errors": historical_errors,
                "console_errors": len(a3["console_errors"]),
                "closure": "A4 exact FACILITY and GEOGRAPHIC_WORKSPACE query receipts200",
                "picker_retests": repaired_pickers,
            },
            {
                "attempt": a4_path.parent.name,
                "passed": False,
                "closure": "Responsive selector used instead of hidden desktop navigation",
            },
            {
                "attempt": mobile_failure_path.parent.name,
                "passed": False,
                "actual_scroll_width": 787,
                "viewport_width": 390,
                "closure": "Final cut five mobile views all390; original failure retained",
            },
        ],
        "source_context": {
            "cut_source_sha256": after["sha256"],
            "current_source_sha256_in_cut_order": compact_hash(current_files),
            "file_count": after["file_count"],
            "inventory_delta": inventory_delta,
            "hash_delta": changes,
            "auto_rebaseline": False,
        },
        "native_business_preservation": {
            "proof": native_path.relative_to(proof.root).as_posix(),
            "observed_at": native["observed_at"],
            "tables": len(expected_native),
            "unchanged": (
                native["native_before"] == native["native_after"] == expected_native
                and native["changed_tables"] == []
                and native["native_unchanged"] is True
            ),
        },
        "checks": proof.checks,
        "failed_checks": [item for item in proof.checks if not item["passed"]],
        "artifacts": proof.input_index(),
    }


class PureComposerTests(unittest.TestCase):
    def test_exact_cardinality_is_52(self):
        self.assertEqual(sum(EXPECTED_ACTION_COUNTS.values()), 52)
        self.assertEqual(len(REQUIRED_ACTIONS), 45)

    def test_map_delta_never_rebaselines(self):
        self.assertEqual(
            map_delta({"old": "a", "same": "x"}, {"same": "y", "new": "z"}),
            {
                "added": ["new"],
                "removed": ["old"],
                "changed": ["same"],
            },
        )

    def test_snapshot_order_is_preserved(self):
        self.assertNotEqual(
            compact_hash({"b": "2", "a": "1"}), compact_hash({"a": "1", "b": "2"})
        )

    def test_only_exact_same_workspace_bookkeeping(self):
        allowed = {
            "method": "POST",
            "status": 200,
            "path": "/api/v1/workspaces/5/open",
            "route": "/workspaces/5/asset-information",
        }
        self.assertTrue(allowed_ui_request(allowed, 5))
        self.assertFalse(
            allowed_ui_request(
                allowed | {"route": "/workspaces/6/asset-information"}, 5
            )
        )
        self.assertFalse(
            allowed_ui_request(
                allowed | {"path": "/api/v1/asset-information/projects/5/candidates"}, 5
            )
        )
        self.assertFalse(allowed_ui_request(allowed | {"status": 500}, 5))

    def test_actual_activation_required(self):
        self.assertEqual(
            activation_response(
                'Error: LOCATION_CANDIDATE/Activar activo por decisión explícita: {"id":3}\n'
            ),
            {"id": 3},
        )
        with self.assertRaises(ValueError):
            activation_response("No activation response available")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--fixture", default="browser-fixtures/fresh-browser-01-20261127/fixture.json"
    )
    parser.add_argument("--attempt3", default="chromium-attempt03-20261127")
    parser.add_argument("--attempt4", default="chromium-attempt04-20261127")
    parser.add_argument(
        "--mobile-failure", default="chromium-attempt05-readonly-20261128"
    )
    parser.add_argument("--cut", default="chromium-attempt07-readonly-20261128")
    parser.add_argument(
        "--native-after", default="browser-native-after-20261128/result.json"
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="New JSON report; existing files are never overwritten",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run five pure tests; no app imports, SQL or network",
    )
    args = parser.parse_args(argv)
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(PureComposerTests)
        )
        return 0 if result.wasSuccessful() else 1
    try:
        result = compose(args)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ET.ParseError,
        zipfile.BadZipFile,
    ) as error:
        result = {
            "status": "FAIL",
            "read_only_composer": True,
            "sql_connections_opened": 0,
            "network_calls": 0,
            "input_error": f"{type(error).__name__}: {error}",
            "observed_at": datetime.now(UTC).isoformat(),
        }
    serialized = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        output = args.output if args.output.is_absolute() else args.root / args.output
        output = output.resolve()
        output.relative_to((args.root / QA_RELATIVE).resolve())
        if output.exists():
            parser.error(f"Preserve existing proof; choose a new output path: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(serialized + "\n")
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "report": str(output),
                    "failed_checks": [
                        item["check"] for item in result.get("failed_checks", [])
                    ],
                },
                ensure_ascii=False,
            )
        )
    else:
        print(serialized)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
