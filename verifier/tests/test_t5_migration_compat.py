"""T5 兼容、迁移与回归。"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys

from support import VERIFIER_DIR, WORKSPACE, create_app


def make_v1_db(tmp_path):
    path = tmp_path / "legacy_v1.db"
    sql = (VERIFIER_DIR / "fixtures" / "v1_fixloop.sql").read_text(encoding="utf-8")
    connection = sqlite3.connect(path)
    try:
        connection.executescript(sql)
        connection.commit()
    finally:
        connection.close()
    return path


def run_alembic_upgrade(db_path):
    env = os.environ.copy()
    env["FIXLOOP_DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
    env.pop("FIXLOOP_NOW", None)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "alembic",
            "-c",
            str(WORKSPACE / "backend" / "alembic.ini"),
            "upgrade",
            "head",
        ],
        cwd=str(WORKSPACE / "backend"),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def fetch_rows(db_path, sql):
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute(sql).fetchall()]
    finally:
        connection.close()


OLD_ORDER_COLUMNS = (
    "id, code, customer_id, title, appliance, priority, status, technician_id, "
    "scheduled_at, labor_minutes, version, created_at, updated_at, completed_at, cancelled_at"
)


def test_t5_fresh_database_has_v2_schema_and_head(harness):
    versions = harness.query("SELECT version_num FROM alembic_version")
    assert len(versions) == 1
    assert versions[0]["version_num"] != "0001_fixloop_v1"

    part_columns = {row["name"] for row in harness.query("PRAGMA table_info(parts)")}
    assert {"reserved_qty"}.issubset(part_columns)
    line_columns = {row["name"] for row in harness.query("PRAGMA table_info(order_parts)")}
    assert {"reserved_qty"}.issubset(line_columns)
    order_columns = {
        row["name"] for row in harness.query("PRAGMA table_info(work_orders)")
    }
    assert {
        "coupon_cents",
        "coupon_min_subtotal_cents",
        "total_cents",
        "price_snapshot_json",
        "sla_due_at",
    }.issubset(order_columns)
    tables = {
        row["name"]
        for row in harness.query("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"holidays", "idempotency_keys"}.issubset(tables)
    assert harness.scalar("SELECT COUNT(*) FROM holidays") == 10
    assert harness.scalar("SELECT COUNT(*) FROM work_orders") == 16
    with harness.client() as client:
        assert client.get("/api/health").json() == {"status": "ok"}


def test_t5_upgrade_from_v1_fixture_preserves_data_and_backfills(tmp_path):
    db_path = make_v1_db(tmp_path)
    orders_before = fetch_rows(db_path, f"SELECT {OLD_ORDER_COLUMNS} FROM work_orders ORDER BY id")
    lines_before = fetch_rows(
        db_path, "SELECT id, order_id, part_id, qty, added_at FROM order_parts ORDER BY id"
    )
    assert len(orders_before) == 16
    assert fetch_rows(db_path, "SELECT version_num FROM alembic_version") == [
        {"version_num": "0001_fixloop_v1"}
    ]

    result = run_alembic_upgrade(db_path)
    assert result.returncode == 0, (result.stdout, result.stderr)

    orders_after = fetch_rows(db_path, f"SELECT {OLD_ORDER_COLUMNS} FROM work_orders ORDER BY id")
    lines_after = fetch_rows(
        db_path, "SELECT id, order_id, part_id, qty, added_at FROM order_parts ORDER BY id"
    )
    assert orders_after == orders_before
    assert lines_after == lines_before

    versions = fetch_rows(db_path, "SELECT version_num FROM alembic_version")
    assert len(versions) == 1
    assert versions[0]["version_num"] != "0001_fixloop_v1"
    assert fetch_rows(db_path, "SELECT COUNT(*) AS n FROM holidays") == [{"n": 10}]
    assert fetch_rows(db_path, "SELECT COUNT(*) AS n FROM parts WHERE reserved_qty != 0") == [
        {"n": 0}
    ]
    assert fetch_rows(
        db_path, "SELECT COUNT(*) AS n FROM order_parts WHERE reserved_qty != 0"
    ) == [{"n": 0}]
    assert fetch_rows(db_path, "SELECT COUNT(*) AS n FROM work_orders WHERE sla_due_at IS NULL") == [
        {"n": 0}
    ]
    assert fetch_rows(
        db_path,
        "SELECT COUNT(*) AS n FROM work_orders WHERE total_cents IS NOT NULL",
    ) == [{"n": 3}]
    assert fetch_rows(
        db_path,
        "SELECT COUNT(*) AS n FROM work_orders WHERE price_snapshot_json IS NOT NULL",
    ) == [{"n": 3}]
    snapshot_rows = fetch_rows(
        db_path, "SELECT id, total_cents, price_snapshot_json FROM work_orders WHERE id IN (10, 11, 12) ORDER BY id"
    )
    assert {row["id"]: row["total_cents"] for row in snapshot_rows} == {
        10: 21346,
        11: 41332,
        12: 8050,
    }
    for row in snapshot_rows:
        snapshot = json.loads(row["price_snapshot_json"])
        assert snapshot["locked"] is True
        assert snapshot["total_cents"] == row["total_cents"]

    app = create_app(
        "sqlite:///" + db_path.as_posix(),
        seed=False,
        static_dir=tmp_path / "no-static",
    )
    try:
        from fastapi.testclient import TestClient

        with TestClient(app) as client:
            data = client.get("/api/orders", params={"page_size": 50}).json()
            assert data["total"] == 16
            quote = client.get("/api/orders/10/quote").json()
            assert quote["locked"] is True
            assert quote["total_cents"] == 21346
            active = client.get("/api/orders/7/quote").json()
            assert active["locked"] is False
            assert active["total_cents"] == 57805
            assert client.get("/api/orders/7").json()["sla_due_at"] == "2026-12-12T06:10:00Z"
    finally:
        app.state.engine.dispose()


def test_t5_upgrade_is_idempotent(tmp_path):
    db_path = make_v1_db(tmp_path)
    first = run_alembic_upgrade(db_path)
    assert first.returncode == 0, (first.stdout, first.stderr)
    second = run_alembic_upgrade(db_path)
    assert second.returncode == 0, (second.stdout, second.stderr)
    assert fetch_rows(db_path, "SELECT COUNT(*) AS n FROM work_orders") == [{"n": 16}]
    assert fetch_rows(db_path, "SELECT COUNT(*) AS n FROM holidays") == [{"n": 10}]
    assert fetch_rows(db_path, "SELECT COUNT(*) AS n FROM alembic_version") == [{"n": 1}]


def test_t5_alembic_upgrade_on_empty_database(tmp_path):
    db_path = tmp_path / "empty.db"
    result = run_alembic_upgrade(db_path)
    assert result.returncode == 0, (result.stdout, result.stderr)
    versions = fetch_rows(db_path, "SELECT version_num FROM alembic_version")
    assert len(versions) == 1
    assert versions[0]["version_num"] != "0001_fixloop_v1"
    tables = {
        row["name"]
        for row in fetch_rows(db_path, "SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {
        "customers",
        "technicians",
        "parts",
        "work_orders",
        "order_parts",
        "holidays",
        "idempotency_keys",
    }.issubset(tables)


def test_t5_seed_is_only_written_to_empty_database(tmp_path):
    db_path = tmp_path / "seed_control.db"
    url = "sqlite:///" + db_path.as_posix()
    first = create_app(url, seed=False, static_dir=tmp_path / "no-static")
    try:
        from fastapi.testclient import TestClient

        assert hasattr(first.state, "engine")
        with TestClient(first) as client:
            assert client.get("/api/orders", params={"page_size": 50}).json()["total"] == 0
    finally:
        first.state.engine.dispose()

    second = create_app(url, seed=True, static_dir=tmp_path / "no-static")
    try:
        with TestClient(second) as client:
            assert client.get("/api/orders", params={"page_size": 50}).json()["total"] == 16
    finally:
        second.state.engine.dispose()

    third = create_app(url, seed=True, static_dir=tmp_path / "no-static")
    try:
        with TestClient(third) as client:
            assert client.get("/api/orders", params={"page_size": 50}).json()["total"] == 16
    finally:
        third.state.engine.dispose()


def test_t5_v1_regression_behaviors(client):
    data = client.get("/api/orders", params={"page_size": 50}).json()
    assert data["total"] == 16
    assert data["summary"]["by_status"] == {
        "open": 4,
        "assigned": 3,
        "in_progress": 4,
        "completed": 3,
        "cancelled": 2,
    }
    search = client.get("/api/orders", params={"search": "洗衣机", "page_size": 50}).json()
    assert search["total"] == 3
    assert {item["title"] for item in search["items"]} == {
        "洗衣机脱水时剧烈震动",
        "滚筒洗衣机排水缓慢",
        "洗衣机进水不止",
    }
    first_page = client.get("/api/orders", params={"page_size": 5, "page": 1}).json()
    assert [item["id"] for item in first_page["items"]] == [15, 1, 2, 4, 3]
    combo = client.get(
        "/api/orders", params={"status": "in_progress", "priority": 1}
    ).json()
    assert combo["total"] == 1
    assert combo["items"][0]["code"] == "WO-1007"

    detail = client.get("/api/orders/7").json()
    assert detail["customer"] == {"id": 2, "name": "李承泽", "member_tier": "silver"}
    assert detail["technician"] == {"id": 3, "name": "孙师傅", "level": "expert"}
    assert [(line["sku"], line["qty"]) for line in detail["parts"]] == [
        ("BRD-003", 1),
        ("FAN-007", 1),
    ]

    conflict = client.patch("/api/orders/1", json={"version": 99, "title": "新标题"})
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "version_conflict"
    assert conflict.json()["current"]["id"] == 1
    assert client.get("/api/orders/1").json()["title"] == "空调不制冷，出风有异味"

    created = client.post(
        "/api/orders",
        json={
            "customer_id": 1,
            "title": "  冰箱异响  ",
            "appliance": "冰箱",
            "priority": 2,
        },
    )
    assert created.status_code == 201
    assert created.json()["title"] == "冰箱异响"
    assert created.json()["status"] == "open"
    assert created.json()["code"] == "WO-1017"
    assert created.json()["version"] == 1

    assigned = client.post(
        "/api/orders",
        json={
            "customer_id": 1,
            "title": "预约时间用例",
            "appliance": "冰箱",
            "priority": 2,
            "technician_id": 2,
            "scheduled_at": "2026-12-20T09:00:00+08:00",
        },
    )
    assert assigned.status_code == 201
    assert assigned.json()["scheduled_at"] == "2026-12-20T01:00:00Z"

    # 状态机 + 完成（v2 要求工时 >= 1）
    assigned = client.patch(
        "/api/orders/3",
        json={"version": 1, "status": "assigned", "technician_id": 2},
    )
    assert assigned.status_code == 200, assigned.text
    version = assigned.json()["version"]
    labor = client.patch(
        "/api/orders/3", json={"version": version, "labor_minutes": 15}
    )
    assert labor.status_code == 200
    version = labor.json()["version"]
    started = client.patch(
        "/api/orders/3", json={"version": version, "status": "in_progress"}
    )
    assert started.status_code == 200, started.text
    version = started.json()["version"]
    completed = client.patch(
        "/api/orders/3", json={"version": version, "status": "completed"}
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["completed_at"] is not None
    assert completed.json()["total_cents"] is not None
    assert completed.json()["price_snapshot"]["locked"] is True
    terminal = client.patch(
        "/api/orders/3", json={"version": completed.json()["version"], "title": "改不了"}
    )
    assert terminal.status_code == 409
    assert terminal.json()["detail"] == "terminal_state"

    assert (
        client.post(
            "/api/orders/1/parts",
            json={"part_id": 8, "qty": 2},
            headers={"Idempotency-Key": "regression-1"},
        ).status_code
        == 201
    )
    parts = {item["id"]: item for item in client.get("/api/parts").json()["items"]}
    assert parts[8]["stock_qty"] == 10
    assert parts[8]["reserved_qty"] == 2
    assert parts[8]["available_qty"] == 8


def assert_json_error(response, status, code):
    assert response.status_code == status, (response.status_code, response.text)
    assert response.headers.get("content-type", "").startswith("application/json")
    assert response.json().get("detail") == code, response.text


def test_t5_error_codes_are_json(client):
    assert_json_error(client.get("/api/orders/9999"), 404, "not_found")
    conflict = client.patch("/api/orders/1", json={"version": 99, "title": "x"})
    assert conflict.status_code == 409
    body = conflict.json()
    assert body["detail"] == "version_conflict"
    assert body["current"]["id"] == 1
    assert body["current"]["version"] == 1
    assert_json_error(
        client.patch("/api/orders/10", json={"version": 1, "title": "x"}),
        409,
        "terminal_state",
    )
    assert_json_error(
        client.patch("/api/orders/1", json={"version": 1, "status": "in_progress"}),
        409,
        "invalid_transition",
    )
    assert_json_error(
        client.patch("/api/orders/1", json={"version": 1, "status": "assigned"}),
        409,
        "technician_required",
    )
    assert_json_error(
        client.post(
            "/api/orders",
            json={
                "customer_id": 1,
                "title": "停用师傅",
                "appliance": "空调",
                "priority": 2,
                "technician_id": 4,
            },
        ),
        422,
        "unknown_technician",
    )
    assert_json_error(
        client.post(
            "/api/orders",
            json={
                "customer_id": 1,
                "title": "无时区时间",
                "appliance": "空调",
                "priority": 2,
                "scheduled_at": "2026-12-20T09:00:00",
            },
        ),
        422,
        "invalid_scheduled_at",
    )
    missing_key = client.post("/api/orders/1/parts", json={"part_id": 8, "qty": 1})
    assert missing_key.status_code == 422
    assert missing_key.headers.get("content-type", "").startswith("application/json")
    assert_json_error(
        client.post(
            "/api/orders/1/parts",
            json={"part_id": 999, "qty": 1},
            headers={"Idempotency-Key": "err-unknown-part"},
        ),
        404,
        "not_found",
    )
    assert_json_error(
        client.post(
            "/api/orders/10/parts",
            json={"part_id": 8, "qty": 1},
            headers={"Idempotency-Key": "err-closed"},
        ),
        409,
        "order_closed",
    )
    assert_json_error(
        client.post(
            "/api/orders/1/parts",
            json={"part_id": 7, "qty": 3},
            headers={"Idempotency-Key": "err-stock"},
        ),
        409,
        "insufficient_stock",
    )
    negative_coupon = client.post(
        "/api/orders",
        json={
            "customer_id": 1,
            "title": "负优惠券",
            "appliance": "空调",
            "priority": 2,
            "coupon_cents": -1,
        },
    )
    assert negative_coupon.status_code == 422
    assert negative_coupon.headers.get("content-type", "").startswith("application/json")
