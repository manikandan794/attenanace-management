"""
Isolated, high-speed Mess Face Verification pipeline for Boys & Girls Hostels.

Reuses the upgraded Face Attendance CV helpers (`analyze_kiosk_frame_pixels`,
`hostel_liveness.evaluate_passive_liveness`, and `engine.identify_face`) while
maintaining completely independent track, liveness, and student-hold state from
Hostel Attendance so neither kiosk interferes with the other and Mess scans
never create or modify Attendance records.
"""
import threading
import time as time_module
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from app.attendance import hostel_liveness
from app.attendance.hostel_face_pipeline import (
    _active_student_ids_for_hostel,
    _bbox_iou,
    analyze_kiosk_frame_pixels,
    normalize_roi_rect,
)
from app.attendance.window import get_now
from app.config import get_settings
from app.face_recognition import engine
from app.models import Admin, Hostel, MessMeal, MessOverrideWindow, Student
from app.services import mess_service

settings = get_settings()

# ---------------------------------------------------------------------
# Per-hostel Mess Kiosk state (strictly isolated from Hostel Attendance)
# ---------------------------------------------------------------------

_mess_lock = threading.Lock()
_mess_track_seq: dict[int, int] = {}
_mess_active_track: dict[int, dict] = {}
_mess_student_hold: dict[tuple[int, int, str, int], dict] = {}  # (hostel_id, meal_id, meal_date_iso, student_id)
_mess_awaiting_exit: dict[int, int] = {}  # hostel_id -> last confirmed student_id waiting to exit zone

_TRACK_MATCH_TTL_SEC = 3.0


def reset_mess_kiosk_state(hostel_id: int, confirmed_student_pk: Optional[int] = None) -> None:
    """
    Clear active track and consensus state for one hostel's Mess Kiosk.
    When `confirmed_student_pk` is provided after operator confirmation, track that
    student's departure from the zone so they receive a calm "Please Move" prompt
    instead of a false "Food Already Collected" warning.
    """
    with _mess_lock:
        _mess_active_track.pop(hostel_id, None)
        if confirmed_student_pk is not None:
            _mess_awaiting_exit[hostel_id] = int(confirmed_student_pk)
        else:
            _mess_awaiting_exit.pop(hostel_id, None)
    hostel_liveness.reset_liveness_track(f"mess_kiosk:{hostel_id}")


def clear_mess_student_hold(
    hostel_id: int,
    meal_id: Optional[int] = None,
    student_id: Optional[int] = None,
    meal_date_iso: Optional[str] = None,
) -> None:
    """Clear Mess student-specific duplicate hold (used in tests or kiosk resets)."""
    with _mess_lock:
        keys = [
            k
            for k in _mess_student_hold
            if k[0] == hostel_id
            and (meal_id is None or k[1] == int(meal_id))
            and (meal_date_iso is None or k[2] == str(meal_date_iso))
            and (student_id is None or k[3] == int(student_id))
        ]
        for k in keys:
            _mess_student_hold.pop(k, None)


def _assign_or_update_track(
    hostel_id: int,
    norm_bbox_xyxy: tuple[float, float, float, float],
    client_track_id: Optional[int],
) -> int:
    now = time_module.time()
    with _mess_lock:
        prev = _mess_active_track.get(hostel_id)
        if prev and (now - prev["ts"]) <= _TRACK_MATCH_TTL_SEC:
            iou = _bbox_iou(prev["bbox"], norm_bbox_xyxy)
            if iou >= 0.25 or (client_track_id is not None and prev["track_id"] == client_track_id):
                prev["bbox"] = norm_bbox_xyxy
                prev["ts"] = now
                return prev["track_id"]

        next_id = _mess_track_seq.get(hostel_id, 0) + 1
        _mess_track_seq[hostel_id] = next_id
        _mess_active_track[hostel_id] = {
            "track_id": next_id,
            "bbox": norm_bbox_xyxy,
            "ts": now,
            "student_id": None,
            "count": 0,
        }
        return next_id


