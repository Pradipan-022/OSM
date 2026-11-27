"""Async SQLAlchemy engine, session dependency, and database initialization."""

from collections.abc import AsyncIterator
from importlib import import_module
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase

from .config import settings


database_url = settings.DATABASE_URL.get_secret_value()
parsed_database_url = make_url(database_url)
engine = create_async_engine(database_url, pool_pre_ping=True)
if parsed_database_url.get_backend_name() == "sqlite":
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_sqlite_foreign_keys(
        dbapi_connection: Any,
        connection_record: Any,
    ) -> None:
        """Enable declared foreign-key cascades for SQLite connections."""

        del connection_record
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(AsyncAttrs, DeclarativeBase):
    """Declarative base class for all ORM models."""


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield an async database session for a FastAPI request."""

    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """Create all registered model tables if they do not already exist."""

    if parsed_database_url.get_backend_name() == "sqlite":
        database_path = parsed_database_url.database
        if database_path not in (None, "", ":memory:"):
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)

    import_module(f"{__package__}.models")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
