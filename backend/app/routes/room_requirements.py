from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Admin, RoomRequirementItem
from app.schemas.room import (
    BulkInventoryApplyRequest,
    RequirementCreateRequest,
    RoomInventoryPatchRequest,
    RoomInventoryUpsertRequest,
    RoomRequirementItemRequest,
)
from app.security.deps import get_current_admin, require_hostel_match
from app.services import room_inventory_service, room_service
from app.services.audit_service import log_action

router = APIRouter(prefix="/api/v1/room-requirements", tags=["room-inventory"])


@router.get("")
def list_requirements(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    reqs = room_inventory_service.list_requirements(db, admin.hostel_id)
    return [
        {
            "id": r.id,
            "name": r.name,
            "category": r.category,
            "unit": r.unit,
            "default_quantity": r.default_quantity,
            "description": r.description,
            "active": r.active,
        }
        for r in reqs
    ]


@router.post("")
def create_requirement(
    payload: RequirementCreateRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    req = room_inventory_service.create_requirement(db, admin.hostel_id, **payload.model_dump())
    log_action(
        db,
        hostel_id=admin.hostel_id,
        actor_type="ADMIN",
        actor_id=admin.id,
        actor_label=admin.username,
        action="ROOM_REQUIREMENT_CREATED",
        module="room-inventory",
        summary=req.name,
    )
    return {"id": req.id, "name": req.name}


@router.patch("/{requirement_id}")
def update_requirement(
    requirement_id: int,
    payload: dict,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    req = next(
        (r for r in room_inventory_service.list_requirements(db, admin.hostel_id) if r.id == requirement_id),
        None,
    )
    if not req:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Requirement not found")
    updated = room_inventory_service.update_requirement(db, req, **payload)
    log_action(
        db,
        hostel_id=admin.hostel_id,
        actor_type="ADMIN",
        actor_id=admin.id,
        actor_label=admin.username,
        action="ROOM_REQUIREMENT_UPDATED",
        module="room-inventory",
        summary=updated.name,
    )
    return {"id": updated.id, "name": updated.name, "category": updated.category, "active": updated.active}


@router.delete("/{requirement_id}")
def delete_requirement(
    requirement_id: int,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    req = next(
        (r for r in room_inventory_service.list_requirements(db, admin.hostel_id) if r.id == requirement_id),
        None,
    )
    if not req:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Requirement not found")
    room_inventory_service.delete_requirement(db, req)
    log_action(
        db,
        hostel_id=admin.hostel_id,
        actor_type="ADMIN",
        actor_id=admin.id,
        actor_label=admin.username,
        action="ROOM_REQUIREMENT_DELETED",
        module="room-inventory",
        summary=req.name,
    )
    return {"success": True}


# ---------------------------------------------------------------------
# Room-based Inventory Dashboard, Detail, Mixed Conditions, Bulk & History
# ---------------------------------------------------------------------

@router.get("/dashboard")
def inventory_dashboard(admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    return room_inventory_service.get_inventory_dashboard(db, admin.hostel_id)


@router.get("/history")
def inventory_history(
    room_id: int | None = None,
    limit: int = 150,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if room_id is not None:
        room_service.get_room_or_404(db, admin.hostel_id, room_id)
    return room_inventory_service.list_inventory_history(db, admin.hostel_id, room_id=room_id, limit=limit)


@router.post("/bulk")
def bulk_apply_inventory(
    payload: BulkInventoryApplyRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return room_inventory_service.bulk_apply_inventory(
        db,
        hostel_id=admin.hostel_id,
        admin_id=admin.id,
        admin_label=admin.username,
        room_ids=payload.room_ids,
        entries=[e.model_dump() for e in payload.items],
        mode=payload.mode,
    )


@router.get("/rooms/{room_id}")
def get_room_inventory(
    room_id: int,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    return room_inventory_service.get_room_inventory_details(db, room)


@router.get("/rooms/{room_id}/history")
def get_room_inventory_history(
    room_id: int,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    return room_inventory_service.list_inventory_history(db, admin.hostel_id, room_id=room.id)


@router.post("/rooms/{room_id}/items")
def upsert_room_inventory_item(
    room_id: int,
    payload: RoomInventoryUpsertRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    item = room_inventory_service.upsert_room_inventory_item(
        db,
        room=room,
        admin_id=admin.id,
        admin_label=admin.username,
        requirement_id=payload.requirement_id,
        item_name=payload.item_name,
        category=payload.category,
        unit=payload.unit,
        quantity=payload.quantity,
        condition=payload.condition,
        remarks=payload.remarks,
        mode=payload.mode,
    )
    return {
        "id": item.id,
        "room_id": room.id,
        "requirement_id": item.requirement_id,
        "item_name": item.requirement.name if item.requirement else payload.item_name,
        "quantity": item.quantity,
        "condition": item.condition,
        "remarks": item.remarks,
    }


@router.patch("/rooms/{room_id}/items/{item_id}")
def patch_room_inventory_item(
    room_id: int,
    item_id: int,
    payload: RoomInventoryPatchRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    item = (
        db.query(RoomRequirementItem)
        .filter(RoomRequirementItem.id == item_id, RoomRequirementItem.room_id == room.id)
        .first()
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inventory item not found in this room")
    require_hostel_match(item.hostel_id, admin.hostel_id)
    return room_inventory_service.patch_room_inventory_item(
        db,
        room=room,
        item=item,
        admin_id=admin.id,
        admin_label=admin.username,
        quantity=payload.quantity,
        condition=payload.condition,
        remarks=payload.remarks,
        move_quantity=payload.move_quantity,
    )


@router.delete("/rooms/{room_id}/item/{item_id}")
def delete_room_inventory_item_by_id(
    room_id: int,
    item_id: int,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    item = (
        db.query(RoomRequirementItem)
        .filter(RoomRequirementItem.id == item_id, RoomRequirementItem.room_id == room.id)
        .first()
    )
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inventory item not found in this room")
    require_hostel_match(item.hostel_id, admin.hostel_id)
    room_inventory_service.remove_room_inventory_item_by_id(
        db, room=room, item=item, admin_id=admin.id, admin_label=admin.username
    )
    return {"success": True}


# Backward-compatible endpoints retained for existing integrations & tests
@router.put("/rooms/{room_id}/items")
def set_room_item(
    room_id: int,
    payload: RoomRequirementItemRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    requirement = next(
        (r for r in room_inventory_service.list_requirements(db, admin.hostel_id) if r.id == payload.requirement_id),
        None,
    )
    if requirement is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Requirement not found")

    item = room_inventory_service.set_room_item(
        db, room, requirement, quantity=payload.quantity, condition=payload.condition, remarks=payload.remarks,
    )
    room_inventory_service.record_inventory_audit(
        db,
        hostel_id=admin.hostel_id,
        admin_id=admin.id,
        admin_label=admin.username,
        action="ROOM_INVENTORY_UPDATED",
        room=room,
        item_name=requirement.name,
        previous_quantity=0,
        updated_quantity=payload.quantity,
        previous_condition=None,
        updated_condition=payload.condition if payload.quantity > 0 else None,
        remarks=payload.remarks,
        commit=True,
    )
    return {
        "id": item.id if item else None,
        "room_id": room.id,
        "requirement": requirement.name,
        "quantity": payload.quantity,
        "condition": item.condition if item else payload.condition,
    }


@router.delete("/rooms/{room_id}/items/{requirement_id}")
def delete_room_item(
    room_id: int,
    requirement_id: int,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    room = room_service.get_room_or_404(db, admin.hostel_id, room_id)
    requirement = next(
        (r for r in room_inventory_service.list_requirements(db, admin.hostel_id) if r.id == requirement_id),
        None,
    )
    if requirement is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Requirement not found")
    room_inventory_service.delete_room_item(db, room, requirement)
    room_inventory_service.record_inventory_audit(
        db,
        hostel_id=admin.hostel_id,
        admin_id=admin.id,
        admin_label=admin.username,
        action="ROOM_ITEM_DELETED",
        room=room,
        item_name=requirement.name,
        previous_quantity=0,
        updated_quantity=0,
        previous_condition=None,
        updated_condition=None,
        remarks="Removed via requirement endpoint",
        commit=True,
    )
    return {"success": True}
