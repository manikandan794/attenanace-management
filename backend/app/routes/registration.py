from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    AcademicYear, Admin, Department, PendingRegistration,
    PendingRegistrationStatus, RegistrationLink, Student,
)
from app.security.auth import hash_password
from app.security.deps import get_current_admin, require_hostel_match
from app.services import registration_service
from app.services.audit_service import log_action
from app.utils.enum_util import parse_enum_filter
from app.utils.photo_upload import validate_and_save_photo, serve_photo_file

router = APIRouter(prefix="/api/v1/registration", tags=["registration"])
settings = get_settings()


def _resolve_public_base(request: Optional[Request] = None) -> Optional[str]:
    configured = get_settings().public_frontend_base_url
    if configured:
        return configured

    if request is not None:
        origin = (request.headers.get("origin") or "").strip().rstrip("/")
        if origin:
            parsed = urlparse(origin)
            host = (parsed.hostname or "").lower()
            is_local = host in ("localhost", "127.0.0.1", "0.0.0.0")
            if parsed.scheme in ("http", "https") and parsed.netloc and not (get_settings().is_production and is_local):
                return origin

    return None


def _link_to_dict(link: RegistrationLink, request: Optional[Request] = None) -> dict:
    exp = link.expires_at
    if exp and exp.tzinfo is not None:
        exp = exp.astimezone(timezone.utc).replace(tzinfo=None)

    if not link.active:
        status_str = "INACTIVE"
    elif exp and exp < datetime.utcnow():
        status_str = "EXPIRED"
    elif link.max_submissions is not None and link.submission_count >= link.max_submissions:
        status_str = "EXHAUSTED"
    else:
        status_str = "ACTIVE"

    form_path = f"/register/{link.token}"
    base = _resolve_public_base(request)
    public_url = f"{base}{form_path}" if base else None

    return {
        "id": link.id, "token": link.token, "label": link.label, "active": link.active,
        "max_submissions": link.max_submissions, "submission_count": link.submission_count,
        "expires_at": link.expires_at.isoformat() if link.expires_at else None,
        "created_at": link.created_at.isoformat() if link.created_at else None,
        "usable": link.is_usable(),
        "status": status_str,
        "restrict_year_id": link.restrict_year_id,
        "restrict_department_id": link.restrict_department_id,
        "hostel_code": link.hostel.hostel_code if link.hostel else None,
        "hostel_name": link.hostel.hostel_name if link.hostel else None,
        "form_path": form_path,
        "public_url": public_url,
    }


@router.get("/links")
def list_links(request: Request, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    links = db.query(RegistrationLink).filter(RegistrationLink.hostel_id == admin.hostel_id).order_by(
        RegistrationLink.created_at.desc()).all()
    return [_link_to_dict(l, request) for l in links]


from pydantic import BaseModel


class CreateLinkPayload(BaseModel):
    label: Optional[str] = None
    max_submissions: Optional[int] = None
    expires_at: Optional[datetime] = None
    restrict_year_id: Optional[int] = None
    restrict_department_id: Optional[int] = None


@router.post("/links")
def create_link(
    request: Request,
    payload: Optional[CreateLinkPayload] = None,
    label: Optional[str] = None, max_submissions: Optional[int] = None, expires_at: Optional[datetime] = None,
    restrict_year_id: Optional[int] = None, restrict_department_id: Optional[int] = None,
    admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db),
):
    eff_label = payload.label if payload and payload.label is not None else label
    eff_max = payload.max_submissions if payload and payload.max_submissions is not None else max_submissions
    eff_exp = payload.expires_at if payload and payload.expires_at is not None else expires_at
    eff_year = payload.restrict_year_id if payload and payload.restrict_year_id is not None else restrict_year_id
    eff_dept = payload.restrict_department_id if payload and payload.restrict_department_id is not None else restrict_department_id

    if eff_year is not None:
        yr = db.query(AcademicYear).filter(AcademicYear.id == eff_year, AcademicYear.hostel_id == admin.hostel_id).first()
        if not yr:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid academic year for this hostel.")
    if eff_dept is not None:
        dp = db.query(Department).filter(Department.id == eff_dept, Department.hostel_id == admin.hostel_id).first()
        if not dp:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid department for this hostel.")

    link = registration_service.create_link(
        db, admin.hostel_id, admin.id, label=eff_label.strip() if eff_label else None,
        max_submissions=eff_max, expires_at=eff_exp,
        restrict_year_id=eff_year, restrict_department_id=eff_dept,
    )
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="REGISTRATION_LINK_CREATED", module="registration",
               summary=eff_label)
    return _link_to_dict(link, request)


