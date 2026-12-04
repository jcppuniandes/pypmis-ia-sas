"""Serve only the named disposable O3C database for real-browser validation."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.update(
    {
        "DATABASE_URL": "postgresql+psycopg://o3c:o3c@127.0.0.1:5569/o3c",
        "APP_ENVIRONMENT": "local",
        "AUTO_CREATE_SCHEMA": "false",
        "SEED_DEMO_DATA": "false",
        "RATE_LIMIT_ENABLED": "false",
        "LOG_LEVEL": "WARNING",
        "CORS_ORIGINS": "http://127.0.0.1:5526",
        "DOCUMENT_STORAGE_PATH": str(
            ROOT / "outputs/.qa/wave-o3c-20261122/browser-document-storage"
        ),
    }
)
sys.path.insert(0, str(ROOT / "backend"))


def main():
    import uvicorn
    from app.database.session import engine
    from sqlalchemy import text

    with engine.connect() as db:
        assert db.scalar(text("SELECT current_database()")) == "o3c"
        assert (
            db.scalar(text("SELECT version_num FROM alembic_version"))
            == "20261122_0082"
        )
    uvicorn.run("app.main:app", host="127.0.0.1", port=8866, log_level="warning")


if __name__ == "__main__":
    main()
