# Hostel Management System - Backend

Unified backend for BOYS and GIRLS hostels. FastAPI + SQLAlchemy + Alembic.
SQLite for local dev/test, PostgreSQL for production - same codebase, driven
by DATABASE_URL.

## Status: Phase 6 (Hardening) complete - PROJECT COMPLETE

All 6 phases done. 112/112 tests passing (102 + 10 new security tests).

### Phase 6 additions
- **Docker**: multi-stage-ready Dockerfile (Python 3.11-slim, matches the
  onnxruntime compatibility note in requirements.txt), non-root user,
  HEALTHCHECK, migrations+seed run automatically before the server starts
- **docker-compose.yml**: app + PostgreSQL, separate named volumes for
  Postgres data / uploads / face data / reports / backups (never the
  container filesystem layer), Postgres isolated on an internal-only
  network, health-checked startup ordering
- **Security hardening pass**: security response headers (X-Frame-Options,
  X-Content-Type-Options, etc), a best-effort in-process rate limiter
  (documented as a supplement to, not a replacement for, a reverse-proxy
  rate limiter in real production), face-image upload validation (8MB cap,
  structural image verification via Pillow before any processing - not
  just trusting the declared content type), 10 new security tests covering
  unauthorized access, cross-role tokens, tampered tokens, cross-hostel
  resource probing (404 not 403 - never confirms a resource exists in
  another hostel), malicious/oversized upload handling, and injection-style
  input
- **Backup/restore scripts**: `scripts/backup.py` / `scripts/restore.py` -
  pg_dump/pg_restore for PostgreSQL, sqlite3 `.backup` (not a raw file
  copy) for SQLite; restore requires an explicit `--yes-i-am-sure` flag
- **Scale testing**: `scripts/scale_test_seed.py` generates synthetic
  students (with realistic attendance history) for load testing, and is
  namespaced (`SCALE-TEST-` prefix) with its own cleanup command so it can
  never contaminate real data. Actually run and measured (not estimated)
  against this build on SQLite/single-request:

  | Endpoint | 500 students | 1000 students |
  |---|---|---|
  | Admin dashboard | 164ms | 203ms |
  | Attendance report (JSON, 30-day) | 45ms | 75ms |
  | Attendance report (PDF) | 144ms | 333ms |
  | Attendance report (Excel) | 177ms | 234ms |
  | Room list | 24ms | 24ms |

  These are single-request measurements on this sandbox's SQLite dev
  database, not a concurrent load test - they show the query/generation
  logic itself scales roughly linearly and stays fast, not what
  concurrent-user production throughput would be. For real capacity
  planning, load-test the deployed PostgreSQL + multi-worker setup
  directly (e.g. with `locust` or `k6`) before go-live.

### What's honestly NOT done in this build
- **Docker was never actually built or run** - there's no Docker daemon
  in this sandbox. The Dockerfile and docker-compose.yml are written
  carefully and the compose YAML is syntax-validated, but `docker compose
  up` has not been executed. **Run it yourself before trusting it in
  production.**
- **The InsightFace/ArcFace model was never downloaded or run against a
  real camera** (noted back in Phase 1) - no camera, no verified network
  path to the model pack here. Cosine-matching, thresholds, consensus, and
  hostel isolation are fully tested with synthetic embeddings; the actual
  "photo in, embedding out" step is not.
- **No reverse proxy / HTTPS termination is included** - document your own
  nginx/Caddy/TrueNAS-ingress config in front of the app container. The
  rate limiter and CORS config are written to cooperate with one, not to
  replace it.
- Load/concurrency testing under many simultaneous real users was not
  performed - only the single-request timings above and the in-process
  concurrency test for room assignment (Phase 2).

### Final verification checklist (master prompt section 81) - honest status

| Check | Status |
|---|---|
| Backend starts successfully | Verified (uvicorn boots, 56 endpoints) |
| Database initializes / migrations work | Verified (5 migrations, clean upgrade path, including data fix-up tested against real legacy rows) |
| Seed works, idempotent | Verified (re-run produces zero duplicates) |
| Boys/Girls admin login works | Verified (tested) |
| Student registration/login persists | Verified (tested) |
| Hostel isolation | Verified (tested extensively across every module) |
| Rooms load correctly, occupancy correct | Verified (tested for all 4 status states) |
| Staff rooms protected | Verified (tested) |
| Dynamic room creation | Verified (tested) |
| Room details / transfer | Verified (tested, history preserved) |
| Inventory | Verified (tested) |
| Face registration / recognition math | Verified via synthetic embeddings (tested) - **not verified against a real camera/model** |
| Attendance window, duplicate prevention, extra mode | Verified (tested) |
| Mess duplicate prevention | Verified (tested) |
| Complaints / maintenance / leave / gate pass / visitors / announcements | Verified (tested) |
| Dashboard statistics correct | Verified (tested) |
| Present+absent, year-wise, department-wise, student percentage reports | Verified (tested) |
| PDF / CSV / Excel | Verified (tested - real PDF magic bytes, real loadable XLSX) |
| Audit log | Verified (tested) |
| Security tests | Verified (10 tests: auth, tokens, cross-hostel, injection, upload limits) |
| 500+/1000-student scale | Verified with real measurements (see table above) - **not a concurrent load test** |
| Docker build/startup | **NOT verified - no Docker daemon available in this environment** |
| README complete | Yes, including this honest status table |

