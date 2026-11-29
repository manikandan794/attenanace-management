import base64
import io
import time as time_module
from datetime import time as dtime

import numpy as np
import pytest
from PIL import Image

from app.attendance import hostel_liveness
from app.face_recognition import engine
from app.models import Attendance, Hostel, MessMeal, MessTransaction, Room
from app.services import mess_face_pipeline
from tests.conftest import admin_headers


def _make_jpeg_data_url(width=320, height=240, seed=7) -> str:
    rng = np.random.default_rng(seed)
    arr = rng.integers(50, 200, size=(height, width, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _unit_vec(seed: int, dim: int = 512) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _fake_landmarks(shift_x: float = 0.0, shift_y: float = 0.0):
    box = {"x": round(0.30 + shift_x, 4), "y": round(0.20 + shift_y, 4), "w": 0.30, "h": 0.42, "score": 0.97}
    kps = [
        [round(0.39 + shift_x, 4), round(0.35 + shift_y, 4)],
        [round(0.51 + shift_x, 4), round(0.35 + shift_y, 4)],
        [round(0.45 + shift_x, 4), round(0.43 + shift_y, 4)],
        [round(0.40 + shift_x, 4), round(0.52 + shift_y, 4)],
        [round(0.50 + shift_x, 4), round(0.52 + shift_y, 4)],
    ]
    lms = [[round(0.32 + shift_x + (i % 10) * 0.025, 4), round(0.22 + shift_y + (i // 10) * 0.035, 4)] for i in range(106)]
    return box, kps, lms


@pytest.fixture
def isolated_mess_kiosk(tmp_path, monkeypatch):
    monkeypatch.setattr(engine.settings, "FACE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(mess_face_pipeline.settings, "HOSTEL_KIOSK_CONSISTENCY_FRAMES", 2)
    monkeypatch.setattr(mess_face_pipeline.settings, "HOSTEL_KIOSK_LIVENESS_ENABLED", True)
    engine._index_generation.clear()
    engine._cached_generation.clear()
    engine._cached_matrix.clear()
    engine._cached_owner_ids.clear()
    engine._recent_matches.clear()
    mess_face_pipeline._mess_track_seq.clear()
    mess_face_pipeline._mess_active_track.clear()
    mess_face_pipeline._mess_student_hold.clear()
    hostel_liveness._prev_crops.clear()
    yield tmp_path
    mess_face_pipeline._mess_active_track.clear()
    mess_face_pipeline._mess_student_hold.clear()
    hostel_liveness._prev_crops.clear()


def _create_student_with_room(db_session, client, headers, hostel_code, reg_no, name, room_no="MK-101"):
    hostel = db_session.query(Hostel).filter(Hostel.hostel_code == hostel_code).first()
    room = db_session.query(Room).filter(Room.hostel_id == hostel.id, Room.room_number == room_no).first()
    if not room:
        room = Room(hostel_id=hostel.id, room_number=room_no, floor="1", block="M", capacity=4, active=True)
        db_session.add(room)
        db_session.commit()
        db_session.refresh(room)

    res = client.post(
        "/api/v1/students",
        headers=headers,
        json={"register_number": reg_no, "name": name, "room_id": room.id},
    )
    assert res.status_code in (200, 201), res.text
    return res.json()["student_pk"]


def test_mess_kiosk_consecutive_students_duplicate_prevention_and_no_attendance_leak(
    client, db_session, isolated_mess_kiosk, monkeypatch
):
    boys_hdr = admin_headers(client, "BOYS")
    hostel = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first()

    # Create a custom meal via API, edit it, and test Timing Override
    create_res = client.post(
        "/api/v1/mess/meals",
        json={"name": "Kiosk Breakfast Special", "start_time": "07:00:00", "end_time": "08:30:00", "applicable_days": "MO,TU,WE"},
        headers=boys_hdr,
    )
    assert create_res.status_code == 200
    meal_id = create_res.json()["id"]

    patch_res = client.patch(
        f"/api/v1/mess/meals/{meal_id}",
        json={"name": "Kiosk Lunch", "end_time": "09:00:00"},
        headers=boys_hdr,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "Kiosk Lunch"

    # Enable unrestricted Timing Override so test works regardless of wall clock
    ov = client.post(
        "/api/v1/mess/override/enable",
        json={"meal_id": meal_id, "reason": "Automated kiosk test"},
        headers=boys_hdr,
    )
    assert ov.status_code == 200
    assert ov.json()["enabled"] is True

    pk_a = _create_student_with_room(db_session, client, boys_hdr, "BOYS", "MESSK-A1", "Mess Alpha", room_no="MK-101")
    pk_b = _create_student_with_room(db_session, client, boys_hdr, "BOYS", "MESSK-B2", "Mess Beta", room_no="MK-102")

    vec_a = _unit_vec(101)
    vec_b = _unit_vec(202)
    vec_unknown = _unit_vec(999)
    engine.append_embedding_sample(pk_a, "BOYS", vec_a)
    engine.append_embedding_sample(pk_b, "BOYS", vec_b)

    state = {"vec": vec_a, "status": "ok"}
    monkeypatch.setattr(
        hostel_liveness,
        "evaluate_passive_liveness",
        lambda *a, **kw: {"passed": True, "mode": "passive_rgb_heuristics", "spoof_risk": 0.04, "flags": [], "metrics": {}},
    )

    def mock_cv(_bgr, **_kw):
        box, kps, lms = _fake_landmarks()
        return {
            "status": state["status"],
            "all_bboxes": [box] if state["status"] == "ok" else [box, {**box, "x": 0.65}],
            "bbox": box,
            "bbox_xyxy": (80, 50, 220, 190),
            "keypoints": kps,
            "landmarks_106": lms,
            "quality": {"det_score": 0.96, "face_width_px": 140, "face_height_px": 150, "blur_score": 118.0, "brightness": 135.0, "contrast": 42.0, "pose_ok": True, "yaw_ratio": 0.5, "issues": []},
            "embedding": state["vec"],
            "timings": {"detect_ms": 18.0, "landmark_ms": 3.5, "align_embed_ms": 29.0},
        }

    monkeypatch.setattr(mess_face_pipeline, "analyze_kiosk_frame_pixels", mock_cv)
    frame = _make_jpeg_data_url()

    # Track latency for Student A verification (2 consensus frames)
    t0 = time_module.perf_counter()
    f1 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert f1.status_code == 200
    assert f1.json()["event"] == "AWAITING_CONSENSUS"
    assert len(f1.json()["landmarks_106"]) == 106

    f2 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame, "track_id": f1.json()["track_id"]}, headers=boys_hdr)
    elapsed_ms = (time_module.perf_counter() - t0) * 1000.0
    assert f2.status_code == 200
    d2 = f2.json()
    assert d2["event"] == "MESS_SUCCESS"
    assert d2["matched"] is True
    assert d2["message"] == "Verification Successful — Please Move"
    assert d2["student"]["register_number"] == "MESSK-A1"
    assert d2["student"]["room_number"] == "MK-101"
    assert d2["student"]["meal_name"] == "Kiosk Lunch"
    assert d2["student"]["meal_status"] == "Meal Access Granted"
    assert d2["student"]["transaction_time"] is not None
    assert elapsed_ms < 1000.0

    # Student B immediately steps up -> zero hostel-wide cooldown blocks B!
    state["vec"] = vec_b
    b1 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert b1.json()["event"] == "AWAITING_CONSENSUS"
    b2 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame, "track_id": b1.json()["track_id"]}, headers=boys_hdr)
    assert b2.status_code == 200
    assert b2.json()["event"] == "MESS_SUCCESS"
    assert b2.json()["student"]["register_number"] == "MESSK-B2"

    # Unknown face rejected cleanly
    state["vec"] = vec_unknown
    unk = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert unk.status_code == 200
    assert unk.json()["event"] == "UNKNOWN_FACE"
    assert unk.json()["matched"] is False

    # Student A tries again during hold -> MESS_ALREADY_USED
    state["vec"] = vec_a
    dup_hold = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert dup_hold.status_code == 200
    assert dup_hold.json()["event"] == "MESS_ALREADY_USED"

    # Expire student hold -> DB UniqueConstraint ALSO prevents duplicate transaction
    mess_face_pipeline.clear_mess_student_hold(hostel.id, meal_id=meal_id, student_id=pk_a)
    client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    dup_db = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert dup_db.status_code == 200
    assert dup_db.json()["event"] == "MESS_ALREADY_USED"
    assert dup_db.json()["student"]["meal_status"] == "Already Recorded"

    # Verify DB persistence: 1 MessTransaction each, and ZERO Attendance records created
    assert db_session.query(MessTransaction).filter(MessTransaction.student_id == pk_a, MessTransaction.meal_id == meal_id).count() == 1
    assert db_session.query(MessTransaction).filter(MessTransaction.student_id == pk_b, MessTransaction.meal_id == meal_id).count() == 1
    assert db_session.query(Attendance).filter(Attendance.student_id.in_([pk_a, pk_b])).count() == 0

    # Disabling override cleanly closes active meal window when outside standard hours
    assert client.post("/api/v1/mess/override/disable", headers=boys_hdr).status_code == 200
    monkeypatch.setattr("app.services.mess_service.get_active_meal", lambda _db, _hid, now=None: None)
    closed = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert closed.status_code == 200
    assert closed.json()["event"] == "NO_ACTIVE_MEAL"
    assert closed.json()["matched"] is False

    # Delete meal with transactions deactivates rather than hard-deleting history
    del_res = client.delete(f"/api/v1/mess/meals/{meal_id}", headers=boys_hdr)
    assert del_res.status_code == 200
    assert del_res.json()["action"] == "deactivated"


def test_mess_kiosk_boys_girls_hostel_isolation_and_reset(client, db_session, isolated_mess_kiosk, monkeypatch):
    boys_hdr = admin_headers(client, "BOYS")
    girls_hdr = admin_headers(client, "GIRLS")

    boys_meal = client.post(
        "/api/v1/mess/meals",
        json={"name": "Boys Iso Meal", "start_time": "18:00:00", "end_time": "18:30:00"},
        headers=boys_hdr,
    ).json()["id"]
    girls_meal = client.post(
        "/api/v1/mess/meals",
        json={"name": "Girls Iso Meal", "start_time": "18:00:00", "end_time": "18:30:00"},
        headers=girls_hdr,
    ).json()["id"]

    assert client.post("/api/v1/mess/override/enable", json={"meal_id": boys_meal}, headers=boys_hdr).status_code == 200
    assert client.post("/api/v1/mess/override/enable", json={"meal_id": girls_meal}, headers=girls_hdr).status_code == 200

    pk_boy = _create_student_with_room(db_session, client, boys_hdr, "BOYS", "MISO-BOY", "Iso Boy", room_no="MI-101")
    pk_girl = _create_student_with_room(db_session, client, girls_hdr, "GIRLS", "MISO-GIRL", "Iso Girl", room_no="MI-201")

    vec_boy = _unit_vec(501)
    vec_girl = _unit_vec(602)
    engine.append_embedding_sample(pk_boy, "BOYS", vec_boy)
    engine.append_embedding_sample(pk_girl, "GIRLS", vec_girl)

    state = {"vec": vec_boy}
    monkeypatch.setattr(
        hostel_liveness,
        "evaluate_passive_liveness",
        lambda *a, **kw: {"passed": True, "mode": "passive_rgb_heuristics", "spoof_risk": 0.02, "flags": [], "metrics": {}},
    )
    monkeypatch.setattr(
        mess_face_pipeline,
        "analyze_kiosk_frame_pixels",
        lambda _bgr, **_kw: {
            "status": "ok",
            "all_bboxes": [_fake_landmarks()[0]],
            "bbox": _fake_landmarks()[0],
            "bbox_xyxy": (80, 50, 220, 190),
            "keypoints": _fake_landmarks()[1],
            "landmarks_106": _fake_landmarks()[2],
            "quality": {"det_score": 0.96, "face_width_px": 140, "face_height_px": 150, "blur_score": 115.0, "brightness": 132.0, "contrast": 40.0, "pose_ok": True, "yaw_ratio": 0.5, "issues": []},
            "embedding": state["vec"],
            "timings": {"detect_ms": 15.0, "landmark_ms": 3.0, "align_embed_ms": 25.0},
        },
    )
    frame = _make_jpeg_data_url()

    # Boys embedding must be UNKNOWN at Girls Mess Kiosk
    cross1 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=girls_hdr)
    assert cross1.status_code == 200
    assert cross1.json()["event"] == "UNKNOWN_FACE"

    # Girls embedding succeeds at Girls Mess Kiosk
    state["vec"] = vec_girl
    g1 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=girls_hdr)
    assert g1.json()["event"] == "AWAITING_CONSENSUS"
    g2 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame, "track_id": g1.json()["track_id"]}, headers=girls_hdr)
    assert g2.status_code == 200
    assert g2.json()["event"] == "MESS_SUCCESS"
    assert g2.json()["student"]["register_number"] == "MISO-GIRL"
    assert g2.json()["student"]["meal_name"] == "Girls Iso Meal"

    # Reset works independently
    assert client.post("/api/v1/mess/kiosk/reset", headers=girls_hdr).status_code == 200
    assert client.post("/api/v1/mess/override/disable", headers=boys_hdr).status_code == 200
    assert client.post("/api/v1/mess/override/disable", headers=girls_hdr).status_code == 200
    assert client.delete(f"/api/v1/mess/meals/{boys_meal}", headers=boys_hdr).status_code == 200
    assert client.delete(f"/api/v1/mess/meals/{girls_meal}", headers=girls_hdr).status_code == 200


