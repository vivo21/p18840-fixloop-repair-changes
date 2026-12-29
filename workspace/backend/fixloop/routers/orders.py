from __future__ import annotations

import json
import math
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from ..deps import get_session
from ..errors import DomainError
from ..models import (
    Customer,
    Holiday,
    IdempotencyKey,
    OrderPart,
    Part,
    Technician,
    WorkOrder,
)
from ..pricing import snapshot_json
from ..schemas import OrderCreate, OrderUpdate, PartAdd
from ..services import (
    ALLOWED_TRANSITIONS,
    ORDER_STATUSES,
    TERMINAL_STATUSES,
    get_order,
    quote_for,
    serialize_order,
)
from ..sla import compute_due_storage, sla_state_for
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


def _holidays(session: Session) -> set[str]:
    return set(session.scalars(select(Holiday.date)).all())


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
    sla_state: Literal["on_track", "breached", "met", "cancelled"] | None = None,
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

    stmt = (
        select(WorkOrder)
        .join(Customer, WorkOrder.customer_id == Customer.id)
        .where(*conditions)
        .order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc())
    )
    rows = list(session.scalars(stmt).all())
    if sla_state is not None:
        rows = [row for row in rows if sla_state_for(row, _now_clock()) == sla_state]

    total = len(rows)
    by_status = {name: 0 for name in ORDER_STATUSES}
    for row in rows:
        if row.status in by_status:
            by_status[row.status] += 1
    page_rows = rows[(page - 1) * page_size : (page - 1) * page_size + page_size]

    return {
        "items": [serialize_order(row, include_parts=False) for row in page_rows],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if total else 0,
        "summary": {"total": total, "by_status": by_status},
    }


def _now_clock():
    from ..clock import now

    return now()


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
    technician = None
    if payload.technician_id is not None:
        technician = _active_technician(session, payload.technician_id)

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
        status="assigned" if technician is not None else "open",
        technician_id=technician.id if technician is not None else None,
        scheduled_at=scheduled,
        labor_minutes=payload.labor_minutes,
        coupon_cents=payload.coupon_cents,
        coupon_min_subtotal_cents=payload.coupon_min_subtotal_cents,
        version=1,
        created_at=now,
        updated_at=now,
    )
    order.sla_due_at = compute_due_storage(now, payload.priority, _holidays(session))
    order.technician = technician
    order.customer = customer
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
        raise DomainError(409, "version_conflict", current=serialize_order(order))
    if order.status in TERMINAL_STATUSES:
        raise DomainError(409, "terminal_state")

    technician_obj = order.technician
    if "technician_id" in data:
        incoming = data["technician_id"]
        if incoming is None:
            target_status = data.get("status") or order.status
            if target_status != "open":
                raise DomainError(409, "technician_required")
            technician_obj = None
        else:
            technician_obj = _active_technician(session, incoming)
    technician_id = technician_obj.id if technician_obj is not None else None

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
    if "coupon_cents" in data and data["coupon_cents"] is not None:
        order.coupon_cents = data["coupon_cents"]
    if "coupon_min_subtotal_cents" in data and data["coupon_min_subtotal_cents"] is not None:
        order.coupon_min_subtotal_cents = data["coupon_min_subtotal_cents"]

    order.technician = technician_obj
    order.technician_id = technician_id

    if "priority" in data or order.sla_due_at is None:
        order.sla_due_at = compute_due_storage(
            order.created_at, order.priority, _holidays(session)
        )

    if target_status == "completed" and order.status != "completed":
        if technician_id is None:
            raise DomainError(409, "technician_required")
        if order.labor_minutes < 1:
            raise DomainError(409, "labor_required")

    now = utcnow_naive()
    if target_status != order.status:
        if target_status == "completed":
            snapshot = json.loads(snapshot_json(order))
            for line in order.parts:
                reserved = line.reserved_qty or 0
                if reserved > 0:
                    line.part.stock_qty -= reserved
                    line.part.reserved_qty -= reserved
                    line.reserved_qty = 0
            order.total_cents = snapshot["total_cents"]
            order.price_snapshot_json = json.dumps(
                snapshot, ensure_ascii=False, sort_keys=True
            )
            order.completed_at = now
        elif target_status == "cancelled":
            for line in order.parts:
                reserved = line.reserved_qty or 0
                if reserved > 0:
                    line.part.reserved_qty -= reserved
                    line.reserved_qty = 0
            order.cancelled_at = now

    order.status = target_status
    order.version += 1
    order.updated_at = now
    session.commit()
    order = _reload(session, order.id)
    return serialize_order(order)


@router.post("/{order_id}/parts", status_code=201)
def add_order_part(
    order_id: int,
    payload: PartAdd,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    session: Session = Depends(get_session),
):
    key = (idempotency_key or "").strip()
    if not key or len(key) > 128:
        raise DomainError(422, "invalid_idempotency_key")

    # SQLite 写事务串行化：先取写锁再做幂等检查、库存判断与写入。
    session.execute(text("BEGIN IMMEDIATE"))

    record = session.get(IdempotencyKey, key)
    if record is not None:
        if (
            record.order_id == order_id
            and record.part_id == payload.part_id
            and record.qty == payload.qty
        ):
            return JSONResponse(
                status_code=201, content=json.loads(record.response_json)
            )
        raise DomainError(409, "idempotency_key_reused")

    order = get_order(session, order_id)
    if order.status in TERMINAL_STATUSES:
        raise DomainError(409, "order_closed")
    part = session.get(Part, payload.part_id)
    if part is None:
        raise DomainError(404, "not_found")

    result = session.execute(
        update(Part)
        .where(
            Part.id == part.id,
            Part.stock_qty - Part.reserved_qty >= payload.qty,
        )
        .values(reserved_qty=Part.reserved_qty + payload.qty)
    )
    if result.rowcount != 1:
        raise DomainError(409, "insufficient_stock")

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
                reserved_qty=payload.qty,
                added_at=now,
            )
        )
    else:
        line.qty += payload.qty
        line.reserved_qty += payload.qty
    session.flush()
    session.expire_all()
    order = get_order(session, order.id)
    body = serialize_order(order)
    session.add(
        IdempotencyKey(
            key=key,
            order_id=order_id,
            part_id=payload.part_id,
            qty=payload.qty,
            response_json=json.dumps(body, ensure_ascii=False, sort_keys=True),
            created_at=now,
        )
    )
    session.commit()
    return JSONResponse(status_code=201, content=body)