@router.patch("/links/{link_id}/deactivate")
def deactivate_link(link_id: int, request: Request, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    link = db.query(RegistrationLink).filter(RegistrationLink.id == link_id).first()
    if not link:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    require_hostel_match(link.hostel_id, admin.hostel_id)
    link.active = False
    db.commit()
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="REGISTRATION_LINK_DEACTIVATED", module="registration",
               summary=link.label)
    return _link_to_dict(link, request)


@router.patch("/links/{link_id}/activate")
def activate_link(link_id: int, request: Request, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    link = db.query(RegistrationLink).filter(RegistrationLink.id == link_id).first()
    if not link:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    require_hostel_match(link.hostel_id, admin.hostel_id)
    link.active = True
    db.commit()
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="REGISTRATION_LINK_ACTIVATED", module="registration",
               summary=link.label)
    return _link_to_dict(link, request)


@router.delete("/links/{link_id}")
def delete_link(link_id: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    link = db.query(RegistrationLink).filter(RegistrationLink.id == link_id).first()
    if not link:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found")
    require_hostel_match(link.hostel_id, admin.hostel_id)

    if link.submission_count > 0:
        # Safe archive / deactivate: never delete student records or break foreign keys
        link.active = False
        db.commit()
        log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
                   actor_label=admin.username, action="REGISTRATION_LINK_ARCHIVED", module="registration",
                   summary=f"Archived link {link.label}")
        return {"action": "archived", "message": "Link has submissions and was archived/deactivated."}
    else:
        db.delete(link)
        db.commit()
        log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
                   actor_label=admin.username, action="REGISTRATION_LINK_DELETED", module="registration",
                   summary=link.label)
        return {"action": "deleted", "message": "Link deleted successfully."}



@router.get("/public/{token}")
def get_public_form_info(token: str, db: Session = Depends(get_db)):
    """Lets the frontend confirm the link is valid and show which hostel
    it's for, before rendering the form."""
    link = registration_service.get_usable_link_or_404(db, token)
    years = db.query(AcademicYear).filter(AcademicYear.hostel_id == link.hostel_id, AcademicYear.active == True).all()
    departments = db.query(Department).filter(Department.hostel_id == link.hostel_id, Department.active == True).all()
    return {
        "hostel_code": link.hostel.hostel_code,
        "hostel_name": link.hostel.hostel_name,
        "label": link.label,
        "expires_at": link.expires_at.isoformat() if link.expires_at else None,
        "max_submissions": link.max_submissions,
        "submission_count": link.submission_count,
        "restrict_year_id": link.restrict_year_id,
        "restrict_department_id": link.restrict_department_id,
        "years": [{"id": y.id, "code": y.code, "label": y.label} for y in years],
        "departments": [{"id": d.id, "code": d.code, "name": d.name} for d in departments],
    }


@router.post("/public/{token}/submit")
async def submit_registration(
    token: str,
    register_number: str = Form(...),
    name: str = Form(...),
    temporary_password: str = Form(...),
    confirm_temporary_password: Optional[str] = Form(None),
    student_mobile: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    parent_name: Optional[str] = Form(None),
    parent_mobile: Optional[str] = Form(None),
    year_id: Optional[int] = Form(None),
    department_id: Optional[int] = Form(None),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    link = registration_service.get_usable_link_or_404(db, token)

    reg_clean = register_number.strip()
    name_clean = name.strip()
    if not reg_clean or not name_clean:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "VALIDATION_ERROR", "message": "Register number and full name are required."},
        )

    if not temporary_password or not temporary_password.strip() or len(temporary_password) < 8:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "WEAK_PASSWORD", "message": "Temporary password must be at least 8 characters long."},
        )
    if confirm_temporary_password is not None and temporary_password != confirm_temporary_password:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "PASSWORD_MISMATCH", "message": "Temporary passwords do not match."},
        )

    effective_year_id = link.restrict_year_id if link.restrict_year_id else year_id
    effective_department_id = link.restrict_department_id if link.restrict_department_id else department_id

    if link.restrict_year_id and year_id and year_id != link.restrict_year_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Selected year is not permitted by this registration link.")
    if link.restrict_department_id and department_id and department_id != link.restrict_department_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Selected department is not permitted by this registration link.")

    # Verify year_id & department_id belong strictly to the link's hostel
    if effective_year_id is not None:
        yr_ok = db.query(AcademicYear.id).filter(
            AcademicYear.id == effective_year_id, AcademicYear.hostel_id == link.hostel_id, AcademicYear.active == True
        ).first()
        if not yr_ok:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Selected academic year is not valid for this hostel.")
    if effective_department_id is not None:
        dp_ok = db.query(Department.id).filter(
            Department.id == effective_department_id, Department.hostel_id == link.hostel_id, Department.active == True
        ).first()
        if not dp_ok:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Selected department is not valid for this hostel.")

    existing_student = db.query(Student).filter(
        Student.hostel_id == link.hostel_id,
        func.lower(Student.register_number) == reg_clean.lower(),
    ).first()
    if existing_student:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"code": "ALREADY_REGISTERED", "message": "A student with this register number is already registered in this hostel."},
        )

    existing_pending = db.query(PendingRegistration).filter(
        PendingRegistration.hostel_id == link.hostel_id,
        func.lower(PendingRegistration.register_number) == reg_clean.lower(),
        PendingRegistration.status == PendingRegistrationStatus.PENDING,
    ).first()
    if existing_pending:
        raise HTTPException(status.HTTP_409_CONFLICT,
                             {"code": "ALREADY_SUBMITTED",
                              "message": "A registration for this register number is already pending review."})

    photo_path = None
    if photo is not None and photo.filename:
        photo_path = await validate_and_save_photo(photo, settings.UPLOAD_DIR)

    password_hash = hash_password(temporary_password)
    pending = registration_service.submit_pending_registration(
        db, link,
        register_number=reg_clean,
        name=name_clean,
        year_id=effective_year_id,
        department_id=effective_department_id,
        student_mobile=student_mobile.strip() if student_mobile else None,
        email=email.strip() if email else None,
        parent_name=parent_name.strip() if parent_name else None,
        parent_mobile=parent_mobile.strip() if parent_mobile else None,
        photo_path=photo_path,
        password_hash=password_hash,
    )
    return {
        "success": True,
        "submission_id": pending.id,
        "status": pending.status.value,
        "hostel_code": link.hostel.hostel_code,
        "hostel_name": link.hostel.hostel_name,
    }


