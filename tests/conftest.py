"""Test configuration for GeoLux.

Matches Stargate patterns: SQLite in-memory test DB, FastAPI TestClient
with dependency override.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from db.database import Base, set_engine, get_db

test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
set_engine(test_engine)
TestSession = sessionmaker(bind=test_engine)


@pytest.fixture(autouse=True)
def _reset_shared_state():
    """Reset singletons and shared state between tests."""
    from api.stability.wrapper import _circuit_breaker
    _circuit_breaker.reset()
    import api.routers._shared as _shared
    _shared.GEOLUX_MODE = "live"
    _shared.STABILITY_THRESHOLD = 0.7
    yield
    _circuit_breaker.reset()
    _shared.GEOLUX_MODE = "live"
    _shared.STABILITY_THRESHOLD = 0.7


@pytest.fixture
def db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSession()
    yield session
    session.close()
    Base.metadata.drop_all(bind=test_engine)


def _override_get_db():
    Base.metadata.create_all(bind=test_engine)
    session = TestSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


import os as _os
_os.environ.setdefault("GEOLUX_ADMIN_API_KEY", "test-admin-key")
_os.environ.setdefault("GEOLUX_BACKGROUND_WORKERS_ENABLED", "false")
_os.environ.setdefault("GEOLUX_RUN_MIGRATIONS_ON_STARTUP", "false")
_os.environ.setdefault("GEOLUX_DOCS_ENABLED", "true")


@pytest.fixture
def admin_headers():
    return {"X-API-Key": "test-admin-key"}


@pytest.fixture
def client():
    from api.app import app
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app, headers={"X-API-Key": "test-admin-key"}) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def unauthenticated_client():
    from api.app import app
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
