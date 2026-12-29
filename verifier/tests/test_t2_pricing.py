"""T2 工时计价、会员优惠、优惠券与完成快照。"""
from __future__ import annotations


def create_order(client, *, customer_id=1, technician_id=2, labor_minutes=3, **extra):
    payload = {
        "customer_id": customer_id,
        "title": "报价用例",
        "appliance": "空调",
        "priority": 2,
        "technician_id": technician_id,
        "labor_minutes": labor_minutes,
        **extra,
    }
    response = client.post("/api/orders", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def quote(client, order_id):
    response = client.get(f"/api/orders/{order_id}/quote")
    assert response.status_code == 200, response.text
    return response.json()


def test_t2_expert_silver_breakdown_for_seed_order(client):
    data = quote(client, 7)
    assert data["parts_cents"] == 42700
    assert data["labor_cents"] == 15900
    assert data["labor_rate_cents"] == 265
    assert data["labor_minutes"] == 60
    assert data["technician_level"] == "expert"
    assert data["member_tier"] == "silver"
    assert data["member_discount_cents"] == 795
    assert data["subtotal_cents"] == 57805
    assert data["coupon_cents"] == 0
    assert data["coupon_applied"] is False
    assert data["coupon_discount_cents"] == 0
    assert data["total_cents"] == 57805
    assert data["locked"] is False

    detail = client.get("/api/orders/7").json()
    assert detail["coupon_cents"] == 0
    assert detail["coupon_min_subtotal_cents"] == 0
    assert detail["total_cents"] is None
    assert detail["price_snapshot"] is None


def test_t2_labor_rates_by_technician_level_and_unassigned(client):
    expected = {1: 1250, 2: 1780, 3: 2650}
    for tech_id, labor in expected.items():
        order = create_order(client, technician_id=tech_id, labor_minutes=10)
        data = quote(client, order["id"])
        assert data["labor_cents"] == labor
        assert data["labor_rate_cents"] == labor // 10
        unassigned = create_order(client, technician_id=None, labor_minutes=60)
        data2 = quote(client, unassigned["id"])
        assert data2["labor_cents"] == 0
        assert data2["labor_rate_cents"] == 0
        assert data2["technician_level"] is None


def test_t2_member_discount_rounds_half_up(client):
    gold = create_order(client, customer_id=3, technician_id=2, labor_minutes=3)
    data = quote(client, gold["id"])
    assert data["labor_cents"] == 534
    assert data["member_discount_cents"] == 53
    assert data["subtotal_cents"] == 481
    assert data["total_cents"] == 481

    silver = create_order(client, customer_id=2, technician_id=2, labor_minutes=3)
    data = quote(client, silver["id"])
    assert data["labor_cents"] == 534
    assert data["member_discount_cents"] == 27
    assert data["subtotal_cents"] == 507
    assert data["total_cents"] == 507

    regular = create_order(client, customer_id=1, technician_id=2, labor_minutes=3)
    data = quote(client, regular["id"])
    assert data["member_discount_cents"] == 0
    assert data["total_cents"] == 534


def test_t2_coupon_threshold_cap_and_echo(client):
    applied = create_order(
        client,
        customer_id=3,
        technician_id=2,
        labor_minutes=3,
        coupon_cents=1000,
        coupon_min_subtotal_cents=500,
    )
    data = quote(client, applied["id"])
    assert data["subtotal_cents"] == 481
    assert data["coupon_cents"] == 1000
    assert data["coupon_applied"] is True
    assert data["coupon_discount_cents"] == 481
    assert data["total_cents"] == 0

    below = create_order(
        client,
        customer_id=3,
        technician_id=2,
        labor_minutes=3,
        coupon_cents=1000,
        coupon_min_subtotal_cents=600,
    )
    data = quote(client, below["id"])
    assert data["coupon_cents"] == 1000
    assert data["coupon_applied"] is False
    assert data["coupon_discount_cents"] == 0
    assert data["total_cents"] == 481

    exact = create_order(
        client,
        customer_id=3,
        technician_id=2,
        labor_minutes=3,
        coupon_cents=481,
        coupon_min_subtotal_cents=481,
    )
    data = quote(client, exact["id"])
    assert data["coupon_applied"] is True
    assert data["coupon_discount_cents"] == 481
    assert data["total_cents"] == 0

    zero = create_order(
        client, customer_id=3, technician_id=2, labor_minutes=3, coupon_cents=0, coupon_min_subtotal_cents=0
    )
    data = quote(client, zero["id"])
    assert data["coupon_applied"] is False
    assert data["coupon_discount_cents"] == 0
    assert data["total_cents"] == 481


def test_t2_coupon_validation(client):
    base = {
        "customer_id": 1,
        "title": "非法优惠券",
        "appliance": "空调",
        "priority": 2,
    }
    for extra in (
        {"coupon_cents": -1},
        {"coupon_cents": 100001},
        {"coupon_min_subtotal_cents": -1},
        {"coupon_min_subtotal_cents": 1000001},
        {"coupon_cents": "abc"},
    ):
        response = client.post("/api/orders", json={**base, **extra})
        assert response.status_code == 422, (extra, response.status_code, response.text)

    assert (
        client.patch("/api/orders/1", json={"version": 1, "coupon_cents": -5}).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/orders/1", json={"version": 1, "coupon_min_subtotal_cents": 1000001}
        ).status_code
        == 422
    )
    assert client.get("/api/orders/1").json()["version"] == 1


