"""Tests for base exchange classes."""
import pytest
from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from funding_collector.exchanges.base import FundingRecord, BaseExchange


class TestFundingRecord:
    def test_creation(self):
        record = FundingRecord(
            symbol="BTC",
            symbol_native="BTCUSDT",
            funding_rate=Decimal("0.0001"),
            funding_time=datetime(2024, 1, 1, 0, 0, 0),
            mark_price=Decimal("42000.5"),
        )
        assert record.symbol == "BTC"
        assert record.symbol_native == "BTCUSDT"
        assert record.funding_rate == Decimal("0.0001")
        assert record.funding_time == datetime(2024, 1, 1)
        assert record.mark_price == Decimal("42000.5")

    def test_creation_without_mark_price(self):
        record = FundingRecord(
            symbol="BTC",
            symbol_native="BTCUSDT",
            funding_rate=Decimal("0.0001"),
            funding_time=datetime(2024, 1, 1),
        )
        assert record.mark_price is None

    def test_to_dict(self):
        record = FundingRecord(
            symbol="BTC",
            symbol_native="BTCUSDT",
            funding_rate=Decimal("0.0001"),
            funding_time=datetime(2024, 1, 1),
            mark_price=Decimal("42000"),
        )
        result = record.to_dict("binance")
        assert result == {
            "exchange": "binance",
            "symbol": "BTC",
            "symbol_native": "BTCUSDT",
            "funding_rate": Decimal("0.0001"),
            "funding_time": datetime(2024, 1, 1),
            "mark_price": Decimal("42000"),
        }

    def test_to_dict_none_mark_price(self):
        record = FundingRecord(
            symbol="ETH",
            symbol_native="ETH-USDT-SWAP",
            funding_rate=Decimal("-0.0002"),
            funding_time=datetime(2024, 6, 15, 8, 0, 0),
        )
        result = record.to_dict("okx")
        assert result["exchange"] == "okx"
        assert result["mark_price"] is None


class TestBaseExchangeInit:
    def test_rate_limit_calculation(self):
        logger = MagicMock()
        # Create a concrete subclass for testing
        class DummyExchange(BaseExchange):
            name = "dummy"
            async def fetch_funding_history(self, *args, **kwargs):
                return []
            async def fetch_all_funding_history(self, *args, **kwargs):
                yield []

        exchange = DummyExchange(rate_limit=5.0, logger=logger)
        assert exchange.rate_limit == 5.0
        assert exchange.min_interval == pytest.approx(0.2)
        assert exchange.last_request_time == 0.0


class TestBaseExchangeRequest:
    @pytest.fixture
    def dummy_exchange(self):
        logger = MagicMock()
        class DummyExchange(BaseExchange):
            name = "dummy"
            async def fetch_funding_history(self, *args, **kwargs):
                return []
            async def fetch_all_funding_history(self, *args, **kwargs):
                yield []
        return DummyExchange(rate_limit=100.0, logger=logger)

    @pytest.mark.asyncio
    async def test_request_get(self, dummy_exchange):
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={"data": []})
        mock_response.raise_for_status = MagicMock()
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = AsyncMock()
        mock_session.get = MagicMock(return_value=mock_response)
        mock_session.closed = False
        dummy_exchange._session = mock_session

        result = await dummy_exchange._request("https://example.com", {"key": "val"})
        assert result == {"data": []}
        mock_session.get.assert_called_once()

    @pytest.mark.asyncio
    async def test_request_post(self, dummy_exchange):
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=[{"coin": "BTC"}])
        mock_response.raise_for_status = MagicMock()
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = AsyncMock()
        mock_session.post = MagicMock(return_value=mock_response)
        mock_session.closed = False
        dummy_exchange._session = mock_session

        json_body = {"type": "fundingHistory", "coin": "BTC"}
        result = await dummy_exchange._request(
            "https://api.hyperliquid.xyz/info",
            params={},
            method="POST",
            json_body=json_body,
        )
        assert result == [{"coin": "BTC"}]
        mock_session.post.assert_called_once()
