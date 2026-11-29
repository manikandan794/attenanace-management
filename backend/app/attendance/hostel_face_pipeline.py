"""
Isolated, high-speed Hostel Face Attendance pipeline for Boys & Girls Hostels.

Kept strictly separate from `app/services/face_service.py` so Mess Attendance,
student face enrollment, and existing Phase 1 / Mess contracts remain 100% untouched.

Features:
- Single-pass SCRFD detection (`input_size` configurable, default 384x384) before
  running landmarks or ArcFace, avoiding wasted inference on empty / multi-face frames.
- Genuine 106-point 2D facial landmarks (`2d106det`) + 5 SCRFD keypoints normalized
  for smooth real-time HUD overlay.
- Multi-factor face quality gates (confidence, pixel size, boundary framing,
  frontality/pose from keypoints, luminance/contrast, Laplacian sharpness).
- Similarity-aligned 112x112 ArcFace embedding extraction + vectorized hostel-scoped
  cosine similarity matching against active students only.
- Per-hostel lightweight IoU face tracker with track-local consensus and
  student-specific duplicate protection (ZERO global cooldown between consecutive students).
- Passive RGB anti-spoofing check (`hostel_liveness.py`).
"""
import threading
import time as time_module
from typing import Optional

import numpy as np
from sqlalchemy.orm import Session, joinedload

from app.attendance import attendance_service, extra_attendance_service, hostel_liveness
from app.config import get_settings
from app.face_recognition import engine
from app.models import Admin, Attendance, Hostel, Student

settings = get_settings()

# ---------------------------------------------------------------------
# Per-hostel kiosk state (isolated from Mess Attendance & engine._recent_matches)
# ---------------------------------------------------------------------

_kiosk_lock = threading.Lock()
_track_seq: dict[int, int] = {}            # hostel_id -> monotonic track counter
_active_track: dict[int, dict] = {}        # hostel_id -> {"track_id", "bbox", "ts", "student_id", "count"}
_student_hold: dict[tuple[int, int], dict] = {}  # (hostel_id, student_id) -> {"until": ts, "summary": dict}

_TRACK_MATCH_TTL_SEC = 3.0


def _bbox_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0.0 else 0.0


def reset_hostel_kiosk_state(hostel_id: int) -> None:
    """Clear active track and consensus state for one hostel kiosk (never affects other hostels)."""
    with _kiosk_lock:
        _active_track.pop(hostel_id, None)
    hostel_liveness.reset_liveness_track(f"hostel_kiosk:{hostel_id}")


def clear_student_hold(hostel_id: int, student_id: Optional[int] = None) -> None:
    """Clear student-specific post-success hold (used in tests or admin reset)."""
    with _kiosk_lock:
        if student_id is None:
            keys = [k for k in _student_hold if k[0] == hostel_id]
            for k in keys:
                _student_hold.pop(k, None)
        else:
            _student_hold.pop((hostel_id, int(student_id)), None)


def _assign_or_update_track(hostel_id: int, norm_bbox_xyxy: tuple[float, float, float, float], client_track_id: Optional[int]) -> int:
    now = time_module.time()
    with _kiosk_lock:
        prev = _active_track.get(hostel_id)
        if prev and (now - prev["ts"]) <= _TRACK_MATCH_TTL_SEC:
            iou = _bbox_iou(prev["bbox"], norm_bbox_xyxy)
            if iou >= 0.25 or (client_track_id is not None and prev["track_id"] == client_track_id):
                prev["bbox"] = norm_bbox_xyxy
                prev["ts"] = now
                return prev["track_id"]

        next_id = _track_seq.get(hostel_id, 0) + 1
        _track_seq[hostel_id] = next_id
        _active_track[hostel_id] = {
            "track_id": next_id,
            "bbox": norm_bbox_xyxy,
            "ts": now,
            "student_id": None,
            "count": 0,
        }
        return next_id


def _reset_track_consensus(hostel_id: int) -> None:
    with _kiosk_lock:
        tr = _active_track.get(hostel_id)
        if tr:
            tr["student_id"] = None
            tr["count"] = 0


