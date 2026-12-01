import base64
import io
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from PIL import Image

from app.face_recognition import engine
from app.models import (
    Attendance, Hostel, MessMeal, MessTransaction, Notification, NotificationStatus, Student,
)
from tests.conftest import admin_headers, create_and_login_student


def _sample_data_url() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (160, 160), color="navy").save(buf, format="JPEG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _unit_vec(seed: int, dim: int = 16) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture
def isolated_face_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(engine.settings, "FACE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(engine.settings, "FACE_CONSISTENCY_FRAMES", 2)
    engine._index_generation.clear()
    engine._cached_generation.clear()
    engine._cached_matrix.clear()
    engine._cached_owner_ids.clear()
    engine._recent_matches.clear()
    yield tmp_path
    engine._recent_matches.clear()


# ---------------------------------------------------------------------
# Task 1: Face recognition cooldown & multi-student kiosk tests
# ---------------------------------------------------------------------

def test_attendance_cooldown_no_keyerror_and_multi_student_kiosk(client, db_session, isolated_face_dir, monkeypatch):
    headers = admin_headers(client, "BOYS")
    r_a = client.post("/api/v1/students", json={"register_number": "P1-KIOSK-A", "name": "Student A"}, headers=headers)
    r_b = client.post("/api/v1/students", json={"register_number": "P1-KIOSK-B", "name": "Student B"}, headers=headers)
    pk_a = r_a.json()["student_pk"]
    pk_b = r_b.json()["student_pk"]

    vec_a = _unit_vec(101)
    vec_b = _unit_vec(202)
    engine.append_embedding_sample(pk_a, "BOYS", vec_a)
    engine.append_embedding_sample(pk_b, "BOYS", vec_b)

    current_vec = {"v": vec_a}
    monkeypatch.setattr(engine, "decode_data_url", lambda _url: np.zeros((160, 160, 3), dtype=np.uint8))
    monkeypatch.setattr(engine, "analyze_frame", lambda _bgr: {"status": "ok", "embedding": current_vec["v"], "det_score": 0.99})
    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": datetime(2026, 9, 8, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                 "start": dtime(19, 0), "end": dtime(21, 0)},
    )

    # Frame 1 for A -> AWAITING_CONSENSUS
    res1 = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert res1.status_code == 200
    assert res1.json()["event"] == "AWAITING_CONSENSUS"

    # Frame 2 for A -> ATTENDANCE_SUCCESS & enters 10s cooldown for A
    res2 = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["matched"] is True
    assert body2["register_number"] == "P1-KIOSK-A"
    assert body2["event"] == "ATTENDANCE_SUCCESS"

    # Frame 3 for A within 10s cooldown -> must NOT crash with KeyError('_student_pk')
    res3 = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert res3.status_code == 200
    body3 = res3.json()
    assert body3["matched"] is True
    assert body3["register_number"] == "P1-KIOSK-A"
    assert body3["event"] == "ALREADY_PROCESSED_RECENTLY"

    # Immediately switch to Student B on the SAME kiosk -> must NOT be blocked by A's cooldown!
    current_vec["v"] = vec_b
    res_b1 = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert res_b1.status_code == 200
    assert res_b1.json()["event"] == "AWAITING_CONSENSUS"

    res_b2 = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert res_b2.status_code == 200
    body_b2 = res_b2.json()
    assert body_b2["matched"] is True
    assert body_b2["register_number"] == "P1-KIOSK-B"
    assert body_b2["event"] == "ATTENDANCE_SUCCESS"

    # Simulate cooldown expiry for A and verify duplicate attendance prevention
    engine._recent_matches.pop(("hostel:1", pk_a), None)
    current_vec["v"] = vec_a
    client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    dup = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert dup.status_code == 200
    assert dup.json()["event"] == "ATTENDANCE_ALREADY_PRESENT"

    count_a = db_session.query(Attendance).filter(Attendance.student_id == pk_a).count()
    count_b = db_session.query(Attendance).filter(Attendance.student_id == pk_b).count()
    assert count_a == 1
    assert count_b == 1


def test_mess_cooldown_no_keyerror_and_duplicate_meal_prevention(client, db_session, isolated_face_dir, monkeypatch):
    headers = admin_headers(client, "BOYS")
    hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id

    meal = MessMeal(
        hostel_id=hostel_id, name="Phase1Meal", start_time=dtime(0, 0), end_time=dtime(23, 59), active=True,
    )
    db_session.add(meal)
    db_session.commit()
    db_session.refresh(meal)

    r_a = client.post("/api/v1/students", json={"register_number": "P1-MESS-A", "name": "Mess A"}, headers=headers)
    r_b = client.post("/api/v1/students", json={"register_number": "P1-MESS-B", "name": "Mess B"}, headers=headers)
    pk_a = r_a.json()["student_pk"]
    pk_b = r_b.json()["student_pk"]

    vec_a = _unit_vec(301)
    vec_b = _unit_vec(402)
    engine.append_embedding_sample(pk_a, "BOYS", vec_a)
    engine.append_embedding_sample(pk_b, "BOYS", vec_b)

    current_vec = {"v": vec_a}
    monkeypatch.setattr(engine, "decode_data_url", lambda _url: np.zeros((160, 160, 3), dtype=np.uint8))
    monkeypatch.setattr(engine, "analyze_frame", lambda _bgr: {"status": "ok", "embedding": current_vec["v"], "det_score": 0.99})
    monkeypatch.setattr("app.services.mess_service.get_active_meal", lambda _db, _hid, now=None: meal)

    # A reaches consensus and marks meal
    assert client.post("/api/v1/mess/mark", json={"image_data_url": "dummy"}, headers=headers).json()["event"] == "AWAITING_CONSENSUS"
    m_a = client.post("/api/v1/mess/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert m_a.status_code == 200
    assert m_a.json()["event"] == "MESS_SUCCESS"

    # A hits cooldown -> no KeyError
    m_cd = client.post("/api/v1/mess/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert m_cd.status_code == 200
    assert m_cd.json()["matched"] is True
    assert m_cd.json()["event"] == "ALREADY_PROCESSED_RECENTLY"
    assert m_cd.json()["register_number"] == "P1-MESS-A"

    # B is NOT blocked by A's cooldown
    current_vec["v"] = vec_b
    assert client.post("/api/v1/mess/mark", json={"image_data_url": "dummy"}, headers=headers).json()["event"] == "AWAITING_CONSENSUS"
    m_b = client.post("/api/v1/mess/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert m_b.status_code == 200
    assert m_b.json()["event"] == "MESS_SUCCESS"
    assert m_b.json()["register_number"] == "P1-MESS-B"

    # Expire cooldown for A -> duplicate meal transaction prevented
    engine._recent_matches.pop(("mess:1", pk_a), None)
    current_vec["v"] = vec_a
    client.post("/api/v1/mess/mark", json={"image_data_url": "dummy"}, headers=headers)
    dup = client.post("/api/v1/mess/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert dup.status_code == 200
    assert dup.json()["event"] == "MESS_ALREADY_USED"

    txn_count = db_session.query(MessTransaction).filter(
        MessTransaction.student_id == pk_a, MessTransaction.meal_id == meal.id,
    ).count()
    assert txn_count == 1


# ---------------------------------------------------------------------
# Task 2: Notification retry tests
# ---------------------------------------------------------------------

def test_notification_retry_lifecycle(client, db_session, monkeypatch):
    boys_headers = admin_headers(client, "BOYS")
    girls_headers = admin_headers(client, "GIRLS")
    hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id

    student = Student(hostel_id=hostel_id, register_number="P1-NOTIF-1", name="Notif Student",
                      parent_mobile="9998887776", active=True)
    db_session.add(student)
    db_session.commit()
    db_session.refresh(student)

    notif = Notification(
        hostel_id=hostel_id, student_id=student.id, notification_type="ABSENCE",
        event_date="2026-11-29", parent_mobile="9998887776", message="Absent notice",
        provider="mock_sms", status=NotificationStatus.FAILED, error="Initial failure",
    )
    db_session.add(notif)
    db_session.commit()
    db_session.refresh(notif)

    # Invalid notification ID -> 404
    assert client.post("/api/v1/notifications/999999/retry", headers=boys_headers).status_code == 404

    # Cross-hostel retry -> 404
    assert client.post(f"/api/v1/notifications/{notif.id}/retry", headers=girls_headers).status_code == 404

    # Retry with unimplemented provider configured -> stays FAILED, increments retry_count, never fakes SENT
    from app.services import notification_service
    monkeypatch.setattr(notification_service.settings, "SMS_PROVIDER", "unconfigured_provider")
    r_fail = client.post(f"/api/v1/notifications/{notif.id}/retry", headers=boys_headers)
    assert r_fail.status_code == 200
    assert r_fail.json()["status"] == "FAILED"
    assert r_fail.json()["retry_count"] == 1
    assert "not implemented" in r_fail.json()["error"].lower()

    # Retry with empty SMS_PROVIDER -> transitions to DISABLED, never fakes SENT
    monkeypatch.setattr(notification_service.settings, "SMS_PROVIDER", "")
    r_dis = client.post(f"/api/v1/notifications/{notif.id}/retry", headers=boys_headers)
    assert r_dis.status_code == 200
    assert r_dis.json()["status"] == "DISABLED"
    assert r_dis.json()["retry_count"] == 2

    # Non-FAILED notification is preserved without incrementing retry_count
    r_noop = client.post(f"/api/v1/notifications/{notif.id}/retry", headers=boys_headers)
    assert r_noop.status_code == 200
    assert r_noop.json()["status"] == "DISABLED"
    assert r_noop.json()["retry_count"] == 2


# ---------------------------------------------------------------------
# Task 3: Secured photo endpoints (auth, own-only, cross-hostel)
# ---------------------------------------------------------------------

def test_student_and_pending_photo_access_controls(client):
    boys_headers = admin_headers(client, "BOYS")
    girls_headers = admin_headers(client, "GIRLS")

    s1_headers, s1_pk = create_and_login_student(client, "BOYS", "P1-PHOTO-1", "Photo One")
    s2_headers, _s2_pk = create_and_login_student(client, "BOYS", "P1-PHOTO-2", "Photo Two")

    buf = io.BytesIO()
    Image.new("RGB", (60, 60), color="green").save(buf, format="JPEG")
    img_bytes = buf.getvalue()

    up = client.post(
        f"/api/v1/students/{s1_pk}/photo",
        headers=boys_headers,
        files={"file": ("p.jpg", io.BytesIO(img_bytes), "image/jpeg")},
    )
    assert up.status_code == 200

    # Unauthenticated rejected
    assert client.get(f"/api/v1/students/{s1_pk}/photo").status_code == 401
    # Another student rejected
    assert client.get(f"/api/v1/students/{s1_pk}/photo", headers=s2_headers).status_code == 403
    # Cross-hostel admin rejected with 404
    assert client.get(f"/api/v1/students/{s1_pk}/photo", headers=girls_headers).status_code == 404
    # Owner student & same-hostel admin allowed
    assert client.get(f"/api/v1/students/{s1_pk}/photo", headers=s1_headers).status_code == 200
    assert client.get(f"/api/v1/students/{s1_pk}/photo", headers=boys_headers).status_code == 200

    # Pending applicant photo
    link = client.post("/api/v1/registration/links", headers=boys_headers, json={"label": "Photo Auth"}).json()
    sub = client.post(
        f"/api/v1/registration/public/{link['token']}/submit",
        data={
            "register_number": "P1-PEND-1",
            "name": "Pending Photo",
            "temporary_password": "PhotoPass1!",
            "confirm_temporary_password": "PhotoPass1!",
        },
        files={"photo": ("pend.jpg", io.BytesIO(img_bytes), "image/jpeg")},
    )
    assert sub.status_code == 200
    pending_id = sub.json()["submission_id"]

    assert client.get(f"/api/v1/registration/pending/{pending_id}/photo").status_code == 401
    assert client.get(f"/api/v1/registration/pending/{pending_id}/photo", headers=s1_headers).status_code == 403
    assert client.get(f"/api/v1/registration/pending/{pending_id}/photo", headers=girls_headers).status_code == 404
    assert client.get(f"/api/v1/registration/pending/{pending_id}/photo", headers=boys_headers).status_code == 200


# ---------------------------------------------------------------------
# Task 4: Inactive student prevented from face matching
# ---------------------------------------------------------------------

def test_inactive_student_cannot_match_via_face(client, db_session, isolated_face_dir, monkeypatch):
    headers = admin_headers(client, "BOYS")
    r_active = client.post("/api/v1/students", json={"register_number": "P1-ACT-1", "name": "Active Stu"}, headers=headers)
    r_inactive = client.post("/api/v1/students", json={"register_number": "P1-INACT-1", "name": "Inactive Stu"}, headers=headers)
    pk_act = r_active.json()["student_pk"]
    pk_inact = r_inactive.json()["student_pk"]

    vec_act = _unit_vec(501)
    vec_inact = _unit_vec(602)
    engine.append_embedding_sample(pk_act, "BOYS", vec_act)
    engine.append_embedding_sample(pk_inact, "BOYS", vec_inact)

    # Deactivate pk_inact via PATCH
    patch_res = client.patch(f"/api/v1/students/{pk_inact}", json={"active": False}, headers=headers)
    assert patch_res.status_code == 200

    monkeypatch.setattr(engine, "decode_data_url", lambda _url: np.zeros((160, 160, 3), dtype=np.uint8))
    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": datetime(2026, 9, 8, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                 "start": dtime(19, 0), "end": dtime(21, 0)},
    )

    # Try matching inactive student's vector -> must reject as UNKNOWN_FACE
    monkeypatch.setattr(engine, "analyze_frame", lambda _bgr: {"status": "ok", "embedding": vec_inact, "det_score": 0.99})
    for _ in range(3):
        res = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
        assert res.status_code == 200
        assert res.json()["matched"] is False
        assert res.json()["event"] == "UNKNOWN_FACE"

    assert db_session.query(Attendance).filter(Attendance.student_id == pk_inact).count() == 0

    # Active student still matches cleanly
    monkeypatch.setattr(engine, "analyze_frame", lambda _bgr: {"status": "ok", "embedding": vec_act, "det_score": 0.99})
    client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    res_act = client.post("/api/v1/attendance/mark", json={"image_data_url": "dummy"}, headers=headers)
    assert res_act.status_code == 200
    assert res_act.json()["matched"] is True
    assert res_act.json()["register_number"] == "P1-ACT-1"


# ---------------------------------------------------------------------
# Task 5: FaceEngineSetupError -> HTTP 503 across face/attendance/mess
# ---------------------------------------------------------------------

def test_face_engine_setup_error_returns_503(client, db_session, monkeypatch):
    headers = admin_headers(client, "BOYS")
    student_headers, student_pk = create_and_login_student(client, "BOYS", "P1-ENG-503", "Engine Test")
    hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id

    meal = MessMeal(
        hostel_id=hostel_id, name="Engine503Meal", start_time=dtime(0, 0), end_time=dtime(23, 59), active=True,
    )
    db_session.add(meal)
    db_session.commit()

    def _boom():
        raise engine.FaceEngineSetupError("Model pack missing in test")

    monkeypatch.setattr(engine, "_get_face_app", _boom)
    monkeypatch.setattr("app.services.mess_service.get_active_meal", lambda _db, _hid, now=None: meal)

    payload = {"image_data_url": _sample_data_url()}

    r1 = client.post("/api/v1/face/register", json=payload, headers=student_headers)
    assert r1.status_code == 503
    assert r1.json()["error"]["code"] == "ENGINE_UNAVAILABLE"

    r2 = client.post(f"/api/v1/face/register/{student_pk}", json=payload, headers=headers)
    assert r2.status_code == 503
    assert r2.json()["error"]["code"] == "ENGINE_UNAVAILABLE"

    r3 = client.post("/api/v1/attendance/mark", json=payload, headers=headers)
    assert r3.status_code == 503
    assert r3.json()["error"]["code"] == "ENGINE_UNAVAILABLE"

    r4 = client.post("/api/v1/mess/mark", json=payload, headers=headers)
    assert r4.status_code == 503
    assert r4.json()["error"]["code"] == "ENGINE_UNAVAILABLE"


# ---------------------------------------------------------------------
# Task 6: Invalid status_filter returns HTTP 422 (never 500)
# ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/registration/pending",
        "/api/v1/complaints",
        "/api/v1/maintenance",
        "/api/v1/leave",
        "/api/v1/gate-passes",
        "/api/v1/notifications",
    ],
)
def test_invalid_status_filter_returns_422(client, endpoint):
    headers = admin_headers(client, "BOYS")
    bad = client.get(f"{endpoint}?status_filter=NOT_A_REAL_STATUS", headers=headers)
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "INVALID_STATUS_FILTER"


def test_valid_status_filters_preserved(client):
    headers = admin_headers(client, "BOYS")
    assert client.get("/api/v1/registration/pending?status_filter=PENDING", headers=headers).status_code == 200
    assert client.get("/api/v1/complaints?status_filter=OPEN", headers=headers).status_code == 200
    assert client.get("/api/v1/maintenance?status_filter=ALL", headers=headers).status_code == 200
    assert client.get("/api/v1/maintenance?status_filter=OPEN", headers=headers).status_code == 200
    assert client.get("/api/v1/leave?status_filter=PENDING", headers=headers).status_code == 200
    assert client.get("/api/v1/gate-passes?status_filter=PENDING", headers=headers).status_code == 200
    assert client.get("/api/v1/notifications?status_filter=DISABLED", headers=headers).status_code == 200
