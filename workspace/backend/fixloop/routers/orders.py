from __future__ import annotations

import math
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..deps import get_session
from ..errors import DomainError
from ..models import Customer, OrderPart, Part, Technician, WorkOrder
from ..schemas import OrderCreate, OrderUpdate, PartAdd
from ..services import (
    ALLOWED_TRANSITIONS,
    ORDER_STATUSES,
    TERMINAL_STATUSES,
    get_order,
    quote_for,
    serialize_order,
    serialize_part,
)
from ..timeutil import parse_iso, to_storage, utcnow_naive

router = APIRouter(prefix="/api/orders")


def _literal_like(term: str) -> str:
    escaped = (
        term.lower()
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )
    return f"%{escaped}%"


def _active_technician(session: Session, technician_id: int) -> Technician:
    technician = session.get(Technician, technician_id)
    if technician is None or not technician.active:
        raise DomainError(422, "unknown_technician")
    return technician


def _reload(session: Session, order_id: int) -> WorkOrder:
    session.expire_all()
    return get_order(session, order_id)


@router.get("")
def list_orders(
    search: str | None = Query(default=None, max_length=80),
    status: Literal["open", "assigned", "in_progress", "completed", "cancelled"] | None = None,
    priority: int | None = Query(default=None, ge=1, le=3),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=8, ge=1, le=50),
    session: Session = Depends(get_session),
):
    conditions = []
    if search is not None and search.strip():
        pattern = _literal_like(search.strip())
        conditions.append(
            or_(
                func.lower(WorkOrder.code).like(pattern, escape="\\"),
                func.lower(WorkOrder.title).like(pattern, escape="\\"),
                func.lower(WorkOrder.appliance).like(pattern, escape="\\"),
                func.lower(Customer.name).like(pattern, escape="\\"),
            )
        )
    if status is not None:
        conditions.append(WorkOrder.status == status)
    if priority is not None:
        conditions.append(WorkOrder.priority == priority)

    base = select(WorkOrder).join(Customer, WorkOrder.customer_id == Customer.id)
    count_stmt = (
        select(func.count())
        .select_from(WorkOrder)
        .join(Customer, WorkOrder.customer_id == Customer.id)
        .where(*conditions)
    )
    total = int(session.scalar(count_stmt) or 0)

    rows = session.scalars(
        base.where(*conditions)
        .order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    summary_rows = session.execute(
        select(WorkOrder.status, func.count())
        .select_from(WorkOrder)
        .join(Customer, WorkOrder.customer_id == Customer.id)
        .where(*conditions)
        .group_by(WorkOrder.status)
    ).all()
    by_status = {name: 0 for name in ORDER_STATUSES}
    for name, count in summary_rows:
        if name in by_status:
            by_status[name] = int(count)

    return {
        "items": [serialize_order(row, include_parts=False) for row in rows],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if total else 0,
        "summary": {"total": total, "by_status": by_status},
    }


@router.get("/{order_id}")
def get_order_detail(order_id: int, session: Session = Depends(get_session)):
    order = get_order(session, order_id)
    return serialize_order(order)


@router.get("/{order_id}/quote")
def get_order_quote(order_id: int, session: Session = Depends(get_session)):
    order = get_order(session, order_id)
    return quote_for(order)


@router.post("", status_code=201)
def create_order(payload: OrderCreate, session: Session = Depends(get_session)):
    customer = session.get(Customer, payload.customer_id)
    if customer is None:
        raise DomainError(404, "not_found")
    if payload.technician_id is not None:
        _active_technician(session, payload.technician_id)

    scheduled = None
    if payload.scheduled_at is not None:
        try:
            scheduled = to_storage(parse_iso(payload.scheduled_at))
        except ValueError:
            raise DomainError(422, "invalid_scheduled_at")

    now = utcnow_naive()
    order = WorkOrder(
        code="pending",
        customer_id=payload.customer_id,
        title=payload.title,
        appliance=payload.appliance,
        priority=payload.priority,
        status="assigned" if payload.technician_id is not None else "open",
        technician_id=payload.technician_id,
        scheduled_at=scheduled,
        labor_minutes=payload.labor_minutes,
        version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(order)
    session.flush()
    order.code = f"WO-{1000 + order.id}"
    session.commit()
    order = _reload(session, order.id)
    return serialize_order(order)


@router.patch("/{order_id}")
def update_order(
    order_id: int, payload: OrderUpdate, session: Session = Depends(get_session)
):
    order = get_order(session, order_id)
    data = payload.model_dump(exclude_unset=True)
    version = data.pop("version")

    if order.version != version:
        raise DomainError(
            409, "version_conflict", current=serialize_order(order)
        )
    if order.status in TERMINAL_STATUSES:
        raise DomainError(409, "terminal_state")

    technician_id = order.technician_id
    if "technician_id" in data:
        incoming = data["technician_id"]
        if incoming is None:
            target_status = data.get("status") or order.status
            if target_status != "open":
                raise DomainError(409, "technician_required")
            technician_id = None
        else:
            _active_technician(session, incoming)
            technician_id = incoming

    target_status = data.get("status") or order.status
    if target_status != order.status:
        allowed = ALLOWED_TRANSITIONS.get(order.status, set())
        if target_status not in allowed:
            raise DomainError(409, "invalid_transition")
        if target_status == "assigned" and technician_id is None:
            raise DomainError(409, "technician_required")
        if target_status == "in_progress" and technician_id is None:
            raise DomainError(409, "technician_required")

    if "scheduled_at" in data:
        incoming_scheduled = data["scheduled_at"]
        if incoming_scheduled is None:
            order.scheduled_at = None
        else:
            try:
                order.scheduled_at = to_storage(parse_iso(incoming_scheduled))
            except ValueError:
                raise DomainError(422, "invalid_scheduled_at")

    if "title" in data:
        order.title = data["title"]
    if "priority" in data:
        order.priority = data["priority"]
    if "labor_minutes" in data:
        order.labor_minutes = data["labor_minutes"]

    now = utcnow_naive()
    if target_status != order.status:
        if target_status == "completed":
            order.completed_at = now
        elif target_status == "cancelled":
            order.cancelled_at = now

    order.status = target_status
    order.technician_id = technician_id
    order.version += 1
    order.updated_at = now
    session.commit()
    order = _reload(session, order.id)
    return serialize_order(order)


@router.post("/{order_id}/parts", status_code=201)
def add_order_part(
    order_id: int, payload: PartAdd, session: Session = Depends(get_session)
):
    order = get_order(session, order_id)
    if order.status in TERMINAL_STATUSES:
        raise DomainError(409, "order_closed")
    part = session.get(Part, payload.part_id)
    if part is None:
        raise DomainError(404, "not_found")
    if part.stock_qty < payload.qty:
        raise DomainError(409, "insufficient_stock")

    part.stock_qty -= payload.qty
    line = session.scalar(
        select(OrderPart).where(
            OrderPart.order_id == order.id, OrderPart.part_id == part.id
        )
    )
    now = utcnow_naive()
    if line is None:
        session.add(
            OrderPart(
                order_id=order.id,
                part_id=part.id,
                qty=payload.qty,
                added_at=now,
            )
        )
    else:
        line.qty += payload.qty
    session.commit()
    order = _reload(session, order.id)
    return serialize_order(order)
