"""Base exchange class with rate limiting."""
import asyncio
import time
from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal
from typing import Optional

import aiohttp

from ..config.settings import MAX_RETRIES, RETRY_BASE_DELAY, RATE_LIMIT_RETRY_DELAY
from ..utils.logger import ExchangeLoggerAdapter


class FundingRecord:
    """Standardized funding rate record."""

    def __init__(
        self,
        symbol: str,
        symbol_native: str,
        funding_rate: Decimal,
        funding_time: datetime,
        mark_price: Optional[Decimal] = None,
    ):
        self.symbol = symbol
        self.symbol_native = symbol_native
        self.funding_rate = funding_rate
        self.funding_time = funding_time
        self.mark_price = mark_price

    def to_dict(self, exchange: str) -> dict:
        """Convert to dictionary for database insertion."""
        return {
            "exchange": exchange,
            "symbol": self.symbol,
            "symbol_native": self.symbol_native,
            "funding_rate": self.funding_rate,
            "funding_time": self.funding_time,
            "mark_price": self.mark_price,
        }


class BaseExchange(ABC):
    """Base class for exchange API clients."""

    name: str = "base"

    def __init__(self, rate_limit: float, logger: ExchangeLoggerAdapter):
        self.rate_limit = rate_limit
        self.min_interval = 1.0 / rate_limit
        self.last_request_time = 0.0
        self.logger = logger
        self._session: Optional[aiohttp.ClientSession] = None

    async def get_session(self) -> aiohttp.ClientSession:
        """Get or create aiohttp session."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=30)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        """Close aiohttp session."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def _respect_rate_limit(self) -> None:
        """Ensure minimum interval between requests."""
        now = time.monotonic()
        elapsed = now - self.last_request_time
        if elapsed < self.min_interval:
            await asyncio.sleep(self.min_interval - elapsed)
        self.last_request_time = time.monotonic()

    async def _request(
        self,
        url: str,
        params: dict,
        retry_count: int = 0,
        method: str = "GET",
        json_body: dict | None = None,
    ) -> dict:
        """Make HTTP request with retry logic."""
        await self._respect_rate_limit()

        session = await self.get_session()

        try:
            if method == "POST":
                req_ctx = session.post(url, json=json_body, params=params)
            else:
                req_ctx = session.get(url, params=params)
            async with req_ctx as response:
                if response.status == 429:
                    # Rate limit exceeded
                    if retry_count < MAX_RETRIES:
                        self.logger.warning(
                            f"Rate limit hit, waiting {RATE_LIMIT_RETRY_DELAY}s..."
                        )
                        await asyncio.sleep(RATE_LIMIT_RETRY_DELAY)
                        return await self._request(url, params, retry_count + 1, method, json_body)
                    raise Exception("Rate limit exceeded after retries")

                if response.status >= 500:
                    # Server error, retry with backoff
                    if retry_count < MAX_RETRIES:
                        delay = RETRY_BASE_DELAY * (2 ** retry_count)
                        self.logger.warning(
                            f"Server error {response.status}, retrying in {delay}s..."
                        )
                        await asyncio.sleep(delay)
                        return await self._request(url, params, retry_count + 1, method, json_body)
                    raise Exception(f"Server error {response.status} after retries")

                response.raise_for_status()
                return await response.json()

        except asyncio.TimeoutError:
            if retry_count < MAX_RETRIES:
                self.logger.warning("Request timeout, retrying in 5s...")
                await asyncio.sleep(5)
                return await self._request(url, params, retry_count + 1, method, json_body)
            raise Exception("Request timeout after retries")

        except aiohttp.ClientError as e:
            if retry_count < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** retry_count)
                self.logger.warning(f"Client error: {e}, retrying in {delay}s...")
                await asyncio.sleep(delay)
                return await self._request(url, params, retry_count + 1, method, json_body)
            raise

    @abstractmethod
    async def fetch_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ) -> list[FundingRecord]:
        """
        Fetch funding rate history for a symbol.

        Args:
            symbol: Unified symbol (BTC, ETH, etc.)
            symbol_native: Exchange-specific symbol
            start_time: Start timestamp in milliseconds
            end_time: End timestamp in milliseconds

        Returns:
            List of FundingRecord objects
        """
        pass

    @abstractmethod
    async def fetch_all_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ):
        """
        Generator that yields batches of funding records.
        Handles pagination internally.
        """
        pass
