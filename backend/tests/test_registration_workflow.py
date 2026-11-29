from tests.conftest import admin_headers


def test_create_and_list_registration_link(client):
    headers = admin_headers(client, "BOYS")
    r = client.post("/api/v1/registration/links", params={"label": "2026 Batch"}, headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["active"] is True
    assert body["token"]

    listing = client.get("/api/v1/registration/links", headers=headers)
    assert any(l["id"] == body["id"] for l in listing.json())


def test_public_form_info_for_valid_token(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=headers).json()

    info = client.get(f"/api/v1/registration/public/{link['token']}")
    assert info.status_code == 200
    assert info.json()["hostel_code"] == "BOYS"


def test_public_form_rejects_unknown_token(client):
    r = client.get("/api/v1/registration/public/not-a-real-token")
    assert r.status_code == 404


def test_deactivated_link_rejected(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=headers).json()
    client.patch(f"/api/v1/registration/links/{link['id']}/deactivate", headers=headers)

    info = client.get(f"/api/v1/registration/public/{link['token']}")
    assert info.status_code == 404


def test_submit_registration_creates_pending_not_active_student(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=headers).json()

    submit = client.post(
        f"/api/v1/registration/public/{link['token']}/submit",
        data={"register_number": "418REG001", "name": "Pending Student"},
    )
    assert submit.status_code == 200
    assert submit.json()["status"] == "PENDING"

    # Section 12: must NOT be able to log in yet - no active student/credentials exist.
    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418REG001", "password": "anything",
    })
    assert login.status_code == 401


def test_duplicate_pending_submission_rejected(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=headers).json()

    client.post(f"/api/v1/registration/public/{link['token']}/submit",
                data={"register_number": "418REG002", "name": "First Try"})
    r = client.post(f"/api/v1/registration/public/{link['token']}/submit",
                     data={"register_number": "418REG002", "name": "Second Try"})
    assert r.status_code == 409


def test_admin_approves_pending_registration_creates_login(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=headers).json()

    client.post(f"/api/v1/registration/public/{link['token']}/submit",
                data={"register_number": "418REG003", "name": "Approve Me"})

    pending_list = client.get("/api/v1/registration/pending", headers=headers).json()
    pending_id = next(p["id"] for p in pending_list if p["register_number"] == "418REG003")

    approve = client.post(f"/api/v1/registration/pending/{pending_id}/approve", headers=headers)
    assert approve.status_code == 200
    temp_password = approve.json()["temporary_password"]

    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418REG003", "password": temp_password,
    })
    assert login.status_code == 200


def test_admin_rejects_pending_registration(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=headers).json()

    client.post(f"/api/v1/registration/public/{link['token']}/submit",
                data={"register_number": "418REG004", "name": "Reject Me"})
    pending_list = client.get("/api/v1/registration/pending", headers=headers).json()
    pending_id = next(p["id"] for p in pending_list if p["register_number"] == "418REG004")

    reject = client.post(f"/api/v1/registration/pending/{pending_id}/reject", headers=headers)
    assert reject.status_code == 200
    assert reject.json()["status"] == "REJECTED"

    login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418REG004", "password": "anything",
    })
    assert login.status_code == 401


def test_cannot_review_same_pending_registration_twice(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=headers).json()
    client.post(f"/api/v1/registration/public/{link['token']}/submit",
                data={"register_number": "418REG005", "name": "Double Review"})
    pending_list = client.get("/api/v1/registration/pending", headers=headers).json()
    pending_id = next(p["id"] for p in pending_list if p["register_number"] == "418REG005")

    client.post(f"/api/v1/registration/pending/{pending_id}/approve", headers=headers)
    second = client.post(f"/api/v1/registration/pending/{pending_id}/approve", headers=headers)
    assert second.status_code == 400


def test_max_submissions_limit_enforced(client):
    headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", params={"max_submissions": 1}, headers=headers).json()

    first = client.post(f"/api/v1/registration/public/{link['token']}/submit",
                         data={"register_number": "418REG006", "name": "First"})
    assert first.status_code == 200

    second = client.get(f"/api/v1/registration/public/{link['token']}")
    assert second.status_code == 404  # link exhausted its max_submissions


def test_girls_admin_cannot_see_boys_pending_registrations(client):
    boys_headers = admin_headers(client, "BOYS")
    link = client.post("/api/v1/registration/links", headers=boys_headers).json()
    client.post(f"/api/v1/registration/public/{link['token']}/submit",
                data={"register_number": "418REG007", "name": "Isolation Check"})

    girls_headers = admin_headers(client, "GIRLS")
    pending = client.get("/api/v1/registration/pending", headers=girls_headers).json()
    assert not any(p["register_number"] == "418REG007" for p in pending)


def test_registration_with_aids_department(client):
    boys_headers = admin_headers(client, "BOYS")
    meta = client.get("/api/v1/students/meta/options", headers=boys_headers).json()
    aids_dept = next(d for d in meta["departments"] if d["code"] == "AIDS")

    # Create registration link restricted to AIDS or open
    link = client.post("/api/v1/registration/links", params={
        "label": "AIDS 2026 Batch",
        "restrict_department_id": aids_dept["id"],
    }, headers=boys_headers).json()

    # Verify public link returns AIDS department
    info = client.get(f"/api/v1/registration/public/{link['token']}").json()
    assert any(d["code"] == "AIDS" for d in info["departments"])
    assert info["restrict_department_id"] == aids_dept["id"]

    # Submit registration
    submit = client.post(
        f"/api/v1/registration/public/{link['token']}/submit",
        data={
            "register_number": "418AIDSREG01",
            "name": "AIDS Candidate",
            "department_id": aids_dept["id"],
        },
    )
    assert submit.status_code == 200

    # Admin reviews pending
    pending_list = client.get("/api/v1/registration/pending", headers=boys_headers).json()
    candidate = next(p for p in pending_list if p["register_number"] == "418AIDSREG01")
    assert candidate["department"] == "Artificial Intelligence and Data Science"

    # Approve candidate
    approved = client.post(f"/api/v1/registration/pending/{candidate['id']}/approve", headers=boys_headers)
    assert approved.status_code == 200
    student_pk = approved.json()["student_pk"]

    # Verify approved student profile has AIDS department
    prof = client.get(f"/api/v1/students/{student_pk}", headers=boys_headers).json()
    assert prof["department"] == "Artificial Intelligence and Data Science"

