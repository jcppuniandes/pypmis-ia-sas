"""Explicit tenant-scoped catalog setup; no schema creation, assignments or module activation.

Set DATABASE_URL explicitly, then use --expected-database to confirm the target.
Without --apply this command authorizes and previews only, rolling back all work.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-database", required=True)
    parser.add_argument("--tenant", type=int, required=True)
    parser.add_argument("--actor", type=int, required=True)
    parser.add_argument("--reason", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    assert os.environ.get("DATABASE_URL"), "Explicit DATABASE_URL required; .env fallback not accepted"
    assert args.tenant > 0 and args.actor > 0 and len(args.reason.strip()) >= 8
    from app import main as application  # noqa: F401 -- canonical FK metadata only
    from app.database.session import SessionLocal
    from app.domain.models import SecurityEvent
    from app.modules.enterprise_structure.permissions import (
        require_enterprise_permission,
        require_organization_scope,
    )
    from app.modules.maintenance_management.permissions import (
        ACTIONS,
        ROLE_ACTIONS,
        ensure_maintenance_permissions,
    )
    with SessionLocal() as db:
        assert db.bind.dialect.name == "postgresql" and db.bind.url.database == args.expected_database
        access = require_enterprise_permission(db, args.tenant, args.actor, "role.manage", bootstrap=False)
        require_organization_scope(access)
        if args.apply:
            ensure_maintenance_permissions(db, args.tenant, args.actor)
            db.add(SecurityEvent(
                tenant_id=args.tenant, user_id=args.actor,
                event_type="maintenance_management.catalog_configured", outcome="success",
                target_type="Tenant", target_id=args.tenant,
                metadata_json={"reason": args.reason, "actions": list(ACTIONS), "roles": list(ROLE_ACTIONS)},
            ))
            db.commit()
        else:
            db.rollback()
    print(json.dumps({"applied": args.apply, "tenant_id": args.tenant, "actions": len(ACTIONS),
                      "role_definitions": list(ROLE_ACTIONS), "user_assignments_created": False,
                      "module_enabled": False, "schema_created": False}))


if __name__ == "__main__":
    main()
