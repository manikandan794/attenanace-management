from typing import List, Optional

from pydantic import BaseModel, Field


class RoomCreateRequest(BaseModel):
    room_number: str
    floor: Optional[str] = None
    block: Optional[str] = None
    room_type: Optional[str] = None
    capacity: int = 6
    staff_room: bool = False
    allocation_enabled: Optional[bool] = None
    remarks: Optional[str] = None


class RoomUpdateRequest(BaseModel):
    room_number: Optional[str] = None
    floor: Optional[str] = None
    block: Optional[str] = None
    room_type: Optional[str] = None
    capacity: Optional[int] = None
    staff_room: Optional[bool] = None
    allocation_enabled: Optional[bool] = None
    active: Optional[bool] = None
    remarks: Optional[str] = None



class RoomAssignRequest(BaseModel):
    student_pk: int
    room_id: int


class RoomTransferRequest(BaseModel):
    student_pk: int
    destination_room_id: int
    reason: Optional[str] = None


class RequirementCreateRequest(BaseModel):
    name: str
    category: Optional[str] = None
    unit: Optional[str] = None
    default_quantity: int = 1
    description: Optional[str] = None


class RoomRequirementItemRequest(BaseModel):
    requirement_id: int
    quantity: int
    condition: str = "Working"
    remarks: Optional[str] = None


class RoomInventoryUpsertRequest(BaseModel):
    requirement_id: Optional[int] = None
    item_name: Optional[str] = None
    category: Optional[str] = None
    unit: Optional[str] = None
    quantity: int = Field(..., ge=0)
    condition: str = "Working"
    remarks: Optional[str] = None
    mode: str = "add"  # "add" | "set"


class RoomInventoryPatchRequest(BaseModel):
    quantity: Optional[int] = Field(None, ge=0)
    condition: Optional[str] = None
    remarks: Optional[str] = None
    move_quantity: Optional[int] = Field(None, ge=1)


class BulkInventoryItemEntry(BaseModel):
    requirement_id: Optional[int] = None
    item_name: Optional[str] = None
    category: Optional[str] = None
    quantity: int = Field(..., ge=1)
    condition: str = "Working"
    remarks: Optional[str] = None


class BulkInventoryApplyRequest(BaseModel):
    room_ids: List[int] = Field(..., min_length=1)
    items: List[BulkInventoryItemEntry] = Field(..., min_length=1)
    mode: str = "add"  # "add" | "replace"
