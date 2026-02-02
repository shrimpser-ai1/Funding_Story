"""Gate.io exchange client for funding rate collection."""
from typing import AsyncGenerator

from ..config.settings import API_ENDPOINTS, BATCH_LIMITS
from ..utils.helpers import ms_to_datetime, safe_decimal, validate_funding_rate, validate_funding_time
from .base import BaseExchange, FundingRecord


class GateIOExchange(BaseExchange):
    """Gate.io Futures API client.

    Gate.io returns data newest-first.
    Timestamps are in seconds (not milliseconds).
    Pagination: backward using 'to' = min(t) from current batch.
    """

    name = "gateio"

    async def fetch_funding_history(
        self,
        symbol: str,
        symbol_native: str,
        start_time: int,
        end_time: int,
    ) -> list[FundingRecord]:
        """Fetch single batch of funding rates from Gate.io."""
        url = API_ENDPOINTS["gateio"]
        params = {
            "contract": symbol_native,
            "from": start_time // 1000,
            "to": end_time // 1000,
            "limit": BATCH_LIMITS["gateio"],
        }

        data = await self._request(url, params)

        records = []
        for item in data:
            try:
                funding_rate = safe_decimal(item.get("r"))
                if funding_rate is None:
                    continue

                funding_time_sec = int(item["t"])
                funding_time = ms_to_datetime(funding_time_sec * 1000)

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
        Gate.io returns newest-first. Paginate backward:
        to = min(t) from current batch to get older records.
        Stop when min(t) <= start_time_sec or empty response.
        """
        start_sec = start_time // 1000
        current_to_sec = end_time // 1000
        batch_limit = BATCH_LIMITS["gateio"]

        while current_to_sec > start_sec:
            url = API_ENDPOINTS["gateio"]
            params = {
                "contract": symbol_native,
                "from": start_sec,
                "to": current_to_sec,
                "limit": batch_limit,
            }

            data = await self._request(url, params)

            if not data:
                break

            records = []
            min_time_sec = None
            for item in data:
                try:
                    funding_rate = safe_decimal(item.get("r"))
                    if funding_rate is None:
                        continue

                    funding_time_sec = int(item["t"])

                    # Track min for pagination
                    if min_time_sec is None or funding_time_sec < min_time_sec:
                        min_time_sec = funding_time_sec

                    # Skip records before our start_time
                    if funding_time_sec < start_sec:
                        continue

                    funding_time = ms_to_datetime(funding_time_sec * 1000)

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
                    f"(back to {ms_to_datetime(min_time_sec * 1000).strftime('%Y-%m-%d %H:%M')})"
                )

            # Stop conditions
            if len(data) < batch_limit:
                break
            if min_time_sec is not None and min_time_sec <= start_sec:
                break

            # Move backward
            current_to_sec = min_time_sec