def test_t2_patch_coupon_changes_quote(client):
    updated = client.patch(
        "/api/orders/1",
        json={
            "version": 1,
            "coupon_cents": 5000,
            "coupon_min_subtotal_cents": 40000,
        },
    )
    assert updated.status_code == 200, updated.text
    version = updated.json()["version"]
    data = quote(client, 1)
    assert data["parts_cents"] == 42700
    assert data["labor_cents"] == 0
    assert data["coupon_applied"] is True
    assert data["coupon_discount_cents"] == 5000
    assert data["total_cents"] == 37700

    updated = client.patch(
        "/api/orders/1", json={"version": version, "coupon_min_subtotal_cents": 50000}
    )
    assert updated.status_code == 200
    data = quote(client, 1)
    assert data["coupon_cents"] == 5000
    assert data["coupon_applied"] is False
    assert data["coupon_discount_cents"] == 0
    assert data["total_cents"] == 42700


def test_t2_completion_freezes_snapshot(harness, client):
    before = quote(client, 7)
    assert before["total_cents"] == 57805
    assert before["locked"] is False

    completed = client.patch("/api/orders/7", json={"version": 1, "status": "completed"})
    assert completed.status_code == 200, completed.text
    body = completed.json()
    assert body["total_cents"] == 57805
    assert body["price_snapshot"] is not None
    assert body["price_snapshot"]["total_cents"] == 57805
    assert body["price_snapshot"]["locked"] is True
    assert body["price_snapshot"]["member_discount_cents"] == 795

    row = client.get("/api/orders/7").json()
    assert row["total_cents"] == 57805
    assert row["price_snapshot"]["member_discount_cents"] == 795
    version = completed.json()["version"]

    harness.execute("UPDATE parts SET unit_price_cents = 99999 WHERE id = 3")
    after = quote(client, 7)
    assert after["locked"] is True
    assert after["parts_cents"] == before["parts_cents"]
    assert after["total_cents"] == before["total_cents"] == 57805
    detail = client.get("/api/orders/7").json()
    assert detail["price_snapshot"]["total_cents"] == 57805
    assert detail["total_cents"] == 57805

    terminal = client.patch("/api/orders/7", json={"version": version, "priority": 1})
    assert terminal.status_code == 409
    assert terminal.json()["detail"] == "terminal_state"
    assert quote(client, 7)["total_cents"] == 57805


def test_t2_active_and_cancelled_quotes_are_live(client):
    detail = client.get("/api/orders/1").json()
    assert detail["total_cents"] is None
    assert detail["price_snapshot"] is None
    data = quote(client, 1)
    assert data["locked"] is False
    assert data["total_cents"] == 42700
    assert data["labor_cents"] == 0

    cancelled = client.patch("/api/orders/1", json={"version": 1, "status": "cancelled"})
    assert cancelled.status_code == 200
    data = quote(client, 1)
    assert data["locked"] is False
    assert data["total_cents"] == 42700
    assert cancelled.json()["total_cents"] is None
    assert cancelled.json()["price_snapshot"] is None


def test_t2_seeded_completed_orders_have_snapshots(client):
    expectations = {10: 21346, 11: 41332, 12: 8050}
    for order_id, total in expectations.items():
        data = quote(client, order_id)
        assert data["locked"] is True, order_id
        assert data["total_cents"] == total, (order_id, data)
        detail = client.get(f"/api/orders/{order_id}").json()
        assert detail["total_cents"] == total
        assert detail["price_snapshot"] is not None
        assert detail["price_snapshot"]["locked"] is True
        assert detail["price_snapshot"]["total_cents"] == total

    order10 = quote(client, 10)
    assert order10["parts_cents"] == 11200
    assert order10["labor_cents"] == 10680
    assert order10["member_discount_cents"] == 534
    order11 = quote(client, 11)
    assert order11["member_discount_cents"] == 1193
    assert order11["subtotal_cents"] == 41332
