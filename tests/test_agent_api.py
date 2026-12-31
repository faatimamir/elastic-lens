from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import agent_api, main


def test_agent_provider_config_encrypts_key_and_never_returns_it(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_api, "database_path", lambda: tmp_path / "elastic-lens.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", Fernet.generate_key().decode())

    with TestClient(main.app) as client:
        saved = client.put("/api/agent/config", json={
            "provider": "openai",
            "model": "",
            "api_key": "private-test-key",
        })
        current = client.get("/api/agent/providers")

    assert saved.status_code == 200
    assert saved.json()["has_api_key"] is True
    assert current.status_code == 200
    assert current.json()["config"]["model"] == "gpt-4.1-mini"
    assert "private-test-key" not in current.text


def test_agent_requires_key_for_cloud_provider(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_api, "database_path", lambda: tmp_path / "elastic-lens.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", Fernet.generate_key().decode())

    with TestClient(main.app) as client:
        response = client.put("/api/agent/config", json={
            "provider": "mistral",
            "model": "",
            "api_key": "",
        })

    assert response.status_code == 400
    assert "API key" in response.json()["error"]


def test_agent_chat_uses_read_only_tools_and_returns_final_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_api, "database_path", lambda: tmp_path / "elastic-lens.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(agent_api, "_config", lambda: {
        "provider": "openai",
        "model": "gpt-4.1-mini",
        "base_url": "https://api.openai.com/v1",
        "api_key": "test-key",
    })
    calls = iter([
        '{"tool":"cluster_health","arguments":{}}',
        '{"final":"Your cluster is green with 3 nodes."}',
    ])
    monkeypatch.setattr(agent_api, "_provider_call", lambda *args: next(calls))
    monkeypatch.setattr(agent_api, "_run_tool", lambda name, args: {
        "cluster_name": "qa",
        "status": "green",
        "number_of_nodes": 3,
    })

    with TestClient(main.app) as client:
        response = client.post("/api/agent/chat", json={"message": "Check cluster health"})

    assert response.status_code == 200
    assert response.json()["answer"] == "Your cluster is green with 3 nodes."


def test_optional_model_uses_provider_default(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_api, "database_path", lambda: tmp_path / "elastic-lens.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", Fernet.generate_key().decode())

    with TestClient(main.app) as client:
        response = client.put("/api/agent/config", json={
            "provider": "openai",
            "api_key": "private-test-key",
        })

    assert response.status_code == 200
    assert response.json()["model"] == agent_api.PROVIDER_MAP["openai"]["default_model"]


def test_model_catalogue_uses_provider_endpoint_and_key(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"data": [{"id": "gpt-test"}, {"id": "gpt-fast"}]}

    calls = {}
    def fake_get(url, **kwargs):
        calls["url"] = url
        calls.update(kwargs)
        return Response()

    monkeypatch.setattr(agent_api.httpx, "get", fake_get)
    assert agent_api._fetch_models("openai", "secret-key") == ["gpt-fast", "gpt-test"]
    assert calls["url"] == "https://api.openai.com/v1/models"
    assert calls["headers"]["Authorization"] == "Bearer secret-key"
