"""领域序列化与 v1 计价 / 状态规则。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .errors import DomainError
from .models import OrderPart, Part, Technician, WorkOrder
from .timeutil import iso

LABOR_FLAT_CENTS = 5000

ORDER_STATUSES = ["open", "assigned", "in_progress", "completed", "cancelled"]

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "open": {"assigned", "cancelled"},
    "assigned": {"in_progress", "cancelled"},
    "in_progress": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

TERMINAL_STATUSES = {"completed", "cancelled"}


def get_order(session: Session, order_id: int) -> WorkOrder:
    order = session.get(WorkOrder, order_id)
    if order is None:
        raise DomainError(404, "not_found")
    return order


def serialize_customer(customer) -> dict:
    return {"id": customer.id, "name": customer.name, "member_tier": customer.member_tier}


def serialize_technician(technician: Technician | None) -> dict | None:
    if technician is None:
        return None
    return {"id": technician.id, "name": technician.name, "level": technician.level}


def serialize_part(part: Part) -> dict:
    return {
        "id": part.id,
        "sku": part.sku,
        "name": part.name,
        "unit_price_cents": part.unit_price_cents,
        "stock_qty": part.stock_qty,
    }


def serialize_line(line: OrderPart) -> dict:
    unit_price = line.part.unit_price_cents
    return {
        "line_id": line.id,
        "part_id": line.part_id,
        "sku": line.part.sku,
        "name": line.part.name,
        "qty": line.qty,
        "unit_price_cents": unit_price,
        "line_total_cents": unit_price * line.qty,
    }


def serialize_order(order: WorkOrder, include_parts: bool = True) -> dict:
    data = {
        "id": order.id,
        "code": order.code,
        "title": order.title,
        "appliance": order.appliance,
        "priority": order.priority,
        "status": order.status,
        "version": order.version,
        "customer": serialize_customer(order.customer),
        "technician": serialize_technician(order.technician),
        "scheduled_at": iso(order.scheduled_at),
        "labor_minutes": order.labor_minutes,
        "created_at": iso(order.created_at),
        "updated_at": iso(order.updated_at),
        "completed_at": iso(order.completed_at),
        "cancelled_at": iso(order.cancelled_at),
    }
    if include_parts:
        data["parts"] = [serialize_line(line) for line in order.parts]
    return data


def parts_cents_for(order: WorkOrder) -> int:
    return sum(line.part.unit_price_cents * line.qty for line in order.parts)


def quote_for(order: WorkOrder) -> dict:
    """v1 计价：备件按当前目录价，工时统一 50.00 元。"""
    parts_cents = parts_cents_for(order)
    labor_cents = LABOR_FLAT_CENTS
    return {
        "parts_cents": parts_cents,
        "labor_cents": labor_cents,
        "total_cents": parts_cents + labor_cents,
    }