def _clear_active_track(hostel_id: int) -> None:
    with _kiosk_lock:
        _active_track.pop(hostel_id, None)


def _advance_track_consensus(hostel_id: int, track_id: int, student_id: int, required_frames: int) -> tuple[int, bool]:
    with _kiosk_lock:
        tr = _active_track.get(hostel_id)
        if not tr or tr["track_id"] != track_id:
            tr = {
                "track_id": track_id,
                "bbox": (0.0, 0.0, 0.0, 0.0),
                "ts": time_module.time(),
                "student_id": student_id,
                "count": 1,
            }
            _active_track[hostel_id] = tr
            return 1, 1 >= required_frames

        if tr.get("student_id") == student_id:
            tr["count"] = int(tr.get("count", 0)) + 1
        else:
            tr["student_id"] = student_id
            tr["count"] = 1
        tr["ts"] = time_module.time()
        cnt = tr["count"]
        return cnt, cnt >= required_frames


def _get_student_hold(hostel_id: int, student_id: int) -> Optional[dict]:
    now = time_module.time()
    key = (hostel_id, int(student_id))
    with _kiosk_lock:
        entry = _student_hold.get(key)
        if not entry:
            return None
        if now < entry["until"]:
            return entry["summary"]
        _student_hold.pop(key, None)
        return None


def _set_student_hold(hostel_id: int, student_id: int, summary: dict, seconds: int) -> None:
    key = (hostel_id, int(student_id))
    with _kiosk_lock:
        _student_hold[key] = {
            "until": time_module.time() + max(1, seconds),
            "summary": summary,
        }


# ---------------------------------------------------------------------
# Detection, Landmark Extraction, Quality Gating & Aligned ArcFace
# ---------------------------------------------------------------------

DEFAULT_KIOSK_ROI = {"x": 0.27, "y": 0.12, "w": 0.46, "h": 0.76}


def normalize_roi_rect(roi: Optional[dict]) -> dict[str, float]:
    """Clamp normalized [0..1] ROI bounds cleanly with portrait fallback."""
    if not isinstance(roi, dict):
        return dict(DEFAULT_KIOSK_ROI)
    try:
        rx = max(0.0, min(0.85, float(roi.get("x", DEFAULT_KIOSK_ROI["x"]))))
        ry = max(0.0, min(0.85, float(roi.get("y", DEFAULT_KIOSK_ROI["y"]))))
        rw = max(0.12, min(1.0 - rx, float(roi.get("w", DEFAULT_KIOSK_ROI["w"]))))
        rh = max(0.12, min(1.0 - ry, float(roi.get("h", DEFAULT_KIOSK_ROI["h"]))))
        return {"x": round(rx, 4), "y": round(ry, 4), "w": round(rw, 4), "h": round(rh, 4)}
    except (TypeError, ValueError):
        return dict(DEFAULT_KIOSK_ROI)


def _norm_box_dict(
    bbox_xyxy: np.ndarray | tuple,
    w_img: int,
    h_img: int,
    score: Optional[float] = None,
    roi: Optional[dict[str, float]] = None,
) -> dict:
    active_roi = roi or {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0}
    x1, y1, x2, y2 = float(bbox_xyxy[0]), float(bbox_xyxy[1]), float(bbox_xyxy[2]), float(bbox_xyxy[3])
    x1c = max(0.0, min(float(w_img), x1))
    y1c = max(0.0, min(float(h_img), y1))
    x2c = max(0.0, min(float(w_img), x2))
    y2c = max(0.0, min(float(h_img), y2))
    return {
        "x": round(active_roi["x"] + (x1c / max(1, w_img)) * active_roi["w"], 4),
        "y": round(active_roi["y"] + (y1c / max(1, h_img)) * active_roi["h"], 4),
        "w": round((max(0.0, x2c - x1c) / max(1, w_img)) * active_roi["w"], 4),
        "h": round((max(0.0, y2c - y1c) / max(1, h_img)) * active_roi["h"], 4),
        "score": round(float(score), 4) if score is not None else None,
    }


