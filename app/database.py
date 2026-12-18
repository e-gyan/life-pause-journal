"""Async SQLAlchemy database engine configured for swift performance and flexibility."""

from __future__ import annotations

from typing import AsyncGenerator

from sqlalchemy import event, inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def build_engine(database_url: str | None = None) -> AsyncEngine:
    url = database_url or get_settings().database_url
    connect_args = {}
    if url.startswith("sqlite"):
        connect_args = {"timeout": 15}
    engine = create_async_engine(
        url,
        echo=False,
        future=True,
        pool_pre_ping=True,
        connect_args=connect_args,
    )
    if url.startswith("sqlite"):
        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA temp_store=MEMORY;")
            cursor.execute("PRAGMA cache_size=-32000;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.close()
    return engine


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


def _ensure_additive_migrations(sync_conn) -> None:
    """Safely add new columns to existing local or cloud databases without data loss."""
    inspector = inspect(sync_conn)
    if "captures" in inspector.get_table_names():
        cols = {col["name"] for col in inspector.get_columns("captures")}
        if "is_pinned" not in cols:
            dialect = sync_conn.dialect.name
            default_expr = "FALSE" if dialect == "postgresql" else "0"
            sync_conn.execute(
                text(f"ALTER TABLE captures ADD COLUMN is_pinned BOOLEAN NOT NULL DEFAULT {default_expr}")
            )


async def init_db(database_url: str | None = None) -> None:
    """Create schema tables if they do not exist and apply additive column migrations."""
    global _engine, _session_factory
    if database_url is not None:
        if _engine is not None:
            await _engine.dispose()
        _engine = build_engine(database_url)
        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    from app import models  # noqa: F401

    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_additive_migrations)


async def close_db() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        yield session
