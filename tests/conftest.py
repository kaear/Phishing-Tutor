import os

# Use a separate database, and never call the real AI from tests.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or "sqlite:///./test.db"
os.environ["ANTHROPIC_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(engine)
