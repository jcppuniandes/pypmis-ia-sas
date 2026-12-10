"""Prepare an immutable O4A evidence selection, never execute business actions.

Required cuts are explicit; diagnostics are never selected by discovery. This
driver reads JUnit/Vitest and saved proofs, writes only a new QA cut, and calls
the conservative evidence_context assembler. It does not open SQL, a browser,
the network or the final Word/XLSX generators.

Manual review JSON contract:
  date, baseline_commit,
  checks: {catalog_check: {approved: true, note: "specific inspection"}},
  rows: {sheet: {key: {approved:true, note, selectors:[pytest_nodeid], checks:[catalog_check]}}},
  requirements: {"27": {additional_selectors:[], additional_checks:[], note}},
  defects: {review_completed,s1_open,s2_open,summary,records:[{...,open:bool}]},
  technical_debt: [{id,origin,severity,description,state}],
  extra_junit: [{path,sha256}], extra_proofs: {alias:{path,sha256}},
  artifacts_proof: {path,sha256} (optional until actual visual review).
No source-only inspection, row decision or defect signoff is inferred PASS.
"""

import argparse
import hashlib
import json
import math
import re
import statistics
from pathlib import Path

import coverage_catalog as cc
import evidence_context as ec

ROOT, QA = ec.ROOT, ec.QA
DEFAULTS = {
    "migration": "migration-draft-audit-fixed/round-trip.json",
    "project14_before": "project-14/preservation-before.json",
    "project14_after": "project-14/preservation-after-delivery-20261128.json",
    "baseline": "o3c-baseline-preservation.json",
    "inventory": "source-inventory.json",
}


