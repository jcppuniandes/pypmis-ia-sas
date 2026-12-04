"""Select the final O4B proofs, verify preserved authorities, build report context."""

import hashlib
import importlib.util
import json
import re
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-20261129"
URL = "postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a"


def read(name):
    return json.loads((QA / name).read_text("utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signatures(connection, tenant, expected):
    result = {}
    for name in expected:
        assert re.fullmatch(r"[a-z_]+", name)
        result[name] = connection.scalar(text(
            f"SELECT md5(coalesce(string_agg(to_jsonb(t)::text,',' ORDER BY id),'')) FROM {name} t WHERE tenant_id=:tenant"
        ), {"tenant": tenant})
    return result


def main():
    assert not (QA / "release-context.json").exists(), "Keep final selections immutable"
    suites = {name: read(f"{name}-frozen-20261204/result.json") for name in ("policy", "postgres", "regression", "frontend")}
    assert all(row["status"] == "PASS" for row in suites.values())
    sources = suites["postgres"]["source_sha256"]
    assert all(digest(ROOT / path) == sha for path, sha in sources.items())
    assert all(suite["source_sha256"] == sources for suite in suites.values())
    baseline = read("baseline.json")["sha256"]
    assert all(digest(ROOT / path) == sha for path, sha in baseline.items())
    spec = read("specification.json")
    assert digest(Path(spec["source"])) == spec["sha256"]
    migration = read("migration-frozen-20261204/result.json")
    ddl_path = ROOT / "backend/alembic/versions/20261129_0084_maintenance_management.sql"
    assert migration["ddl_sha256"] == digest(ddl_path)
    browser = read("chromium-frozen-20261204/browser-evidence.json")
    assert browser["status"] == "PASS" and len(browser["visited_tabs"]) == 12
    assert not browser["page_errors"]
    project_before, project_after = [read(f"project-14/preservation-{phase}.json") for phase in ("before", "after")]
    assert project_before["observation"] == project_after["observation"]
    lifecycle = read("postgres-frozen-20261204/lifecycle-evidence.json")
    meter = read("postgres-frozen-20261204/meter-evidence.json")
    engine = create_engine(URL)
    preserved = []
    raw_checks = []
    with engine.connect() as connection:
        transaction = connection.begin()
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "20261129_0084"
        installed = connection.scalar(text("SELECT prosrc FROM pg_proc WHERE oid='public.o4b_record_guard()'::regprocedure"))
        frozen = ddl_path.read_text("utf-8").split("CREATE FUNCTION o4b_record_guard()", 1)[1].split("AS $$", 1)[1].split("$$;", 1)[0]
        assert installed == frozen, "The installed guard must match the final frozen DDL"
        for proof in (lifecycle, meter):
            assert proof["native_unchanged"] and proof["asset_unchanged"]
            for key in ("native", "asset"):
                actual = signatures(connection, proof["tenant_id"], proof[key + "_before"])
                assert actual == proof[key + "_before"]
            preserved.append({"tenant_id": proof["tenant_id"], "native_tables": len(proof["native_before"]),
                              "asset_tables": len(proof["asset_before"]), "unchanged_after_browser": True})
        # These negative statements must fail in the guard, not on a duplicate key.
        # Savepoint and outer rollback prohibit retaining any test mutation.
        cases = [
            ("append-only update", "UPDATE maintenance_task_executions SET observation='forbidden' WHERE id=1", "append-only"),
            ("fact delete", "DELETE FROM maintenance_task_executions WHERE id=1", "cannot be deleted"),
            ("frozen intent", "UPDATE maintenance_pm_schedules SET description='forbidden',version=version+1 WHERE id=1", "lifecycle transition"),
            ("non-finite counter", "INSERT INTO maintenance_meter_readings SELECT (jsonb_populate_record(NULL::maintenance_meter_readings,to_jsonb(r)||jsonb_build_object('id',r.id+10000000,'reading_value','NaN'))).* FROM maintenance_meter_readings r ORDER BY id LIMIT 1", "finite physical"),
        ]
        for label, statement, expected in cases:
            savepoint = connection.begin_nested()
            try:
                connection.execute(text(statement))
            except DBAPIError as error:
                assert expected in str(error).lower(), str(error)
                raw_checks.append({"check": label, "status": "PASS", "mutation_retained": False})
            else:
                raise AssertionError("Guard did not reject " + label)
            finally:
                savepoint.rollback()
        # Exercise the populated-fact refusal before any downgrade DDL.
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        path = ddl_path.with_suffix(".py")
        module_spec = importlib.util.spec_from_file_location("selected_o4b_migration", path)
        module = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(module)
        module.op = Operations(MigrationContext.configure(connection))
        try:
            module.downgrade()
        except RuntimeError as error:
            assert "Refusing to discard governed O4B facts" in str(error)
            raw_checks.append({"check": "populated downgrade refused", "status": "PASS", "mutation_retained": False})
        else:
            raise AssertionError("Populated downgrade must fail closed")
        transaction.rollback()
    selected = lifecycle["selected"]
    rows = [
        ["Políticas O4B", "PASS", "153 casos; Ruff backend app/tests aprobado"],
        ["Regresión O4A", "PASS", "416 casos de políticas, sin omisiones"],
        ["Integración PostgreSQL", "PASS", "12 casos; ciclo real de orden y medidor"],
        ["Frontend", "PASS", "20 casos; TypeScript, ESLint, Prettier y build"],
        ["Chromium real", "PASS", "1 escenario: login, 12 vistas, solicitud UI, lector y móvil"],
        ["Migración 0084", "PASS", "12 tablas; downgrade vacío y upgrade con hechos previos intactos"],
        ["Negativos SQL", "PASS", "5 controles, incluido rechazo de downgrade poblado; rollback"],
        ["Preservación", "PASS", "57 archivos y 38 tablas O4A más 68 nativas por tenant"],
        ["Observación del ID 14", "PASS", "70 referencias legacy y 74 canónicas, sólo lectura; ID ausente"],
    ]
    scope = [
        ["Request / Notification", "Aviso OPEN, sujeto canónico y prioridad; no crea una orden automáticamente."],
        ["Work Order", "Alcance, fechas, responsable, orígenes y decisiones de aprobación, inicio, cierre y retorno."],
        ["PM Schedule", "Una ocurrencia explícita desde una plantilla aprobada; vencimiento registrado manualmente."],
        ["Meter Reading", "Lectura real, unidad, precisión decimal y contador monotónico; definición O4A reutilizada."],
        ["Inspection / Condition", "Observación, severidad, medición con signo cuando aplica y evidencia CDE."],
        ["Failure / Breakdown", "Síntoma, modo y efecto; evento independiente de su orden de atención."],
        ["Job Plan / Task Execution", "Tareas de plantilla, secuencia, resultado y evidencia durante una orden iniciada."],
        ["Labor / Equipment / Material", "Consumo por recurso canónico; sin Actual Cost ni transacción de inventario."],
        ["Work Completion", "Cierre técnico explícito con tareas y consumos congelados; no es aceptación contractual."],
        ["Maintenance History", "Historia inmutable por activo o ubicación; retorno a servicio independiente."],
        ["Backlog / Look Ahead", "Órdenes pendientes ordenadas por inicio planificado, con prioridad visible; no sustituye P6."],
        ["PM Compliance / Signals", "Proporción de eventos de vencimiento explícitos completados; sin Reliability avanzado."],
    ]
    context = {
        "conclusion": "La fundación O4B está implementada y validada localmente sobre PostgreSQL aislado. Los cortes seleccionados aprobaron las pruebas de políticas, regresión, integración, interfaz y navegador. La entrega no equivale a aceptación de negocio, certificación de producción ni despliegue en la base normal.",
        "scope_rows": scope, "tables": module.TABLES, "routes": 22,
        "migration_summary": "La revisión Alembic 20261129_0084 depende de 20261124_0083. Se congeló el DDL por SHA256 y se comprobó que el trigger instalado coincide con él. El corte final ejecutó downgrade sólo con tablas O4B vacías y upgrade, sin alterar los hechos anteriores. La migración es aditiva y exclusiva de PostgreSQL; con hechos O4B existentes el downgrade se rechaza antes de ejecutar DDL.",
        "validation_rows": rows,
        "lifecycle_summary": f"El tenant 11 reutilizó AssetEquipment 9 y FunctionalLocation 13. La solicitud {selected['notification']['id']}, el evento de falla {selected['failure_event']['id']} y el vencimiento {selected['due_event']['id']} conservaron identidades propias. La orden {selected['work_order']['id']} pasó por autorización, inicio, ejecución, cierre técnico y retorno independiente hasta RETURNED_TO_SERVICE. Se registraron tareas y los tres tipos de consumo. El tenant 5 reutilizó Asset 3 y MeterDefinition 1 para dos lecturas exactas, sin crear órdenes automáticamente.",
        "example_rows": [["Solicitud", f"ID {selected['notification']['id']}, OPEN; creación explícita"],
            ["Orden", f"ID {selected['work_order']['id']}, versión {selected['work_order']['version']}, RETURNED_TO_SERVICE"],
            ["Cierre técnico", f"WorkCompletion {selected['work_completion']['id']}; evidencia y snapshot de ejecución"],
            ["Retorno", f"ServiceReturn {selected['service_return']['id']}; actor distinto del ejecutor"],
            ["Lecturas", ", ".join(row["reading_value"] + " h" for row in meter["selected"])],
            ["Solicitud del navegador", f"ID {browser['selected']['request']['id']}; un único POST de negocio desde UI"]],
        "preservation_summary": "Las firmas de las 38 tablas O4A y las 68 tablas nativas por tenant de prueba permanecieron iguales después de la integración y del navegador. Los 57 archivos seleccionados de O4A/O3C y App.tsx coinciden con su línea base. En la base normal se consultaron únicamente las referencias del ID 14: 70 legacy y 74 canónicas permanecieron idénticas. Ese ID ya estaba ausente antes del incremento; esta observación no prueba una conservación o recuperación de un proyecto poblado.",
        "limitations": [
            "La programación preventiva implementa una ocurrencia por instancia y un evento de vencimiento explícito. No incluye motor recurrente, servicio periódico, generación automática de órdenes ni programación por umbral del medidor.",
            "El cumplimiento PM usa sólo los eventos de vencimiento registrados explícitamente y su mismo conjunto de órdenes completadas. No representa todos los planes vencidos del maestro ni calcula MTBF o MTTR certificados.",
            "Las tareas son append only. Un resultado FAIL bloquea el cierre; no existe todavía un flujo de retrabajo o sucesión de ese resultado. Los contadores no incluyen reinicio o reemplazo del medidor.",
            "El backlog es una consulta local acotada por fecha planificada con prioridad visible; no es un optimizador de recursos, despacho automático o segundo cronograma P6.",
            "La prueba Chromium cubre login, doce vistas, una solicitud real, rol lector y navegación móvil. El ciclo completo de orden y los medidores se validaron por API sobre PostgreSQL, no enteramente por navegador.",
            "No se ejecutó carga, volumen, prueba multirréplica, integración CMMS externa ni UAT firmada. La base de operación normal no fue migrada ni se habilitó allí O4B. Las consultas CDE vigentes siguen siendo requisito para cierre y retorno.",
        ],
        "source_name": Path(spec["source"]).name, "source_sha256": spec["sha256"],
        "evidence": {"suites": {k: v["counts"] for k, v in suites.items()}, "raw_checks": raw_checks,
                     "preserved": preserved, "browser": browser["status"], "source_sha256": sources},
    }
    with (QA / "release-context.json").open("x", encoding="utf-8") as stream:
        json.dump(context, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "PASS", "context": str(QA / "release-context.json"), "raw_checks": raw_checks,
                      "preserved": preserved}))


if __name__ == "__main__":
    main()
