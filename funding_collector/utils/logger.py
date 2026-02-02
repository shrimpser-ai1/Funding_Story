"""Logging configuration for funding rate collector."""
import logging
import sys
from datetime import datetime
from pathlib import Path


def setup_logger(name: str = "funding_collector") -> logging.Logger:
    """Setup and return configured logger."""
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)

    # Format
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)-5s [%(exchange)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"funding_collector_{datetime.now().strftime('%Y%m%d')}.log"

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


class ExchangeLoggerAdapter(logging.LoggerAdapter):
    """Logger adapter that adds exchange context."""

    def __init__(self, logger: logging.Logger, exchange: str):
        super().__init__(logger, {"exchange": exchange})

    def process(self, msg, kwargs):
        kwargs.setdefault("extra", {})
        kwargs["extra"]["exchange"] = self.extra["exchange"]
        return msg, kwargs


def get_exchange_logger(exchange: str) -> ExchangeLoggerAdapter:
    """Get logger with exchange context."""
    logger = setup_logger()
    return ExchangeLoggerAdapter(logger, exchange)
