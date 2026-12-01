from tests.conftest import admin_headers

def test_student_meta_options_hostel_isolation(client):
    boys_headers = admin_headers(client, "BOYS")
    girls_headers = admin_headers(client, "GIRLS")
    
    rb = client.get("/api/v1/students/meta/options", headers=boys_headers)
    assert rb.status_code == 200
    boys_data = rb.json()
    assert "academic_years" in boys_data
    assert "departments" in boys_data
    assert len(boys_data["academic_years"]) >= 4
    assert len(boys_data["departments"]) >= 7

    rg = client.get("/api/v1/students/meta/options", headers=girls_headers)
    assert rg.status_code == 200
    girls_data = rg.json()
    assert len(girls_data["academic_years"]) >= 4


def test_room_requirement_update_and_delete_crud(client):
    headers = admin_headers(client, "BOYS")
    
    # 1. Create requirement
    cr = client.post("/api/v1/room-requirements", json={"name": "Ceiling Fan V2", "category": "Electrical"}, headers=headers)
    assert cr.status_code == 200
    req_id = cr.json()["id"]

    # 2. Update requirement
    up = client.patch(f"/api/v1/room-requirements/{req_id}", json={"name": "Ceiling Fan HighSpeed", "category": "Appliances"}, headers=headers)
    assert up.status_code == 200
    assert up.json()["name"] == "Ceiling Fan HighSpeed"
    assert up.json()["category"] == "Appliances"

    # 3. Create room and attach item
    rm = client.post("/api/v1/rooms", json={"room_number": "REQ-CRUD-101", "capacity": 6}, headers=headers)
    assert rm.status_code == 201
    room_id = rm.json()["room_id"]

    att = client.put(f"/api/v1/room-requirements/rooms/{room_id}/items", json={"requirement_id": req_id, "quantity": 2, "condition": "New"}, headers=headers)
    assert att.status_code == 200

    # 4. Delete item from room
    del_item = client.delete(f"/api/v1/room-requirements/rooms/{room_id}/items/{req_id}", headers=headers)
    assert del_item.status_code == 200

    # 5. Verify item removed from room inventory
    detail = client.get(f"/api/v1/rooms/{room_id}", headers=headers)
    assert detail.status_code == 200
    assert not any(item["requirement"] == "Ceiling Fan HighSpeed" for item in detail.json()["inventory"])

    # 6. Now soft-delete requirement -> success (200)
    del_ok = client.delete(f"/api/v1/room-requirements/{req_id}", headers=headers)
    assert del_ok.status_code == 200

    # 7. Verify requirement is now deactivated
    list_reqs = client.get("/api/v1/room-requirements", headers=headers).json()
    assert any(r["id"] == req_id and not r["active"] for r in list_reqs)


def test_room_details_includes_maintenance(client):
    headers = admin_headers(client, "BOYS")
    rm = client.post("/api/v1/rooms", json={"room_number": "MAINT-ROOM-1", "capacity": 4}, headers=headers)
    room_id = rm.json()["room_id"]

    # Create maintenance request for this room
    m = client.post("/api/v1/maintenance", json={
        "room_id": room_id, "issue": "Broken window hinge", "priority": "HIGH",
    }, headers=headers)
    assert m.status_code in (200, 201)

    # Check room detail
    detail = client.get(f"/api/v1/rooms/{room_id}", headers=headers)
    assert detail.status_code == 200
    data = detail.json()
    assert "maintenance_requests" in data
    assert len(data["maintenance_requests"]) == 1
    assert data["maintenance_requests"][0]["issue"] == "Broken window hinge"
    assert data["open_maintenance_count"] == 1


