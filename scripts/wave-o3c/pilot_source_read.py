"""One bounded read-only diagnostic; not a substitute for release API samples."""

import json
import os
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
URL = "postgresql+psycopg://o3c:o3c@127.0.0.1:5569/o3c"


def main():
    assert os.getenv("DATABASE_URL") == URL
    assert os.getenv("AUTO_CREATE_SCHEMA") == os.getenv("SEED_DEMO_DATA") == "false"
    sys.path.insert(0, str(ROOT / "backend"))
    from app.database.session import SessionLocal, engine
    from app.main import app  # noqa: F401 -- register existing source model metadata
    from app.modules.systems_completion.facade import SystemsCompletionService
    from sqlalchemy import event, text

    count, writes = 0, []
    started = perf_counter()

    def observe(_connection, _cursor, statement, _parameters, _context, _many):
        nonlocal count
        count += 1
        if (
            statement.lstrip()
            .upper()
            .startswith(("INSERT ", "UPDATE ", "DELETE ", "MERGE "))
        ):
            writes.append(statement[:100])
        if perf_counter() - started > 45:
            raise TimeoutError("Bounded source pilot exceeded 45 seconds")

    event.listen(engine, "before_cursor_execute", observe)
    try:
        with SessionLocal() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            row = db.execute(
                text(
                    "SELECT id,tenant_id,project_workspace_id,approved_by FROM ready_for_startup_certificates ORDER BY id DESC LIMIT 1"
                )
            ).one()
            assert row.project_workspace_id != 14
            result = SystemsCompletionService(
                db, row.tenant_id, row.approved_by, None
            ).source_lookup(row.project_workspace_id, "RFSU", row.id)
            assert result["source_state"] == "CURRENT" and not writes
            db.rollback()
    finally:
        event.remove(engine, "before_cursor_execute", observe)
    proof = {
        "status": "PASS",
        "read_only": True,
        "diagnostic_only": True,
        "queries": count,
        "ms": round((perf_counter() - started) * 1000, 3),
        "writes": writes,
    }
    output = ROOT / "outputs/.qa/wave-o3c-20261122/request-memo-pilot.json"
    with output.open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, indent=2)
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
