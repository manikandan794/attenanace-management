from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

from app.attendance import attendance_service, extra_attendance_service
from app.attendance.window import window_status
from app.models import Admin, Hostel, Student


def _ist(hour, minute):
    return datetime(2026, 9, 8, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata"))


def test_window_status_inside_normal_hours():
    status = window_status(now=_ist(20, 0))  # 8:00 PM IST
    assert status["is_open"] is True


def test_window_status_outside_normal_hours():
    status = window_status(now=_ist(12, 0))  # noon
    assert status["is_open"] is False


def _make_boys_student(db_session, student_id="ATT001"):
    hostel = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first()
    student = Student(hostel_id=hostel.id, register_number=student_id, name="Attendance Test Student", active=True)
    db_session.add(student)
    db_session.commit()
    db_session.refresh(student)
    return student


def test_attendance_recorded_inside_window(db_session, monkeypatch):
    student = _make_boys_student(db_session, "ATT001")
    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": _ist(20, 0), "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    result = attendance_service.try_record_attendance(db_session, student, confidence=0.91)
    assert result["success"] is True
    assert result["event"] == "ATTENDANCE_SUCCESS"
    assert result["attendance_type"] == "Normal"


def test_duplicate_attendance_rejected_same_day(db_session, monkeypatch):
    student = _make_boys_student(db_session, "ATT002")
    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": _ist(20, 0), "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    first = attendance_service.try_record_attendance(db_session, student, confidence=0.9)
    second = attendance_service.try_record_attendance(db_session, student, confidence=0.85)
    assert first["success"] is True
    assert second["success"] is False
    assert second["event"] == "ATTENDANCE_ALREADY_PRESENT"


def test_attendance_rejected_outside_window_without_extra_mode(db_session, monkeypatch):
    student = _make_boys_student(db_session, "ATT003")
    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": False, "now": _ist(12, 0), "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    result = attendance_service.try_record_attendance(db_session, student, confidence=0.9)
    assert result["success"] is False
    assert result["event"] == "ATTENDANCE_OUTSIDE_WINDOW"


def test_attendance_succeeds_outside_window_when_extra_mode_enabled(db_session, monkeypatch):
    student = _make_boys_student(db_session, "ATT004")
    admin = db_session.query(Admin).filter(Admin.hostel_id == student.hostel_id).first()
    extra_attendance_service.enable(db_session, student.hostel_id, admin, reason="Late arrival due to bus delay")

    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": False, "now": _ist(22, 0), "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    result = attendance_service.try_record_attendance(db_session, student, confidence=0.9)
    assert result["success"] is True
    assert result["event"] == "EXTRA_ATTENDANCE_SUCCESS"
    assert result["attendance_type"] == "Extra"

    extra_attendance_service.disable(db_session, student.hostel_id)


def test_extra_mode_disable_resets_normal_rejection(db_session, monkeypatch):
    student = _make_boys_student(db_session, "ATT005")
    admin = db_session.query(Admin).filter(Admin.hostel_id == student.hostel_id).first()
    extra_attendance_service.enable(db_session, student.hostel_id, admin)
    extra_attendance_service.disable(db_session, student.hostel_id)

    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": False, "now": _ist(22, 0), "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    result = attendance_service.try_record_attendance(db_session, student, confidence=0.9)
    assert result["success"] is False
    assert result["event"] == "ATTENDANCE_OUTSIDE_WINDOW"


def test_extra_mode_toggle_requires_admin_route(client):
    r = client.post("/api/v1/attendance/extra-mode/enable", json={"reason": "test"})
    assert r.status_code == 401  # no token at all


def test_extra_mode_enable_and_status_via_api(client):
    login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "GIRLS", "username": "admin", "password": "Girls123",
    })
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r = client.post("/api/v1/attendance/extra-mode/enable", json={"reason": "Exam night"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["enabled"] is True

    status = client.get("/api/v1/attendance/extra-mode/status", headers=headers)
    assert status.json()["enabled"] is True

    r2 = client.post("/api/v1/attendance/extra-mode/disable", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["enabled"] is False
