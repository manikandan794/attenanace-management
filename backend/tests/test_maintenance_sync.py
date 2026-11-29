from tests.conftest import admin_headers, create_and_login_student


def test_maintenance_status_mapping_notification_clearing_and_sync(client):
    boys_hdr = admin_headers(client, "BOYS")

    # Create rooms & assign students in Boys Hostel
    r103 = client.post("/api/v1/rooms", json={"room_number": "SYNC-103", "capacity": 4}, headers=boys_hdr).json()
    r104 = client.post("/api/v1/rooms", json={"room_number": "SYNC-104", "capacity": 4}, headers=boys_hdr).json()
    rid_103 = r103["room_id"]
    rid_104 = r104["room_id"]

    s1_hdr, s1_pk = create_and_login_student(client, "BOYS", "MSYNC-B1", "Sync Boy One")
    s2_hdr, s2_pk = create_and_login_student(client, "BOYS", "MSYNC-B2", "Sync Boy Two")
    assert client.post("/api/v1/rooms/assign", json={"student_pk": s1_pk, "room_id": rid_103}, headers=boys_hdr).status_code == 200
    assert client.post("/api/v1/rooms/assign", json={"student_pk": s2_pk, "room_id": rid_103}, headers=boys_hdr).status_code == 200

    # Initially 0 unresolved requests on both Maintenance Rooms & Room Management
    maint_rooms_0 = {r["room_id"]: r for r in client.get("/api/v1/maintenance/rooms", headers=boys_hdr).json()}
    mgmt_rooms_0 = {r["room_id"]: r for r in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert maint_rooms_0[rid_103]["open_maintenance_count"] == 0
    assert mgmt_rooms_0[rid_103]["pending_maintenance_count"] == 0
    assert maint_rooms_0[rid_104]["open_maintenance_count"] == 0

    # Two students in SYNC-103 submit requests -> status OPEN / status_label Received, count -> 2
    req1 = client.post(
        "/api/v1/maintenance/student",
        json={"asset_name": "Ceiling Fan", "issue": "Fan making noise", "priority": "Normal"},
        headers=s1_hdr,
    )
    assert req1.status_code == 200
    assert req1.json()["status"] == "OPEN"
    assert req1.json()["status_label"] == "Received"

    req2 = client.post(
        "/api/v1/maintenance/student",
        json={"asset_name": "Tube Light", "issue": "Tube light not turning on", "priority": "High"},
        headers=s2_hdr,
    )
    assert req2.status_code == 200
    req1_id = req1.json()["id"]
    req2_id = req2.json()["id"]

    maint_rooms_2 = {r["room_id"]: r for r in client.get("/api/v1/maintenance/rooms", headers=boys_hdr).json()}
    mgmt_rooms_2 = {r["room_id"]: r for r in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert maint_rooms_2[rid_103]["open_maintenance_count"] == 2
    assert mgmt_rooms_2[rid_103]["pending_maintenance_count"] == 2

    # Viewing room maintenance details must NOT clear notification count
    view_res = client.get(f"/api/v1/maintenance/rooms/{rid_103}", headers=boys_hdr)
    assert view_res.status_code == 200
    assert view_res.json()["open_maintenance_count"] == 2
    assert len(view_res.json()["requests"]) == 2

    # Admin updates req1 to Ongoing (accepts canonical IN_PROGRESS or label Ongoing) -> count remains 2
    upd1 = client.patch(f"/api/v1/maintenance/{req1_id}", json={"status": "Ongoing"}, headers=boys_hdr)
    assert upd1.status_code == 200
    assert upd1.json()["status"] == "IN_PROGRESS"
    assert upd1.json()["status_label"] == "Ongoing"
    assert upd1.json()["resolved_at"] is None

    maint_rooms_prog = {r["room_id"]: r for r in client.get("/api/v1/maintenance/rooms", headers=boys_hdr).json()}
    mgmt_rooms_prog = {r["room_id"]: r for r in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert maint_rooms_prog[rid_103]["open_maintenance_count"] == 2
    assert mgmt_rooms_prog[rid_103]["pending_maintenance_count"] == 2

    # Student 1 immediately sees Ongoing status on /my-requests
    s1_reqs = client.get("/api/v1/maintenance/my-requests", headers=s1_hdr).json()
    assert s1_reqs[0]["id"] == req1_id
    assert s1_reqs[0]["status"] == "IN_PROGRESS"
    assert s1_reqs[0]["status_label"] == "Ongoing"

    # Admin resolves req1 -> count drops to 1 across Maintenance & Room Management
    res1 = client.patch(f"/api/v1/maintenance/{req1_id}", json={"status": "RESOLVED"}, headers=boys_hdr)
    assert res1.status_code == 200
    assert res1.json()["status"] == "RESOLVED"
    assert res1.json()["status_label"] == "Resolved"
    assert res1.json()["resolved_at"] is not None

    maint_rooms_1 = {r["room_id"]: r for r in client.get("/api/v1/maintenance/rooms", headers=boys_hdr).json()}
    mgmt_rooms_1 = {r["room_id"]: r for r in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert maint_rooms_1[rid_103]["open_maintenance_count"] == 1
    assert mgmt_rooms_1[rid_103]["pending_maintenance_count"] == 1

    # Invalid status update rejected cleanly (400) and does NOT alter persisted state
    bad = client.patch(f"/api/v1/maintenance/{req2_id}", json={"status": "INVALID_STATE"}, headers=boys_hdr)
    assert bad.status_code == 400
    assert client.get(f"/api/v1/maintenance/rooms/{rid_103}", headers=boys_hdr).json()["open_maintenance_count"] == 1

    # Admin resolves req2 using friendly label "Resolved" -> count drops to 0 ("All Clear")
    res2 = client.patch(f"/api/v1/maintenance/{req2_id}", json={"status": "Resolved"}, headers=boys_hdr)
    assert res2.status_code == 200
    assert res2.json()["status"] == "RESOLVED"
    assert res2.json()["status_label"] == "Resolved"

    maint_rooms_0_after = {r["room_id"]: r for r in client.get("/api/v1/maintenance/rooms", headers=boys_hdr).json()}
    mgmt_rooms_0_after = {r["room_id"]: r for r in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert maint_rooms_0_after[rid_103]["open_maintenance_count"] == 0
    assert mgmt_rooms_0_after[rid_103]["pending_maintenance_count"] == 0

    # Student 1 & Student 2 see Resolved; resolved history stays preserved in room overview
    assert client.get("/api/v1/maintenance/my-requests", headers=s1_hdr).json()[0]["status_label"] == "Resolved"
    assert client.get("/api/v1/maintenance/my-requests", headers=s2_hdr).json()[0]["status_label"] == "Resolved"
    history = client.get(f"/api/v1/maintenance/rooms/{rid_103}", headers=boys_hdr).json()["requests"]
    assert {h["id"] for h in history} >= {req1_id, req2_id}
    assert all(h["status"] == "RESOLVED" for h in history if h["id"] in {req1_id, req2_id})


def test_maintenance_boys_and_girls_hostel_isolation(client):
    boys_hdr = admin_headers(client, "BOYS")
    girls_hdr = admin_headers(client, "GIRLS")

    b_room = client.post("/api/v1/rooms", json={"room_number": "MISO-201", "capacity": 2}, headers=boys_hdr).json()
    g_room = client.post("/api/v1/rooms", json={"room_number": "MISO-201", "capacity": 2}, headers=girls_hdr).json()

    bs_hdr, bs_pk = create_and_login_student(client, "BOYS", "MISO-BOY1", "Iso Boy")
    gs_hdr, gs_pk = create_and_login_student(client, "GIRLS", "MISO-GIRL1", "Iso Girl")
    assert client.post("/api/v1/rooms/assign", json={"student_pk": bs_pk, "room_id": b_room["room_id"]}, headers=boys_hdr).status_code == 200
    assert client.post("/api/v1/rooms/assign", json={"student_pk": gs_pk, "room_id": g_room["room_id"]}, headers=girls_hdr).status_code == 200

    b_req = client.post(
        "/api/v1/maintenance/student",
        json={"asset_name": "Door", "issue": "Boys room door hinge squeaks"},
        headers=bs_hdr,
    ).json()
    g_req = client.post(
        "/api/v1/maintenance/student",
        json={"asset_name": "Window", "issue": "Girls room latch jammed"},
        headers=gs_hdr,
    ).json()

    boys_rooms = {r["room_id"]: r for r in client.get("/api/v1/maintenance/rooms", headers=boys_hdr).json()}
    girls_rooms = {r["room_id"]: r for r in client.get("/api/v1/maintenance/rooms", headers=girls_hdr).json()}
    assert b_room["room_id"] in boys_rooms
    assert g_room["room_id"] not in boys_rooms
    assert boys_rooms[b_room["room_id"]]["open_maintenance_count"] == 1

    assert g_room["room_id"] in girls_rooms
    assert b_room["room_id"] not in girls_rooms
    assert girls_rooms[g_room["room_id"]]["open_maintenance_count"] == 1

    # Cross-hostel overview and status update blocked with 404
    assert client.get(f"/api/v1/maintenance/rooms/{g_room['room_id']}", headers=boys_hdr).status_code == 404
    assert client.get(f"/api/v1/maintenance/rooms/{b_room['room_id']}", headers=girls_hdr).status_code == 404
    assert client.patch(f"/api/v1/maintenance/{g_req['id']}", json={"status": "RESOLVED"}, headers=boys_hdr).status_code == 404
    assert client.patch(f"/api/v1/maintenance/{b_req['id']}", json={"status": "RESOLVED"}, headers=girls_hdr).status_code == 404

    # Student only sees own requests
    assert [r["id"] for r in client.get("/api/v1/maintenance/my-requests", headers=bs_hdr).json()] == [b_req["id"]]
    assert [r["id"] for r in client.get("/api/v1/maintenance/my-requests", headers=gs_hdr).json()] == [g_req["id"]]
