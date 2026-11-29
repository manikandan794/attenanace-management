from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class MessKioskRoiRect(BaseModel):
    x: float
    y: float
    w: float
    h: float


class MessKioskFrameRequest(BaseModel):
    image_data_url: str
    track_id: Optional[int] = None
    roi: Optional[MessKioskRoiRect] = None
    roi_cropped: bool = False


class MessKioskResetRequest(BaseModel):
    confirmed_student_pk: Optional[int] = None


class MessKioskStudentSummary(BaseModel):
    student_pk: int
    register_number: str
    name: str
    department: Optional[str] = None
    room_number: Optional[str] = None
    has_photo: bool = False
    meal_name: str
    meal_status: str
    transaction_time: Optional[str] = None
    transaction_date: Optional[str] = None


class MessKioskFrameResponse(BaseModel):
    state: str
    event: str
    decision: str
    matched: bool
    message: str
    track_id: Optional[int] = None
    confidence: Optional[float] = None
    consistency_count: int = 0
    consistency_required: int = 2
    active_meal_name: Optional[str] = None
    effective_meal_date: Optional[str] = None
    roi: Optional[Dict[str, float]] = None
    student: Optional[MessKioskStudentSummary] = None
    bbox: Optional[Dict[str, Any]] = None
    all_bboxes: List[Dict[str, Any]] = []
    keypoints: Optional[List[List[float]]] = None
    landmarks_106: Optional[List[List[float]]] = None
    quality: Optional[Dict[str, Any]] = None
    liveness: Optional[Dict[str, Any]] = None
    timings_ms: Optional[Dict[str, float]] = None
