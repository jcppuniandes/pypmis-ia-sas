"""Compare the Chromium fixture's native facts using a read-only PG snapshot."""

import argparse
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True)
    parser.add_argument("--cut", required=True)
    args = parser.parse_args()
    fixture_path = Path(args.fixture).resolve(strict=True)
    assert fixture_path.is_relative_to((QA / "browser-fixtures").resolve())
    assert re.fullmatch(r"[A-Za-z0-9-]+", args.cut)
    target = QA / args.cut
    assert not target.exists(), "Preserve the previous independent observation"
    fixture = json.loads(fixture_path.read_text("utf-8"))
    assert fixture["database"] == "o4a@127.0.0.1:5571/o4a"
    assert fixture["ordinary_database_used"] is False
    assert fixture["project_workspace_id"] != 14 and fixture["legacy_project_id"] != 14
    before = fixture["native_signatures_before_browser"]
    assert len(before) >= 60 and all(re.fullmatch(r"[a-z_]+", name) for name in before)
    after = {}
    with psycopg.connect(
        "host=127.0.0.1 port=5571 dbname=o4a user=o4a password=o4a"
    ) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        assert connection.execute("SHOW transaction_read_only").fetchone()[0] == "on"
        for name in before:
            statement = sql.SQL(
                "SELECT md5(coalesce(string_agg(to_jsonb(t)::text,',' ORDER BY id),'')) "
                "FROM {} t WHERE tenant_id=%s"
            ).format(sql.Identifier(name))
            after[name] = connection.execute(
                statement, (fixture["tenant_id"],)
            ).fetchone()[0]
        connection.rollback()
    result = {
        "status": "PASS" if before == after else "FAIL",
        "observed_at": datetime.now(UTC).isoformat(),
        "read_only": True,
        "database": fixture["database"],
        "ordinary_database_used": False,
        "fixture_sha256": hashlib.sha256(fixture_path.read_bytes()).hexdigest(),
        "tenant_id": fixture["tenant_id"],
        "workspace_id": fixture["project_workspace_id"],
        "native_before": before,
        "native_after": after,
        "native_unchanged": before == after,
        "changed_tables": [name for name in before if before[name] != after[name]],
    }
    target.mkdir()
    (target / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {key: result[key] for key in ("status", "read_only", "changed_tables")}
        )
    )
    assert before == after, (
        "Browser altered a native authority; investigate without rebasing"
    )


if __name__ == "__main__":
    main()
