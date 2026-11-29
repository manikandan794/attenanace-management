import pytest


def test_boys_admin_login_success(client):
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "Boys123",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["hostel_code"] == "BOYS"
    assert body["access_token"]


def test_girls_admin_login_success(client):
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "GIRLS", "username": "admin", "password": "Girls123",
    })
    assert r.status_code == 200
    assert r.json()["hostel_code"] == "GIRLS"


def test_admin_login_wrong_password(client):
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "wrong-password",
    })
    assert r.status_code == 401


def test_admin_cannot_use_others_hostel_password(client):
    # Boys admin password must not work against the Girls hostel account.
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "GIRLS", "username": "admin", "password": "Boys123",
    })
    assert r.status_code == 401


def test_admin_login_unknown_hostel(client):
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "MARS", "username": "admin", "password": "whatever",
    })
    assert r.status_code == 404


def test_admin_lockout_after_repeated_failures(client, db_session):
    from app.models import Admin

    for _ in range(5):
        client.post("/api/v1/auth/admin/login", json={
            "hostel_code": "BOYS", "username": "admin", "password": "wrong",
        })
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "Boys123",
    })
    assert r.status_code == 429

    # Clean up so later tests reusing the BOYS admin aren't affected by
    # this test's lockout - each test should be independent of ordering.
    admin = db_session.query(Admin).filter(Admin.username == "admin").join(
        Admin.hostel
    ).filter_by(hostel_code="BOYS").first()
    admin.failed_login_attempts = 0
    admin.locked_until = None
    db_session.commit()


def test_no_public_admin_registration_endpoint(client):
    # Section 6: there must be no way to create an admin via the public API.
    r = client.post("/api/v1/auth/admin/register", json={})
    assert r.status_code == 404


def test_student_created_by_admin_and_login_with_temp_password(client):
    from tests.conftest import admin_headers

    headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418AUTH001", "name": "Arun Kumar"},
                          headers=headers)
    assert create.status_code == 201
    temp_password = create.json()["temporary_password"]
    assert temp_password  # shown exactly once, in this response

    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418AUTH001", "password": temp_password,
    })
    assert login.status_code == 200
    assert login.json()["must_change_password"] is True

    r2 = client.get("/api/v1/auth/student/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert r2.status_code == 200
    assert r2.json()["register_number"] == "418AUTH001"
    assert r2.json()["must_change_password"] is True


def test_student_must_change_password_flow(client):
    from tests.conftest import admin_headers

    headers = admin_headers(client, "BOYS")
    create = client.post("/api/v1/students", json={"register_number": "418AUTH002", "name": "Second Student"},
                          headers=headers)
    temp_password = create.json()["temporary_password"]

    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418AUTH002", "password": temp_password,
    })
    student_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # First change: no current_password required, since the temp password
    # already proved identity at login.
    change = client.post("/api/v1/auth/student/change-password",
                          json={"new_password": "MyOwnPassword1"}, headers=student_headers)
    assert change.status_code == 200

    me = client.get("/api/v1/auth/student/me", headers=student_headers)
    assert me.json()["must_change_password"] is False

    # Second change: now current_password IS required.
    bad_change = client.post("/api/v1/auth/student/change-password",
                              json={"new_password": "AnotherPassword2"}, headers=student_headers)
    assert bad_change.status_code == 401

    good_change = client.post("/api/v1/auth/student/change-password",
                               json={"current_password": "MyOwnPassword1", "new_password": "AnotherPassword2"},
                               headers=student_headers)
    assert good_change.status_code == 200


def test_duplicate_register_number_rejected(client):
    from tests.conftest import admin_headers

    headers = admin_headers(client, "BOYS")
    client.post("/api/v1/students", json={"register_number": "418AUTH003", "name": "Student A"}, headers=headers)
    r = client.post("/api/v1/students", json={"register_number": "418AUTH003", "name": "Student A Again"},
                     headers=headers)
    assert r.status_code == 409


def test_same_register_number_allowed_across_different_hostels(client):
    from tests.conftest import admin_headers

    boys = client.post("/api/v1/students", json={"register_number": "418SHARED01", "name": "Boy"},
                        headers=admin_headers(client, "BOYS"))
    girls = client.post("/api/v1/students", json={"register_number": "418SHARED01", "name": "Girl"},
                         headers=admin_headers(client, "GIRLS"))
    assert boys.status_code == 201
    assert girls.status_code == 201


