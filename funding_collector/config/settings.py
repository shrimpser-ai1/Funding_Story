"""Configuration settings for funding rate collector."""
import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent.parent

# Database settings (PostgreSQL)
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5437")
DB_NAME = os.getenv("DB_NAME", "funding")
DB_USER = os.getenv("DB_USER", "funding_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "funding_pass")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

# Collection settings (global fallback, per-exchange dates override below)
START_DATE = "2019-04-01"
START_TIMESTAMP = int(datetime.strptime(START_DATE, "%Y-%m-%d").timestamp() * 1000)

# Symbols to collect
SYMBOLS = [
    "BTC", "ETH", "SOL", "XRP", "BNB",
    "DOGE", "AVAX", "LINK", "DOT", "MATIC", "ADA", "ATOM",
]

# Symbol mapping per exchange
# Note: Bybit and Hyperliquid migrated MATIC → POL
SYMBOL_MAPPING = {
    "binance": {s: f"{s}USDT" for s in SYMBOLS},
    "bybit": {**{s: f"{s}USDT" for s in SYMBOLS}, "MATIC": "POLUSDT"},
    "deribit": {
        "BTC": "BTC-PERPETUAL",
        "ETH": "ETH-PERPETUAL",
    },
    "gateio": {s: f"{s}_USDT" for s in SYMBOLS},
    "hyperliquid": {**{s: s for s in SYMBOLS}, "MATIC": "POL"},
}

# Rate limits (requests per second)
RATE_LIMITS = {
    "binance": 1.5,
    "bybit": 8.0,
    "deribit": 5.0,
    "gateio": 10.0,
    "hyperliquid": 10.0,
}

# API endpoints
API_ENDPOINTS = {
    "binance": "https://fapi.binance.com/fapi/v1/fundingRate",
    "bybit": "https://api.bybit.com/v5/market/funding/history",
    "deribit": "https://www.deribit.com/api/v2/public/get_funding_rate_history",
    "gateio": "https://api.gateio.ws/api/v4/futures/usdt/funding_rate",
    "hyperliquid": "https://api.hyperliquid.xyz/info",
}

# Batch sizes per exchange (max records per request)
BATCH_LIMITS = {
    "binance": 1000,
    "bybit": 200,
    "deribit": 744,
    "gateio": 1000,
    "hyperliquid": 500,
}

# Time window per request (ms) - for exchanges that need it
BATCH_TIME_WINDOW = {
    "deribit": 31 * 24 * 60 * 60 * 1000,  # 31 days in ms
}

# Per-exchange start dates (earliest available funding rate data)
EXCHANGE_START_DATES = {
    "binance": "2019-09-10",
    "bybit": "2020-03-25",
    "deribit": "2019-04-30",
    "gateio": "2019-11-18",
    "hyperliquid": "2023-05-12",
}

# Retry settings
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0  # seconds
RATE_LIMIT_RETRY_DELAY = 60  # seconds

# Database batch size for inserts
DB_BATCH_SIZE = 500

# Validation limits
MAX_FUNDING_RATE = 0.1  # 10% - reasonable max
MIN_FUNDING_RATE = -0.1  # -10% - reasonable min
