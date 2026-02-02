"""Deribit exchange client for funding rate collection."""
from datetime import datetime
from typing import AsyncGenerator

from ..config.settings import API_ENDPOINTS, BATCH_TIME_WINDOW
from ..utils.helpers import ms_to_datetime, safe_decimal, validate_funding_rate, validate_funding_time
from .base import BaseExchange, FundingRecord


class DeribitExchange(BaseExchange):
    """Deribit API client."""

    name = "deribit"

    async def fetch_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ) -> list[FundingRecord]:
        """
        Fetch funding rates from Deribit for a time window.

        Deribit returns hourly data points with interest_8h (8-hour funding rate).
        We'll sample every 8 hours to match other exchanges.
        """
        url = API_ENDPOINTS["deribit"]
        params = {
            "instrument_name": symbol_native,
            "start_timestamp": start_time,
            "end_timestamp": end_time,
        }

        data = await self._request(url, params)

        # Deribit uses jsonrpc format
        result = data.get("result", [])
        if not result:
            return []

        records = []
        seen_times = set()

        for item in result:
            try:
                # Deribit provides hourly data, we take every 8th hour (8h funding)
                timestamp = item["timestamp"]

                # Round to 8-hour intervals (0:00, 8:00, 16:00 UTC)
                dt = ms_to_datetime(timestamp)
                if dt.hour % 8 != 0:
                    continue

                # Avoid duplicates
                time_key = (dt.year, dt.month, dt.day, dt.hour)
                if time_key in seen_times:
                    continue
                seen_times.add(time_key)

                # interest_8h is the 8-hour funding rate
                funding_rate = safe_decimal(item.get("interest_8h"))
                if funding_rate is None:
                    continue

                index_price = safe_decimal(item.get("index_price"))

                # Validation
                if not validate_funding_rate(funding_rate):
                    self.logger.warning(
                        f"Skipping invalid funding rate: {funding_rate} for {symbol}"
                    )
                    continue

                if not validate_funding_time(dt):
                    continue

                records.append(
                    FundingRecord(
                        symbol=symbol,
                        symbol_native=symbol_native,
                        funding_rate=funding_rate,
                        funding_time=dt,
                        mark_price=index_price,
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
        Deribit uses time-window based pagination.
        """
        time_window = BATCH_TIME_WINDOW.get("deribit", 31 * 24 * 60 * 60 * 1000)
        current_start = start_time

        while current_start < end_time:
            current_end = min(current_start + time_window, end_time)

            records = await self.fetch_funding_history(
                symbol, symbol_native, current_start, current_end
            )

            if records:
                yield records

                oldest = min(r.funding_time for r in records)
                newest = max(r.funding_time for r in records)

                self.logger.info(
                    f"{symbol}: fetched {len(records)} records "
                    f"({oldest.strftime('%Y-%m-%d')} to {newest.strftime('%Y-%m-%d')})"
                )

            # Move to next window
            current_start = current_end

            # Small delay to avoid rate limits
            if current_start < end_time:
                import asyncio
                await asyncio.sleep(0.1)
