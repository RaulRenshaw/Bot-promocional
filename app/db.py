"""Database engine and schema-version checks."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def ensure_schema_current() -> None:
    """Fail fast when the configured database has not been migrated to this code."""
    config = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).resolve().parent.parent / "alembic"))
    expected = ScriptDirectory.from_config(config).get_current_head()
    if not inspect(engine).has_table("alembic_version"):
        raise RuntimeError("Database is not migrated. Run `alembic upgrade head` first.")
    with engine.connect() as connection:
        current = connection.scalar(text("SELECT version_num FROM alembic_version"))
    if current != expected:
        raise RuntimeError("Database schema is out of date. Run `alembic upgrade head` first.")
