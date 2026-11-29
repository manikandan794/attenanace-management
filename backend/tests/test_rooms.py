import threading

from app.models import Hostel, Student
from app.services import room_service


def _boys_hostel_id(db_session):
    return db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id


def _admin_token(client, hostel_code="BOYS"):
    pw = "Boys123" if hostel_code == "BOYS" else "Girls123"
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code, "username": "admin", "password": pw,
    })
    return r.json()["access_token"]


def _headers(client, hostel_code="BOYS"):
    return {"Authorization": f"Bearer {_admin_token(client, hostel_code)}"}


def _make_student(db_session, hostel_id, student_id):
    student = Student(hostel_id=hostel_id, register_number=student_id, name=f"Room Test {student_id}", active=True)
    db_session.add(student)
    db_session.commit()
    db_session.refresh(student)
    return student


# --- Status computation ---

def test_room_status_available_when_empty(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="TEST-A", capacity=6)
    data = room_service.room_to_dict(db_session, room)
    assert data["room_status"] == "AVAILABLE"
    assert data["occupied_count"] == 0
    assert data["available_count"] == 6


def test_room_status_partially_filled(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="TEST-B", capacity=6)
    student = _make_student(db_session, hostel_id, "ROOMTEST-B1")
    room_service.assign_student_to_room(db_session, student, room)

    data = room_service.room_to_dict(db_session, room)
    assert data["room_status"] == "PARTIALLY_FILLED"
    assert data["occupied_count"] == 1
    assert data["available_count"] == 5


def test_room_status_full(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="TEST-C", capacity=2)
    room_service.assign_student_to_room(db_session, _make_student(db_session, hostel_id, "ROOMTEST-C1"), room)
    room_service.assign_student_to_room(db_session, _make_student(db_session, hostel_id, "ROOMTEST-C2"), room)

    data = room_service.room_to_dict(db_session, room)
    assert data["room_status"] == "FULL"
    assert data["available_count"] == 0


def test_room_status_staff_room(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="111", capacity=6, staff_room=True)
    data = room_service.room_to_dict(db_session, room)
    assert data["room_status"] == "STAFF_ROOM"
    assert data["allocation_enabled"] is False


# --- Assignment rules ---

def test_cannot_assign_student_to_full_room(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="TEST-D", capacity=1)
    room_service.assign_student_to_room(db_session, _make_student(db_session, hostel_id, "ROOMTEST-D1"), room)

    from fastapi import HTTPException
    import pytest
    with pytest.raises(HTTPException) as exc_info:
        room_service.assign_student_to_room(db_session, _make_student(db_session, hostel_id, "ROOMTEST-D2"), room)
    assert exc_info.value.detail["code"] == "ROOM_FULL"


def test_cannot_assign_student_to_staff_room(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="TEST-E-STAFF", capacity=6, staff_room=True)
    student = _make_student(db_session, hostel_id, "ROOMTEST-E1")

    from fastapi import HTTPException
    import pytest
    with pytest.raises(HTTPException) as exc_info:
        room_service.assign_student_to_room(db_session, student, room)
    assert exc_info.value.detail["code"] == "ALLOCATION_DISABLED"


def test_cannot_assign_to_inactive_room(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="TEST-F", capacity=6)
    room_service.update_room(db_session, room, active=False)
    student = _make_student(db_session, hostel_id, "ROOMTEST-F1")

    from fastapi import HTTPException
    import pytest
    with pytest.raises(HTTPException) as exc_info:
        room_service.assign_student_to_room(db_session, student, room)
    assert exc_info.value.detail["code"] == "ROOM_INACTIVE"


def test_concurrent_assignment_never_exceeds_capacity(db_session):
    """Section 65: two near-simultaneous assignments to the last open bed -
    exactly one must succeed."""
    hostel_id = _boys_hostel_id(db_session)
    room = room_service.create_room(db_session, hostel_id, room_number="TEST-CONCURRENT", capacity=1)
    student_a = _make_student(db_session, hostel_id, "CONC-A")
    student_b = _make_student(db_session, hostel_id, "CONC-B")

    from app.database import SessionLocal
    results = {}

    def attempt(name, student_id):
        session = SessionLocal()
        try:
            local_student = session.query(Student).filter(Student.id == student_id).first()
            local_room = session.query(room_service.Room).filter(room_service.Room.id == room.id).first()
            room_service.assign_student_to_room(session, local_student, local_room)
            session.commit()
            results[name] = "success"
        except Exception:
            session.rollback()
            results[name] = "failed"
        finally:
            session.close()

    t1 = threading.Thread(target=attempt, args=("a", student_a.id))
    t2 = threading.Thread(target=attempt, args=("b", student_b.id))
    t1.start(); t2.start()
    t1.join(); t2.join()

    outcomes = list(results.values())
    assert outcomes.count("success") == 1
    assert outcomes.count("failed") == 1
    final_occupied = room_service.occupied_count(db_session, room)
    assert final_occupied == 1  # never over capacity


