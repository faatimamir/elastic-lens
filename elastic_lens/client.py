"""Small, composable Python interface to Elasticsearch."""

from __future__ import annotations

import os
import re
from typing import Any

from elasticsearch import Elasticsearch, helpers


_INDEX_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,254}$")


def _validate_index(index: str) -> str:
    """Reject malformed, hidden, and system index names for destructive actions."""
    if not index or not _INDEX_NAME.fullmatch(index) or index.startswith(("_", ".")):
        raise ValueError("Invalid index name or system indices are not accessible")
    return index


class IndexOperations:
    """Index listing, mapping inspection, and lifecycle operations."""

    def __init__(self, client: Elasticsearch):
        self._client = client

    def list(self, pattern: str = "*,-.*") -> list[dict[str, Any]]:
        """List indices, excluding hidden/system indices by default."""
        response = self._client.cat.indices(
            index=pattern,
            format="json",
            h="index,docs.count,store.size,health,status",
        )
        return list(getattr(response, "body", response))

    def mapping(self, index: str) -> dict[str, Any]:
        """Return the Elasticsearch mapping response for an index."""
        return self._client.indices.get_mapping(index=_validate_index(index))

    def delete(self, index: str) -> dict[str, Any]:
        """Permanently delete a validated, non-system index."""
        return self._client.indices.delete(index=_validate_index(index))


class DocumentOperations:
    """Document search and CRUD operations."""

    def __init__(self, client: Elasticsearch):
        self._client = client

    def search(
        self,
        index: str,
        query: dict[str, Any] | None = None,
        *,
        size: int = 10,
        from_: int = 0,
        sort: list[dict[str, Any]] | None = None,
        source: bool | list[str] = True,
    ) -> dict[str, Any]:
        """Search an index using Elasticsearch Query DSL."""
        if size < 0 or from_ < 0:
            raise ValueError("size and from_ must be non-negative")
        options: dict[str, Any] = {
            "index": _validate_index(index),
            "query": query or {"match_all": {}},
            "size": size,
            "from_": from_,
            "source": source,
        }
        if sort:
            options["sort"] = sort
        return self._client.search(**options)

    def get(self, index: str, document_id: str) -> dict[str, Any]:
        return self._client.get(index=_validate_index(index), id=document_id)

    def create(
        self, index: str, document: dict[str, Any], *, document_id: str | None = None
    ) -> dict[str, Any]:
        """Index a document, optionally with an explicit ID."""
        return self._client.index(
            index=_validate_index(index), id=document_id, document=document
        )

    def replace(
        self, index: str, document_id: str, document: dict[str, Any]
    ) -> dict[str, Any]:
        """Replace a document at a known ID."""
        return self._client.index(
            index=_validate_index(index), id=document_id, document=document
        )

    def delete(self, index: str, document_id: str) -> dict[str, Any]:
        return self._client.delete(index=_validate_index(index), id=document_id)

    def bulk_delete(self, index: str, document_ids: list[str]) -> dict[str, Any]:
        """Delete multiple documents and return Elasticsearch bulk errors."""
        clean_index = _validate_index(index)
        ids = list(dict.fromkeys(item.strip() for item in document_ids if item.strip()))
        if not ids:
            raise ValueError("Provide at least one document ID")
        actions = (
            {"_op_type": "delete", "_index": clean_index, "_id": document_id}
            for document_id in ids
        )
        success, errors = helpers.bulk(
            self._client, actions, raise_on_error=False, refresh="wait_for"
        )
        return {"requested": len(ids), "deleted": success, "errors": errors}


class AggregationOperations:
    """Run Elasticsearch aggregations."""

    def __init__(self, client: Elasticsearch):
        self._client = client

    def run(
        self,
        index: str,
        aggregations: dict[str, Any],
        *,
        query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an aggregation request using Elasticsearch aggregation DSL."""
        if not aggregations:
            raise ValueError("Provide at least one aggregation")
        return self._client.search(
            index=_validate_index(index),
            query=query or {"match_all": {}},
            size=0,
            track_total_hits=True,
            aggregations=aggregations,
        )


class ElasticLens:
    """Convenience client exposing common Elasticsearch operations.

    Connection settings default to ELASTICSEARCH_URL, ELASTICSEARCH_API_KEY,
    ELASTICSEARCH_USERNAME, and ELASTICSEARCH_PASSWORD when not passed explicitly.
    """

    def __init__(
        self,
        hosts: str | list[str] | None = None,
        *,
        api_key: str | None = None,
        username: str | None = None,
        password: str | None = None,
        request_timeout: float = 30,
        client: Elasticsearch | None = None,
        **client_options: Any,
    ):
        if client is None:
            resolved_hosts = hosts or os.getenv(
                "ELASTICSEARCH_URL", "http://localhost:9200"
            )
            resolved_api_key = api_key or os.getenv("ELASTICSEARCH_API_KEY")
            resolved_username = username or os.getenv("ELASTICSEARCH_USERNAME")
            resolved_password = password or os.getenv("ELASTICSEARCH_PASSWORD")

            if resolved_api_key:
                client_options["api_key"] = resolved_api_key
            elif resolved_username:
                client_options["basic_auth"] = (
                    resolved_username, resolved_password or ""
                )

            client = Elasticsearch(
                resolved_hosts,
                request_timeout=request_timeout,
                **client_options,
            )

        self.client = client
        self.indices = IndexOperations(client)
        self.documents = DocumentOperations(client)
        self.aggregations = AggregationOperations(client)

    def health(self) -> dict[str, Any]:
        """Return the live Elasticsearch cluster health response."""
        return self.client.cluster.health()

    def close(self) -> None:
        """Close the underlying Elasticsearch connection."""
        self.client.close()

    def __enter__(self) -> "ElasticLens":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
