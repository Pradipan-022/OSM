"""Database connection and initialization."""

from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from ai_osm_platform.core.config import ADMIN_EMAIL, ADMIN_PASSWORD
from ai_osm_platform.db.base import Base
from ai_osm_platform.db.models import User
from ai_osm_platform.db.session import SessionLocal, engine
from ai_osm_platform.services.passwords import hash_password


def initialize_database() -> None:
    Base.metadata.create_all(bind=engine)
    user_columns = {
        column["name"] for column in inspect(engine).get_columns("users")
    }
    if "is_active" not in user_columns:
        default = "1" if engine.dialect.name == "sqlite" else "TRUE"
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE users "
                    f"ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT {default}"
                )
            )

    with SessionLocal() as db:
        if db.get(User, ADMIN_EMAIL) is not None:
            return

        db.add(
            User(
                email=ADMIN_EMAIL,
                role="admin",
                password_hash=hash_password(ADMIN_PASSWORD),
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(User, ADMIN_EMAIL) is None:
                raise
