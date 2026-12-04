"""Source-only inventory; importing metadata never creates or migrates a database."""

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / "outputs/.qa/wave-o4a-20261124"


def main():
    os.environ.update(AUTO_CREATE_SCHEMA="false", SEED_DEMO_DATA="false")
    sys.path.insert(0, str(ROOT / "backend"))
    from app.main import app
    from app.modules.asset_information.migration_schema import MODELS
    from app.modules.asset_information.permissions import ACTIONS, ROLE_ACTIONS
    from app.modules.asset_information.policy import DEFAULT_PROFILE
    tables = []
    for model in MODELS:
        table = model.__table__
        tables.append({"entity": model.__name__, "table": table.name,
                       "source": model.__module__.replace(".", "/") + ".py",
                       "fields": [{"name": column.name, "type": str(column.type), "nullable": column.nullable,
                                   "foreign_keys": sorted(key.target_fullname for key in column.foreign_keys)}
                                  for column in table.columns],
                       "constraints": sorted(str(c.sqltext) for c in table.constraints if hasattr(c, "sqltext"))})
    routes = [{"method": method, "path": route.path, "name": route.name,
               "source": route.endpoint.__module__.replace(".", "/") + ".py"}
              for route in app.routes if "/asset-information/" in getattr(route, "path", "")
              for method in sorted(route.methods or ())]
    assert len(tables) == len({row["table"] for row in tables}) == 38
    assert len(routes) == len({(row["method"], row["path"]) for row in routes}) == 132
    files = [*sorted((ROOT / "backend/app/modules/asset_information").glob("*.py")),
             *sorted((ROOT / "backend/alembic/versions").glob("*0083*")),
             *sorted((ROOT / "frontend/src/features/asset-information").glob("*"))]
    data = {"tables": tables, "routes": routes, "actions": list(ACTIONS), "roles": ROLE_ACTIONS,
            "default_profile": DEFAULT_PROFILE, "ordinary_database_opened": False,
            "source_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in files if p.is_file()}}
    QA.mkdir(parents=True, exist_ok=True)
    (QA / "source-inventory.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tables": len(tables), "routes": len(routes), "actions": len(ACTIONS), "roles": len(ROLE_ACTIONS)}))


if __name__ == "__main__":
    main()
