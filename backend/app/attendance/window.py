"""
Server-side attendance window enforcement (section 25). The backend is
always the source of truth for whether attendance is currently allowed -
never the frontend clock.
"""
from datetime import datetime, timedelta, timezone, time as dtime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import get_settings

settings = get_settings()

# Fallback fixed UTC+5:30 offset if the IANA tz database isn't installed on
# this machine - keeps the window working instead of a 500 error.
_IST_FALLBACK = timezone(timedelta(hours=5, minutes=30), name="IST")


def get_now() -> datetime:
    try:
        tz = ZoneInfo(settings.TIMEZONE)
    except ZoneInfoNotFoundError:
        tz = _IST_FALLBACK
    return datetime.now(tz)


def _parse_hhmm(value: str) -> dtime:
    hour, minute = value.split(":")
    return dtime(hour=int(hour), minute=int(minute))


def is_time_in_range(start: dtime, end: dtime, current: dtime) -> bool:
    """Checks if current time falls within [start, end], handling midnight-crossing ranges."""
    if start <= end:
        return start <= current <= end
    return current >= start or current <= end


def evaluate_window(
    normal_start: dtime,
    normal_end: dtime,
    override_enabled: bool,
    override_start: dtime | None,
    override_end: dtime | None,
    current_time: dtime,
) -> dict:
    """
    Reusable evaluation logic for both Hostel Attendance and Mess Meals.
    Returns:
      {
        "is_open": bool,
        "mode": "NORMAL" | "OVERRIDE" | "CLOSED",
        "active_start": str | None,
        "active_end": str | None,
      }
    """
    if override_enabled:
        if override_start is not None and override_end is not None:
            in_override = is_time_in_range(override_start, override_end, current_time)
            return {
                "is_open": in_override,
                "mode": "OVERRIDE" if in_override else "CLOSED",
                "active_start": override_start.strftime("%H:%M"),
                "active_end": override_end.strftime("%H:%M"),
            }
        else:
            # Unrestricted override until explicitly disabled
            return {
                "is_open": True,
                "mode": "OVERRIDE",
                "active_start": None,
                "active_end": None,
            }
    else:
        in_normal = is_time_in_range(normal_start, normal_end, current_time)
        return {
            "is_open": in_normal,
            "mode": "NORMAL" if in_normal else "CLOSED",
            "active_start": normal_start.strftime("%H:%M"),
            "active_end": normal_end.strftime("%H:%M"),
        }


def window_status(now: datetime | None = None) -> dict:
    now = now or get_now()
    start = _parse_hhmm(settings.ATTENDANCE_WINDOW_START)
    end = _parse_hhmm(settings.ATTENDANCE_WINDOW_END)
    current_time = now.time()
    is_open = is_time_in_range(start, end, current_time)
    return {"is_open": is_open, "now": now, "start": start, "end": end}