def _evaluate_face_quality(
    bgr_image: np.ndarray,
    bbox_xyxy: np.ndarray,
    kps: Optional[np.ndarray],
    det_score: float,
    min_det_score: float,
    min_face_px: int,
    blur_threshold: float,
) -> tuple[bool, Optional[str], dict]:
    import cv2

    h_img, w_img = bgr_image.shape[:2]
    x1, y1, x2, y2 = int(bbox_xyxy[0]), int(bbox_xyxy[1]), int(bbox_xyxy[2]), int(bbox_xyxy[3])
    raw_w, raw_h = x2 - x1, y2 - y1

    issues: list[str] = []
    reason: Optional[str] = None

    # Clamping checks for boundary / clipped face
    x1c, y1c = max(0, x1), max(0, y1)
    x2c, y2c = min(w_img, x2), min(h_img, y2)
    crop = bgr_image[y1c:y2c, x1c:x2c]

    if det_score < min_det_score:
        issues.append("LOW_CONFIDENCE")
        reason = reason or "Face detection confidence is low — look directly at the camera."

    # Allow scaled webcam frames (e.g. 640x360) using proportion safeguard too
    effective_min_px = min(min_face_px, int(min(w_img, h_img) * 0.22)) if min(w_img, h_img) < 420 else min_face_px
    if raw_w < effective_min_px or raw_h < effective_min_px:
        issues.append("FACE_TOO_SMALL")
        reason = reason or "Face is too small or too far — please move closer."

    # Border / ROI containment check (must retain full face comfortably inside the zone)
    if crop.size == 0 or (x2c - x1c) < max(20, raw_w * 0.85) or (y2c - y1c) < max(20, raw_h * 0.85):
        issues.append("FACE_CLIPPED")
        reason = reason or "Center your full face inside the recognition zone."
    elif kps is not None and len(kps) == 5:
        for kp_x, kp_y in kps:
            if kp_x < 2.0 or kp_x > float(w_img - 2) or kp_y < 2.0 or kp_y > float(h_img - 2):
                issues.append("FACE_CLIPPED")
                reason = reason or "Keep both eyes, nose, and mouth inside the recognition zone."
                break

    # Head pose / frontality symmetry check using SCRFD 5 keypoints
    pose_ok = True
    yaw_ratio = 0.5
    if kps is not None and len(kps) == 5:
        le, re, nose, lm, rm = kps
        eye_dx = float(re[0] - le[0])
        eye_y = float((le[1] + re[1]) * 0.5)
        mouth_y = float((lm[1] + rm[1]) * 0.5)
        if eye_dx < max(14.0, raw_w * 0.16):
            pose_ok = False
            issues.append("HEAD_TURNED")
            reason = reason or "Turn slightly toward the camera so both eyes are visible."
        else:
            yaw_ratio = float((nose[0] - le[0]) / eye_dx)
            if yaw_ratio < 0.12 or yaw_ratio > 0.88:
                pose_ok = False
                issues.append("HEAD_TURNED")
                reason = reason or "Please face the camera directly."
            if (mouth_y - eye_y) < eye_dx * 0.30:
                pose_ok = False
                issues.append("HEAD_TILTED")
                reason = reason or "Keep your head upright and level."

    brightness = 0.0
    contrast = 0.0
    blur_score = 0.0
    if crop.size > 0:
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        brightness = float(np.mean(gray))
        contrast = float(np.std(gray))
        raw_blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        illum_scale = max(0.35, min(2.0, brightness / 128.0))
        blur_score = raw_blur / (illum_scale * illum_scale)

        if brightness < 36.0:
            issues.append("TOO_DARK")
            reason = reason or "Lighting is too dark — move into brighter light."
        elif brightness > 232.0:
            issues.append("OVEREXPOSED")
            reason = reason or "Too much backlight/glare — adjust position."
        elif contrast < 16.0:
            issues.append("LOW_CONTRAST")
            reason = reason or "Face contrast is too low — avoid harsh backlighting."

        if blur_score < blur_threshold:
            issues.append("BLURRY")
            reason = reason or "Image is blurry — hold still for a moment."

    quality_info = {
        "det_score": round(det_score, 4),
        "face_width_px": int(raw_w),
        "face_height_px": int(raw_h),
        "blur_score": round(blur_score, 2),
        "brightness": round(brightness, 1),
        "contrast": round(contrast, 1),
        "pose_ok": pose_ok,
        "yaw_ratio": round(yaw_ratio, 3),
        "issues": issues,
    }
    return len(issues) == 0, reason, quality_info


