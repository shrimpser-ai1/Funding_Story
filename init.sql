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

CREATE INDEX IF NOT EXISTS idx_funding_exchange_symbol ON funding_rates(exchange, symbol);
CREATE INDEX IF NOT EXISTS idx_funding_time ON funding_rates(funding_time);
CREATE INDEX IF NOT EXISTS idx_funding_exchange_time ON funding_rates(exchange, funding_time);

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
