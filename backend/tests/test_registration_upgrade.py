import io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from PIL import Image

from app.config import get_settings
from app.models import Hostel, PendingRegistration, RegistrationLink, Student
from tests.conftest import admin_headers


def _jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (80, 80), color=(40, 120, 200)).save(buf, format="JPEG")
    return buf.getvalue()


def test_public_url_generation_and_cors_inclusion(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_FRONTEND_URL", "https://rrase-hostel.vercel.app/")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert "https://rrase-hostel.vercel.app" in settings.cors_origin_list

        boys_hdr = admin_headers(client, "BOYS")
        girls_hdr = admin_headers(client, "GIRLS")

        b_link = client.post("/api/v1/registration/links", json={"label": "Boys Prod Link"}, headers=boys_hdr)
        g_link = client.post("/api/v1/registration/links", json={"label": "Girls Prod Link"}, headers=girls_hdr)
        assert b_link.status_code == 200
        assert g_link.status_code == 200

        b_body = b_link.json()
        g_body = g_link.json()
        assert b_body["hostel_code"] == "BOYS"
        assert g_body["hostel_code"] == "GIRLS"
        assert b_body["public_url"] == f"https://rrase-hostel.vercel.app/register/{b_body['token']}"
        assert g_body["public_url"] == f"https://rrase-hostel.vercel.app/register/{g_body['token']}"

        # Production mode ignores localhost Origin header when PUBLIC_FRONTEND_URL is unset
        monkeypatch.setenv("PUBLIC_FRONTEND_URL", "")
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("SECRET_KEY", "prod-test-secret-value-1234567890")
        monkeypatch.setenv("JWT_SECRET_KEY", "prod-test-jwt-secret-value-1234567890")
        get_settings.cache_clear()
        prod_link = client.post(
            "/api/v1/registration/links",
            json={"label": "Prod No Localhost Leak"},
            headers={**boys_hdr, "Origin": "http://localhost:5174"},
        )
        assert prod_link.status_code == 200
        assert prod_link.json()["public_url"] is None
        assert prod_link.json()["form_path"].startswith("/register/")
    finally:
        monkeypatch.delenv("PUBLIC_FRONTEND_URL", raising=False)
        monkeypatch.setenv("ENVIRONMENT", "test")
        get_settings.cache_clear()


def test_expired_inactive_and_exhausted_link_states(client, db_session):
    boys_hdr = admin_headers(client, "BOYS")

    # 1. Invalid max_submissions < 1 rejected
    bad_max = client.post("/api/v1/registration/links", json={"label": "Zero Cap", "max_submissions": 0}, headers=boys_hdr)
    assert bad_max.status_code == 422

    # 2. Expired link (UTC ISO Z timestamp in past)
    past_iso = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    exp_link = client.post("/api/v1/registration/links", json={"label": "Expired", "expires_at": past_iso}, headers=boys_hdr).json()
    assert exp_link["status"] == "EXPIRED"
    assert exp_link["usable"] is False

    r_exp = client.get(f"/api/v1/registration/public/{exp_link['token']}")
    assert r_exp.status_code == 404
    assert r_exp.json()["error"]["code"] == "LINK_EXPIRED"

    # 3. Activate / deactivate toggle
    live = client.post("/api/v1/registration/links", json={"label": "Toggle", "max_submissions": 2}, headers=boys_hdr).json()
    assert live["status"] == "ACTIVE"
    deact = client.patch(f"/api/v1/registration/links/{live['id']}/deactivate", headers=boys_hdr).json()
    assert deact["status"] == "INACTIVE"
    r_inact = client.get(f"/api/v1/registration/public/{live['token']}")
    assert r_inact.status_code == 404
    assert r_inact.json()["error"]["code"] == "LINK_INACTIVE"

    act = client.patch(f"/api/v1/registration/links/{live['id']}/activate", headers=boys_hdr).json()
    assert act["status"] == "ACTIVE"
    assert client.get(f"/api/v1/registration/public/{live['token']}").status_code == 200


def test_girls_hostel_registration_hostel_tamper_ignored_and_isolation(client, db_session):
    boys_hdr = admin_headers(client, "BOYS")
    girls_hdr = admin_headers(client, "GIRLS")

    g_link = client.post("/api/v1/registration/links", json={"label": "Girls Batch 2026"}, headers=girls_hdr).json()
    boys_hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id

    # Public submission without auth, attempting to pass hostel_id of BOYS in form data
    girls_temp_pw = "GirlsTemp418!"
    sub = client.post(
        f"/api/v1/registration/public/{g_link['token']}/submit",
        data={
            "register_number": " 418GIRLREG01 ",
            "name": " Priya Nair ",
            "hostel_id": str(boys_hostel_id),
            "student_mobile": "9876543210",
            "email": "priya@example.com",
            "temporary_password": girls_temp_pw,
            "confirm_temporary_password": girls_temp_pw,
        },
        files={"photo": ("photo.jpg", io.BytesIO(_jpeg_bytes()), "image/jpeg")},
    )
    assert sub.status_code == 200
    assert sub.json()["hostel_code"] == "GIRLS"
    sub_id = sub.json()["submission_id"]

    # Cannot log in while pending approval
    assert client.post("/api/v1/auth/student/login", json={
        "hostel_code": "GIRLS", "register_number": "418GIRLREG01", "password": girls_temp_pw,
    }).status_code == 401

    # Boys admin must NOT see, review, approve, reject, or access photo of Girls pending registration
    assert not any(p["id"] == sub_id for p in client.get("/api/v1/registration/pending", headers=boys_hdr).json())
    assert client.get(f"/api/v1/registration/pending/{sub_id}/photo", headers=boys_hdr).status_code == 404
    assert client.post(f"/api/v1/registration/pending/{sub_id}/approve", headers=boys_hdr).status_code == 404
    assert client.post(f"/api/v1/registration/pending/{sub_id}/reject", headers=boys_hdr).status_code == 404
    assert client.patch(f"/api/v1/registration/links/{g_link['id']}/deactivate", headers=boys_hdr).status_code == 404

    # Girls admin sees pending photo and approves (preserves student-chosen temp password)
    assert client.get(f"/api/v1/registration/pending/{sub_id}/photo", headers=girls_hdr).status_code == 200
    app_res = client.post(f"/api/v1/registration/pending/{sub_id}/approve", headers=girls_hdr)
    assert app_res.status_code == 200
    assert app_res.json()["register_number"] == "418GIRLREG01"
    assert app_res.json()["temporary_password"] is None
    assert app_res.json()["uses_student_password"] is True

    # Approved student can log in ONLY to GIRLS hostel (not BOYS) using their chosen temp password
    g_login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "GIRLS", "register_number": "418GIRLREG01", "password": girls_temp_pw,
    })
    assert g_login.status_code == 200
    assert g_login.json()["must_change_password"] is True
    assert client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418GIRLREG01", "password": girls_temp_pw,
    }).status_code == 401

    # Submitting again with same register number (case-insensitive) against GIRLS link is blocked
    dup_stu = client.post(
        f"/api/v1/registration/public/{g_link['token']}/submit",
        data={
            "register_number": "418girlreg01",
            "name": "Duplicate Approved",
            "temporary_password": girls_temp_pw,
            "confirm_temporary_password": girls_temp_pw,
        },
    )
    assert dup_stu.status_code == 409
    assert dup_stu.json()["error"]["code"] == "ALREADY_REGISTERED"


def test_atomic_submission_limit_prevents_overshoot(client, db_session):
    boys_hdr = admin_headers(client, "BOYS")
    link = client.post(
        "/api/v1/registration/links",
        json={"label": "Single Slot Race", "max_submissions": 1},
        headers=boys_hdr,
    ).json()

    def do_submit(idx: int):
        return client.post(
            f"/api/v1/registration/public/{link['token']}/submit",
            data={
                "register_number": f"418RACE0{idx}",
                "name": f"Race Student {idx}",
                "temporary_password": f"RacePass{idx}!",
                "confirm_temporary_password": f"RacePass{idx}!",
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(do_submit, [1, 2]))

    statuses = sorted(r.status_code for r in results)
    assert statuses == [200, 404]

    db_link = db_session.query(RegistrationLink).filter(RegistrationLink.id == link["id"]).first()
    db_session.refresh(db_link)
    assert db_link.submission_count == 1
    assert db_session.query(PendingRegistration).filter(PendingRegistration.registration_link_id == link["id"]).count() == 1
