import pytest
from fastapi import HTTPException

from app import aggregation_api


def test_aggregation_builder_creates_terms_and_stats(monkeypatch):
    fields = [
        {"name": "category", "type": "keyword", "exact_field": "category", "supports_exact": True, "aggregatable": True},
        {"name": "price", "type": "float", "exact_field": "price", "supports_exact": True, "aggregatable": True},
    ]

    class FakeElasticsearch:
        received = None

        def search(self, **kwargs):
            self.received = kwargs
            return {"hits": {"total": {"value": 10}}, "aggregations": {"categories": {"buckets": []}, "price_stats": {"avg": 12}}}

    fake = FakeElasticsearch()
    monkeypatch.setattr(aggregation_api, "get_index_fields", lambda es, index: fields)
    monkeypatch.setattr(aggregation_api, "get_es_client", lambda: fake)

    result = aggregation_api.run_aggregations(
        "products",
        aggregation_api.AggregationPayload(
            aggregations=[
                {"name": "categories", "type": "terms", "field": "category"},
                {"name": "price_stats", "type": "stats", "field": "price"},
            ]
        ),
    )

    assert result["total"] == 10
    assert fake.received["aggregations"]["categories"]["terms"]["field"] == "category"
    assert fake.received["aggregations"]["price_stats"]["stats"]["field"] == "price"


def test_aggregation_rejects_stats_on_keyword_field(monkeypatch):
    monkeypatch.setattr(
        aggregation_api,
        "get_index_fields",
        lambda es, index: [{"name": "category", "type": "keyword", "supports_exact": True}],
    )

    class FakeElasticsearch:
        def search(self, **kwargs):
            raise AssertionError("Search should not run for invalid aggregation")

    monkeypatch.setattr(aggregation_api, "get_es_client", lambda: FakeElasticsearch())

    with pytest.raises(HTTPException) as error:
        aggregation_api.run_aggregations(
            "products",
            aggregation_api.AggregationPayload(
                aggregations=[{"name": "bad", "type": "stats", "field": "category"}]
            ),
        )
    assert error.value.status_code == 400
