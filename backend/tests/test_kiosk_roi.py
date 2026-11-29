import base64
import io
from types import SimpleNamespace

import numpy as np
from PIL import Image

from app.attendance import hostel_face_pipeline, hostel_liveness
from app.face_recognition import engine
from app.models import Attendance, Hostel, MessTransaction
from app.services import mess_face_pipeline
from tests.conftest import admin_headers


def _make_jpeg_data_url(width=640, height=480, seed=13) -> str:
    rng = np.random.default_rng(seed)
    arr = rng.integers(70, 190, size=(height, width, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _unit_vec(seed: int, dim: int = 512) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def test_roi_cropping_background_exclusion_boundary_clipping_and_remapping(monkeypatch):
    roi = {"x": 0.25, "y": 0.10, "w": 0.50, "h": 0.80}
    full_img = np.full((480, 640, 3), 128, dtype=np.uint8)

    observed_shapes = []
    fake_emb = _unit_vec(77)

    class _FakeDet:
        def __init__(self, mode):
            self.mode = mode

        def detect(self, work_bgr, **_kw):
            h, w = work_bgr.shape[:2]
            observed_shapes.append((w, h))
            if self.mode == "one_inside":
                # Centered face cleanly inside work_bgr (320x384)
                bboxes = np.array([[60.0, 70.0, 220.0, 270.0, 0.96]], dtype=np.float32)
                kps = np.array(
                    [[[110.0, 140.0], [170.0, 140.0], [140.0, 175.0], [118.0, 215.0], [162.0, 215.0]]],
                    dtype=np.float32,
                )
                return bboxes, kps
            if self.mode == "two_inside":
                bboxes = np.array(
                    [
                        [20.0, 60.0, 130.0, 220.0, 0.95],
                        [170.0, 60.0, 290.0, 230.0, 0.92],
                    ],
                    dtype=np.float32,
                )
                return bboxes, None
            if self.mode == "partial_edge":
                # Clipped left edge (<85% inside ROI)
                bboxes = np.array([[-45.0, 70.0, 125.0, 260.0, 0.94]], dtype=np.float32)
                kps = np.array(
                    [[[-5.0, 140.0], [75.0, 140.0], [35.0, 175.0], [15.0, 215.0], [55.0, 215.0]]],
                    dtype=np.float32,
                )
                return bboxes, kps
            return np.zeros((0, 5), dtype=np.float32), None

    class _FakeLm106:
        def get(self, _img, _face_obj):
            return np.array([[float(100 + (i % 10) * 6), float(120 + (i // 10) * 8)] for i in range(106)], dtype=np.float32)

    class _FakeRec:
        def get(self, _img, face_obj):
            face_obj["embedding"] = fake_emb

    det_state = {"mode": "one_inside"}

    class _ProxyDet:
        def detect(self, work_bgr, **kw):
            return _FakeDet(det_state["mode"]).detect(work_bgr, **kw)

    fake_app = SimpleNamespace(
        models={
            "detection": _ProxyDet(),
            "landmark_2d_106": _FakeLm106(),
            "recognition": _FakeRec(),
        }
    )
    monkeypatch.setattr(engine, "_get_face_app", lambda: fake_app)
    monkeypatch.setattr(hostel_face_pipeline, "_evaluate_face_quality", hostel_face_pipeline._evaluate_face_quality)

    # 1. Server-side crop from 640x480 full image -> work_bgr must strictly be (320, 384), not full (640, 480)
    # Give high-contrast textured patch inside ROI so sharpness check passes
    rng = np.random.default_rng(1)
    full_img[48:432, 160:480] = rng.integers(30, 230, size=(384, 320, 3), dtype=np.uint8)

    res1 = hostel_face_pipeline.analyze_kiosk_frame_pixels(full_img, roi=roi, roi_cropped=False, extract_embedding=True)
    assert observed_shapes[-1] == (320, 384)
    assert res1["status"] == "ok"
    assert res1["roi"] == {"x": 0.25, "y": 0.1, "w": 0.5, "h": 0.8}
    # Full-frame normalized x = 0.25 + (60/320)*0.5 = 0.3438
    assert abs(res1["bbox"]["x"] - 0.3438) < 0.002
    assert len(res1["landmarks_106"]) == 106
    assert 0.25 <= res1["landmarks_106"][0][0] <= 0.75

    # 2. Client pre-cropped ROI mode maps identically to full-frame coordinates
    roi_crop_img = full_img[48:432, 160:480]
    res_pre = hostel_face_pipeline.analyze_kiosk_frame_pixels(roi_crop_img, roi=roi, roi_cropped=True, extract_embedding=True)
    assert observed_shapes[-1] == (320, 384)
    assert res_pre["status"] == "ok"
    assert abs(res_pre["bbox"]["x"] - res1["bbox"]["x"]) < 0.002

    # 3. Two eligible faces inside ROI -> multiple_faces pause (never picks largest)
    det_state["mode"] = "two_inside"
    res2 = hostel_face_pipeline.analyze_kiosk_frame_pixels(full_img, roi=roi, roi_cropped=False, extract_embedding=True)
    assert res2["status"] == "multiple_faces"
    assert len(res2["all_bboxes"]) == 2
    assert res2["embedding"] is None

    # 4. Partially clipped face outside ROI edge -> low_quality FACE_CLIPPED
    det_state["mode"] = "partial_edge"
    res3 = hostel_face_pipeline.analyze_kiosk_frame_pixels(full_img, roi=roi, roi_cropped=False, extract_embedding=True)
    assert res3["status"] == "low_quality"
    assert "FACE_CLIPPED" in res3["quality"]["issues"]

    # 5. No face inside ROI -> no_face
    det_state["mode"] = "none"
    res4 = hostel_face_pipeline.analyze_kiosk_frame_pixels(full_img, roi=roi, roi_cropped=False, extract_embedding=False)
    assert res4["status"] == "no_face"


def test_kiosk_roi_endpoint_roundtrip_for_attendance_and_mess_isolation(client, db_session, tmp_path, monkeypatch):
    boys_hdr = admin_headers(client, "BOYS")
    monkeypatch.setattr(engine.settings, "FACE_DATA_DIR", str(tmp_path))
    hostel_face_pipeline._active_track.clear()
    hostel_face_pipeline._student_hold.clear()
    mess_face_pipeline._mess_active_track.clear()
    mess_face_pipeline._mess_student_hold.clear()
    hostel_liveness._prev_crops.clear()

    stu = client.post(
        "/api/v1/students",
        headers=boys_hdr,
        json={"register_number": "ROI-STU-01", "name": "ROI Boy"},
    )
    assert stu.status_code in (200, 201)
    pk = stu.json()["student_pk"]
    vec = _unit_vec(88)
    engine.append_embedding_sample(pk, "BOYS", vec)

    # Create and enable custom mess meal override + allow attendance window
    meal_id = client.post(
        "/api/v1/mess/meals",
        json={"name": "ROI Meal", "start_time": "17:00:00", "end_time": "17:30:00"},
        headers=boys_hdr,
    ).json()["id"]
    assert client.post("/api/v1/mess/override/enable", json={"meal_id": meal_id}, headers=boys_hdr).status_code == 200
    assert client.post("/api/v1/attendance/extra-mode/enable", json={"reason": "ROI test"}, headers=boys_hdr).status_code == 200

    monkeypatch.setattr(
        hostel_liveness,
        "evaluate_passive_liveness",
        lambda *a, **kw: {"passed": True, "mode": "passive_rgb_heuristics", "spoof_risk": 0.03, "flags": [], "metrics": {}},
    )

    roi_arg = {"x": 0.26, "y": 0.12, "w": 0.48, "h": 0.76}

    def fake_cv(_bgr, **_kw):
        return {
            "status": "ok",
            "roi": _kw.get("roi") or roi_arg,
            "liveness_bgr": _bgr,
            "all_bboxes": [{"x": 0.35, "y": 0.22, "w": 0.28, "h": 0.40, "score": 0.96}],
            "bbox": {"x": 0.35, "y": 0.22, "w": 0.28, "h": 0.40, "score": 0.96},
            "bbox_xyxy": (40, 40, 220, 260),
            "keypoints": [[0.42, 0.36], [0.54, 0.36], [0.48, 0.44], [0.43, 0.53], [0.53, 0.53]],
            "landmarks_106": [[0.40, 0.30] for _ in range(106)],
            "quality": {"det_score": 0.96, "face_width_px": 180, "face_height_px": 220, "blur_score": 110.0, "brightness": 125.0, "contrast": 38.0, "pose_ok": True, "yaw_ratio": 0.5, "issues": []},
            "embedding": vec,
            "timings": {"detect_ms": 14.0, "landmark_ms": 3.0, "align_embed_ms": 24.0},
        }

    monkeypatch.setattr(hostel_face_pipeline, "analyze_kiosk_frame_pixels", fake_cv)
    monkeypatch.setattr(mess_face_pipeline, "analyze_kiosk_frame_pixels", fake_cv)

    frame = _make_jpeg_data_url(width=320, height=400)

    try:
        # Attendance ROI frame -> 2 consensus frames save ONLY Attendance (not Mess)
        a1 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame, "roi": roi_arg, "roi_cropped": True}, headers=boys_hdr)
        assert a1.status_code == 200 and a1.json()["event"] == "AWAITING_CONSENSUS"
        a2 = client.post("/api/v1/attendance/kiosk/frame", json={"image_data_url": frame, "track_id": a1.json()["track_id"], "roi": roi_arg, "roi_cropped": True}, headers=boys_hdr)
        assert a2.status_code == 200 and a2.json()["event"] in ("ATTENDANCE_SUCCESS", "EXTRA_ATTENDANCE_SUCCESS")
        assert a2.json()["roi"] is not None

        assert db_session.query(Attendance).filter(Attendance.student_id == pk).count() == 1
        assert db_session.query(MessTransaction).filter(MessTransaction.student_id == pk).count() == 0

        # Mess ROI frame -> 2 consensus frames save ONLY MessTransaction (Attendance remains 1)
        m1 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame, "roi": roi_arg, "roi_cropped": True}, headers=boys_hdr)
        assert m1.status_code == 200 and m1.json()["event"] == "AWAITING_CONSENSUS"
        m2 = client.post("/api/v1/mess/kiosk/frame", json={"image_data_url": frame, "track_id": m1.json()["track_id"], "roi": roi_arg, "roi_cropped": True}, headers=boys_hdr)
        assert m2.status_code == 200 and m2.json()["event"] == "MESS_SUCCESS"
        assert m2.json()["roi"] is not None

        assert db_session.query(Attendance).filter(Attendance.student_id == pk).count() == 1
        assert db_session.query(MessTransaction).filter(MessTransaction.student_id == pk).count() == 1
    finally:
        # Clean up temporary override & meal
        client.post("/api/v1/mess/override/disable", headers=boys_hdr)
        client.post("/api/v1/attendance/extra-mode/disable", headers=boys_hdr)
        client.delete(f"/api/v1/mess/meals/{meal_id}", headers=boys_hdr)
