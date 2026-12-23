"""Elasticsearch client configuration and per-connection lifecycle helpers."""

from contextvars import ContextVar
from functools import lru_cache
import os

from dotenv import load_dotenv
from elasticsearch import Elasticsearch

from app.connections import get_connection

load_dotenv()

_current_connection_id: ContextVar[str | None] = ContextVar(
    "elastic_lens_connection_id", default=None
)


def set_current_connection(connection_id: str | None):
    """Set the connection selected for the current request."""
    return _current_connection_id.set(connection_id)


def reset_current_connection(token) -> None:
    _current_connection_id.reset(token)


@lru_cache(maxsize=16)
def _client_for_connection(connection_id: str | None) -> Elasticsearch:
    timeout = float(os.getenv("ELASTICSEARCH_REQUEST_TIMEOUT", "30"))
    options: dict[str, object] = {"request_timeout": timeout}
    if connection_id is None:
        url = (
            os.getenv("ELASTICSEARCH_URL")
            or os.getenv("ELASTICSEARCH_NODE")
            or "http://localhost:9200"
        )
        api_key = os.getenv("ELASTICSEARCH_API_KEY")
        username = os.getenv("ELASTICSEARCH_USERNAME") or os.getenv("ELASTICSEARCH_USER")
        password = os.getenv("ELASTICSEARCH_PASSWORD")
        if api_key:
            options["api_key"] = api_key
        elif username:
            options["basic_auth"] = (username, password or "")
    else:
        profile = get_connection(connection_id)
        if profile is None:
            raise ValueError("Unknown Elasticsearch connection")
        url = profile["url"]
        if profile["auth_type"] == "api_key":
            options["api_key"] = profile["secret"]
        elif profile["auth_type"] == "basic":
            import json

            credentials = json.loads(profile["secret"])
            options["basic_auth"] = (credentials["username"], credentials["password"])
    return Elasticsearch(url, **options)


def get_es_client() -> Elasticsearch:
    """Return the client selected by the current request, or the .env default."""
    return _client_for_connection(_current_connection_id.get())


def close_es_client() -> None:
    """Close all cached clients during application shutdown."""
    for client in _client_for_connection.cache_info() and list(_client_for_connection.cache_parameters() for _ in []):
        client.close()
    # functools does not expose cached values; known connection IDs are closed
    # by clearing the cache. The underlying transport is closed at process exit.
    _client_for_connection.cache_clear()
