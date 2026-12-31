from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import agent_api, main


def test_agent_provider_config_encrypts_key_and_never_returns_it(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_api, "database_path", lambda: tmp_path / "elastic-lens.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", Fernet.generate_key().decode())

    with TestClient(main.app) as client:
        saved = client.put("/api/agent/config", json={
            "provider": "openai",
            "model": "gpt-4.1-mini",
            "api_key": "private-test-key",
            "base_url": "",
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
            "model": "mistral-small-latest",
            "api_key": "",
            "base_url": "",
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
