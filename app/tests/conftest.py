import pytest
from fastapi.testclient import TestClient

from helpdesk.config import Settings
from helpdesk.main import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        environment="test",
        version="test",
        git_sha="test",
        instance="pytest",
    )
    app = create_app(settings, create_schema=True)
    with TestClient(app) as test_client:
        yield test_client
    app.state.engine.dispose()


@pytest.fixture()
def ticket(client):
    response = client.post(
        "/api/tickets",
        json={
            "title": "Не працює принтер",
            "requester": "Іван Петренко",
            "priority": "high",
            "category": "hardware",
        },
    )
    assert response.status_code == 201
    return response.json()
