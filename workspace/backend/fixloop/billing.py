"""替代实现的计价模块：使用 Decimal 四舍五入（ROUND_HALF_UP）。"""
from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP

from .models import WorkOrder

LABOR_RATES = {"junior": 125, "senior": 178, "expert": 265}
MEMBER_DISCOUNT_RATE = {
    "regular": Decimal("0"),
    "silver": Decimal("0.05"),
    "gold": Decimal("0.10"),
}


def parts_total(order: WorkOrder) -> int:
    total = 0
    for line in order.parts:
        total += int(line.part.unit_price_cents) * int(line.qty)
    return total


def labor_total(order: WorkOrder) -> tuple[int, int, str | None]:
    if order.technician is None:
        return 0, 0, None
    level = order.technician.level
    rate = int(LABOR_RATES.get(level, 0))
    return rate * int(order.labor_minutes), rate, level


def _half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_quote(order: WorkOrder, *, locked: bool = False) -> dict:
    parts_cents = parts_total(order)
    labor_cents, labor_rate_cents, technician_level = labor_total(order)

    tier = order.customer.member_tier
    pct = MEMBER_DISCOUNT_RATE.get(tier, Decimal("0"))
    member_discount_cents = _half_up(Decimal(labor_cents) * pct)
    subtotal_cents = parts_cents + labor_cents - member_discount_cents

    configured_coupon = int(order.coupon_cents or 0)
    threshold = int(order.coupon_min_subtotal_cents or 0)
    coupon_applied = configured_coupon > 0 and subtotal_cents >= threshold
    coupon_discount_cents = (
        min(configured_coupon, subtotal_cents) if coupon_applied else 0
    )
    total_cents = subtotal_cents - coupon_discount_cents

    return {
        "parts_cents": parts_cents,
        "labor_cents": labor_cents,
        "labor_rate_cents": labor_rate_cents,
        "labor_minutes": int(order.labor_minutes),
        "technician_level": technician_level,
        "subtotal_cents": subtotal_cents,
        "member_tier": tier,
        "member_discount_cents": member_discount_cents,
        "coupon_cents": configured_coupon,
        "coupon_min_subtotal_cents": threshold,
        "coupon_applied": coupon_applied,
        "coupon_discount_cents": coupon_discount_cents,
        "total_cents": total_cents,
        "locked": locked,
    }


def snapshot_text(order: WorkOrder) -> str:
    return json.dumps(compute_quote(order, locked=True), ensure_ascii=False, sort_keys=True)


def quote_payload(order: WorkOrder) -> dict:
    if order.status == "completed" and order.price_snapshot_json:
        data = json.loads(order.price_snapshot_json)
        data["locked"] = True
        return data
    return compute_quote(order, locked=False)
