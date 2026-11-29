import base64
import io
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from PIL import Image

from app.attendance import hostel_face_pipeline, hostel_liveness
from app.face_recognition import engine
from app.models import Attendance, Department, Hostel, Room, Student
from tests.conftest import admin_headers


def _make_jpeg_data_url(width=320, height=240, seed=1) -> str:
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
    box = {"x": round(0.30 + shift_x, 4), "y": round(0.20 + shift_y, 4), "w": 0.30, "h": 0.42, "score": 0.96}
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
def isolated_kiosk(tmp_path, monkeypatch):
    monkeypatch.setattr(engine.settings, "FACE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(hostel_face_pipeline.settings, "HOSTEL_KIOSK_CONSISTENCY_FRAMES", 2)
    monkeypatch.setattr(hostel_face_pipeline.settings, "HOSTEL_KIOSK_LIVENESS_ENABLED", True)
    engine._index_generation.clear()
    engine._cached_generation.clear()
    engine._cached_matrix.clear()
    engine._cached_owner_ids.clear()
    engine._recent_matches.clear()
    hostel_face_pipeline._track_seq.clear()
    hostel_face_pipeline._active_track.clear()
    hostel_face_pipeline._student_hold.clear()
    hostel_liveness._prev_crops.clear()
    yield tmp_path
    hostel_face_pipeline._active_track.clear()
    hostel_face_pipeline._student_hold.clear()
    hostel_liveness._prev_crops.clear()


def _create_full_student(db_session, client, headers, hostel_code, reg_no, name, dept_name="CSE", room_no="K-101"):
    hostel = db_session.query(Hostel).filter(Hostel.hostel_code == hostel_code).first()
    dept = db_session.query(Department).filter(Department.hostel_id == hostel.id).first()
    room = db_session.query(Room).filter(Room.hostel_id == hostel.id, Room.room_number == room_no).first()
    if not room:
        room = Room(hostel_id=hostel.id, room_number=room_no, floor="1", block="A", capacity=4, active=True)
        db_session.add(room)
        db_session.commit()
        db_session.refresh(room)

    res = client.post(
        "/api/v1/students",
        headers=headers,
        json={
            "register_number": reg_no,
            "name": name,
            "department_id": dept.id if dept else None,
            "room_id": room.id,
        },
    )
    assert res.status_code in (200, 201), res.text
    return res.json()["student_pk"]


def test_consecutive_students_no_global_cooldown_and_rich_payload(client, db_session, isolated_kiosk, monkeypatch):
    boys_hdr = admin_headers(client, "BOYS")
    pk_a = _create_full_student(db_session, client, boys_hdr, "BOYS", "KIOSK-A1", "Student Alpha", room_no="KA-101")
    pk_b = _create_full_student(db_session, client, boys_hdr, "BOYS", "KIOSK-B2", "Student Beta", room_no="KA-102")

    vec_a = _unit_vec(11)
    vec_b = _unit_vec(22)
    engine.append_embedding_sample(pk_a, "BOYS", vec_a)
    engine.append_embedding_sample(pk_b, "BOYS", vec_b)

    state = {"vec": vec_a, "status": "ok", "shift_x": 0.0}
    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": datetime(2026, 11, 29, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                 "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    monkeypatch.setattr(hostel_liveness, "evaluate_passive_liveness",
                        lambda *a, **kw: {"passed": True, "mode": "passive_rgb_heuristics", "spoof_risk": 0.05, "flags": [], "metrics": {}})

    def mock_cv(_bgr, **_kw):
        box, kps, lms = _fake_landmarks(state["shift_x"], 0.0)
        return {
            "status": state["status"],
            "all_bboxes": [box] if state["status"] == "ok" else [box, {**box, "x": 0.65}],
            "bbox": box,
            "bbox_xyxy": (80, 50, 220, 190),
            "keypoints": kps,
            "landmarks_106": lms,
            "quality": {"det_score": 0.96, "face_width_px": 140, "face_height_px": 150, "blur_score": 120.0, "brightness": 130.0, "contrast": 40.0, "pose_ok": True, "yaw_ratio": 0.5, "issues": []},
            "embedding": state["vec"],
            "timings": {"detect_ms": 22.0, "landmark_ms": 4.2, "align_embed_ms": 34.0},
        }

    monkeypatch.setattr(hostel_face_pipeline, "analyze_kiosk_frame_pixels", mock_cv)
    frame = _make_jpeg_data_url(seed=1)

    # Frame 1 for Student A -> VERIFYING (1/2)
    r1 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["state"] == "VERIFYING"
    assert d1["event"] == "AWAITING_CONSENSUS"
    assert len(d1["landmarks_106"]) == 106
    assert len(d1["keypoints"]) == 5

    # Slight movement by Student A still tracks same student -> ATTENDANCE_SAVED (2/2)
    state["shift_x"] = 0.03
    r2 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame, "track_id": d1["track_id"]}, headers=boys_hdr)
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["state"] == "ATTENDANCE_SAVED"
    assert d2["event"] == "ATTENDANCE_SUCCESS"
    assert d2["matched"] is True
    assert d2["message"] == "Attendance Marked Successfully — Please Move"
    assert d2["student"]["register_number"] == "KIOSK-A1"
    assert d2["student"]["room_number"] == "KA-101"
    assert d2["student"]["attendance_time"] is not None
    assert "embedding" not in d2 and "embedding" not in d2["student"]

    # Same student stays in front -> ALREADY_MARKED, no duplicate row & no KeyError
    r_stay = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame, "track_id": d1["track_id"]}, headers=boys_hdr)
    assert r_stay.status_code == 200
    assert r_stay.json()["state"] == "ALREADY_MARKED"
    assert r_stay.json()["event"] == "ATTENDANCE_ALREADY_PRESENT"

    # Immediately switch to Student B (even without NO_FACE gap!) -> ZERO global cooldown blocking!
    state["vec"] = vec_b
    state["shift_x"] = 0.01
    rb1 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert rb1.status_code == 200
    assert rb1.json()["event"] == "AWAITING_CONSENSUS"
    rb2 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame, "track_id": rb1.json()["track_id"]}, headers=boys_hdr)
    assert rb2.status_code == 200
    assert rb2.json()["event"] == "ATTENDANCE_SUCCESS"
    assert rb2.json()["student"]["register_number"] == "KIOSK-B2"

    # Clear Student A's in-memory hold and verify DB unique constraint still blocks duplicate attendance
    hostel_face_pipeline.clear_student_hold(1, pk_a)
    state["vec"] = vec_a
    client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    r_dup = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert r_dup.status_code == 200
    assert r_dup.json()["event"] == "ATTENDANCE_ALREADY_PRESENT"
    assert db_session.query(Attendance).filter(Attendance.student_id == pk_a).count() == 1
    assert db_session.query(Attendance).filter(Attendance.student_id == pk_b).count() == 1


