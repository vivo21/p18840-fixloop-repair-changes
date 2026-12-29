"""T1 备件预占、幂等与并发安全。"""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor

from support import make_harness


def parts_map(client):
    return {item["id"]: item for item in client.get("/api/parts").json()["items"]}


def line_for(order, part_id):
    for line in order["parts"]:
        if line["part_id"] == part_id:
            return line
    return None


def test_t1_reserve_does_not_consume_and_exposes_available(client):
    before = parts_map(client)[8]
    assert before["stock_qty"] == 10
    assert before["reserved_qty"] == 0
    assert before["available_qty"] == 10

    response = client.post(
        "/api/orders/1/parts",
        json={"part_id": 8, "qty": 2},
        headers={"Idempotency-Key": "reserve-1"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    line = line_for(body, 8)
    assert line is not None
    assert line["qty"] == 2
    assert line["reserved_qty"] == 2
    assert line["line_total_cents"] == 8600

    after = parts_map(client)[8]
    assert after["stock_qty"] == 10
    assert after["reserved_qty"] == 2
    assert after["available_qty"] == 8

    detail = client.get("/api/orders/1").json()
    line = line_for(detail, 8)
    assert line["reserved_qty"] == 2


def test_t1_requires_idempotency_key(client):
    for headers in ({}, {"Idempotency-Key": ""}, {"Idempotency-Key": "   "}, {"Idempotency-Key": "x" * 129}):
        response = client.post(
            "/api/orders/1/parts", json={"part_id": 8, "qty": 1}, headers=headers
        )
        assert response.status_code == 422, (headers, response.status_code, response.text)
    part = parts_map(client)[8]
    assert part["reserved_qty"] == 0
    assert line_for(client.get("/api/orders/1").json(), 8) is None

    ok = client.post(
        "/api/orders/1/parts",
        json={"part_id": 8, "qty": 1},
        headers={"Idempotency-Key": "k" * 128},
    )
    assert ok.status_code == 201


def test_t1_idempotent_replay_same_body(client):
    headers = {"Idempotency-Key": "replay-1"}
    first = client.post("/api/orders/1/parts", json={"part_id": 8, "qty": 2}, headers=headers)
    assert first.status_code == 201
    second = client.post("/api/orders/1/parts", json={"part_id": 8, "qty": 2}, headers=headers)
    assert second.status_code == 201
    assert second.json() == first.json()

    part = parts_map(client)[8]
    assert part["reserved_qty"] == 2
    line = line_for(client.get("/api/orders/1").json(), 8)
    assert line["qty"] == 2
    assert line["reserved_qty"] == 2
    assert client.get("/api/orders/1").json()["version"] == 1


def test_t1_same_key_different_payload_or_order_conflict(client):
    headers = {"Idempotency-Key": "reuse-1"}
    assert (
        client.post("/api/orders/1/parts", json={"part_id": 8, "qty": 2}, headers=headers).status_code
        == 201
    )
    for order_id, payload in (
        (1, {"part_id": 8, "qty": 3}),
        (1, {"part_id": 1, "qty": 2}),
        (2, {"part_id": 8, "qty": 2}),
    ):
        response = client.post(
            f"/api/orders/{order_id}/parts", json=payload, headers=headers
        )
        assert response.status_code == 409, (order_id, payload, response.text)
        assert response.json()["detail"] == "idempotency_key_reused"
    part = parts_map(client)[8]
    assert part["reserved_qty"] == 2


def test_t1_failed_request_does_not_consume_key(client):
    headers = {"Idempotency-Key": "retry-after-fail"}
    failed = client.post("/api/orders/1/parts", json={"part_id": 7, "qty": 3}, headers=headers)
    assert failed.status_code == 409
    assert failed.json()["detail"] == "insufficient_stock"
    assert parts_map(client)[7]["reserved_qty"] == 0
    assert line_for(client.get("/api/orders/1").json(), 7) is None

    ok = client.post("/api/orders/1/parts", json={"part_id": 7, "qty": 2}, headers=headers)
    assert ok.status_code == 201, ok.text
    assert parts_map(client)[7]["reserved_qty"] == 2
    assert line_for(client.get("/api/orders/1").json(), 7)["reserved_qty"] == 2


def test_t1_new_key_adds_again_and_rejects_bad_input(client):
    assert (
        client.post(
            "/api/orders/1/parts",
            json={"part_id": 8, "qty": 1},
            headers={"Idempotency-Key": "a1"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/orders/1/parts",
            json={"part_id": 8, "qty": 2},
            headers={"Idempotency-Key": "a2"},
        ).status_code
        == 201
    )
    part = parts_map(client)[8]
    assert part["reserved_qty"] == 3
    line = line_for(client.get("/api/orders/1").json(), 8)
    assert line["qty"] == 3
    assert line["reserved_qty"] == 3

    for payload, expected in (
        ({"part_id": 999, "qty": 1}, 404),
        ({"part_id": 8, "qty": 0}, 422),
        ({"part_id": 8, "qty": 100}, 422),
        ({"part_id": 8, "qty": 1.5}, 422),
    ):
        response = client.post(
            "/api/orders/1/parts", json=payload, headers={"Idempotency-Key": f"bad-{expected}-{payload['qty']}"}
        )
        assert response.status_code == expected, response.text
    assert (
        client.post(
            "/api/orders/999/parts",
            json={"part_id": 8, "qty": 1},
            headers={"Idempotency-Key": "bad-order"},
        ).status_code
        == 404
    )
    for closed_order in (10, 13):
        response = client.post(
            f"/api/orders/{closed_order}/parts",
            json={"part_id": 8, "qty": 1},
            headers={"Idempotency-Key": f"closed-{closed_order}"},
        )
        assert response.status_code == 409
        assert response.json()["detail"] == "order_closed"
    assert parts_map(client)[8]["reserved_qty"] == 3


def test_t1_complete_consumes_reserved_stock(client):
    added = client.post(
        "/api/orders/4/parts",
        json={"part_id": 8, "qty": 2},
        headers={"Idempotency-Key": "complete-1"},
    )
    assert added.status_code == 201
    assert added.json()["status"] == "assigned"
    assert parts_map(client)[8]["reserved_qty"] == 2

    updated = client.patch("/api/orders/4", json={"version": 1, "labor_minutes": 30})
    assert updated.status_code == 200, updated.text
    version = updated.json()["version"]
    started = client.patch("/api/orders/4", json={"version": version, "status": "in_progress"})
    assert started.status_code == 200, started.text
    version = started.json()["version"]
    completed = client.patch("/api/orders/4", json={"version": version, "status": "completed"})
    assert completed.status_code == 200, completed.text
    body = completed.json()
    assert body["status"] == "completed"
    assert body["completed_at"] is not None

    part8 = parts_map(client)[8]
    assert part8["stock_qty"] == 8
    assert part8["reserved_qty"] == 0
    assert part8["available_qty"] == 8
    part2 = parts_map(client)[2]
    assert part2["stock_qty"] == 6
    assert part2["reserved_qty"] == 0

    detail = client.get("/api/orders/4").json()
    for line in detail["parts"]:
        assert line["reserved_qty"] == 0
    assert body["total_cents"] is not None
    assert body["price_snapshot"]["locked"] is True


def test_t1_cancel_releases_reserved_stock(client):
    added = client.post(
        "/api/orders/5/parts",
        json={"part_id": 8, "qty": 2},
        headers={"Idempotency-Key": "cancel-1"},
    )
    assert added.status_code == 201
    assert parts_map(client)[8]["reserved_qty"] == 2

    cancelled = client.patch("/api/orders/5", json={"version": 1, "status": "cancelled"})
    assert cancelled.status_code == 200, cancelled.text
    body = cancelled.json()
    assert body["status"] == "cancelled"
    assert body["total_cents"] is None
    assert body["price_snapshot"] is None

    part8 = parts_map(client)[8]
    assert part8["stock_qty"] == 10
    assert part8["reserved_qty"] == 0
    assert part8["available_qty"] == 10
    line = line_for(body, 8)
    assert line["reserved_qty"] == 0
    quote = client.get("/api/orders/5/quote").json()
    assert quote["locked"] is False

    closed = client.post(
        "/api/orders/5/parts",
        json={"part_id": 8, "qty": 1},
        headers={"Idempotency-Key": "cancel-2"},
    )
    assert closed.status_code == 409
    assert closed.json()["detail"] == "order_closed"


def test_t1_completion_requires_technician_and_labor(harness, client):
    started = client.patch("/api/orders/5", json={"version": 1, "status": "in_progress"})
    assert started.status_code == 200
    version = started.json()["version"]
    assert (
        client.post(
            "/api/orders/5/parts",
            json={"part_id": 8, "qty": 1},
            headers={"Idempotency-Key": "labor-1"},
        ).status_code
        == 201
    )
    zero = client.patch("/api/orders/5", json={"version": version, "labor_minutes": 0})
    assert zero.status_code == 200
    version = zero.json()["version"]
    denied = client.patch("/api/orders/5", json={"version": version, "status": "completed"})
    assert denied.status_code == 409
    assert denied.json()["detail"] == "labor_required"
    detail = client.get("/api/orders/5").json()
    assert detail["status"] == "in_progress"
    assert detail["version"] == version
    assert parts_map(client)[8]["reserved_qty"] == 1
    assert parts_map(client)[8]["stock_qty"] == 10

    set_labor = client.patch("/api/orders/5", json={"version": version, "labor_minutes": 10})
    assert set_labor.status_code == 200
    version = set_labor.json()["version"]
    completed = client.patch("/api/orders/5", json={"version": version, "status": "completed"})
    assert completed.status_code == 200
    assert parts_map(client)[8]["stock_qty"] == 9
    assert parts_map(client)[8]["reserved_qty"] == 0

    # 直接移除派单师傅，验证 completed 的 technician 前置条件（不改状态/库存）。
    harness.execute("UPDATE work_orders SET technician_id = NULL WHERE id = 9")
    denied_tech = client.patch("/api/orders/9", json={"version": 1, "status": "completed"})
    assert denied_tech.status_code == 409
    assert denied_tech.json()["detail"] == "technician_required"
    assert client.get("/api/orders/9").json()["status"] == "in_progress"


def test_t1_terminal_and_version_failures_have_no_inventory_effects(client):
    assert (
        client.post(
            "/api/orders/5/parts",
            json={"part_id": 8, "qty": 2},
            headers={"Idempotency-Key": "no-side-effect"},
        ).status_code
        == 201
    )
    conflict = client.patch("/api/orders/5", json={"version": 99, "status": "completed"})
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "version_conflict"
    assert parts_map(client)[8]["reserved_qty"] == 2
    assert parts_map(client)[8]["stock_qty"] == 10
    assert client.get("/api/orders/5").json()["status"] == "assigned"

    invalid = client.patch(
        "/api/orders/5", json={"version": 1, "status": "open"}
    )
    assert invalid.status_code == 409
    assert invalid.json()["detail"] == "invalid_transition"
    assert parts_map(client)[8]["reserved_qty"] == 2

    cancelled = client.patch("/api/orders/5", json={"version": 1, "status": "cancelled"})
    assert cancelled.status_code == 200
    assert parts_map(client)[8]["reserved_qty"] == 0
    terminal = client.patch(
        "/api/orders/5", json={"version": cancelled.json()["version"], "title": "再改"}
    )
    assert terminal.status_code == 409
    assert terminal.json()["detail"] == "terminal_state"
    assert parts_map(client)[8]["reserved_qty"] == 0
    assert parts_map(client)[8]["stock_qty"] == 10


def test_t1_concurrent_reservations_do_not_oversell(harness_factory):
    harness = harness_factory(seed=True, name="concurrent")
    # 库内自带 part 7 stock_qty=2；订单 1 是 open 且没有 part 7 行。
    workers = 5
    barrier = threading.Barrier(workers)

    def reserve(index: int) -> int:
        barrier.wait()
        with harness.client() as local_client:
            response = local_client.post(
                "/api/orders/1/parts",
                json={"part_id": 7, "qty": 1},
                headers={"Idempotency-Key": f"concurrent-{index}"},
            )
            return response.status_code

    with ThreadPoolExecutor(max_workers=workers) as pool:
        statuses = list(pool.map(reserve, range(workers)))

    assert sorted(statuses) == [201, 201, 409, 409, 409], statuses
    with harness.client() as local_client:
        part = parts_map(local_client)[7]
        assert part["reserved_qty"] == 2
        assert part["available_qty"] == 0
        line = line_for(local_client.get("/api/orders/1").json(), 7)
        assert line is not None
        assert line["qty"] == 2
        assert line["reserved_qty"] == 2
        keys = [
            row["key"]
            for row in harness.query(
                "SELECT key FROM idempotency_keys WHERE key LIKE 'concurrent-%'"
            )
        ]
    assert len(keys) == 2


def test_t1_legacy_seed_lines_are_not_reserved(client):
    for part in parts_map(client).values():
        assert part["reserved_qty"] == 0
        assert part["available_qty"] == part["stock_qty"]
    for order_id in (7, 10, 11, 13):
        for line in client.get(f"/api/orders/{order_id}").json()["parts"]:
            assert line.get("reserved_qty") == 0


def test_t1_concurrent_same_key_replays_once(harness_factory):
    """同键同负载 5 线程并发重试：全部 201、响应等价、只预占一次。"""
    harness = harness_factory(seed=True, name="same-key-concurrent")
    workers = 5
    barrier = threading.Barrier(workers)
    payload = {"part_id": 8, "qty": 2}
    headers = {"Idempotency-Key": "same-key-concurrent"}

    def reserve(_index: int):
        barrier.wait()
        with harness.client() as local_client:
            response = local_client.post(
                "/api/orders/1/parts", json=payload, headers=headers
            )
            return (
                response.status_code,
                response.headers.get("content-type", ""),
                response.text,
            )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(reserve, range(workers)))

    assert [status for status, _ctype, _text in results] == [201] * workers, results
    assert all(ctype.startswith("application/json") for _s, ctype, _t in results)
    bodies = [json.loads(text) for _s, _ctype, text in results]
    assert all(body == bodies[0] for body in bodies)

    with harness.client() as local_client:
        part = parts_map(local_client)[8]
        assert part["reserved_qty"] == 2
        assert part["available_qty"] == 8
        order = local_client.get("/api/orders/1").json()
        line = line_for(order, 8)
        assert line["qty"] == 2
        assert line["reserved_qty"] == 2
        assert order["version"] == 1
        replay = local_client.post(
            "/api/orders/1/parts", json=payload, headers=headers
        )
        assert replay.status_code == 201
        assert replay.json() == bodies[0]

    assert harness.scalar("SELECT COUNT(*) FROM idempotency_keys") == 1
