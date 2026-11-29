from sqlalchemy import event

from app.database import engine as db_engine
from app.models import Hostel, MaintenanceRequest, MaintenanceStatus
from tests.conftest import admin_headers, create_and_login_student


def test_room_maintenance_counts_lifecycle_urgent_and_no_n_plus_one(client, db_session):
    boys_hdr = admin_headers(client, "BOYS")
    boys_hostel_id = db_session.query(Hostel).filter(Hostel.hostel_code == "BOYS").first().id

    # Create rooms & assign students
    r1 = client.post("/api/v1/rooms", json={"room_number": "NOTIF-101", "capacity": 4}, headers=boys_hdr).json()
    r2 = client.post("/api/v1/rooms", json={"room_number": "NOTIF-102", "capacity": 4}, headers=boys_hdr).json()
    r3 = client.post("/api/v1/rooms", json={"room_number": "NOTIF-103", "capacity": 4}, headers=boys_hdr).json()

    s1_hdr, s1_pk = create_and_login_student(client, "BOYS", "RN-STU-1", "Student One")
    s2_hdr, s2_pk = create_and_login_student(client, "BOYS", "RN-STU-2", "Student Two")
    assert client.post("/api/v1/rooms/assign", json={"student_pk": s1_pk, "room_id": r1["room_id"]}, headers=boys_hdr).status_code == 200
    assert client.post("/api/v1/rooms/assign", json={"student_pk": s2_pk, "room_id": r1["room_id"]}, headers=boys_hdr).status_code == 200

    # Initially 0 pending requests
    rooms_0 = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert rooms_0[r1["room_id"]]["pending_maintenance_count"] == 0
    assert rooms_0[r1["room_id"]]["urgent_maintenance_count"] == 0
    assert rooms_0[r2["room_id"]]["pending_maintenance_count"] == 0

    # Student 1 submits fan repair (Normal), Student 2 submits water heater (Urgent)
    m1 = client.post("/api/v1/maintenance/student", json={"asset_name": "Ceiling Fan", "issue": "Fan not spinning", "priority": "Normal"}, headers=s1_hdr)
    assert m1.status_code == 200
    assert client.get("/api/v1/rooms", headers=boys_hdr).json()
    rooms_1 = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert rooms_1[r1["room_id"]]["pending_maintenance_count"] == 1
    assert rooms_1[r1["room_id"]]["urgent_maintenance_count"] == 0

    m2 = client.post("/api/v1/maintenance/student", json={"asset_name": "Water Heater", "issue": "Water heater tripping", "priority": "Urgent"}, headers=s2_hdr)
    assert m2.status_code == 200
    rooms_2 = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert rooms_2[r1["room_id"]]["pending_maintenance_count"] == 2
    assert rooms_2[r1["room_id"]]["urgent_maintenance_count"] == 1
    assert rooms_2[r1["room_id"]]["has_urgent_maintenance"] is True
    assert rooms_2[r2["room_id"]]["pending_maintenance_count"] == 0
    assert rooms_2[r3["room_id"]]["pending_maintenance_count"] == 0

    # Opening / viewing room details must NOT clear unresolved count
    det = client.get(f"/api/v1/rooms/{r1['room_id']}", headers=boys_hdr).json()
    assert det["open_maintenance_count"] == 2
    assert det["pending_maintenance_count"] == 2
    assert det["urgent_maintenance_count"] == 1

    # Verify IN_PROGRESS still counts as unresolved
    m1_id = m1.json()["id"]
    m2_id = m2.json()["id"]
    assert client.patch(f"/api/v1/maintenance/{m1_id}", json={"status": "IN_PROGRESS"}, headers=boys_hdr).status_code == 200
    rooms_prog = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert rooms_prog[r1["room_id"]]["pending_maintenance_count"] == 2

    # Admin resolves the urgent request -> pending drops to 1, urgent drops to 0
    assert client.patch(f"/api/v1/maintenance/{m2_id}", json={"status": "RESOLVED"}, headers=boys_hdr).status_code == 200
    rooms_after_one = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert rooms_after_one[r1["room_id"]]["pending_maintenance_count"] == 1
    assert rooms_after_one[r1["room_id"]]["urgent_maintenance_count"] == 0
    assert rooms_after_one[r1["room_id"]]["has_urgent_maintenance"] is False

    # Admin closes remaining request -> pending drops to 0
    assert client.patch(f"/api/v1/maintenance/{m1_id}", json={"status": "CLOSED"}, headers=boys_hdr).status_code == 200
    rooms_zero = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    assert rooms_zero[r1["room_id"]]["pending_maintenance_count"] == 0

    # Create 10 more rooms & assert GET /api/v1/rooms uses constant grouped queries (no N+1)
    for i in range(10):
        client.post("/api/v1/rooms", json={"room_number": f"BULK-{i}", "capacity": 4}, headers=boys_hdr)

    sql_count = {"n": 0}
    def count_sql(conn, cursor, statement, parameters, context, executemany):
        if "SELECT" in statement.upper():
            sql_count["n"] += 1

    event.listen(db_engine, "before_cursor_execute", count_sql)
    try:
        res_all = client.get("/api/v1/rooms", headers=boys_hdr)
        assert res_all.status_code == 200
        assert len(res_all.json()) >= 13
    finally:
        event.remove(db_engine, "before_cursor_execute", count_sql)

    # Admin auth (1-2 selects) + rooms (1) + grouped occupancy (1) + grouped maintenance (1) <= 6 queries total
    assert sql_count["n"] <= 6, f"Expected grouped queries (no N+1), saw {sql_count['n']} SELECTs"