def test_unknown_ambiguous_multiple_faces_and_inactive_rejection(client, db_session, isolated_kiosk, monkeypatch):
    boys_hdr = admin_headers(client, "BOYS")
    pk1 = _create_full_student(db_session, client, boys_hdr, "BOYS", "ACC-01", "Similar One", room_no="AC-101")
    pk2 = _create_full_student(db_session, client, boys_hdr, "BOYS", "ACC-02", "Similar Two", room_no="AC-102")

    base = _unit_vec(77)
    near_twin = base + 0.002
    near_twin = near_twin / np.linalg.norm(near_twin)
    unknown_vec = _unit_vec(999)

    engine.append_embedding_sample(pk1, "BOYS", base)
    engine.append_embedding_sample(pk2, "BOYS", near_twin)

    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": datetime(2026, 11, 29, 20, 5, tzinfo=ZoneInfo("Asia/Kolkata")),
                 "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    monkeypatch.setattr(hostel_liveness, "evaluate_passive_liveness",
                        lambda *a, **kw: {"passed": True, "mode": "passive_rgb_heuristics", "spoof_risk": 0.0, "flags": [], "metrics": {}})

    cfg = {"status": "ok", "vec": unknown_vec}
    box, kps, lms = _fake_landmarks()

    def mock_cv(_bgr, **_kw):
        if cfg["status"] == "multiple_faces":
            return {"status": "multiple_faces", "all_bboxes": [box, {**box, "x": 0.6}], "bbox": box, "keypoints": None, "landmarks_106": None, "quality": None, "embedding": None, "timings": {"detect_ms": 18.0, "landmark_ms": 0.0, "align_embed_ms": 0.0}}
        return {"status": "ok", "all_bboxes": [box], "bbox": box, "bbox_xyxy": (60, 40, 200, 180), "keypoints": kps, "landmarks_106": lms, "quality": {"det_score": 0.95, "face_width_px": 140, "face_height_px": 140, "blur_score": 95.0, "brightness": 120.0, "contrast": 35.0, "pose_ok": True, "yaw_ratio": 0.5, "issues": []}, "embedding": cfg["vec"], "timings": {"detect_ms": 20.0, "landmark_ms": 4.0, "align_embed_ms": 30.0}}

    monkeypatch.setattr(hostel_face_pipeline, "analyze_kiosk_frame_pixels", mock_cv)
    frame = _make_jpeg_data_url(seed=2)

    # 1. Unknown face rejected
    ru = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert ru.status_code == 200
    assert ru.json()["event"] == "UNKNOWN_FACE"
    assert ru.json()["matched"] is False

    # 2. Ambiguous twin rejected safely (never forces closest student)
    cfg["vec"] = base
    ra = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert ra.status_code == 200
    assert ra.json()["event"] == "AMBIGUOUS_FACE"
    assert ra.json()["matched"] is False

    # 3. Multiple faces rejected with all boxes returned
    cfg["status"] = "multiple_faces"
    rm = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert rm.status_code == 200
    assert rm.json()["event"] == "MULTIPLE_FACES"
    assert len(rm.json()["all_bboxes"]) == 2

    # 4. Deactivate pk2, so pk1 is uniquely active -> inactive student never matches, pk1 matches cleanly!
    client.patch(f"/api/v1/students/{pk2}", json={"active": False}, headers=boys_hdr)
    cfg["status"] = "ok"
    cfg["vec"] = base
    client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    r_ok = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame}, headers=boys_hdr)
    assert r_ok.status_code == 200
    assert r_ok.json()["event"] == "ATTENDANCE_SUCCESS"
    assert r_ok.json()["student"]["student_pk"] == pk1


