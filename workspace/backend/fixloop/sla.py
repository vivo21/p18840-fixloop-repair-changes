"""v2 SLA：东八区营业时间（周一至周六 09:00–18:00，周日/节假日休息）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .timeutil import from_storage, to_storage

UTC = timezone.utc
SHANGHAI = timezone(timedelta(hours=8))
OPEN_HOUR = 9
CLOSE_HOUR = 18
SLA_HOURS = {1: 4, 2: 8, 3: 16}


def sla_hours_for(priority: int) -> int:
    return SLA_HOURS.get(priority, 16)


def _next_open(local_dt: datetime) -> datetime:
    next_day = (local_dt + timedelta(days=1)).date()
    return datetime(
        next_day.year, next_day.month, next_day.day, OPEN_HOUR, 0, 0, tzinfo=SHANGHAI
    )


def add_business_hours(
    start_local: datetime, hours: int, holidays: set[str]
) -> datetime:
    remaining_seconds = hours * 3600
    cursor = start_local
    guard = 0
    while remaining_seconds > 0:
        guard += 1
        if guard > 366 * 3:
            raise RuntimeError("business calendar iteration limit exceeded")
        if cursor.weekday() == 6 or cursor.date().isoformat() in holidays:
            cursor = _next_open(cursor)
            continue
        day_open = cursor.replace(hour=OPEN_HOUR, minute=0, second=0, microsecond=0)
        day_close = cursor.replace(hour=CLOSE_HOUR, minute=0, second=0, microsecond=0)
        if cursor < day_open:
            cursor = day_open
        if cursor >= day_close:
            cursor = _next_open(cursor)
            continue
        available = int((day_close - cursor).total_seconds())
        if available <= 0:
            cursor = _next_open(cursor)
            continue
        take = min(remaining_seconds, available)
        cursor = cursor + timedelta(seconds=take)
        remaining_seconds -= take
    return cursor


def compute_due_utc(
    created_utc: datetime, priority: int, holidays: set[str]
) -> datetime:
    local_start = created_utc.astimezone(SHANGHAI)
    due_local = add_business_hours(local_start, sla_hours_for(priority), holidays)
    return due_local.astimezone(UTC)


def compute_due_storage(
    created_naive_utc: datetime, priority: int, holidays: set[str]
) -> datetime:
    created_utc = from_storage(created_naive_utc)
    return to_storage(compute_due_utc(created_utc, priority, holidays))


def sla_state_for(order, now_utc: datetime) -> str:
    due = from_storage(order.sla_due_at)
    if order.status == "cancelled":
        return "cancelled"
    if order.status == "completed":
        completed = from_storage(order.completed_at)
        if completed is not None and due is not None and completed <= due:
            return "met"
        return "breached"
    if due is not None and now_utc > due:
        return "breached"
    return "on_track"
