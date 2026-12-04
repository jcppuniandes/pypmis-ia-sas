"""Serve only the literal O4A isolated database for real Chromium validation."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.update(DATABASE_URL="postgresql+psycopg://o4a:o4a@127.0.0.1:5571/o4a", APP_ENVIRONMENT="local",
                  AUTO_CREATE_SCHEMA="false", SEED_DEMO_DATA="false", RATE_LIMIT_ENABLED="false",
                  LOG_LEVEL="WARNING", CORS_ORIGINS="http://127.0.0.1:5528",
                  DOCUMENT_STORAGE_PATH=str(ROOT / "outputs/.qa/wave-o4a-20261124/browser-document-storage"))
sys.path.insert(0, str(ROOT / "backend"))


def main():
    import uvicorn
    from app.database.session import engine
    from sqlalchemy import text
    info = json.loads(subprocess.check_output(["docker", "inspect", "pypmis-wave-o4a-validation"], text=True))[0]
    assert info["Config"]["Labels"]["pypmis.scope"] == "wave-o4a-disposable"
    assert info["HostConfig"]["PortBindings"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "5571"}]
    with engine.connect() as db:
        assert db.scalar(text("SELECT current_database()")) == "o4a"
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "20261124_0083"
    uvicorn.run("app.main:app", host="127.0.0.1", port=8868, log_level="warning")


if __name__ == "__main__":
    main()