def test_boys_girls_hostel_isolation_and_simultaneous_kiosks(client, db_session, isolated_kiosk, monkeypatch):
    boys_hdr = admin_headers(client, "BOYS")
    girls_hdr = admin_headers(client, "GIRLS")

    pk_boy = _create_full_student(db_session, client, boys_hdr, "BOYS", "ISO-B1", "Boy Resident", room_no="IB-1")
    pk_girl = _create_full_student(db_session, client, girls_hdr, "GIRLS", "ISO-G1", "Girl Resident", room_no="IG-1")

    vec_boy = _unit_vec(501)
    vec_girl = _unit_vec(601)
    engine.append_embedding_sample(pk_boy, "BOYS", vec_boy)
    engine.append_embedding_sample(pk_girl, "GIRLS", vec_girl)

    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": datetime(2026, 11, 29, 20, 10, tzinfo=ZoneInfo("Asia/Kolkata")),
                 "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    monkeypatch.setattr(hostel_liveness, "evaluate_passive_liveness",
                        lambda *a, **kw: {"passed": True, "mode": "passive_rgb_heuristics", "spoof_risk": 0.0, "flags": [], "metrics": {}})

    frame_boy = _make_jpeg_data_url(seed=10)
    frame_girl = _make_jpeg_data_url(seed=11)
    box, kps, lms = _fake_landmarks()

    def mock_cv(bgr, **_kw):
        # Differentiate boy vs girl mock frame deterministically by image corner pixel parity / mean
        vec = vec_boy if float(np.mean(bgr)) > 125.0 else vec_girl
        return {"status": "ok", "all_bboxes": [box], "bbox": box, "bbox_xyxy": (60, 40, 200, 180), "keypoints": kps, "landmarks_106": lms,
                "quality": {"det_score": 0.95, "face_width_px": 140, "face_height_px": 140, "blur_score": 95.0, "brightness": 120.0, "contrast": 35.0, "pose_ok": True, "yaw_ratio": 0.5, "issues": []},
                "embedding": vec, "timings": {"detect_ms": 20.0, "landmark_ms": 4.0, "align_embed_ms": 30.0}}

    monkeypatch.setattr(hostel_face_pipeline, "analyze_kiosk_frame_pixels", mock_cv)

    # Create deterministic bright (mean > 150 -> boy) & dark-ish (mean ~ 100 -> girl) JPEGs
    buf_b = io.BytesIO(); Image.new("RGB", (320, 240), (170, 170, 170)).save(buf_b, format="JPEG")
    bright_url = "data:image/jpeg;base64," + base64.b64encode(buf_b.getvalue()).decode("ascii")
    buf_g = io.BytesIO(); Image.new("RGB", (320, 240), (95, 95, 95)).save(buf_g, format="JPEG")
    dim_url = "data:image/jpeg;base64," + base64.b64encode(buf_g.getvalue()).decode("ascii")

    # Cross-hostel probe: Boy face presented to GIRLS kiosk -> rejected UNKNOWN_FACE!
    assert client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": bright_url}, headers=girls_hdr).json()["event"] == "UNKNOWN_FACE"
    # Girl face presented to BOYS kiosk -> rejected UNKNOWN_FACE!
    assert client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": dim_url}, headers=boys_hdr).json()["event"] == "UNKNOWN_FACE"

    # Simultaneous interleaved operation of BOYS & GIRLS kiosks
    b1 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": bright_url}, headers=boys_hdr).json()
    g1 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": dim_url}, headers=girls_hdr).json()
    assert b1["event"] == "AWAITING_CONSENSUS"
    assert g1["event"] == "AWAITING_CONSENSUS"

    b2 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": bright_url}, headers=boys_hdr).json()
    g2 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": dim_url}, headers=girls_hdr).json()
    assert b2["event"] == "ATTENDANCE_SUCCESS" and b2["student"]["register_number"] == "ISO-B1"
    assert g2["event"] == "ATTENDANCE_SUCCESS" and g2["student"]["register_number"] == "ISO-G1"


