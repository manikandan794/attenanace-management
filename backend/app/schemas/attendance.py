from datetime import time as dtime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class FaceFrameRequest(BaseModel):
    image_data_url: str  # "data:image/jpeg;base64,..."


class KioskRoiRect(BaseModel):
    x: float
    y: float
    w: float
    h: float


class KioskFrameRequest(BaseModel):
    image_data_url: str
    track_id: Optional[int] = None
    roi: Optional[KioskRoiRect] = None
    roi_cropped: bool = False


class FaceRegisterResponse(BaseModel):
    status: str
    reason: Optional[str] = None
    detail: Optional[str] = None
    sample_count: Optional[int] = None
    ready: Optional[bool] = None


class AttendanceMarkResponse(BaseModel):
    matched: bool
    register_number: Optional[str] = None
    name: Optional[str] = None
    confidence: Optional[float] = None
    decision: str
    event: str
    attendance_message: Optional[str] = None


class KioskStudentSummary(BaseModel):
    student_pk: int
    register_number: str
    name: str
    department: Optional[str] = None
    room_number: Optional[str] = None
    has_photo: bool = False
    attendance_status: str
    attendance_type: Optional[str] = None
    attendance_time: Optional[str] = None
    attendance_date: Optional[str] = None


class KioskFrameResponse(BaseModel):
    state: str
    event: str
    decision: str
    matched: bool
    message: str
    track_id: Optional[int] = None
    confidence: Optional[float] = None
    consistency_count: int = 0
    consistency_required: int = 2
    roi: Optional[Dict[str, float]] = None
    student: Optional[KioskStudentSummary] = None
    bbox: Optional[Dict[str, Any]] = None
    all_bboxes: List[Dict[str, Any]] = []
    keypoints: Optional[List[List[float]]] = None
    landmarks_106: Optional[List[List[float]]] = None
    quality: Optional[Dict[str, Any]] = None
    liveness: Optional[Dict[str, Any]] = None
    timings_ms: Optional[Dict[str, float]] = None


class ExtraAttendanceToggleRequest(BaseModel):
    reason: Optional[str] = None
    start_time: Optional[dtime] = None
    end_time: Optional[dtime] = None

