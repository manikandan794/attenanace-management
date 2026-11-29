from datetime import date as ddate, datetime as ddatetime
from typing import Optional

from pydantic import BaseModel


class LeaveCreateRequest(BaseModel):
    from_date: ddate
    to_date: ddate
    reason: str
    destination: Optional[str] = None
    emergency_contact: Optional[str] = None


class DecisionRequest(BaseModel):
    remarks: Optional[str] = None


class GatePassCreateRequest(BaseModel):
    reason: str
    departure_time: ddatetime
    expected_return_time: Optional[ddatetime] = None
    destination: Optional[str] = None
    emergency_contact: Optional[str] = None


class VisitorCreateRequest(BaseModel):
    visitor_name: str
    phone: Optional[str] = None
    student_pk: int
    purpose: Optional[str] = None
    id_reference: Optional[str] = None
    remarks: Optional[str] = None


class VisitorExitRequest(BaseModel):
    exit_time: Optional[ddatetime] = None


class AnnouncementCreateRequest(BaseModel):
    title: str
    message: str
    target_audience: str = "ALL"
    priority: str = "Normal"
    expires_at: Optional[ddatetime] = None
