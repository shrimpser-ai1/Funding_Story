"""Main funding rate collector logic."""
import asyncio
from datetime import datetime, timezone
from typing import Optional

from ..config.settings import (
    SYMBOLS,
    SYMBOL_MAPPING,
    RATE_LIMITS,
    START_TIMESTAMP,
    EXCHANGE_START_DATES,
    DB_BATCH_SIZE,
)
from ..db.models import FundingRateModel, SyncStatusModel
from ..exchanges import (
    BinanceExchange, BybitExchange, DeribitExchange,
    GateIOExchange, HyperliquidExchange,
    BaseExchange,
)
from ..utils.logger import get_exchange_logger
from ..utils.helpers import datetime_to_ms, format_progress


class FundingCollector:
    """Orchestrates funding rate collection from all exchanges."""

    EXCHANGE_CLASSES = {
        "binance": BinanceExchange,
        "bybit": BybitExchange,
        "deribit": DeribitExchange,
        "gateio": GateIOExchange,
        "hyperliquid": HyperliquidExchange,
    }

    def __init__(
        self,
        exchanges: Optional[list[str]] = None,
        symbols: Optional[list[str]] = None,
    ):
        """
        Initialize collector.

        Args:
            exchanges: List of exchanges to collect from (default: all)
            symbols: List of symbols to collect (default: all)
        """
        self.exchanges = exchanges or list(self.EXCHANGE_CLASSES.keys())
        self.symbols = symbols or SYMBOLS
        self._clients: dict[str, BaseExchange] = {}

    def _get_client(self, exchange: str) -> BaseExchange:
        """Get or create exchange client."""
        if exchange not in self._clients:
            logger = get_exchange_logger(exchange)
            client_class = self.EXCHANGE_CLASSES[exchange]
            self._clients[exchange] = client_class(
                rate_limit=RATE_LIMITS[exchange],
                logger=logger,
            )
        return self._clients[exchange]

    async def close_all(self) -> None:
        """Close all exchange clients."""
        for client in self._clients.values():
            await client.close()
        self._clients.clear()

    async def collect_symbol(
        self,
        exchange: str,
        symbol: str,
    ) -> int:
        """
        Collect funding rates for a single exchange/symbol pair.

        Returns total number of records collected.
        """
        client = self._get_client(exchange)
        logger = client.logger

        # Get native symbol
        symbol_mapping = SYMBOL_MAPPING.get(exchange, {})
        symbol_native = symbol_mapping.get(symbol)
        if not symbol_native:
            logger.error(f"No mapping for {symbol} on {exchange}")
            return 0

        # Determine start time (per-exchange or global fallback)
        last_time = await FundingRateModel.get_last_funding_time(exchange, symbol)
        if last_time:
            # Start from last record + 1 ms
            start_time = datetime_to_ms(last_time) + 1
            logger.info(
                f"Resuming {symbol} from {last_time.strftime('%Y-%m-%d %H:%M')}"
            )
        else:
            exchange_start = EXCHANGE_START_DATES.get(exchange)
            if exchange_start:
                start_time = int(datetime.strptime(exchange_start, "%Y-%m-%d").timestamp() * 1000)
            else:
                start_time = START_TIMESTAMP
            start_date = datetime.fromtimestamp(start_time / 1000, tz=timezone.utc)
            logger.info(f"Starting {symbol} from {start_date.strftime('%Y-%m-%d')}")

        # End time is now
        end_time = datetime_to_ms(datetime.now(timezone.utc))

        # Update sync status
        await SyncStatusModel.upsert_status(exchange, symbol, "in_progress")

        total_records = 0
        batch_buffer = []

        try:
            async for records in client.fetch_all_funding_history(
                symbol, symbol_native, start_time, end_time
            ):
                # Convert to dicts for DB
                record_dicts = [r.to_dict(exchange) for r in records]
                batch_buffer.extend(record_dicts)

                # Save when buffer is large enough
                while len(batch_buffer) >= DB_BATCH_SIZE:
                    batch_to_save = batch_buffer[:DB_BATCH_SIZE]
                    batch_buffer = batch_buffer[DB_BATCH_SIZE:]

                    saved = await FundingRateModel.upsert_batch(batch_to_save)
                    total_records += saved

                    # Update sync status with max funding time
                    max_time = max(r["funding_time"] for r in batch_to_save)
                    await SyncStatusModel.upsert_status(
                        exchange,
                        symbol,
                        "in_progress",
                        last_funding_time=max_time,
                        records_count=total_records,
                    )

                    logger.info(f"{symbol}: saved {saved} records (total: {total_records})")

            # Save remaining records
            if batch_buffer:
                saved = await FundingRateModel.upsert_batch(batch_buffer)
                total_records += saved

                # Update sync status with max funding time
                max_time = max(r["funding_time"] for r in batch_buffer)
                await SyncStatusModel.upsert_status(
                    exchange,
                    symbol,
                    "in_progress",
                    last_funding_time=max_time,
                    records_count=total_records,
                )

                logger.info(f"{symbol}: saved {saved} records (total: {total_records})")

            # Mark as completed
            await SyncStatusModel.upsert_status(
                exchange, symbol, "completed", records_count=total_records
            )
            logger.info(f"{symbol}: completed, total {total_records} records")

            return total_records

        except Exception as e:
            logger.error(f"{symbol}: error - {e}")
            await SyncStatusModel.upsert_status(
                exchange, symbol, "error", error_message=str(e)
            )
            raise

    async def collect_exchange(self, exchange: str) -> dict[str, int]:
        """
        Collect all symbols for an exchange.

        Returns dict of symbol -> record count.
        """
        logger = get_exchange_logger(exchange)
        logger.info(f"Starting collection for {len(self.symbols)} symbols")

        results = {}
        for symbol in self.symbols:
            try:
                count = await self.collect_symbol(exchange, symbol)
                results[symbol] = count
            except Exception as e:
                logger.error(f"Failed to collect {symbol}: {e}")
                results[symbol] = 0

        total = sum(results.values())
        logger.info(f"Exchange completed: {total} total records")
        return results

    async def collect_all(self) -> dict[str, dict[str, int]]:
        """
        Collect from all configured exchanges.

        Returns nested dict of exchange -> symbol -> record count.
        """
        results = {}

        for exchange in self.exchanges:
            try:
                results[exchange] = await self.collect_exchange(exchange)
            except Exception as e:
                logger = get_exchange_logger(exchange)
                logger.error(f"Exchange collection failed: {e}")
                results[exchange] = {}

        await self.close_all()
        return results

    @staticmethod
    async def get_status() -> None:
        """Print collection status."""
        print("\n=== Funding Rate Collection Status ===\n")

        # Get sync statuses
        statuses = await SyncStatusModel.get_all_statuses()

        if not statuses:
            print("No collection history found.")
            print("Run with --collect to start collecting data.\n")
            return

        # Group by exchange
        by_exchange: dict[str, list] = {}
        for status in statuses:
            exchange = status["exchange"]
            if exchange not in by_exchange:
                by_exchange[exchange] = []
            by_exchange[exchange].append(status)

        for exchange, items in sorted(by_exchange.items()):
            print(f"\n{exchange.upper()}:")
            print("-" * 50)

            for item in sorted(items, key=lambda x: x["symbol"]):
                symbol = item["symbol"]
                status = item["status"]
                count = item["records_count"] or 0
                last_time = item["last_funding_time"]

                status_icon = {
                    "pending": "[.]",
                    "in_progress": "[~]",
                    "completed": "[+]",
                    "error": "[!]",
                }.get(status, "[?]")

                if last_time:
                    if isinstance(last_time, str):
                        last_str = last_time[:16].replace("T", " ")
                    else:
                        last_str = last_time.strftime("%Y-%m-%d %H:%M")
                else:
                    last_str = "N/A"
                print(f"  {status_icon} {symbol}: {count:>6} records | Last: {last_str} | {status}")

                if status == "error" and item.get("error_message"):
                    print(f"      Error: {item['error_message'][:60]}...")

        # Total stats
        total = await FundingRateModel.get_total_count()
        print(f"\n{'=' * 50}")
        print(f"Total records in database: {total:,}")
        print()
