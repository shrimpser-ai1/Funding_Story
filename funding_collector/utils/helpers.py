"""Helper utilities for funding rate collector."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from ..config.settings import MAX_FUNDING_RATE, MIN_FUNDING_RATE


def ms_to_datetime(timestamp_ms: int) -> datetime:
    """Convert millisecond timestamp to UTC datetime."""
    return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)


def datetime_to_ms(dt: datetime) -> int:
    """Convert datetime to millisecond timestamp."""
    return int(dt.timestamp() * 1000)


def safe_decimal(value: Any, default: Decimal | None = None) -> Decimal | None:
    """Safely convert value to Decimal."""
    if value is None:
        return default
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


def validate_funding_rate(rate: Decimal) -> bool:
    """Check if funding rate is within reasonable bounds."""
    return MIN_FUNDING_RATE <= float(rate) <= MAX_FUNDING_RATE


def validate_funding_time(funding_time: datetime) -> bool:
    """Check if funding time is not in the future."""
    return funding_time <= datetime.now(timezone.utc)


def format_progress(current: int, total: int, symbol: str) -> str:
    """Format progress message with percentage."""
    if total == 0:
        return f"{symbol}: {current} records"
    percentage = (current / total) * 100
    return f"{symbol}: {current}/{total} ({percentage:.1f}%)"


def calculate_eta(start_time: datetime, current: int, total: int) -> str:
    """Calculate estimated time of arrival."""
    if current == 0 or total == 0:
        return "calculating..."

    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
    rate = current / elapsed
    remaining = total - current
    eta_seconds = remaining / rate if rate > 0 else 0

    if eta_seconds < 60:
        return f"{int(eta_seconds)}s"
    elif eta_seconds < 3600:
        return f"{int(eta_seconds / 60)}m"
    else:
        hours = int(eta_seconds / 3600)
        minutes = int((eta_seconds % 3600) / 60)
        return f"{hours}h {minutes}m"