def test_passive_liveness_spoof_cues_and_503_unavailable(client, db_session, isolated_kiosk, monkeypatch):
    # 1. Direct unit check of static replay + heavy glare + moire + border cues
    rng = np.random.default_rng(42)
    base_img = rng.integers(70, 180, size=(240, 320, 3), dtype=np.uint8)
    live1 = hostel_liveness.evaluate_passive_liveness(base_img, (80, 50, 220, 190), "hostel_kiosk:1", track_id=99, enabled=True)
    assert live1["passed"] is True

    # Slightly varied natural next frame passes
    natural_next = np.clip(base_img.astype(np.int16) + rng.integers(-6, 7, size=base_img.shape), 0, 255).astype(np.uint8)
    live2 = hostel_liveness.evaluate_passive_liveness(natural_next, (80, 50, 220, 190), "hostel_kiosk:1", track_id=99, enabled=True)
    assert live2["passed"] is True

    # Identical static frozen image + heavy screen glare triggers SPOOF detection
    glare_img = natural_next.copy()
    glare_img[50:190, 80:220] = 254  # blown-out glossy glare sheet (saturated glare + zero chroma + static match)
    spoof = hostel_liveness.evaluate_passive_liveness(glare_img, (80, 50, 220, 190), "hostel_kiosk:1", track_id=99, enabled=True)
    assert spoof["passed"] is False
    assert spoof["spoof_risk"] >= 0.60

    # 2. HTTP 503 ENGINE_UNAVAILABLE when InsightFace raises FaceEngineSetupError
    boys_hdr = admin_headers(client, "BOYS")
    monkeypatch.setattr(
        "app.attendance.attendance_service.window_status",
        lambda: {"is_open": True, "now": datetime(2026, 11, 29, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                 "start": dtime(19, 0), "end": dtime(21, 0)},
    )
    def raise_setup(*_a, **_kw):
        raise engine.FaceEngineSetupError("Model missing test")
    monkeypatch.setattr(engine, "_get_face_app", raise_setup)

    res = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": _make_jpeg_data_url()}, headers=boys_hdr)
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "ENGINE_UNAVAILABLE"
