"""REST API for funding rate data."""
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional
from contextlib import contextmanager

from fastapi import FastAPI, Query, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

DB_PATH = os.getenv("DB_PATH", "funding.db")

app = FastAPI(
    title="Funding Rate API",
    description="API для получения исторических данных funding rate",
    version="1.0.0",
)


@contextmanager
def get_db():
    """Database connection context manager."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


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
def health_check():
    """Проверка состояния сервиса."""
    try:
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM funding_rates")
            total = cur.fetchone()[0]
            cur.execute("SELECT MAX(funding_time) FROM funding_rates")
            last = cur.fetchone()[0]
            return {
                "status": "ok",
                "database": DB_PATH,
                "total_records": total,
                "last_update": last,
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/exchanges", tags=["Info"])
def get_exchanges():
    """Список доступных бирж."""
    with get_db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT exchange FROM funding_rates ORDER BY exchange")
        return [row[0] for row in cur.fetchall()]


@app.get("/symbols", tags=["Info"])
def get_symbols(exchange: Optional[str] = None):
    """Список доступных символов."""
    with get_db() as conn:
        cur = conn.cursor()
        if exchange:
            cur.execute(
                "SELECT DISTINCT symbol FROM funding_rates WHERE exchange = ? ORDER BY symbol",
                (exchange,)
            )
        else:
            cur.execute("SELECT DISTINCT symbol FROM funding_rates ORDER BY symbol")
        return [row[0] for row in cur.fetchall()]


@app.get("/funding", tags=["Funding Rates"])
def get_funding_rates(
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
    params = []

    if exchange:
        conditions.append("exchange = ?")
        params.append(exchange.lower())
    if symbol:
        conditions.append("symbol = ?")
        params.append(symbol.upper())
    if start:
        conditions.append("funding_time >= ?")
        params.append(start)
    if end:
        conditions.append("funding_time <= ?")
        params.append(end + "T23:59:59")

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with get_db() as conn:
        cur = conn.cursor()

        # Get total count
        cur.execute(f"SELECT COUNT(*) FROM funding_rates {where}", params)
        total = cur.fetchone()[0]

        # Get data
        if limit > 0:
            cur.execute(
                f"""
                SELECT exchange, symbol, symbol_native, funding_rate, funding_time
                FROM funding_rates
                {where}
                ORDER BY funding_time DESC
                LIMIT ? OFFSET ?
                """,
                params + [limit, offset]
            )
        else:
            cur.execute(
                f"""
                SELECT exchange, symbol, symbol_native, funding_rate, funding_time
                FROM funding_rates
                {where}
                ORDER BY funding_time DESC
                """,
                params
            )

        data = [
            {
                "exchange": row["exchange"],
                "symbol": row["symbol"],
                "symbol_native": row["symbol_native"],
                "funding_rate": row["funding_rate"],
                "funding_time": row["funding_time"],
            }
            for row in cur.fetchall()
        ]

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "data": data,
        }


@app.get("/funding/latest", tags=["Funding Rates"])
def get_latest_funding(
    exchange: Optional[str] = Query(None, description="Фильтр по бирже"),
    symbol: Optional[str] = Query(None, description="Фильтр по символу"),
):
    """Получить последние funding rates для каждой пары биржа/символ."""
    conditions = []
    params = []

    if exchange:
        conditions.append("exchange = ?")
        params.append(exchange.lower())
    if symbol:
        conditions.append("symbol = ?")
        params.append(symbol.upper())

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT exchange, symbol, symbol_native, funding_rate, funding_time
            FROM funding_rates
            {where}
            GROUP BY exchange, symbol
            HAVING funding_time = MAX(funding_time)
            ORDER BY exchange, symbol
            """,
            params
        )

        return [
            {
                "exchange": row["exchange"],
                "symbol": row["symbol"],
                "symbol_native": row["symbol_native"],
                "funding_rate": row["funding_rate"],
                "funding_time": row["funding_time"],
            }
            for row in cur.fetchall()
        ]


@app.get("/funding/stats", tags=["Analytics"])
def get_stats(
    exchange: Optional[str] = Query(None, description="Фильтр по бирже"),
    symbol: Optional[str] = Query(None, description="Фильтр по символу"),
    days: int = Query(30, ge=1, le=365, description="Период в днях"),
):
    """
    Статистика funding rates за период.

    Возвращает: count, avg, min, max для каждой пары биржа/символ.
    """
    conditions = ["funding_time >= ?"]
    start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    params = [start_date]

    if exchange:
        conditions.append("exchange = ?")
        params.append(exchange.lower())
    if symbol:
        conditions.append("symbol = ?")
        params.append(symbol.upper())

    where = f"WHERE {' AND '.join(conditions)}"

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            f"""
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
            """,
            params
        )

        return [
            {
                "exchange": row["exchange"],
                "symbol": row["symbol"],
                "count": row["count"],
                "avg_rate": row["avg_rate"],
                "avg_rate_percent": round(row["avg_rate"] * 100, 6),
                "min_rate": row["min_rate"],
                "max_rate": row["max_rate"],
                "first_date": row["first_date"][:10] if row["first_date"] else None,
                "last_date": row["last_date"][:10] if row["last_date"] else None,
            }
            for row in cur.fetchall()
        ]


@app.get("/funding/history", tags=["Analytics"])
def get_history(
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
        group_expr = "date(funding_time)"
        time_expr = "date(funding_time)"
    elif interval == "1w":
        group_expr = "strftime('%Y-%W', funding_time)"
        time_expr = "date(funding_time, 'weekday 0', '-6 days')"
    else:
        raise HTTPException(status_code=400, detail="Invalid interval. Use: 8h, 1d, 1w")

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT
                {time_expr} as time,
                AVG(funding_rate) as avg_rate,
                MIN(funding_rate) as min_rate,
                MAX(funding_rate) as max_rate,
                COUNT(*) as count
            FROM funding_rates
            WHERE exchange = ? AND symbol = ? AND funding_time >= ?
            GROUP BY {group_expr}
            ORDER BY time
            """,
            (exchange.lower(), symbol.upper(), start_date)
        )

        return [
            {
                "time": row["time"],
                "avg_rate": row["avg_rate"],
                "min_rate": row["min_rate"],
                "max_rate": row["max_rate"],
                "count": row["count"],
            }
            for row in cur.fetchall()
        ]


@app.get("/funding/compare", tags=["Analytics"])
def compare_exchanges(
    symbol: str = Query(..., description="Символ для сравнения"),
    days: int = Query(7, ge=1, le=90, description="Период в днях"),
):
    """Сравнение funding rates между биржами для одного символа."""
    start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                exchange,
                COUNT(*) as count,
                AVG(funding_rate) as avg_rate,
                SUM(funding_rate) as cumulative_rate
            FROM funding_rates
            WHERE symbol = ? AND funding_time >= ?
            GROUP BY exchange
            ORDER BY avg_rate DESC
            """,
            (symbol.upper(), start_date)
        )

        return {
            "symbol": symbol.upper(),
            "period_days": days,
            "exchanges": [
                {
                    "exchange": row["exchange"],
                    "count": row["count"],
                    "avg_rate": row["avg_rate"],
                    "avg_rate_percent": round(row["avg_rate"] * 100, 6),
                    "cumulative_rate": row["cumulative_rate"],
                    "cumulative_percent": round(row["cumulative_rate"] * 100, 4),
                }
                for row in cur.fetchall()
            ]
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=12006)
