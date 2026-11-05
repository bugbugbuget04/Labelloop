import psycopg
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": True}


def test_health_db_down(monkeypatch):
    def broken():
        raise psycopg.OperationalError("simulated outage")

    monkeypatch.setattr("app.main.get_conn", broken)

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "database unreachable"}