"""
Funding rate data updater - runs periodically to fetch new data.

Usage:
    python update_funding.py           # Run once
    python update_funding.py --daemon  # Run continuously every hour

For Windows Task Scheduler or Linux cron, run without --daemon.
"""
import asyncio
import argparse
import sys
import logging
from datetime import datetime
from pathlib import Path

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from funding_collector import FundingCollector, Database, run_migrations


def setup_logging():
    """Setup logging for the updater."""
    log_dir = Path(__file__).parent / "logs"
    log_dir.mkdir(exist_ok=True)

    log_file = log_dir / f"update_{datetime.now().strftime('%Y%m%d')}.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger(__name__)


async def update_funding_data(logger):
    """Fetch and store new funding rate data."""
    logger.info("=" * 50)
    logger.info("Starting funding rate update")
    logger.info("=" * 50)

    try:
        # Ensure tables exist
        await run_migrations()

        # Create collector for all exchanges
        collector = FundingCollector()

        # Collect new data (resumes from last checkpoint)
        results = await collector.collect_all()

        # Log results
        total = 0
        for exchange, symbols_data in results.items():
            exchange_total = sum(symbols_data.values())
            total += exchange_total
            if exchange_total > 0:
                logger.info(f"{exchange}: +{exchange_total:,} new records")
                for symbol, count in symbols_data.items():
                    if count > 0:
                        logger.info(f"  {symbol}: +{count:,}")

        logger.info(f"Total new records: {total:,}")
        logger.info("Update completed successfully")

        return total

    except Exception as e:
        logger.error(f"Update failed: {e}", exc_info=True)
        raise
    finally:
        await Database.close()


async def run_daemon(logger, interval_seconds=3600):
    """Run updater continuously at specified interval."""
    logger.info(f"Starting daemon mode (interval: {interval_seconds}s)")

    while True:
        try:
            await update_funding_data(logger)
        except Exception as e:
            logger.error(f"Update cycle failed: {e}")

        next_run = datetime.now().strftime("%H:%M:%S")
        logger.info(f"Next update in {interval_seconds}s (at ~{next_run})")
        await asyncio.sleep(interval_seconds)


def main():
    parser = argparse.ArgumentParser(
        description="Funding rate data updater",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python update_funding.py              # Run once
  python update_funding.py --daemon     # Run every hour
  python update_funding.py --interval 1800  # Run every 30 min (daemon)

For scheduled execution:
  Windows: Use Task Scheduler
  Linux: Add to crontab: 0 * * * * cd /path/to/project && python update_funding.py
        """
    )

    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Run continuously instead of once"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=3600,
        help="Update interval in seconds (default: 3600 = 1 hour)"
    )

    args = parser.parse_args()
    logger = setup_logging()

    try:
        if args.daemon:
            asyncio.run(run_daemon(logger, args.interval))
        else:
            asyncio.run(update_funding_data(logger))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