def test_room_maintenance_counts_boys_girls_hostel_isolation(client, db_session):
    boys_hdr = admin_headers(client, "BOYS")
    girls_hdr = admin_headers(client, "GIRLS")

    b_room = client.post("/api/v1/rooms", json={"room_number": "ISO-101", "capacity": 2}, headers=boys_hdr).json()
    g_room = client.post("/api/v1/rooms", json={"room_number": "ISO-101", "capacity": 2}, headers=girls_hdr).json()

    bs_hdr, bs_pk = create_and_login_student(client, "BOYS", "ISO-BOY-M1", "Boy Maint")
    gs_hdr, gs_pk = create_and_login_student(client, "GIRLS", "ISO-GIRL-M1", "Girl Maint")
    client.post("/api/v1/rooms/assign", json={"student_pk": bs_pk, "room_id": b_room["room_id"]}, headers=boys_hdr)
    client.post("/api/v1/rooms/assign", json={"student_pk": gs_pk, "room_id": g_room["room_id"]}, headers=girls_hdr)

    # 2 requests in BOYS, 1 Urgent in GIRLS
    client.post("/api/v1/maintenance/student", json={"asset_name": "Light", "issue": "Tube flickering", "priority": "Normal"}, headers=bs_hdr)
    client.post("/api/v1/maintenance/student", json={"asset_name": "Door", "issue": "Latch loose", "priority": "Normal"}, headers=bs_hdr)
    client.post("/api/v1/maintenance/student", json={"asset_name": "Geyser", "issue": "Sparking", "priority": "Urgent"}, headers=gs_hdr)

    boys_rooms = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=boys_hdr).json()}
    girls_rooms = {x["room_id"]: x for x in client.get("/api/v1/rooms", headers=girls_hdr).json()}

    assert boys_rooms[b_room["room_id"]]["pending_maintenance_count"] == 2
    assert boys_rooms[b_room["room_id"]]["urgent_maintenance_count"] == 0
    assert g_room["room_id"] not in boys_rooms

    assert girls_rooms[g_room["room_id"]]["pending_maintenance_count"] == 1
    assert girls_rooms[g_room["room_id"]]["urgent_maintenance_count"] == 1
    assert b_room["room_id"] not in girls_rooms

    # Cross-hostel direct room access denied
    assert client.get(f"/api/v1/rooms/{g_room['room_id']}", headers=boys_hdr).status_code == 404
    assert client.get(f"/api/v1/rooms/{b_room['room_id']}", headers=girls_hdr).status_code == 404