def _reset_track_consensus(hostel_id: int) -> None:
    with _mess_lock:
        tr = _mess_active_track.get(hostel_id)
        if tr:
            tr["student_id"] = None
            tr["count"] = 0


def _clear_active_track(hostel_id: int) -> None:
    with _mess_lock:
        _mess_active_track.pop(hostel_id, None)


def _advance_track_consensus(hostel_id: int, track_id: int, student_id: int, required_frames: int) -> tuple[int, bool]:
    with _mess_lock:
        tr = _mess_active_track.get(hostel_id)
        if not tr or tr["track_id"] != track_id:
            tr = {
                "track_id": track_id,
                "bbox": (0.0, 0.0, 0.0, 0.0),
                "ts": time_module.time(),
                "student_id": student_id,
                "count": 1,
            }
            _mess_active_track[hostel_id] = tr
            return 1, 1 >= required_frames

        if tr.get("student_id") == student_id:
            tr["count"] = int(tr.get("count", 0)) + 1
        else:
            tr["student_id"] = student_id
            tr["count"] = 1
        tr["ts"] = time_module.time()
        cnt = tr["count"]
        return cnt, cnt >= required_frames


def _get_student_hold(hostel_id: int, meal_id: int, meal_date_iso: str, student_id: int) -> Optional[dict]:
    now = time_module.time()
    key = (hostel_id, int(meal_id), meal_date_iso, int(student_id))
    with _mess_lock:
        entry = _mess_student_hold.get(key)
        if not entry:
            return None
        if now < entry["until"]:
            return entry["summary"]
        _mess_student_hold.pop(key, None)
        return None


def _set_student_hold(
    hostel_id: int, meal_id: int, meal_date_iso: str, student_id: int, summary: dict, seconds: int
) -> None:
    key = (hostel_id, int(meal_id), meal_date_iso, int(student_id))
    with _mess_lock:
        _mess_student_hold[key] = {
            "until": time_module.time() + max(1, seconds),
            "summary": summary,
        }


def _build_mess_student_payload(
    student: Student,
    meal_name: str,
    meal_status: str,
    txn_time: Optional[str],
    txn_date: Optional[str],
) -> dict:
    return {
        "student_pk": student.id,
        "register_number": student.register_number,
        "name": student.name,
        "department": student.department.name if student.department else None,
        "room_number": student.room.room_number if student.room_id and student.room else None,
        "has_photo": bool(student.photo_path),
        "meal_name": meal_name,
        "meal_status": meal_status,
        "transaction_time": txn_time,
        "transaction_date": txn_date,
    }


def process_mess_kiosk_frame(
    db: Session,
    admin: Admin,
    image_data_url: str,
    client_track_id: Optional[int] = None,
    roi: Optional[dict] = None,
    roi_cropped: bool = False,
) -> dict:
    res = _process_mess_kiosk_frame_impl(
        db, admin, image_data_url, client_track_id=client_track_id, roi=roi, roi_cropped=roi_cropped
    )
    if res.get("roi") is None:
        res["roi"] = normalize_roi_rect(roi)
    return res


