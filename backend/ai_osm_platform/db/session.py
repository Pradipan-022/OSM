from collections.abc import Generator
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from ai_osm_platform.core.config import (
    DATABASE_MAX_OVERFLOW,
    DATABASE_POOL_SIZE,
    DATABASE_URL,
    PROJECT_ROOT,
)

database_url = make_url(DATABASE_URL)
connect_args = {}
pool_options = {
    "pool_size": DATABASE_POOL_SIZE,
    "max_overflow": DATABASE_MAX_OVERFLOW,
}
if database_url.get_backend_name() == "sqlite":
    connect_args["check_same_thread"] = False
    sqlite_path = database_url.database
    if sqlite_path and sqlite_path != ":memory:":
        path = Path(sqlite_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        database_url = database_url.set(database=str(path))
    else:
        pool_options = {}

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    **pool_options,
    connect_args=connect_args,
)
if database_url.get_backend_name() == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


DatabaseSession = Annotated[Session, Depends(get_db)]
