from typing import Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from jose import JWTError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, Hostel, Student
from app.schemas.auth import (
    AdminChangePasswordRequest, AdminLoginRequest, AdminMeResponse,
    RefreshTokenRequest, StudentChangePasswordRequest, StudentLoginRequest,
    StudentMeResponse, TokenResponse,
)
from app.security.auth import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.security.deps import get_current_admin, get_current_student
from app.services.audit_service import log_action
from app.config import get_settings

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
settings = get_settings()

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _set_refresh_cookie(response: Response, request: Request, refresh_token: str):
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
        or settings.is_production
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=is_https,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


def _clear_refresh_cookie(response: Response):
    response.delete_cookie(key="refresh_token", path="/", httponly=True)


def _get_active_hostel(db: Session, hostel_code: str) -> Hostel:
    hostel = db.query(Hostel).filter(
        Hostel.hostel_code == hostel_code.upper(), Hostel.active == True,  # noqa: E712
    ).first()
    if not hostel:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown or inactive hostel")
    return hostel


def _check_lockout(locked_until, entity_label: str):
    if locked_until and locked_until > datetime.utcnow():
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"{entity_label} temporarily locked due to repeated failed logins. Try again later.",
        )


@router.post("/admin/login", response_model=TokenResponse)
def admin_login(payload: AdminLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    hostel = _get_active_hostel(db, payload.hostel_code)

    admin = db.query(Admin).filter(
        Admin.hostel_id == hostel.id, Admin.username == payload.username,
    ).first()

    # Deliberately identical error for "no such admin" and "wrong password"
    # so login can't be used to enumerate valid usernames.
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")

    if not admin or not admin.active:
        raise invalid

    _check_lockout(admin.locked_until, "Admin account")

    if not verify_password(payload.password, admin.password_hash):
        admin.failed_login_attempts += 1
        if admin.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            admin.locked_until = datetime.utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
        db.commit()
        raise invalid

    admin.failed_login_attempts = 0
    admin.locked_until = None
    admin.last_login_at = datetime.utcnow()
    db.commit()

    log_action(
        db, hostel_id=hostel.id, actor_type="ADMIN", actor_id=admin.id,
        actor_label=admin.username, action="ADMIN_LOGIN", module="auth",
        ip_address=request.client.host if request.client else None,
    )

    token = create_access_token(subject_type="admin", subject_id=admin.id, hostel_id=hostel.id)
    refresh_token = create_refresh_token(subject_type="admin", subject_id=admin.id, hostel_id=hostel.id)
    _set_refresh_cookie(response, request, refresh_token)
    return TokenResponse(
        access_token=token, refresh_token=refresh_token, expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        hostel_code=hostel.hostel_code, hostel_name=hostel.hostel_name,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    payload: Optional[RefreshTokenRequest] = None,
    db: Session = Depends(get_db),
):
    # Retrieve refresh token from cookie first, or fallback to request body
    raw_token = request.cookies.get("refresh_token")
    if not raw_token and payload and payload.refresh_token:
        raw_token = payload.refresh_token

    if not raw_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token required")

    try:
        claims = decode_token(raw_token)
    except JWTError:
        _clear_refresh_cookie(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired refresh token")
    except Exception:
        _clear_refresh_cookie(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired refresh token")

    if claims.get("type") != "refresh":
        _clear_refresh_cookie(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type: refresh token required")

    sub_type = claims.get("sub_type")
    sub_id = claims.get("sub_id")
    hostel_id = claims.get("hostel_id")

    if not sub_type or not sub_id or not hostel_id:
        _clear_refresh_cookie(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed refresh token claims")

    must_change = False
    if sub_type == "admin":
        admin = db.query(Admin).filter(
            Admin.id == sub_id,
            Admin.hostel_id == hostel_id,
        ).first()
        if not admin or not admin.active:
            _clear_refresh_cookie(response)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin account not found or inactive")
        hostel = admin.hostel
    elif sub_type == "student":
        student = db.query(Student).filter(
            Student.id == sub_id,
            Student.hostel_id == hostel_id,
        ).first()
        if not student or not student.active:
            _clear_refresh_cookie(response)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Student account not found or inactive")
        hostel = student.hostel
        must_change = student.credentials.must_change_password if student.credentials else False
    else:
        _clear_refresh_cookie(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown subject type")

    # Issue fresh access token and refreshed refresh token
    new_access_token = create_access_token(subject_type=sub_type, subject_id=sub_id, hostel_id=hostel_id)
    new_refresh_token = create_refresh_token(subject_type=sub_type, subject_id=sub_id, hostel_id=hostel_id)
    _set_refresh_cookie(response, request, new_refresh_token)

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        hostel_code=hostel.hostel_code,
        hostel_name=hostel.hostel_name,
        must_change_password=must_change,
    )


@router.post("/logout")
def logout(response: Response):
    _clear_refresh_cookie(response)
    return {"success": True}


@router.get("/admin/me", response_model=AdminMeResponse)
def admin_me(admin: Admin = Depends(get_current_admin)):
    return AdminMeResponse(
        id=admin.id, username=admin.username, full_name=admin.full_name,
        hostel_code=admin.hostel.hostel_code, hostel_name=admin.hostel.hostel_name,
    )


@router.post("/admin/change-password")
def admin_change_password(payload: AdminChangePasswordRequest, admin: Admin = Depends(get_current_admin),
                           db: Session = Depends(get_db)):
    """Section 9 - the one existing admin per hostel can change their own password."""
    if not verify_password(payload.current_password, admin.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Current password is incorrect")
    admin.password_hash = hash_password(payload.new_password)
    db.commit()
    log_action(db, hostel_id=admin.hostel_id, actor_type="ADMIN", actor_id=admin.id,
               actor_label=admin.username, action="ADMIN_PASSWORD_CHANGED", module="auth")
    return {"success": True}


# NOTE: there is deliberately no public "student self-registration"
# endpoint here anymore (previous versions of this project had one).
# Student accounts are now only created two ways, both admin-controlled
# (this update's sections 4/10-13):
#   1. Admin creates a student directly - see app/routes/students.py
#   2. Student submits the public registration form, admin approves it -
#      see app/routes/registration.py
# Both paths auto-generate a temporary password via
# app/services/student_service.py and set must_change_password=True.


@router.post("/student/login", response_model=TokenResponse)
def student_login(payload: StudentLoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    hostel = _get_active_hostel(db, payload.hostel_code)

    student = db.query(Student).filter(
        Student.hostel_id == hostel.id, Student.register_number == payload.register_number,
    ).first()

    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid register number or password")

    if not student or not student.active or not student.credentials:
        raise invalid

    creds = student.credentials
    _check_lockout(creds.locked_until, "Student account")

    if not verify_password(payload.password, creds.password_hash):
        creds.failed_login_attempts += 1
        if creds.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            creds.locked_until = datetime.utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
        db.commit()
        raise invalid

    creds.failed_login_attempts = 0
    creds.locked_until = None
    creds.last_login_at = datetime.utcnow()
    db.commit()

    token = create_access_token(subject_type="student", subject_id=student.id, hostel_id=hostel.id)
    refresh_token = create_refresh_token(subject_type="student", subject_id=student.id, hostel_id=hostel.id)
    _set_refresh_cookie(response, request, refresh_token)
    return TokenResponse(
        access_token=token, refresh_token=refresh_token, expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        hostel_code=hostel.hostel_code, hostel_name=hostel.hostel_name,
        must_change_password=creds.must_change_password,
    )


@router.get("/student/me", response_model=StudentMeResponse)
def student_me(student: Student = Depends(get_current_student)):
    return StudentMeResponse(
        id=student.id, register_number=student.register_number, name=student.name,
        hostel_code=student.hostel.hostel_code, hostel_name=student.hostel.hostel_name,
        face_registered=student.face_registered,
        must_change_password=student.credentials.must_change_password if student.credentials else False,
        photo_path=student.photo_path,
    )


@router.post("/student/change-password")
def student_change_password(payload: StudentChangePasswordRequest,
                             student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """
    Section 8: student must change their temporary password on first
    login, and can change it again later from Profile / Security Settings.
    When must_change_password is already set, current_password is not
    required (the temp password already proved identity at login) - once
    it's False, a current_password IS required to change it again.
    """
    creds = student.credentials
    if not creds:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No credentials found for this account.")

    if not creds.must_change_password:
        if not payload.current_password or not verify_password(payload.current_password, creds.password_hash):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Current password is incorrect")

    if verify_password(payload.new_password, creds.password_hash):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "New password must be different from your current temporary password.",
        )

    creds.password_hash = hash_password(payload.new_password)
    creds.must_change_password = False
    db.commit()
    return {"success": True}
