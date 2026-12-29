from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_session
from ..models import Customer, Holiday, Part, Technician
from ..services import serialize_part

router = APIRouter(prefix="/api")


@router.get("/customers")
def list_customers(session: Session = Depends(get_session)):
    rows = session.scalars(select(Customer).order_by(Customer.id)).all()
    return {
        "items": [
            {"id": row.id, "name": row.name, "member_tier": row.member_tier}
            for row in rows
        ]
    }


@router.get("/technicians")
def list_technicians(session: Session = Depends(get_session)):
    rows = session.scalars(select(Technician).order_by(Technician.id)).all()
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "level": row.level,
                "active": bool(row.active),
            }
            for row in rows
        ]
    }


@router.get("/parts")
def list_parts(session: Session = Depends(get_session)):
    rows = session.scalars(select(Part).order_by(Part.id)).all()
    return {"items": [serialize_part(row) for row in rows]}


@router.get("/holidays")
def list_holidays(session: Session = Depends(get_session)):
    rows = session.scalars(select(Holiday).order_by(Holiday.date)).all()
    return {"items": [{"date": row.date, "name": row.name} for row in rows]}
