import json
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models import (
    AuditLog,
    MaintenanceRequest,
    Room,
    RoomRequirement,
    RoomRequirementItem,
    Student,
)
from app.models.room_inventory import CONDITION_CHOICES
from app.services.audit_service import log_action

_CANONICAL_CONDITIONS = {c.lower(): c for c in CONDITION_CHOICES}


def normalize_item_name(name: Optional[str]) -> str:
    return " ".join((name or "").strip().split())


def normalize_condition(condition: Optional[str]) -> str:
    cleaned = " ".join((condition or "Working").strip().split())
    canonical = _CANONICAL_CONDITIONS.get(cleaned.lower())
    if not canonical:
        allowed = ", ".join(CONDITION_CHOICES)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_CONDITION", "message": f"Invalid condition '{condition}'. Allowed: {allowed}."},
        )
    return canonical


def classify_condition(condition: str) -> str:
    c = (condition or "").strip().lower()
    if c in ("working", "new", "replaced"):
        return "working"
    if c in ("under repair", "needs repair"):
        return "under_repair"
    return "damaged"  # Damaged, Not Working, Missing


def _classify_item_bucket(item_name: str) -> str:
    n = (item_name or "").strip().lower()
    if "fan" in n:
        return "fan"
    if "light" in n or "bulb" in n or "lamp" in n:
        return "light"
    if "cot" in n or "bunk" in n or ("bed" in n and "bedsheet" not in n):
        return "cot"
    if "bench" in n:
        return "bench"
    return "other"


def record_inventory_audit(
    db: Session,
    *,
    hostel_id: int,
    admin_id: int,
    admin_label: str,
    action: str,
    room: Room,
    item_name: str,
    previous_quantity: int,
    updated_quantity: int,
    previous_condition: Optional[str],
    updated_condition: Optional[str],
    remarks: Optional[str] = None,
    commit: bool = False,
) -> None:
    payload = {
        "room_number": room.room_number,
        "item_name": item_name,
        "previous_quantity": int(previous_quantity),
        "updated_quantity": int(updated_quantity),
        "previous_condition": previous_condition,
        "updated_condition": updated_condition,
        "remarks": remarks,
    }
    prev_label = previous_condition or "-"
    upd_label = updated_condition or "Removed"
    human = f"Room {room.room_number} · {item_name}: {previous_quantity} ({prev_label}) -> {updated_quantity} ({upd_label})"
    log_action(
        db,
        hostel_id=hostel_id,
        actor_type="ADMIN",
        actor_id=admin_id,
        actor_label=admin_label,
        action=action,
        module="room-inventory",
        target_type="room",
        target_id=room.id,
        summary=f"{human} || {json.dumps(payload)}",
        commit=commit,
    )


def _safe_delete_item(db: Session, item: RoomRequirementItem) -> None:
    db.query(MaintenanceRequest).filter(
        MaintenanceRequest.requirement_item_id == item.id
    ).update({MaintenanceRequest.requirement_item_id: None}, synchronize_session=False)
    db.delete(item)


def list_requirements(db: Session, hostel_id: int) -> list:
    return (
        db.query(RoomRequirement)
        .filter(RoomRequirement.hostel_id == hostel_id)
        .order_by(RoomRequirement.name)
        .all()
    )


