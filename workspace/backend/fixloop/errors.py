"""统一业务错误：JSON body 固定含 detail 错误码，可带额外字段。"""
from __future__ import annotations


class DomainError(Exception):
    def __init__(self, status_code: int, code: str, **extra):
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.extra = extra
