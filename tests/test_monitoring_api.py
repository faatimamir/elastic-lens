from fastapi.testclient import TestClient

from app import main, monitoring


def test_monitoring_api_creates_and_lists_alerts(tmp_path, monkeypatch):
    monkeypatch.setattr(monitoring, "_database_path", lambda: tmp_path / "api.sqlite3")

    with TestClient(main.app) as client:
        created = client.post(
            "/api/monitoring/alerts",
            json={
                "name": "Heap pressure",
                "metric": "heap_used_percent",
                "operator": "gte",
                "threshold": 85,
            },
        )
        listed = client.get("/api/monitoring/alerts")

    assert created.status_code == 201
    assert created.json()["name"] == "Heap pressure"
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_monitoring_api_rejects_unknown_alert_metric(tmp_path, monkeypatch):
    monkeypatch.setattr(monitoring, "_database_path", lambda: tmp_path / "api.sqlite3")

    with TestClient(main.app) as client:
        response = client.post(
            "/api/monitoring/alerts",
            json={
                "name": "Invalid rule",
                "metric": "password",
                "operator": "eq",
                "threshold": 1,
            },
        )

    assert response.status_code == 400
    assert "Unsupported alert metric" in response.json()["error"]


def test_manual_monitoring_collection_persists_overview(tmp_path, monkeypatch):
    monkeypatch.setattr(monitoring, "_database_path", lambda: tmp_path / "api.sqlite3")
    monkeypatch.setattr(
        main,
        "cluster_overview",
        lambda: {
            "cluster_name": "test-cluster",
            "status": "green",
            "unassigned_shards": 0,
            "storage_total_bytes": 100,
            "storage_available_bytes": 40,
            "heap_used_bytes": 20,
            "heap_max_bytes": 100,
            "documents_count": 10,
            "indices_count": 2,
            "active_shards": 3,
        },
    )

    with TestClient(main.app) as client:
        collected = client.post("/api/monitoring/collect")
        history = client.get("/api/monitoring/history")

    assert collected.status_code == 200
    assert collected.json()["metrics"]["storage_used_percent"] == 60
    assert len(history.json()) == 1
