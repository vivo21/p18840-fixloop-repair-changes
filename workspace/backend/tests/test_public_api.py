"""v1 公开测试：既有功能与回归行为。"""
from __future__ import annotations


def test_health_seed_and_catalog(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    data = client.get("/api/orders", params={"page_size": 50}).json()
    assert data["total"] == 16
    assert data["summary"]["by_status"] == {
        "open": 4,
        "assigned": 3,
        "in_progress": 4,
        "completed": 3,
        "cancelled": 2,
    }
    assert len(client.get("/api/parts").json()["items"]) == 8
    assert len(client.get("/api/customers").json()["items"]) == 5
    assert len(client.get("/api/technicians").json()["items"]) == 4


def test_list_search_is_literal_substring_and_case_insensitive(client):
    data = client.get("/api/orders", params={"search": "洗衣机", "page_size": 50}).json()
    assert data["total"] == 3
    assert {item["title"] for item in data["items"]} == {
        "洗衣机脱水时剧烈震动",
        "滚筒洗衣机排水缓慢",
        "洗衣机进水不止",
    }
    lower = client.get("/api/orders", params={"search": "wo-1007"}).json()
    assert lower["total"] == 1
    assert lower["items"][0]["code"] == "WO-1007"


def test_list_filters_summary_and_pagination(client):
    data = client.get(
        "/api/orders", params={"status": "in_progress", "page_size": 2, "page": 2}
    ).json()
    assert data["total"] == 4
    assert data["total_pages"] == 2
    assert data["page"] == 2
    assert len(data["items"]) == 2
    assert data["summary"]["total"] == 4
    assert data["summary"]["by_status"] == {
        "open": 0,
        "assigned": 0,
        "in_progress": 4,
        "completed": 0,
        "cancelled": 0,
    }

    combo = client.get(
        "/api/orders", params={"status": "in_progress", "priority": 1}
    ).json()
    assert combo["total"] == 1
    assert combo["items"][0]["code"] == "WO-1007"


def test_list_ordering_and_pages_have_no_duplicates(client):
    ids = []
    for page in range(1, 5):
        data = client.get(
            "/api/orders", params={"page_size": 5, "page": page}
        ).json()
        ids.extend(item["id"] for item in data["items"])
    assert len(ids) == 16
    assert len(set(ids)) == 16
    assert ids[:5] == [15, 1, 2, 4, 3]


def test_order_detail_has_parts_and_quote(client):
    detail = client.get("/api/orders/7").json()
    assert detail["code"] == "WO-1007"
    assert detail["customer"] == {"id": 2, "name": "李承泽", "member_tier": "silver"}
    assert detail["technician"] == {"id": 3, "name": "孙师傅", "level": "expert"}
    assert [(line["sku"], line["qty"]) for line in detail["parts"]] == [
        ("BRD-003", 1),
        ("FAN-007", 1),
    ]
    quote = client.get("/api/orders/7/quote").json()
    assert quote["parts_cents"] == 42700
    assert quote["labor_cents"] == 15900
    assert quote["member_discount_cents"] == 795
    assert quote["total_cents"] == 57805
    assert quote["locked"] is False


def test_create_order_validation_and_assignment(client):
    payload = {
        "customer_id": 1,
        "title": "  冰箱异响  ",
        "appliance": "冰箱",
        "priority": 2,
    }
    created = client.post("/api/orders", json=payload)
    assert created.status_code == 201
    order = created.json()
    assert order["title"] == "冰箱异响"
    assert order["status"] == "open"
    assert order["version"] == 1
    assert order["code"] == "WO-1017"
    assert order["scheduled_at"] is None

    assigned = client.post(
        "/api/orders",
        json={**payload, "technician_id": 2, "scheduled_at": "2026-12-20T09:00:00+08:00"},
    )
    assert assigned.status_code == 201
    assert assigned.json()["status"] == "assigned"
    assert assigned.json()["scheduled_at"] == "2026-12-20T01:00:00Z"

    naive = client.post(
        "/api/orders", json={**payload, "scheduled_at": "2026-12-20T09:00:00"}
    )
    assert naive.status_code == 422
    assert naive.json()["detail"] == "invalid_scheduled_at"

    assert client.post("/api/orders", json={**payload, "customer_id": 999}).status_code == 404
    inactive = client.post("/api/orders", json={**payload, "technician_id": 4})
    assert inactive.status_code == 422
    assert inactive.json()["detail"] == "unknown_technician"


def test_patch_version_conflict_and_basic_update(client):
    conflict = client.patch("/api/orders/1", json={"version": 99, "title": "新标题"})
    assert conflict.status_code == 409
    body = conflict.json()
    assert body["detail"] == "version_conflict"
    assert body["current"]["id"] == 1
    assert body["current"]["version"] == 1
    assert client.get("/api/orders/1").json()["title"] == "空调不制冷，出风有异味"

    updated = client.patch("/api/orders/1", json={"version": 1, "title": "新标题"})
    assert updated.status_code == 200
    assert updated.json()["version"] == 2
    assert updated.json()["title"] == "新标题"


def test_status_machine_and_terminal_state(client):
    bad = client.patch("/api/orders/1", json={"version": 1, "status": "in_progress"})
    assert bad.status_code == 409
    assert bad.json()["detail"] == "invalid_transition"

    missing_tech = client.patch("/api/orders/1", json={"version": 1, "status": "assigned"})
    assert missing_tech.status_code == 409
    assert missing_tech.json()["detail"] == "technician_required"

    assigned = client.patch(
        "/api/orders/1",
        json={"version": 1, "status": "assigned", "technician_id": 2},
    )
    assert assigned.status_code == 200
    version = assigned.json()["version"]

    started = client.patch("/api/orders/1", json={"version": version, "status": "in_progress"})
    assert started.status_code == 200
    version = started.json()["version"]

    labor = client.patch("/api/orders/1", json={"version": version, "labor_minutes": 15})
    assert labor.status_code == 200
    version = labor.json()["version"]

    completed = client.patch("/api/orders/1", json={"version": version, "status": "completed"})
    assert completed.status_code == 200
    assert completed.json()["completed_at"] is not None
    assert completed.json()["total_cents"] is not None
    version = completed.json()["version"]

    terminal = client.patch("/api/orders/1", json={"version": version, "title": "改不了"})
    assert terminal.status_code == 409
    assert terminal.json()["detail"] == "terminal_state"


def test_old_rule_quote_uses_technician_level(client):
    quote = client.get("/api/orders/5/quote").json()
    assert quote["labor_cents"] == 3750
    assert quote["labor_rate_cents"] == 125
    assert quote["member_discount_cents"] == 188
    assert quote["parts_cents"] == 0
    assert quote["total_cents"] == 3562


def test_old_rule_parts_add_reserves_stock(client):
    added = client.post(
        "/api/orders/1/parts",
        json={"part_id": 8, "qty": 2},
        headers={"Idempotency-Key": "public-reserve-1"},
    )
    assert added.status_code == 201
    lines = {line["part_id"]: line for line in added.json()["parts"]}
    assert lines[8]["qty"] == 2
    assert lines[8]["reserved_qty"] == 2

    parts = {item["id"]: item for item in client.get("/api/parts").json()["items"]}
    assert parts[8]["stock_qty"] == 10
    assert parts[8]["reserved_qty"] == 2
    assert parts[8]["available_qty"] == 8

    missing_key = client.post("/api/orders/1/parts", json={"part_id": 7, "qty": 2})
    assert missing_key.status_code == 422

    replay = client.post(
        "/api/orders/1/parts",
        json={"part_id": 8, "qty": 2},
        headers={"Idempotency-Key": "public-reserve-1"},
    )
    assert replay.status_code == 201
    assert replay.json() == added.json()
    parts = {item["id"]: item for item in client.get("/api/parts").json()["items"]}
    assert parts[8]["reserved_qty"] == 2

    insufficient = client.post(
        "/api/orders/1/parts",
        json={"part_id": 7, "qty": 3},
        headers={"Idempotency-Key": "public-reserve-2"},
    )
    assert insufficient.status_code == 409
    assert insufficient.json()["detail"] == "insufficient_stock"

    closed = client.post(
        "/api/orders/13/parts",
        json={"part_id": 1, "qty": 1},
        headers={"Idempotency-Key": "public-reserve-3"},
    )
    assert closed.status_code == 409
    assert closed.json()["detail"] == "order_closed"

    invalid = client.post(
        "/api/orders/1/parts",
        json={"part_id": 8, "qty": 0},
        headers={"Idempotency-Key": "public-reserve-4"},
    )
    assert invalid.status_code == 422
