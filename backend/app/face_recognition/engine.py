"""
Face recognition engine - ArcFace embeddings via InsightFace.

This is a direct port of the existing project's proven face_service.py
(reused per the project instructions rather than rewritten), adapted only
to:
  - read configuration from app.config.Settings instead of Flask's
    current_app
  - key embedding storage per-hostel (FACE_DATA_DIR/<hostel_code>/...)
    so a Boys student's embeddings can never be matched against Girls
    hostel students, keeping the false-match-prevention guarantee
    consistent with hostel isolation

FALSE-MATCH PREVENTION STRATEGY (identify_face() below) - unchanged from
the original design, and this is deliberate: it directly implements
master prompt sections 20/21/26.
  1. Absolute threshold: best match must clear FACE_MATCH_THRESHOLD or the
     result is "unknown" - never forced.
  2. Margin check: best match must beat the second-best DIFFERENT student
     by FACE_AMBIGUITY_MARGIN or the result is "ambiguous" - nobody is
     named.
  3. Multi-frame consensus (register_frame_result): several consecutive
     frames must agree on the SAME student before attendance commits.

ANTI-SPOOFING / PRESENTATION-ATTACK NOTE (honest limitation):
This build does NOT include a dedicated liveness/anti-spoofing model
(e.g. depth, blink-detection, or a trained PAD classifier) - none was
verified to install and run correctly in the environment this project
was built in, and shipping an unverified one would be worse than being
clear about the gap. What IS implemented and does help:
  - the multi-frame consensus above means a single static photo held up
    to the camera must produce the same match 3 frames in a row before
    anything is accepted, which a printed photo can usually still do,
    but raises the bar above a single-frame check
  - the quality gates (blur, minimum face size, exactly-one-face) reject
    the crude cases (low-res printouts, phone-screen glare, photos of
    photos at an angle)
  - what this does NOT protect against: a good printed photo or a video
    replay held steadily in front of the camera. If stronger protection
    is required, integrate a dedicated PAD model (e.g. Silent-Face-
    Anti-Spoofing or a depth-camera-based check) behind analyze_frame()
    below - the interface is designed so that slots in as an additional
    check before embedding extraction, without touching the matching
    logic above it.
"""
import base64
import io
import os
import threading
import time as time_module

os.environ.setdefault("NO_ALBUMENTATIONS_UPDATE", "1")

import numpy as np

from app.config import get_settings

settings = get_settings()

# ---------------------------------------------------------------------
# Engine setup (lazy singleton - loaded once, reused for every request,
# per section 22/23 performance requirements)
# ---------------------------------------------------------------------

_face_app = None
_face_app_lock = threading.Lock()


class FaceEngineSetupError(RuntimeError):
    """
    Raised when the InsightFace/ArcFace engine can't be initialized -
    almost always because the model pack hasn't been downloaded yet (one-
    time internet access required, then cached and fully offline) or a
    dependency (opencv/insightface/onnxruntime) is missing from this
    environment. Not a bug in this application's logic.
    """

    FIX_MESSAGE = (
        "The face recognition engine (InsightFace/ArcFace) could not be "
        "started. This usually means the ~280MB model pack has not been "
        "downloaded yet (needs internet access once; cached and fully "
        "offline afterward), or the environment is missing dependencies. "
        "Run: python -m pip install -r requirements.txt"
    )


def _build_ort_session_options():
    import onnxruntime as ort

    so = ort.SessionOptions()
    cpu_threads = min(8, max(2, os.cpu_count() or 4))
    so.intra_op_num_threads = cpu_threads
    so.inter_op_num_threads = 1
    so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return so


def _get_face_app():
    global _face_app
    if _face_app is not None:
        return _face_app
    with _face_app_lock:
        if _face_app is None:
            try:
                import cv2  # noqa: F401  (import-checked here, used below)
                from insightface.app import FaceAnalysis

                sess_options = _build_ort_session_options()
                try:
                    app_ = FaceAnalysis(
                        name="buffalo_l",
                        providers=["CPUExecutionProvider"],
                        allowed_modules=["detection", "recognition", "landmark_2d_106"],
                        sess_options=sess_options,
                    )
                except Exception:
                    app_ = FaceAnalysis(
                        name="buffalo_l",
                        providers=["CPUExecutionProvider"],
                        allowed_modules=["detection", "recognition"],
                        sess_options=sess_options,
                    )
                app_.prepare(ctx_id=0, det_size=(640, 640))
                _face_app = app_
            except Exception as e:
                raise FaceEngineSetupError(f"{FaceEngineSetupError.FIX_MESSAGE}\n(Details: {e})")
    return _face_app


