"""Tests for funding collector."""
import pytest
from datetime import datetime
from unittest.mock import MagicMock, AsyncMock, patch

from funding_collector.collectors.funding_collector import FundingCollector
from funding_collector.config.settings import EXCHANGE_START_DATES
from funding_collector.exchanges import (
    BinanceExchange,
    BybitExchange,
    DeribitExchange,
    GateIOExchange,
    HyperliquidExchange,
)


class TestExchangeClasses:
    def test_all_exchanges_registered(self):
        expected = {"binance", "bybit", "deribit", "gateio", "hyperliquid"}
        assert set(FundingCollector.EXCHANGE_CLASSES.keys()) == expected

    def test_exchange_class_types(self):
        assert FundingCollector.EXCHANGE_CLASSES["binance"] is BinanceExchange
        assert FundingCollector.EXCHANGE_CLASSES["bybit"] is BybitExchange
        assert FundingCollector.EXCHANGE_CLASSES["deribit"] is DeribitExchange
        assert FundingCollector.EXCHANGE_CLASSES["gateio"] is GateIOExchange
        assert FundingCollector.EXCHANGE_CLASSES["hyperliquid"] is HyperliquidExchange


class TestCollectorInit:
    def test_default_exchanges(self):
        collector = FundingCollector()
        assert set(collector.exchanges) == {"binance", "bybit", "deribit", "gateio", "hyperliquid"}

    def test_specific_exchanges(self):
        collector = FundingCollector(exchanges=["gateio", "hyperliquid"])
        assert collector.exchanges == ["gateio", "hyperliquid"]

    def test_default_symbols(self):
        collector = FundingCollector()
        assert len(collector.symbols) == 12

    def test_specific_symbols(self):
        collector = FundingCollector(symbols=["BTC", "ETH"])
        assert collector.symbols == ["BTC", "ETH"]


class TestPerExchangeStartDates:
    def test_collector_uses_exchange_start_dates(self):
        """All registered exchanges must have a start date."""
        for exchange in FundingCollector.EXCHANGE_CLASSES:
            assert exchange in EXCHANGE_START_DATES
            # Verify date is parseable
            dt = datetime.strptime(EXCHANGE_START_DATES[exchange], "%Y-%m-%d")
            assert dt.year >= 2019

    def test_hyperliquid_starts_after_others(self):
        hl_date = datetime.strptime(EXCHANGE_START_DATES["hyperliquid"], "%Y-%m-%d")
        for ex, date_str in EXCHANGE_START_DATES.items():
            if ex != "hyperliquid":
                other_date = datetime.strptime(date_str, "%Y-%m-%d")
                assert hl_date > other_date


class TestSymbolSkipping:
    @pytest.mark.asyncio
    async def test_skips_unmapped_symbol(self):
        """Deribit should skip SOL (no mapping)."""
        collector = FundingCollector(exchanges=["deribit"], symbols=["SOL"])
        logger_mock = MagicMock()

        with patch("funding_collector.collectors.funding_collector.get_exchange_logger", return_value=logger_mock):
            with patch("funding_collector.collectors.funding_collector.FundingRateModel"):
                with patch("funding_collector.collectors.funding_collector.SyncStatusModel"):
                    result = await collector.collect_symbol("deribit", "SOL")

        assert result == 0