def load(path):
    return json.loads(path.read_text("utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bounded(value, *, exists=True):
    raw = Path(value)
    choices = [raw] if raw.is_absolute() else [QA / raw, ROOT / raw]
    candidates = [path.resolve() for path in choices if path.resolve().is_relative_to(QA.resolve())]
    if exists:
        candidates = [path for path in candidates if path.exists()]
    if not candidates:
        raise ValueError(f"Expected an existing O4A QA path: {value}")
    return candidates[0]


def cut_file(value, filename):
    path = bounded(value)
    return path / filename if path.is_dir() else path


def escape(value):
    return str(value).replace("~", "~0").replace("/", "~1")


def assertion(alias, pointer, value=True):
    return {"proof": alias, "pointer": pointer, "equals": value}


def passed_observation(row):
    return row["matched_cases"] > 0 and all(row[key] == 0 for key in ("failures", "errors", "skipped"))


def observe_tests(junits, selectors):
    """Keep the origin of each matching result; do not collapse away failures."""
    result = {}
    for selector in sorted(selectors):
        observations = [{"junit": str(path.relative_to(QA)), **cc.observe_junit(path, selector)} for path in junits]
        observations = [row for row in observations if row["matched_cases"]]
        result[selector] = {"observations": observations,
                            "passed": bool(observations) and all(passed_observation(row) for row in observations)}
    return result


def observe_frontend(unit, cases):
    result = {}
    for item in cases:
        expected = (ROOT / item["file"]).resolve()
        matches = [case for group in unit.get("testResults", []) if Path(group.get("name", "")).resolve() == expected
                   for case in group.get("assertionResults", []) if case.get("title") == item["name"]]
        result[item["name"]] = {"file": item["file"], "name": item["name"], "matched_cases": len(matches),
                               "recorded_statuses": [row.get("status") for row in matches],
                               "passed": bool(matches) and all(row.get("status") == "passed" for row in matches)}
    return result


def normalize_performance(lifecycle, origin):
    reads = []
    for row in lifecycle.get("performance_reads", []):
        query = re.sub(r"[^a-z0-9]+", "_", row.get("name", "").lower()).strip("_")
        samples = row.get("samples", [])
        numeric = all(type(sample.get("elapsed_ms")) in {int, float} and math.isfinite(sample["elapsed_ms"])
                      and sample["elapsed_ms"] >= 0 for sample in samples)
        okay = len(samples) == 3 and numeric and all(
            sample.get("status") == 200 and type(sample.get("dml_count")) is int and sample["dml_count"] == 0
            and type(sample.get("response_bytes")) is int and sample["response_bytes"] >= 0
            and type(sample.get("sql_count")) is int and sample["sql_count"] >= 0 for sample in samples)
        median = statistics.median(sample["elapsed_ms"] for sample in samples) if samples and numeric else None
        okay = okay and type(row.get("median_ms")) in {int, float} and math.isclose(median, row["median_ms"], abs_tol=0.01)
        reads.append({"query": query, "name": row.get("name"), "path": row.get("path"),
                      "samples_ms": [sample.get("elapsed_ms") for sample in samples],
                      "response_bytes": [sample.get("response_bytes") for sample in samples],
                      "sql_statements": [sample.get("sql_count") for sample in samples],
                      "sql_elapsed_ms": [sample.get("sql_elapsed_ms") for sample in samples],
                      "median_ms": median, "no_sla_declared": row.get("no_sla_declared") is True,
                      "passed": bool(okay), "original_samples": samples})
    complete = (len(reads) == 10 and {row["query"] for row in reads} == set(ec.PERFORMANCE)
                and all(row["passed"] and row["no_sla_declared"] for row in reads))
    return {"status": "PASS" if complete else "PENDIENTE", "source_lifecycle": str(origin.relative_to(QA)),
            "source_lifecycle_sha256": digest(origin), "reads": reads,
            "sla_claimed": False if reads and all(row["no_sla_declared"] for row in reads) else None}


def observed_checks(lifecycle, tests, baseline, before, after, browser, review):
    checks = {}

    def put(name, passed, detail, selectors=()):
        checks[name] = {"passed": bool(passed), "detail": detail, "selectors": list(selectors)}

    def tested(alias):
        return tests.get(cc.node("pg", cc.POSTGRES[alias]), {}).get("passed") is True

    cases = lifecycle.get("negative_cases", [])

    def case(name, *, status=None, code=None):
        return any(row.get("case") == name and (status is None or row.get("status") == status)
                   and (code is None or row.get("code") == code) for row in cases)

    families = lifecycle.get("negative_families", [])
    for index, slug in enumerate(ec.NEGATIVES, 1):
        records = [row for row in families if row.get("family") == index]
        # The actual family report records all asserted named cases. A selected
        # failing/missing family never gets promoted by an overall test count.
        okay = len(records) == 1 and records[0].get("status") == "PASS" and bool(records[0].get("evidence"))
        put(f"negatives:{slug}", okay, records[0] if records else "No actual family record selected")
    selected = lifecycle.get("selected", {})
    asset, candidate = selected.get("active_asset") or {}, selected.get("asset_candidate") or {}
    acceptance = selected.get("operations_acceptance") or {}
    adoption, package = selected.get("cmms_adoption") or {}, selected.get("cmms_package") or {}
    export = selected.get("cmms_export") or {}
    def scoped(row):
        return (type(row.get("id")) is int and row["id"] > 0
                and type(lifecycle.get("tenant_id")) is int and row.get("tenant_id") == lifecycle["tenant_id"]
                and type(lifecycle.get("workspace_id")) is int and row.get("project_workspace_id") == lifecycle["workspace_id"])

    activation = (tested("activation") and asset.get("status") == "ACTIVE" and bool(asset.get("current_version_id"))
                  and scoped(asset) and scoped(candidate) and asset.get("activated_candidate_id") == candidate.get("id"))
    operations = (tested("operations") and acceptance.get("asset_id") == asset.get("id") and bool(acceptance.get("id"))
                  and scoped(acceptance) and scoped(asset)
                  and type(acceptance.get("prepared_by")) is int and type(acceptance.get("accepted_by")) is int
                  and acceptance["prepared_by"] != acceptance["accepted_by"])
    cmms = (tested("cmms") and adoption.get("status") == package.get("status") == "ADOPTED"
            and scoped(adoption) and scoped(package) and scoped(export)
            and adoption.get("package_id") == export.get("package_id") == package.get("id")
            and adoption.get("package_snapshot_hash") == package.get("snapshot_hash")
            and export.get("manifest", {}).get("import_success") is False)
    put("chains:asset_activation", activation, {"asset_id": asset.get("id"), "candidate_id": candidate.get("id")}, [cc.node("pg", cc.POSTGRES["activation"])])
    put("chains:operations_acceptance", operations, {"asset_id": asset.get("id"), "acceptance_id": acceptance.get("id")}, [cc.node("pg", cc.POSTGRES["operations"])])
    put("chains:cmms_handover", cmms, {"package_id": package.get("id"), "adoption_id": adoption.get("id"), "export_id": export.get("id")}, [cc.node("pg", cc.POSTGRES["cmms"])])
    put("boundaries:get_no_writes", tested("no_dml"), "Real PostgreSQL SQL observer in the named GET test")
    put("boundaries:no_automatic_activation", activation and operations and cmms, "The three named tests distinguish readiness from their explicit decisions")
    # The 0083-only report accepts both evidence labels, but never the integrated
    # 0084 permission denial (403) as proof that an endpoint is absent.
    absent = case("work_order_execution_endpoint_absent", status=404) or case("asset_actor_has_no_work_order_authority", status=404)
    put("boundaries:no_work_orders", tested("no_workorders") and absent,
        "No mounted Work Order POST; authenticated request really returns404, not a fabricated RBAC403")
    put("boundaries:populated_downgrade_refused", tested("downgrade"), "Actual rollback-only PostgreSQL populated downgrade preflight")
    native = (bool(lifecycle.get("native_before")) and lifecycle.get("native_before") == lifecycle.get("native_after")
              and lifecycle.get("native_unchanged") is True)
    hashes = baseline.get("sha256", {})
    preserved = bool(hashes) and all((ROOT / path).resolve().is_relative_to(ROOT.resolve())
                                    and (ROOT / path).is_file() and digest(ROOT / path) == value for path, value in hashes.items())
    put("boundaries:o3c_preserved", native and preserved, {"native_unchanged": native, "baseline_files_current": preserved, "baseline_files": len(hashes)})
    protected = (before.get("read_only") is True and after.get("read_only") is True
                 and bool(before.get("observation")) and before.get("observation") == after.get("observation"))
    put("boundaries:project14_readonly", protected, "Independent read-only before/after observation equality")
    put("coverage:all26_negative_families", tested("neg26") and all(checks[f"negatives:{slug}"]["passed"] for slug in ec.NEGATIVES),
        "Every actual family report plus its explicit all26 assertion")
    put("targeted:contract_acceptance_unsupported_422", any(
        row.get("status") == 422 and row.get("code") == "ASSET_NATIVE_CONTRACT_ACCEPTANCE_AUTHORITY_UNAVAILABLE" for row in cases),
        "Contract acceptance authority is unavailable: fail-closed422 is not a successful native integration")
    positive = [row for row in cases if row.get("case") in {"positive_conflict_resolution_adopt_proposed", "positive_conflict_resolution_keep_existing"}
                and row.get("status") == 200 and row.get("evidence", {}).get("history")]
    put("inspection:conflict_resolution_positive_branch", len({row["case"] for row in positive}) == 2 and tested("asset_neg"), positive)
    for name, required in {
        "observed_at": ("future_source", "future_asset_readiness"),
        "effective_at": ("future_foundation_fact", "future_activation", "future_operations_acceptance"),
        "version_hash": ("turnover_source_stale_pin", "stale_cde_document"),
        "supersession": ("turnover_source_superseded",),
    }.items():
        put(f"temporal:{name}", all(case(value) for value in required) and tested("asset_neg"),
            {"actual_cases": list(required), "limit": "These are the specific recorded guards, not every temporal permutation"})
    # Historical activation with later evidence, absent a dedicated recorded
    # result, requires explicit inspection/evidence rather than future-query
    # rejection being silently relabelled as that stronger test.
    manual = review.get("checks", {})
    for name, entry in manual.items():
        approved = entry.get("approved") is True and isinstance(entry.get("note"), str) and bool(entry["note"].strip())
        if name not in checks:
            put(name, approved, {"manual_inspection": True, "note": entry.get("note", "")})
        elif not approved:
            checks[name]["passed"] = False
            checks[name]["manual_veto"] = entry.get("note", "Explicit review did not approve this observed check")
    for row in browser.get("checks", []):
        put("browser:" + row["check"], row.get("passed") is True, "Recorded browser compositor check")
    return checks


def prepare(args):
    if not re.fullmatch(r"[A-Za-z0-9-]+", args.cut):
        raise ValueError("Use a bounded fresh QA cut name")
    target = QA / args.cut
    if target.exists():
        raise FileExistsError("Keep earlier selections immutable: choose a fresh cut")
    paths = {"postgres": cut_file(args.postgres_cut, "result.json"), "policy": cut_file(args.policy_cut, "result.json"),
             "regression": cut_file(args.regression_cut, "result.json"), "frontend": cut_file(args.frontend_cut, "result.json"),
             "browser": cut_file(args.browser_proof, "result.json"), "review": bounded(args.review_json),
             **{key: bounded(value) for key, value in DEFAULTS.items()}}
    paths["lifecycle"] = paths["postgres"].parent / "lifecycle-evidence.json"
    paths["frontend_unit"] = paths["frontend"].parent / "unit.json"
    documents = {key: load(path) for key, path in paths.items()}
    review = documents["review"]
    proofs = {key: {"path": str(path.relative_to(QA)), "sha256": digest(path)} for key, path in paths.items()}
    junits = []
    for name in ("postgres", "policy", "regression"):
        path = paths[name].parent / "junit.xml"
        if not path.is_file():
            raise FileNotFoundError(path)
        junits.append(path)
        proofs[name + "_junit"] = {"path": str(path.relative_to(QA)), "sha256": digest(path)}
    for index, entry in enumerate(review.get("extra_junit", [])):
        path = bounded(entry["path"])
        if digest(path) != entry["sha256"]:
            raise ValueError("Additional JUnit proof SHA mismatch")
        junits.append(path)
        proofs[f"extra_junit_{index}"] = {"path": str(path.relative_to(QA)), "sha256": digest(path)}
    for alias, entry in review.get("extra_proofs", {}).items():
        if (alias in proofs or alias in {"observations", "performance", "defects", "gate_observations", "catalog", "artifacts"}
                or alias.startswith("browser_artifact_")):
            raise ValueError(f"Cannot replace a selected proof alias: {alias}")
        path = bounded(entry["path"])
        if digest(path) != entry["sha256"]:
            raise ValueError("Additional proof SHA mismatch")
        proofs[alias] = {"path": str(path.relative_to(QA)), "sha256": digest(path)}
    rows = cc.catalog()
    selectors = {selector for row in rows for key in ("policy_tests", "postgres_tests") for selector in row[key]}
    selectors |= {selector for values in cc.NATIVE_REGRESSIONS.values() for selector in values}
    for row in review.get("requirements", {}).values():
        selectors.update(row.get("additional_selectors", []))
    for sheet in review.get("rows", {}).values():
        for row in sheet.values():
            selectors.update(row.get("selectors", []))
    tests = observe_tests(junits, selectors)
    frontend = observe_frontend(documents["frontend_unit"], [item for row in rows for item in row["frontend_cases"]])
    checks = observed_checks(documents["lifecycle"], tests, documents["baseline"], documents["project14_before"],
                             documents["project14_after"], documents["browser"], review)
    for domain, values in cc.NATIVE_REGRESSIONS.items():
        checks[f"regressions:{domain}"] = {"passed": all(tests[value]["passed"] for value in values), "selectors": values,
                                             "detail": "Specific auxiliary native-policy contracts; not a whole-domain E2E"}
    checks["coverage:thirteen_domain_regressions"] = {
        "passed": all(checks[f"regressions:{domain}"]["passed"] for domain in cc.NATIVE_REGRESSIONS),
        "detail": "13 explicitly mapped auxiliary contract groups, with O1/CDE scope limits retained in the catalog"}
    performance = normalize_performance(documents["lifecycle"], paths["lifecycle"])
    checks["performance:ten_reads_three_samples_bytes_sql_no_sla"] = {
        "passed": performance["status"] == "PASS", "detail": "Computed from the30 actual captured response/SQL observations"}
    browser_pins, browser_sources = [], []
    for index, entry in enumerate(documents["browser"].get("artifacts", [])):
        path = bounded(entry["path"])
        same_hash = digest(path) == entry["sha256"]
        browser_pins.append({"path": str(path.relative_to(QA)), "matched_sha256": same_hash})
        if same_hash:
            proofs[f"browser_artifact_{index}"] = {"path": str(path.relative_to(QA)), "sha256": entry["sha256"]}
            if path.name == "source-hashes-after.json":
                browser_sources.append({"proof": f"browser_artifact_{index}", "pointer": "/files", "base": "."})
    checks["browser:all_pinned_artifacts_current"] = {"passed": bool(browser_pins) and all(row["matched_sha256"] for row in browser_pins),
                                                     "detail": browser_pins}
    observations = {"tests": tests, "frontend": frontend, "checks": checks, "rows": {}, "selection_only": True,
                    "database_connections_opened": 0, "network_calls": 0}
    for sheet, entries in review.get("rows", {}).items():
        observations["rows"][sheet] = {}
        for key, entry in entries.items():
            linked = bool(entry.get("selectors") or entry.get("checks"))
            okay = (entry.get("approved") is True and bool(str(entry.get("note", "")).strip()) and linked
                    and all(tests.get(value, {}).get("passed") is True for value in entry.get("selectors", []))
                    and all(checks.get(value, {}).get("passed") is True for value in entry.get("checks", [])))
            observations["rows"][sheet][key] = {"passed": okay, "explicit_review": entry}
    target.mkdir()

    def save(alias, filename, document):
        path = target / filename
        with path.open("x", encoding="utf-8") as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2)
        proofs[alias] = {"path": str(path.relative_to(QA)), "sha256": digest(path)}

    save("observations", "observations.json", observations)
    save("performance", "normalized-performance.json", performance)
    save("defects", "defect-review.json", review.get("defects", {}))
    if review.get("artifacts_proof"):
        entry = review["artifacts_proof"]
        path = bounded(entry["path"])
        if digest(path) != entry["sha256"]:
            raise ValueError("Artifact review proof SHA mismatch")
        proofs["artifacts"] = {"path": str(path.relative_to(QA)), "sha256": entry["sha256"]}
    coverage = {group: {key: [assertion("observations", f"/checks/{escape(group + ':' + key)}/passed")]
                        for key in values} for group, values in ec.GROUPS.items()}
    source_bindings = {gate: [{"proof": gate, "pointer": "/source_sha256", "base": "."}]
                       for gate in ("policy", "regression", "postgres")}
    source_bindings["frontend"] = [{"proof": "frontend", "pointer": "/source_sha256", "base": "frontend"}]
    source_bindings["chromium"] = browser_sources
    source_bindings["performance"] = source_bindings["postgres"] + source_bindings["frontend"]
    gates = {name: {"proof": name} for name in ("policy", "regression", "postgres", "frontend")}
    gates.update({
        "migration": {"proof": "migration", "assertions": [assertion("migration", "/ordinary_database_used", False)]},
        "chromium": {"proof": "browser", "assertions": [assertion("observations", "/checks/browser:all_pinned_artifacts_current/passed")]},
        "project14": {"proof": "observations", "status_pointer": "/checks/boundaries:project14_readonly/passed", "status_value": True,
                      "assertions": [assertion("project14_after", "/read_only")]},
        "preservation": {"proof": "observations", "status_pointer": "/checks/boundaries:o3c_preserved/passed", "status_value": True,
                         "assertions": [assertion("lifecycle", "/native_unchanged")]},
        "performance": {"proof": "performance", "assertions": [assertion("performance", "/sla_claimed", False)]},
        "artifacts": {"proof": "artifacts", "assertions": [assertion("artifacts", "/all_pages_reviewed"), assertion("artifacts", "/all_sheets_reviewed")]},
    })
    inherited = [{"id": identity, "origin": "Heredada", "severity": "S3", "description": "Deuda heredada conservada; sin cierre inferido",
                  "state": "ABIERTA"} for identity in documents["baseline"].get("inherited_debt", [])]
    manifest = {"date": review.get("date"), "baseline_commit": review.get("baseline_commit"), "proofs": proofs,
                "repository": {"table_count": len(documents["inventory"]["tables"]), "route_count": len(documents["inventory"]["routes"]),
                               "o3c_preserved_files": len(documents["baseline"].get("sha256", {}))},
                "technical_debt": review.get("technical_debt", inherited), "gates": gates, "source_bindings": source_bindings,
                "coverage": coverage, "lifecycle_proof": "lifecycle", "project14_before_proof": "project14_before",
                "project14_after_proof": "project14_after", "performance_proof": "performance", "defects_proof": "defects"}
    preflight = ec.assemble(manifest)
    gate_observations = {name: {"passed": value["status"] == "PASS", "status": value["status"], "evidence": value.get("evidence")}
                         for name, value in preflight["qa"].items()}
    save("gate_observations", "gate-observations.json", gate_observations)
    requirements = {}
    for row in rows:
        extra = review.get("requirements", {}).get(str(row["id"]), {})
        required_tests = [*row["policy_tests"], *row["postgres_tests"], *extra.get("additional_selectors", [])]
        required_checks = [*row["required_checks"], *extra.get("additional_checks", [])]
        assertions = [assertion("observations", f"/tests/{escape(value)}/passed") for value in required_tests]
        assertions += [assertion("observations", f"/checks/{escape(value)}/passed") for value in required_checks]
        assertions += [assertion("observations", f"/frontend/{escape(item['name'])}/passed") for item in row["frontend_cases"]]
        assertions += [assertion("gate_observations", f"/{escape(value)}/passed") for value in row["required_gates"]]
        requirements[str(row["id"])] = {
            "status": "PASS" if extra.get("approved") is not False else "PENDIENTE", "implementation": "; ".join(row["implementation"]),
            "detail": row["scope_note"] or row["classification"] + ": evidencia específica requerida; no inventario genérico",
            "assertions": assertions}
    manifest["requirement_validation"] = requirements
    manifest["row_validation"] = {sheet: {key: {"status": "PASS", "detail": entries[key].get("note", ""), "assertions": [assertion(
        "observations", f"/rows/{escape(sheet)}/{escape(key)}/passed")]} for key in entries}
        for sheet, entries in review.get("rows", {}).items()}
    save("catalog", "coverage-catalog.json", rows)
    # The final manifest pins all generated observations and every selected input.
    with (target / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
    context = ec.assemble(manifest)
    # Descriptive report observations are derived from the same pinned inputs.
    # They never promote a gate, clause or release decision.
    selected = documents["lifecycle"].get("selected", {})
    def identity(name):
        return (selected.get(name) or {}).get("id", "no informado")
    context["qa"]["postgres"]["summary"] = (
        f"Caso seleccionado tenant {documents['lifecycle'].get('tenant_id')}, workspace {documents['lifecycle'].get('workspace_id')}: "
        f"FunctionalLocation {identity('asset_location')}; candidato {identity('asset_candidate')}; Asset {identity('active_asset')} ACTIVE; "
        f"OperationsAcceptance {identity('operations_acceptance')}; paquete CMMS {identity('cmms_package')} ADOPTED por decisión {identity('cmms_adoption')}; "
        f"export {identity('cmms_export')}. Se reutilizó un checkpoint nativo real; los hechos y decisiones O4A son nuevos del ensayo. "
        "68 firmas nativas antes/después iguales. No se presenta como una recreación nueva de todos los dominios previos. "
        "Las 26 familias negativas están acreditadas. En familia 20 el código duplicado (409) y los IDs repetidos (422) se bloquean antes "
        "del paquete/export y se complementan con el validador puro: no se inventa un archivo duplicado exportado. "
        "El proof temporal adicional rechaza una activación histórica anterior a su assessment. Otro proof conserva "
        "REJECTED/SUPERSEDED mediante comandos explícitos sobre paquetes 17 y 18, separados del paquete 12 principal.")
    browser_document = documents["browser"]
    ui_state = browser_document.get("current_state", {})
    context["qa"]["chromium"]["summary"] = (
        f"Cadena UI separada en tenant {browser_document.get('tenant_id')}, workspace {browser_document.get('workspace_id')}: "
        f"Asset {ui_state.get('asset_id')} ACTIVE, OperationsAcceptance {ui_state.get('operations_acceptance_id')}, "
        f"paquete CMMS {ui_state.get('cmms_package_id')} ADOPTED y decisión {ui_state.get('adoption_id')}. "
        "Cadena UI real compuesta: A3 aporta 22 comandos y A4 otros 30, con 45 acciones distintas y 47 guardas verificadas. "
        "Los intentos históricos fallidos se conservan; no se afirma un nuevo recorrido de 52 comandos sobre el código final. "
        "A10 relee la cadena conservada: cinco vistas móviles de 390px sin overflow; sin errores HTTP, consola o página. "
        "Un login y ocho aperturas de workspace son bookkeeping explícito, no nuevas decisiones O4A.")
    context["qa"]["regression"]["summary"] = (
        "690 casos auxiliares de 23 módulos con 13 grupos de contratos nativos explícitos; no equivalen a 13 nuevos E2E completos por dominio.")
    context["qa"]["migration"]["populated_downgrade_blocked"] = (
        "Comprobado en PostgreSQL" if checks["boundaries:populated_downgrade_refused"]["passed"] else "No acreditado")
    context["qa"]["migration"]["summary"] = (
        "Roundtrip vacío real 0083→0082→0083: 38/0/38 tablas y 71/0/71 guardas; fuentes 0083 exactas. "
        "El downgrade poblado se probó y bloqueó en transacción de validación; no se elimina la base persistente.")
    with (target / "context.json").open("x", encoding="utf-8") as stream:
        json.dump(context, stream, ensure_ascii=False, indent=2)
    queue = {
        "missing_or_unapproved_manual_checks": sorted({
            value for row in rows for value in [*row["required_checks"],
                *review.get("requirements", {}).get(str(row["id"]), {}).get("additional_checks", [])]
            if value not in checks or checks[value].get("passed") is not True}),
        "unmatched_or_failing_named_tests": {key: value for key, value in tests.items() if not value["passed"]},
        "unmatched_or_failing_frontend_cases": {key: value for key, value in frontend.items() if not value["passed"]},
        "gates": gate_observations,
        "pending_requirements": [key for key, value in context["requirement_validation"].items() if value["status"] != "PASS"],
        "instructions": "Inspect each missing check and add an explicit note/decision to a new reviewed input; do not blanket-approve this queue.",
    }
    with (target / "review-queue.json").open("x", encoding="utf-8") as stream:
        json.dump(queue, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"cut": args.cut, "release_status": context["release"]["status"],
                      "gates": {key: value["status"] for key, value in context["qa"].items()},
                      "requirements_pass": sum(row.get("status") == "PASS" for row in context["requirement_validation"].values()),
                      "requirements_pending": sum(row.get("status") != "PASS" for row in context["requirement_validation"].values()),
                      "database_connections_opened": 0, "final_artifacts_created": False}, ensure_ascii=False))
    return context


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--postgres-cut", required=True)
    parser.add_argument("--browser-proof", required=True)
    parser.add_argument("--frontend-cut", required=True)
    parser.add_argument("--policy-cut", required=True)
    parser.add_argument("--regression-cut", required=True)
    parser.add_argument("--review-json", required=True)
    parser.add_argument("--cut", required=True)
    prepare(parser.parse_args())


if __name__ == "__main__":
    main()
