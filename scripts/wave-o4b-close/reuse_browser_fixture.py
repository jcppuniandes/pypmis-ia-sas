"""Refresh a fixture snapshot READ ONLY, without multiplying synthetic login identities."""
import json
import re
from datetime import datetime, UTC
from sqlalchemy import create_engine,text
from common import QA,URL,assert_isolated,sha

def main():
    assert_isolated()
    origin=QA/"chromium/browser-final-1206/fixture.json"
    out=QA/"chromium/pagination-1206"
    value=json.loads(origin.read_text(encoding="utf-8"))
    with create_engine(URL).connect() as conn:
        conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        assert conn.scalar(text("SELECT version_num FROM alembic_version"))=="20261129_0084"
        for name in ("main","meter"):
            c=value[name]
            for table in c["existing_maintenance_counts"]:
                assert re.fullmatch("maintenance_[a-z_]+",table)
                c["existing_maintenance_counts"][table]=conn.scalar(text(f"SELECT count(*) FROM {table} WHERE tenant_id=:t"),{"t":c["tenant_id"]})
            for kind in ("native","asset"):
                for t,expected in c["native_and_asset_preservation"][kind+"_before"].items():
                    assert re.fullmatch("[a-z_]+",t)
                    actual=conn.scalar(text(f"SELECT md5(coalesce(string_agg(to_jsonb(r)::text,',' ORDER BY id),'')) FROM {t} r WHERE tenant_id=:tenant"),{"tenant":c["tenant_id"]})
                    assert actual==expected,(name,t)
        conn.rollback()
    value.update(source_fixture_sha256=sha(origin),observed_at_utc=datetime.now(UTC).isoformat(),
                 fixture_preparation="Reused existing isolated credentials and canonical O4A identities. Read-only refresh of counts and upstream signatures. No maintenance facts authored by fixture.")
    out.mkdir(exist_ok=False)
    with (out/"fixture.json").open("x",encoding="utf-8") as f: json.dump(value,f,indent=2)

if __name__=="__main__":
    main()
