import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CGX_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("HIBP_API_KEY", raising=False)
    from app.ratelimit import limiter
    limiter.reset()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app, base_url="http://127.0.0.1")
