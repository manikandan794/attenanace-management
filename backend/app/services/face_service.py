from sqlalchemy.orm import Session

from app.config import get_settings
from app.face_recognition import engine
from app.models import FaceProfile, Hostel, Student

settings = get_settings()


def register_sample(db: Session, student: Student, image_data_url: str) -> dict:
    """
    Quality-gate one enrollment frame and, if accepted, store its
    embedding. Returns a machine-readable result:
      {"status": "REJECTED", "reason": "FACE_TOO_SMALL" | "BLURRY_IMAGE" |
                                        "MULTIPLE_FACES" | "NO_FACE" | "LOW_QUALITY" | "INVALID_IMAGE"}
      {"status": "ACCEPTED", "sample_count": int, "ready": bool}
    (section 19/21)
    """
    if not student.active:
        return {"status": "REJECTED", "reason": "INACTIVE_STUDENT", "detail": "Inactive students cannot register face samples."}

    try:
        bgr = engine.decode_data_url(image_data_url)
    except ValueError as e:
        return {"status": "REJECTED", "reason": "INVALID_IMAGE", "detail": str(e)}

    result = engine.analyze_frame(bgr)

    reason_map = {
        "no_face": "NO_FACE",
        "multiple_faces": "MULTIPLE_FACES",
        "low_quality": "LOW_QUALITY",
    }
    if result["status"] != "ok":
        return {"status": "REJECTED", "reason": reason_map.get(result["status"], "LOW_QUALITY"),
                "detail": result.get("reason")}

    hostel_code = student.hostel.hostel_code
    new_count = engine.append_embedding_sample(student.id, hostel_code, result["embedding"])

    profile = db.query(FaceProfile).filter(FaceProfile.student_id == student.id).first()
    if not profile:
        profile = FaceProfile(hostel_id=student.hostel_id, student_id=student.id)
        db.add(profile)

    profile.sample_count = new_count
    profile.ready = new_count >= settings.FACE_MIN_SAMPLES
    student.face_registered = profile.ready
    student.face_sample_count = new_count
    db.commit()

    return {"status": "ACCEPTED", "sample_count": new_count, "ready": profile.ready}


def delete_registration(db: Session, student: Student):
    engine.delete_samples(student.id, student.hostel.hostel_code)
    profile = db.query(FaceProfile).filter(FaceProfile.student_id == student.id).first()
    if profile:
        db.delete(profile)
    student.face_registered = False
    student.face_sample_count = 0
    db.commit()


def _active_student_ids_for_hostel(db: Session, hostel_code: str) -> set[int]:
    hostel = db.query(Hostel.id).filter(Hostel.hostel_code == hostel_code.upper()).first()
    if not hostel:
        return set()
    rows = db.query(Student.id).filter(
        Student.hostel_id == hostel[0],
        Student.active == True,  # noqa: E712
    ).all()
    return {row[0] for row in rows}


def identify(db: Session, hostel_code: str, image_data_url: str, camera_key: str = "default") -> dict:
    """
    Full pipeline: quality-gate the frame, run cosine-similarity
    identification scoped to active students in this hostel only, check
    per-student cooldown, and require multi-frame consensus before
    returning a confirmed match.
    """
    try:
        bgr = engine.decode_data_url(image_data_url)
    except ValueError:
        engine.reset_buffer(camera_key)
        return {"matched": False, "register_number": None, "name": None, "confidence": None,
                "decision": "REJECTED", "event": "INVALID_IMAGE", "_student_pk": None}
    frame = engine.analyze_frame(bgr)

    if frame["status"] != "ok":
        engine.reset_buffer(camera_key)
        event_map = {"no_face": "NO_FACE", "multiple_faces": "MULTIPLE_FACES", "low_quality": "LOW_QUALITY"}
        return {"matched": False, "register_number": None, "name": None, "confidence": None,
                "decision": "REJECTED", "event": event_map.get(frame["status"], "LOW_QUALITY"), "_student_pk": None}

    active_ids = _active_student_ids_for_hostel(db, hostel_code)
    match = engine.identify_face(
        frame["embedding"], hostel_code,
        min_similarity=settings.FACE_MATCH_THRESHOLD,
        min_margin=settings.FACE_AMBIGUITY_MARGIN,
        active_student_ids=active_ids,
    )

    if match["reason"] in ("no_data", "below_threshold"):
        engine.reset_buffer(camera_key)
        return {"matched": False, "register_number": None, "name": None, "confidence": None,
                "decision": "REJECTED", "event": "UNKNOWN_FACE", "_student_pk": None}

    if match["reason"] == "ambiguous":
        engine.reset_buffer(camera_key)
        return {"matched": False, "register_number": None, "name": None,
                "confidence": match["best_score"], "decision": "AMBIGUOUS", "event": "AMBIGUOUS_FACE", "_student_pk": None}

    matched_pk = match["student_db_id"]
    student = db.query(Student).filter(
        Student.id == matched_pk,
        Student.active == True,  # noqa: E712
    ).first()
    if not student or student.hostel.hostel_code.upper() != hostel_code.upper():
        engine.reset_buffer(camera_key)
        engine.invalidate_index(hostel_code)
        return {"matched": False, "register_number": None, "name": None, "confidence": None,
                "decision": "REJECTED", "event": "UNKNOWN_FACE", "_student_pk": None}

    # Per-(camera, student) cooldown: prevents rapid repeat DB writes for the
    # same student while allowing other students to use the same kiosk immediately.
    if engine.is_student_on_cooldown(camera_key, student.id):
        return {
            "matched": True,
            "register_number": student.register_number,
            "name": student.name,
            "confidence": match["best_score"],
            "decision": "ACCEPTED",
            "event": "ALREADY_PROCESSED_RECENTLY",
            "_student_pk": student.id,
        }

    # matched - but only commit after multi-frame consensus (section 20)
    confirmed = engine.register_frame_result(camera_key, student.id, settings.FACE_CONSISTENCY_FRAMES)
    if not confirmed:
        return {"matched": False, "register_number": None, "name": None,
                "confidence": match["best_score"], "decision": "PENDING", "event": "AWAITING_CONSENSUS",
                "_student_pk": None}

    engine.set_cooldown(camera_key, student.id, seconds=10)
    engine.reset_buffer(camera_key)

    return {"matched": True, "register_number": student.register_number, "name": student.name,
            "confidence": match["best_score"], "decision": "ACCEPTED", "event": "ATTENDANCE_SUCCESS",
            "_student_pk": student.id}
