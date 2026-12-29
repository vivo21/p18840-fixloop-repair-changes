"""固定种子数据（全部为虚构）。"""
from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .models import Customer, Holiday, OrderPart, Part, Technician, WorkOrder
from .billing import snapshot_text
from .sla import compute_due_storage
from .timeutil import parse_iso, to_storage


def _dt(value: str):
    return to_storage(parse_iso(value))


CUSTOMERS = [
    (1, "陈雨桐", "regular"),
    (2, "李承泽", "silver"),
    (3, "周知夏", "gold"),
    (4, "吴柏舟", "regular"),
    (5, "沈星遥", "silver"),
]

TECHNICIANS = [
    (1, "赵师傅", "junior", True),
    (2, "钱师傅", "senior", True),
    (3, "孙师傅", "expert", True),
    (4, "李师傅", "junior", False),
]

PARTS = [
    (1, "FLT-001", "空调滤网", 3800, 20),
    (2, "CAP-002", "启动电容", 5600, 6),
    (3, "BRD-003", "控制主板", 26800, 3),
    (4, "DRM-004", "排水电机", 12400, 5),
    (5, "SEAL-005", "门封条", 8900, 8),
    (6, "HEAT-006", "加热管", 7600, 4),
    (7, "FAN-007", "风扇电机", 15900, 2),
    (8, "VALVE-008", "进水阀", 4300, 10),
]

# (customer_id, title, appliance, priority, status, technician_id, labor_minutes,
#  created_at, completed_at, cancelled_at, [(part_id, qty), ...])
ORDERS = [
    (1, "空调不制冷，出风有异味", "空调", 2, "open", None, 0,
     "2026-12-15T02:00:00Z", None, None, [(1, 2), (3, 1)]),
    (2, "洗衣机脱水时剧烈震动", "洗衣机", 1, "open", None, 0,
     "2026-12-14T06:30:00Z", None, None, [(2, 1)]),
    (3, "冰箱门封条老化不密封", "冰箱", 3, "open", None, 0,
     "2026-12-13T08:00:00Z", None, None, [(5, 1)]),
    (4, "燃气灶点火失效", "燃气灶", 1, "assigned", 2, 0,
     "2026-12-14T01:15:00Z", None, None, [(2, 1)]),
    (5, "油烟机噪音变大", "油烟机", 2, "assigned", 1, 30,
     "2026-12-13T03:00:00Z", None, None, []),
    (1, "热水器出水忽冷忽热", "热水器", 3, "assigned", 3, 45,
     "2026-12-12T09:20:00Z", None, None, [(8, 2)]),
    (2, "洗碗机无法启动", "洗碗机", 1, "in_progress", 3, 60,
     "2026-12-12T02:10:00Z", None, None, [(3, 1), (7, 1)]),
    (3, "滚筒洗衣机排水缓慢", "洗衣机", 2, "in_progress", 2, 90,
     "2026-12-11T07:45:00Z", None, None, [(4, 1), (1, 1)]),
    (4, "电热水器加热缓慢", "电热水器", 3, "in_progress", 1, 120,
     "2026-12-11T01:30:00Z", None, None, [(6, 1)]),
    (2, "微波炉按键无反应", "微波炉", 2, "completed", 2, 60,
     "2026-12-10T02:00:00Z", "2026-12-10T08:00:00Z", None, [(2, 2)]),
    (3, "空调开机跳闸", "空调", 1, "completed", 3, 45,
     "2026-12-09T01:00:00Z", "2026-12-09T05:30:00Z", None, [(3, 1), (1, 1)]),
    (1, "净水器出水变小", "净水器", 3, "completed", 1, 30,
     "2026-12-08T03:00:00Z", "2026-12-08T09:00:00Z", None, [(8, 1)]),
    (5, "冰箱冷藏室结冰", "冰箱", 2, "cancelled", None, 0,
     "2026-12-10T05:00:00Z", None, "2026-12-10T06:00:00Z", [(5, 1)]),
    (1, "烤箱定时功能异常", "烤箱", 3, "cancelled", 1, 15,
     "2026-12-09T08:00:00Z", None, "2026-12-09T08:30:00Z", []),
    (4, "空调外机不转", "空调", 2, "open", None, 0,
     "2026-12-15T03:30:00Z", None, None, [(4, 1), (6, 1)]),
    (5, "洗衣机进水不止", "洗衣机", 2, "in_progress", 2, 75,
     "2026-12-12T05:00:00Z", None, None, [(5, 1), (2, 1)]),
]


def seed_if_empty(engine: Engine) -> bool:
    """仅在库为空时写入固定演示数据；返回是否写入。"""
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    with SessionLocal() as session:
        if session.scalar(select(func.count()).select_from(Customer)):
            return False
        for cid, name, tier in CUSTOMERS:
            session.add(Customer(id=cid, name=name, member_tier=tier))
        for tid, name, level, active in TECHNICIANS:
            session.add(Technician(id=tid, name=name, level=level, active=active))
        for pid, sku, name, price, stock in PARTS:
            session.add(
                Part(id=pid, sku=sku, name=name, unit_price_cents=price, stock_qty=stock)
            )
        session.flush()

        for index, row in enumerate(ORDERS, start=1):
            (
                customer_id,
                title,
                appliance,
                priority,
                status,
                technician_id,
                labor_minutes,
                created_at,
                completed_at,
                cancelled_at,
                lines,
            ) = row
            created = _dt(created_at)
            order = WorkOrder(
                id=index,
                code=f"WO-{1000 + index}",
                customer_id=customer_id,
                title=title,
                appliance=appliance,
                priority=priority,
                status=status,
                technician_id=technician_id,
                scheduled_at=None,
                labor_minutes=labor_minutes,
                version=1,
                created_at=created,
                updated_at=created,
                completed_at=_dt(completed_at) if completed_at else None,
                cancelled_at=_dt(cancelled_at) if cancelled_at else None,
            )
            session.add(order)
            session.flush()
            for part_id, qty in lines:
                session.add(
                    OrderPart(
                        order_id=order.id,
                        part_id=part_id,
                        qty=qty,
                        added_at=created,
                    )
                )
        session.flush()
        session.expire_all()
        holidays = set(session.scalars(select(Holiday.date)).all())
        for order in session.scalars(select(WorkOrder)).all():
            order.sla_due_at = compute_due_storage(
                order.created_at, order.priority, holidays
            )
            if order.status == "completed":
                snapshot = json.loads(snapshot_text(order))
                order.total_cents = snapshot["total_cents"]
                order.price_snapshot_json = json.dumps(
                    snapshot, ensure_ascii=False, sort_keys=True
                )
        session.commit()
    return True
