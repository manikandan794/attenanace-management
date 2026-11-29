from datetime import date, datetime, timedelta, timezone, time as dtime
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.attendance.window import get_now, is_time_in_range
from app.models import Admin, MessMeal, MessOverrideWindow, MessTransaction, Student

_WEEKDAY_CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def _today_code(now: datetime) -> str:
    return _WEEKDAY_CODES[now.weekday()]


def format_business_date(now: datetime) -> dict[str, str]:
    return {
        "business_date": now.date().isoformat(),
        "display_date": f"{now.day} {now.strftime('%B %Y')}",
        "weekday": now.strftime("%A"),
    }


def _utc_naive_to_local_date(dt_naive: Optional[datetime], tzinfo) -> Optional[date]:
    if dt_naive is None:
        return None
    if dt_naive.tzinfo is not None:
        return dt_naive.astimezone(tzinfo).date()
    return dt_naive.replace(tzinfo=timezone.utc).astimezone(tzinfo).date()


def is_override_configured_for_day(override: Optional[MessOverrideWindow], now: datetime) -> bool:
    """
    True while an enabled override still belongs to the current business day (or active
    overnight tail); False once the business day rolls over so stale overrides expire.
    """
    if not override or not override.enabled or not override.meal_id:
        return False
    enabled_date = _utc_naive_to_local_date(override.enabled_at, now.tzinfo)
    if enabled_date is None:
        return False

    today = now.date()
    if override.start_time is not None and override.end_time is not None and override.start_time > override.end_time:
        return today == enabled_date or (
            today == enabled_date + timedelta(days=1) and now.time() <= override.end_time
        )
    return today == enabled_date


def is_override_currently_valid(override: Optional[MessOverrideWindow], now: datetime) -> bool:
    """
    True only when an enabled override belongs to today AND current time falls inside
    any configured override start/end window.
    """
    if not is_override_configured_for_day(override, now):
        return False

    current_time = now.time()
    if override.start_time is not None and override.end_time is not None:
        return is_time_in_range(override.start_time, override.end_time, current_time)
    return True


def effective_meal_date_for(
    meal: MessMeal,
    now: Optional[datetime] = None,
    override_row: Optional[MessOverrideWindow] = None,
) -> date:
    """
    Compute the effective Mess transaction date in Asia/Kolkata:
    - Daytime / standard schedules use `now.date()`.
    - Overnight meals/overrides crossing midnight (`start_time > end_time` during
      the `00:00..end_time` tail) stay attached to the business date the meal opened.
    """
    now = now or get_now()
    if override_row and is_override_currently_valid(override_row, now) and override_row.meal_id == meal.id:
        if (
            override_row.start_time is not None
            and override_row.end_time is not None
            and override_row.start_time > override_row.end_time
            and now.time() <= override_row.end_time
        ):
            return (now - timedelta(days=1)).date()
        return now.date()

    if meal.start_time > meal.end_time and now.time() <= meal.end_time:
        return (now - timedelta(days=1)).date()
    return now.date()


def get_or_create_override(db: Session, hostel_id: int) -> MessOverrideWindow:
    row = db.query(MessOverrideWindow).filter(MessOverrideWindow.hostel_id == hostel_id).first()
    if not row:
        row = MessOverrideWindow(hostel_id=hostel_id, enabled=False)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def enable_mess_override(
    db: Session,
    hostel_id: int,
    admin: Admin,
    meal_id: int,
    reason: Optional[str] = None,
    start_time: Optional[dtime] = None,
    end_time: Optional[dtime] = None,
    now: Optional[datetime] = None,
) -> MessOverrideWindow:
    meal = db.query(MessMeal).filter(MessMeal.id == meal_id, MessMeal.hostel_id == hostel_id).first()
    if not meal:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mess meal not found")

    active_now = now or get_now()
    row = get_or_create_override(db, hostel_id)
    row.meal_id = meal.id
    row.enabled = True
    row.enabled_by = admin.id
    row.enabled_at = active_now.astimezone(timezone.utc).replace(tzinfo=None)
    row.disabled_at = None
    row.reason = reason
    row.start_time = start_time
    row.end_time = end_time
    db.commit()
    db.refresh(row)
    return row


def disable_mess_override(db: Session, hostel_id: int) -> MessOverrideWindow:
    row = get_or_create_override(db, hostel_id)
    row.enabled = False
    row.disabled_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


