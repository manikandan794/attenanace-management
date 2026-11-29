from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.attendance import attendance_service, extra_attendance_service, hostel_face_pipeline
from app.database import get_db
from app.face_recognition import engine
from app.models import Admin, Attendance, Student
from app.schemas.attendance import (
    AttendanceMarkResponse, ExtraAttendanceToggleRequest, FaceFrameRequest,
    KioskFrameRequest, KioskFrameResponse,
)
from app.security.deps import get_current_admin, get_current_student
from app.services import face_service
from app.services.audit_service import log_action

router = APIRouter(prefix="/api/v1/attendance", tags=["attendance"])


@router.post("/mark", response_model=AttendanceMarkResponse)
def mark_attendance(
    payload: FaceFrameRequest,
    admin: Admin = Depends(get_current_admin),  # the fixed kiosk runs under the hostel's device session
    db: Session = Depends(get_db),
):
    """
    THE ONLY way an attendance record can be created (section 53) - face
    recognition only, never a manual "mark present" action. Returns
    machine-readable events for the frontend's success/warning/error sounds
    (section 28).
    """
    try:
        identity = face_service.identify(
            db, admin.hostel.hostel_code, payload.image_data_url,
            camera_key=f"hostel:{admin.hostel_id}",
        )
    except engine.FaceEngineSetupError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ENGINE_UNAVAILABLE", "message": str(e)},
        )

    if not identity["matched"]:
        return AttendanceMarkResponse(**{k: identity[k] for k in
                                          ("matched", "register_number", "name", "confidence", "decision", "event")})

    if identity.get("event") == "ALREADY_PROCESSED_RECENTLY":
        return AttendanceMarkResponse(
            matched=True,
            register_number=identity["register_number"],
            name=identity["name"],
            confidence=identity.get("confidence"),
            decision="ACCEPTED",
            event="ALREADY_PROCESSED_RECENTLY",
            attendance_message="Already processed recently — please step aside.",
        )

    student_pk = identity.get("_student_pk")
    student = db.query(Student).filter(
        Student.id == student_pk,
        Student.hostel_id == admin.hostel_id,
        Student.active == True,  # noqa: E712
    ).first() if student_pk is not None else None
    if not student:
        return AttendanceMarkResponse(
            matched=False, register_number=None, name=None, confidence=None,
            decision="REJECTED", event="UNKNOWN_FACE",
        )

    outcome = attendance_service.try_record_attendance(db, student, identity["confidence"])

    return AttendanceMarkResponse(
        matched=True, register_number=student.register_number, name=student.name,
        confidence=identity["confidence"], decision="ACCEPTED",
        event=outcome["event"], attendance_message=outcome["message"],
    )


@router.post("/kiosk/frame", response_model=KioskFrameResponse)
def process_kiosk_frame(
    payload: KioskFrameRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    High-speed, hostel-isolated real-time face attendance kiosk endpoint.
    Returns detected bounding box, 106-point landmarks, quality & passive liveness
    telemetry, and student attendance card data without global cooldowns or
    raw biometric embeddings.
    """
    try:
        result = hostel_face_pipeline.process_hostel_kiosk_frame(
            db,
            admin,
            payload.image_data_url,
            client_track_id=payload.track_id,
            roi=payload.roi.model_dump() if payload.roi else None,
            roi_cropped=payload.roi_cropped,
        )
        return KioskFrameResponse(**result)
    except engine.FaceEngineSetupError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ENGINE_UNAVAILABLE", "message": str(e)},
        )


@router.post("/kiosk/reset")
def reset_kiosk_session(admin: Admin = Depends(get_current_admin)):
    """Reset the active camera track & consensus state for this hostel's kiosk."""
    hostel_face_pipeline.reset_hostel_kiosk_state(admin.hostel_id)
    return {"reset": True, "hostel_id": admin.hostel_id}


@router.get("/extra-mode/status")
def extra_mode_status(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    return extra_attendance_service.get_window_status(db, admin.hostel_id)


@router.post("/extra-mode/enable")
def extra_mode_enable(
    payload: ExtraAttendanceToggleRequest,
    admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db),
):
    row = extra_attendance_service.enable(
        db, admin.hostel_id, admin, payload.reason, payload.start_time, payload.end_time
    )
    summary_text = payload.reason or "No reason provided"
    if payload.start_time and payload.end_time:
        summary_text += f" ({payload.start_time.strftime('%H:%M')}-{payload.end_time.strftime('%H:%M')})"
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="EXTRA_ATTENDANCE_ENABLED", module="attendance",
        summary=summary_text,
    )
    return {
        "enabled": row.enabled,
        "enabled_at": row.enabled_at.isoformat() if row.enabled_at else None,
        "start_time": row.start_time.strftime("%H:%M") if row.start_time else None,
        "end_time": row.end_time.strftime("%H:%M") if row.end_time else None,
        "reason": row.reason,
    }


@router.post("/extra-mode/disable")
def extra_mode_disable(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    row = extra_attendance_service.disable(db, admin.hostel_id)
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="EXTRA_ATTENDANCE_DISABLED", module="attendance",
    )
    return {
        "enabled": row.enabled,
        "disabled_at": row.disabled_at.isoformat() if row.disabled_at else None,
    }



@router.get("/me")
def my_attendance(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Student's own attendance history (section 37) - never another student's."""
    records = (
        db.query(Attendance)
        .filter(Attendance.student_id == student.id, Attendance.hostel_id == student.hostel_id)
        .order_by(Attendance.attendance_date.desc())
        .limit(200)
        .all()
    )
    return [
        {"date": r.attendance_date.isoformat(), "time": r.attendance_time.isoformat(),
         "type": r.attendance_type, "confidence": r.confidence}
        for r in records
    ]
