"""REST API for funding rate data (PostgreSQL async)."""
import os
from datetime import datetime, timedelta, timezone
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine
from sqlalchemy import text

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://funding_user:funding_pass@localhost:5437/funding"
)

engine: AsyncEngine = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global engine
    engine = create_async_engine(
        DATABASE_URL,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
    )
    yield
    await engine.dispose()


app = FastAPI(
    title="Funding Rate API",
    description="API для получения исторических данных funding rate",
    version="2.0.0",
    lifespan=lifespan,
)


# Response models
class FundingRate(BaseModel):
    exchange: str
    symbol: str
    symbol_native: str
    funding_rate: float
    funding_time: str


class Stats(BaseModel):
    exchange: str
    symbol: str
    count: int
    avg_rate: float
    min_rate: float
    max_rate: float
    first_date: str
    last_date: str


class HealthResponse(BaseModel):
    status: str
    database: str
    total_records: int
    last_update: Optional[str]


# Endpoints
@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """Проверка состояния сервиса."""
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT COUNT(*) FROM funding_rates"))
            total = result.scalar()
            result = await conn.execute(text("SELECT MAX(funding_time) FROM funding_rates"))
            last = result.scalar()
            return {
                "status": "ok",
                "database": "postgresql",
                "total_records": total,
                "last_update": last.isoformat() if last else None,
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/exchanges", tags=["Info"])
async def get_exchanges():
    """Список доступных бирж."""
    async with engine.connect() as conn:
        result = await conn.execute(
            text("SELECT DISTINCT exchange FROM funding_rates ORDER BY exchange")
        )
        return [row[0] for row in result.fetchall()]


@app.get("/symbols", tags=["Info"])
async def get_symbols(exchange: Optional[str] = None):
    """Список доступных символов."""
    async with engine.connect() as conn:
        if exchange:
            result = await conn.execute(
                text("SELECT DISTINCT symbol FROM funding_rates WHERE exchange = :exchange ORDER BY symbol"),
                {"exchange": exchange}
            )
        else:
            result = await conn.execute(
                text("SELECT DISTINCT symbol FROM funding_rates ORDER BY symbol")
            )
        return [row[0] for row in result.fetchall()]


@app.get("/funding", tags=["Funding Rates"])
async def get_funding_rates(
    exchange: Optional[str] = Query(None, description="Фильтр по бирже"),
    symbol: Optional[str] = Query(None, description="Фильтр по символу (BTC, ETH, ...)"),
    start: Optional[str] = Query(None, description="Начало периода (YYYY-MM-DD)"),
    end: Optional[str] = Query(None, description="Конец периода (YYYY-MM-DD)"),
    limit: int = Query(1000, ge=0, description="Лимит записей (0 = все)"),
    offset: int = Query(0, ge=0, description="Смещение"),
):
    """
    Получить funding rates с фильтрацией.

    Примеры:
    - /funding?symbol=BTC&limit=10
    - /funding?exchange=binance&start=2024-01-01&end=2024-01-31
    """
    conditions = []
    params = {}

    if exchange:
        conditions.append("exchange = :exchange")
        params["exchange"] = exchange.lower()
    if symbol:
        conditions.append("symbol = :symbol")
        params["symbol"] = symbol.upper()
    if start:
        conditions.append("funding_time >= :start")
        params["start"] = start
    if end:
        conditions.append("funding_time <= :end")
        params["end"] = end + "T23:59:59"

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    async with engine.connect() as conn:
        # Get total count
        result = await conn.execute(
            text(f"SELECT COUNT(*) FROM funding_rates {where}"), params
        )
        total = result.scalar()

        # Get data
        if limit > 0:
            query = f"""
                SELECT exchange, symbol, symbol_native, funding_rate, funding_time
                FROM funding_rates
                {where}
                ORDER BY funding_time DESC
                LIMIT :limit OFFSET :offset
            """
            params["limit"] = limit
            params["offset"] = offset
        else:
            query = f"""
                SELECT exchange, symbol, symbol_native, funding_rate, funding_time
                FROM funding_rates
                {where}
                ORDER BY funding_time DESC
            """

        result = await conn.execute(text(query), params)
        data = [
            {
                "exchange": row[0],
                "symbol": row[1],
                "symbol_native": row[2],
                "funding_rate": row[3],
                "funding_time": row[4].isoformat() if hasattr(row[4], 'isoformat') else row[4],
            }
            for row in result.fetchall()
        ]

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "data": data,
        }


@app.get("/funding/latest", tags=["Funding Rates"])
async def get_latest_funding(
    exchange: Optional[str] = Query(None, description="Фильтр по бирже"),
    symbol: Optional[str] = Query(None, description="Фильтр по символу"),
):
    """Получить последние funding rates для каждой пары биржа/символ."""
    conditions = []
    params = {}

    if exchange:
        conditions.append("exchange = :exchange")
        params["exchange"] = exchange.lower()
    if symbol:
        conditions.append("symbol = :symbol")
        params["symbol"] = symbol.upper()

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    async with engine.connect() as conn:
        result = await conn.execute(
            text(f"""
                SELECT DISTINCT ON (exchange, symbol)
                    exchange, symbol, symbol_native, funding_rate, funding_time
                FROM funding_rates
                {where}
                ORDER BY exchange, symbol, funding_time DESC
            """),
            params
        )

        return [
            {
                "exchange": row[0],
                "symbol": row[1],
                "symbol_native": row[2],
                "funding_rate": row[3],
                "funding_time": row[4].isoformat() if hasattr(row[4], 'isoformat') else row[4],
            }
            for row in result.fetchall()
        ]


