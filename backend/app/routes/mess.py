from datetime import date
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.face_recognition import engine
from app.models import Admin, MessMeal, Student
from app.schemas.hostel_ops import (
    MessMarkRequest, MessMealCreateRequest, MessMealUpdateRequest, MessOverrideToggleRequest,
)
from app.schemas.mess import MessKioskFrameRequest, MessKioskFrameResponse, MessKioskResetRequest
from app.security.deps import get_current_admin
from app.services import face_service, mess_face_pipeline, mess_service
from app.services.audit_service import log_action

router = APIRouter(prefix="/api/v1/mess", tags=["mess"])


@router.get("/meals")
def list_meals(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    return mess_service.list_meals_with_daily_counts(db, admin.hostel_id)


@router.get("/transactions")
def list_transactions(
    student_id: Optional[int] = None,
    meal_id: Optional[int] = None,
    transaction_date: Optional[date] = None,
    limit: int = 50,
    offset: int = 0,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return mess_service.list_mess_transactions(
        db,
        admin.hostel_id,
        student_id=student_id,
        meal_id=meal_id,
        transaction_date=transaction_date,
        limit=limit,
        offset=offset,
    )


@router.post("/meals")
def create_meal(payload: MessMealCreateRequest, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    meal = MessMeal(hostel_id=admin.hostel_id, **payload.model_dump(), active=True)
    db.add(meal)
    db.commit()
    db.refresh(meal)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="MESS_CONFIG_UPDATED", module="mess", summary=meal.name)
    return {"id": meal.id, "name": meal.name}


@router.patch("/meals/{meal_id}")

def update_meal(
    meal_id: int,
    payload: MessMealUpdateRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    meal = db.query(MessMeal).filter(MessMeal.id == meal_id, MessMeal.hostel_id == admin.hostel_id).first()
    if not meal:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mess meal not found")
    updated = mess_service.update_meal(db, meal, **payload.model_dump(exclude_unset=True))
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="MESS_CONFIG_UPDATED", module="mess",
               target_type="meal", target_id=updated.id, summary=updated.name)
    return {"id": updated.id, "name": updated.name, "start_time": updated.start_time.isoformat(),
            "end_time": updated.end_time.isoformat(), "applicable_days": updated.applicable_days, "active": updated.active}


@router.delete("/meals/{meal_id}")
def delete_meal(meal_id: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    meal = db.query(MessMeal).filter(MessMeal.id == meal_id, MessMeal.hostel_id == admin.hostel_id).first()
    if not meal:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Mess meal not found")
    result = mess_service.delete_meal(db, meal)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="MESS_CONFIG_DELETED", module="mess",
               target_type="meal", target_id=meal_id, summary=result["message"])
    return result


@router.get("/override/status")
def mess_override_status(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    return mess_service.get_override_status(db, admin.hostel_id)


@router.post("/override/enable")
def mess_override_enable(
    payload: MessOverrideToggleRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    row = mess_service.enable_mess_override(
        db, admin.hostel_id, admin, payload.meal_id, payload.reason, payload.start_time, payload.end_time
    )
    summary_text = payload.reason or "No reason provided"
    if payload.start_time and payload.end_time:
        summary_text += f" ({payload.start_time.strftime('%H:%M')}-{payload.end_time.strftime('%H:%M')})"
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="MESS_OVERRIDE_ENABLED", module="mess",
        summary=summary_text,
    )
    return {
        "enabled": row.enabled,
        "meal_id": row.meal_id,
        "enabled_at": row.enabled_at.isoformat() if row.enabled_at else None,
        "start_time": row.start_time.strftime("%H:%M") if row.start_time else None,
        "end_time": row.end_time.strftime("%H:%M") if row.end_time else None,
        "reason": row.reason,
    }


@router.post("/override/disable")
def mess_override_disable(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    row = mess_service.disable_mess_override(db, admin.hostel_id)
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="MESS_OVERRIDE_DISABLED", module="mess",
    )
    return {
        "enabled": row.enabled,
        "disabled_at": row.disabled_at.isoformat() if row.disabled_at else None,
    }



@router.post("/mark")
def mark_mess(payload: MessMarkRequest, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Fixed-camera mess kiosk (same pattern as /attendance/mark)."""
    active_meal = mess_service.get_active_meal(db, admin.hostel_id)
    if not active_meal:
        return {"matched": False, "event": "NO_ACTIVE_MEAL", "message": "No meal period is currently active."}

    try:
        identity = face_service.identify(
            db, admin.hostel.hostel_code, payload.image_data_url,
            camera_key=f"mess:{admin.hostel_id}",
        )
    except engine.FaceEngineSetupError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ENGINE_UNAVAILABLE", "message": str(e)},
        )

    if not identity["matched"]:
        return {"matched": False, "event": identity["event"], "register_number": None}

    if identity.get("event") == "ALREADY_PROCESSED_RECENTLY":
        return {
            "matched": True,
            "register_number": identity["register_number"],
            "name": identity["name"],
            "meal": active_meal.name,
            "event": "ALREADY_PROCESSED_RECENTLY",
            "message": "Already processed recently — please step aside.",
        }

    student_pk = identity.get("_student_pk")
    student = db.query(Student).filter(
        Student.id == student_pk,
        Student.hostel_id == admin.hostel_id,
        Student.active == True,  # noqa: E712
    ).first() if student_pk is not None else None
    if not student:
        return {"matched": False, "event": "UNKNOWN_FACE", "register_number": None}

    outcome = mess_service.record_meal_transaction(db, student, active_meal, identity["confidence"])
    return {
        "matched": True,
        "register_number": student.register_number,
        "name": student.name,
        "meal": active_meal.name,
        "event": outcome["event"],
        "message": outcome["message"],
        "transaction_time": outcome.get("transaction_time"),
    }


@router.post("/kiosk/frame", response_model=MessKioskFrameResponse)
def process_mess_kiosk_frame(
    payload: MessKioskFrameRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    High-speed, hostel-isolated Mess Kiosk endpoint returning live bbox,
    106-point facial landmarks, quality & passive liveness telemetry, and
    atomic meal transaction verification results.
    """
    try:
        result = mess_face_pipeline.process_mess_kiosk_frame(
            db,
            admin,
            payload.image_data_url,
            client_track_id=payload.track_id,
            roi=payload.roi.model_dump() if payload.roi else None,
            roi_cropped=payload.roi_cropped,
        )
        return MessKioskFrameResponse(**result)
    except engine.FaceEngineSetupError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ENGINE_UNAVAILABLE", "message": str(e)},
        )


@router.post("/kiosk/reset")
def reset_mess_kiosk_session(
    payload: Optional[MessKioskResetRequest] = Body(default=None),
    admin: Admin = Depends(get_current_admin),
):
    """Reset the active camera track & consensus state for this hostel's Mess kiosk."""
    confirmed_pk = payload.confirmed_student_pk if payload else None
    mess_face_pipeline.reset_mess_kiosk_state(admin.hostel_id, confirmed_student_pk=confirmed_pk)
    return {"reset": True, "hostel_id": admin.hostel_id}
