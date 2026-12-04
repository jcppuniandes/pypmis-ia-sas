"""Read the implemented route and policy contracts without opening a database."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    assert os.getenv("AUTO_CREATE_SCHEMA") == os.getenv("SEED_DEMO_DATA") == "false"
    sys.path.insert(0, str(ROOT / "backend"))
    from app.main import app
    from app.modules.systems_completion.permissions import ACTIONS, ROLE_ACTIONS
    from app.modules.systems_completion.policy import SOD_KEYS

    routes = [
        {"method": method, "path": route.path}
        for route in app.routes
        if "systems-completion" in getattr(route, "path", "")
        or "completion-adoptions" in getattr(route, "path", "")
        for method in sorted(getattr(route, "methods", set()) - {"HEAD", "OPTIONS"})
    ]
    data = {
        "routes": routes,
        "actions": sorted(ACTIONS),
        "roles": {name: sorted(values) for name, values in ROLE_ACTIONS.items()},
        "sod": sorted(SOD_KEYS),
        "database_opened": False,
    }
    target = ROOT / "outputs/.qa/wave-o3c-20261122/implementation-inventory.json"
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "routes": len(routes),
                "roles": len(ROLE_ACTIONS),
                "database_opened": False,
            }
        )
    )


if __name__ == "__main__":
    main()
