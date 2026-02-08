"""Tests for helper utilities."""
import pytest
from datetime import datetime, timezone
from decimal import Decimal

from funding_collector.utils.helpers import (
    ms_to_datetime,
    datetime_to_ms,
    safe_decimal,
    validate_funding_rate,
    validate_funding_time,
)


class TestMsToDatetime:
    def test_basic_conversion(self):
        # 2020-01-01 00:00:00 UTC
        result = ms_to_datetime(1577836800000)
        assert result.year == 2020
        assert result.month == 1
        assert result.day == 1

    def test_zero(self):
        result = ms_to_datetime(0)
        assert result == datetime(1970, 1, 1, tzinfo=timezone.utc)

    def test_precision(self):
        # Should handle milliseconds correctly
        result = ms_to_datetime(1577836800500)
        assert result.microsecond == 500000


class TestDatetimeToMs:
    def test_returns_int(self):
        dt = datetime(2020, 1, 1, 0, 0, 0)
        result = datetime_to_ms(dt)
        assert isinstance(result, int)

    def test_monotonic(self):
        """Later datetimes produce larger ms values."""
        dt1 = datetime(2020, 1, 1)
        dt2 = datetime(2021, 1, 1)
        assert datetime_to_ms(dt2) > datetime_to_ms(dt1)

    def test_millisecond_precision(self):
        dt = datetime(2020, 1, 1, 0, 0, 0, 500000)  # 500ms
        result = datetime_to_ms(dt)
        # Should end in 500 (ms portion)
        assert result % 1000 == 500


class TestSafeDecimal:
    def test_string_input(self):
        result = safe_decimal("0.0001")
        assert result == Decimal("0.0001")

    def test_float_input(self):
        result = safe_decimal(0.0001)
        assert isinstance(result, Decimal)

    def test_int_input(self):
        result = safe_decimal(1)
        assert result == Decimal("1")

    def test_none_returns_default(self):
        assert safe_decimal(None) is None
        assert safe_decimal(None, Decimal("0")) == Decimal("0")

    def test_invalid_returns_default(self):
        assert safe_decimal("invalid") is None
        assert safe_decimal("abc", Decimal("0")) == Decimal("0")

    def test_empty_string(self):
        assert safe_decimal("") is None


class TestValidateFundingRate:
    def test_valid_positive(self):
        assert validate_funding_rate(Decimal("0.0001")) is True

    def test_valid_negative(self):
        assert validate_funding_rate(Decimal("-0.0001")) is True

    def test_valid_zero(self):
        assert validate_funding_rate(Decimal("0")) is True

    def test_too_high(self):
        assert validate_funding_rate(Decimal("0.2")) is False

    def test_too_low(self):
        assert validate_funding_rate(Decimal("-0.2")) is False

    def test_boundary_valid(self):
        assert validate_funding_rate(Decimal("0.1")) is True
        assert validate_funding_rate(Decimal("-0.1")) is True


class TestValidateFundingTime:
    def test_past_time_valid(self):
        dt = datetime(2020, 1, 1, tzinfo=timezone.utc)
        assert validate_funding_time(dt) is True

    def test_future_time_invalid(self):
        dt = datetime(2099, 1, 1, tzinfo=timezone.utc)
        assert validate_funding_time(dt) is False
