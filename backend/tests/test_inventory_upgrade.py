from tests.conftest import admin_headers


def test_room_based_inventory_lifecycle_mixed_conditions_and_sync(client):
    boys_hdr = admin_headers(client, "BOYS")

    # 1. Create a new room (plus existing rooms) and confirm dashboard picks it up automatically
    created_room = client.post(
        "/api/v1/rooms",
        json={"room_number": "INV-201", "capacity": 4, "floor": "2", "block": "B"},
        headers=boys_hdr,
    )
    assert created_room.status_code == 201
    room_id = created_room.json()["room_id"]

    dash0 = client.get("/api/v1/room-requirements/dashboard", headers=boys_hdr)
    assert dash0.status_code == 200
    card0 = next(r for r in dash0.json()["rooms"] if r["room_id"] == room_id)
    assert card0["total_quantity"] == 0

    # 2. Add custom item ("Ceiling Fan") + deduplicate spaced/cased add (" ceiling  fan ")
    add1 = client.post(
        f"/api/v1/room-requirements/rooms/{room_id}/items",
        json={"item_name": "Ceiling Fan", "quantity": 2, "condition": "Working", "remarks": "Initial install"},
        headers=boys_hdr,
    )
    assert add1.status_code == 200
    item_id = add1.json()["id"]

    add2 = client.post(
        f"/api/v1/room-requirements/rooms/{room_id}/items",
        json={"item_name": " ceiling  fan ", "quantity": 1, "condition": "Working"},
        headers=boys_hdr,
    )
    assert add2.status_code == 200
    assert add2.json()["id"] == item_id
    assert add2.json()["quantity"] == 3

    # 3. Partial condition split: move 1 of 3 Working fans -> Damaged; total must remain 3!
    split = client.patch(
        f"/api/v1/room-requirements/rooms/{room_id}/items/{item_id}",
        json={"move_quantity": 1, "condition": "Damaged", "remarks": "Blade bent"},
        headers=boys_hdr,
    )
    assert split.status_code == 200
    assert split.json()["split"] is True

    # Invalid negative quantity or invalid split > remaining rejected
    assert client.post(
        f"/api/v1/room-requirements/rooms/{room_id}/items",
        json={"item_name": "Chair", "quantity": -2, "condition": "Working"},
        headers=boys_hdr,
    ).status_code == 422
    assert client.patch(
        f"/api/v1/room-requirements/rooms/{room_id}/items/{item_id}",
        json={"move_quantity": 5, "condition": "Under Repair"},
        headers=boys_hdr,
    ).status_code == 422

    # Add Under Repair Light & Working Cupboard
    client.post(
        f"/api/v1/room-requirements/rooms/{room_id}/items",
        json={"item_name": "Tube Light", "quantity": 2, "condition": "Under Repair"},
        headers=boys_hdr,
    )
    client.post(
        f"/api/v1/room-requirements/rooms/{room_id}/items",
        json={"item_name": "Cupboard", "quantity": 1, "condition": "Not Working"},
        headers=boys_hdr,
    )

    # 4. Verify Individual Room Inventory & Dashboard counts
    room_inv = client.get(f"/api/v1/room-requirements/rooms/{room_id}", headers=boys_hdr).json()
    assert room_inv["summary"]["total_quantity"] == 6
    assert room_inv["summary"]["working_quantity"] == 2
    assert room_inv["summary"]["damaged_quantity"] == 2  # 1 Damaged Fan + 1 Not Working Cupboard
    assert room_inv["summary"]["under_repair_quantity"] == 2

    dash1 = client.get("/api/v1/room-requirements/dashboard", headers=boys_hdr).json()
    card1 = next(r for r in dash1["rooms"] if r["room_id"] == room_id)
    assert card1["fan_quantity"] == 3
    assert card1["light_quantity"] == 2
    assert card1["other_quantity"] == 1
    assert card1["damaged_quantity"] == 2
    assert card1["under_repair_quantity"] == 2

    # 5. Verify synchronization with existing Room Details page endpoint (single source of truth)
    room_details = client.get(f"/api/v1/rooms/{room_id}", headers=boys_hdr).json()
    fan_rows = [it for it in room_details["inventory"] if it["requirement"] == "Ceiling Fan"]
    assert sum(it["quantity"] for it in fan_rows) == 3
    assert {it["condition"]: it["quantity"] for it in fan_rows} == {"Working": 2, "Damaged": 1}

    # 6. Remove Cupboard row & verify history permanently preserves all transitions including removal
    cupboard_row = next(it for it in room_inv["items"] if it["item_name"] == "Cupboard")
    assert client.delete(f"/api/v1/room-requirements/rooms/{room_id}/item/{cupboard_row['id']}", headers=boys_hdr).status_code == 200

    history = client.get(f"/api/v1/room-requirements/rooms/{room_id}/history", headers=boys_hdr).json()
    assert any(
        h["item_name"] == "Cupboard" and h["previous_quantity"] == 1 and h["updated_quantity"] == 0 and h["room_number"] == "INV-201"
        for h in history
    )
    assert any(h["action"] == "ROOM_INVENTORY_CONDITION_SPLIT" and h["item_name"] == "Ceiling Fan" for h in history)