def test_student_login_wrong_password(client):
    from tests.conftest import admin_headers

    client.post("/api/v1/students", json={"register_number": "418AUTH004", "name": "Third"},
                headers=admin_headers(client, "BOYS"))
    r = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418AUTH004", "password": "definitely-wrong",
    })
    assert r.status_code == 401


def test_no_public_student_self_registration_endpoint(client):
    # Section 4: students no longer create arbitrary accounts themselves.
    r = client.post("/api/v1/auth/student/register", json={})
    assert r.status_code == 404


def test_hostel_isolation_admin_token_cannot_access_student_route(client):
    admin_login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "Boys123",
    })
    token = admin_login.json()["access_token"]
    r = client.get("/api/v1/auth/student/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_hostel_isolation_student_token_cannot_access_admin_route(client):
    from tests.conftest import admin_headers

    create = client.post("/api/v1/students", json={"register_number": "418GIRL001", "name": "Girl One"},
                          headers=admin_headers(client, "GIRLS"))
    temp_password = create.json()["temporary_password"]
    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "GIRLS", "register_number": "418GIRL001", "password": temp_password,
    })
    token = login.json()["access_token"]
    r = client.get("/api/v1/auth/admin/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_no_token_rejected(client):
    r = client.get("/api/v1/auth/admin/me")
    assert r.status_code == 401


def test_invalid_token_rejected(client):
    r = client.get("/api/v1/auth/admin/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401


def test_health_and_ready(client):
    assert client.get("/health").status_code == 200
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["database"] is True


def test_admin_refresh_token_flow(client):
    login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "Boys123",
    })
    assert login.status_code == 200
    login_data = login.json()
    assert "access_token" in login_data
    assert "refresh_token" in login_data
    assert "refresh_token" in client.cookies

    # Refresh via cookie
    r_refresh = client.post("/api/v1/auth/refresh")
    assert r_refresh.status_code == 200
    refresh_data = r_refresh.json()
    assert refresh_data["access_token"]
    assert refresh_data["hostel_code"] == "BOYS"

    # Refresh via JSON body
    client.cookies.clear()
    r_body = client.post("/api/v1/auth/refresh", json={"refresh_token": login_data["refresh_token"]})
    assert r_body.status_code == 200
    assert r_body.json()["access_token"]


def test_student_refresh_token_flow(client):
    from tests.conftest import admin_headers
    create = client.post("/api/v1/students", json={"register_number": "418BOYREF01", "name": "Boy Ref"},
                          headers=admin_headers(client, "BOYS"))
    temp_password = create.json()["temporary_password"]
    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418BOYREF01", "password": temp_password,
    })
    assert login.status_code == 200
    login_data = login.json()
    assert login_data["refresh_token"]

    r_refresh = client.post("/api/v1/auth/refresh", json={"refresh_token": login_data["refresh_token"]})
    assert r_refresh.status_code == 200
    assert r_refresh.json()["hostel_code"] == "BOYS"


def test_refresh_token_validation_and_type_checks(client):
    # Cannot use access token as refresh token
    login = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "Boys123",
    })
    access_token = login.json()["access_token"]
    refresh_token = login.json()["refresh_token"]

    client.cookies.clear()
    # Sending access token to /refresh should be rejected with 401
    r_bad_type = client.post("/api/v1/auth/refresh", json={"refresh_token": access_token})
    assert r_bad_type.status_code == 401

    # Sending refresh token to standard authenticated route should be rejected with 401
    r_bad_access = client.get("/api/v1/auth/admin/me", headers={"Authorization": f"Bearer {refresh_token}"})
    assert r_bad_access.status_code == 401

    # Logout clears cookie
    client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin", "password": "Boys123",
    })
    assert client.cookies.get("refresh_token") is not None
    r_logout = client.post("/api/v1/auth/logout")
    assert r_logout.status_code == 200
    assert client.cookies.get("refresh_token") is None


def test_expired_token_gives_401_not_403(client):
    from app.security.auth import create_access_token
    expired = create_access_token(subject_type="admin", subject_id=1, hostel_id=1, expires_minutes=-10)
    r = client.get("/api/v1/students", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401
    assert "expired" in r.json()["error"]["message"].lower()
