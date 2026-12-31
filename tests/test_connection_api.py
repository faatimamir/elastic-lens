from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import main, connections
from app.elasticsearch import current_connection_id


def test_connection_api_never_returns_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(connections, "database_path", lambda: tmp_path / "connections.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", Fernet.generate_key().decode())

    with TestClient(main.app) as client:
        response = client.post(
            "/api/connections",
            json={
                "name": "QA cluster",
                "url": "https://qa.example.com:9200",
                "auth_type": "api_key",
                "api_key": "do-not-return-this",
            },
        )

    assert response.status_code == 201
    assert response.json()["name"] == "QA cluster"
    assert "secret" not in response.json()
    assert "do-not-return-this" not in response.text


def test_connection_header_is_request_scoped(monkeypatch):
    class FakeClient:
        def info(self):
            return {
                "cluster_name": current_connection_id() or "default-cluster",
                "version": {"number": "9.1.0"},
            }

    monkeypatch.setattr(main, "get_es_client", lambda: FakeClient())

    with TestClient(main.app) as client:
        selected = client.get("/api/health", headers={"X-Elastic-Lens-Connection": "profile-a"})
        default = client.get("/api/health")

    assert selected.json()["cluster"] == "profile-a"
    assert default.json()["cluster"] == "default-cluster"


def test_connection_settings_checks_credentials_without_saving(tmp_path, monkeypatch):
    monkeypatch.setattr(connections, "database_path", lambda: tmp_path / "connections.sqlite3")
    class FakeClient:
        def __init__(self, url, **options):
            assert url == "https://qa.example.com:9200"
            assert options["basic_auth"] == ("elastic", "secret")

        def info(self):
            return {"cluster_name": "qa-cluster", "version": {"number": "9.1.0"}}

        def close(self):
            pass

    monkeypatch.setattr("app.connections_api.Elasticsearch", FakeClient)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/connections/test",
            json={
                "name": "QA cluster",
                "url": "https://qa.example.com:9200",
                "auth_type": "basic",
                "username": "elastic",
                "password": "secret",
            },
        )
        profiles = client.get("/api/connections")

    assert response.status_code == 200
    assert response.json() == {
        "connected": True,
        "cluster": "qa-cluster",
        "version": "9.1.0",
    }
    assert profiles.json() == []