def test_registration_link_restriction_enforcement(client):
    headers = admin_headers(client, "BOYS")
    options = client.get("/api/v1/students/meta/options", headers=headers).json()
    year_id = options["academic_years"][0]["id"]
    dept_id = options["departments"][0]["id"]
    wrong_year_id = options["academic_years"][1]["id"]

    # Create link restricted to year_id and dept_id
    link = client.post("/api/v1/registration/links", json={
        "description": "Restricted Batch 1",
        "restrict_year_id": year_id,
        "restrict_department_id": dept_id,
    }, headers=headers)
    assert link.status_code in (200, 201)
    token = link.json()["token"]

    # Check public form info
    pub = client.get(f"/api/v1/registration/public/{token}")
    assert pub.status_code == 200
    pub_data = pub.json()
    assert pub_data["restrict_year_id"] == year_id
    assert pub_data["restrict_department_id"] == dept_id

    # Submit registration with wrong year -> 400
    sub_fail = client.post(f"/api/v1/registration/public/{token}/submit", data={
        "register_number": "RESTR-FAIL-01",
        "name": "Restricted Test",
        "year_id": wrong_year_id,
        "department_id": dept_id,
        "temporary_password": "RestrPass1!",
        "confirm_temporary_password": "RestrPass1!",
    })
    assert sub_fail.status_code == 400

    # Submit registration with correct year and dept -> 201
    sub_ok = client.post(f"/api/v1/registration/public/{token}/submit", data={
        "register_number": "RESTR-OK-01",
        "name": "Restricted Pass",
        "year_id": year_id,
        "department_id": dept_id,
        "temporary_password": "RestrPass1!",
        "confirm_temporary_password": "RestrPass1!",
    })
    assert sub_ok.status_code in (200, 201)


