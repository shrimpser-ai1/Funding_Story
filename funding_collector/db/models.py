"""Database models and queries for funding rates (PostgreSQL)."""
from datetime import datetime
from typing import Optional

from .connection import Database


class FundingRateModel:
    """Model for funding_rates table operations."""

    @staticmethod
    async def upsert_batch(records: list[dict]) -> int:
        """
        Insert or update batch of funding rate records.
        Returns number of affected rows.
        """
        if not records:
            return 0

        query = """
            INSERT INTO funding_rates
                (exchange, symbol, symbol_native, funding_rate, funding_time, mark_price)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (exchange, symbol, funding_time)
            DO UPDATE SET
                funding_rate = EXCLUDED.funding_rate,
                mark_price = EXCLUDED.mark_price
        """

        def to_naive_utc(dt):
            """Convert to naive UTC datetime for PostgreSQL TIMESTAMP WITHOUT TIMEZONE."""
            if isinstance(dt, str):
                dt = datetime.fromisoformat(dt.replace('Z', '+00:00'))
            if dt.tzinfo is not None:
                return dt.replace(tzinfo=None)
            return dt

        args = [
            (
                r["exchange"],
                r["symbol"],
                r["symbol_native"],
                float(r["funding_rate"]),
                to_naive_utc(r["funding_time"]),
                float(r["mark_price"]) if r.get("mark_price") else None,
            )
            for r in records
        ]

        await Database.executemany(query, args)
        return len(records)

    @staticmethod
    async def get_last_funding_time(exchange: str, symbol: str) -> Optional[datetime]:
        """Get the last funding time for exchange/symbol pair."""
        query = """
            SELECT MAX(funding_time)
            FROM funding_rates
            WHERE exchange = ? AND symbol = ?
        """
        result = await Database.fetchval(query, exchange, symbol)
        if result:
            return datetime.fromisoformat(result) if isinstance(result, str) else result
        return None

    @staticmethod
    async def get_count(exchange: str, symbol: str) -> int:
        """Get record count for exchange/symbol pair."""
        query = """
            SELECT COUNT(*)
            FROM funding_rates
            WHERE exchange = ? AND symbol = ?
        """
        return await Database.fetchval(query, exchange, symbol) or 0

    @staticmethod
    async def get_total_count() -> int:
        """Get total record count."""
        query = "SELECT COUNT(*) FROM funding_rates"
        return await Database.fetchval(query) or 0

    @staticmethod
    async def get_stats_by_exchange() -> list:
        """Get statistics grouped by exchange."""
        query = """
            SELECT
                exchange,
                symbol,
                COUNT(*) as count,
                MIN(funding_time) as min_time,
                MAX(funding_time) as max_time
            FROM funding_rates
            GROUP BY exchange, symbol
            ORDER BY exchange, symbol
        """
        return await Database.fetch(query)


class SyncStatusModel:
    """Model for sync_status table operations."""

    @staticmethod
    async def get_status(exchange: str, symbol: str) -> Optional[dict]:
        """Get sync status for exchange/symbol pair."""
        query = """
            SELECT * FROM sync_status
            WHERE exchange = ? AND symbol = ?
        """
        return await Database.fetchrow(query, exchange, symbol)

    @staticmethod
    async def upsert_status(
        exchange: str,
        symbol: str,
        status: str,
        last_funding_time: Optional[datetime] = None,
        records_count: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        """Insert or update sync status."""
        now = datetime.utcnow()  # naive UTC
        started_at = now if status == "in_progress" else None
        completed_at = now if status == "completed" else None

        # Convert to naive UTC for PostgreSQL TIMESTAMP WITHOUT TIMEZONE
        last_time_val = None
        if last_funding_time:
            if last_funding_time.tzinfo is not None:
                last_time_val = last_funding_time.replace(tzinfo=None)
            else:
                last_time_val = last_funding_time

        query = """
            INSERT INTO sync_status
                (exchange, symbol, status, last_funding_time, records_count,
                 error_message, started_at, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (exchange, symbol)
            DO UPDATE SET
                status = EXCLUDED.status,
                last_funding_time = COALESCE(EXCLUDED.last_funding_time, sync_status.last_funding_time),
                records_count = COALESCE(EXCLUDED.records_count, sync_status.records_count),
                error_message = EXCLUDED.error_message,
                started_at = CASE
                    WHEN EXCLUDED.status = 'in_progress' AND sync_status.status != 'in_progress'
                    THEN EXCLUDED.started_at
                    ELSE sync_status.started_at
                END,
                completed_at = CASE
                    WHEN EXCLUDED.status = 'completed' THEN EXCLUDED.completed_at
                    ELSE NULL
                END
        """
        await Database.execute(
            query, exchange, symbol, status, last_time_val, records_count,
            error_message, started_at, completed_at
        )

    @staticmethod
    async def get_all_statuses() -> list:
        """Get all sync statuses."""
        query = """
            SELECT * FROM sync_status
            ORDER BY exchange, symbol
        """
        return await Database.fetch(query)

    @staticmethod
    async def reset_in_progress() -> None:
        """Reset all in_progress statuses to pending (for restart after crash)."""
        query = """
            UPDATE sync_status
            SET status = 'pending', error_message = NULL
            WHERE status = 'in_progress'
        """
        await Database.execute(query)
