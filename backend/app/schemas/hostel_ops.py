from datetime import time as dtime
from typing import Optional

from pydantic import BaseModel


class MessMealCreateRequest(BaseModel):
    name: str
    start_time: dtime
    end_time: dtime
    applicable_days: Optional[str] = None  # e.g. "MO,TU,WE,TH,FR"


class MessMealUpdateRequest(BaseModel):
    name: Optional[str] = None
    start_time: Optional[dtime] = None
    end_time: Optional[dtime] = None
    applicable_days: Optional[str] = None
    active: Optional[bool] = None


class MessOverrideToggleRequest(BaseModel):
    meal_id: int
    start_time: Optional[dtime] = None
    end_time: Optional[dtime] = None
    reason: Optional[str] = None


class MessMarkRequest(BaseModel):
    image_data_url: str



class ComplaintCategoryCreateRequest(BaseModel):
    name: str


class ComplaintCreateRequest(BaseModel):
    title: str
    description: Optional[str] = None
    category_id: Optional[int] = None
    priority: str = "Normal"


class ComplaintStatusUpdateRequest(BaseModel):
    status: str
    admin_response: Optional[str] = None
    assigned_to_admin_id: Optional[int] = None


class MaintenanceCreateRequest(BaseModel):
    room_id: int
    issue: str
    priority: str = "Normal"
    requirement_item_id: Optional[int] = None
    complaint_id: Optional[int] = None
    assigned_to: Optional[str] = None
    asset_name: Optional[str] = None


class StudentMaintenanceCreateRequest(BaseModel):
    asset_name: str
    issue: str
    priority: str = "Normal"
    requirement_item_id: Optional[int] = None


class RoomAssetSetRequest(BaseModel):
    requirement_id: Optional[int] = None
    name: Optional[str] = None
    category: Optional[str] = "General"
    quantity: int = 1
    condition: str = "Working"
    remarks: Optional[str] = None


class MaintenanceUpdateRequest(BaseModel):
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    cost: Optional[float] = None
    remarks: Optional[str] = None

