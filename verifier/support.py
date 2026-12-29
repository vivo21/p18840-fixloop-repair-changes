"""verifier 公共支撑：启动候选应用、直连 SQLite 核对。"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

VERIFIER_DIR = Path(__file__).resolve().parent
REPO_ROOT = VERIFIER_DIR.parent
WORKSPACE = REPO_ROOT / "workspace"

if str(WORKSPACE / "backend") not in sys.path:
    sys.path.insert(0, str(WORKSPACE / "backend"))

from fixloop.main import create_app  # noqa: E402


class Harness:
    def __init__(self, app, db_path: Path):
        self.app = app
        self.db_path = Path(db_path)

    def client(self) -> TestClient:
        return TestClient(self.app)

    def query(self, sql: str, params: tuple = ()):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in connection.execute(sql, params).fetchall()]
        finally:
            connection.close()

    def scalar(self, sql: str, params: tuple = ()):
        rows = self.query(sql, params)
        if not rows:
            return None
        return next(iter(rows[0].values()))

    def execute(self, sql: str, params: tuple = ()) -> None:
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(sql, params)
            connection.commit()
        finally:
            connection.close()


def make_harness(tmp_path: Path, *, name: str = "app", seed: bool = True, db_path: Path | None = None) -> Harness:
    path = db_path or (tmp_path / f"{name}.db")
    app = create_app(
        "sqlite:///" + Path(path).as_posix(),
        seed=seed,
        static_dir=tmp_path / "no-static",
    )
    return Harness(app, Path(path))
