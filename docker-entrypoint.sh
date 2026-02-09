#!/bin/bash
set -e

echo "=== Funding Rate Collector ==="
echo "Database: PostgreSQL @ ${DB_HOST:-db}:${DB_PORT:-5432}/${DB_NAME:-funding}"

# Run migrations
python -c "
import asyncio
from funding_collector import run_migrations
asyncio.run(run_migrations())
"

# Check if database has records
python -c "
import asyncio, asyncpg, os

async def check():
    conn = await asyncpg.connect(
        host=os.environ.get('DB_HOST', 'db'),
        port=int(os.environ.get('DB_PORT', '5432')),
        database=os.environ.get('DB_NAME', 'funding'),
        user=os.environ.get('DB_USER', 'funding_user'),
        password=os.environ.get('DB_PASSWORD', 'funding_pass'),
    )
    count = await conn.fetchval('SELECT COUNT(*) FROM funding_rates')
    await conn.close()
    print(f'Records: {count}')
    return count > 0

result = asyncio.run(check())
exit(0 if result else 1)
" || {
    echo "Running initial collection..."
    python update_funding.py
}

echo "Starting cron (updates at XX:00:10)..."
cron -f
