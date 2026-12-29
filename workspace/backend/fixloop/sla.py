"""替代实现的 SLA：按天展开营业区间后逐段消耗。"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

from .timeutil import from_storage, to_storage

UTC = timezone.utc
SHANGHAI = timezone(timedelta(hours=8))
SLA_HOURS = {1: 4, 2: 8, 3: 16}
OPEN_TIME = time(9, 0)
CLOSE_TIME = time(18, 0)


def sla_hours_for(priority: int) -> int:
    return SLA_HOURS.get(priority, 16)


def add_business_hours(start_local: datetime, hours: int, holidays: set[str]) -> datetime:
    remaining_seconds = hours * 3600
    day = start_local.date()
    cursor = start_local
    while remaining_seconds > 0:
        working_day = day.weekday() != 6 and day.isoformat() not in holidays
        if working_day:
            opens = datetime.combine(day, OPEN_TIME, tzinfo=SHANGHAI)
            closes = datetime.combine(day, CLOSE_TIME, tzinfo=SHANGHAI)
            segment_start = cursor if cursor > opens else opens
            if segment_start < closes:
                available = int((closes - segment_start).total_seconds())
                if available > 0:
                    used = min(remaining_seconds, available)
                    cursor = segment_start + timedelta(seconds=used)
                    remaining_seconds -= used
                    if remaining_seconds == 0:
                        return cursor
        day = day + timedelta(days=1)
        cursor = datetime.combine(day, OPEN_TIME, tzinfo=SHANGHAI)
    return cursor


def compute_due_utc(created_utc: datetime, priority: int, holidays: set[str]) -> datetime:
    start = created_utc.astimezone(SHANGHAI)
    return add_business_hours(start, sla_hours_for(priority), holidays).astimezone(UTC)


def compute_due_storage(
    created_naive_utc: datetime, priority: int, holidays: set[str]
) -> datetime:
    return to_storage(compute_due_utc(from_storage(created_naive_utc), priority, holidays))


def sla_state_for(order, now_utc: datetime) -> str:
    due = from_storage(order.sla_due_at)
    if order.status == "cancelled":
        return "cancelled"
    if order.status == "completed":
        done = from_storage(order.completed_at)
        return "met" if done is not None and due is not None and done <= due else "breached"
    if due is not None and now_utc > due:
        return "breached"
    return "on_track"