def preload_face_app() -> bool:
    """Warm up InsightFace models, ONNX Runtime sessions, and hostel indexes."""
    try:
        from insightface.app.common import Face

        app_ = _get_face_app()
        dummy = np.zeros((256, 256, 3), dtype=np.uint8)
        det = app_.models.get("detection")
        if det is not None:
            det.detect(dummy, input_size=(384, 384))
        dummy_face = Face(
            bbox=np.array([48.0, 48.0, 176.0, 196.0], dtype=np.float32),
            kps=np.array([[88.0, 96.0], [136.0, 96.0], [112.0, 124.0], [92.0, 152.0], [132.0, 152.0]], dtype=np.float32),
            det_score=0.9,
        )
        lm = app_.models.get("landmark_2d_106")
        if lm is not None:
            lm.get(dummy, dummy_face)
        rec = app_.models.get("recognition")
        if rec is not None:
            rec.get(dummy, dummy_face)
        for code in ("BOYS", "GIRLS"):
            _get_index(code)
        return True
    except Exception:
        return False


def face_engine_available() -> bool:
    try:
        _get_face_app()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------
# Frame decoding + quality-gated analysis
# ---------------------------------------------------------------------

def decode_data_url(data_url: str):
    import cv2

    # Section 51: validate before doing anything expensive with untrusted
    # input - size cap and that it's actually a decodable image, not just
    # trusting the declared data: URL prefix.
    MAX_DECODED_BYTES = 8 * 1024 * 1024  # 8MB - generous for a single webcam frame

    if not isinstance(data_url, str) or not data_url:
        raise ValueError("Invalid base64 image data.")
    if "," in data_url:
        data_url = data_url.split(",", 1)[1]
    try:
        binary = base64.b64decode(data_url, validate=True)
    except Exception:
        raise ValueError("Invalid base64 image data.")

    if len(binary) > MAX_DECODED_BYTES:
        raise ValueError(f"Image exceeds maximum allowed size of {MAX_DECODED_BYTES // (1024 * 1024)}MB.")

    buf = np.frombuffer(binary, dtype=np.uint8)
    bgr = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if bgr is None or bgr.size == 0:
        raise ValueError("Could not decode image data.")
    return bgr


def analyze_frame(bgr_image, min_det_score=0.6, min_size_px=80, blur_variance_threshold=60.0):
    """
    Run detection + quality checks + embedding extraction on one frame.

    Returns a dict, one of:
      {"status": "no_face"}
      {"status": "multiple_faces"}
      {"status": "low_quality", "reason": "<human-readable reason>"}
      {"status": "ok", "embedding": <512-d float32 unit vector>, "det_score": float}

    Exactly one face is required to proceed past detection (section 19) -
    checked before any quality or identity logic runs.
    """
    import cv2

    app = _get_face_app()
    faces = app.get(bgr_image)

    if len(faces) == 0:
        return {"status": "no_face"}
    if len(faces) > 1:
        return {"status": "multiple_faces"}

    face = faces[0]

    if face.det_score is None or float(face.det_score) < min_det_score:
        return {"status": "low_quality", "reason": "Face detection confidence too low. Please face the camera directly."}

    bbox = face.bbox
    x1, y1, x2, y2 = int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3])
    width, height = x2 - x1, y2 - y1
    if width < min_size_px or height < min_size_px:
        return {"status": "low_quality", "reason": "Face is too small or too far from the camera."}

    h_img, w_img = bgr_image.shape[:2]
    x1c, y1c = max(0, x1), max(0, y1)
    x2c, y2c = min(w_img, x2), min(h_img, y2)
    crop = bgr_image[y1c:y2c, x1c:x2c]
    if crop.size == 0:
        return {"status": "low_quality", "reason": "Could not read the face region clearly."}

    gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    blur_variance = cv2.Laplacian(gray_crop, cv2.CV_64F).var()
    if blur_variance < blur_variance_threshold:
        return {"status": "low_quality", "reason": "Image is too blurry. Please hold steady and look at the camera."}

    embedding = face.normed_embedding
    if embedding is None or not np.all(np.isfinite(embedding)):
        return {"status": "low_quality", "reason": "Could not extract a reliable face signature. Please try again."}

    return {"status": "ok", "embedding": np.asarray(embedding, dtype=np.float32), "det_score": float(face.det_score)}