def test_bulk_inventory_add_vs_replace_and_hostel_isolation(client):
    boys_hdr = admin_headers(client, "BOYS")
    girls_hdr = admin_headers(client, "GIRLS")

    b_room1 = client.post("/api/v1/rooms", json={"room_number": "BLK-B1", "capacity": 6}, headers=boys_hdr).json()["room_id"]
    b_room2 = client.post("/api/v1/rooms", json={"room_number": "BLK-B2", "capacity": 6}, headers=boys_hdr).json()["room_id"]
    g_room = client.post("/api/v1/rooms", json={"room_number": "BLK-G1", "capacity": 6}, headers=girls_hdr).json()["room_id"]

    # Seed existing 1 Fan in b_room1
    client.post(
        f"/api/v1/room-requirements/rooms/{b_room1}/items",
        json={"item_name": "Fan", "quantity": 1, "condition": "Working"},
        headers=boys_hdr,
    )

    # Bulk ADD standard template -> b_room1 Fan becomes 1+3=4, b_room2 Fan becomes 3
    bulk_add = client.post(
        "/api/v1/room-requirements/bulk",
        json={
            "room_ids": [b_room1, b_room2],
            "mode": "add",
            "items": [
                {"item_name": "Fan", "quantity": 3, "condition": "Working"},
                {"item_name": "Light", "quantity": 4, "condition": "Working"},
                {"item_name": "Cot", "quantity": 6, "condition": "Working"},
                {"item_name": "Bench", "quantity": 2, "condition": "Working"},
            ],
        },
        headers=boys_hdr,
    )
    assert bulk_add.status_code == 200
    assert client.get(f"/api/v1/room-requirements/rooms/{b_room1}", headers=boys_hdr).json()["summary"]["total_quantity"] == 16
    assert client.get(f"/api/v1/room-requirements/rooms/{b_room2}", headers=boys_hdr).json()["summary"]["total_quantity"] == 15

    # Bulk REPLACE resets stock explicitly to template
    bulk_rep = client.post(
        "/api/v1/room-requirements/bulk",
        json={
            "room_ids": [b_room1],
            "mode": "replace",
            "items": [{"item_name": "Geyser Heater", "quantity": 1, "condition": "Working"}],
        },
        headers=boys_hdr,
    )
    assert bulk_rep.status_code == 200
    r1_after = client.get(f"/api/v1/room-requirements/rooms/{b_room1}", headers=boys_hdr).json()
    assert r1_after["summary"]["total_quantity"] == 1
    assert r1_after["items"][0]["item_name"] == "Geyser Heater"

    # Cross-hostel isolation: Girls admin cannot view, add, bulk-edit, or view history of Boys room (and vice versa)
    assert client.get(f"/api/v1/room-requirements/rooms/{b_room1}", headers=girls_hdr).status_code == 404
    assert client.post(
        f"/api/v1/room-requirements/rooms/{b_room1}/items",
        json={"item_name": "Fan", "quantity": 1, "condition": "Working"},
        headers=girls_hdr,
    ).status_code == 404
    assert client.post(
        "/api/v1/room-requirements/bulk",
        json={"room_ids": [b_room1], "mode": "add", "items": [{"item_name": "Fan", "quantity": 1}]},
        headers=girls_hdr,
    ).status_code == 404
    assert client.get(f"/api/v1/room-requirements/history?room_id={b_room1}", headers=girls_hdr).status_code == 404

    # Girls inventory works independently
    g_add = client.post(
        f"/api/v1/room-requirements/rooms/{g_room}/items",
        json={"item_name": "Cot", "quantity": 4, "condition": "Working"},
        headers=girls_hdr,
    )
    assert g_add.status_code == 200
    g_dash = client.get("/api/v1/room-requirements/dashboard", headers=girls_hdr).json()
    g_card = next(r for r in g_dash["rooms"] if r["room_id"] == g_room)
    assert g_card["cot_quantity"] == 4
    assert b_room1 not in {r["room_id"] for r in g_dash["rooms"]}
