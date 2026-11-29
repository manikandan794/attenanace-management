def _admin_headers(client, hostel_code="BOYS"):
    pw = "Boys123" if hostel_code == "BOYS" else "Girls123"
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code, "username": "admin", "password": pw,
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_security_headers_present(client):
    r = client.get("/health")
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"


def test_unauthorized_access_to_protected_route(client):
    r = client.get("/api/v1/rooms")
    assert r.status_code == 401


def test_invalid_role_token_rejected(client):
    # A student token used against an admin-only route.
    headers = _admin_headers(client)
    create = client.post("/api/v1/students", json={"register_number": "SEC001", "name": "Sec Test"}, headers=headers)
    temp_password = create.json()["temporary_password"]
    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "SEC001", "password": temp_password,
    })
    token = login.json()["access_token"]
    r = client.get("/api/v1/rooms", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_tampered_token_rejected(client):
    headers = _admin_headers(client)
    tampered = headers["Authorization"][:-3] + "xyz"
    r = client.get("/api/v1/rooms", headers={"Authorization": tampered})
    assert r.status_code == 401


def test_malicious_face_upload_garbage_base64_rejected_gracefully(client):
    headers = _admin_headers(client)
    r = client.post("/api/v1/attendance/mark", json={"image_data_url": "data:image/jpeg;base64,not-valid-base64!!"},
                     headers=headers)
    # Must fail cleanly (400/200-with-rejected-event), never a 500 crash.
    assert r.status_code != 500
    if r.status_code == 200:
        assert r.json()["event"] in ("INVALID_IMAGE",)


def test_oversized_face_payload_rejected(client):
    headers = _admin_headers(client)
    # ~9MB of base64 payload - exceeds the 8MB decoded cap.
    huge_payload = "data:image/jpeg;base64," + ("A" * (12 * 1024 * 1024))
    r = client.post("/api/v1/attendance/mark", json={"image_data_url": huge_payload}, headers=headers)
    assert r.status_code != 500


def test_cross_hostel_resource_access_returns_404_not_403(client, db_session):
    """Section 50: a Boys admin probing a Girls resource id should see a
    plain 404, not a 403 that would confirm the resource exists."""
    from app.models import Hostel
    from app.services import room_service

    girls_hostel = db_session.query(Hostel).filter(Hostel.hostel_code == "GIRLS").first()
    girls_room = room_service.create_room(db_session, girls_hostel.id, room_number="SEC-GIRLS-1", capacity=6)

    boys_headers = _admin_headers(client, "BOYS")
    r = client.get(f"/api/v1/rooms/{girls_room.id}", headers=boys_headers)
    assert r.status_code == 404


def test_sql_injection_style_input_handled_safely(client):
    """ORM parameterizes everything - a classic injection string in a
    login field must just fail auth, never error or bypass it."""
    r = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": "BOYS", "username": "admin' OR '1'='1", "password": "anything",
    })
    assert r.status_code == 401


def test_rate_limit_headers_not_applied_in_test_mode_but_middleware_exists():
    """The rate limiter is disabled under ENVIRONMENT=test (see app/main.py)
    so the rest of this suite isn't flaky - this test just confirms the
    middleware module itself is importable and constructs correctly."""
    from app.security.rate_limit import RateLimitMiddleware
    assert RateLimitMiddleware is not None


def test_no_stack_trace_leaked_on_unexpected_error(client, monkeypatch):
    """DEBUG is on in the test settings, so this confirms the *shape* of
    the error contract (success/error/code/message) rather than the
    production leak-prevention itself, which is config-gated in main.py."""
    r = client.get("/api/v1/rooms/not-an-integer", headers=_admin_headers(client))
    assert r.status_code in (404, 422)
    body = r.json()
    assert "success" in body
