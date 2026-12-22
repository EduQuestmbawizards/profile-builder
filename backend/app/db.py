from collections.abc import Generator
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings

_pool: ConnectionPool | None = None


def get_pool() -> ConnectionPool:
    """Return a singleton Postgres connection pool."""
    global _pool
    if _pool is None:
        settings = get_settings()
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL is not configured")
        _pool = ConnectionPool(
            conninfo=settings.database_url,
            min_size=1,
            max_size=10,
            max_lifetime=240,
            max_idle=60,
            reconnect_timeout=10,
            check=ConnectionPool.check_connection,
            kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 15},
        )
    return _pool


def close_pool() -> None:
    """Close the Postgres connection pool on shutdown."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def get_db() -> Generator[psycopg.Connection[Any], None, None]:
    """FastAPI dependency yielding a Postgres connection from the pool."""
    pool = get_pool()
    with pool.connection() as conn:
        yield conn
