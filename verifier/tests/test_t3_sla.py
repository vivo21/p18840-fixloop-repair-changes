"""T3 SLA：营业时间、节假日与状态筛选。"""
from __future__ import annotations


def set_now(monkeypatch, value: str) -> None:
    monkeypatch.setenv("FIXLOOP_NOW", value)


def create_order(client, *, priority=1, **extra):
    payload = {
        "customer_id": 1,
        "title": "SLA 用例",
        "appliance": "空调",
        "priority": priority,
        **extra,
    }
    response = client.post("/api/orders", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_t3_business_hours_priority_mapping(monkeypatch, client):
    set_now(monkeypatch, "2026-12-21T01:00:00Z")  # 周一 09:00 东八区
    expected = {
        1: (4, "2026-12-21T05:00:00Z"),
        2: (8, "2026-12-21T09:00:00Z"),
        3: (16, "2026-12-22T08:00:00Z"),
    }
    created = {}
    for priority in (1, 2, 3):
        order = create_order(client, priority=priority)
        created[priority] = order
        hours, due = expected[priority]
        assert order["sla_hours"] == hours
        assert order["sla_due_at"] == due
        assert order["sla_state"] == "on_track"
        assert order["created_at"] == "2026-12-21T01:00:00Z"

    listed = {item["id"]: item for item in client.get("/api/orders", params={"page_size": 50}).json()["items"]}
    for priority, order in created.items():
        item = listed[order["id"]]
        assert item["sla_hours"] == expected[priority][0]
        assert item["sla_due_at"] == expected[priority][1]
        assert item["sla_state"] == "on_track"


def test_t3_after_hours_start_next_open(monkeypatch, client):
    set_now(monkeypatch, "2026-12-21T10:00:00Z")  # 周一 18:00，恰好打烊
    order = create_order(client, priority=3)
    assert order["sla_due_at"] == "2026-12-23T08:00:00Z"

    set_now(monkeypatch, "2026-12-21T10:30:00Z")  # 18:30
    order = create_order(client, priority=1)
    assert order["sla_due_at"] == "2026-12-22T05:00:00Z"


def test_t3_sunday_and_holidays_are_skipped(monkeypatch, client):
    set_now(monkeypatch, "2026-12-20T03:00:00Z")  # 周日 11:00
    sunday = create_order(client, priority=2)
    assert sunday["sla_due_at"] == "2026-12-21T09:00:00Z"

    set_now(monkeypatch, "2026-12-31T09:00:00Z")  # 周四 17:00
    bridge = create_order(client, priority=1)
    assert bridge["sla_due_at"] == "2027-01-04T04:00:00Z"

    set_now(monkeypatch, "2026-12-31T16:00:00Z")  # 元旦当天 00:00
    holiday_start = create_order(client, priority=1)
    assert holiday_start["sla_due_at"] == "2027-01-04T05:00:00Z"


def test_t3_exact_boundaries(monkeypatch, client):
    set_now(monkeypatch, "2026-12-21T01:00:00Z")  # 09:00
    order = create_order(client, priority=1)
    assert order["sla_due_at"] == "2026-12-21T05:00:00Z"  # 13:00

    set_now(monkeypatch, "2026-12-21T06:00:00Z")  # 14:00
    order = create_order(client, priority=1)
    assert order["sla_due_at"] == "2026-12-21T10:00:00Z"  # 18:00 当日

    set_now(monkeypatch, "2026-12-21T07:00:00Z")  # 15:00
    order = create_order(client, priority=1)
    assert order["sla_due_at"] == "2026-12-22T02:00:00Z"  # 次日 10:00


def test_t3_priority_change_recomputes_due(monkeypatch, client):
    set_now(monkeypatch, "2026-12-21T01:00:00Z")
    order = create_order(client, priority=3)
    assert order["sla_due_at"] == "2026-12-22T08:00:00Z"
    updated = client.patch(
        f"/api/orders/{order['id']}", json={"version": 1, "priority": 1}
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["priority"] == 1
    assert body["sla_hours"] == 4
    assert body["sla_due_at"] == "2026-12-21T05:00:00Z"
    assert body["created_at"] == "2026-12-21T01:00:00Z"

    updated = client.patch(
        f"/api/orders/{order['id']}", json={"version": body["version"], "priority": 2}
    )
    assert updated.status_code == 200
    assert updated.json()["sla_due_at"] == "2026-12-21T09:00:00Z"


def test_t3_sla_states_and_met_breached(monkeypatch, client):
    set_now(monkeypatch, "2026-12-21T01:00:00Z")
    active = create_order(client, priority=1)
    assert active["sla_due_at"] == "2026-12-21T05:00:00Z"
    assert client.get(f"/api/orders/{active['id']}").json()["sla_state"] == "on_track"

    set_now(monkeypatch, "2026-12-21T05:00:00Z")  # 恰好到期
    assert client.get(f"/api/orders/{active['id']}").json()["sla_state"] == "on_track"

    set_now(monkeypatch, "2026-12-21T05:00:01Z")
    assert client.get(f"/api/orders/{active['id']}").json()["sla_state"] == "breached"

    # 按时完成 -> met
    set_now(monkeypatch, "2026-12-21T01:00:00Z")
    on_time = create_order(client, priority=1, technician_id=2, labor_minutes=30)
    started = client.patch(
        f"/api/orders/{on_time['id']}", json={"version": 1, "status": "in_progress"}
    )
    assert started.status_code == 200
    set_now(monkeypatch, "2026-12-21T02:00:00Z")
    completed = client.patch(
        f"/api/orders/{on_time['id']}",
        json={"version": started.json()["version"], "status": "completed"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["sla_state"] == "met"

    # 超时完成 -> breached
    set_now(monkeypatch, "2026-12-21T01:00:00Z")
    late = create_order(client, priority=1, technician_id=2, labor_minutes=30)
    started = client.patch(
        f"/api/orders/{late['id']}", json={"version": 1, "status": "in_progress"}
    )
    assert started.status_code == 200
    set_now(monkeypatch, "2026-12-21T06:00:00Z")
    completed = client.patch(
        f"/api/orders/{late['id']}",
        json={"version": started.json()["version"], "status": "completed"},
    )
    assert completed.status_code == 200
    assert completed.json()["sla_state"] == "breached"

    # 已完成种子工单：10 按时 / 11 超时；已取消：13。
    assert client.get("/api/orders/10").json()["sla_state"] == "met"
    assert client.get("/api/orders/11").json()["sla_state"] == "breached"
    assert client.get("/api/orders/13").json()["sla_state"] == "cancelled"


def test_t3_list_filter_by_sla_state_and_summary(monkeypatch, client):
    set_now(monkeypatch, "2026-12-21T01:00:00Z")
    breached_order = create_order(client, priority=1)  # due 05:00Z
    set_now(monkeypatch, "2026-12-21T06:00:00Z")
    on_track_order = create_order(client, priority=3)  # created 06:00, due next day

    response = client.get(
        "/api/orders", params={"sla_state": "breached", "page_size": 50}
    )
    assert response.status_code == 200, response.text
    data = response.json()
    ids = {item["id"] for item in data["items"]}
    assert breached_order["id"] in ids
    assert on_track_order["id"] not in ids
    assert data["total"] == len(data["items"])
    assert data["summary"]["total"] == data["total"]
    assert all(item["sla_state"] == "breached" for item in data["items"])

    on_track = client.get(
        "/api/orders", params={"sla_state": "on_track", "page_size": 50}
    ).json()
    on_track_ids = {item["id"] for item in on_track["items"]}
    assert on_track_order["id"] in on_track_ids
    assert breached_order["id"] not in on_track_ids
    assert all(item["sla_state"] == "on_track" for item in on_track["items"])

    met = client.get("/api/orders", params={"sla_state": "met", "page_size": 50}).json()
    assert met["total"] == 2
    assert {item["id"] for item in met["items"]} == {10, 12}
    cancelled = client.get(
        "/api/orders", params={"sla_state": "cancelled", "page_size": 50}
    ).json()
    assert cancelled["total"] == 2
    assert {item["id"] for item in cancelled["items"]} == {13, 14}

    combined = client.get(
        "/api/orders",
        params={"sla_state": "breached", "status": "completed", "page_size": 50},
    ).json()
    assert combined["total"] == 1
    assert combined["items"][0]["id"] == 11

    assert (
        client.get("/api/orders", params={"sla_state": "nonsense"}).status_code == 422
    )


def test_t3_holidays_endpoint(client):
    response = client.get("/api/holidays")
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["date"] for item in items] == sorted(item["date"] for item in items)
    dates = [item["date"] for item in items]
    assert dates == [
        "2026-10-01",
        "2026-10-02",
        "2026-10-03",
        "2026-10-04",
        "2026-10-05",
        "2026-10-06",
        "2026-10-07",
        "2027-01-01",
        "2027-01-02",
        "2027-01-03",
    ]
    names = {item["date"]: item["name"] for item in items}
    assert names["2026-10-01"] == "国庆节"
    assert names["2027-01-01"] == "元旦"