def _pending_to_dict(p: PendingRegistration) -> dict:
    return {
        "id": p.id, "register_number": p.register_number, "name": p.name,
        "year_id": p.year_id, "year": p.year.label if p.year else None,
        "department_id": p.department_id, "department": p.department.name if p.department else None,
        "student_mobile": p.student_mobile, "email": p.email,
        "parent_name": p.parent_name, "parent_mobile": p.parent_mobile,
        "photo_path": p.photo_path, "status": p.status.value,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "reviewed_at": p.reviewed_at.isoformat() if p.reviewed_at else None,
        "review_note": p.review_note,
        "link_label": p.registration_link.label if p.registration_link else None,
        "hostel_name": p.hostel.hostel_name if p.hostel else None,
    }


@router.get("/pending/{pending_id}/photo")
def get_pending_photo(
    pending_id: int,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    pending = db.query(PendingRegistration).filter(PendingRegistration.id == pending_id).first()
    if not pending:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending photo not found")
    require_hostel_match(pending.hostel_id, admin.hostel_id)
    if not pending.photo_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending photo not found")
    return serve_photo_file(pending.photo_path, settings.UPLOAD_DIR)


@router.get("/pending")
def list_pending(status_filter: str | None = None, admin: Admin = Depends(get_current_admin),
                  db: Session = Depends(get_db)):
    query = db.query(PendingRegistration).filter(PendingRegistration.hostel_id == admin.hostel_id)
    parsed_status = parse_enum_filter(PendingRegistrationStatus, status_filter)
    if parsed_status is not None:
        query = query.filter(PendingRegistration.status == parsed_status)
    else:
        query = query.filter(PendingRegistration.status == PendingRegistrationStatus.PENDING)
    items = query.order_by(PendingRegistration.created_at.desc()).all()
    return [_pending_to_dict(p) for p in items]


@router.post("/pending/{pending_id}/approve")
def approve_pending(pending_id: int, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    pending = db.query(PendingRegistration).filter(PendingRegistration.id == pending_id).first()
    if not pending:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Registration not found")
    require_hostel_match(pending.hostel_id, admin.hostel_id)

    student, temp_password = registration_service.approve_registration(db, pending, admin.id)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="REGISTRATION_APPROVED", module="registration",
               target_type="student", target_id=student.id, summary=student.register_number)
    return {
        "student_pk": student.id,
        "register_number": student.register_number,
        "temporary_password": temp_password,
        "uses_student_password": bool(pending.password_hash),
    }


class RejectPayload(BaseModel):
    note: Optional[str] = None


@router.post("/pending/{pending_id}/reject")
def reject_pending(pending_id: int, payload: Optional[RejectPayload] = None, note: Optional[str] = None,
                   admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    pending = db.query(PendingRegistration).filter(PendingRegistration.id == pending_id).first()
    if not pending:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Registration not found")
    require_hostel_match(pending.hostel_id, admin.hostel_id)

    eff_note = payload.note if payload and payload.note is not None else note
    updated = registration_service.reject_registration(db, pending, admin.id, eff_note)
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="REGISTRATION_REJECTED", module="registration",
               summary=pending.register_number)
    return _pending_to_dict(updated)
