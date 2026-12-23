from unittest.mock import MagicMock

import pytest

from elastic_lens import ElasticLens


@pytest.fixture
def lens_and_es():
    es = MagicMock()
    return ElasticLens(client=es), es


def test_health_uses_cluster_health(lens_and_es):
    lens, es = lens_and_es
    es.cluster.health.return_value = {"status": "green"}
    assert lens.health() == {"status": "green"}
    es.cluster.health.assert_called_once_with()


def test_index_list_excludes_hidden_indices_by_default(lens_and_es):
    lens, es = lens_and_es
    es.cat.indices.return_value = [{"index": "products"}]
    assert lens.indices.list() == [{"index": "products"}]
    es.cat.indices.assert_called_once_with(
        index="*,-.*",
        format="json",
        h="index,docs.count,store.size,health,status",
    )


def test_document_search_passes_query_and_pagination(lens_and_es):
    lens, es = lens_and_es
    es.search.return_value = {"hits": {"hits": []}}
    query = {"match": {"name": "keyboard"}}
    lens.documents.search("products", query, size=5, from_=10)
    es.search.assert_called_once_with(
        index="products",
        query=query,
        size=5,
        from_=10,
        source=True,
    )


def test_document_search_rejects_negative_pagination(lens_and_es):
    lens, _ = lens_and_es
    with pytest.raises(ValueError):
        lens.documents.search("products", size=-1)


def test_destructive_operations_reject_system_indices(lens_and_es):
    lens, _ = lens_and_es
    with pytest.raises(ValueError):
        lens.indices.delete(".security")
    with pytest.raises(ValueError):
        lens.documents.delete(".hidden", "1")


def test_aggregation_requires_definitions(lens_and_es):
    lens, _ = lens_and_es
    with pytest.raises(ValueError):
        lens.aggregations.run("products", {})
