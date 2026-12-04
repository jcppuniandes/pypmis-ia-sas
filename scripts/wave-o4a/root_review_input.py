"""Materialize the primary agent's bounded technical review, never a business signoff.

The frozen proposal, saved runtime proofs and source pins are prerequisites. This
script does not execute application commands, open SQL or approve unseen renders.
The visual stage requires an independently saved, exact-file artifact review.
"""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"
PROPOSAL_SHA = "1429dc38fc77e57a0f9cb4b3ca5bf9548c7d6291b8acdea3dcafd2faf2eced9b"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name):
    return json.loads((QA / name).read_text("utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--artifact-proof")
    parser.add_argument("--row-review")
    args = parser.parse_args()
    target = (QA / args.output).resolve()
    assert target.is_relative_to(QA.resolve()) and not target.exists()
    proposal = QA / "review-proposal-20261128.json"
    assert digest(proposal) == PROPOSAL_SHA
    review = load(proposal.name)
    prose_path = "scripts/wave-o4a/report_content.py"
    prose_sha = "22d92962259a52431a7a622ac73c511059c765fe99f9c9355a2bd40bfe712c32"
    assert all(digest(ROOT / name) == (prose_sha if name == prose_path else sha)
               for name, sha in review["source_audit_sha256"].items())
    review["subsequent_source_reviews"] = [{"path": prose_path, "sha256": prose_sha,
        "reason": "Corrección de precisión del informe: source_path tiene regex y lookup de diccionario, no allowlist semántica. Fuentes runtime/tests congeladas no cambian;77guardtests reejecutados."}]
    cuts = {
        "postgres": "pg-release-lint-closed-20261128/result.json",
        "policy": "policy-lint-closed-20261128/result.json",
        "regression": "regression-lint-closed-20261128/result.json",
        "browser": "browser-composed-lint-closed-20261128/result.json",
        "temporal": "temporal-lint-closed-20261128/result.json",
        "cmms_branches": "cmms-branches-closed-20261128/result.json",
        "browser_native": "browser-native-after-lint-closed-20261128/result.json",
    }
    proofs = {key: load(name) for key, name in cuts.items()}
    assert all(item["status"] == "PASS" for item in proofs.values())
    assert proofs["policy"]["backend_lint"]["exit_code"] == 0
    lifecycle = load("pg-release-lint-closed-20261128/lifecycle-evidence.json")
    assert lifecycle["native_unchanged"] and lifecycle["native_before"] == lifecycle["native_after"]
    assert len(lifecycle["native_before"]) == 68 and lifecycle["project_14_used"] is False
    temporal, branches, browser = (proofs[key] for key in ("temporal", "cmms_branches", "browser"))
    assert temporal["actual_historical_activation_request"] and temporal["response"]["status"] == 422
    assert temporal["response"]["body"]["detail"]["code"] == "ASSET_ACTIVATION_CANNOT_BACKDATE_APPROVAL"
    assert temporal["candidate_unchanged"] and temporal["native_unchanged"] and temporal["source_unchanged"]
    assert branches["rejection_and_supersession_actual"] and branches["no_automatic_supersession"]
    assert branches["primary_package_unchanged"] and branches["primary_asset_unchanged"]
    assert branches["native_unchanged"] and branches["source_unchanged"] and branches["external_cmms_calls"] == 0
    assert all(row["passed"] for row in browser["checks"]) and len(browser["checks"]) == 47
    assert browser["authoring"]["total"] == 52 and browser["final_read_only_cut"]["new_o4a_commands"] == 0
    negative = {row["case"]: row for row in lifecycle["negative_cases"]}
    for name in ("positive_conflict_resolution_adopt_proposed", "positive_conflict_resolution_keep_existing"):
        assert negative[name]["status"] == 200

    def approve(name, note):
        review["checks"][name] = {**review["checks"].get(name, {}), "approved": True,
                                  "requires_root_review": False, "note": note,
                                  "review_scope": "PRIMARY_AGENT_TECHNICAL_REVIEW_NOT_BUSINESS_UAT"}

    # Specific saved-runtime observations, not a generic suite-success promotion.
    for domain in ("cde", "cost", "field", "forecast", "schedule"):
        key = f"inspection:{domain}_native_signature_unchanged"
        approve(key, review["checks"][key]["note"].replace(" Requiere revisión de root.", " Revisado contra el corte completo vigente; alcance limitado a conservación por contenido."))
    approve("inspection:native_authority_signatures", "Revisados los68 pares MD5 deterministas de tablas nativas en lifecycle-evidence: igualdad exacta antes/después; browser-native confirma otras68 firmas sin cambios para el tenant UI5. Son ensayos aislados, no garantía global sobre todas las bases.")
    approve("inspection:conflict_resolution_positive_branch", "Dos probes reales DRAFT registran ADOPT_PROPOSED y KEEP_EXISTING con resolución independiente y adopción separada; se retienen propuestas anteriores e historia. No se afirma activación de esos candidatos auxiliares. El caso VALIDATED continúa congelado409.")
    approve("inspection:cmms_successor_and_rejected_branches", "Proof adicional CMMS en PostgreSQL5571: paquete independiente EXPORTED→REJECTED, supersede sin sucesor409 y con sucesor DRAFT409; sucesor aprobado/exportado no cambia automáticamente el anterior. El comando explícito lo pasa a SUPERSEDED; decisión/export previos y Asset9/paquete12 principales quedan idénticos. Sin llamada externa CMMS.")
    approve("inspection:download_sha256_and_import_success_false", "Descarga real del artefacto5 comprobada contraSHA256 y manifest import_success=false. La adopción del paquete12 fue un comando independiente con evidencia CDE; las ramas adicionales también conservan exportaciones inmutables. No se certifica importación remota.")
    approve("inspection:browser_provenance_continuation", "Revisado compositor de47 guardas y hashes de sus artefactos: A3 aporta22 comandos reales y A4 otros30 con misma cadena; se conservan fallos históricos. A10 sólo relee el estado, con0 comandos O4A y fuentes finales963 archivos, sin rebasar baselines.")
    approve("inspection:real_ui_only_actor_commands", "Las52 escrituras de dominio provienen de formularios/clics reales de PlaywrightChromium, con recibos de red If-Match e Idempotency-Key; no APIRequestContext ni mocks. A10 tiene1 login y8 aperturas de workspace autorizadas de bookkeeping, no52 nuevas mutaciones ni una sesión sóloGET.")
    approve("inspection:execution_sequence_and_immutable_proof_cuts", "Cronología revisada: 0083 vacío roundtrip antes de datos; fixture nativo real conservado; prueba temporal dedicada;16PG finales;416políticas conRuff0;690regresiones; navegador finalA10 y posterior observador nativo; ramas CMMS suplementarias aisladas. Intentos fallidos y snapshots anteriores se preservan sin convertirlos aPASS.")
    approve("inspection:governed_authority_handoffs", "Cadena PG seleccionada: activo9 desde candidato22; aceptación operativa6 con preparador329≠aceptor330; paquete12 ADOPTED por decisión5 y export5. Turnover4 permanece autoridad nativa; readiness no sustituye decisiones. El navegador verifica otra cadena real en tenant5.")
    approve("inspection:generic_target_contract", "Perfiles/mappings definen entidad/campo requerido, formato, longitud, enumeración yUOM. source_path sólo tiene restricción sintáctica y lookup por claves dentro de proyecciones congeladas, NO allowlist semántica; campos requeridos ausentes producen hallazgos. No hay conector comercial certificado.")
    approve("inspection:no_production_operations", "Manifiestos fijan PostgreSQLloopback5571 con contenedor/volumen O4A persistente de validación. Project14 sólo se observó por conexiones read-only y sus70refslegacy/74canónicas son iguales antes/después. No deploy, migración normal, writesProject14, CMMS externo, WorkOrders ni siguienteWave.")
    approve("targeted:contract_acceptance_unsupported_422", "Caso HTTP real contract_native_acceptance_authority_unavailable devuelve422 ASSET_NATIVE_CONTRACT_ACCEPTANCE_AUTHORITY_UNAVAILABLE. Se acepta el límite fail-closed; NO se declara integración nativa de aceptación contractual. TURNOVER/RFSU/STARTUP/EXPLICIT_DATE siguen como bases admitidas.")
    approve("temporal:no_future_historical_activation", "Proof dedicado actual: candidato21 READY; effective_at posterior a validación pero anterior a creación del assessment30; POST real activate422 ASSET_ACTIVATION_CANNOT_BACKDATE_APPROVAL. No crea activo ni altera candidato/fuentes. Se distingue del rechazo de unGET futuro.")
    for sheet in ("02_AUTHORITY", "10_INTEGRATIONS"):
        for row in review["rows"][sheet].values():
            assert row["observed_result"] == "PASS"
            assert digest(QA / row["evidence"]["path"]) == row["evidence"]["sha256"]
            row.update(approved=True, requires_root_review=False,
                       review_scope="EXACT_SAVED_RUNTIME_STEPS_NOT_FULL_DOMAIN_E2E",
                       note=row["note"].replace("PENDIENTE REVISIÓN DE ROOT. ", "REVISIÓN TÉCNICA: "))

    review["defects"] = {
        "review_completed": True, "s1_open": 0, "s2_open": 0,
        "summary": "Revisión técnica del alcance O4A aislado: 0 S1 y 0 S2 abiertos conocidos tras las pruebas finales; no aceptación empresarial firmada ni autorización de producción. Fallos históricos preservados; deuda S3 heredada y rendimiento pendientes.",
        "records": [
            {"id": "O4A-S2-CDE01", "severity": "S2", "open": False, "description": "CDE obsoleto no bloqueaba todas las referencias", "disposition": "Cerrado por control nativo+estado canónico; caso stale_cde_document409 y7casos de política"},
            {"id": "O4A-S2-PICKER01", "severity": "S2", "open": False, "description": "Selector Facility/Geographic generaba500 por DISTINCT JSON", "disposition": "Corregido con EXISTS;2políticas yGET200 reales A4/A10"},
            {"id": "O4A-S2-PINS01", "severity": "S2", "open": False, "description": "Integración O3C y hechos activados exigían endurecimiento de fachadas/pins", "disposition": "Fachada nativa y snapshots exactos validados por16PG y416políticas; no reapertura de hechos congelados"},
            {"id": "O4A-S3-UI01", "severity": "S3", "open": False, "description": "Overflow móvil real787px a390px", "disposition": "CSS acotadoO4A;5vistas finales scrollWidth390 sin overflow"},
            {"id": "O4A-S3-PERFORMANCE", "severity": "S3", "open": True, "description": "Readiness/Operations/Trace aún realizan muchas consultas; no ensayo de carga", "disposition": "Medido y conservado como deuda; sinSLA declarado"},
        ],
    }
    defect_evidence = {
        "O4A-S2-CDE01": ("pg-release-lint-closed-20261128/lifecycle-evidence.json; policy-lint-closed-20261128/junit.xml", "Documento obsoleto rechazado409; siete casos auxiliares específicos aprobados"),
        "O4A-S2-PICKER01": ("browser-composed-lint-closed-20261128/result.json; policy-lint-closed-20261128/junit.xml", "Selectores reales200 y dos casos auxiliares específicos aprobados"),
        "O4A-S2-PINS01": ("pg-release-lint-closed-20261128/junit.xml; policy-lint-closed-20261128/junit.xml", "16 pruebas PG, 416 políticas y conservación nativa; sin edición posterior de fuentes"),
        "O4A-S3-UI01": ("browser-composed-lint-closed-20261128/result.json", "Cinco vistas móviles finales con viewport y scrollWidth de390px"),
        "O4A-S3-PERFORMANCE": ("pg-release-lint-closed-20261128/lifecycle-evidence.json", "Pendiente optimización y ensayo de carga/volumen; observación local no implicaSLA"),
    }
    for row in review["defects"]["records"]:
        evidence, criterion = defect_evidence[row["id"]]
        row.update(fix=row["disposition"], evidence=evidence,
                   state="ABIERTA" if row["open"] else "CERRADO", criterion=criterion)
    perf = {row["name"]: row for row in lifecycle["performance_reads"]}
    for row in review["technical_debt"]:
        if row["id"] == "O3C-S3-UI01":
            row["description"] = "Las APIs de adopción O3C existen; permanece pendiente un panel dentro de Progress, Forecast, Contracts, Cost o Schedule. O4A no altera esos consumidores."
        elif row["id"] == "O3C-S3-PERFORMANCE":
            row["description"] = "Mejora local O3C ya observada, sin SLA; siguen pendientes carga y capacidad de producción. O4A no declara cerrado este hallazgo."
    observations = "; ".join(f"{name}: {perf[name]['median_ms']:.3f} ms / {perf[name]['samples'][0]['sql_count']} SQL" for name in ("Readiness", "Operations Readiness", "Trace"))
    review["technical_debt"].append({"id": "O4A-S3-PERFORMANCE", "origin": "Nueva O4A", "severity": "S3", "state": "ABIERTA", "description": "10 lecturas × 3 muestras locales, sin SLA ni carga: " + observations + ". Optimización y capacidad requieren alcance posterior; no se oculta como validación de producción."})
    approve("defects:review_completed", review["defects"]["summary"])
    approve("defects:zero_open_s1_s2", "Registro técnico revisado con flagsopen explícitos:0S1/0S2 abiertos conocidos enO4A; ningún fallo final omitido. No sustituye la aprobación de representantes de negocio.")
    approve("defects:s3_s4_noncritical", "Seis deudas heredadasS3 siguenABIERTAS y se añadeO4A-S3-PERFORMANCE con mediciones reales; no se afirma cierre ni validación de carga. Overflow móvil corregido y observado en5vistas finales.")
    approve("inspection:new_s3_s4_disposition", "Defecto móvil cerrado con evidencia final; rendimientoO4A se conservaS3ABIERTA, con medianas/bytes/SQL en informe. Los intentos de harness fallidos se mantienen como tales, sin maquillarlos como defectos de negocio resueltos.")
    approve("release:all_mandatories_pass_before_marker", "Se inspeccionó evidence_context.assemble y su contrato: el marcador exige10gatesPASS,100cláusulas acreditadas, ausencia de erroresSHA y0S1/0S2 enteros; report_content exige también revisión visual explícita.77pruebas del guardarraíl, no autodeclaración de losgates.")
    review["extra_junit"] = [{"path": "artifact-guard-tests-prelayout.xml", "sha256": digest(QA / "artifact-guard-tests-prelayout.xml")}]
    review["extra_proofs"] = {key: {"path": cuts[key], "sha256": digest(QA / cuts[key])} for key in ("temporal", "cmms_branches", "browser_native")}
    review.update(proposal_only=False, requires_root_review=False,
                  scope="Revisión técnica de evidencias guardadas por el agente principal; no firma de negocio ni autorización de producción.")
    if args.row_review:
        row_path = (QA / args.row_review).resolve(strict=True)
        assert row_path.is_relative_to(QA.resolve())
        supplemental = json.loads(row_path.read_text("utf-8"))
        for sheet, rows in supplemental["rows"].items():
            existing = review["rows"].setdefault(sheet, {})
            assert not set(existing).intersection(rows), "Do not silently replace an earlier row review"
            existing.update(rows)
        review["extra_proofs"]["granular_row_review"] = {"path": str(row_path.relative_to(QA)), "sha256": digest(row_path)}
    if args.artifact_proof:
        artifact = (QA / args.artifact_proof).resolve(strict=True)
        assert artifact.is_relative_to(QA.resolve())
        proof = json.loads(artifact.read_text("utf-8"))
        assert proof["status"] == "PASS" and proof["all_pages_reviewed"] and proof["all_sheets_reviewed"]
        assert proof["word"]["chapters"] == 48 and proof["matrix"]["requirements"] == 100 and proof["matrix"]["sheets"] == 23
        for key, note in {
            "100_clauses": "Matriz contiene100cláusulas con evidencia específica y alcance de pruebas/revisión; no se usa inventario como132E2E.",
            "all_pages_reviewed": "El agente principal inspeccionó visualmente cada página delWord renderizado, numeración, tablas y separación de48capítulos; hashes en proof.",
            "all_tiles_reviewed": "El agente principal inspeccionó cada tile de las23hojas finales; sin texto truncado, encabezados rotos ni errores de fórmula; hashes en proof.",
            "representative_examples": "Ejemplos concretos delPGseleccionado (activo9,ubicación13,aceptación6,paquete12/export5) y de linaje Quality4/Field4, sin IDs de borradores.",
            "word48_chapters": "DOCX reabierto y48Heading1 secuenciales comprobados; exportWordread-only y revisión visual de todas las páginas.",
            "xlsx23_ordered_sheets": "23hojas exactas/ordenadas,100requisitos; reimportación artifact-tool coincide celda a celda y recalculación sin errores.",
        }.items():
            approve("artifacts:" + key, note)
        review["artifacts_proof"] = {"path": str(artifact.relative_to(QA)), "sha256": digest(artifact)}
    with target.open("x", encoding="utf-8") as stream:
        json.dump(review, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"review": str(target.relative_to(QA)), "visual_review_included": bool(args.artifact_proof), "business_signoff": False, "database_connections": 0}))


if __name__ == "__main__":
    main()
