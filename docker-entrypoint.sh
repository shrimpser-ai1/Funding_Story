#!/bin/bash
set -e

echo "=== Funding Rate Collector ==="
echo "Database: $DB_PATH"

# Run migrations
python -c "
import asyncio
from funding_collector import run_migrations
asyncio.run(run_migrations())
"

# Initial collection if database is empty
python -c "
import sqlite3, os
conn = sqlite3.connect(os.environ.get('DB_PATH', 'funding.db'))
count = conn.execute('SELECT COUNT(*) FROM funding_rates').fetchone()[0]
conn.close()
print(f'Records: {count}')
exit(0 if count > 0 else 1)
" || {
    echo "Running initial collection..."
    python update_funding.py
}

echo "Starting cron (updates at XX:00:10)..."
cron -f