# ---------------------------------------------------------------------
# Per-student embedding storage - one .npy per (hostel, student db id)
#
# WORKER-SAFETY NOTE:
# _index_generation, _cached_*, and _recent_matches live in process memory.
# Running multiple Uvicorn workers (--workers > 1) splits these caches and
# consensus/cooldown buffers across processes. Keep --workers 1 unless you
# externalize consensus/cooldown/cache-invalidation to Redis (or similar).
# ---------------------------------------------------------------------

_index_lock = threading.Lock()
_index_generation: dict = {}          # per-hostel generation counter
_cached_generation: dict = {}
_cached_matrix: dict = {}
_cached_owner_ids: dict = {}


def _hostel_dir(hostel_code: str) -> str:
    return os.path.join(settings.FACE_DATA_DIR, hostel_code.upper())


def _bump_generation(hostel_code: str):
    key = hostel_code.upper()
    with _index_lock:
        _index_generation[key] = _index_generation.get(key, 0) + 1


def invalidate_index(hostel_code: str):
    """Invalidate the cached embedding matrix for a hostel (e.g. student deactivated)."""
    if hostel_code:
        _bump_generation(hostel_code)


def embeddings_path_for(student_db_id: int, hostel_code: str) -> str:
    return os.path.join(_hostel_dir(hostel_code), f"{int(student_db_id)}.npy")


def count_samples(student_db_id: int, hostel_code: str) -> int:
    path = embeddings_path_for(student_db_id, hostel_code)
    if not os.path.exists(path):
        return 0
    try:
        arr = np.load(path)
        if arr.size == 0 or arr.ndim not in (1, 2):
            return 0
        return 1 if arr.ndim == 1 else int(arr.shape[0])
    except Exception:
        return 0


def append_embedding_sample(student_db_id: int, hostel_code: str, embedding) -> int:
    """Append one accepted registration embedding; returns new total sample count."""
    directory = _hostel_dir(hostel_code)
    os.makedirs(directory, exist_ok=True)
    path = embeddings_path_for(student_db_id, hostel_code)
    row = np.asarray(embedding, dtype=np.float32).reshape(1, -1)
    if os.path.exists(path):
        try:
            existing = np.load(path)
            if existing.ndim == 1:
                existing = existing.reshape(1, -1)
            if existing.ndim == 2 and existing.shape[1] == row.shape[1] and existing.size > 0:
                arr = np.vstack([existing, row])
            else:
                arr = row
        except Exception:
            arr = row
    else:
        arr = row
    np.save(path, arr)
    _bump_generation(hostel_code)
    return int(arr.shape[0])


def delete_samples(student_db_id: int, hostel_code: str):
    path = embeddings_path_for(student_db_id, hostel_code)
    if os.path.exists(path):
        os.remove(path)
    _bump_generation(hostel_code)


def _rebuild_index(hostel_code: str):
    directory = _hostel_dir(hostel_code)
    vectors, owners = [], []
    expected_dim = None
    if os.path.isdir(directory):
        for fname in sorted(os.listdir(directory)):
            if not fname.endswith(".npy"):
                continue
            stem = fname[:-4]
            if not stem.isdigit():
                continue
            student_db_id = int(stem)
            try:
                arr = np.load(os.path.join(directory, fname))
            except Exception:
                continue
            if not isinstance(arr, np.ndarray) or arr.size == 0 or arr.ndim not in (1, 2):
                continue
            if arr.ndim == 1:
                arr = arr.reshape(1, -1)
            if not np.all(np.isfinite(arr)):
                continue
            if expected_dim is None:
                expected_dim = arr.shape[1]
            elif arr.shape[1] != expected_dim:
                continue
            for row in arr:
                norm = float(np.linalg.norm(row))
                if norm <= 0.0:
                    continue
                vectors.append(row if abs(norm - 1.0) < 1e-4 else (row / norm))
                owners.append(student_db_id)
    if not vectors:
        return None, None
    return np.vstack(vectors).astype(np.float32), np.array(owners, dtype=np.int64)


def _get_index(hostel_code: str):
    key = hostel_code.upper()
    with _index_lock:
        gen = _index_generation.get(key, 0)
        if _cached_generation.get(key) != gen:
            matrix, owners = _rebuild_index(key)
            _cached_matrix[key] = matrix
            _cached_owner_ids[key] = owners
            _cached_generation[key] = gen
        return _cached_matrix.get(key), _cached_owner_ids.get(key)


