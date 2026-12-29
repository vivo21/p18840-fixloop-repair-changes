"""FixLoop FastAPI 应用工厂。"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from .db import WORKSPACE_DIR, make_engine, resolve_database_url, run_migrations
from .errors import DomainError
from .routers import catalog, orders
from .seed import seed_if_empty

__all__ = ["create_app"]


def create_app(
    database_url: str | None = None,
    *,
    seed: bool | None = None,
    static_dir: str | Path | None = None,
) -> FastAPI:
    url = resolve_database_url(database_url)
    run_migrations(url)
    engine = make_engine(url)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    if seed is None:
        seed = os.environ.get("FIXLOOP_SEED", "1") != "0"
    if seed:
        seed_if_empty(engine)

    app = FastAPI(title="FixLoop API", version="1.0.0")
    app.state.engine = engine
    app.state.sessionmaker = session_factory
    app.state.database_url = url
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainError)
    async def _domain_error_handler(_request: Request, exc: DomainError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.code, **exc.extra},
        )

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    app.include_router(catalog.router)
    app.include_router(orders.router)

    if static_dir is None:
        candidate = WORKSPACE_DIR / "web" / "dist"
        static_dir = candidate if candidate.is_dir() else None
    if static_dir is not None and Path(static_dir).is_dir():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="web")

    return app
