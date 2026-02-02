"""Main entry point for funding rate collector."""
import argparse
import asyncio
import sys

from funding_collector import FundingCollector, Database, run_migrations
from funding_collector.db.models import SyncStatusModel


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Historical Funding Rate Collector",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --migrate          Create database tables
  python main.py --collect          Collect all data
  python main.py --collect --exchange binance
  python main.py --collect --symbol BTC
  python main.py --status           Show collection status
        """,
    )

    parser.add_argument(
        "--migrate",
        action="store_true",
        help="Run database migrations (create tables)",
    )
    parser.add_argument(
        "--collect",
        action="store_true",
        help="Start data collection",
    )
    parser.add_argument(
        "--exchange",
        type=str,
        choices=["binance", "bybit", "deribit", "gateio", "hyperliquid"],
        help="Collect only from specific exchange",
    )
    parser.add_argument(
        "--symbol",
        type=str,
        choices=["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "AVAX", "LINK", "DOT", "MATIC", "ADA", "ATOM"],
        help="Collect only specific symbol",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show collection status",
    )
    parser.add_argument(
        "--reset-errors",
        action="store_true",
        help="Reset error/in_progress statuses to pending",
    )

    args = parser.parse_args()

    if not any([args.migrate, args.collect, args.status, args.reset_errors]):
        parser.print_help()
        return

    try:
        if args.migrate:
            await run_migrations()

        if args.reset_errors:
            await SyncStatusModel.reset_in_progress()
            print("Reset in_progress statuses to pending.")

        if args.status:
            await FundingCollector.get_status()

        if args.collect:
            exchanges = [args.exchange] if args.exchange else None
            symbols = [args.symbol] if args.symbol else None

            collector = FundingCollector(
                exchanges=exchanges,
                symbols=symbols,
            )

            print("\n=== Starting Funding Rate Collection ===\n")

            results = await collector.collect_all()

            print("\n=== Collection Summary ===\n")
            total = 0
            for exchange, symbols_data in results.items():
                exchange_total = sum(symbols_data.values())
                total += exchange_total
                print(f"{exchange}: {exchange_total:,} records")
                for symbol, count in symbols_data.items():
                    print(f"  - {symbol}: {count:,}")

            print(f"\nTotal collected: {total:,} records")

    except KeyboardInterrupt:
        print("\n\nCollection interrupted by user.")
        print("Progress has been saved. Run again to continue.")
        sys.exit(1)

    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)

    finally:
        await Database.close()


if __name__ == "__main__":
    asyncio.run(main())