def create_requirement(
    db: Session,
    hostel_id: int,
    *,
    name: str,
    category: Optional[str] = None,
    unit: Optional[str] = None,
    default_quantity: int = 1,
    description: Optional[str] = None,
) -> RoomRequirement:
    clean_name = normalize_item_name(name)
    if not clean_name:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_NAME", "message": "Item name cannot be empty."},
        )
    if default_quantity < 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_QUANTITY", "message": "Default quantity cannot be negative."},
        )

    existing = (
        db.query(RoomRequirement)
        .filter(
            RoomRequirement.hostel_id == hostel_id,
            func.lower(RoomRequirement.name) == clean_name.lower(),
        )
        .first()
    )
    if existing:
        if not existing.active:
            existing.active = True
            existing.name = clean_name
            if category is not None:
                existing.category = category
            if unit is not None:
                existing.unit = unit
            existing.default_quantity = default_quantity
            if description is not None:
                existing.description = description
            db.commit()
            db.refresh(existing)
            return existing
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"code": "REQUIREMENT_EXISTS", "message": f"Requirement '{existing.name}' already exists."},
        )

    req = RoomRequirement(
        hostel_id=hostel_id,
        name=clean_name,
        category=category.strip() if category else None,
        unit=unit.strip() if unit else None,
        default_quantity=default_quantity,
        description=description,
        active=True,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


def get_or_create_requirement(
    db: Session,
    hostel_id: int,
    *,
    requirement_id: Optional[int] = None,
    item_name: Optional[str] = None,
    category: Optional[str] = None,
    unit: Optional[str] = None,
) -> RoomRequirement:
    if requirement_id is not None:
        req = (
            db.query(RoomRequirement)
            .filter(RoomRequirement.id == requirement_id, RoomRequirement.hostel_id == hostel_id)
            .first()
        )
        if not req:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Inventory item type not found")
        if not req.active:
            req.active = True
            db.flush()
        return req

    clean_name = normalize_item_name(item_name)
    if not clean_name:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "ITEM_NAME_REQUIRED", "message": "Provide an item name or select an equipment type."},
        )

    existing = (
        db.query(RoomRequirement)
        .filter(
            RoomRequirement.hostel_id == hostel_id,
            func.lower(RoomRequirement.name) == clean_name.lower(),
        )
        .first()
    )
    if existing:
        if not existing.active:
            existing.active = True
            db.flush()
        return existing

    req = RoomRequirement(
        hostel_id=hostel_id,
        name=clean_name,
        category=(category or "Custom").strip(),
        unit=unit.strip() if unit else None,
        default_quantity=1,
        active=True,
    )
    db.add(req)
    db.flush()
    return req


def set_room_item(
    db: Session,
    room: Room,
    requirement: RoomRequirement,
    *,
    quantity: int,
    condition: str = "Working",
    remarks: Optional[str] = None,
) -> Optional[RoomRequirementItem]:
    if quantity < 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_QUANTITY", "message": "Quantity cannot be negative."},
        )
    norm_cond = normalize_condition(condition)
    item = (
        db.query(RoomRequirementItem)
        .filter(
            RoomRequirementItem.room_id == room.id,
            RoomRequirementItem.requirement_id == requirement.id,
            RoomRequirementItem.condition == norm_cond,
        )
        .first()
    )
    if quantity == 0:
        if item:
            _safe_delete_item(db, item)
            db.commit()
        return item

    if not item:
        item = RoomRequirementItem(
            hostel_id=room.hostel_id,
            room_id=room.id,
            requirement_id=requirement.id,
            condition=norm_cond,
        )
        db.add(item)
    item.quantity = int(quantity)
    item.condition = norm_cond
    item.remarks = remarks
    db.commit()
    db.refresh(item)
    return item


