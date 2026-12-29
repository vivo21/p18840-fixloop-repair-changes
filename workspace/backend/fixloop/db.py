"""数据库引擎、Alembic 迁移入口。"""
from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase

BACKEND_DIR = Path(__file__).resolve().parents[1]
WORKSPACE_DIR = BACKEND_DIR.parent


class Base(DeclarativeBase):
    pass


def resolve_database_url(database_url: str | None = None) -> str:
    raw = database_url or os.environ.get("FIXLOOP_DATABASE_URL")
    if raw:
        if "://" not in raw:
            raw = "sqlite:///" + Path(raw).expanduser().resolve().as_posix()
        return raw
    data_dir = WORKSPACE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return "sqlite:///" + (data_dir / "fixloop.db").as_posix()


def run_migrations(database_url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    cfg.attributes["url"] = database_url
    command.upgrade(cfg, "head")


def make_engine(database_url: str) -> Engine:
    engine = create_engine(
        database_url,
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - 驱动回调
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            try:
                cursor.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
        finally:
            cursor.close()

    return engine
