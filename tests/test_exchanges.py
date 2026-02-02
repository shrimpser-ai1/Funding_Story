"""Tests for exchange implementations with mocked API responses."""
import pytest
from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from funding_collector.exchanges.binance import BinanceExchange
from funding_collector.exchanges.bybit import BybitExchange
from funding_collector.exchanges.deribit import DeribitExchange
from funding_collector.exchanges.gateio import GateIOExchange
from funding_collector.exchanges.hyperliquid import HyperliquidExchange


def make_logger():
    return MagicMock()


# --- Binance ---

class TestBinanceExchange:
    @pytest.fixture
    def exchange(self):
        return BinanceExchange(rate_limit=10.0, logger=make_logger())

    @pytest.mark.asyncio
    async def test_fetch_funding_history(self, exchange):
        mock_data = [
            {
                "symbol": "BTCUSDT",
                "fundingRate": "0.00010000",
                "fundingTime": 1609459200000,
                "markPrice": "29000.50",
            },
            {
                "symbol": "BTCUSDT",
                "fundingRate": "0.00015000",
                "fundingTime": 1609488000000,
                "markPrice": "29100.00",
            },
        ]
        exchange._request = AsyncMock(return_value=mock_data)

        records = await exchange.fetch_funding_history("BTC", "BTCUSDT", 1609459200000, 1609545600000)
        assert len(records) == 2
        assert records[0].symbol == "BTC"
        assert records[0].funding_rate == Decimal("0.00010000")
        assert records[0].mark_price == Decimal("29000.50")

    @pytest.mark.asyncio
    async def test_fetch_funding_history_skips_invalid(self, exchange):
        mock_data = [
            {"symbol": "BTCUSDT", "fundingRate": "0.5", "fundingTime": 1609459200000},  # Too high
            {"symbol": "BTCUSDT", "fundingRate": "0.0001", "fundingTime": 1609459200000},
        ]
        exchange._request = AsyncMock(return_value=mock_data)

        records = await exchange.fetch_funding_history("BTC", "BTCUSDT", 1609459200000, 1609545600000)
        assert len(records) == 1

    @pytest.mark.asyncio
    async def test_fetch_all_pagination(self, exchange):
        batch1 = [
            {"symbol": "BTCUSDT", "fundingRate": "0.0001", "fundingTime": 1609459200000, "markPrice": "29000"},
        ] * 1000  # Full batch
        batch2 = [
            {"symbol": "BTCUSDT", "fundingRate": "0.0002", "fundingTime": 1609545600000, "markPrice": "30000"},
        ]

        exchange._request = AsyncMock(side_effect=[batch1, batch2])

        batches = []
        async for records in exchange.fetch_all_funding_history("BTC", "BTCUSDT", 1609459200000, 1609632000000):
            batches.append(records)

        assert len(batches) == 2


# --- Bybit ---

class TestBybitExchange:
    @pytest.fixture
    def exchange(self):
        return BybitExchange(rate_limit=10.0, logger=make_logger())

    @pytest.mark.asyncio
    async def test_fetch_funding_history(self, exchange):
        mock_data = {
            "retCode": 0,
            "retMsg": "OK",
            "result": {
                "list": [
                    {"symbol": "BTCUSDT", "fundingRate": "0.0001", "fundingRateTimestamp": "1609459200000"},
                    {"symbol": "BTCUSDT", "fundingRate": "0.00012", "fundingRateTimestamp": "1609488000000"},
                ]
            },
        }
        exchange._request = AsyncMock(return_value=mock_data)

        records = await exchange.fetch_funding_history("BTC", "BTCUSDT", 1609459200000, 1609545600000)
        assert len(records) == 2
        assert records[0].funding_rate == Decimal("0.0001")
        assert records[0].mark_price is None

    @pytest.mark.asyncio
    async def test_api_error(self, exchange):
        mock_data = {"retCode": 10001, "retMsg": "Invalid symbol"}
        exchange._request = AsyncMock(return_value=mock_data)

        with pytest.raises(Exception, match="Bybit API error"):
            await exchange.fetch_funding_history("BTC", "BTCUSDT", 0, 1000)


# --- Deribit ---

class TestDeribitExchange:
    @pytest.fixture
    def exchange(self):
        return DeribitExchange(rate_limit=10.0, logger=make_logger())

    @pytest.mark.asyncio
    async def test_fetch_funding_history_8h_filter(self, exchange):
        mock_data = {
            "result": [
                {"timestamp": 1609459200000, "interest_8h": "0.0001", "index_price": 29000},  # 00:00
                {"timestamp": 1609462800000, "interest_8h": "0.00011", "index_price": 29050},  # 01:00 (skip)
                {"timestamp": 1609488000000, "interest_8h": "0.00012", "index_price": 29100},  # 08:00
            ]
        }
        exchange._request = AsyncMock(return_value=mock_data)

        records = await exchange.fetch_funding_history("BTC", "BTC-PERPETUAL", 1609459200000, 1609545600000)
        assert len(records) == 2  # Only 00:00 and 08:00
        assert records[0].mark_price is not None


# --- Gate.io ---

