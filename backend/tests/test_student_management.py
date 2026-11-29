from tests.conftest import admin_headers


def test_create_student_returns_temp_password_once(client):
    headers = admin_headers(client, "BOYS")
    r = client.post("/api/v1/students", json={"register_number": "418STU001", "name": "Student One"}, headers=headers)
    assert r.status_code == 201
    body = r.json()
    assert body["register_number"] == "418STU001"
    assert len(body["temporary_password"]) >= 8


def test_list_students_search_and_pagination(client):
    headers = admin_headers(client, "BOYS")
    for i in range(5):
        client.post("/api/v1/students", json={"register_number": f"418PAGE{i:03d}", "name": f"Page Student {i}"},
                     headers=headers)

    page1 = client.get("/api/v1/students?page=1&page_size=2&search=418PAGE", headers=headers)
    assert page1.status_code == 200
    body = page1.json()
    assert body["total"] >= 5
    assert len(body["students"]) == 2


def test_get_student_profile_detail(client):
    headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418PROF001", "name": "Profile Student"},
                          headers=headers)
    student_pk = create.json()["student_pk"]

    r = client.get(f"/api/v1/students/{student_pk}", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["register_number"] == "418PROF001"
    assert body["must_change_password"] is True
    assert "attendance_this_month" in body


def test_admin_reset_student_password(client):
    headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418RESET001", "name": "Reset Student"},
                          headers=headers)
    student_pk = create.json()["student_pk"]
    old_password = create.json()["temporary_password"]

    reset = client.post(f"/api/v1/students/{student_pk}/reset-password", headers=headers)
    assert reset.status_code == 200
    new_password = reset.json()["temporary_password"]
    assert new_password != old_password

    old_login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418RESET001", "password": old_password,
    })
    assert old_login.status_code == 401

    new_login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418RESET001", "password": new_password,
    })
    assert new_login.status_code == 200
    assert new_login.json()["must_change_password"] is True


def test_girls_admin_cannot_view_boys_student_profile(client):
    boys_headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418ISOL001", "name": "Isolation Student"},
                          headers=boys_headers)
    student_pk = create.json()["student_pk"]

    girls_headers = admin_headers(client, "GIRLS")
    r = client.get(f"/api/v1/students/{student_pk}", headers=girls_headers)
    assert r.status_code == 404


def test_student_cannot_create_other_students(client):
    from tests.conftest import create_and_login_student

    student_headers, _ = create_and_login_student(client, "BOYS", "418NOADMIN001")
    r = client.post("/api/v1/students", json={"register_number": "418SNEAKY", "name": "Sneaky"},
                     headers=student_headers)
    assert r.status_code == 403


def test_admin_change_own_password(client, db_session):
    from app.models import Admin
    from app.security.auth import hash_password

    headers = admin_headers(client, "BOYS")
    r = client.post("/api/v1/auth/admin/change-password",
                     json={"current_password": "Boys123", "new_password": "NewBoysPassword1"}, headers=headers)
    assert r.status_code == 200

    old_login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "Boys123",
    })
    assert old_login.status_code == 401

    new_login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "NewBoysPassword1",
    })
    assert new_login.status_code == 200

    # Restore directly via the DB (not the API): "Boys123" is only 7
    # characters, shorter than the 8-char minimum this endpoint now
    # enforces for NEW passwords, so the API itself can't set it back.
    # Other tests assume the seeded "Boys123" still works afterward.
    admin = db_session.query(Admin).filter(Admin.username == "admin").join(
        Admin.hostel
    ).filter_by(hostel_code="BOYS").first()
    admin.password_hash = hash_password("Boys123")
    db_session.commit()


def test_delete_student_without_history_permanently_deletes(client):
    headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418DEL001", "name": "Temp Test Student"},
                          headers=headers)
    assert create.status_code == 201
    student_pk = create.json()["student_pk"]

    del_res = client.delete(f"/api/v1/students/{student_pk}", headers=headers)
    assert del_res.status_code == 200
    del_body = del_res.json()
    assert del_body["action"] == "deleted"
    assert del_body["has_records"] is False

    # Confirm student no longer exists
    get_res = client.get(f"/api/v1/students/{student_pk}", headers=headers)
    assert get_res.status_code == 404


def test_delete_student_with_history_safely_archives(client, db_session):
    from app.models import Attendance
    import datetime

    headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418DEL002", "name": "History Student"},
                          headers=headers)
    assert create.status_code == 201
    student_pk = create.json()["student_pk"]

    # Insert historical record
    rec = Attendance(
        student_id=student_pk,
        hostel_id=1,
        attendance_date=datetime.date.today(),
        attendance_time=datetime.datetime.now().time(),
    )
    db_session.add(rec)
    db_session.commit()

    del_res = client.delete(f"/api/v1/students/{student_pk}", headers=headers)
    assert del_res.status_code == 200
    del_body = del_res.json()
    assert del_body["action"] == "deactivated"
    assert del_body["has_records"] is True

    # Account is preserved but inactive
    get_res = client.get(f"/api/v1/students/{student_pk}", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["active"] is False


def test_hostel_isolation_cannot_delete_other_hostel_student(client):
    boys_headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418DEL003", "name": "Boys Only Student"},
                          headers=boys_headers)
    student_pk = create.json()["student_pk"]

    girls_headers = admin_headers(client, "GIRLS")
    del_res = client.delete(f"/api/v1/students/{student_pk}", headers=girls_headers)
    assert del_res.status_code == 404


def test_student_cannot_delete_student(client):
    from tests.conftest import create_and_login_student

    boys_headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418DEL004", "name": "Target Student"},
                          headers=boys_headers)
    student_pk = create.json()["student_pk"]

    student_headers, _ = create_and_login_student(client, "BOYS", "418NOADMIN002")
    del_res = client.delete(f"/api/v1/students/{student_pk}", headers=student_headers)
    assert del_res.status_code == 403

