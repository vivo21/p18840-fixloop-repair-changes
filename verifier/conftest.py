from __future__ import annotations

import sys
from pathlib import Path

import pytest

VERIFIER_DIR = Path(__file__).resolve().parent
if str(VERIFIER_DIR) not in sys.path:
    sys.path.insert(0, str(VERIFIER_DIR))

from support import make_harness  # noqa: E402


@pytest.fixture
def harness_factory(tmp_path, monkeypatch):
    monkeypatch.delenv("FIXLOOP_NOW", raising=False)
    monkeypatch.setenv("FIXLOOP_SEED", "0")
    created = []

    def make(seed: bool = True, name: str | None = None, db_path=None):
        harness = make_harness(
            tmp_path,
            name=name or f"app{len(created)}",
            seed=seed,
            db_path=db_path,
        )
        created.append(harness)
        return harness

    yield make
    for harness in created:
        try:
            harness.app.state.engine.dispose()
        except Exception:
            pass


@pytest.fixture
def harness(harness_factory):
    return harness_factory(seed=True)


@pytest.fixture
def client(harness):
    with harness.client() as test_client:
        yield test_client