@app.get("/funding/stats", tags=["Analytics"])
async def get_stats(
    exchange: Optional[str] = Query(None, description="Фильтр по бирже"),
    symbol: Optional[str] = Query(None, description="Фильтр по символу"),
    days: int = Query(30, ge=1, le=365, description="Период в днях"),
):
    """
    Статистика funding rates за период.

    Возвращает: count, avg, min, max для каждой пары биржа/символ.
    """
    conditions = ["funding_time >= :start_date"]
    start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    params = {"start_date": start_date}

    if exchange:
        conditions.append("exchange = :exchange")
        params["exchange"] = exchange.lower()
    if symbol:
        conditions.append("symbol = :symbol")
        params["symbol"] = symbol.upper()

    where = f"WHERE {' AND '.join(conditions)}"

    async with engine.connect() as conn:
        result = await conn.execute(
            text(f"""
                SELECT
                    exchange,
                    symbol,
                    COUNT(*) as count,
                    AVG(funding_rate) as avg_rate,
                    MIN(funding_rate) as min_rate,
                    MAX(funding_rate) as max_rate,
                    MIN(funding_time) as first_date,
                    MAX(funding_time) as last_date
                FROM funding_rates
                {where}
                GROUP BY exchange, symbol
                ORDER BY exchange, symbol
            """),
            params
        )

        return [
            {
                "exchange": row[0],
                "symbol": row[1],
                "count": row[2],
                "avg_rate": row[3],
                "avg_rate_percent": round(row[3] * 100, 6) if row[3] else 0,
                "min_rate": row[4],
                "max_rate": row[5],
                "first_date": row[6].strftime("%Y-%m-%d") if row[6] else None,
                "last_date": row[7].strftime("%Y-%m-%d") if row[7] else None,
            }
            for row in result.fetchall()
        ]


@app.get("/funding/history", tags=["Analytics"])
async def get_history(
    exchange: str = Query(..., description="Биржа"),
    symbol: str = Query(..., description="Символ"),
    interval: str = Query("1d", description="Интервал агрегации: 8h, 1d, 1w"),
    days: int = Query(30, ge=1, le=365, description="Период в днях"),
):
    """
    Агрегированная история funding rates.

    Интервалы:
    - 8h: каждые 8 часов (raw data)
    - 1d: дневные средние
    - 1w: недельные средние
    """
    start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")

    if interval == "8h":
        group_expr = "funding_time"
        time_expr = "funding_time"
    elif interval == "1d":
        group_expr = "funding_time::date"
        time_expr = "funding_time::date"
    elif interval == "1w":
        group_expr = "date_trunc('week', funding_time)"
        time_expr = "date_trunc('week', funding_time)"
    else:
        raise HTTPException(status_code=400, detail="Invalid interval. Use: 8h, 1d, 1w")

    async with engine.connect() as conn:
        result = await conn.execute(
            text(f"""
                SELECT
                    {time_expr} as time,
                    AVG(funding_rate) as avg_rate,
                    MIN(funding_rate) as min_rate,
                    MAX(funding_rate) as max_rate,
                    COUNT(*) as count
                FROM funding_rates
                WHERE exchange = :exchange AND symbol = :symbol AND funding_time >= :start_date
                GROUP BY {group_expr}
                ORDER BY time
            """),
            {"exchange": exchange.lower(), "symbol": symbol.upper(), "start_date": start_date}
        )

        return [
            {
                "time": row[0].isoformat() if hasattr(row[0], 'isoformat') else str(row[0]),
                "avg_rate": row[1],
                "min_rate": row[2],
                "max_rate": row[3],
                "count": row[4],
            }
            for row in result.fetchall()
        ]


@app.get("/funding/compare", tags=["Analytics"])
async def compare_exchanges(
    symbol: str = Query(..., description="Символ для сравнения"),
    days: int = Query(7, ge=1, le=90, description="Период в днях"),
):
    """Сравнение funding rates между биржами для одного символа."""
    start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")

    async with engine.connect() as conn:
        result = await conn.execute(
            text("""
                SELECT
                    exchange,
                    COUNT(*) as count,
                    AVG(funding_rate) as avg_rate,
                    SUM(funding_rate) as cumulative_rate
                FROM funding_rates
                WHERE symbol = :symbol AND funding_time >= :start_date
                GROUP BY exchange
                ORDER BY avg_rate DESC
            """),
            {"symbol": symbol.upper(), "start_date": start_date}
        )

        return {
            "symbol": symbol.upper(),
            "period_days": days,
            "exchanges": [
                {
                    "exchange": row[0],
                    "count": row[1],
                    "avg_rate": row[2],
                    "avg_rate_percent": round(row[2] * 100, 6) if row[2] else 0,
                    "cumulative_rate": row[3],
                    "cumulative_percent": round(row[3] * 100, 4) if row[3] else 0,
                }
                for row in result.fetchall()
            ]
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=12006)
