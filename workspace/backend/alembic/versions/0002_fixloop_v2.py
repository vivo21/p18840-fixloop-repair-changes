"""FixLoop v2 需求变更结构与数据回填

Revision ID: 0002_fixloop_v2
Revises: 0001_fixloop_v1
Create Date: 2026-12-28 09:00:00
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = "0002_fixloop_v2"
down_revision = "0001_fixloop_v1"
branch_labels = None
depends_on = None

HOLIDAYS = [
    ("2026-10-01", "国庆节"),
    ("2026-10-02", "国庆节"),
    ("2026-10-03", "国庆节"),
    ("2026-10-04", "国庆节"),
    ("2026-10-05", "国庆节"),
    ("2026-10-06", "国庆节"),
    ("2026-10-07", "国庆节"),
    ("2027-01-01", "元旦"),
    ("2027-01-02", "元旦"),
    ("2027-01-03", "元旦"),
]


def _parse_datetime(value) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _store_value(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S.%f")


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("parts") as batch:
        batch.add_column(
            sa.Column("reserved_qty", sa.Integer(), nullable=False, server_default="0")
        )
    with op.batch_alter_table("order_parts") as batch:
        batch.add_column(
            sa.Column("reserved_qty", sa.Integer(), nullable=False, server_default="0")
        )
    with op.batch_alter_table("work_orders") as batch:
        batch.add_column(
            sa.Column("coupon_cents", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(
            sa.Column(
                "coupon_min_subtotal_cents",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch.add_column(sa.Column("total_cents", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("price_snapshot_json", sa.Text(), nullable=True))
        batch.add_column(sa.Column("sla_due_at", sa.DateTime(), nullable=True))

    op.create_table(
        "holidays",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("date", sa.String(length=10), nullable=False, unique=True),
        sa.Column("name", sa.String(length=40), nullable=False),
    )
    op.create_table(
        "idempotency_keys",
        sa.Column("key", sa.String(length=128), primary_key=True),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("part_id", sa.Integer(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("response_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    holidays_table = sa.table(
        "holidays", sa.column("date", sa.String), sa.column("name", sa.String)
    )
    op.bulk_insert(
        holidays_table,
        [{"date": date, "name": name} for date, name in HOLIDAYS],
    )

    backend_dir = Path(__file__).resolve().parents[2]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    from fixloop.billing import LABOR_RATES, MEMBER_DISCOUNT_RATE  # noqa: E402
    from fixloop.sla import compute_due_storage  # noqa: E402

    holidays = {date for date, _name in HOLIDAYS}
    rows = bind.execute(
        sa.text(
            "SELECT w.id, w.created_at, w.priority, w.status, w.technician_id, "
            "w.customer_id, w.labor_minutes, w.coupon_cents, "
            "w.coupon_min_subtotal_cents, t.level AS technician_level, "
            "c.member_tier "
            "FROM work_orders w "
            "LEFT JOIN technicians t ON t.id = w.technician_id "
            "LEFT JOIN customers c ON c.id = w.customer_id ORDER BY w.id"
        )
    ).mappings().all()

    for row in rows:
        created_at = _parse_datetime(row["created_at"])
        due = compute_due_storage(created_at, int(row["priority"]), holidays)
        bind.execute(
            sa.text("UPDATE work_orders SET sla_due_at = :due WHERE id = :id"),
            {"due": _store_value(due), "id": row["id"]},
        )
        if row["status"] != "completed":
            continue

        lines = bind.execute(
            sa.text(
                "SELECT p.unit_price_cents AS unit_price, op.qty AS qty "
                "FROM order_parts op JOIN parts p ON p.id = op.part_id "
                "WHERE op.order_id = :oid"
            ),
            {"oid": row["id"]},
        ).mappings().all()
        parts_cents = sum(int(line["unit_price"]) * int(line["qty"]) for line in lines)
        level = row["technician_level"]
        rate = LABOR_RATES.get(level, 0) if level else 0
        labor_minutes = int(row["labor_minutes"] or 0)
        labor_cents = rate * labor_minutes
        tier = row["member_tier"] or "regular"
        from decimal import Decimal, ROUND_HALF_UP

        pct = MEMBER_DISCOUNT_RATE.get(tier, Decimal("0"))
        member_discount = int(
            (Decimal(labor_cents) * pct).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        )
        subtotal = parts_cents + labor_cents - member_discount
        coupon_cents = int(row["coupon_cents"] or 0)
        coupon_min = int(row["coupon_min_subtotal_cents"] or 0)
        coupon_applied = coupon_cents > 0 and subtotal >= coupon_min
        coupon_discount = min(coupon_cents, subtotal) if coupon_applied else 0
        total = subtotal - coupon_discount
        snapshot = {
            "parts_cents": parts_cents,
            "labor_cents": labor_cents,
            "labor_rate_cents": rate,
            "labor_minutes": labor_minutes,
            "technician_level": level,
            "subtotal_cents": subtotal,
            "member_tier": tier,
            "member_discount_cents": member_discount,
            "coupon_cents": coupon_cents,
            "coupon_min_subtotal_cents": coupon_min,
            "coupon_applied": coupon_applied,
            "coupon_discount_cents": coupon_discount,
            "total_cents": total,
            "locked": True,
        }
        bind.execute(
            sa.text(
                "UPDATE work_orders SET total_cents = :total, "
                "price_snapshot_json = :snapshot WHERE id = :id"
            ),
            {
                "total": total,
                "snapshot": json.dumps(snapshot, ensure_ascii=False, sort_keys=True),
                "id": row["id"],
            },
        )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.drop_table("holidays")
    with op.batch_alter_table("work_orders") as batch:
        batch.drop_column("sla_due_at")
        batch.drop_column("price_snapshot_json")
        batch.drop_column("total_cents")
        batch.drop_column("coupon_min_subtotal_cents")
        batch.drop_column("coupon_cents")
    with op.batch_alter_table("order_parts") as batch:
        batch.drop_column("reserved_qty")
    with op.batch_alter_table("parts") as batch:
        batch.drop_column("reserved_qty")