### Phase history

#### Phase 5 - Reporting + Dashboards + Exports + Notifications + Audit
- **Centralized attendance calculation service** (app/reports/attendance_report.py) -
  the ONE place present/absent/percentage math lives. Admin dashboard, JSON report,
  PDF, CSV, and Excel all call this same module, so numbers can never disagree
  between screens/exports (section 44)
- Report periods: today, week, month, previous_month, 2/3/4_months_ago, custom range
  - all resolved server-side in Asia/Kolkata calendar dates (section 39)
- Attendance report always includes BOTH present and absent students, never just
  present (tested explicitly - section 40); year-wise and department-wise summaries
  never mix students across groups (tested); student percentage uses DISTINCT
  attendance dates so repeated same-day recognition never inflates the count
- Real PDF via ReportLab (verified by magic bytes `%PDF-`, not HTML-as-PDF),
  real multi-sheet XLSX via OpenPyXL (verified by loading the actual workbook and
  checking sheet names), CSV export - all built from the same report dict
- Admin dashboard (overall + year-wise + department-wise + room-wise) and student
  dashboard (own profile + room + this month's attendance, own data only)
- Room occupancy report (summary + full room list)
- Parent absence notification: provider-agnostic abstraction that NEVER fakes a
  SENT status - if no SMS_PROVIDER is configured the app runs completely normally
  and every attempt is recorded as DISABLED (tested); deduplicated per
  student+date so re-running the daily check never double-notifies (tested);
  retry support for FAILED attempts
- Audit log listing endpoint, hostel-isolated (tested: Girls admin cannot see
  Boys audit entries)

#### Phase 4 - Leave + Gate Pass + Visitors + Announcements
- Leave requests and gate passes share one workflow service
  (PENDING -> APPROVED/REJECTED/CANCELLED); student can cancel only while
  still PENDING, admin approve/reject is one-shot (tested: approving twice
  is rejected with ALREADY_DECIDED)
- Visitor records are admin-entered only (a student cannot log their own
  visitor - tested, returns 403), with entry/exit timestamps
- Announcements: admin creates with optional expiry, students see only
  active + unexpired + own-hostel announcements (tested: expired,
  deactivated, and other-hostel announcements are all correctly filtered
  out of the student view)

#### Phase 3 - Mess + Complaints + Maintenance
- Mess: admin-configurable meal periods (name/time window/applicable days,
  not hardcoded to Breakfast/Lunch/Dinner), face-recognition kiosk marking
  reusing the same identification pipeline as attendance, DB-level
  duplicate-transaction prevention per student+meal+day
- Complaints: admin-configurable categories, student create/view-own,
  admin list/filter/assign/respond, enforced status workflow (OPEN ->
  IN_PROGRESS/RESOLVED/CLOSED, RESOLVED -> REOPENED/CLOSED, etc - invalid
  transitions like OPEN -> REOPENED are rejected with a clear error)
- Maintenance: linkable to a room, an inventory item, and/or a complaint;
  admin-only lifecycle (OPEN -> IN_PROGRESS -> RESOLVED/CLOSED) with cost
  and remarks tracking
- Seed script extended with default meal periods and complaint categories
  (idempotent, same pattern as before)

#### Phase 2 - Rooms + Inventory
- Room model fully built out (floor/block/room_type/capacity/staff_room/
  allocation_enabled/remarks) via an additive migration - existing room
  rows got safe defaults, and the three Boys staff rooms (111/211/311)
  were correctly re-flagged by a data fix-up step in that same migration
  (verified against genuinely pre-existing legacy rows, not just empty tables)
- occupied_count/available_count/status are computed live on every request,
  never stored - impossible for them to drift from reality
- Room CRUD, dynamic room creation (new rooms immediately appear in every
  listing/report), soft-deactivation only (history never lost)
- Room assignment: hostel match, active, staff-room block, capacity check -
  all enforced, with a documented ROOM_FULL / ALLOCATION_DISABLED /
  ROOM_INACTIVE error code contract
- Concurrency: two simultaneous assignment attempts at the last open bed -
  tested with real threads, exactly one succeeds, capacity never exceeded
- Room transfer with permanent history (RoomTransfer never deleted)
- Room details endpoint: occupants + inventory + transfer history in one call
- Room inventory: admin-defined requirement types (not hardcoded), per-room
  stock with condition tracking
- Found and fixed a real bug while seeding: room 111 was being silently
  dropped (it falls outside the 101-108 range, unlike 211/311 which sit
  inside their ranges) - the room list is now genuinely 49 rooms, not 48
  as the master prompt's own arithmetic assumed. See "Note on room count"
  below.

### Note on room count
Section 11 of the master prompt states the given ranges "produce 48
listed rooms, not 60." Counting 101-108 (8) + 201-220 (20) + 301-320 (20)
does equal 48 - but room 111 is explicitly listed as a fourth, separate
room number (unlike 211 and 311, which already fall inside their
respective ranges). Taken literally, the provided room numbers total 49,
not 48. Nothing has been invented - every one of the 49 rooms was
explicitly named in the prompt (101-108, 111, 201-220, 301-320) - but
flagging this discrepancy rather than silently picking one interpretation.

#### Phase 1 - Foundation
- Multi-tenant hostel isolation (`hostel_id` on every tenant table, enforced
  structurally via FK + re-validated on every authenticated request)
- Admin auth (per-hostel, bcrypt-hashed, lockout after 5 failed attempts,
  no public admin-registration endpoint)
- Student auth (persistent accounts, same student_id logging in again reuses
  the account rather than duplicating it, student_id unique per-hostel not
  globally)
- Departments / academic years as admin-editable rows, not hardcoded enums
- Room table (fully built out in Phase 2: floor/block/capacity/staff_room/
  allocation_enabled, live-computed occupancy)
- Audit log
- Face recognition engine (ported from the existing single-hostel project):
  quality gating, cosine-similarity identification scoped per-hostel,
  absolute threshold + ambiguity margin (never guesses), multi-frame
  consensus before committing a match
- Attendance: face-recognition-only marking (no manual "mark present" API
  exists anywhere), server-side timezone-aware window enforcement
  (Asia/Kolkata, 7-9 PM by default), DB-level duplicate-attendance
  prevention (unique constraint, safe under concurrent requests), admin-only
  Extra Attendance Mode toggle with audit trail
- 35 automated tests, all passing (auth, hostel isolation, face-matching
  math, attendance window/duplicate/extra-mode logic)

### Known limitation - read before deploying face recognition

The InsightFace/ArcFace model pack (~280MB, `buffalo_l`) is **not**
downloaded or exercised in this build environment - there's no camera and
no verified network path to the model release here. Everything **except**
the actual "given a real photo, produce a 512-d embedding" step is built
and tested: quality gating, cosine-similarity matching, threshold/margin
rejection, multi-frame consensus, and hostel isolation of embeddings are
all covered by `tests/test_face_engine.py` using synthetic vectors.
Before going live: `pip install -r requirements.txt` on a machine with
internet access once, then run the face registration flow against a real
camera to confirm `insightface`/`onnxruntime` initialize correctly on your
target OS/Python version.

## Local Windows setup

```
cd hostel_ms
python -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
alembic upgrade head
python scripts\seed.py
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
```
Open http://127.0.0.1:8001/api/docs for interactive API docs.
Stop with Ctrl+C. To reset the DEV database: delete `storage/hostel.db`
and re-run `alembic upgrade head` then `python scripts/seed.py`.

## Tests

```
pytest tests/ -v
```

## Default admin logins (seeded, change in production)

| Hostel | Username | Password |
|--------|----------|----------|
| Boys   | admin    | Boys123  |
| Girls  | admin    | Girls123 |

## Deployment

### Docker (local or any Docker host)
```
cp .env.example .env   # fill in SECRET_KEY, JWT_SECRET_KEY, POSTGRES_PASSWORD
docker compose build
docker compose up -d
docker compose logs -f app
docker compose down          # stop
docker compose down -v       # stop AND delete all volumes (careful - destroys data)
```
Migrations and the idempotent seed run automatically on container start
(see the Dockerfile CMD). The app is health-checked at `/health`.

### TrueNAS SCALE
1. Install the **Docker Compose** / **Custom App** feature in TrueNAS SCALE's
   Apps section (exact menu name varies by SCALE version - check Apps > Discover
   Apps > Custom App, or use the built-in Docker Compose support if available).
2. Point it at this repo's `docker-compose.yml`, or paste its contents into the
   custom compose editor.
3. Map each named volume (`hostel_postgres_data`, `hostel_uploads`,
   `hostel_face_data`, `hostel_reports`, `hostel_backups`) to a TrueNAS dataset
   under your pool, NOT to the app's ephemeral storage - this is what section 77
   requires and what makes upgrades/restarts safe.
4. Set `POSTGRES_PASSWORD`, `SECRET_KEY`, `JWT_SECRET_KEY`, and `CORS_ORIGINS`
   as environment variables in the TrueNAS app config - never commit real values.
5. Put TrueNAS's built-in reverse proxy (or your own Traefik/nginx/Caddy app) in
   front of the `app` service for HTTPS - this build does not terminate TLS
   itself.
6. Schedule `POST /api/v1/notifications/absence-check` as a TrueNAS cron job
   (see below) and `python scripts/backup.py` as a nightly backup job.

## Scheduling the daily absence check

`POST /api/v1/notifications/absence-check` is admin-triggered by design (no cron
infrastructure is assumed to exist on the deployment target). Point an OS-level
cron job / TrueNAS scheduled task at it once attendance closes each night, e.g.:
```
curl -X POST https://your-host/api/v1/notifications/absence-check \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```
Safe to run more than once for the same date - notifications are deduplicated
per student+date.
