import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")

DATABASE_PATH = Path(
    os.getenv("AI_OSM_DATABASE_PATH", PROJECT_ROOT / "instance" / "osm.db")
)
DATABASE_URL = os.getenv("AI_OSM_DATABASE_URL")
if DATABASE_URL is None:
    DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )

DATABASE_POOL_SIZE = int(os.getenv("AI_OSM_DB_POOL_SIZE", "5"))
DATABASE_MAX_OVERFLOW = int(os.getenv("AI_OSM_DB_MAX_OVERFLOW", "10"))


def _required_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} must be set in the environment or project .env file.")
    return value


ADMIN_EMAIL = _required_setting("AI_OSM_ADMIN_EMAIL").strip().lower()
ADMIN_PASSWORD = _required_setting("AI_OSM_ADMIN_PASSWORD")
JWT_SECRET = _required_setting("AI_OSM_JWT_SECRET")
JWT_LIFETIME_MINUTES = int(os.getenv("AI_OSM_JWT_LIFETIME_MINUTES", "60"))
