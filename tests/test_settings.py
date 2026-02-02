"""Tests for configuration settings."""
import pytest
from funding_collector.config.settings import (
    SYMBOLS,
    SYMBOL_MAPPING,
    RATE_LIMITS,
    BATCH_LIMITS,
    API_ENDPOINTS,
    EXCHANGE_START_DATES,
)


ALL_EXCHANGES = ["binance", "bybit", "deribit", "gateio", "hyperliquid"]


class TestSymbols:
    def test_symbols_count(self):
        assert len(SYMBOLS) == 12

    def test_original_symbols_present(self):
        for s in ["BTC", "ETH", "SOL", "XRP", "BNB"]:
            assert s in SYMBOLS

    def test_new_symbols_present(self):
        for s in ["DOGE", "AVAX", "LINK", "DOT", "MATIC", "ADA", "ATOM"]:
            assert s in SYMBOLS

    def test_no_duplicates(self):
        assert len(SYMBOLS) == len(set(SYMBOLS))


class TestSymbolMapping:
    def test_all_exchanges_present(self):
        for exchange in ALL_EXCHANGES:
            assert exchange in SYMBOL_MAPPING

    def test_binance_maps_all_symbols(self):
        for s in SYMBOLS:
            assert s in SYMBOL_MAPPING["binance"]
            assert SYMBOL_MAPPING["binance"][s] == f"{s}USDT"

    def test_bybit_maps_all_symbols(self):
        for s in SYMBOLS:
            assert s in SYMBOL_MAPPING["bybit"]
        # MATIC migrated to POL on Bybit
        assert SYMBOL_MAPPING["bybit"]["MATIC"] == "POLUSDT"
        assert SYMBOL_MAPPING["bybit"]["BTC"] == "BTCUSDT"

    def test_deribit_only_btc_eth(self):
        assert set(SYMBOL_MAPPING["deribit"].keys()) == {"BTC", "ETH"}
        assert SYMBOL_MAPPING["deribit"]["BTC"] == "BTC-PERPETUAL"
        assert SYMBOL_MAPPING["deribit"]["ETH"] == "ETH-PERPETUAL"

    def test_gateio_maps_all_symbols(self):
        for s in SYMBOLS:
            assert s in SYMBOL_MAPPING["gateio"]
            assert SYMBOL_MAPPING["gateio"][s] == f"{s}_USDT"

    def test_hyperliquid_maps_all_symbols(self):
        for s in SYMBOLS:
            assert s in SYMBOL_MAPPING["hyperliquid"]
        # MATIC migrated to POL on Hyperliquid
        assert SYMBOL_MAPPING["hyperliquid"]["MATIC"] == "POL"
        assert SYMBOL_MAPPING["hyperliquid"]["BTC"] == "BTC"


class TestRateLimits:
    def test_all_exchanges_have_rate_limits(self):
        for exchange in ALL_EXCHANGES:
            assert exchange in RATE_LIMITS
            assert RATE_LIMITS[exchange] > 0

    def test_specific_values(self):
        assert RATE_LIMITS["binance"] == 1.5
        assert RATE_LIMITS["bybit"] == 8.0
        assert RATE_LIMITS["deribit"] == 5.0
        assert RATE_LIMITS["gateio"] == 10.0
        assert RATE_LIMITS["hyperliquid"] == 10.0


class TestBatchLimits:
    def test_all_exchanges_have_batch_limits(self):
        for exchange in ALL_EXCHANGES:
            assert exchange in BATCH_LIMITS
            assert BATCH_LIMITS[exchange] > 0

    def test_specific_values(self):
        assert BATCH_LIMITS["gateio"] == 1000
        assert BATCH_LIMITS["hyperliquid"] == 500


class TestAPIEndpoints:
    def test_all_exchanges_have_endpoints(self):
        for exchange in ALL_EXCHANGES:
            assert exchange in API_ENDPOINTS
            assert API_ENDPOINTS[exchange].startswith("https://")

    def test_hyperliquid_is_post_endpoint(self):
        assert "hyperliquid.xyz/info" in API_ENDPOINTS["hyperliquid"]


class TestExchangeStartDates:
    def test_all_exchanges_have_start_dates(self):
        for exchange in ALL_EXCHANGES:
            assert exchange in EXCHANGE_START_DATES

    def test_actual_start_dates(self):
        assert EXCHANGE_START_DATES["binance"] == "2019-09-10"
        assert EXCHANGE_START_DATES["bybit"] == "2020-03-25"
        assert EXCHANGE_START_DATES["deribit"] == "2019-04-30"
        assert EXCHANGE_START_DATES["gateio"] == "2019-11-18"
        assert EXCHANGE_START_DATES["hyperliquid"] == "2023-05-12"

    def test_deribit_earliest(self):
        """Deribit has the oldest funding rate data."""
        dates = list(EXCHANGE_START_DATES.values())
        assert EXCHANGE_START_DATES["deribit"] == min(dates)