def upsert_room_inventory_item(
    db: Session,
    *,
    room: Room,
    admin_id: int,
    admin_label: str,
    requirement_id: Optional[int] = None,
    item_name: Optional[str] = None,
    category: Optional[str] = None,
    unit: Optional[str] = None,
    quantity: int,
    condition: str = "Working",
    remarks: Optional[str] = None,
    mode: str = "add",
) -> RoomRequirementItem:
    if quantity < 0 or (mode == "add" and quantity <= 0):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_QUANTITY", "message": "Quantity must be greater than zero when adding inventory."},
        )
    norm_cond = normalize_condition(condition)
    req = get_or_create_requirement(
        db,
        room.hostel_id,
        requirement_id=requirement_id,
        item_name=item_name,
        category=category,
        unit=unit,
    )
    item = (
        db.query(RoomRequirementItem)
        .filter(
            RoomRequirementItem.room_id == room.id,
            RoomRequirementItem.requirement_id == req.id,
            RoomRequirementItem.condition == norm_cond,
        )
        .first()
    )

    prev_qty = item.quantity if item else 0
    prev_cond = item.condition if item else None

    if not item:
        item = RoomRequirementItem(
            hostel_id=room.hostel_id,
            room_id=room.id,
            requirement_id=req.id,
            quantity=int(quantity),
            condition=norm_cond,
            remarks=remarks,
        )
        db.add(item)
        action = "ROOM_INVENTORY_ADDED"
    else:
        item.quantity = (prev_qty + int(quantity)) if mode == "add" else int(quantity)
        if remarks is not None:
            item.remarks = remarks
        action = "ROOM_INVENTORY_UPDATED"

    db.flush()
    record_inventory_audit(
        db,
        hostel_id=room.hostel_id,
        admin_id=admin_id,
        admin_label=admin_label,
        action=action,
        room=room,
        item_name=req.name,
        previous_quantity=prev_qty,
        updated_quantity=item.quantity,
        previous_condition=prev_cond,
        updated_condition=item.condition,
        remarks=item.remarks,
        commit=False,
    )
    db.commit()
    db.refresh(item)
    return item


