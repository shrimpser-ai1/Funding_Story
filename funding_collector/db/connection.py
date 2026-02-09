"""PostgreSQL database connection management via SQLAlchemy async."""
from typing import Optional

from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine
from sqlalchemy import text

from ..config.settings import DATABASE_URL


class Database:
    """PostgreSQL async database connection manager."""

    _engine: Optional[AsyncEngine] = None

    @classmethod
    def get_engine(cls) -> AsyncEngine:
        """Get or create async engine."""
        if cls._engine is None:
            cls._engine = create_async_engine(
                DATABASE_URL,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
            )
        return cls._engine

    @classmethod
    async def close(cls) -> None:
        """Dispose engine and connection pool."""
        if cls._engine is not None:
            await cls._engine.dispose()
            cls._engine = None

    @classmethod
    async def execute(cls, query: str, *args) -> None:
        """Execute a query."""
        engine = cls.get_engine()
        params = _positional_to_named(query, args)
        async with engine.begin() as conn:
            await conn.execute(text(params["query"]), params["params"])

    @classmethod
    async def fetch(cls, query: str, *args) -> list:
        """Fetch multiple rows as list of dicts."""
        engine = cls.get_engine()
        params = _positional_to_named(query, args)
        async with engine.connect() as conn:
            result = await conn.execute(text(params["query"]), params["params"])
            return [dict(row._mapping) for row in result.fetchall()]

    @classmethod
    async def fetchrow(cls, query: str, *args) -> Optional[dict]:
        """Fetch single row as dict."""
        engine = cls.get_engine()
        params = _positional_to_named(query, args)
        async with engine.connect() as conn:
            result = await conn.execute(text(params["query"]), params["params"])
            row = result.fetchone()
            return dict(row._mapping) if row else None

    @classmethod
    async def fetchval(cls, query: str, *args):
        """Fetch single value."""
        engine = cls.get_engine()
        params = _positional_to_named(query, args)
        async with engine.connect() as conn:
            result = await conn.execute(text(params["query"]), params["params"])
            row = result.fetchone()
            return row[0] if row else None

    @classmethod
    async def executemany(cls, query: str, args_list: list) -> None:
        """Execute query with multiple argument sets."""
        engine = cls.get_engine()
        if not args_list:
            return
        # Convert tuple list to list of dicts with named params
        sample = args_list[0]
        param_count = len(sample) if isinstance(sample, (tuple, list)) else 0
        param_names = [f"p{i}" for i in range(param_count)]
        converted_query = query
        for i, name in enumerate(param_names):
            converted_query = converted_query.replace("?", f":{name}", 1)

        dict_args = [
            {f"p{i}": val for i, val in enumerate(row)}
            for row in args_list
        ]

        async with engine.begin() as conn:
            await conn.execute(text(converted_query), dict_args)


def _positional_to_named(query: str, args: tuple) -> dict:
    """Convert ? placeholders + positional args to :pN named params."""
    if not args:
        return {"query": query, "params": {}}

    params = {}
    converted = query
    for i, val in enumerate(args):
        name = f"p{i}"
        converted = converted.replace("?", f":{name}", 1)
        params[name] = val

    return {"query": converted, "params": params}