def _build_student_payload(student: Student, status_label: str, att_type: Optional[str], att_time: Optional[str], att_date: Optional[str]) -> dict:
    return {
        "student_pk": student.id,
        "register_number": student.register_number,
        "name": student.name,
        "department": student.department.name if student.department else None,
        "room_number": student.room.room_number if student.room_id and student.room else None,
        "has_photo": bool(student.photo_path),
        "attendance_status": status_label,
        "attendance_type": att_type,
        "attendance_time": att_time,
        "attendance_date": att_date,
    }


def _active_student_ids_for_hostel(db: Session, hostel_id: int) -> set[int]:
    rows = (
        db.query(Student.id)
        .filter(Student.hostel_id == hostel_id, Student.active == True)  # noqa: E712
        .all()
    )
    return {r[0] for r in rows}


def analyze_kiosk_frame_pixels(
    bgr_image: np.ndarray,
    *,
    det_size: int = settings.HOSTEL_KIOSK_DET_SIZE,
    min_det_score: float = settings.HOSTEL_KIOSK_MIN_DET_SCORE,
    min_face_px: int = settings.HOSTEL_KIOSK_MIN_FACE_PX,
    blur_threshold: float = settings.HOSTEL_KIOSK_BLUR_THRESHOLD,
    extract_embedding: bool = True,
    roi: Optional[dict] = None,
    roi_cropped: bool = False,
) -> dict:
    """
    Isolated fast single-frame ROI CV pipeline for Hostel & Mess Kiosks:
      1. Crop frame strictly to the centered portrait ROI (unless already ROI-cropped client-side).
      2. Run SCRFD face detection only inside the ROI so background faces outside
         the zone are ignored and compute focuses cleanly on the active candidate.
      3. If 0 or >1 faces inside ROI -> return early with full-frame mapped bboxes.
      4. If 1 face -> extract 106 2D landmarks (`2d106det`), enforce ROI containment
         and multi-factor quality gates, and extract aligned 112x112 ArcFace embedding.
    """
    from insightface.app.common import Face

    app = engine._get_face_app()
    det_model = app.models.get("detection") or getattr(app, "det_model", None)
    if det_model is None:
        raise engine.FaceEngineSetupError("Face detection model is unavailable.")

    active_roi = normalize_roi_rect(roi)
    h_src, w_src = bgr_image.shape[:2]

    if roi_cropped:
        work_bgr = bgr_image
    else:
        rx1 = max(0, min(w_src - 16, int(round(active_roi["x"] * w_src))))
        ry1 = max(0, min(h_src - 16, int(round(active_roi["y"] * h_src))))
        rx2 = max(rx1 + 16, min(w_src, int(round((active_roi["x"] + active_roi["w"]) * w_src))))
        ry2 = max(ry1 + 16, min(h_src, int(round((active_roi["y"] + active_roi["h"]) * h_src))))
        work_bgr = bgr_image[ry1:ry2, rx1:rx2]
        active_roi = {
            "x": round(rx1 / max(1, w_src), 4),
            "y": round(ry1 / max(1, h_src), 4),
            "w": round((rx2 - rx1) / max(1, w_src), 4),
            "h": round((ry2 - ry1) / max(1, h_src), 4),
        }

    h_img, w_img = work_bgr.shape[:2]

    t0 = time_module.perf_counter()
    try:
        bboxes, kpss = det_model.detect(work_bgr, input_size=(det_size, det_size), metric="default")
    except TypeError:
        bboxes, kpss = det_model.detect(work_bgr, max_num=0, metric="default")
    detect_ms = (time_module.perf_counter() - t0) * 1000.0

    num_faces = 0 if bboxes is None else int(bboxes.shape[0])
    if num_faces == 0:
        return {
            "status": "no_face",
            "roi": active_roi,
            "all_bboxes": [],
            "bbox": None,
            "keypoints": None,
            "landmarks_106": None,
            "quality": None,
            "embedding": None,
            "timings": {"detect_ms": detect_ms, "landmark_ms": 0.0, "align_embed_ms": 0.0},
        }

    all_bboxes = [
        _norm_box_dict(bboxes[i, :4], w_img, h_img, score=float(bboxes[i, 4]), roi=active_roi)
        for i in range(num_faces)
    ]

    if num_faces > 1:
        return {
            "status": "multiple_faces",
            "roi": active_roi,
            "all_bboxes": all_bboxes,
            "bbox": all_bboxes[0],
            "keypoints": None,
            "landmarks_106": None,
            "quality": None,
            "embedding": None,
            "timings": {"detect_ms": detect_ms, "landmark_ms": 0.0, "align_embed_ms": 0.0},
        }

    bbox_xyxy = bboxes[0, :4]
    det_score = float(bboxes[0, 4])
    kps = kpss[0] if kpss is not None and len(kpss) > 0 else None

    norm_kps = None
    if kps is not None:
        norm_kps = [
            [
                round(active_roi["x"] + float(px / max(1, w_img)) * active_roi["w"], 4),
                round(active_roi["y"] + float(py / max(1, h_img)) * active_roi["h"], 4),
            ]
            for px, py in kps
        ]

    face_obj = Face(bbox=bbox_xyxy, kps=kps, det_score=det_score)

    # Extract real 106-point landmarks even if quality fails, mapped to full preview coordinates
    t_lm = time_module.perf_counter()
    landmarks_106 = None
    lm106_model = app.models.get("landmark_2d_106")
    if lm106_model is not None:
        try:
            pts106 = lm106_model.get(work_bgr, face_obj)
            if pts106 is not None and len(pts106) > 0:
                landmarks_106 = [
                    [
                        round(active_roi["x"] + float(pt[0] / max(1, w_img)) * active_roi["w"], 4),
                        round(active_roi["y"] + float(pt[1] / max(1, h_img)) * active_roi["h"], 4),
                    ]
                    for pt in pts106
                ]
        except Exception:
            landmarks_106 = None
    landmark_ms = (time_module.perf_counter() - t_lm) * 1000.0

    quality_ok, quality_reason, quality_info = _evaluate_face_quality(
        work_bgr, bbox_xyxy, kps, det_score, min_det_score, min_face_px, blur_threshold
    )

    if not quality_ok:
        return {
            "status": "low_quality",
            "reason": quality_reason,
            "roi": active_roi,
            "liveness_bgr": work_bgr,
            "all_bboxes": all_bboxes,
            "bbox": all_bboxes[0],
            "bbox_xyxy": (int(bbox_xyxy[0]), int(bbox_xyxy[1]), int(bbox_xyxy[2]), int(bbox_xyxy[3])),
            "keypoints": norm_kps,
            "landmarks_106": landmarks_106,
            "quality": quality_info,
            "embedding": None,
            "timings": {"detect_ms": detect_ms, "landmark_ms": landmark_ms, "align_embed_ms": 0.0},
        }

    align_embed_ms = 0.0
    embedding = None
    if extract_embedding:
        t_rec = time_module.perf_counter()
        rec_model = app.models.get("recognition")
        if rec_model is None:
            raise engine.FaceEngineSetupError("ArcFace recognition model is unavailable.")
        rec_model.get(work_bgr, face_obj)
        emb = face_obj.normed_embedding
        align_embed_ms = (time_module.perf_counter() - t_rec) * 1000.0
        if emb is None or not np.all(np.isfinite(emb)):
            return {
                "status": "low_quality",
                "reason": "Could not extract a clean facial signature — please hold still.",
                "roi": active_roi,
                "liveness_bgr": work_bgr,
                "all_bboxes": all_bboxes,
                "bbox": all_bboxes[0],
                "bbox_xyxy": (int(bbox_xyxy[0]), int(bbox_xyxy[1]), int(bbox_xyxy[2]), int(bbox_xyxy[3])),
                "keypoints": norm_kps,
                "landmarks_106": landmarks_106,
                "quality": quality_info,
                "embedding": None,
                "timings": {"detect_ms": detect_ms, "landmark_ms": landmark_ms, "align_embed_ms": align_embed_ms},
            }
        embedding = np.asarray(emb, dtype=np.float32)

    return {
        "status": "ok",
        "roi": active_roi,
        "liveness_bgr": work_bgr,
        "all_bboxes": all_bboxes,
        "bbox": all_bboxes[0],
        "bbox_xyxy": (int(bbox_xyxy[0]), int(bbox_xyxy[1]), int(bbox_xyxy[2]), int(bbox_xyxy[3])),
        "keypoints": norm_kps,
        "landmarks_106": landmarks_106,
        "quality": quality_info,
        "embedding": embedding,
        "timings": {"detect_ms": detect_ms, "landmark_ms": landmark_ms, "align_embed_ms": align_embed_ms},
    }


