from datetime import date

import pytest
from fastapi import HTTPException

from app.reports.period import resolve_period


def test_resolve_today():
    start, end = resolve_period("today")
    assert start == end


def test_resolve_week_is_seven_days():
    start, end = resolve_period("week")
    assert (end - start).days == 6


def test_resolve_month_starts_first_of_month():
    start, end = resolve_period("month")
    assert start.day == 1
    assert start.month == end.month


def test_resolve_previous_month():
    start, end = resolve_period("previous_month")
    assert start.day == 1
    assert end.month == start.month  # full month, same month as its own start
    # previous_month must be strictly before this month's start
    this_month_start, _ = resolve_period("month")
    assert end < this_month_start


def test_resolve_n_months_ago_ordering():
    _, end2 = resolve_period("2_months_ago")
    _, end3 = resolve_period("3_months_ago")
    assert end3 < end2  # further back is earlier


def test_resolve_custom_requires_both_dates():
    with pytest.raises(HTTPException) as exc_info:
        resolve_period("custom", custom_start=date(2026, 1, 1), custom_end=None)
    assert exc_info.value.detail["code"] == "CUSTOM_RANGE_REQUIRED"


def test_resolve_custom_rejects_inverted_range():
    with pytest.raises(HTTPException) as exc_info:
        resolve_period("custom", custom_start=date(2026, 2, 1), custom_end=date(2026, 1, 1))
    assert exc_info.value.detail["code"] == "INVALID_RANGE"


def test_resolve_custom_valid():
    start, end = resolve_period("custom", custom_start=date(2026, 1, 1), custom_end=date(2026, 1, 10))
    assert start == date(2026, 1, 1)
    assert end == date(2026, 1, 10)


def test_resolve_unknown_period_rejected():
    with pytest.raises(HTTPException) as exc_info:
        resolve_period("not_a_real_period")
    assert exc_info.value.detail["code"] == "INVALID_PERIOD"
