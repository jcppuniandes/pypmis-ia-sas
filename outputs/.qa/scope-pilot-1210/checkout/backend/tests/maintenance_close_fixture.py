"""O4B.CLOSE fixture and evidence on the literal, existing isolated O4A chain."""

import json
import os
import re
from contextlib import contextmanager
from copy import copy
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from sqlalchemy import event, select
from sqlalchemy.orm import Session
from tests.maintenance_management_release_fixture import (
    URL,
    assert_database,
    preserve,
    setup,
    setup_meter,
)

from app.core.security import hash_password
from app.database.session import engine, get_db
from app.domain.models import AuthCredential
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4b-close-20261204"
REASON = {"reason": "Explicit isolated O4B CLOSE release validation"}


def _credentials(f):
    f.browser_password = "O4b-close-disposable-only!"
    for role, user in f.users.items():
        if role.startswith("maintenance_"):
            f.db.add(AuthCredential(tenant_id=f.tenant_id, user_id=user.id, provider="local",
                                    password_hash=hash_password(f.browser_password), is_active=True))
    f.db.commit()


def _prepare(db, client, builder, credentials):
    previous = os.environ.pop("O4B_BROWSER_CREDENTIALS", None)
    try:
        f = builder(db, client)
    finally:
        if previous is not None:
            os.environ["O4B_BROWSER_CREDENTIALS"] = previous
    if credentials:
        _credentials(f)
    f.close_http = []
    f.actor_ids = {name: user.id for name, user in f.users.items()}
    f.selected = {}
    f.close_token = "close-" + uuid4().hex[:12]
    return f


def setup_close(db, client, credentials=False):
    return _prepare(db, client, setup, credentials)


def setup_meter_close(db, client, credentials=False):
    return _prepare(db, client, setup_meter, credentials)


def capture(f):
    return preserve(f)


def call(f, method, path, *, actor="admin", payload=None, version=0, key=None, workspace=None, params=None,
         headers_patch=None):
    headers = dict(f.headers[actor])
    if method != "GET":
        headers["If-Match"] = f'"{version}"'
        headers["Idempotency-Key"] = key or "o4b-close-" + uuid4().hex
    headers.update(headers_patch or {})
    route = path if path.startswith("/api/") else (
        f"/api/v1/maintenance-management/projects/{workspace or f.project_workspace_id}" + path
    )
    statements = []

    def observed(_connection, _cursor, statement, _parameters, _context, _many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", observed)
    started = perf_counter()
    try:
        response = f.client.request(method, route, headers=headers, json=payload, params=params)
    finally:
        event.remove(engine, "before_cursor_execute", observed)
    mutations = [s for s in statements if re.match(r"\s*(INSERT|UPDATE|DELETE|MERGE|TRUNCATE|CREATE|ALTER|DROP)\b", s, re.I)]
    try:
        body = response.json()
    except ValueError:
        body = response.text
    f.close_http.append({
        "observed_at_utc": datetime.now(UTC).isoformat(), "actor": actor, "actor_id": f.actor_ids[actor],
        "method": method, "path": route, "payload": payload, "params": params,
        "request_headers": {name: value for name, value in headers.items()
                            if name.lower() in {"if-match", "idempotency-key"}},
        "status": response.status_code, "response": body, "etag": response.headers.get("etag"),
        "elapsed_ms": (perf_counter() - started) * 1000, "bytes": len(response.content),
        "sql_count": len(statements), "dml": mutations,
    })
    return response


def command(f, path, payload=None, *, actor="admin", version=0, key=None, status=201, **kwargs):
    response = call(f, "POST", path, actor=actor, version=version, key=key,
                    payload=REASON | (payload or {}), **kwargs)
    assert response.status_code == status, f"{path}: {response.status_code}: {response.text}"
    return response.json()


def get(f, path, *, actor="admin", status=200, **kwargs):
    response = call(f, "GET", path, actor=actor, **kwargs)
    assert response.status_code == status, f"{path}: {response.status_code}: {response.text}"
    return response.json()


def sql_persisted(f):
    from app.modules.maintenance_management.models import MODELS
    return {model.__tablename__: [dict(row) for row in f.db.execute(
        select(model.__table__).where(model.tenant_id == f.tenant_id).order_by(model.id)
    ).mappings()] for model in MODELS}


def save(f, selection, target):
    target = Path(target)
    assert target.resolve().is_relative_to(QA.resolve())
    target.mkdir(parents=True, exist_ok=True)
    preservation = preserve(f)
    assert preservation["native_unchanged"] and preservation["asset_unchanged"]
    proof = {"database": URL, "ordinary_database_used": False, "project_14_used": False,
             "observed_at_utc": datetime.now(UTC).isoformat(), "tenant_id": f.tenant_id,
             "workspace_id": f.project_workspace_id, "actor_ids": f.actor_ids,
             "commands": f.close_http, "selected": selection, "persisted": sql_persisted(f), **preservation}
    with (target / "lifecycle.json").open("x", encoding="utf-8") as stream:
        json.dump(proof, stream, ensure_ascii=False, indent=2, default=str)
    return proof


@contextmanager
def temporary_source(f, prepare):
    """A real PostgreSQL source variation visible to HTTP, never committed.

    API commits release their own savepoint only; the outer transaction always
    rolls back. This is fixture preparation, not a source mutation by O4B.
    """
    assert_database(f.db)
    assert not app.dependency_overrides.get(get_db)
    f.db.rollback()
    with engine.connect() as connection:
        transaction = connection.begin()
        bound = Session(bind=connection, autoflush=False, expire_on_commit=False, join_transaction_mode="create_savepoint")
        value = prepare(connection, bound)
        bound.flush()
        bound.commit()

        def database():
            with Session(bind=connection, autoflush=False, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db] = database
        try:
            yield value
        finally:
            app.dependency_overrides.pop(get_db, None)
            bound.close()
            transaction.rollback()
            f.db.expire_all()


def threaded(f, client):
    result = copy(f)
    result.client = client
    return result


def assert_gets_read_only(f):
    gets = [row for row in f.close_http if row["method"] == "GET"]
    assert gets and all(not row["dml"] for row in gets), gets


def native_mutations(f):
    allowed = {"maintenance_", "security_events", "operational_context_commands"}
    result = []
    for request in f.close_http:
        for statement in request["dml"]:
            match = re.match(r"\s*(?:INSERT INTO|UPDATE|DELETE FROM)\s+([\w.\"]+)", statement, re.I)
            if match and not any(match[1].strip('"').startswith(prefix) for prefix in allowed):
                result.append({"method": request["method"], "path": request["path"], "sql": statement})
    return result
