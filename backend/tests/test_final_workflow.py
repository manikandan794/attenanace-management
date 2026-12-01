import io
from PIL import Image

def make_test_image_bytes():
    buf = io.BytesIO()
    img = Image.new("RGB", (100, 100), color="blue")
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf.read()


def admin_headers(client, hostel_code="BOYS"):
    password = "Boys123" if hostel_code == "BOYS" else "Girls123"
    res = client.post("/api/v1/auth/admin/login", json={
        "hostel_code": hostel_code, "username": "admin", "password": password,
    })
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_photo_serving_and_student_avatar(client):
    headers = admin_headers(client, "BOYS")

    # Create a student
    create_res = client.post("/api/v1/students", headers=headers, json={
        "register_number": "PHOTO_TEST_01", "name": "Photo Test Student",
    })
    assert create_res.status_code in [200, 201]
    student_pk = create_res.json()["student_pk"]

    # Upload photo
    img_bytes = make_test_image_bytes()
    upload_res = client.post(
        f"/api/v1/students/{student_pk}/photo",
        headers=headers,
        files={"file": ("profile.jpg", io.BytesIO(img_bytes), "image/jpeg")}
    )
    assert upload_res.status_code == 200
    assert "photo_path" in upload_res.json()

    # GET photo endpoint without auth must be rejected (401)
    unauth_photo = client.get(f"/api/v1/students/{student_pk}/photo")
    assert unauth_photo.status_code == 401

    # GET photo endpoint with same-hostel admin auth succeeds
    photo_res = client.get(f"/api/v1/students/{student_pk}/photo", headers=headers)
    assert photo_res.status_code == 200
    assert photo_res.headers["content-type"] == "image/jpeg"
    assert len(photo_res.content) > 0


def test_room_based_maintenance_workflow(client):
    headers = admin_headers(client, "BOYS")

    # Create a test room first
    create_room_res = client.post("/api/v1/rooms", headers=headers, json={
        "room_number": "TEST_ROOM_101", "capacity": 4, "floor": "1", "block": "A",
    })
    assert create_room_res.status_code in [200, 201]
    room_id = create_room_res.json()["room_id"]

    # Get room list
    rooms_res = client.get("/api/v1/maintenance/rooms", headers=headers)
    assert rooms_res.status_code == 200
    rooms = rooms_res.json()
    assert len(rooms) > 0

    # Configure an asset in this room: Fan x 2
    asset_res = client.post(
        f"/api/v1/maintenance/rooms/{room_id}/assets",
        headers=headers,
        json={"name": "Ceiling Fan", "category": "Electrical", "quantity": 2, "condition": "Working"}
    )
    assert asset_res.status_code == 200
    assert asset_res.json()["quantity"] == 2

    # Create student assigned to this room
    create_student = client.post("/api/v1/students", headers=headers, json={
        "register_number": "MAINT_STU_01", "name": "Maintenance Student", "room_id": room_id,
    })
    temp_pw = create_student.json()["temporary_password"]

    # Student logs in
    s_login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "MAINT_STU_01", "password": temp_pw,
    })
    s_token = s_login.json()["access_token"]
    s_headers = {"Authorization": f"Bearer {s_token}"}

    # Student checks my-room maintenance info
    my_room = client.get("/api/v1/maintenance/my-room", headers=s_headers)
    assert my_room.status_code == 200
    assert my_room.json()["assigned"] is True
    assert len(my_room.json()["assets"]) >= 1

    # Student submits maintenance for "Ceiling Fan 2"
    m_submit = client.post("/api/v1/maintenance/student", headers=s_headers, json={
        "asset_name": "Ceiling Fan 2",
        "issue": "Making squeaking noise",
        "priority": "Normal",
    })
    assert m_submit.status_code == 200
    m_data = m_submit.json()
    assert m_data["asset_name"] == "Ceiling Fan 2"
    assert m_data["status"] == "OPEN"
    assert m_data["student_name"] == "Maintenance Student"
    assert m_data["register_number"] == "MAINT_STU_01"

    # Admin checks room maintenance overview
    overview = client.get(f"/api/v1/maintenance/rooms/{room_id}", headers=headers)
    assert overview.status_code == 200
    reqs = overview.json()["requests"]
    assert any(r["asset_name"] == "Ceiling Fan 2" for r in reqs)

    # Admin updates maintenance status to RESOLVED
    m_id = m_data["id"]
    update_res = client.patch(f"/api/v1/maintenance/{m_id}", headers=headers, json={
        "status": "RESOLVED", "remarks": "Replaced bearing", "cost": 150.0
    })
    assert update_res.status_code == 200
    assert update_res.json()["status"] == "RESOLVED"
    assert update_res.json()["cost"] == 150.0


def test_public_registration_with_photo_and_approval(client):
    headers = admin_headers(client, "BOYS")

    # Admin generates link
    link = client.post("/api/v1/registration/links", headers=headers, json={
        "label": "2026 Batch Test",
    }).json()

    # Public student registers with photo and chosen temporary password
    img_bytes = make_test_image_bytes()
    chosen_pw = "FinalTemp418!"
    submit_res = client.post(
        f"/api/v1/registration/public/{link['token']}/submit",
        data={
            "register_number": "418FINAL001",
            "name": "Final Student",
            "temporary_password": chosen_pw,
            "confirm_temporary_password": chosen_pw,
        },
        files={"photo": ("student_photo.jpg", io.BytesIO(img_bytes), "image/jpeg")},
    )
    assert submit_res.status_code == 200

    # Admin checks pending registrations
    pending_list = client.get("/api/v1/registration/pending", headers=headers).json()
    p_record = next(p for p in pending_list if p["register_number"] == "418FINAL001")
    assert p_record["photo_path"] is not None

    # Unauthenticated pending photo access must be rejected (401)
    unauth_p_photo = client.get(f"/api/v1/registration/pending/{p_record['id']}/photo")
    assert unauth_p_photo.status_code == 401

    # Admin views pending photo
    p_photo = client.get(f"/api/v1/registration/pending/{p_record['id']}/photo", headers=headers)
    assert p_photo.status_code == 200
    assert p_photo.headers["content-type"] == "image/jpeg"

    # Admin approves (preserves student-chosen temp password)
    approve = client.post(f"/api/v1/registration/pending/{p_record['id']}/approve", headers=headers)
    assert approve.status_code == 200
    assert approve.json()["temporary_password"] is None
    assert approve.json()["uses_student_password"] is True

    # Student logs in with temporary password
    s_login = client.post("/api/v1/auth/student/login", json={
        "hostel_code": "BOYS", "register_number": "418FINAL001", "password": chosen_pw,
    })
    assert s_login.status_code == 200