def patch_room_inventory_item(
    db: Session,
    *,
    room: Room,
    item: RoomRequirementItem,
    admin_id: int,
    admin_label: str,
    quantity: Optional[int] = None,
    condition: Optional[str] = None,
    remarks: Optional[str] = None,
    move_quantity: Optional[int] = None,
) -> dict:
    req = item.requirement
    item_name = req.name if req else "Item"
    prev_qty = int(item.quantity)
    prev_cond = item.condition

    # Partial condition transfer: move `move_quantity` from current condition to target `condition`
    if move_quantity is not None:
        if condition is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"code": "CONDITION_REQUIRED", "message": "Select a target condition when splitting stock."},
            )
        target_cond = normalize_condition(condition)
        if move_quantity <= 0 or move_quantity > prev_qty:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"code": "INVALID_SPLIT_QUANTITY", "message": f"Quantity to move must be between 1 and {prev_qty}."},
            )
        if target_cond == prev_cond:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"code": "SAME_CONDITION", "message": f"Item is already marked as '{target_cond}'."},
            )

        remaining = prev_qty - int(move_quantity)
        if remaining == 0:
            _safe_delete_item(db, item)
        else:
            item.quantity = remaining

        target_row = (
            db.query(RoomRequirementItem)
            .filter(
                RoomRequirementItem.room_id == room.id,
                RoomRequirementItem.requirement_id == item.requirement_id,
                RoomRequirementItem.condition == target_cond,
            )
            .first()
        )
        target_prev = target_row.quantity if target_row else 0
        if not target_row:
            target_row = RoomRequirementItem(
                hostel_id=room.hostel_id,
                room_id=room.id,
                requirement_id=item.requirement_id,
                quantity=int(move_quantity),
                condition=target_cond,
                remarks=remarks if remarks is not None else item.remarks,
            )
            db.add(target_row)
        else:
            target_row.quantity = target_prev + int(move_quantity)
            if remarks is not None:
                target_row.remarks = remarks

        db.flush()
        record_inventory_audit(
            db,
            hostel_id=room.hostel_id,
            admin_id=admin_id,
            admin_label=admin_label,
            action="ROOM_INVENTORY_CONDITION_SPLIT",
            room=room,
            item_name=item_name,
            previous_quantity=prev_qty,
            updated_quantity=remaining,
            previous_condition=prev_cond,
            updated_condition=prev_cond if remaining > 0 else target_cond,
            remarks=remarks or f"Moved {move_quantity} unit(s) to {target_cond}",
            commit=False,
        )
        record_inventory_audit(
            db,
            hostel_id=room.hostel_id,
            admin_id=admin_id,
            admin_label=admin_label,
            action="ROOM_INVENTORY_UPDATED",
            room=room,
            item_name=item_name,
            previous_quantity=target_prev,
            updated_quantity=target_row.quantity,
            previous_condition=target_cond if target_prev > 0 else prev_cond,
            updated_condition=target_cond,
            remarks=target_row.remarks,
            commit=False,
        )
        db.commit()
        return {"split": True, "item_name": item_name, "moved": int(move_quantity), "to_condition": target_cond}

    # Direct edit mode (quantity, condition, remarks)
    new_qty = prev_qty if quantity is None else int(quantity)
    if new_qty < 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_QUANTITY", "message": "Quantity cannot be negative."},
        )
    new_cond = prev_cond if condition is None else normalize_condition(condition)
    new_remarks = item.remarks if remarks is None else remarks

    if new_qty == 0:
        _safe_delete_item(db, item)
        record_inventory_audit(
            db,
            hostel_id=room.hostel_id,
            admin_id=admin_id,
            admin_label=admin_label,
            action="ROOM_INVENTORY_REMOVED",
            room=room,
            item_name=item_name,
            previous_quantity=prev_qty,
            updated_quantity=0,
            previous_condition=prev_cond,
            updated_condition=None,
            remarks=new_remarks,
            commit=False,
        )
        db.commit()
        return {"removed": True, "item_name": item_name}

    if new_cond != prev_cond:
        collision = (
            db.query(RoomRequirementItem)
            .filter(
                RoomRequirementItem.room_id == room.id,
                RoomRequirementItem.requirement_id == item.requirement_id,
                RoomRequirementItem.condition == new_cond,
                RoomRequirementItem.id != item.id,
            )
            .first()
        )
        if collision:
            collision.quantity += new_qty
            if remarks is not None:
                collision.remarks = new_remarks
            _safe_delete_item(db, item)
            record_inventory_audit(
                db,
                hostel_id=room.hostel_id,
                admin_id=admin_id,
                admin_label=admin_label,
                action="ROOM_INVENTORY_UPDATED",
                room=room,
                item_name=item_name,
                previous_quantity=prev_qty,
                updated_quantity=collision.quantity,
                previous_condition=prev_cond,
                updated_condition=new_cond,
                remarks=new_remarks,
                commit=False,
            )
            db.commit()
            return {"merged": True, "id": collision.id, "item_name": item_name, "quantity": collision.quantity, "condition": new_cond}

    item.quantity = new_qty
    item.condition = new_cond
    item.remarks = new_remarks
    record_inventory_audit(
        db,
        hostel_id=room.hostel_id,
        admin_id=admin_id,
        admin_label=admin_label,
        action="ROOM_INVENTORY_UPDATED",
        room=room,
        item_name=item_name,
        previous_quantity=prev_qty,
        updated_quantity=new_qty,
        previous_condition=prev_cond,
        updated_condition=new_cond,
        remarks=new_remarks,
        commit=False,
    )
    db.commit()
    db.refresh(item)
    return {"id": item.id, "item_name": item_name, "quantity": item.quantity, "condition": item.condition, "remarks": item.remarks}


def remove_room_inventory_item_by_id(
    db: Session,
    *,
    room: Room,
    item: RoomRequirementItem,
    admin_id: int,
    admin_label: str,
) -> None:
    item_name = item.requirement.name if item.requirement else "Item"
    prev_qty = int(item.quantity)
    prev_cond = item.condition
    prev_remarks = item.remarks
    _safe_delete_item(db, item)
    record_inventory_audit(
        db,
        hostel_id=room.hostel_id,
        admin_id=admin_id,
        admin_label=admin_label,
        action="ROOM_INVENTORY_REMOVED",
        room=room,
        item_name=item_name,
        previous_quantity=prev_qty,
        updated_quantity=0,
        previous_condition=prev_cond,
        updated_condition=None,
        remarks=prev_remarks,
        commit=False,
    )
    db.commit()


