"""UTC 时间的存储/解析/输出工具。

SQLite 不保存时区，数据库里的 DateTime 一律是“去掉时区信息的 UTC”。
进出边界时显式还原/转换，避免 naive/aware 混用。
"""
from __future__ import annotations

from datetime import datetime, timezone

UTC = timezone.utc


def to_storage(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(UTC).replace(tzinfo=None)


def from_storage(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def iso(dt: datetime | None) -> str | None:
    value = from_storage(dt)
    if value is None:
        return None
    return value.isoformat().replace("+00:00", "Z")


def parse_iso(value: str) -> datetime:
    """解析带时区的 ISO 8601；无时区或格式错误抛 ValueError。"""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timezone-aware ISO 8601 string required")
    text = value.strip()
    if text.endswith("Z") or text.endswith("z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        raise ValueError("timezone offset required")
    return dt.astimezone(UTC)


def utcnow_naive() -> datetime:
    from .clock import now

    return to_storage(now())
