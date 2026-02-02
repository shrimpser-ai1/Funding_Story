"""Binance exchange client for funding rate collection."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import AsyncGenerator

from ..config.settings import API_ENDPOINTS, BATCH_LIMITS
from ..utils.helpers import ms_to_datetime, safe_decimal, validate_funding_rate, validate_funding_time
from .base import BaseExchange, FundingRecord


class BinanceExchange(BaseExchange):
    """Binance Futures API client."""

    name = "binance"

    async def fetch_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ) -> list[FundingRecord]:
        """Fetch single batch of funding rates from Binance."""
        url = API_ENDPOINTS["binance"]
        params = {
            "symbol": symbol_native,
            "startTime": start_time,
            "endTime": end_time,
            "limit": BATCH_LIMITS["binance"],
        }

        data = await self._request(url, params)
        records = []

        for item in data:
            try:
                funding_rate = safe_decimal(item.get("fundingRate"))
                if funding_rate is None:
                    continue

                funding_time = ms_to_datetime(int(item["fundingTime"]))
                mark_price = safe_decimal(item.get("markPrice"))

                # Validation
                if not validate_funding_rate(funding_rate):
                    self.logger.warning(
                        f"Skipping invalid funding rate: {funding_rate} for {symbol}"
                    )
                    continue

                if not validate_funding_time(funding_time):
                    self.logger.warning(
                        f"Skipping future funding time: {funding_time} for {symbol}"
                    )
                    continue

                records.append(
                    FundingRecord(
                        symbol=symbol,
                        symbol_native=symbol_native,
                        funding_rate=funding_rate,
                        funding_time=funding_time,
                        mark_price=mark_price,
                    )
                )
            except (KeyError, ValueError, TypeError) as e:
                self.logger.warning(f"Skipping invalid record: {e}")
                continue

        return records

    async def fetch_all_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ) -> AsyncGenerator[list[FundingRecord], None]:
        """
        Generator yielding batches of funding records.
        Binance uses time-based pagination (startTime sliding window).
        """
        current_start = start_time
        batch_limit = BATCH_LIMITS["binance"]

        while current_start < end_time:
            records = await self.fetch_funding_history(
                symbol, symbol_native, current_start, end_time
            )

            if not records:
                break

            yield records

            # Move start time past the last record
            last_time = max(r.funding_time for r in records)
            last_time_ms = int(last_time.timestamp() * 1000)

            # If we got fewer records than limit, we've reached the end
            if len(records) < batch_limit:
                break

            # Move to next batch (add 1ms to avoid duplicate)
            current_start = last_time_ms + 1

            self.logger.info(
                f"{symbol}: fetched {len(records)} records "
                f"(up to {last_time.strftime('%Y-%m-%d %H:%M')})"
            )
