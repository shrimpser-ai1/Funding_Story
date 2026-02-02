"""Funding rate collector package."""
from .collectors import FundingCollector
from .db import Database, run_migrations

__all__ = ["FundingCollector", "Database", "run_migrations"]
