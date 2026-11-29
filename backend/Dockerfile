# Python 3.11 deliberately, not 3.12 - keeps onnxruntime/insightface wheel
# availability predictable once the face-recognition extras are installed
# (master prompt section 2: don't blindly pin a version that has no wheel
# for the target Python).
FROM python:3.11-slim AS base

# --- System dependencies ---
# libgl1/libglib2.0-0: required by opencv-python-headless at import time.
# curl: used by the container healthcheck.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# --- Python dependencies (cached layer - only reinstalls when requirements.txt changes) ---
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# --- Application code ---
COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts
COPY alembic.ini .

# --- Non-root user (section 50: no unnecessary privilege) ---
RUN useradd --create-home --shell /bin/bash hostelapp \
    && mkdir -p storage/uploads storage/face_data storage/reports storage/backups \
    && chown -R hostelapp:hostelapp /app

USER hostelapp

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

# Migrations run before the server starts (section 76) - single worker
# keeps in-process face-index caches, consensus/cooldown buffers, room
# locks, and rate-limit state consistent without external Redis.
CMD ["sh", "-c", "alembic upgrade head && python scripts/seed.py && uvicorn app.main:app --host 0.0.0.0 --port 8001 --workers 1"]
