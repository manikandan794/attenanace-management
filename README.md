# Hostel Management System - RRASE College of Engineering

Full-stack hostel management for **Boys** and **Girls** hostels: FastAPI +
SQLAlchemy backend, React + Vite frontend, face-recognition attendance/mess,
rooms, inventory, complaints, maintenance, leave, gate passes, visitors,
announcements, reporting (PDF/CSV/Excel), notifications, audit logging,
admin-controlled student registration with a self-service admission form,
and HTTPS LAN access for camera pages.

This is the **complete final project** (v2) - backend, frontend, and this
update's student-registration/HTTPS work combined into one deployable
unit. The backend's own detailed reference lives at
[`backend/README.md`](backend/README.md); this file covers the project
as a whole.

## What's new in this update (v2)

- **Register Number is now the primary student identity everywhere** -
  attendance, mess, complaints, maintenance, leave, gate passes, visitors,
  reports, PDF/CSV/Excel, notifications, audit logs, dashboards, and the
  admin student list all reference the same `register_number` field on
  one persistent `Student` row. The database column was renamed (not
  dropped and recreated) via an Alembic migration verified against real
  pre-existing data, so no register numbers were lost in the process.
- **Student accounts are admin-controlled**, not self-registered. Two
  paths, both auto-generating a unique temporary password (never a shared
  default, never stored in plaintext):
  1. Admin creates a student directly (`Students` page)
  2. Admin generates a **self-service registration link**, students fill
     in their own details + photo, and admin **approves** each submission
     before an actual login account is created (`Registration` page)
- **Forced password change on first login** - a student with a temporary
  password is routed straight to a change-password screen before they can
  reach anything else.
- **HTTPS LAN access** - `backend/scripts/generate_dev_cert.py` and
  `backend/scripts/run_https.py` give you a real (self-signed) HTTPS
  server bound to 0.0.0.0, with the machine's LAN IP baked into the
  certificate's SAN list and printed in the startup banner. The Vite dev
  server auto-detects the same certificate. **This was actually tested
  in this build environment** (uvicorn + Vite both verified serving real
  TLS on 127.0.0.1 and the detected LAN-style IP) - see "What's honestly
  not verified" below for what a real second device would still need to
  confirm.
- Searchable student picker (register number / name) replacing raw
  numeric-ID entry in the room-assignment flow.

## Project structure

```
hostel-management-system/
├── backend/            FastAPI app, SQLAlchemy models, Alembic migrations,
│                        pytest suite, its own README.md and Dockerfile
├── frontend/            React + Vite SPA, its own Dockerfile + nginx.conf
├── docker-compose.yml   Unified deployment: postgres + backend + frontend
├── .env.example          Root-level env template for docker-compose
└── README.md            This file
```

## Architecture at a glance

- **Backend**: `backend/app/` - FastAPI routes, SQLAlchemy models, Alembic
  migrations (`backend/migrations/`), the face-recognition engine
  (`backend/app/face_recognition/engine.py`), centralized attendance
  calculation (`backend/app/reports/attendance_report.py` - the one place
  present/absent/percentage math lives, reused by every dashboard/report/
  export), PDF/CSV/Excel generation, notification abstraction, audit log.
- **Frontend**: `frontend/src/` - a small, deliberate structure:
  - `api/` - one file per backend module, every function a thin wrapper
    around a real endpoint (no mock data anywhere)
  - `context/` - auth session (localStorage-backed JWT) and toast
    notifications
  - `components/` - reusable primitives (DataTable, Modal, Badge, layout)
  - `pages/admin/` and `pages/student/` - one file per screen
  - `hooks/` - `useApi` (loading/error/data pattern used on every page),
    `useCamera` (getUserMedia + frame capture, shared by attendance/mess/
    face-registration)
  - `utils/sound.js` - synthesized success/warning tones (Web Audio API,
    no external audio assets)
- **Face recognition performance**: the original single-hostel project's
  known slowness (7-8s before becoming usable after registration) was a
  **model-reload-per-request** problem. The current engine
  (`backend/app/face_recognition/engine.py`) loads the InsightFace/ArcFace
  model **once**, as a lazy singleton (`_get_face_app()`), and reuses it for
  every request thereafter - this was fixed back in Phase 1 of the backend
  build and is unchanged here. The embedding index is also cached in memory
  and only rebuilt when a registration actually changes it (`_get_index()` /
  `_bump_generation()`), not on every lookup.

## Prerequisites

- Python 3.11 (3.10-3.12 all work for the API itself; use 3.11 if you plan
  to install the face-recognition extras - see `backend/requirements.txt`)
- Node.js 20+ and npm
- Docker + Docker Compose (for containerized deployment)

## Local development (Windows, macOS, Linux)

