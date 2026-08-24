"""Async PostgreSQL connection pool.

Provisioned by docker-compose and advertised in the README, but no route uses
it yet. ``asyncpg`` is imported lazily so that a deployment which does not need
Postgres can run — and be tested — without the driver installed.
"""

from __future__ import annotations

from typing import Any, Optional

from .config import get_settings


class Database:
    _pool: Optional[Any] = None

    @classmethod
    async def get_pool(cls) -> Any:
        if cls._pool is None:
            import asyncpg

            cls._pool = await asyncpg.create_pool(**get_settings().DATABASE_CONFIG)
        return cls._pool

    @classmethod
    async def get_connection(cls) -> Any:
        pool = await cls.get_pool()
        return await pool.acquire()

    @classmethod
    async def close_pool(cls) -> None:
        if cls._pool is not None:
            await cls._pool.close()
            cls._pool = None
