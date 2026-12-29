"""T5 显式 null / 类型 / 越界校验：422 JSON 且无版本或数据库副作用。"""
from __future__ import annotations

NON_CLEARABLE = [
    "title",
    "priority",
    "labor_minutes",
    "status",
    "coupon_cents",
    "coupon_min_subtotal_cents",
]

BASE_ORDER_PAYLOAD = {
    "customer_id": 1,
    "title": "校验用例",
    "appliance": "空调",
    "priority": 2,
    "labor_minutes": 15,
}


def assert_json_422(response):
    assert response.status_code == 422, (response.status_code, response.text)
    assert response.headers.get("content-type", "").startswith("application/json")
    body = response.json()
    assert "detail" in body


def test_t5_patch_rejects_explicit_null_without_side_effects(harness, client):
    before = client.get("/api/orders/1").json()
    assert before["version"] == 1
    for field in NON_CLEARABLE:
        response = client.patch("/api/orders/1", json={"version": 1, field: None})
        assert_json_422(response)
        after = client.get("/api/orders/1").json()
        assert after["version"] == 1, (field, after["version"])
        assert after[field] == before[field], (field, after[field], before[field])
        row = harness.query(
            "SELECT version, title, priority, labor_minutes, status, coupon_cents, "
            "coupon_min_subtotal_cents FROM work_orders WHERE id = 1"
        )[0]
        assert row["version"] == 1, (field, row)
    assert harness.scalar("SELECT COUNT(*) FROM work_orders") == 16


def test_t5_patch_rejects_invalid_types_and_ranges_without_side_effects(harness, client):
    before = client.get("/api/orders/1").json()
    cases = [
        ("title", ""),
        ("title", "   "),
        ("title", "x" * 121),
        ("title", 123),
        ("priority", 0),
        ("priority", 4),
        ("priority", True),
        ("priority", False),
        ("priority", 1.0),
        ("priority", 2.0),
        ("priority", 3.0),
        ("priority", "1"),
        ("priority", 1.5),
        ("priority", "high"),
        ("labor_minutes", -1),
        ("labor_minutes", 601),
        ("labor_minutes", "30"),
        ("labor_minutes", 1.5),
        ("status", "done"),
        ("status", 1),
        ("status", 1.5),
        ("coupon_cents", -1),
        ("coupon_cents", 100001),
        ("coupon_cents", "10"),
        ("coupon_cents", 1.5),
        ("coupon_min_subtotal_cents", -1),
        ("coupon_min_subtotal_cents", 1000001),
        ("coupon_min_subtotal_cents", "10"),
        ("coupon_min_subtotal_cents", 1.5),
    ]
    for field, value in cases:
        response = client.patch("/api/orders/1", json={"version": 1, field: value})
        assert_json_422(response)
        after = client.get("/api/orders/1").json()
        assert after["version"] == 1, (field, value, after["version"])
        assert after[field] == before[field], (field, value, after[field], before[field])
    row = harness.query(
        "SELECT version, title, priority, labor_minutes, status, coupon_cents, "
        "coupon_min_subtotal_cents FROM work_orders WHERE id = 1"
    )[0]
    assert row["version"] == 1
    assert harness.scalar("SELECT COUNT(*) FROM work_orders") == 16


def test_t5_patch_version_null_or_fraction_rejected(client):
    for version in (None, 1.5, "abc", 0, -1):
        response = client.patch("/api/orders/1", json={"version": version, "title": "x"})
        assert_json_422(response)
    assert client.get("/api/orders/1").json()["version"] == 1


def test_t5_patch_clearable_fields_keep_clear_semantics(client):
    first = client.patch("/api/orders/1", json={"version": 1, "scheduled_at": None})
    assert first.status_code == 200, first.text
    assert first.json()["scheduled_at"] is None
    assert first.json()["version"] == 2

    second = client.patch("/api/orders/1", json={"version": 2, "technician_id": None})
    assert second.status_code == 200, second.text
    assert second.json()["technician"] is None
    assert second.json()["status"] == "open"
    assert second.json()["version"] == 3

    # assigned 工单允许清空预约时间；不允许把师傅清空。
    cleared = client.patch("/api/orders/6", json={"version": 1, "scheduled_at": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["scheduled_at"] is None
    assert cleared.json()["version"] == 2
    denied = client.patch("/api/orders/6", json={"version": 2, "technician_id": None})
    assert denied.status_code == 409
    assert denied.json()["detail"] == "technician_required"
    detail = client.get("/api/orders/6").json()
    assert detail["version"] == 2
    assert detail["technician"]["id"] == 3


def test_t5_create_rejects_null_types_and_ranges_without_side_effects(client):
    for field, value in (
        ("title", None),
        ("priority", None),
        ("labor_minutes", None),
        ("coupon_cents", None),
        ("coupon_min_subtotal_cents", None),
        ("coupon_cents", -1),
        ("coupon_cents", 100001),
        ("coupon_cents", "10"),
        ("coupon_cents", 1.5),
        ("coupon_min_subtotal_cents", -1),
        ("coupon_min_subtotal_cents", 1000001),
        ("priority", 4),
        ("priority", True),
        ("priority", False),
        ("priority", 1.0),
        ("priority", 2.0),
        ("priority", 3.0),
        ("priority", 1.5),
        ("labor_minutes", 601),
        ("labor_minutes", "30"),
    ):
        response = client.post(
            "/api/orders", json={**BASE_ORDER_PAYLOAD, field: value}
        )
        assert_json_422(response)
    assert client.get("/api/orders", params={"page_size": 50}).json()["total"] == 16

    valid = client.post(
        "/api/orders",
        json={
            **BASE_ORDER_PAYLOAD,
            "technician_id": None,
            "scheduled_at": None,
        },
    )
    assert valid.status_code == 201, valid.text
    assert valid.json()["status"] == "open"
    assert valid.json()["technician"] is None
    assert valid.json()["scheduled_at"] is None


def test_t5_priority_rejects_bool_and_float_for_create_and_patch(harness, client):
    """R2-D1: priority 只接受 JSON 整数 1/2/3；true/false/1.0/2.0/3.0 均 422 且无副作用。"""
    values = [True, False, 1.0, 2.0, 3.0]
    for value in values:
        response = client.post(
            "/api/orders", json={**BASE_ORDER_PAYLOAD, "priority": value}
        )
        assert_json_422(response)
        assert client.get("/api/orders", params={"page_size": 50}).json()["total"] == 16
        assert harness.scalar("SELECT COUNT(*) FROM work_orders") == 16

    before = harness.query(
        "SELECT version, priority FROM work_orders WHERE id = 1"
    )[0]
    assert before == {"version": 1, "priority": 2}
    for value in values:
        response = client.patch(
            "/api/orders/1", json={"version": 1, "priority": value}
        )
        assert_json_422(response)
        detail = client.get("/api/orders/1").json()
        assert detail["version"] == 1
        assert detail["priority"] == 2
        row = harness.query(
            "SELECT version, priority FROM work_orders WHERE id = 1"
        )[0]
        assert row == {"version": 1, "priority": 2}
