from datetime import time as dtime

from app.models import Complaint, ComplaintStatus, Hostel, MessMeal, Student
from app.services import complaint_service, mess_service


def _boys_hostel_id(db_session):
    return db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id


def _admin_headers(client, hostel_code="BOYS"):
    pw = "Boys123" if hostel_code == "BOYS" else "Girls123"
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code, "username": "admin", "password": pw,
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_headers(client, hostel_code, student_id, password=None):
    # Admin-controlled creation (this project update, section 4/7) -
    # replaces the old free self-registration flow. `password` param
    # kept for call-site compatibility but ignored: a temp password is
    # always auto-generated now.
    admin_login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code,
        "username": "admin",
        "password": "Boys123" if hostel_code == "BOYS" else "Girls123",
    })
    admin_hdrs = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    create = client.post("/api/v1/students", json={"register_number": student_id, "name": "Test Student"},
                         headers=admin_hdrs)
    temp_password = create.json()["temporary_password"]
    r = client.post("/api/v1/auth/student/login", json={
        "hostel_code": hostel_code, "register_number": student_id, "password": temp_password,
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_student(db_session, hostel_id, student_id):
    student = Student(hostel_id=hostel_id, register_number=student_id, name=f"Mess Test {student_id}", active=True)
    db_session.add(student)
    db_session.commit()
    db_session.refresh(student)
    return student


# --- Mess ---

def test_get_active_meal_matches_current_time(db_session):
    hostel_id = _boys_hostel_id(db_session)
    meal = MessMeal(hostel_id=hostel_id, name="TestLunch", start_time=dtime(12, 0), end_time=dtime(14, 0), active=True)
    db_session.add(meal)
    db_session.commit()

    from datetime import datetime
    from zoneinfo import ZoneInfo
    noon = datetime(2026, 9, 8, 13, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    found = mess_service.get_active_meal(db_session, hostel_id, now=noon)
    assert found is not None
    assert found.name == "TestLunch"


def test_get_active_meal_returns_none_outside_window(db_session):
    hostel_id = _boys_hostel_id(db_session)
    from datetime import datetime
    from zoneinfo import ZoneInfo
    midnight = datetime(2026, 9, 8, 3, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    found = mess_service.get_active_meal(db_session, hostel_id, now=midnight)
    assert found is None


def test_duplicate_meal_transaction_rejected(db_session):
    hostel_id = _boys_hostel_id(db_session)
    meal = MessMeal(hostel_id=hostel_id, name="TestBreakfast", start_time=dtime(7, 0), end_time=dtime(9, 0), active=True)
    db_session.add(meal)
    db_session.commit()
    student = _make_student(db_session, hostel_id, "MESS001")

    first = mess_service.record_meal_transaction(db_session, student, meal)
    second = mess_service.record_meal_transaction(db_session, student, meal)
    assert first["success"] is True
    assert second["success"] is False
    assert second["event"] == "MESS_ALREADY_USED"


def test_different_meal_types_both_succeed_same_day(db_session):
    hostel_id = _boys_hostel_id(db_session)
    breakfast = MessMeal(hostel_id=hostel_id, name="TB2", start_time=dtime(7, 0), end_time=dtime(9, 0), active=True)
    lunch = MessMeal(hostel_id=hostel_id, name="TL2", start_time=dtime(12, 0), end_time=dtime(14, 0), active=True)
    db_session.add_all([breakfast, lunch])
    db_session.commit()
    student = _make_student(db_session, hostel_id, "MESS002")

    r1 = mess_service.record_meal_transaction(db_session, student, breakfast)
    r2 = mess_service.record_meal_transaction(db_session, student, lunch)
    assert r1["success"] is True
    assert r2["success"] is True


def test_configurable_meal_via_api(client):
    headers = _admin_headers(client)
    r = client.post("/api/v1/mess/meals", json={
        "name": "Midnight Snack", "start_time": "23:00:00", "end_time": "23:59:00",
    }, headers=headers)
    assert r.status_code == 200
    listing = client.get("/api/v1/mess/meals", headers=headers)
    assert any(m["name"] == "Midnight Snack" for m in listing.json())


# --- Complaints ---

def test_student_creates_complaint_and_views_own(client):
    student_headers = _student_headers(client, "BOYS", "COMPTEST01")
    r = client.post("/api/v1/complaints", json={"title": "Fan not working", "description": "Room fan broken"},
                     headers=student_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "OPEN"

    mine = client.get("/api/v1/complaints/me", headers=student_headers)
    assert len(mine.json()) >= 1
    assert mine.json()[0]["title"] == "Fan not working"


def test_admin_sees_and_resolves_complaint(client):
    student_headers = _student_headers(client, "BOYS", "COMPTEST02")
    create = client.post("/api/v1/complaints", json={"title": "Water leakage"}, headers=student_headers)
    complaint_id = create.json()["id"]

    admin_headers = _admin_headers(client, "BOYS")
    listing = client.get("/api/v1/complaints", headers=admin_headers)
    assert any(c["id"] == complaint_id for c in listing.json())

    r = client.patch(f"/api/v1/complaints/{complaint_id}",
                      json={"status": "IN_PROGRESS"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "IN_PROGRESS"

    r2 = client.patch(f"/api/v1/complaints/{complaint_id}",
                       json={"status": "RESOLVED", "admin_response": "Fixed the leak"}, headers=admin_headers)
    assert r2.status_code == 200
    assert r2.json()["status"] == "RESOLVED"
    assert r2.json()["resolved_at"] is not None


def test_complaint_reopen_allowed_after_resolved(client):
    student_headers = _student_headers(client, "BOYS", "COMPTEST03")
    create = client.post("/api/v1/complaints", json={"title": "Light issue"}, headers=student_headers)
    complaint_id = create.json()["id"]

    admin_headers = _admin_headers(client, "BOYS")
    client.patch(f"/api/v1/complaints/{complaint_id}", json={"status": "RESOLVED"}, headers=admin_headers)
    r = client.patch(f"/api/v1/complaints/{complaint_id}", json={"status": "REOPENED"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "REOPENED"


def test_invalid_status_transition_rejected(client):
    student_headers = _student_headers(client, "BOYS", "COMPTEST04")
    create = client.post("/api/v1/complaints", json={"title": "Cleanliness"}, headers=student_headers)
    complaint_id = create.json()["id"]

    admin_headers = _admin_headers(client, "BOYS")
    # OPEN -> REOPENED is not a valid transition
    r = client.patch(f"/api/v1/complaints/{complaint_id}", json={"status": "REOPENED"}, headers=admin_headers)
    assert r.status_code == 400


def test_girls_admin_cannot_see_boys_complaint(client):
    student_headers = _student_headers(client, "BOYS", "COMPTEST05")
    create = client.post("/api/v1/complaints", json={"title": "Isolation check"}, headers=student_headers)
    complaint_id = create.json()["id"]

    girls_headers = _admin_headers(client, "GIRLS")
    r = client.patch(f"/api/v1/complaints/{complaint_id}", json={"status": "IN_PROGRESS"}, headers=girls_headers)
    assert r.status_code == 404


def test_duplicate_complaint_category_rejected(client):
    headers = _admin_headers(client)
    client.post("/api/v1/complaints/categories", json={"name": "Pest Control"}, headers=headers)
    r = client.post("/api/v1/complaints/categories", json={"name": "Pest Control"}, headers=headers)
    assert r.status_code == 409


# --- Maintenance ---

def test_maintenance_lifecycle(client):
    admin_headers = _admin_headers(client)
    room = client.post("/api/v1/rooms", json={"room_number": "MAINT-1", "capacity": 6}, headers=admin_headers)
    room_id = room.json()["room_id"]

    create = client.post("/api/v1/maintenance", json={
        "room_id": room_id, "issue": "Broken chair", "priority": "High",
    }, headers=admin_headers)
    assert create.status_code == 200
    maintenance_id = create.json()["id"]
    assert create.json()["status"] == "OPEN"

    update = client.patch(f"/api/v1/maintenance/{maintenance_id}", json={
        "status": "RESOLVED", "cost": 450.0, "remarks": "Replaced chair",
    }, headers=admin_headers)
    assert update.status_code == 200
    assert update.json()["status"] == "RESOLVED"
    assert update.json()["cost"] == 450.0
    assert update.json()["resolved_at"] is not None

    listing = client.get("/api/v1/maintenance", headers=admin_headers)
    assert any(m["id"] == maintenance_id for m in listing.json())
