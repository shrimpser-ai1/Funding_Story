"""SQLite database connection management."""
import aiosqlite
from typing import Optional

from ..config.settings import DB_PATH


class Database:
    """SQLite database connection manager."""

    _connection: Optional[aiosqlite.Connection] = None

    @classmethod
    async def get_connection(cls) -> aiosqlite.Connection:
        """Get or create database connection."""
        if cls._connection is None:
            cls._connection = await aiosqlite.connect(DB_PATH)
            cls._connection.row_factory = aiosqlite.Row
            # Enable foreign keys
            await cls._connection.execute("PRAGMA foreign_keys = ON")
            # Enable WAL mode for concurrent reads during writes
            await cls._connection.execute("PRAGMA journal_mode=WAL")
        return cls._connection

    @classmethod
    async def close(cls) -> None:
        """Close database connection."""
        if cls._connection is not None:
            await cls._connection.close()
            cls._connection = None

    @classmethod
    async def execute(cls, query: str, *args) -> None:
        """Execute a query."""
        conn = await cls.get_connection()
        await conn.execute(query, args)
        await conn.commit()

    @classmethod
    async def fetch(cls, query: str, *args) -> list:
        """Fetch multiple rows."""
        conn = await cls.get_connection()
        cursor = await conn.execute(query, args)
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    @classmethod
    async def fetchrow(cls, query: str, *args) -> Optional[dict]:
        """Fetch single row."""
        conn = await cls.get_connection()
        cursor = await conn.execute(query, args)
        row = await cursor.fetchone()
        return dict(row) if row else None

    @classmethod
    async def fetchval(cls, query: str, *args):
        """Fetch single value."""
        conn = await cls.get_connection()
        cursor = await conn.execute(query, args)
        row = await cursor.fetchone()
        return row[0] if row else None

    @classmethod
    async def executemany(cls, query: str, args: list) -> None:
        """Execute query with multiple argument sets."""
        conn = await cls.get_connection()
        await conn.executemany(query, args)
        await conn.commit()
