from app import document_api


class FakeElasticsearch:
    def __init__(self):
        self.deleted = []
        self.operations = None

    def bulk(self, *, operations, refresh):
        self.operations = operations
        return {"deleted": len(operations), "items": [{"delete": {"_id": item["delete"]["_id"], "status": 200}} for item in operations]}

    def mget(self, *, index, ids):
        return {
            "docs": [
                {"_id": item, "found": True, "_source": {"title": "A, B", "score": 3}}
                for item in ids
            ]
        }


def test_bulk_delete_deduplicates_ids(monkeypatch):
    fake = FakeElasticsearch()
    monkeypatch.setattr(document_api, "get_es_client", lambda: fake)

    result = document_api.bulk_delete_documents(
        "products",
        document_api.DocumentIdsPayload(ids=["a", "b", "a"]),
    )

    assert result["requested"] == 2
    assert result["deleted"] == 2
    assert len(fake.operations) == 2


def test_export_documents_returns_csv_with_quoted_values(monkeypatch):
    monkeypatch.setattr(document_api, "get_es_client", lambda: FakeElasticsearch())

    response = document_api.export_documents(
        "products",
        document_api.DocumentIdsPayload(ids=["1"]),
        "csv",
    )

    assert response.media_type == "text/csv; charset=utf-8"
    assert '"A, B"' in response.body.decode()
    assert "products-documents.csv" in response.headers["content-disposition"]


def test_export_documents_rejects_unknown_format(monkeypatch):
    monkeypatch.setattr(document_api, "get_es_client", lambda: FakeElasticsearch())

    from fastapi import HTTPException
    import pytest

    with pytest.raises(HTTPException) as error:
        document_api.export_documents(
            "products",
            document_api.DocumentIdsPayload(ids=["1"]),
            "xlsx",
        )
    assert error.value.status_code == 400