def test_mess_manual_confirmation_wait_for_clear_and_no_false_duplicate(
    client, db_session, isolated_mess_kiosk, monkeypatch
):
    boys_hdr = admin_headers(client, "BOYS")
    girls_hdr = admin_headers(client, "GIRLS")

    boys_meal = client.post(
        "/api/v1/mess/meals",
        json={"name": "Manual Confirm Meal", "start_time": "16:00:00", "end_time": "16:30:00"},
        headers=boys_hdr,
    ).json()["id"]
    assert client.post("/api/v1/mess/override/enable", json={"meal_id": boys_meal}, headers=boys_hdr).status_code == 200

    pk_a = _create_student_with_room(db_session, client, boys_hdr, "BOYS", "MCONF-A1", "Confirm A", room_no="MC-101")
    pk_b = _create_student_with_room(db_session, client, boys_hdr, "BOYS", "MCONF-B2", "Confirm B", room_no="MC-102")
    vec_a = _unit_vec(711)
    vec_b = _unit_vec(722)
    engine.append_embedding_sample(pk_a, "BOYS", vec_a)
    engine.append_embedding_sample(pk_b, "BOYS", vec_b)

    state = {"vec": vec_a, "status": "ok"}
    monkeypatch.setattr(
        hostel_liveness,
        "evaluate_passive_liveness",
        lambda *a, **kw: {"passed": True, "mode": "passive_rgb_heuristics", "spoof_risk": 0.03, "flags": [], "metrics": {}},
    )
    monkeypatch.setattr(
        mess_face_pipeline,
        "analyze_kiosk_frame_pixels",
        lambda _bgr, **_kw: {
            "status": state["status"],
            "all_bboxes": [_fake_landmarks()[0]] if state["status"] == "ok" else [],
            "bbox": _fake_landmarks()[0] if state["status"] == "ok" else None,
            "bbox_xyxy": (80, 50, 220, 190),
            "keypoints": _fake_landmarks()[1],
            "landmarks_106": _fake_landmarks()[2],
            "quality": {"det_score": 0.96, "face_width_px": 140, "face_height_px": 150, "blur_score": 115.0, "brightness": 132.0, "contrast": 40.0, "pose_ok": True, "yaw_ratio": 0.5, "issues": []},
            "embedding": state["vec"] if state["status"] == "ok" else None,
            "timings": {"detect_ms": 15.0, "landmark_ms": 3.0, "align_embed_ms": 25.0},
        },
    )
    frame = _make_jpeg_data_url()

    try:
        # 1. Student A verified & saved once
        r1 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
        assert r1.json()["event"] == "AWAITING_CONSENSUS"
        r2 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame, "track_id": r1.json()["track_id"]}, headers=boys_hdr)
        assert r2.status_code == 200
        assert r2.json()["event"] == "MESS_SUCCESS"
        assert db_session.query(MessTransaction).filter(MessTransaction.student_id == pk_a, MessTransaction.meal_id == boys_meal).count() == 1

        # 2. Operator clicks OK — Next Student -> reset with confirmed_student_pk (saves 0 transactions)
        rst = client.post("/api/v1/mess/kiosk/reset", json={"confirmed_student_pk": pk_a}, headers=boys_hdr)
        assert rst.status_code == 200
        assert db_session.query(MessTransaction).filter(MessTransaction.student_id == pk_a, MessTransaction.meal_id == boys_meal).count() == 1

        # Girls hostel state remains completely independent (no awaiting exit set on Girls)
        assert mess_face_pipeline._mess_awaiting_exit.get(2) is None
        assert girls_hdr

        # 3. Same Student A still inside zone -> WAIT_FOR_CLEAR ("Please Move"), NOT false "MESS_ALREADY_USED"
        wait_res = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
        assert wait_res.status_code == 200
        assert wait_res.json()["event"] == "WAIT_FOR_CLEAR"
        assert wait_res.json()["state"] == "WAITING_FOR_NEXT_STUDENT"
        assert wait_res.json()["matched"] is False
        assert "Please Move" in wait_res.json()["message"]

        # 4. Student A leaves zone (no_face) -> clears awaiting exit & reports Ready for Next Student
        state["status"] = "no_face"
        clr = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
        assert clr.status_code == 200
        assert clr.json()["event"] == "NO_FACE"
        assert clr.json()["message"] == "Ready for Next Student"

        # 5. If Student A walks back in later for the SAME meal -> genuine MESS_ALREADY_USED duplicate triggers
        state["status"] = "ok"
        state["vec"] = vec_a
        dup = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
        assert dup.status_code == 200
        assert dup.json()["event"] == "MESS_ALREADY_USED"
        assert db_session.query(MessTransaction).filter(MessTransaction.student_id == pk_a, MessTransaction.meal_id == boys_meal).count() == 1

        # 6. Operator confirms after duplicate warning, then Student B enters directly (no delay!)
        assert client.post("/api/v1/mess/kiosk/reset", json={"confirmed_student_pk": pk_a}, headers=boys_hdr).status_code == 200
        state["vec"] = vec_b
        b1 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
        assert b1.json()["event"] == "AWAITING_CONSENSUS"
        b2 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame, "track_id": b1.json()["track_id"]}, headers=boys_hdr)
        assert b2.status_code == 200
        assert b2.json()["event"] == "MESS_SUCCESS"
        assert b2.json()["student"]["register_number"] == "MCONF-B2"
    finally:
        client.post("/api/v1/mess/override/disable", headers=boys_hdr)
        client.delete(f"/api/v1/mess/meals/{boys_meal}", headers=boys_hdr)