def bulk_apply_inventory(
    db: Session,
    *,
    hostel_id: int,
    admin_id: int,
    admin_label: str,
    room_ids: list[int],
    entries: list[dict],
    mode: str = "add",
) -> dict:
    if mode not in ("add", "replace"):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"code": "INVALID_MODE", "message": "Bulk mode must be 'add' or 'replace'."},
        )

    rooms = (
        db.query(Room)
        .filter(Room.hostel_id == hostel_id, Room.id.in_(room_ids))
        .all()
    )
    found_ids = {r.id for r in rooms}
    missing = [rid for rid in room_ids if rid not in found_ids]
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "One or more rooms were not found in this hostel.")

    resolved_entries = []
    for ent in entries:
        qty = int(ent["quantity"])
        if qty <= 0:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"code": "INVALID_QUANTITY", "message": "Every bulk inventory item quantity must be at least 1."},
            )
        norm_cond = normalize_condition(ent.get("condition", "Working"))
        req = get_or_create_requirement(
            db,
            hostel_id,
            requirement_id=ent.get("requirement_id"),
            item_name=ent.get("item_name"),
            category=ent.get("category"),
        )
        resolved_entries.append((req, qty, norm_cond, ent.get("remarks")))

    updated_count = 0
    for room in rooms:
        if mode == "replace":
            existing_rows = (
                db.query(RoomRequirementItem)
                .options(joinedload(RoomRequirementItem.requirement))
                .filter(RoomRequirementItem.room_id == room.id)
                .all()
            )
            for ex in existing_rows:
                ex_name = ex.requirement.name if ex.requirement else "Item"
                ex_qty = int(ex.quantity)
                ex_cond = ex.condition
                _safe_delete_item(db, ex)
                record_inventory_audit(
                    db,
                    hostel_id=hostel_id,
                    admin_id=admin_id,
                    admin_label=admin_label,
                    action="ROOM_INVENTORY_REPLACED",
                    room=room,
                    item_name=ex_name,
                    previous_quantity=ex_qty,
                    updated_quantity=0,
                    previous_condition=ex_cond,
                    updated_condition=None,
                    remarks="Cleared during bulk template replace",
                    commit=False,
                )
            db.flush()

        for req, qty, norm_cond, remarks in resolved_entries:
            row = (
                db.query(RoomRequirementItem)
                .filter(
                    RoomRequirementItem.room_id == room.id,
                    RoomRequirementItem.requirement_id == req.id,
                    RoomRequirementItem.condition == norm_cond,
                )
                .first()
            )
            prev_qty = row.quantity if row else 0
            prev_cond = row.condition if row else None
            if not row:
                row = RoomRequirementItem(
                    hostel_id=hostel_id,
                    room_id=room.id,
                    requirement_id=req.id,
                    quantity=qty,
                    condition=norm_cond,
                    remarks=remarks,
                )
                db.add(row)
            else:
                row.quantity = (prev_qty + qty) if mode == "add" else qty
                if remarks is not None:
                    row.remarks = remarks
            record_inventory_audit(
                db,
                hostel_id=hostel_id,
                admin_id=admin_id,
                admin_label=admin_label,
                action="ROOM_INVENTORY_BULK_UPDATED",
                room=room,
                item_name=req.name,
                previous_quantity=prev_qty,
                updated_quantity=row.quantity,
                previous_condition=prev_cond,
                updated_condition=norm_cond,
                remarks=remarks or f"Bulk {mode}",
                commit=False,
            )
            updated_count += 1

    db.commit()
    return {"rooms_updated": len(rooms), "entries_applied": updated_count, "mode": mode}


