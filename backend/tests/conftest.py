import os
import secrets
import tempfile
from pathlib import Path
import pytest

directory = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + str(Path(directory.name) / "test.sqlite"),
    CHECKPOINT_PATH=str(Path(directory.name) / "graph.sqlite"),
    JWT_SECRET=secrets.token_hex(32),
    REDIS_URL="",
    DISPATCH="inline",
    LLM_PROVIDER="mock",
    EMBEDDING_BASE_URL="",
)

from fastapi.testclient import TestClient
from app.main import app, counts
from app.models import Base
from app.bootstrap_content import bootstrap
from app.bootstrap_lessons import bootstrap_lessons
from app.core.db import engine


@pytest.fixture(autouse=True)
def reset():
    counts.clear()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        bootstrap(conn)
        bootstrap_lessons(conn)
    yield
    engine.dispose()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def signup(c, email="sky@example.com"):
    response = c.post(
        "/api/v1/auth/register", json={"email": email, "name": "小林", "password": "test-pass-123"}
    )
    assert response.status_code == 200, response.text
    c.headers["Authorization"] = "Bearer " + response.json()["data"]["token"]


@pytest.fixture
def user(client):
    signup(client)
    return client