def process_hostel_kiosk_frame(
    db: Session,
    admin: Admin,
    image_data_url: str,
    client_track_id: Optional[int] = None,
    roi: Optional[dict] = None,
    roi_cropped: bool = False,
) -> dict:
    res = _process_hostel_kiosk_frame_impl(
        db, admin, image_data_url, client_track_id=client_track_id, roi=roi, roi_cropped=roi_cropped
    )
    if res.get("roi") is None:
        res["roi"] = normalize_roi_rect(roi)
    return res


def _process_hostel_kiosk_frame_impl(
    db: Session,
    admin: Admin,
    image_data_url: str,
    client_track_id: Optional[int] = None,
    roi: Optional[dict] = None,
    roi_cropped: bool = False,
) -> dict:
    """
    Execute the complete real-time Hostel Face Attendance workflow for one frame.
    Guarantees:
      - Boys and Girls hostels stay 100% isolated.
      - Zero global cooldown between consecutive students.
      - Student-specific duplicate protection + DB uniqueness.
      - Never exposes biometric embeddings in the response.
    """
    t_total_start = time_module.perf_counter()
    hostel: Hostel = admin.hostel
    hostel_id = admin.hostel_id
    hostel_code = hostel.hostel_code
    camera_key = f"hostel_kiosk:{hostel_id}"

    # 1. Decode image frame
    t_dec = time_module.perf_counter()
    try:
        bgr = engine.decode_data_url(image_data_url)
    except ValueError as e:
        _clear_active_track(hostel_id)
        return {
            "state": "IDLE",
            "event": "INVALID_IMAGE",
            "decision": "REJECTED",
            "matched": False,
            "message": str(e) or "Could not read camera frame.",
            "track_id": None,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": None,
            "all_bboxes": [],
            "keypoints": None,
            "landmarks_106": None,
            "quality": None,
            "liveness": None,
            "timings_ms": {"decode_ms": round((time_module.perf_counter() - t_dec) * 1000.0, 2), "total_ms": round((time_module.perf_counter() - t_total_start) * 1000.0, 2)},
        }
    decode_ms = (time_module.perf_counter() - t_dec) * 1000.0

    # 2. Check window status early (still run fast detection/landmarks so live box tracks smoothly)
    win = attendance_service.window_status()
    extra_active = extra_attendance_service.is_enabled(db, hostel_id, now=win["now"])
    window_open = bool(extra_active or win.get("is_open"))

    # 3. CV pipeline: ROI-focused detection + landmarks + quality + (aligned ArcFace when window is open)
    cv_res = analyze_kiosk_frame_pixels(
        bgr, roi=roi, roi_cropped=roi_cropped, extract_embedding=window_open
    )
    active_roi = cv_res.get("roi") or normalize_roi_rect(roi)
    timings = dict(cv_res["timings"])
    timings["decode_ms"] = round(decode_ms, 2)

    status_code = cv_res["status"]

    if status_code == "no_face":
        _clear_active_track(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "IDLE",
            "event": "NO_FACE",
            "decision": "REJECTED",
            "matched": False,
            "message": "Searching for student face...",
            "track_id": None,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "roi": active_roi,
            "student": None,
            "bbox": None,
            "all_bboxes": [],
            "keypoints": None,
            "landmarks_106": None,
            "quality": None,
            "liveness": None,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    if status_code == "multiple_faces":
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "MULTIPLE_FACES",
            "event": "MULTIPLE_FACES",
            "decision": "REJECTED",
            "matched": False,
            "message": "Multiple faces detected — please scan one student at a time.",
            "track_id": None,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": cv_res["bbox"],
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": None,
            "landmarks_106": None,
            "quality": None,
            "liveness": None,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # Single face present: update IoU track
    box = cv_res["bbox"]
    norm_xyxy = (box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"])
    track_id = _assign_or_update_track(hostel_id, norm_xyxy, client_track_id)

    if status_code == "low_quality":
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "QUALITY_CHECK",
            "event": "LOW_QUALITY",
            "decision": "REJECTED",
            "matched": False,
            "message": cv_res.get("reason") or "Face quality insufficient — look straight at the camera.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": None,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # Window closed check: still provide live bbox & 106 landmarks with clear window status
    if not window_open:
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "OUTSIDE_WINDOW",
            "event": "ATTENDANCE_OUTSIDE_WINDOW",
            "decision": "REJECTED",
            "matched": False,
            "message": "Attendance window is closed — enable Timing Override to record attendance.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": None,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 4. Passive RGB Anti-Spoofing check
    t_live = time_module.perf_counter()
    liveness = hostel_liveness.evaluate_passive_liveness(
        cv_res.get("liveness_bgr", bgr),
        cv_res["bbox_xyxy"],
        camera_key=camera_key,
        track_id=track_id,
        enabled=settings.HOSTEL_KIOSK_LIVENESS_ENABLED,
    )
    timings["liveness_ms"] = (time_module.perf_counter() - t_live) * 1000.0

    if not liveness["passed"]:
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "SPOOF_SUSPECTED",
            "event": "SPOOF_SUSPECTED",
            "decision": "REJECTED",
            "matched": False,
            "message": "Live camera verification failed (screen/photo/replay cue detected). Present a live face.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 5. Hostel-scoped vectorized cosine matching against active students only
    t_match = time_module.perf_counter()
    active_ids = _active_student_ids_for_hostel(db, hostel_id)
    match = engine.identify_face(
        cv_res["embedding"],
        hostel_code,
        min_similarity=settings.FACE_MATCH_THRESHOLD,
        min_margin=settings.FACE_AMBIGUITY_MARGIN,
        active_student_ids=active_ids,
    )
    timings["match_ms"] = (time_module.perf_counter() - t_match) * 1000.0

    if match["reason"] in ("no_data", "below_threshold"):
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "UNKNOWN_FACE",
            "event": "UNKNOWN_FACE",
            "decision": "REJECTED",
            "matched": False,
            "message": "Unknown face — not registered in this hostel.",
            "track_id": track_id,
            "confidence": round(float(match["best_score"]), 4) if match.get("best_score") is not None else None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    if match["reason"] == "ambiguous":
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "AMBIGUOUS_FACE",
            "event": "AMBIGUOUS_FACE",
            "decision": "AMBIGUOUS",
            "matched": False,
            "message": "Uncertain match (multiple close candidates) — please reposition and face light.",
            "track_id": track_id,
            "confidence": round(float(match["best_score"]), 4) if match.get("best_score") is not None else None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    matched_pk = int(match["student_db_id"])
    student = (
        db.query(Student)
        .options(joinedload(Student.department), joinedload(Student.room))
        .filter(
            Student.id == matched_pk,
            Student.hostel_id == hostel_id,
            Student.active == True,  # noqa: E712
        )
        .first()
    )
    if not student:
        _reset_track_consensus(hostel_id)
        engine.invalidate_index(hostel_code)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "UNKNOWN_FACE",
            "event": "UNKNOWN_FACE",
            "decision": "REJECTED",
            "matched": False,
            "message": "Student record is inactive or does not belong to this hostel.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    confidence = round(float(match["best_score"]), 4)

    # 6. Student-specific hold check (ZERO global cooldown - only affects THIS same student!)
    held_summary = _get_student_hold(hostel_id, student.id)
    if held_summary is not None:
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "ALREADY_MARKED",
            "event": "ATTENDANCE_ALREADY_PRESENT",
            "decision": "ACCEPTED",
            "matched": True,
            "message": f"Already marked present today ({held_summary.get('attendance_time') or ''}) — please step aside.",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "student": held_summary,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 7. Fast track-bound multi-frame consensus (default 2 frames ~ 0.15-0.3s)
    required_frames = max(1, settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES)
    cnt, confirmed = _advance_track_consensus(hostel_id, track_id, student.id, required_frames)
    if not confirmed:
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "VERIFYING",
            "event": "AWAITING_CONSENSUS",
            "decision": "PENDING",
            "matched": False,
            "message": f"Verifying identity ({cnt}/{required_frames})...",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": cnt,
            "consistency_required": required_frames,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 8. Consensus reached -> attempt atomic DB attendance write
    outcome = attendance_service.try_record_attendance(db, student, confidence)
    att_time = outcome.get("attendance_time")
    att_date = outcome.get("attendance_date")
    att_type = outcome.get("attendance_type")

    if outcome["success"]:
        status_label = f"Present ({att_type})" if att_type else "Present"
        student_summary = _build_student_payload(student, status_label, att_type, att_time, att_date)
        _set_student_hold(
            hostel_id,
            student.id,
            _build_student_payload(student, "Already Marked", att_type, att_time, att_date),
            seconds=settings.HOSTEL_KIOSK_HOLD_DUPLICATE_SECONDS,
        )
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "ATTENDANCE_SAVED",
            "event": outcome["event"],
            "decision": "ACCEPTED",
            "matched": True,
            "message": "Attendance Marked Successfully — Please Move",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": cnt,
            "consistency_required": required_frames,
            "student": student_summary,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    if outcome["event"] == "ATTENDANCE_ALREADY_PRESENT":
        student_summary = _build_student_payload(student, "Already Marked", att_type, att_time, att_date)
        _set_student_hold(
            hostel_id,
            student.id,
            student_summary,
            seconds=settings.HOSTEL_KIOSK_HOLD_DUPLICATE_SECONDS,
        )
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "ALREADY_MARKED",
            "event": "ATTENDANCE_ALREADY_PRESENT",
            "decision": "ACCEPTED",
            "matched": True,
            "message": "Attendance already recorded for today — please step aside.",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": cnt,
            "consistency_required": required_frames,
            "student": student_summary,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # Window closed race during commit
    _reset_track_consensus(hostel_id)
    timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
    return {
        "state": "OUTSIDE_WINDOW",
        "event": outcome["event"],
        "decision": "REJECTED",
        "matched": False,
        "message": outcome.get("message") or "Attendance window is closed.",
        "track_id": track_id,
        "confidence": confidence,
        "consistency_count": 0,
        "consistency_required": required_frames,
        "student": None,
        "bbox": box,
        "all_bboxes": cv_res["all_bboxes"],
        "keypoints": cv_res["keypoints"],
        "landmarks_106": cv_res["landmarks_106"],
        "quality": cv_res["quality"],
        "liveness": liveness,
        "timings_ms": {k: round(v, 2) for k, v in timings.items()},
    }