def get_inventory_dashboard(db: Session, hostel_id: int) -> dict:
    rooms = db.query(Room).filter(Room.hostel_id == hostel_id).order_by(Room.room_number).all()
    room_ids = [r.id for r in rooms]

    occ_map: dict[int, int] = {}
    items: list[RoomRequirementItem] = []
    if room_ids:
        occ_rows = (
            db.query(Student.room_id, func.count(Student.id))
            .filter(
                Student.hostel_id == hostel_id,
                Student.active == True,  # noqa: E712
                Student.room_id.isnot(None),
            )
            .group_by(Student.room_id)
            .all()
        )
        occ_map = {int(rid): int(cnt) for rid, cnt in occ_rows if rid is not None}

        items = (
            db.query(RoomRequirementItem)
            .options(joinedload(RoomRequirementItem.requirement))
            .filter(RoomRequirementItem.hostel_id == hostel_id)
            .all()
        )

    per_room: dict[int, dict] = {
        r.id: {
            "total_quantity": 0,
            "working_quantity": 0,
            "damaged_quantity": 0,
            "under_repair_quantity": 0,
            "fan_quantity": 0,
            "light_quantity": 0,
            "cot_quantity": 0,
            "bench_quantity": 0,
            "other_quantity": 0,
            "item_count": 0,
        }
        for r in rooms
    }

    total_qty = 0
    working_qty = 0
    damaged_qty = 0
    under_repair_qty = 0

    for it in items:
        agg = per_room.get(it.room_id)
        if not agg:
            continue
        q = max(0, int(it.quantity or 0))
        cond_bucket = classify_condition(it.condition)
        item_name = it.requirement.name if it.requirement else ""
        item_bucket = _classify_item_bucket(item_name)

        agg["total_quantity"] += q
        agg[f"{cond_bucket}_quantity"] += q
        agg[f"{item_bucket}_quantity"] += q
        agg["item_count"] += 1

        total_qty += q
        if cond_bucket == "working":
            working_qty += q
        elif cond_bucket == "damaged":
            damaged_qty += q
        else:
            under_repair_qty += q

    room_cards = []
    for r in rooms:
        agg = per_room[r.id]
        occ = occ_map.get(r.id, 0)
        status_str = "STAFF_ROOM" if r.staff_room else ("AVAILABLE" if occ == 0 else ("PARTIALLY_FILLED" if occ < r.capacity else "FULL"))
        room_cards.append({
            "room_id": r.id,
            "room_number": r.room_number,
            "floor": r.floor,
            "block": r.block,
            "room_type": r.room_type,
            "capacity": r.capacity,
            "occupied_count": occ,
            "staff_room": r.staff_room,
            "active": r.active,
            "room_status": status_str,
            **agg,
        })

    return {
        "summary": {
            "total_rooms": len(rooms),
            "total_quantity": total_qty,
            "working_quantity": working_qty,
            "damaged_quantity": damaged_qty,
            "under_repair_quantity": under_repair_qty,
        },
        "rooms": room_cards,
    }


