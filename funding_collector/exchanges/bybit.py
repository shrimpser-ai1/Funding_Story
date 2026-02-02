"""Bybit exchange client for funding rate collection."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import AsyncGenerator

from ..config.settings import API_ENDPOINTS, BATCH_LIMITS
from ..utils.helpers import ms_to_datetime, safe_decimal, validate_funding_rate, validate_funding_time
from .base import BaseExchange, FundingRecord


class BybitExchange(BaseExchange):
    """Bybit V5 API client."""

    name = "bybit"

    async def fetch_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ) -> list[FundingRecord]:
        """Fetch single batch of funding rates from Bybit."""
        url = API_ENDPOINTS["bybit"]
        params = {
            "category": "linear",
            "symbol": symbol_native,
            "startTime": str(start_time),
            "endTime": str(end_time),
            "limit": str(BATCH_LIMITS["bybit"]),
        }

        data = await self._request(url, params)

        if data.get("retCode") != 0:
            error_msg = data.get("retMsg", "Unknown error")
            raise Exception(f"Bybit API error: {error_msg}")

        records = []
        result = data.get("result", {})
        items = result.get("list", [])

        for item in items:
            try:
                funding_rate = safe_decimal(item.get("fundingRate"))
                if funding_rate is None:
                    continue

                funding_time_ms = int(item["fundingRateTimestamp"])
                funding_time = ms_to_datetime(funding_time_ms)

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
                        mark_price=None,  # Bybit doesn't provide mark_price in this endpoint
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
        Bybit returns newest first, uses time-based pagination.
        """
        current_end = end_time
        batch_limit = BATCH_LIMITS["bybit"]

        while current_end > start_time:
            records = await self.fetch_funding_history(
                symbol, symbol_native, start_time, current_end
            )

            if not records:
                break

            yield records

            # Bybit returns data newest first, move end time backward
            oldest_time = min(r.funding_time for r in records)
            oldest_time_ms = int(oldest_time.timestamp() * 1000)

            self.logger.info(
                f"{symbol}: fetched {len(records)} records "
                f"(back to {oldest_time.strftime('%Y-%m-%d %H:%M')})"
            )

            # If we got fewer records than limit, we've reached the end
            if len(records) < batch_limit:
                break

            # Move to earlier time window (subtract 1ms to avoid duplicate)
            current_end = oldest_time_ms - 1

            if current_end <= start_time:
                break
