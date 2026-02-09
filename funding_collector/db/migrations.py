"""Database migrations for creating tables (PostgreSQL)."""
from ..config.settings import DATABASE_URL
from .connection import Database


FUNDING_RATES_TABLE = """
CREATE TABLE IF NOT EXISTS funding_rates (
    id SERIAL PRIMARY KEY,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    symbol_native TEXT NOT NULL,
    funding_rate DOUBLE PRECISION NOT NULL,
    funding_time TIMESTAMP NOT NULL,
    mark_price DOUBLE PRECISION,
    created_at TIMESTAMP DEFAULT NOW(),

    UNIQUE(exchange, symbol, funding_time)
);
"""

FUNDING_RATES_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_funding_exchange_symbol ON funding_rates(exchange, symbol);",
    "CREATE INDEX IF NOT EXISTS idx_funding_time ON funding_rates(funding_time);",
    "CREATE INDEX IF NOT EXISTS idx_funding_exchange_time ON funding_rates(exchange, funding_time);",
]

SYNC_STATUS_TABLE = """
CREATE TABLE IF NOT EXISTS sync_status (
    id SERIAL PRIMARY KEY,
    exchange TEXT NOT NULL,
    symbol TEXT NOT NULL,
    last_funding_time TIMESTAMP,
    records_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending',
    error_message TEXT,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,

    UNIQUE(exchange, symbol)
);
"""


async def run_migrations() -> None:
    """Run all database migrations."""
    print(f"Running database migrations...")
    print(f"  Database: {DATABASE_URL.split('@')[-1] if '@' in DATABASE_URL else DATABASE_URL}")

    # Create funding_rates table
    await Database.execute(FUNDING_RATES_TABLE)
    print("  - Created funding_rates table")

    # Create indexes
    for index_sql in FUNDING_RATES_INDEXES:
        await Database.execute(index_sql)
    print("  - Created funding_rates indexes")

    # Create sync_status table
    await Database.execute(SYNC_STATUS_TABLE)
    print("  - Created sync_status table")

    print("Migrations completed successfully!")


async def drop_tables() -> None:
    """Drop all tables (use with caution)."""
    await Database.execute("DROP TABLE IF EXISTS funding_rates;")
    await Database.execute("DROP TABLE IF EXISTS sync_status;")
    print("All tables dropped.")
