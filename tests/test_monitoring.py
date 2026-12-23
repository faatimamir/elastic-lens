import pytest

from app import monitoring


@pytest.fixture
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr(monitoring, "_database_path", lambda: tmp_path / "test.sqlite3")
    monitoring.initialize_monitoring_store()


def sample_snapshot(**overrides):
    snapshot = {
        "cluster_name": "test-cluster",
        "status": "green",
        "unassigned_shards": 0,
        "storage_total_bytes": 1000,
        "storage_available_bytes": 250,
        "heap_used_bytes": 400,
        "heap_max_bytes": 800,
        "documents_count": 120,
        "indices_count": 3,
        "active_shards": 8,
        "indexing_total": 500,
        "search_total": 250,
        "avg_query_ms": 3.5,
    }
    snapshot.update(overrides)
    return snapshot


def test_record_snapshot_persists_derived_metrics(isolated_store):
    result = monitoring.record_snapshot(sample_snapshot())

    assert result["metrics"]["storage_used_percent"] == 75
    assert result["metrics"]["heap_used_percent"] == 50
    assert result["metrics"]["indexing_total"] == 500
    assert result["metrics"]["search_total"] == 250
    assert result["metrics"]["avg_query_ms"] == 3.5
    assert monitoring.list_snapshots()[0]["cluster_name"] == "test-cluster"


def test_alert_rule_fires_once_until_metric_recovers(isolated_store):
    rule = monitoring.create_alert_rule(
        "Disk nearly full", "storage_used_percent", "gte", 80
    )

    monitoring.record_snapshot(sample_snapshot(storage_available_bytes=150))
    monitoring.record_snapshot(sample_snapshot(storage_available_bytes=100))
    assert len(monitoring.list_alert_events()) == 1

    monitoring.record_snapshot(sample_snapshot(storage_available_bytes=300))
    monitoring.record_snapshot(sample_snapshot(storage_available_bytes=100))
    events = monitoring.list_alert_events()

    assert len(events) == 2
    assert events[0]["rule_id"] == rule["id"]


def test_alert_rule_rejects_unknown_metric(isolated_store):
    with pytest.raises(ValueError, match="Unsupported alert metric"):
        monitoring.create_alert_rule("Invalid", "cluster_password", "eq", 1)


def test_delete_alert_rule_removes_rule_and_events(isolated_store):
    rule = monitoring.create_alert_rule(
        "Unassigned shards", "unassigned_shards", "gt", 0
    )
    monitoring.record_snapshot(sample_snapshot(unassigned_shards=2))

    assert monitoring.delete_alert_rule(rule["id"]) is True
    assert monitoring.list_alert_rules() == []


def test_history_and_alerts_are_isolated_per_connection(isolated_store):
    first = monitoring.create_alert_rule(
        "First cluster disk", "storage_used_percent", "gte", 80, "cluster-a"
    )
    second = monitoring.create_alert_rule(
        "Second cluster disk", "storage_used_percent", "gte", 80, "cluster-b"
    )

    monitoring.record_snapshot(
        sample_snapshot(storage_available_bytes=100),
        connection_id="cluster-a",
    )
    monitoring.record_snapshot(
        sample_snapshot(storage_available_bytes=50),
        connection_id="cluster-b",
    )

    assert [item["id"] for item in monitoring.list_alert_rules("cluster-a")] == [first["id"]]
    assert [item["id"] for item in monitoring.list_alert_rules("cluster-b")] == [second["id"]]
    assert len(monitoring.list_snapshots(connection_id="cluster-a")) == 1
    assert len(monitoring.list_snapshots(connection_id="cluster-b")) == 1
    assert len(monitoring.list_alert_events(connection_id="cluster-a")) == 1
    assert len(monitoring.list_alert_events(connection_id="cluster-b")) == 1


def test_alert_rule_cannot_be_deleted_from_another_connection(isolated_store):
    rule = monitoring.create_alert_rule(
        "Production heap", "heap_used_percent", "gte", 90, "production"
    )

    assert monitoring.delete_alert_rule(rule["id"], "staging") is False
    assert monitoring.delete_alert_rule(rule["id"], "production") is True


def test_percentage_alert_threshold_must_be_between_zero_and_one_hundred(isolated_store):
    with pytest.raises(ValueError, match="between 0 and 100"):
        monitoring.create_alert_rule(
            "Invalid disk threshold", "storage_used_percent", "gte", 120
        )

    with pytest.raises(ValueError, match="non-negative"):
        monitoring.create_alert_rule(
            "Invalid shard threshold", "unassigned_shards", "gt", -1
        )
