"""
Resolves a named report period into a concrete (start_date, end_date)
inclusive range (master prompt section 39). All Asia/Kolkata calendar
dates - never UTC dates, which could shift by a day around midnight IST.
"""
from datetime import date, timedelta
from typing import Optional

from fastapi import HTTPException, status

from app.attendance.window import get_now

VALID_PERIODS = {
    "today", "week", "month", "previous_month", "2_months_ago",
    "3_months_ago", "4_months_ago", "custom",
}


def _first_of_month(d: date) -> date:
    return d.replace(day=1)


def _last_of_month(d: date) -> date:
    next_month = (_first_of_month(d).replace(day=28) + timedelta(days=4))
    return _first_of_month(next_month) - timedelta(days=1)


def _months_back(d: date, n: int) -> date:
    month_index = d.month - 1 - n
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)


def resolve_period(period: str, custom_start: Optional[date] = None,
                    custom_end: Optional[date] = None) -> tuple:
    if period not in VALID_PERIODS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "INVALID_PERIOD", "message": f"Unknown report period '{period}'."})

    today = get_now().date()

    if period == "today":
        return today, today
    if period == "week":
        return today - timedelta(days=6), today
    if period == "month":
        return _first_of_month(today), today
    if period == "previous_month":
        first = _months_back(today, 1)
        return first, _last_of_month(first)
    if period in ("2_months_ago", "3_months_ago", "4_months_ago"):
        n = int(period.split("_")[0])
        first = _months_back(today, n)
        return first, _last_of_month(first)
    if period == "custom":
        if not custom_start or not custom_end:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                 {"code": "CUSTOM_RANGE_REQUIRED",
                                  "message": "custom_start and custom_end are required for a custom period."})
        if custom_start > custom_end:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                 {"code": "INVALID_RANGE", "message": "custom_start must not be after custom_end."})
        if custom_start > today:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                 {"code": "FUTURE_DATE_NOT_ALLOWED",
                                  "message": "Report start date cannot be in the future."})
        # Never evaluate future dates beyond today (IST) so upcoming days are not counted as absent.
        return custom_start, min(custom_end, today)

    raise AssertionError("unreachable")  # VALID_PERIODS guard above covers every case