def _process_mess_kiosk_frame_impl(
    db: Session,
    admin: Admin,
    image_data_url: str,
    client_track_id: Optional[int] = None,
    roi: Optional[dict] = None,
    roi_cropped: bool = False,
) -> dict:
    """
    Execute the complete high-speed Mess Kiosk face verification workflow for one frame.
    Never modifies Hostel Attendance state or tables.
    """
    t_total_start = time_module.perf_counter()
    hostel: Hostel = admin.hostel
    hostel_id = admin.hostel_id
    hostel_code = hostel.hostel_code
    camera_key = f"mess_kiosk:{hostel_id}"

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
            "active_meal_name": None,
            "student": None,
            "bbox": None,
            "all_bboxes": [],
            "keypoints": None,
            "landmarks_106": None,
            "quality": None,
            "liveness": None,
            "timings_ms": {
                "decode_ms": round((time_module.perf_counter() - t_dec) * 1000.0, 2),
                "total_ms": round((time_module.perf_counter() - t_total_start) * 1000.0, 2),
            },
        }
    decode_ms = (time_module.perf_counter() - t_dec) * 1000.0

    # 2. Validate active meal period + Asia/Kolkata business meal date
    business_now = get_now()
    active_meal: Optional[MessMeal] = mess_service.get_active_meal(db, hostel_id)
    active_meal_name = active_meal.name if active_meal else None
    if active_meal is not None:
        override_row = (
            db.query(MessOverrideWindow)
            .filter(MessOverrideWindow.hostel_id == hostel_id, MessOverrideWindow.enabled == True)  # noqa: E712
            .first()
        )
        effective_date = mess_service.effective_meal_date_for(active_meal, business_now, override_row=override_row)
    else:
        effective_date = business_now.date()
    effective_date_iso = effective_date.isoformat()

    # 3. CV pipeline: ROI-scoped SCRFD + 106 landmarks + quality + aligned ArcFace only when meal open
    cv_res = analyze_kiosk_frame_pixels(
        bgr, roi=roi, roi_cropped=roi_cropped, extract_embedding=bool(active_meal is not None)
    )
    active_roi = cv_res.get("roi") or normalize_roi_rect(roi)
    timings = dict(cv_res["timings"])
    timings["decode_ms"] = round(decode_ms, 2)

    status_code = cv_res["status"]

    if status_code == "no_face":
        _clear_active_track(hostel_id)
        with _mess_lock:
            was_awaiting = _mess_awaiting_exit.pop(hostel_id, None) is not None
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "IDLE",
            "event": "NO_FACE",
            "decision": "REJECTED",
            "matched": False,
            "message": "Ready for Next Student" if was_awaiting else "Searching for face...",
            "track_id": None,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal_name,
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
            "active_meal_name": active_meal_name,
            "student": None,
            "bbox": cv_res["bbox"],
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": None,
            "landmarks_106": None,
            "quality": None,
            "liveness": None,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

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
            "message": cv_res.get("reason") or "Poor face quality — look directly at the camera.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal_name,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": None,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # Meal period closed check (still sends live bbox & 106 landmarks for responsive HUD)
    if not active_meal:
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "OUTSIDE_WINDOW",
            "event": "NO_ACTIVE_MEAL",
            "decision": "REJECTED",
            "matched": False,
            "message": "Meal period closed — enable Timing Override or wait for next scheduled meal.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": None,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": None,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 4. Passive RGB Anti-Spoofing check isolated to mess_kiosk:<hostel_id>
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
            "message": "Live camera verification failed — present a real face.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal_name,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 5. Hostel-scoped vectorized matching against active eligible students only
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
            "message": "Unknown student — not registered or authorized in this hostel.",
            "track_id": track_id,
            "confidence": round(float(match["best_score"]), 4) if match.get("best_score") is not None else None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal_name,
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
            "message": "Uncertain face match — please look straight toward the camera.",
            "track_id": track_id,
            "confidence": round(float(match["best_score"]), 4) if match.get("best_score") is not None else None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal_name,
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
            "message": "Student account is inactive or unauthorized for this hostel.",
            "track_id": track_id,
            "confidence": None,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal_name,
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

    # 5b. Wait for previously confirmed student to clear the zone before resuming
    with _mess_lock:
        awaiting_exit_pk = _mess_awaiting_exit.get(hostel_id)
        if awaiting_exit_pk is not None and student.id != awaiting_exit_pk:
            # New student already entered cleanly; clear previous student's exit guard immediately
            _mess_awaiting_exit.pop(hostel_id, None)
            awaiting_exit_pk = None

    if awaiting_exit_pk is not None and student.id == awaiting_exit_pk:
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "WAITING_FOR_NEXT_STUDENT",
            "event": "WAIT_FOR_CLEAR",
            "decision": "PENDING",
            "matched": False,
            "message": "Please Move — Ready for Next Student",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": 0,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal.name,
            "roi": active_roi,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 6. Per-(hostel, meal, meal_date, student) hold check (ZERO global cooldown across students)
    held_summary = _get_student_hold(hostel_id, active_meal.id, effective_date_iso, student.id)
    if held_summary is not None:
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "ALREADY_RECORDED",
            "event": "MESS_ALREADY_USED",
            "decision": "ACCEPTED",
            "matched": True,
            "message": f"{active_meal.name} already recorded for {effective_date_iso} — please step aside.",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "consistency_required": settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES,
            "active_meal_name": active_meal.name,
            "effective_meal_date": effective_date_iso,
            "student": held_summary,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 7. Fast track-bound multi-frame consensus
    required_frames = max(1, settings.HOSTEL_KIOSK_CONSISTENCY_FRAMES)
    cnt, confirmed = _advance_track_consensus(hostel_id, track_id, student.id, required_frames)
    if not confirmed:
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "VERIFYING",
            "event": "AWAITING_CONSENSUS",
            "decision": "PENDING",
            "matched": False,
            "message": f"Recognizing face ({cnt}/{required_frames})...",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": cnt,
            "consistency_required": required_frames,
            "active_meal_name": active_meal.name,
            "student": None,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # 8. Consensus reached -> atomic DB MessTransaction save (DB duplicate protection enforced)
    outcome = mess_service.record_meal_transaction(
        db,
        student,
        active_meal,
        confidence,
        now=business_now,
        transaction_date=effective_date,
    )
    txn_time = outcome.get("transaction_time")
    txn_date = outcome.get("transaction_date")

    if outcome["success"]:
        student_summary = _build_mess_student_payload(
            student,
            active_meal.name,
            "Meal Access Granted",
            txn_time,
            txn_date,
        )
        _set_student_hold(
            hostel_id,
            active_meal.id,
            effective_date_iso,
            student.id,
            _build_mess_student_payload(student, active_meal.name, "Already Recorded", txn_time, txn_date),
            seconds=settings.HOSTEL_KIOSK_HOLD_DUPLICATE_SECONDS,
        )
        _reset_track_consensus(hostel_id)
        timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
        return {
            "state": "MESS_SAVED",
            "event": "MESS_SUCCESS",
            "decision": "ACCEPTED",
            "matched": True,
            "message": "Verification Successful — Please Move",
            "track_id": track_id,
            "confidence": confidence,
            "consistency_count": cnt,
            "consistency_required": required_frames,
            "active_meal_name": active_meal.name,
            "effective_meal_date": effective_date_iso,
            "student": student_summary,
            "bbox": box,
            "all_bboxes": cv_res["all_bboxes"],
            "keypoints": cv_res["keypoints"],
            "landmarks_106": cv_res["landmarks_106"],
            "quality": cv_res["quality"],
            "liveness": liveness,
            "timings_ms": {k: round(v, 2) for k, v in timings.items()},
        }

    # Duplicate transaction prevented by database UniqueConstraint
    student_summary = _build_mess_student_payload(
        student,
        active_meal.name,
        "Already Recorded",
        txn_time,
        txn_date,
    )
    _set_student_hold(
        hostel_id,
        active_meal.id,
        effective_date_iso,
        student.id,
        student_summary,
        seconds=settings.HOSTEL_KIOSK_HOLD_DUPLICATE_SECONDS,
    )
    _reset_track_consensus(hostel_id)
    timings["total_ms"] = round((time_module.perf_counter() - t_total_start) * 1000.0, 2)
    return {
        "state": "ALREADY_RECORDED",
        "event": "MESS_ALREADY_USED",
        "decision": "ACCEPTED",
        "matched": True,
        "message": f"{active_meal.name} already recorded for {effective_date_iso}.",
        "track_id": track_id,
        "confidence": confidence,
        "consistency_count": cnt,
        "consistency_required": required_frames,
        "active_meal_name": active_meal.name,
        "effective_meal_date": effective_date_iso,
        "student": student_summary,
        "bbox": box,
        "all_bboxes": cv_res["all_bboxes"],
        "keypoints": cv_res["keypoints"],
        "landmarks_106": cv_res["landmarks_106"],
        "quality": cv_res["quality"],
        "liveness": liveness,
        "timings_ms": {k: round(v, 2) for k, v in timings.items()},
    }
