import pytest

from main import app


@pytest.fixture
def client():
    app.config.update(TESTING=True)
    return app.test_client()


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "healthy"}


def test_index_reports_build_metadata(client, monkeypatch):
    monkeypatch.setenv("COMMIT_SHA", "abc1234")
    monkeypatch.setenv("ENVIRONMENT", "dev")
    body = client.get("/").get_json()
    assert body["commit"] == "abc1234"
    assert body["environment"] == "dev"
    assert body["status"] == "ok"


def test_index_defaults(client, monkeypatch):
    monkeypatch.delenv("COMMIT_SHA", raising=False)
    assert client.get("/").get_json()["commit"] == "unknown"
