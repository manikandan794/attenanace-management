def _admin_headers(client, hostel_code="BOYS"):
    pw = "Boys123" if hostel_code == "BOYS" else "Girls123"
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code, "username": "admin", "password": pw,
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_headers(client, hostel_code, student_id, password=None):
    # Admin-controlled creation (this project update, section 4/7) -
    # replaces the old free self-registration flow.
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
    body = r.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, r


# --- Leave ---

def test_leave_full_lifecycle_create_approve(client):
    student_headers = _student_headers(client, "BOYS", "LEAVE01")[0]
    create = client.post("/api/v1/leave", json={
        "from_date": "2026-10-01", "to_date": "2026-10-03", "reason": "Family function",
    }, headers=student_headers)
    assert create.status_code == 200
    assert create.json()["status"] == "PENDING"
    leave_id = create.json()["id"]

    admin_headers = _admin_headers(client)
    r = client.post(f"/api/v1/leave/{leave_id}/approve", json={"remarks": "Approved, safe travels"},
                     headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "APPROVED"

    mine = client.get("/api/v1/leave/me", headers=student_headers)
    assert mine.json()[0]["status"] == "APPROVED"


def test_leave_reject(client):
    student_headers = _student_headers(client, "BOYS", "LEAVE02")[0]
    create = client.post("/api/v1/leave", json={
        "from_date": "2026-11-01", "to_date": "2026-11-02", "reason": "Personal",
    }, headers=student_headers)
    leave_id = create.json()["id"]

    admin_headers = _admin_headers(client)
    r = client.post(f"/api/v1/leave/{leave_id}/reject", json={"remarks": "Exam period"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "REJECTED"


def test_leave_cannot_approve_twice(client):
    student_headers = _student_headers(client, "BOYS", "LEAVE03")[0]
    create = client.post("/api/v1/leave", json={
        "from_date": "2026-11-05", "to_date": "2026-11-06", "reason": "Personal",
    }, headers=student_headers)
    leave_id = create.json()["id"]

    admin_headers = _admin_headers(client)
    client.post(f"/api/v1/leave/{leave_id}/approve", json={}, headers=admin_headers)
    r = client.post(f"/api/v1/leave/{leave_id}/approve", json={}, headers=admin_headers)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "ALREADY_DECIDED"


def test_student_can_cancel_own_pending_leave(client):
    student_headers = _student_headers(client, "BOYS", "LEAVE04")[0]
    create = client.post("/api/v1/leave", json={
        "from_date": "2026-12-01", "to_date": "2026-12-02", "reason": "Trip",
    }, headers=student_headers)
    leave_id = create.json()["id"]

    r = client.post(f"/api/v1/leave/{leave_id}/cancel", headers=student_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELLED"


def test_girls_admin_cannot_approve_boys_leave(client):
    student_headers = _student_headers(client, "BOYS", "LEAVE05")[0]
    create = client.post("/api/v1/leave", json={
        "from_date": "2026-12-10", "to_date": "2026-12-11", "reason": "Trip",
    }, headers=student_headers)
    leave_id = create.json()["id"]

    girls_headers = _admin_headers(client, "GIRLS")
    r = client.post(f"/api/v1/leave/{leave_id}/approve", json={}, headers=girls_headers)
    assert r.status_code == 404


# --- Gate Pass ---

def test_gate_pass_lifecycle(client):
    student_headers = _student_headers(client, "BOYS", "GATE01")[0]
    create = client.post("/api/v1/gate-passes", json={
        "reason": "Doctor visit", "departure_time": "2026-09-10T10:00:00",
        "expected_return_time": "2026-09-10T13:00:00",
    }, headers=student_headers)
    assert create.status_code == 200
    gate_pass_id = create.json()["id"]

    admin_headers = _admin_headers(client)
    r = client.post(f"/api/v1/gate-passes/{gate_pass_id}/approve", json={}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "APPROVED"


def test_gate_pass_cancel_when_pending(client):
    student_headers = _student_headers(client, "BOYS", "GATE02")[0]
    create = client.post("/api/v1/gate-passes", json={
        "reason": "Shopping", "departure_time": "2026-09-11T10:00:00",
    }, headers=student_headers)
    gate_pass_id = create.json()["id"]

    r = client.post(f"/api/v1/gate-passes/{gate_pass_id}/cancel", headers=student_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELLED"


def test_gate_pass_cannot_cancel_after_approval(client):
    student_headers = _student_headers(client, "BOYS", "GATE03")[0]
    create = client.post("/api/v1/gate-passes", json={
        "reason": "Event", "departure_time": "2026-09-12T10:00:00",
    }, headers=student_headers)
    gate_pass_id = create.json()["id"]

    admin_headers = _admin_headers(client)
    client.post(f"/api/v1/gate-passes/{gate_pass_id}/approve", json={}, headers=admin_headers)

    r = client.post(f"/api/v1/gate-passes/{gate_pass_id}/cancel", headers=student_headers)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "CANNOT_CANCEL"


# --- Visitors ---

def test_admin_records_visitor_and_exit(client):
    student_headers, login = _student_headers(client, "BOYS", "VISIT01")
    me = client.get("/api/v1/auth/student/me", headers=student_headers).json()

    admin_headers = _admin_headers(client)
    r = client.post("/api/v1/visitors", json={
        "visitor_name": "Ramesh Kumar", "phone": "9999999999", "student_pk": me["id"], "purpose": "Family visit",
    }, headers=admin_headers)
    assert r.status_code == 200
    visitor_id = r.json()["id"]
    assert r.json()["exit_time"] is None

    exit_r = client.post(f"/api/v1/visitors/{visitor_id}/exit", json={}, headers=admin_headers)
    assert exit_r.status_code == 200
    assert exit_r.json()["exit_time"] is not None

    listing = client.get("/api/v1/visitors", headers=admin_headers)
    assert any(v["id"] == visitor_id for v in listing.json())


def test_student_cannot_record_own_visitor(client):
    student_headers = _student_headers(client, "BOYS", "VISIT02")[0]
    r = client.post("/api/v1/visitors", json={
        "visitor_name": "Someone", "student_pk": 1,
    }, headers=student_headers)
    assert r.status_code == 403  # student token rejected by admin-only dependency


# --- Announcements ---

def test_announcement_visible_to_students_in_same_hostel_only(client):
    admin_headers = _admin_headers(client, "BOYS")
    client.post("/api/v1/announcements", json={
        "title": "Hostel Day Celebration", "message": "Join us this Saturday!",
    }, headers=admin_headers)

    boys_student_headers = _student_headers(client, "BOYS", "ANNOUNCE01")[0]
    girls_student_headers = _student_headers(client, "GIRLS", "ANNOUNCE02")[0]

    boys_view = client.get("/api/v1/announcements/me", headers=boys_student_headers)
    girls_view = client.get("/api/v1/announcements/me", headers=girls_student_headers)

    assert any(a["title"] == "Hostel Day Celebration" for a in boys_view.json())
    assert not any(a["title"] == "Hostel Day Celebration" for a in girls_view.json())


def test_expired_announcement_not_shown_to_student(client):
    admin_headers = _admin_headers(client, "BOYS")
    client.post("/api/v1/announcements", json={
        "title": "Old Notice", "message": "This already expired",
        "expires_at": "2020-01-01T00:00:00",
    }, headers=admin_headers)

    student_headers = _student_headers(client, "BOYS", "ANNOUNCE03")[0]
    view = client.get("/api/v1/announcements/me", headers=student_headers)
    assert not any(a["title"] == "Old Notice" for a in view.json())


def test_deactivated_announcement_not_shown(client):
    admin_headers = _admin_headers(client, "BOYS")
    create = client.post("/api/v1/announcements", json={
        "title": "Temp Notice", "message": "Will be deactivated",
    }, headers=admin_headers)
    announcement_id = create.json()["id"]
    client.patch(f"/api/v1/announcements/{announcement_id}/deactivate", headers=admin_headers)

    student_headers = _student_headers(client, "BOYS", "ANNOUNCE04")[0]
    view = client.get("/api/v1/announcements/me", headers=student_headers)
    assert not any(a["title"] == "Temp Notice" for a in view.json())
