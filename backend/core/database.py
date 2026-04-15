import asyncpg
from typing import Optional
from .config import get_settings

settings = get_settings()

class Database:
    _pool: Optional[asyncpg.Pool] = None

    @classmethod
    async def get_pool(cls) -> asyncpg.Pool:
        if cls._pool is None:
            cls._pool = await asyncpg.create_pool(**settings.DATABASE_CONFIG)
        return cls._pool

    @classmethod
    async def get_connection(cls) -> asyncpg.Connection:
        pool = await cls.get_pool()
        return await pool.acquire()

    @classmethod
    async def close_pool(cls):
        if cls._pool:
            await cls._pool.close()