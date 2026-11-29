"""
FastAPI dependencies for authentication + hostel isolation.

This is the single choke point every protected route goes through, which
is what makes "a Boys admin can never see Girls data" an structural
guarantee rather than something each route author has to remember.
"""
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, Student
from app.security.auth import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/admin/login", auto_error=False)


def _decode_or_401(token: Optional[str]) -> dict:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        return decode_token(token)
    except JWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")


def get_current_admin(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Admin:
    payload = _decode_or_401(token)
    # If the token has a specific type claim, it must be an access token
    if payload.get("type") and payload.get("type") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type: access token required")
    if payload.get("sub_type") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin token required")

    admin = db.query(Admin).filter(
        Admin.id == payload["sub_id"],
        Admin.hostel_id == payload["hostel_id"],  # re-validated against DB, not just the token
    ).first()
    if not admin or not admin.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin account not found or inactive")
    return admin


def get_current_student(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Student:
    payload = _decode_or_401(token)
    if payload.get("type") and payload.get("type") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type: access token required")
    if payload.get("sub_type") != "student":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Student token required")

    student = db.query(Student).filter(
        Student.id == payload["sub_id"],
        Student.hostel_id == payload["hostel_id"],
    ).first()
    if not student or not student.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Student account not found or inactive")
    return student


def get_current_actor(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> tuple[str, Admin | Student]:
    """Authenticate either an active Admin or an active Student access token."""
    payload = _decode_or_401(token)
    if payload.get("type") and payload.get("type") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type: access token required")

    sub_type = payload.get("sub_type")
    if sub_type == "admin":
        admin = db.query(Admin).filter(
            Admin.id == payload["sub_id"],
            Admin.hostel_id == payload["hostel_id"],
        ).first()
        if not admin or not admin.active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Admin account not found or inactive")
        return ("admin", admin)

    if sub_type == "student":
        student = db.query(Student).filter(
            Student.id == payload["sub_id"],
            Student.hostel_id == payload["hostel_id"],
        ).first()
        if not student or not student.active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Student account not found or inactive")
        return ("student", student)

    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid authentication subject")


def get_optional_student(token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Optional[Student]:
    if not token:
        return None
    try:
        payload = decode_token(token)
        if payload.get("sub_type") != "student":
            return None
        student = db.query(Student).filter(
            Student.id == payload.get("sub_id"),
            Student.hostel_id == payload.get("hostel_id"),
        ).first()
        if not student or not student.active:
            return None
        return student
    except Exception:
        return None


def require_hostel_match(resource_hostel_id: int, actor_hostel_id: int):
    """
    Call this from any route that loads a resource by id, before returning
    or mutating it - guards against Boys admin guessing a Girls resource id.
    """
    if resource_hostel_id != actor_hostel_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
