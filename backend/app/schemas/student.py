from typing import Optional

from pydantic import BaseModel, Field


class StudentCreateRequest(BaseModel):
    register_number: str
    name: str
    year_id: Optional[int] = None
    department_id: Optional[int] = None
    room_id: Optional[int] = None
    student_mobile: Optional[str] = None
    email: Optional[str] = None
    parent_name: Optional[str] = None
    parent_mobile: Optional[str] = None


class StudentUpdateRequest(BaseModel):
    name: Optional[str] = None
    year_id: Optional[int] = None
    department_id: Optional[int] = None
    student_mobile: Optional[str] = None
    email: Optional[str] = None
    parent_name: Optional[str] = None
    parent_mobile: Optional[str] = None
    active: Optional[bool] = None


class StudentSelfUpdateRequest(BaseModel):
    """Only the fields a student is allowed to touch themselves (section 24)."""
    student_mobile: Optional[str] = None
    email: Optional[str] = None
