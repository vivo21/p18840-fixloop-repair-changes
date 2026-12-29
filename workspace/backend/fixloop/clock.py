"""可注入的 UTC 时钟。

所有业务时间判定都必须通过 now()，测试通过 FIXLOOP_NOW 固定时间。
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

UTC = timezone.utc


def now() -> datetime:
    raw = os.environ.get("FIXLOOP_NOW", "").strip()
    if raw:
        value = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    return datetime.now(UTC)
