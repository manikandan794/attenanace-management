def _admin_headers(client, hostel_code="BOYS"):
    pw = "Boys123" if hostel_code == "BOYS" else "Girls123"
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code, "username": "admin", "password": pw,
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_headers(client, hostel_code, student_id, password=None):
    # Admin-controlled creation (this project update, section 4/7) -
    # replaces the old free self-registration flow. `password` param
    # kept for call-site compatibility but ignored: a temp password is
    # always auto-generated now.
    admin_login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code,
        "username": "admin",
        "password": "Boys123" if hostel_code == "BOYS" else "Girls123",
    })
    admin_hdrs = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    create = client.post("/api/v1/students", json={"register_number": student_id, "name": "Test Student"},
                         headers=admin_hdrs)
    temp_password = create.json()["temporary_password"]
    r = client.post("/api/v1/auth/student/login", json={
        "hostel_code": hostel_code, "register_number": student_id, "password": temp_password,
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# --- Dashboards ---

def test_admin_dashboard_returns_expected_shape(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/dashboard/admin", headers=headers)
    assert r.status_code == 200
    body = r.json()
    for key in ("total_students", "present", "absent", "attendance_percentage", "room_count"):
        assert key in body["overall"]
    assert "room_wise" in body


def test_student_dashboard_own_data_only(client):
    headers = _student_headers(client, "BOYS", "DASH01")
    r = client.get("/api/v1/dashboard/student", headers=headers)
    assert r.status_code == 200
    assert r.json()["profile"]["register_number"] == "DASH01"


# --- Reports: JSON/PDF/CSV/Excel ---

def test_attendance_report_json_today(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/reports/attendance?period=today", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert "overall" in body
    assert "students" in body
    assert "present_list" in body  # single-day period


def test_attendance_report_custom_range_requires_dates(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/reports/attendance?period=custom", headers=headers)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "CUSTOM_RANGE_REQUIRED"


def test_attendance_report_pdf_is_real_pdf(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/reports/attendance/pdf?period=today", headers=headers)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-"  # genuine PDF magic bytes, not HTML
    assert len(r.content) > 500


def test_attendance_report_csv_has_header_row(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/reports/attendance/csv?period=today", headers=headers)
    assert r.status_code == 200
    text = r.content.decode("utf-8")
    assert "register_number" in text.splitlines()[0]


def test_attendance_report_excel_is_real_xlsx(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/reports/attendance/excel?period=today", headers=headers)
    assert r.status_code == 200
    # XLSX files are zip archives - magic bytes 'PK'
    assert r.content[:2] == b"PK"

    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert "Summary" in wb.sheetnames
    assert "Student-wise Percentage" in wb.sheetnames


def test_room_report_json(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/reports/rooms", headers=headers)
    assert r.status_code == 200
    assert "total_rooms" in r.json()["summary"]


# --- Notifications ---

def test_absence_check_notifies_only_absent_students(client, db_session):
    from datetime import date
    from app.models import Hostel, Student, Attendance
    from datetime import time as dtime

    hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id
    present = Student(hostel_id=hostel_id, register_number="NOTIF-PRESENT", name="Present Kid",
                       active=True, parent_mobile="9000000001")
    absent = Student(hostel_id=hostel_id, register_number="NOTIF-ABSENT", name="Absent Kid",
                      active=True, parent_mobile="9000000002")
    db_session.add_all([present, absent])
    db_session.commit()
    db_session.refresh(present)

    today = date(2026, 9, 5)
    db_session.add(Attendance(hostel_id=hostel_id, student_id=present.id, attendance_date=today,
                               attendance_time=dtime(20, 0)))
    db_session.commit()

    headers = _admin_headers(client)
    r = client.post(f"/api/v1/notifications/absence-check?target_date={today.isoformat()}", headers=headers)
    assert r.status_code == 200
    body = r.json()
    notified_ids = {n["student_pk"] for n in body["results"]}
    assert absent.id in notified_ids
    assert present.id not in notified_ids


def test_absence_notification_disabled_without_provider(client, db_session):
    from datetime import date
    from app.models import Hostel, Student

    hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id
    student = Student(hostel_id=hostel_id, register_number="NOTIF-DISABLED", name="No Provider Kid",
                       active=True, parent_mobile="9000000003")
    db_session.add(student)
    db_session.commit()

    headers = _admin_headers(client)
    target = date(2026, 9, 6)
    r = client.post(f"/api/v1/notifications/absence-check?target_date={target.isoformat()}", headers=headers)
    result = next(n for n in r.json()["results"] if n["student_pk"] == student.id)
    # SMS_PROVIDER is empty in test settings - must be DISABLED, never a faked SENT.
    assert result["status"] == "DISABLED"


def test_absence_check_idempotent_no_duplicate_notifications(client, db_session):
    from datetime import date
    from app.models import Hostel, Student

    hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id
    student = Student(hostel_id=hostel_id, register_number="NOTIF-IDEMPOTENT", name="Repeat Kid", active=True)
    db_session.add(student)
    db_session.commit()

    headers = _admin_headers(client)
    target = date(2026, 9, 7)
    r1 = client.post(f"/api/v1/notifications/absence-check?target_date={target.isoformat()}", headers=headers)
    r2 = client.post(f"/api/v1/notifications/absence-check?target_date={target.isoformat()}", headers=headers)

    id1 = next(n["id"] for n in r1.json()["results"] if n["student_pk"] == student.id)
    id2 = next(n["id"] for n in r2.json()["results"] if n["student_pk"] == student.id)
    assert id1 == id2  # same notification record, not a second one


# --- Audit logs ---

def test_audit_log_records_admin_login(client):
    headers = _admin_headers(client)
    r = client.get("/api/v1/audit-logs?module=auth", headers=headers)
    assert r.status_code == 200
    assert any(a["action"] == "ADMIN_LOGIN" for a in r.json())


def test_girls_admin_cannot_see_boys_audit_logs(client):
    boys_headers = _admin_headers(client, "BOYS")
    girls_headers = _admin_headers(client, "GIRLS")

    boys_logs = client.get("/api/v1/audit-logs", headers=boys_headers).json()
    girls_logs = client.get("/api/v1/audit-logs", headers=girls_headers).json()

    boys_ids = {a["id"] for a in boys_logs}
    girls_ids = {a["id"] for a in girls_logs}
    assert boys_ids.isdisjoint(girls_ids)
