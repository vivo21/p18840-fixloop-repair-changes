from __future__ import annotations

from fastapi import Request
from sqlalchemy.orm import Session


def get_session(request: Request):
    session_factory = request.app.state.sessionmaker
    session: Session = session_factory()
    try:
        yield session
    finally:
        session.close()