def _parse_history_row(a: AuditLog) -> dict:
    raw = a.summary or ""
    meta: dict = {}
    display_summary = raw
    if " || " in raw:
        human_part, json_part = raw.split(" || ", 1)
        display_summary = human_part
        try:
            meta = json.loads(json_part)
        except Exception:
            meta = {}
    return {
        "id": a.id,
        "room_id": a.target_id,
        "room_number": meta.get("room_number"),
        "item_name": meta.get("item_name") or display_summary,
        "previous_quantity": meta.get("previous_quantity"),
        "updated_quantity": meta.get("updated_quantity"),
        "previous_condition": meta.get("previous_condition"),
        "updated_condition": meta.get("updated_condition"),
        "remarks": meta.get("remarks"),
        "admin": a.actor_label,
        "action": a.action,
        "summary": display_summary,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def list_inventory_history(db: Session, hostel_id: int, room_id: Optional[int] = None, limit: int = 150) -> list[dict]:
    query = db.query(AuditLog).filter(
        AuditLog.hostel_id == hostel_id,
        AuditLog.module == "room-inventory",
    )
    if room_id is not None:
        query = query.filter(AuditLog.target_type == "room", AuditLog.target_id == room_id)
    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(min(limit, 500)).all()
    return [_parse_history_row(r) for r in rows]


def get_room_inventory_details(db: Session, room: Room) -> dict:
    items = (
        db.query(RoomRequirementItem)
        .options(joinedload(RoomRequirementItem.requirement))
        .filter(RoomRequirementItem.room_id == room.id, RoomRequirementItem.hostel_id == room.hostel_id)
        .all()
    )
    items.sort(key=lambda it: ((it.requirement.name.lower() if it.requirement else ""), it.condition.lower()))

    total_qty = 0
    working_qty = 0
    damaged_qty = 0
    under_repair_qty = 0

    item_rows = []
    for it in items:
        q = max(0, int(it.quantity or 0))
        bucket = classify_condition(it.condition)
        total_qty += q
        if bucket == "working":
            working_qty += q
        elif bucket == "damaged":
            damaged_qty += q
        else:
            under_repair_qty += q
        item_rows.append({
            "id": it.id,
            "requirement_id": it.requirement_id,
            "item_name": it.requirement.name if it.requirement else "Item",
            "category": it.requirement.category if it.requirement else None,
            "unit": it.requirement.unit if it.requirement else None,
            "quantity": q,
            "condition": it.condition,
            "condition_bucket": bucket,
            "remarks": it.remarks,
            "updated_at": it.updated_at.isoformat() if it.updated_at else None,
            "created_at": it.created_at.isoformat() if it.created_at else None,
        })

    history = list_inventory_history(db, room.hostel_id, room_id=room.id, limit=100)
    return {
        "room_id": room.id,
        "room_number": room.room_number,
        "floor": room.floor,
        "block": room.block,
        "room_type": room.room_type,
        "capacity": room.capacity,
        "staff_room": room.staff_room,
        "summary": {
            "total_quantity": total_qty,
            "working_quantity": working_qty,
            "damaged_quantity": damaged_qty,
            "under_repair_quantity": under_repair_qty,
        },
        "items": item_rows,
        "history": history,
    }


def update_requirement(
    db: Session,
    requirement: RoomRequirement,
    *,
    name: Optional[str] = None,
    category: Optional[str] = None,
    unit: Optional[str] = None,
    default_quantity: Optional[int] = None,
    description: Optional[str] = None,
    active: Optional[bool] = None,
) -> RoomRequirement:
    if name is not None:
        clean_name = normalize_item_name(name)
        if not clean_name:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"code": "INVALID_NAME", "message": "Item name cannot be empty."},
            )
        existing = (
            db.query(RoomRequirement)
            .filter(
                RoomRequirement.hostel_id == requirement.hostel_id,
                func.lower(RoomRequirement.name) == clean_name.lower(),
                RoomRequirement.id != requirement.id,
            )
            .first()
        )
        if existing:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                {"code": "REQUIREMENT_EXISTS", "message": f"Requirement '{existing.name}' already exists."},
            )
        requirement.name = clean_name
    if category is not None:
        requirement.category = category
    if unit is not None:
        requirement.unit = unit
    if default_quantity is not None:
        if default_quantity < 0:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                {"code": "INVALID_QUANTITY", "message": "Default quantity cannot be negative."},
            )
        requirement.default_quantity = default_quantity
    if description is not None:
        requirement.description = description
    if active is not None:
        requirement.active = active
    db.commit()
    db.refresh(requirement)
    return requirement


def delete_requirement(db: Session, requirement: RoomRequirement) -> None:
    requirement.active = False
    db.commit()


def delete_room_item(db: Session, room: Room, requirement: RoomRequirement) -> None:
    rows = (
        db.query(RoomRequirementItem)
        .filter(
            RoomRequirementItem.room_id == room.id,
            RoomRequirementItem.requirement_id == requirement.id,
        )
        .all()
    )
    for item in rows:
        _safe_delete_item(db, item)
    if rows:
        db.commit()