def get_active_meal_context(db: Session, hostel_id: int, now: Optional[datetime] = None) -> tuple[Optional[MessMeal], date, bool]:
    """
    Resolve active meal period together with its effective Asia/Kolkata business date
    and whether it is opened via Timing Override.
    """
    now = now or get_now()
    current_time = now.time()

    # 1. Check override window first (expires safely across date rollover)
    override = db.query(MessOverrideWindow).filter(
        MessOverrideWindow.hostel_id == hostel_id,
        MessOverrideWindow.enabled == True,  # noqa: E712
    ).first()

    if is_override_currently_valid(override, now):
        meal = db.query(MessMeal).filter(
            MessMeal.id == override.meal_id,
            MessMeal.hostel_id == hostel_id,
            MessMeal.active == True,  # noqa: E712
        ).first()
        if meal:
            eff_date = effective_meal_date_for(meal, now, override_row=override)
            return meal, eff_date, True

    # 2. Standard schedule
    meals = (
        db.query(MessMeal)
        .filter(MessMeal.hostel_id == hostel_id, MessMeal.active == True)  # noqa: E712
        .order_by(MessMeal.start_time)
        .all()
    )
    for meal in meals:
        if not is_time_in_range(meal.start_time, meal.end_time, current_time):
            continue
        if meal.applicable_days:
            days = [d.strip().upper() for d in meal.applicable_days.split(",") if d.strip()]
            schedule_dt = (now - timedelta(days=1)) if (meal.start_time > meal.end_time and current_time <= meal.end_time) else now
            if _today_code(schedule_dt) not in days:
                continue
        return meal, effective_meal_date_for(meal, now), False

    return None, now.date(), False


def get_active_meal(db: Session, hostel_id: int, now: Optional[datetime] = None) -> Optional[MessMeal]:
    """Which configured meal period, if any, is active right now."""
    meal, _eff_date, _via_override = get_active_meal_context(db, hostel_id, now=now)
    return meal


def get_override_status(db: Session, hostel_id: int, now: Optional[datetime] = None) -> dict:
    now = now or get_now()
    row = get_or_create_override(db, hostel_id)
    configured_today = is_override_configured_for_day(row, now)
    active_meal, effective_date, _via_override = get_active_meal_context(db, hostel_id, now)

    meal_info = None
    if row.meal_id:
        m = db.query(MessMeal).filter(MessMeal.id == row.meal_id).first()
        if m:
            meal_info = {"id": m.id, "name": m.name}

    date_meta = format_business_date(now)
    return {
        "enabled": configured_today,
        "expired": bool(row.enabled and not configured_today),
        "enabled_at": row.enabled_at.isoformat() if row.enabled_at else None,
        "reason": row.reason,
        "start_time": row.start_time.strftime("%H:%M") if row.start_time else None,
        "end_time": row.end_time.strftime("%H:%M") if row.end_time else None,
        "override_meal": meal_info,
        "active_meal": {"id": active_meal.id, "name": active_meal.name} if active_meal else None,
        "effective_meal_date": effective_date.isoformat(),
        "now": now.isoformat(),
        **date_meta,
    }


def list_meals_with_daily_counts(db: Session, hostel_id: int, now: Optional[datetime] = None) -> list[dict]:
    """
    Return all meal periods for a hostel alongside live unique daily collection
    counts computed via a single grouped SQL aggregation (zero N+1 queries).
    """
    now = now or get_now()
    date_meta = format_business_date(now)
    today = now.date()
    yesterday = today - timedelta(days=1)

    meals = db.query(MessMeal).filter(MessMeal.hostel_id == hostel_id).order_by(MessMeal.start_time).all()
    if not meals:
        return []

    eligible_students = (
        db.query(func.count(Student.id))
        .filter(Student.hostel_id == hostel_id, Student.active == True)  # noqa: E712
        .scalar()
        or 0
    )

    override = (
        db.query(MessOverrideWindow)
        .filter(MessOverrideWindow.hostel_id == hostel_id, MessOverrideWindow.enabled == True)  # noqa: E712
        .first()
    )

    counts_rows = (
        db.query(
            MessTransaction.meal_id,
            MessTransaction.transaction_date,
            func.count(func.distinct(MessTransaction.student_id)),
        )
        .join(Student, MessTransaction.student_id == Student.id)
        .filter(
            MessTransaction.hostel_id == hostel_id,
            Student.hostel_id == hostel_id,
            Student.active == True,  # noqa: E712
            MessTransaction.transaction_date.in_([today, yesterday]),
        )
        .group_by(MessTransaction.meal_id, MessTransaction.transaction_date)
        .all()
    )
    count_map = {(int(mid), d): int(cnt or 0) for mid, d, cnt in counts_rows}

    result = []
    for m in meals:
        meal_date = effective_meal_date_for(m, now, override_row=override)
        collected = count_map.get((m.id, meal_date), 0)
        not_collected = max(int(eligible_students) - collected, 0)
        result.append(
            {
                "id": m.id,
                "name": m.name,
                "start_time": m.start_time.isoformat(),
                "end_time": m.end_time.isoformat(),
                "applicable_days": m.applicable_days,
                "active": m.active,
                "meal_date": meal_date.isoformat(),
                "collected_today": collected,
                "not_collected_today": not_collected,
                "eligible_students": int(eligible_students),
                **date_meta,
            }
        )
    return result


