"""
Lightweight passive RGB anti-spoofing (presentation attack detection) helpers
used strictly by the Hostel Face Attendance kiosk pipeline.

Honest capability & design notes:
- This module runs on standard 2D RGB webcam frames without IR/depth sensors or a
  separate trained neural PAD model in the bundle.
- It NEVER treats blinking, facial landmarks, or head movement alone as proof
  of genuine liveness.
- Instead, it evaluates multi-cue physical/imaging spoof indicators:
    1. Static-replay / frozen-buffer check across consecutive frames on the same
       face track (detects motionless digital replays or held identical buffers).
    2. Specular screen/gloss glare saturation ratio across the face crop.
    3. Periodic LCD/OLED screen Moire frequency spikes in 2D FFT magnitude.
    4. Rectangular device bezel / printed card frame lines wrapping the face.
    5. Severe flat-texture / chrominance washout collapse.
- Thresholds are tuned conservatively so genuine live webcam feeds (including
  students wearing glasses) are not falsely rejected while obvious screen glare,
  heavy moire, hard photo borders, or frozen replays are flagged.
"""
import threading
import time as time_module
from typing import Optional

import numpy as np

# Per-(camera_key, track_id) previous 64x64 normalized grayscale face crop for
# static-replay detection. Isolated from Mess Attendance and engine._recent_matches.
_prev_crop_lock = threading.Lock()
_prev_crops: dict[tuple[str, int], tuple[float, np.ndarray]] = {}
_TRACK_TTL_SECONDS = 4.0


def reset_liveness_track(camera_key: str, track_id: Optional[int] = None) -> None:
    with _prev_crop_lock:
        if track_id is None:
            keys = [k for k in _prev_crops if k[0] == camera_key]
            for k in keys:
                _prev_crops.pop(k, None)
        else:
            _prev_crops.pop((camera_key, int(track_id)), None)


