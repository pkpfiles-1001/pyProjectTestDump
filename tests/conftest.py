import os
import tempfile
from pathlib import Path

import pytest

TEST_ROOT = Path(tempfile.mkdtemp(prefix="intellisupport-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_ROOT / 'test.db').as_posix()}"
os.environ["CHROMA_DIR"] = str(TEST_ROOT / "chroma")
os.environ["UPLOAD_DIR"] = str(TEST_ROOT / "uploads")
os.environ["CHECKPOINT_PATH"] = str(TEST_ROOT / "checkpoints.db")
os.environ["MANAGER_API_KEY"] = "test-manager-key"
os.environ["GENAI_BASE_URL"] = ""
os.environ["GENAI_API_KEY"] = ""
os.environ["GENAI_MODEL"] = "gemini-4-neon"
os.environ["LANGSMITH_TRACING"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import agent as agent_service  # noqa: E402

MANAGER_HEADERS = {"X-Manager-Key": "test-manager-key"}


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    agent_service._agent = None
    yield
    agent_service._agent = None


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session():
    from app.db import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def customer(client):
    response = client.post(
        "/customers",
        json={"name": "Aarav Mehta", "email": "aarav@example.com", "phone": "9876543210"},
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def ticket(client, customer):
    response = client.post(
        "/tickets",
        json={
            "customer_id": customer["id"],
            "subject": "Laptop battery draining rapidly",
            "description": "Battery drops to 20% within 30 minutes of light use.",
        },
    )
    assert response.status_code == 201
    return response.json()