# ---------------------------------------------------------------------
# Identification (the false-match-prevention core)
# ---------------------------------------------------------------------

def identify_face(
    embedding,
    hostel_code: str,
    min_similarity: float,
    min_margin: float,
    active_student_ids: set[int] | None = None,
) -> dict:
    """
    Compare one query embedding against active registered students' stored
    embeddings *within this hostel only* using cosine similarity (a single
    vectorized matrix multiply).

    When `active_student_ids` is provided, inactive/archived students are
    excluded before similarity scoring so they can never be matched or
    interfere with ambiguity margins.
    """
    matrix, owners = _get_index(hostel_code)
    if matrix is None or owners is None or len(owners) == 0:
        return {"student_db_id": None, "reason": "no_data", "best_score": None, "second_score": None}

    if active_student_ids is not None:
        if not active_student_ids:
            return {"student_db_id": None, "reason": "no_data", "best_score": None, "second_score": None}
        mask = np.isin(owners, list(active_student_ids))
        if not np.any(mask):
            return {"student_db_id": None, "reason": "no_data", "best_score": None, "second_score": None}
        matrix = matrix[mask]
        owners = owners[mask]

    query = np.asarray(embedding, dtype=np.float32).reshape(-1)
    if matrix.shape[1] != query.shape[0]:
        return {"student_db_id": None, "reason": "no_data", "best_score": None, "second_score": None}

    sims = matrix @ query

    best_per_student = {}
    for sim, owner in zip(sims.tolist(), owners.tolist()):
        if owner not in best_per_student or sim > best_per_student[owner]:
            best_per_student[owner] = sim

    ranked = sorted(best_per_student.items(), key=lambda kv: kv[1], reverse=True)
    best_id, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else -1.0

    if best_score < min_similarity:
        return {"student_db_id": None, "reason": "below_threshold",
                "best_score": best_score, "second_score": second_score}

    if (best_score - second_score) < min_margin:
        return {"student_db_id": None, "reason": "ambiguous",
                "best_score": best_score, "second_score": second_score}

    return {"student_db_id": best_id, "reason": "matched",
            "best_score": best_score, "second_score": second_score}


# ---------------------------------------------------------------------
# Multi-frame consensus + per-student post-success cooldown (in-memory)
# ---------------------------------------------------------------------

_recent_matches: dict = {}
_buffer_lock = threading.Lock()
_BUFFER_TTL_SECONDS = 8


def _cleanup_buffer_unlocked(key):
    entry = _recent_matches.get(key)
    if not entry:
        return
    if entry.get("confirmed_until"):
        return
    if (time_module.time() - entry.get("ts", 0)) > _BUFFER_TTL_SECONDS:
        _recent_matches.pop(key, None)


def register_frame_result(key, student_db_id, required_count: int) -> bool:
    """
    Track consecutive matching frames for `student_db_id` under `key`.
    True once `required_count` consecutive frames named the SAME student;
    a differing student restarts the count from zero.
    """
    with _buffer_lock:
        _cleanup_buffer_unlocked(key)
        entry = _recent_matches.get(key)
        if entry and entry.get("label") == student_db_id and not entry.get("confirmed_until"):
            entry["count"] = entry.get("count", 0) + 1
            entry["ts"] = time_module.time()
        else:
            entry = {"label": student_db_id, "count": 1, "ts": time_module.time()}
        _recent_matches[key] = entry
        return entry["count"] >= required_count


def reset_buffer(key):
    with _buffer_lock:
        _recent_matches.pop(key, None)


def _cooldown_key(camera_key, student_db_id: int):
    return (camera_key, int(student_db_id))


def set_cooldown(key, student_db_id, seconds):
    """Set a per-(camera, student) cooldown so other students are never blocked."""
    cd_key = _cooldown_key(key, student_db_id)
    with _buffer_lock:
        _recent_matches[cd_key] = {
            "label": int(student_db_id),
            "count": 0,
            "ts": time_module.time(),
            "confirmed_until": time_module.time() + seconds,
        }


def is_student_on_cooldown(key, student_db_id: int) -> bool:
    cd_key = _cooldown_key(key, student_db_id)
    with _buffer_lock:
        entry = _recent_matches.get(cd_key)
        if not entry or not entry.get("confirmed_until"):
            return False
        if time_module.time() < entry["confirmed_until"]:
            return True
        _recent_matches.pop(cd_key, None)
        return False


def get_cooldown_student(key):
    """Deprecated legacy helper retained for compatibility; returns None."""
    return None