def test_extra_attendance_with_custom_timings(client):
    headers = admin_headers(client, "BOYS")

    # 1. Enable extra mode with custom start/end time
    res = client.post("/api/v1/attendance/extra-mode/enable", json={
        "reason": "Late night study session",
        "start_time": "22:00:00",
        "end_time": "23:59:00",
    }, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["enabled"] is True
    assert data["start_time"] == "22:00"
    assert data["end_time"] == "23:59"
    assert data["reason"] == "Late night study session"

    # 2. Check status returns the timing info
    st = client.get("/api/v1/attendance/extra-mode/status", headers=headers)
    assert st.status_code == 200
    st_data = st.json()
    assert st_data["enabled"] is True
    assert st_data["start_time"] == "22:00"
    assert st_data["end_time"] == "23:59"
    assert "is_open" in st_data
    assert "mode" in st_data

    # 3. Disable extra mode
    dis = client.post("/api/v1/attendance/extra-mode/disable", headers=headers)
    assert dis.status_code == 200
    assert dis.json()["enabled"] is False


def test_mess_override_and_meal_crud(client):
    headers = admin_headers(client, "BOYS")

    # 1. Create a new meal period
    cm = client.post("/api/v1/mess/meals", json={
        "name": "Midnight Snack",
        "start_time": "23:00:00",
        "end_time": "23:45:00",
        "applicable_days": "MO,TU,WE,TH,FR",
    }, headers=headers)
    assert cm.status_code == 200
    meal_id = cm.json()["id"]

    # 2. Update meal period
    up = client.patch(f"/api/v1/mess/meals/{meal_id}", json={
        "name": "Midnight Feast",
        "end_time": "23:55:00",
    }, headers=headers)
    assert up.status_code == 200
    assert up.json()["name"] == "Midnight Feast"
    assert "23:55" in up.json()["end_time"]

    # 3. Enable mess override for this meal
    ov_enable = client.post("/api/v1/mess/override/enable", json={
        "meal_id": meal_id,
        "reason": "Hostel fest special",
        "start_time": "22:30:00",
        "end_time": "23:59:00",
    }, headers=headers)
    assert ov_enable.status_code == 200
    ov_data = ov_enable.json()
    assert ov_data["enabled"] is True
    assert ov_data["meal_id"] == meal_id
    assert ov_data["start_time"] == "22:30"
    assert ov_data["end_time"] == "23:59"

    # 4. Check override status
    ov_st = client.get("/api/v1/mess/override/status", headers=headers)
    assert ov_st.status_code == 200
    assert ov_st.json()["enabled"] is True
    assert ov_st.json()["override_meal"]["id"] == meal_id

    # 5. Disable mess override
    ov_dis = client.post("/api/v1/mess/override/disable", headers=headers)
    assert ov_dis.status_code == 200
    assert ov_dis.json()["enabled"] is False

    # 6. Delete meal (no transactions -> hard delete)
    del_meal = client.delete(f"/api/v1/mess/meals/{meal_id}", headers=headers)
    assert del_meal.status_code == 200
    assert del_meal.json()["action"] == "deleted"


def test_room_update_and_delete_lifecycle(client):
    headers = admin_headers(client, "BOYS")

    # 1. Create a room
    cr = client.post("/api/v1/rooms", json={
        "room_number": "DEL-TEST-101",
        "capacity": 4,
        "floor": "1",
        "block": "A",
    }, headers=headers)
    assert cr.status_code == 201
    room_id = cr.json()["room_id"]

    # 2. Update room number
    up = client.patch(f"/api/v1/rooms/{room_id}", json={
        "room_number": "DEL-TEST-102",
        "capacity": 5,
    }, headers=headers)
    assert up.status_code == 200
    assert up.json()["room_number"] == "DEL-TEST-102"
    assert up.json()["capacity"] == 5

    # 3. Hard delete room (empty, no history)
    del_rm = client.delete(f"/api/v1/rooms/{room_id}", headers=headers)
    assert del_rm.status_code == 200
    assert del_rm.json()["action"] == "deleted"

    # 4. Verify 404
    get_rm = client.get(f"/api/v1/rooms/{room_id}", headers=headers)
    assert get_rm.status_code == 404


def test_aids_department_everywhere(client, db_session):
    # 1. Verify AIDS in meta options for both BOYS and GIRLS
    boys_headers = admin_headers(client, "BOYS")
    rb = client.get("/api/v1/students/meta/options", headers=boys_headers)
    assert rb.status_code == 200
    boys_depts = rb.json()["departments"]
    aids_boys = next((d for d in boys_depts if d["code"] == "AIDS"), None)
    assert aids_boys is not None
    assert aids_boys["name"] == "Artificial Intelligence and Data Science"

    girls_headers = admin_headers(client, "GIRLS")
    rg = client.get("/api/v1/students/meta/options", headers=girls_headers)
    assert rg.status_code == 200
    girls_depts = rg.json()["departments"]
    aids_girls = next((d for d in girls_depts if d["code"] == "AIDS"), None)
    assert aids_girls is not None
    assert aids_girls["name"] == "Artificial Intelligence and Data Science"

    # 2. Register student with AIDS department
    create_res = client.post("/api/v1/students", json={
        "register_number": "418AIDS001",
        "name": "AIDS Student One",
        "department_id": aids_boys["id"],
    }, headers=boys_headers)
    assert create_res.status_code == 201
    student_pk = create_res.json()["student_pk"]

    # 3. Verify profile reflects AIDS
    prof_res = client.get(f"/api/v1/students/{student_pk}", headers=boys_headers)
    assert prof_res.status_code == 200
    assert prof_res.json()["department"] == "Artificial Intelligence and Data Science"

    # 4. Verify filtering by AIDS department
    filter_res = client.get(f"/api/v1/students?department_id={aids_boys['id']}", headers=boys_headers)
    assert filter_res.status_code == 200
    filtered_students = filter_res.json()["students"]
    assert any(s["student_pk"] == student_pk for s in filtered_students)

    # 5. Verify attendance reports includes AIDS department
    from app.reports import attendance_report
    import datetime
    today = datetime.date.today()
    report = attendance_report.build_report(db_session, 1, today, today)
    dept_names = [d["department"] for d in report["department_wise"]]
    assert "Artificial Intelligence and Data Science" in dept_names


