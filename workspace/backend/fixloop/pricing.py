"""v2 计价：等级工时、会员折扣、优惠券与完成快照。"""
from __future__ import annotations

import json

from .models import WorkOrder

LABOR_RATES = {"junior": 125, "senior": 178, "expert": 265}
MEMBER_DISCOUNT_PCT = {"regular": 0, "silver": 5, "gold": 10}


def parts_cents_for(order: WorkOrder) -> int:
    return sum(line.part.unit_price_cents * line.qty for line in order.parts)


def labor_breakdown(order: WorkOrder) -> tuple[int, int, str | None]:
    if order.technician is None:
        return 0, 0, None
    level = order.technician.level
    rate = LABOR_RATES.get(level, 0)
    return rate * order.labor_minutes, rate, level


def build_quote(order: WorkOrder, *, locked: bool = False) -> dict:
    parts_cents = parts_cents_for(order)
    labor_cents, labor_rate_cents, technician_level = labor_breakdown(order)
    pct = MEMBER_DISCOUNT_PCT.get(order.customer.member_tier, 0)
    member_discount_cents = (labor_cents * pct + 50) // 100
    subtotal_cents = parts_cents + labor_cents - member_discount_cents

    coupon_cents = int(order.coupon_cents or 0)
    coupon_min_subtotal_cents = int(order.coupon_min_subtotal_cents or 0)
    coupon_applied = coupon_cents > 0 and subtotal_cents >= coupon_min_subtotal_cents
    coupon_discount_cents = min(coupon_cents, subtotal_cents) if coupon_applied else 0
    total_cents = subtotal_cents - coupon_discount_cents

    return {
        "parts_cents": parts_cents,
        "labor_cents": labor_cents,
        "labor_rate_cents": labor_rate_cents,
        "labor_minutes": order.labor_minutes,
        "technician_level": technician_level,
        "subtotal_cents": subtotal_cents,
        "member_tier": order.customer.member_tier,
        "member_discount_cents": member_discount_cents,
        "coupon_cents": coupon_cents,
        "coupon_min_subtotal_cents": coupon_min_subtotal_cents,
        "coupon_applied": coupon_applied,
        "coupon_discount_cents": coupon_discount_cents,
        "total_cents": total_cents,
        "locked": locked,
    }


def snapshot_json(order: WorkOrder) -> str:
    return json.dumps(build_quote(order, locked=True), ensure_ascii=False, sort_keys=True)


def quote_response(order: WorkOrder) -> dict:
    if order.status == "completed" and order.price_snapshot_json:
        data = json.loads(order.price_snapshot_json)
        data["locked"] = True
        return data
    return build_quote(order, locked=False)
