import io
import os
import uuid

from fastapi import HTTPException, UploadFile, status

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5MB
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_DIMENSION = 1200  # longest edge, px - resized down if larger


async def validate_and_save_photo(upload: UploadFile, directory: str) -> str:
    """
    Validates an uploaded profile photo and saves it under `directory`
    with a safe, randomly-generated filename (never trusting the
    client-supplied filename - section 51). Returns the relative path.
    """
    if upload.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "INVALID_FILE_TYPE",
                              "message": "Only JPEG, PNG, or WEBP images are allowed."})

    raw = await upload.read()
    if len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "FILE_TOO_LARGE",
                              "message": f"Photo exceeds the {MAX_PHOTO_BYTES // (1024 * 1024)}MB limit."})

    try:
        from PIL import Image, UnidentifiedImageError
        img = Image.open(io.BytesIO(raw))
        img.verify()
        img = Image.open(io.BytesIO(raw)).convert("RGB")  # re-open: verify() consumes the buffer
    except Exception:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                             {"code": "INVALID_IMAGE", "message": "Could not read that image file."})

    # Downscale oversized photos rather than rejecting them outright -
    # friendlier for students photographing themselves on a phone.
    if max(img.size) > MAX_DIMENSION:
        img.thumbnail((MAX_DIMENSION, MAX_DIMENSION))

    os.makedirs(directory, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    full_path = os.path.join(directory, filename)
    img.save(full_path, format="JPEG", quality=87)

    return full_path


def serve_photo_file(photo_path: str | None, base_upload_dir: str):
    """
    Safely resolves and returns a FileResponse for an uploaded photo,
    guarding against directory traversal and missing files.
    """
    from fastapi.responses import FileResponse

    if not photo_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found")

    abs_base = os.path.abspath(base_upload_dir)
    abs_file = os.path.abspath(photo_path)

    # Security check: must reside inside base_upload_dir
    if not abs_file.startswith(abs_base) or not os.path.isfile(abs_file):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo file not found")

    ext = os.path.splitext(abs_file)[1].lower()
    media_type = "image/jpeg"
    if ext == ".png":
        media_type = "image/png"
    elif ext == ".webp":
        media_type = "image/webp"

    return FileResponse(abs_file, media_type=media_type)

