"""请求体模型（v1）。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, StrictInt, StrictStr, field_validator

Priority = Literal[1, 2, 3]
OrderStatus = Literal["open", "assigned", "in_progress", "completed", "cancelled"]


class OrderCreate(BaseModel):
    customer_id: StrictInt = Field(ge=1)
    title: StrictStr = Field(min_length=1, max_length=120)
    appliance: StrictStr = Field(min_length=1, max_length=60)
    priority: Priority = 2
    technician_id: StrictInt | None = Field(default=None, ge=1)
    scheduled_at: StrictStr | None = None
    labor_minutes: StrictInt = Field(default=0, ge=0, le=600)
    coupon_cents: StrictInt = Field(default=0, ge=0, le=100000)
    coupon_min_subtotal_cents: StrictInt = Field(default=0, ge=0, le=1000000)

    @field_validator("title", "appliance")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("priority", mode="before")
    @classmethod
    def _strict_priority(cls, value):
        if type(value) is not int or value not in (1, 2, 3):
            raise ValueError("priority must be a JSON integer in 1..3")
        return value


class OrderUpdate(BaseModel):
    version: StrictInt = Field(ge=1)
    title: StrictStr | None = Field(default=None, min_length=1, max_length=120)
    priority: Priority | None = None
    technician_id: StrictInt | None = Field(default=None, ge=1)
    scheduled_at: StrictStr | None = None
    labor_minutes: StrictInt | None = Field(default=None, ge=0, le=600)
    status: OrderStatus | None = None
    coupon_cents: StrictInt | None = Field(default=None, ge=0, le=100000)
    coupon_min_subtotal_cents: StrictInt | None = Field(default=None, ge=0, le=1000000)

    @field_validator(
        "title",
        "priority",
        "labor_minutes",
        "status",
        "coupon_cents",
        "coupon_min_subtotal_cents",
        mode="before",
    )
    @classmethod
    def _reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("must not be null")
        return value

    @field_validator("priority", mode="before")
    @classmethod
    def _strict_priority(cls, value):
        if type(value) is not int or value not in (1, 2, 3):
            raise ValueError("priority must be a JSON integer in 1..3")
        return value

    @field_validator("title")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class PartAdd(BaseModel):
    part_id: StrictInt = Field(ge=1)
    qty: StrictInt = Field(ge=1, le=99)
