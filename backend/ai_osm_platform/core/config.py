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

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip() or None
GEMINI_MODEL = os.getenv("AI_OSM_GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip() or None
GROQ_MODEL = os.getenv(
    "AI_OSM_GROQ_MODEL",
    os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
).strip()

MINIO_ENDPOINT = os.getenv("AI_OSM_MINIO_ENDPOINT", "localhost:9000").strip()
MINIO_ACCESS_KEY = os.getenv("AI_OSM_MINIO_ACCESS_KEY", "").strip() or None
MINIO_SECRET_KEY = os.getenv("AI_OSM_MINIO_SECRET_KEY", "").strip() or None
MINIO_BUCKET = os.getenv("AI_OSM_MINIO_BUCKET", "osm-assessment-files").strip()
_minio_secure = os.getenv("AI_OSM_MINIO_SECURE", "false").strip().lower()
if _minio_secure not in {"true", "false"}:
    raise RuntimeError("AI_OSM_MINIO_SECURE must be either 'true' or 'false'.")
MINIO_SECURE = _minio_secure == "true"

OFFICE_CONVERTER = os.getenv("AI_OSM_OFFICE_CONVERTER", "libreoffice").strip()
MAX_UPLOAD_BYTES = int(os.getenv("AI_OSM_MAX_FILE_BYTES", str(25 * 1024 * 1024)))
MAX_PDF_PAGES = int(os.getenv("AI_OSM_MAX_PDF_PAGES", "100"))
MAX_CONTEXT_FILES = int(os.getenv("AI_OSM_MAX_CONTEXT_FILES", "5"))
MAX_CONTEXT_TEXT_CHARS = int(
    os.getenv("AI_OSM_MAX_CONTEXT_TEXT_CHARS", "100000")
)
if MAX_UPLOAD_BYTES <= 0 or MAX_PDF_PAGES <= 0:
    raise RuntimeError("Upload byte and PDF page limits must be positive integers.")
if MAX_CONTEXT_FILES < 0 or MAX_CONTEXT_TEXT_CHARS < 0:
    raise RuntimeError("Context file and text limits cannot be negative.")
