"""Async SQLAlchemy database engine configured for swift SQLite and Neon Lakebase Postgres."""

from __future__ import annotations

import ssl
from typing import Any, AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import event, inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def normalize_async_database_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize PostgreSQL and Neon URLs for asyncpg while preserving SQLite URLs."""
    url = raw_url.strip().strip('"').strip("'")
    if url.startswith("sqlite"):
        return url, {"timeout": 15}

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    connect_args: dict[str, Any] = {}
    if url.startswith("postgresql+asyncpg://"):
        parts = urlsplit(url)
        query_items = parse_qsl(parts.query, keep_blank_values=True)
        filtered_query: list[tuple[str, str]] = []
        ssl_mode: str | None = None

        for key, value in query_items:
            low_key = key.lower()
            if low_key == "sslmode":
                ssl_mode = value.lower()
                continue
            if low_key == "channel_binding":
                continue
            filtered_query.append((key, value))

        if ssl_mode in {"require", "verify-ca", "verify-full"}:
            connect_args["ssl"] = ssl.create_default_context()
        elif ssl_mode == "disable":
            connect_args["ssl"] = False

        # Neon pooled endpoints use PgBouncer transaction pooling; disable asyncpg statement cache
        if "-pooler" in (parts.hostname or ""):
            connect_args["statement_cache_size"] = 0

        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(filtered_query), parts.fragment))

    return url, connect_args


def build_engine(database_url: str | None = None) -> AsyncEngine:
    raw_url = database_url or get_settings().database_url
    url, connect_args = normalize_async_database_url(raw_url)
    engine_kwargs: dict[str, Any] = {
        "echo": False,
        "future": True,
        "pool_pre_ping": True,
        "connect_args": connect_args,
    }
    if not url.startswith("sqlite"):
        engine_kwargs["pool_recycle"] = 300
        engine_kwargs["pool_size"] = 10
        engine_kwargs["max_overflow"] = 15

    engine = create_async_engine(url, **engine_kwargs)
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
    """Safely add new columns and pgvector support to local or cloud databases without data loss."""
    inspector = inspect(sync_conn)
    dialect = sync_conn.dialect.name
    tables = set(inspector.get_table_names())

    if "users" in tables:
        user_cols = {col["name"] for col in inspector.get_columns("users")}
        if "privacy_config" not in user_cols:
            if dialect == "postgresql":
                sync_conn.execute(
                    text("ALTER TABLE users ADD COLUMN privacy_config JSON NOT NULL DEFAULT '{}'::json")
                )
            else:
                sync_conn.execute(
                    text("ALTER TABLE users ADD COLUMN privacy_config TEXT NOT NULL DEFAULT '{}'")
                )
        if "token_version" not in user_cols:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"))
        if "dek_wrapped" not in user_cols:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN dek_wrapped TEXT"))
        if "encryption_version" not in user_cols:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN encryption_version INTEGER NOT NULL DEFAULT 1"))
        if "auth_provider" not in user_cols:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN auth_provider VARCHAR(24) NOT NULL DEFAULT 'local'"))
        if "google_sub_hash" not in user_cols:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN google_sub_hash VARCHAR(64)"))
            try:
                sync_conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_google_sub_hash ON users (google_sub_hash)"))
            except Exception:
                pass
        if "terms_accepted_version" not in user_cols:
            sync_conn.execute(text("ALTER TABLE users ADD COLUMN terms_accepted_version VARCHAR(32)"))
        if "terms_accepted_at" not in user_cols:
            ts_type = "TIMESTAMPTZ" if dialect == "postgresql" else "DATETIME"
            sync_conn.execute(text(f"ALTER TABLE users ADD COLUMN terms_accepted_at {ts_type}"))

    if "captures" in tables:
        cols = {col["name"] for col in inspector.get_columns("captures")}
        if "is_pinned" not in cols:
            default_expr = "FALSE" if dialect == "postgresql" else "0"
            sync_conn.execute(
                text(f"ALTER TABLE captures ADD COLUMN is_pinned BOOLEAN NOT NULL DEFAULT {default_expr}")
            )

    if dialect == "postgresql" and "capture_embeddings" in tables:
        try:
            sync_conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            emb_cols = {col["name"] for col in inspector.get_columns("capture_embeddings")}
            if "embedding_vec" not in emb_cols:
                sync_conn.execute(text("ALTER TABLE capture_embeddings ADD COLUMN embedding_vec vector(768)"))
            sync_conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_capture_embeddings_vec "
                    "ON capture_embeddings USING hnsw (embedding_vec vector_cosine_ops)"
                )
            )
        except Exception:
            # Graceful fallback: JSON cosine similarity remains fully operational
            pass


async def init_db(database_url: str | None = None) -> None:
    """Create schema tables if they do not exist and apply additive column migrations."""
    global _engine, _session_factory
    settings = get_settings()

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

    # Prefer direct unpooled connection for Postgres DDL when running against Neon
    if database_url is None and settings.is_postgres() and settings.database_url_unpooled.strip():
        ddl_engine = build_engine(settings.database_url_unpooled.strip())
        try:
            async with ddl_engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                await conn.run_sync(_ensure_additive_migrations)
        finally:
            await ddl_engine.dispose()
        get_engine()
        return

    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_additive_migrations)


async def get_pg_txid(db: AsyncSession) -> str | None:
    """Return the active Postgres transaction ID for Neon Realtime confirmation."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return None
    res = await db.execute(text("SELECT pg_current_xact_id()::text"))
    return res.scalar_one_or_none()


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
