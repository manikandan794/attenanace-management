from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Admin, FaceProfile, Student
from app.face_recognition import engine
from app.schemas.attendance import FaceFrameRequest, FaceRegisterResponse
from app.security.deps import get_current_admin, get_current_student, get_optional_student, require_hostel_match
from app.services import face_service
from app.services.audit_service import log_action

router = APIRouter(prefix="/api/v1/face", tags=["face"])
settings = get_settings()


@router.get("/status")
def face_engine_status(
    student: Optional[Student] = Depends(get_optional_student),
    db: Session = Depends(get_db),
):
    """Check face recognition engine availability and return student's enrollment status if authenticated."""
    engine_ready = False
    engine_error = None
    try:
        engine._get_face_app()
        engine_ready = True
    except Exception as e:
        engine_error = "Face recognition engine unavailable" if settings.is_production else str(e)

    sample_count = 0
    is_ready = False
    if student:
        profile = db.query(FaceProfile).filter(FaceProfile.student_id == student.id).first()
        sample_count = profile.sample_count if profile else (student.face_sample_count or 0)
        is_ready = profile.ready if profile else (student.face_registered or False)

    return {
        "engine_ready": engine_ready,
        "engine_status": "ready" if engine_ready else "unavailable",
        "engine_error": engine_error,
        "sample_count": sample_count,
        "ready": is_ready,
    }


@router.post("/register", response_model=FaceRegisterResponse)
def register_own_face(
    payload: FaceFrameRequest,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Student self-service face enrollment - one sample per call, several
    calls needed to reach FACE_MIN_SAMPLES (section 18)."""
    try:
        result = face_service.register_sample(db, student, payload.image_data_url)
        return FaceRegisterResponse(**result)
    except engine.FaceEngineSetupError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ENGINE_UNAVAILABLE", "message": str(e)},
        )


@router.delete("/register")
def delete_own_face_registration(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Student self-service face reset."""
    face_service.delete_registration(db, student)
    return {"success": True}



@router.post("/register/{student_pk}", response_model=FaceRegisterResponse)
def register_face_for_student(
    student_pk: int,
    payload: FaceFrameRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin-assisted enrollment (e.g. at admission)."""
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    try:
        result = face_service.register_sample(db, student, payload.image_data_url)
    except engine.FaceEngineSetupError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "ENGINE_UNAVAILABLE", "message": str(e)},
        )
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="FACE_SAMPLE_REGISTERED", module="face",
        target_type="student", target_id=student.id, summary=result.get("status"),
    )
    return FaceRegisterResponse(**result)


@router.delete("/register/{student_pk}")
def delete_face_registration(
    student_pk: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_pk).first()
    if not student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    require_hostel_match(student.hostel_id, admin.hostel_id)

    face_service.delete_registration(db, student)
    log_action(
        db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="FACE_REGISTRATION_DELETED", module="face",
        target_type="student", target_id=student.id,
    )
    return {"success": True}
