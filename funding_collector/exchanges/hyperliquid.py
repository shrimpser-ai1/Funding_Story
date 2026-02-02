"""Hyperliquid exchange client for funding rate collection."""
from typing import AsyncGenerator

from ..config.settings import API_ENDPOINTS, BATCH_LIMITS
from ..utils.helpers import ms_to_datetime, safe_decimal, validate_funding_rate, validate_funding_time
from .base import BaseExchange, FundingRecord


class HyperliquidExchange(BaseExchange):
    """Hyperliquid API client (POST-based)."""

    name = "hyperliquid"

    async def fetch_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ) -> list[FundingRecord]:
        """Fetch single batch of funding rates from Hyperliquid."""
        url = API_ENDPOINTS["hyperliquid"]
        json_body = {
            "type": "fundingHistory",
            "coin": symbol_native,
            "startTime": start_time,
        }

        data = await self._request(url, params={}, method="POST", json_body=json_body)

        # Hyperliquid returns a flat array
        records = []
        for item in data:
            try:
                funding_rate = safe_decimal(item.get("fundingRate"))
                if funding_rate is None:
                    continue

                funding_time_ms = int(item["time"])
                funding_time = ms_to_datetime(funding_time_ms)

                # Filter by end_time
                if funding_time_ms > end_time:
                    continue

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
                        mark_price=None,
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
        Hyperliquid uses forward pagination via startTime.
        Batch size is 500 (API hardcoded). <500 records = end.
        """
        current_start = start_time
        batch_limit = BATCH_LIMITS["hyperliquid"]

        while current_start < end_time:
            url = API_ENDPOINTS["hyperliquid"]
            json_body = {
                "type": "fundingHistory",
                "coin": symbol_native,
                "startTime": current_start,
            }

            data = await self._request(url, params={}, method="POST", json_body=json_body)

            if not data:
                break

            records = []
            max_time_ms = 0
            for item in data:
                try:
                    funding_rate = safe_decimal(item.get("fundingRate"))
                    if funding_rate is None:
                        continue

                    funding_time_ms = int(item["time"])

                    if funding_time_ms > end_time:
                        continue

                    funding_time = ms_to_datetime(funding_time_ms)

                    if funding_time_ms > max_time_ms:
                        max_time_ms = funding_time_ms

                    if not validate_funding_rate(funding_rate):
                        self.logger.warning(
                            f"Skipping invalid funding rate: {funding_rate} for {symbol}"
                        )
                        continue

                    if not validate_funding_time(funding_time):
                        continue

                    records.append(
                        FundingRecord(
                            symbol=symbol,
                            symbol_native=symbol_native,
                            funding_rate=funding_rate,
                            funding_time=funding_time,
                            mark_price=None,
                        )
                    )
                except (KeyError, ValueError, TypeError) as e:
                    self.logger.warning(f"Skipping invalid record: {e}")
                    continue

            if records:
                yield records

                self.logger.info(
                    f"{symbol}: fetched {len(records)} records "
                    f"(up to {ms_to_datetime(max_time_ms).strftime('%Y-%m-%d %H:%M')})"
                )

            if len(data) < batch_limit:
                break

            # Forward pagination: start after the latest record
            current_start = max_time_ms + 1