# --- Dynamic room creation (section 12) ---

def test_dynamically_created_room_appears_in_list_api(client):
    headers = _headers(client)
    r = client.post("/api/v1/rooms", json={"room_number": "321", "capacity": 6}, headers=headers)
    assert r.status_code == 201

    listing = client.get("/api/v1/rooms", headers=headers)
    numbers = [room["room_number"] for room in listing.json()]
    assert "321" in numbers


def test_duplicate_room_number_rejected(client):
    headers = _headers(client)
    client.post("/api/v1/rooms", json={"room_number": "DUPTEST", "capacity": 6}, headers=headers)
    r = client.post("/api/v1/rooms", json={"room_number": "DUPTEST", "capacity": 6}, headers=headers)
    assert r.status_code == 409


# --- Room details / transfer / cross-hostel isolation ---

def test_room_details_includes_occupants_and_inventory(client, db_session):
    headers = _headers(client)
    hostel_id = _boys_hostel_id(db_session)

    room = room_service.create_room(db_session, hostel_id, room_number="DETAILTEST", capacity=6)
    student = _make_student(db_session, hostel_id, "DETAIL-1")
    room_service.assign_student_to_room(db_session, student, room)

    r = client.get(f"/api/v1/rooms/{room.id}", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["occupied_count"] == 1
    assert any(o["register_number"] == "DETAIL-1" for o in body["occupants"])
    assert "inventory" in body
    assert "transfer_history" in body


def test_room_transfer_preserves_history(db_session):
    hostel_id = _boys_hostel_id(db_session)
    room_a = room_service.create_room(db_session, hostel_id, room_number="TRANSFER-A", capacity=6)
    room_b = room_service.create_room(db_session, hostel_id, room_number="TRANSFER-B", capacity=6)
    student = _make_student(db_session, hostel_id, "TRANSFER-S1")

    room_service.assign_student_to_room(db_session, student, room_a)
    transfer = room_service.transfer_student(db_session, student, room_b, reason="Room change request")

    db_session.refresh(student)
    assert student.room_id == room_b.id
    assert transfer.from_room_id == room_a.id
    assert transfer.to_room_id == room_b.id

    details_a = room_service.room_details(db_session, room_a)
    assert any(h["to_room_id"] == room_b.id for h in details_a["transfer_history"])


def test_boys_admin_cannot_view_girls_room(client, db_session):
    girls_hostel = db_session.query(Hostel).filter(Hostel.hostel_code == "GIRLS").first()
    girls_room = room_service.create_room(db_session, girls_hostel.id, room_number="GIRLS-ISOL-1", capacity=6)

    boys_headers = _headers(client, "BOYS")
    r = client.get(f"/api/v1/rooms/{girls_room.id}", headers=boys_headers)
    assert r.status_code == 404


# --- Inventory ---

def test_room_requirement_and_item_flow(client):
    headers = _headers(client)
    r = client.post("/api/v1/room-requirements", json={"name": "Water Heater", "category": "Electrical"},
                     headers=headers)
    assert r.status_code == 200
    requirement_id = r.json()["id"]

    create_room = client.post("/api/v1/rooms", json={"room_number": "INV-ROOM-1", "capacity": 6}, headers=headers)
    room_id = create_room.json()["room_id"]

    r2 = client.put(f"/api/v1/room-requirements/rooms/{room_id}/items",
                     json={"requirement_id": requirement_id, "quantity": 1, "condition": "Working"},
                     headers=headers)
    assert r2.status_code == 200
    assert r2.json()["requirement"] == "Water Heater"

    details = client.get(f"/api/v1/rooms/{room_id}", headers=headers)
    assert any(item["requirement"] == "Water Heater" for item in details.json()["inventory"])


def test_duplicate_requirement_name_rejected(client):
    headers = _headers(client)
    client.post("/api/v1/room-requirements", json={"name": "Study Lamp"}, headers=headers)
    r = client.post("/api/v1/room-requirements", json={"name": "Study Lamp"}, headers=headers)
    assert r.status_code == 409