def evaluate_passive_liveness(
    bgr_image: np.ndarray,
    bbox_xyxy: tuple[int, int, int, int],
    camera_key: str,
    track_id: Optional[int] = None,
    enabled: bool = True,
) -> dict:
    """
    Evaluate passive RGB spoof cues on a single detected face region.

    Returns:
      {
        "passed": bool,
        "mode": "passive_rgb_heuristics" | "disabled",
        "spoof_risk": float (0..1),
        "flags": list[str],
        "metrics": dict,
      }
    """
    if not enabled:
        return {
            "passed": True,
            "mode": "disabled",
            "spoof_risk": 0.0,
            "flags": [],
            "metrics": {},
        }

    import cv2

    h_img, w_img = bgr_image.shape[:2]
    x1, y1, x2, y2 = bbox_xyxy
    x1c, y1c = max(0, x1), max(0, y1)
    x2c, y2c = min(w_img, x2), min(h_img, y2)
    face_crop = bgr_image[y1c:y2c, x1c:x2c]
    if face_crop.size == 0:
        return {
            "passed": False,
            "mode": "passive_rgb_heuristics",
            "spoof_risk": 1.0,
            "flags": ["INVALID_CROP"],
            "metrics": {},
        }

    flags: list[str] = []
    risk = 0.0

    # 1. Specular screen / glossy print glare ratio (large blown-out white patches)
    hsv = cv2.cvtColor(face_crop, cv2.COLOR_BGR2HSV)
    glare_mask = (hsv[:, :, 2] >= 246) & (hsv[:, :, 1] <= 26)
    glare_ratio = float(np.mean(glare_mask))
    if glare_ratio >= 0.24:
        risk += 0.38
        flags.append("SCREEN_GLARE")

    # 2. Chrominance dynamic range (washed-out greyscale print / faded paper)
    ycrcb = cv2.cvtColor(face_crop, cv2.COLOR_BGR2YCrCb)
    chroma_std = float((np.std(ycrcb[:, :, 1]) + np.std(ycrcb[:, :, 2])) * 0.5)
    if chroma_std < 3.2:
        risk += 0.30
        flags.append("LOW_COLOR_DEPTH")

    # 3. High-frequency LCD Moire / periodic grid spike via 2D FFT on 96x96 gray face
    gray_small = cv2.cvtColor(cv2.resize(face_crop, (96, 96)), cv2.COLOR_BGR2GRAY)
    f_shift = np.fft.fftshift(np.fft.fft2(gray_small.astype(np.float32)))
    mag = np.log1p(np.abs(f_shift))
    cy, cx = 48, 48
    yy, xx = np.ogrid[:96, :96]
    dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    mid_high_band = mag[(dist >= 14.0) & (dist <= 42.0)]
    moire_peak_ratio = float(np.max(mid_high_band) / (np.mean(mid_high_band) + 1e-6)) if mid_high_band.size else 1.0
    if moire_peak_ratio >= 2.85:
        risk += 0.35
        flags.append("MOIRE_PATTERN")

    # 4. Rectangular device/photo border framing just outside the face bbox
    bw, bh = max(1, x2c - x1c), max(1, y2c - y1c)
    pad_x, pad_y = int(bw * 0.38), int(bh * 0.32)
    ox1, oy1 = max(0, x1c - pad_x), max(0, y1c - pad_y)
    ox2, oy2 = min(w_img, x2c + pad_x), min(h_img, y2c + pad_y)
    outer = bgr_image[oy1:oy2, ox1:ox2]
    border_score = 0.0
    if outer.shape[0] >= 40 and outer.shape[1] >= 40:
        outer_gray = cv2.cvtColor(outer, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(outer_gray, 90, 200)
        # Inspect edge density along top/bottom/left/right margins outside inner face
        oh, ow = edges.shape
        margin_h = max(4, oh // 6)
        margin_w = max(4, ow // 6)
        h_proj = np.max(np.mean(edges[:margin_h, :] > 0, axis=1))
        h_proj_bot = np.max(np.mean(edges[oh - margin_h :, :] > 0, axis=1))
        v_proj_l = np.max(np.mean(edges[:, :margin_w] > 0, axis=0))
        v_proj_r = np.max(np.mean(edges[:, ow - margin_w :] > 0, axis=0))
        strong_sides = sum(1 for v in (h_proj, h_proj_bot, v_proj_l, v_proj_r) if v >= 0.62)
        border_score = float(strong_sides)
        if strong_sides >= 3:
            risk += 0.42
            flags.append("FRAME_BORDER_DETECTED")

    # 5. Near-identical frozen-frame replay check across consecutive track frames
    frame_mad = None
    if track_id is not None:
        crop64 = cv2.resize(gray_small, (64, 64)).astype(np.float32)
        now = time_module.time()
        key = (camera_key, int(track_id))
        with _prev_crop_lock:
            stale = [k for k, (ts, _) in _prev_crops.items() if (now - ts) > _TRACK_TTL_SECONDS]
            for k in stale:
                _prev_crops.pop(k, None)
            prev = _prev_crops.get(key)
            _prev_crops[key] = (now, crop64)
        if prev is not None and (now - prev[0]) <= 1.5:
            frame_mad = float(np.mean(np.abs(crop64 - prev[1])))
            # Real camera feeds have subtle sensor noise / micro-shift (typically > 0.8),
            # whereas an identical static buffer replayed frame-to-frame is ~0.0.
            if frame_mad < 0.22:
                risk += 0.45
                flags.append("STATIC_FRAME_REPLAY")

    spoof_risk = min(1.0, round(risk, 4))
    passed = spoof_risk < 0.60

    return {
        "passed": passed,
        "mode": "passive_rgb_heuristics",
        "spoof_risk": spoof_risk,
        "flags": flags,
        "metrics": {
            "glare_ratio": round(glare_ratio, 4),
            "chroma_std": round(chroma_std, 2),
            "moire_peak_ratio": round(moire_peak_ratio, 2),
            "border_sides": int(border_score),
            "frame_mad": round(frame_mad, 3) if frame_mad is not None else None,
        },
    }
