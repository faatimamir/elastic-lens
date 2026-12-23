from fastapi.testclient import TestClient

from app import main


class FakeElasticsearch:
    def info(self):
        return {
            "cluster_name": "local-test",
            "version": {"number": "9.1.0"},
        }


def test_health_endpoint_reports_cluster(monkeypatch):
    monkeypatch.setattr(main, "get_es_client", lambda: FakeElasticsearch())

    with TestClient(main.app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "connected": True,
        "cluster": "local-test",
        "version": "9.1.0",
    }


def test_homepage_serves_existing_explorer_ui():
    with TestClient(main.app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "Elastic Lens" in response.text
    assert "/static/app.js" in response.text


def test_api_errors_keep_frontend_error_shape():
    with TestClient(main.app) as client:
        response = client.get("/api/indices/.security/fields")

    assert response.status_code == 400
    assert "error" in response.json()
    assert "detail" not in response.json()


def test_document_endpoint_rejects_non_object_source():
    with TestClient(main.app) as client:
        response = client.post(
            "/api/indices/legal_cases/documents",
            json={"document": ["this", "must", "be", "an", "object"]},
        )

    assert response.status_code == 422
    assert response.json()["error"] == "Invalid request"


def test_overview_endpoint_returns_cluster_and_index_metrics(monkeypatch):
    class FakeResponse:
        body = [
            {
                "index": "products",
                "docs.count": "42",
                "store.size": "12kb",
                "health": "green",
                "status": "open",
            }
        ]

    class FakeCluster:
        def health(self):
            return {
                "cluster_name": "test-cluster",
                "status": "green",
                "number_of_nodes": 1,
                "active_shards": 3,
            }

    class FakeIndices:
        def stats(self, **kwargs):
            return {
                "_all": {
                    "total": {
                        "store": {"size_in_bytes": 12288}
                    }
                }
            }

    class FakeElasticsearch:
        cluster = FakeCluster()
        indices = FakeIndices()

        class cat:
            @staticmethod
            def indices(**kwargs):
                return FakeResponse()

    monkeypatch.setattr(main, "get_es_client", lambda: FakeElasticsearch())

    with TestClient(main.app) as client:
        response = client.get("/api/overview")

    assert response.status_code == 200
    assert response.json()["indices_count"] == 1
    assert response.json()["documents_count"] == 42
    assert response.json()["store_bytes"] == 12288
    assert response.json()["status"] == "green"


def test_mapping_aware_filter_builder_handles_nested_fields():
    field = {
        "name": "reviews.rating",
        "type": "integer",
        "exact_field": "reviews.rating",
        "supports_exact": True,
        "nested_path": "reviews",
    }

    assert main.build_field_filter(field, "gte", 4) == {
        "nested": {
            "path": "reviews",
            "query": {"range": {"reviews.rating": {"gte": 4}}},
        }
    }


def test_mapping_aware_filter_builder_rejects_contains_on_keyword():
    field = {
        "name": "status",
        "type": "keyword",
        "exact_field": "status",
        "supports_exact": True,
        "nested_path": None,
    }

    try:
        main.build_field_filter(field, "contains", "active")
    except ValueError as error:
        assert "only available for text fields" in str(error)
    else:
        raise AssertionError("Expected an unsupported filter operation to be rejected")



def test_mapping_vector_detection_finds_nested_dense_vector_fields():
    mapping = {
        "mappings": {
            "properties": {
                "content": {"type": "text"},
                "metadata": {
                    "properties": {
                        "embedding": {"type": "dense_vector", "dims": 1536}
                    }
                },
            }
        }
    }

    assert main.mapping_has_vector_fields(mapping) is True


def test_mapping_vector_detection_returns_false_without_vector_fields():
    mapping = {
        "mappings": {
            "properties": {
                "title": {"type": "text"},
                "created_at": {"type": "date"},
            }
        }
    }

    assert main.mapping_has_vector_fields(mapping) is False


def test_delete_index_endpoint_deletes_valid_index(monkeypatch):
    class FakeIndices:
        deleted = None

        def delete(self, *, index):
            self.deleted = index

    fake_indices = FakeIndices()

    class FakeElasticsearch:
        indices = fake_indices

    monkeypatch.setattr(main, "get_es_client", lambda: FakeElasticsearch())

    with TestClient(main.app) as client:
        response = client.delete("/api/indices/products")

    assert response.status_code == 200
    assert response.json() == {"deleted": True, "index": "products"}
    assert fake_indices.deleted == "products"


def test_delete_index_endpoint_rejects_system_indices():
    with TestClient(main.app) as client:
        response = client.delete("/api/indices/.security")

    assert response.status_code == 400
    assert "error" in response.json()



def test_overview_includes_shard_and_index_performance_metrics(monkeypatch):
    class FakeResponse:
        def __init__(self, body):
            self.body = body

    class FakeCluster:
        def health(self):
            return {
                "cluster_name": "metrics-cluster",
                "status": "yellow",
                "number_of_nodes": 2,
                "number_of_data_nodes": 2,
                "active_shards": 3,
                "active_primary_shards": 2,
                "unassigned_shards": 1,
            }

        def stats(self):
            return {
                "nodes": {
                    "fs": {"total": {"total_in_bytes": 1000, "available_in_bytes": 400}},
                    "jvm": {"mem": {"heap_used_in_bytes": 300, "heap_max_in_bytes": 600}},
                }
            }

    class FakeIndices:
        def stats(self, **kwargs):
            return {
                "_all": {"total": {"store": {"size_in_bytes": 600}}},
                "indices": {
                    "events": {
                        "total": {
                            "indexing": {"index_total": 50, "index_time_in_millis": 125},
                            "search": {"query_total": 20, "query_time_in_millis": 80},
                        }
                    }
                },
            }

        def get_mapping(self, **kwargs):
            return {"events": {"mappings": {"properties": {}}}}

    class FakeCat:
        @staticmethod
        def indices(**kwargs):
            return FakeResponse([{
                "index": "events",
                "docs.count": "25",
                "store.size": "600b",
                "health": "yellow",
                "status": "open",
            }])

        @staticmethod
        def shards(**kwargs):
            return FakeResponse([
                {"index": "events", "prirep": "p", "state": "STARTED"},
                {"index": "events", "prirep": "r", "state": "UNASSIGNED"},
            ])

    class FakeElasticsearch:
        cluster = FakeCluster()
        indices = FakeIndices()
        cat = FakeCat()

    monkeypatch.setattr(main, "get_es_client", lambda: FakeElasticsearch())

    with TestClient(main.app) as client:
        response = client.get("/api/overview")

    assert response.status_code == 200
    data = response.json()
    assert data["shard_counts"]["active"] == 1
    assert data["shard_counts"]["unassigned"] == 1
    assert data["storage_available_bytes"] == 400
    assert data["heap_used_bytes"] == 300
    assert data["indices"][0]["indexing_total"] == 50
    assert data["indices"][0]["search_total"] == 20
    assert data["indices"][0]["avg_query_ms"] == 4.0
    assert data["avg_query_ms"] == 4.0