class TestGateIOExchange:
    @pytest.fixture
    def exchange(self):
        return GateIOExchange(rate_limit=10.0, logger=make_logger())

    @pytest.mark.asyncio
    async def test_fetch_funding_history(self, exchange):
        mock_data = [
            {"t": 1609459200, "r": "0.0001"},
            {"t": 1609488000, "r": "0.00015"},
        ]
        exchange._request = AsyncMock(return_value=mock_data)

        records = await exchange.fetch_funding_history("BTC", "BTC_USDT", 1609459200000, 1609545600000)
        assert len(records) == 2
        assert records[0].funding_rate == Decimal("0.0001")
        assert records[0].mark_price is None
        # Verify timestamp conversion (seconds → ms → datetime)
        assert records[0].funding_time.year == 2021

    @pytest.mark.asyncio
    async def test_timestamps_in_seconds(self, exchange):
        """Gate.io uses seconds in params, verify conversion."""
        mock_data = [{"t": 1609459200, "r": "0.0001"}]
        exchange._request = AsyncMock(return_value=mock_data)

        await exchange.fetch_funding_history("BTC", "BTC_USDT", 1609459200000, 1609545600000)

        call_args = exchange._request.call_args
        params = call_args[0][1]
        # from/to should be in seconds
        assert params["from"] == 1609459200
        assert params["to"] == 1609545600

    @pytest.mark.asyncio
    async def test_empty_response(self, exchange):
        exchange._request = AsyncMock(return_value=[])

        records = await exchange.fetch_funding_history("BTC", "BTC_USDT", 0, 1000)
        assert records == []

    @pytest.mark.asyncio
    async def test_fetch_all_pagination(self, exchange):
        # Gate.io returns newest-first, paginate backward via 'to' cursor
        base_t = 1700000000
        batch1 = [{"t": base_t - i * 28800, "r": "0.0001"} for i in range(1000)]
        batch2 = [{"t": 1609459200, "r": "0.0002"}]

        exchange._request = AsyncMock(side_effect=[batch1, batch2])

        batches = []
        async for records in exchange.fetch_all_funding_history("BTC", "BTC_USDT", 1609459200000, 1700000000000):
            batches.append(records)

        assert len(batches) == 2


# --- Hyperliquid ---

class TestHyperliquidExchange:
    @pytest.fixture
    def exchange(self):
        return HyperliquidExchange(rate_limit=10.0, logger=make_logger())

    @pytest.mark.asyncio
    async def test_fetch_funding_history(self, exchange):
        mock_data = [
            {"coin": "BTC", "fundingRate": "0.00005", "premium": "0.0001", "time": 1609459200000},
            {"coin": "BTC", "fundingRate": "0.00006", "premium": "0.00012", "time": 1609462800000},
        ]
        exchange._request = AsyncMock(return_value=mock_data)

        records = await exchange.fetch_funding_history("BTC", "BTC", 1609459200000, 1609545600000)
        assert len(records) == 2
        assert records[0].funding_rate == Decimal("0.00005")
        assert records[0].mark_price is None
        assert records[0].symbol_native == "BTC"

    @pytest.mark.asyncio
    async def test_post_method_used(self, exchange):
        """Verify POST method and json_body are passed."""
        mock_data = [{"coin": "BTC", "fundingRate": "0.0001", "premium": "0.0002", "time": 1609459200000}]
        exchange._request = AsyncMock(return_value=mock_data)

        await exchange.fetch_funding_history("BTC", "BTC", 1609459200000, 1609545600000)

        call_args = exchange._request.call_args
        assert call_args.kwargs.get("method") == "POST" or call_args[1].get("method") == "POST"

    @pytest.mark.asyncio
    async def test_filters_by_end_time(self, exchange):
        """Records past end_time should be filtered out."""
        mock_data = [
            {"coin": "BTC", "fundingRate": "0.0001", "premium": "0.0002", "time": 1609459200000},
            {"coin": "BTC", "fundingRate": "0.0001", "premium": "0.0002", "time": 9999999999999},  # Far future
        ]
        exchange._request = AsyncMock(return_value=mock_data)

        records = await exchange.fetch_funding_history("BTC", "BTC", 1609459200000, 1609545600000)
        assert len(records) == 1

    @pytest.mark.asyncio
    async def test_fetch_all_pagination(self, exchange):
        batch1 = [
            {"coin": "BTC", "fundingRate": "0.0001", "premium": "0.0002", "time": 1609459200000 + i * 3600000}
            for i in range(500)
        ]
        batch2 = [
            {"coin": "BTC", "fundingRate": "0.0002", "premium": "0.0003", "time": 1609459200000 + 501 * 3600000}
        ]

        exchange._request = AsyncMock(side_effect=[batch1, batch2])

        batches = []
        async for records in exchange.fetch_all_funding_history("BTC", "BTC", 1609459200000, 1700000000000):
            batches.append(records)

        assert len(batches) == 2

    @pytest.mark.asyncio
    async def test_empty_response(self, exchange):
        exchange._request = AsyncMock(return_value=[])

        records = await exchange.fetch_funding_history("BTC", "BTC", 0, 1000)
        assert records == []