def update_meal(db: Session, meal: MessMeal, **fields) -> MessMeal:
    if "name" in fields and fields["name"]:
        new_name = fields["name"].strip()
        if new_name != meal.name:
            existing = db.query(MessMeal).filter(
                MessMeal.hostel_id == meal.hostel_id, MessMeal.name == new_name, MessMeal.id != meal.id
            ).first()
            if existing:
                raise HTTPException(status.HTTP_409_CONFLICT, f"Meal '{new_name}' already exists.")
            meal.name = new_name

    for key in ("start_time", "end_time", "applicable_days", "active"):
        if key in fields and fields[key] is not None:
            setattr(meal, key, fields[key])

    db.commit()
    db.refresh(meal)
    return meal


def delete_meal(db: Session, meal: MessMeal) -> dict:
    has_transactions = db.query(MessTransaction).filter(MessTransaction.meal_id == meal.id).first() is not None
    if has_transactions:
        meal.active = False
        db.commit()
        return {
            "action": "deactivated",
            "message": f"Meal '{meal.name}' has recorded transactions and was deactivated instead of deleted.",
            "meal_id": meal.id,
        }
    else:
        db.query(MessOverrideWindow).filter(MessOverrideWindow.meal_id == meal.id).update({"enabled": False, "meal_id": None})
        db.delete(meal)
        db.commit()
        return {
            "action": "deleted",
            "message": f"Meal '{meal.name}' was permanently deleted.",
            "meal_id": meal.id,
        }


def record_meal_transaction(
    db: Session,
    student: Student,
    meal: MessMeal,
    confidence: Optional[float] = None,
    *,
    now: Optional[datetime] = None,
    transaction_date: Optional[date] = None,
) -> dict:
    active_now = now or get_now()
    eff_date = transaction_date or effective_meal_date_for(meal, active_now)
    txn = MessTransaction(
        hostel_id=student.hostel_id,
        student_id=student.id,
        meal_id=meal.id,
        transaction_date=eff_date,
        transaction_time=active_now.time(),
        confidence=confidence,
    )
    db.add(txn)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(MessTransaction)
            .filter(
                MessTransaction.hostel_id == student.hostel_id,
                MessTransaction.student_id == student.id,
                MessTransaction.meal_id == meal.id,
                MessTransaction.transaction_date == eff_date,
            )
            .first()
        )
        return {
            "success": False,
            "event": "MESS_ALREADY_USED",
            "message": f"{meal.name} already recorded for {eff_date.isoformat()}.",
            "transaction_time": existing.transaction_time.strftime("%H:%M:%S") if existing and existing.transaction_time else None,
            "transaction_date": existing.transaction_date.isoformat() if existing and existing.transaction_date else eff_date.isoformat(),
        }
    db.refresh(txn)
    return {
        "success": True,
        "event": "MESS_SUCCESS",
        "message": f"{meal.name} recorded.",
        "record_id": txn.id,
        "transaction_time": txn.transaction_time.strftime("%H:%M:%S") if txn.transaction_time else None,
        "transaction_date": txn.transaction_date.isoformat() if txn.transaction_date else eff_date.isoformat(),
    }


def list_mess_transactions(
    db: Session,
    hostel_id: int,
    *,
    student_id: Optional[int] = None,
    meal_id: Optional[int] = None,
    transaction_date: Optional[date] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """Paginated, hostel-scoped transaction history lookup backed by DB indexes."""
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))

    query = db.query(MessTransaction).filter(MessTransaction.hostel_id == hostel_id)
    if student_id is not None:
        query = query.filter(MessTransaction.student_id == student_id)
    if meal_id is not None:
        query = query.filter(MessTransaction.meal_id == meal_id)
    if transaction_date is not None:
        query = query.filter(MessTransaction.transaction_date == transaction_date)

    total = query.count()
    rows = (
        query.options(joinedload(MessTransaction.student), joinedload(MessTransaction.meal))
        .order_by(MessTransaction.transaction_date.desc(), MessTransaction.transaction_time.desc(), MessTransaction.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": r.id,
                "hostel_id": r.hostel_id,
                "student_id": r.student_id,
                "register_number": r.student.register_number if r.student else None,
                "student_name": r.student.name if r.student else None,
                "meal_id": r.meal_id,
                "meal_name": r.meal.name if r.meal else None,
                "transaction_date": r.transaction_date.isoformat() if r.transaction_date else None,
                "transaction_time": r.transaction_time.strftime("%H:%M:%S") if r.transaction_time else None,
                "confidence": r.confidence,
            }
            for r in rows
        ],
    }