### Backend

```
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS/Linux
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env          # Windows: copy | macOS/Linux: cp
alembic upgrade head
python scripts/seed.py
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```
Backend runs at `http://127.0.0.1:8001` - interactive docs at
`http://127.0.0.1:8001/api/docs`.

Seeded admin logins:

| Hostel | Username | Password |
|--------|----------|----------|
| Boys   | admin    | Boys123  |
| Girls  | admin    | Girls123 |

### Frontend

```
cd frontend
npm install
copy .env.example .env          # Windows: copy | macOS/Linux: cp
npm run dev
```
Frontend runs at `https://127.0.0.1:5174` and talks to the backend at
`http://localhost:8001` (set in `frontend/.env` via `VITE_API_BASE_URL`).

Open `https://127.0.0.1:5174` - you'll land on the RRASE College hostel
selection page.

## Running tests

```
cd backend
pytest tests/ -v
```
112 tests covering auth, hostel isolation, room occupancy/concurrency,
face-matching math, attendance window/duplicate/extra-mode logic, mess,
complaints/maintenance workflow, leave/gate-pass/visitor/announcement
flows, centralized report calculations, PDF/CSV/Excel generation, and
security (unauthorized access, tampered tokens, cross-hostel probing,
malicious uploads).

Frontend build check (also run before every deployment):
```
cd frontend
npm run build
```

## Building for production

```
cd frontend
npm run build          # outputs frontend/dist - a static bundle
```
The Docker image below does this automatically; run it manually only if
you want to inspect the bundle or serve it from something other than the
provided nginx container.

## HTTPS LAN access (camera pages need this)

Browsers block camera access (`getUserMedia`) on insecure HTTP origins
other than `localhost` - so testing attendance/mess/face-registration
from a phone on the same Wi-Fi/hotspot needs real HTTPS, not just a raw
IP over HTTP.

### 1. Generate a local certificate (once)

```
cd backend
pip install -r requirements.txt   # includes 'cryptography'
python scripts/generate_dev_cert.py
```
This writes `backend/certs/dev-cert.pem` / `dev-key.pem`, covering
`localhost`, `hostel.local`, `127.0.0.1`, and your machine's actual LAN IP
(auto-detected and printed to the console).

### 2. Run the backend over HTTPS

```
python scripts/run_https.py
```
Prints a startup banner with both URLs:
```
HOSTEL MANAGEMENT SYSTEM - BACKEND STARTING (HTTPS)
Local:  https://127.0.0.1:8443
LAN:    https://<your-detected-LAN-IP>:8443
```

### 3. Run the frontend over HTTPS

The Vite dev server auto-detects the same certificate (see
`frontend/vite.config.js`) - just run `npm run dev` as normal from
`frontend/` after generating the cert. Vite prints both a `Local` and a
`Network` URL; open the `Network` one from another device.

### 4. Trusting the certificate on a second device

The certificate is self-signed, so every browser will show a security
warning on first visit - this is expected, not a bug:
- **Windows/Mac/Linux browser**: click "Advanced" → "Proceed anyway" (or
  equivalent). For a warning-free experience, import `dev-cert.pem` into
  your OS/browser's trusted root store.
- **Android**: Settings → Security → "Install a certificate" → CA
  certificate, select `dev-cert.pem` (transfer it to the phone first).
- **iOS**: AirDrop or email `dev-cert.pem` to the phone, open it to
  install the profile, then enable full trust under Settings → General →
  About → Certificate Trust Settings.

### What was actually verified in this build environment

`scripts/generate_dev_cert.py` was run for real - the resulting
certificate's Subject Alternative Names were inspected with `openssl
x509` and confirmed correct. Both `scripts/run_https.py` (backend) and
`npm run dev` (frontend) were started for real and confirmed serving
genuine TLS via `curl -k` against 127.0.0.1 and the auto-detected IP.

**What was NOT verified**: an actual second physical device (phone) on a
real Wi-Fi/hotspot network connecting to either URL. This sandbox has no
real LAN and no second device to test from - the mechanism (cert SANs,
0.0.0.0 binding, Vite's `--host`) is the same mechanism that makes this
work in a real network, but you should confirm it yourself on your actual
network before relying on it.

## Docker deployment (recommended for production / TrueNAS SCALE)

```
cp .env.example .env            # fill in POSTGRES_PASSWORD, SECRET_KEY, JWT_SECRET_KEY
docker compose build
docker compose up -d
docker compose logs -f backend
docker compose logs -f frontend
```

- Frontend (nginx) is published on `http://<host>:8080` by default
  (`APP_PORT` in `.env`).
- The frontend container proxies `/api/` to the backend container over
  the internal Docker network (`frontend/nginx.conf`) - same-origin from
  the browser's perspective, so no CORS configuration is needed between
  them in production.
- Migrations and the idempotent seed run automatically when the backend
  container starts (see `backend/Dockerfile`).
- PostgreSQL data, uploads, face embeddings, generated reports, and
  backups are each on their own named Docker volume - never the
  container's ephemeral filesystem layer.

Stop everything:
```
docker compose down            # stops containers, keeps data
docker compose down -v         # also DELETES all volumes - careful
```

## TrueNAS SCALE deployment

1. In TrueNAS SCALE's Apps section, use **Custom App** / **Docker Compose**
   support (menu naming varies by SCALE version) and point it at this
   repo's `docker-compose.yml`.
2. Map each named volume (`hostel_postgres_data`, `hostel_uploads`,
   `hostel_face_data`, `hostel_reports`, `hostel_backups`) to a TrueNAS
   dataset under your pool - not to the app's ephemeral storage.
3. Set `POSTGRES_PASSWORD`, `SECRET_KEY`, `JWT_SECRET_KEY`, `CORS_ORIGINS`
   as environment variables in the TrueNAS app config.
4. Put TrueNAS's reverse proxy (or your own Traefik/nginx/Caddy) in front
   of the `frontend` service's published port for HTTPS - this project
   does not terminate TLS itself.
5. Schedule the daily absence-notification check and nightly backup as
   TrueNAS cron jobs - see `backend/README.md` for exact commands.

## Backup / restore

```
cd backend
python scripts/backup.py
python scripts/restore.py <backup_file> --yes-i-am-sure
```

## Troubleshooting

- **"Camera access was denied"** in the browser - attendance/mess/face
  registration all need `getUserMedia`, which browsers only grant on
  `https://` or `http://localhost`. If you're testing on another machine
  over plain HTTP, the browser will silently block the camera; use HTTPS
  (a reverse proxy in production) or `localhost` for local testing.
- **Frontend shows "Could not reach the server"** - check
  `frontend/.env`'s `VITE_API_BASE_URL` matches where the backend is
  actually running, and that the backend's `CORS_ORIGINS` includes the
  frontend's origin when they're on different hosts/ports in dev.
- **`alembic upgrade head` fails** - make sure `DATABASE_URL` in
  `backend/.env` is reachable; for Postgres, confirm the `db` container/
  service is healthy first (`docker compose ps`).
- **Face recognition never becomes "ready"** - registration needs at
  least `FACE_MIN_SAMPLES` (default 3) accepted samples per student; check
  `student.face_sample_count` via `/api/v1/auth/student/me` while testing.
- **onnxruntime/insightface install fails** - see the note at the top of
  `backend/requirements.txt`; the exact wheel available depends on your
  Python version. Use Python 3.11 if in doubt.

## Student registration architecture

Two ways a student account is created - both admin-controlled, both
auto-generate a unique temporary password (username = register number,
password = `app/security/password_gen.py`'s cryptographically random
generator, never a shared default):

1. **Direct creation** (`Admin → Students → + Register Student`) - admin
   types the details once, gets the temp password shown exactly one time.
2. **Self-service form + approval** (`Admin → Registration`) - admin
   generates a link (`/register/<unguessable-token>`), shares it with
   students, they submit their own details + photo, and the submission
   sits as `PENDING` until admin reviews and approves it - only approval
   creates the real login account. Rejected/pending submissions can never
   log in.

A student's temporary password forces a password-change screen on first
login (`ProtectedRoute` redirects there automatically) before anything
else in the app is reachable.

## What's honestly not verified in this environment

- Docker was written carefully and the compose YAML is syntax-validated,
  but there is no Docker daemon in the sandbox this project was built in -
  `docker compose up` has not actually been run. Test it yourself before
  trusting it in production.
- The InsightFace/ArcFace model was never downloaded or run against a
  real camera (no camera, no verified model download in this environment).
  The matching math (thresholds, ambiguity margin, multi-frame consensus)
  is fully unit-tested with synthetic embeddings; the frontend camera UI
  was built against the real API contract but not exercised against a
  live model.
- **No dedicated anti-spoofing/liveness model is included** - see the
  note at the top of `backend/app/face_recognition/engine.py` for exactly
  what protection exists (multi-frame consensus, quality gates) and what
  it does not protect against (a held-up printed photo or video replay).
- HTTPS/LAN mechanics (cert generation, TLS serving, LAN IP detection)
  were tested for real in this environment; an actual second physical
  device on a real network was not available to test from - see the
  "HTTPS LAN access" section above.
- No real concurrent-user load test was performed against the frontend +
  backend together - see `backend/README.md` for the single-request scale
  numbers that were actually measured (500/1000 students).
