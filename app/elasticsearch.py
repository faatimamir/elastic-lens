"""Elasticsearch client configuration and per-connection lifecycle helpers."""

from contextvars import ContextVar
import json
import os

from dotenv import load_dotenv
from elasticsearch import Elasticsearch

from app.connections import get_connection

load_dotenv()

_current_connection_id: ContextVar[str | None] = ContextVar(
    "elastic_lens_connection_id", default=None
)
_clients: dict[str | None, Elasticsearch] = {}


def set_current_connection(connection_id: str | None):
    """Set the connection selected for the current request."""
    return _current_connection_id.set(connection_id)


def reset_current_connection(token) -> None:
    _current_connection_id.reset(token)


def get_es_client() -> Elasticsearch:
    """Return the client selected by the current request, or the .env default."""
    connection_id = _current_connection_id.get()
    if connection_id in _clients:
        return _clients[connection_id]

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
            credentials = json.loads(profile["secret"])
            options["basic_auth"] = (credentials["username"], credentials["password"])

    if len(_clients) >= 16:
        old_key = next(iter(_clients))
        _clients.pop(old_key).close()
    client = Elasticsearch(url, **options)
    _clients[connection_id] = client
    return client


def close_es_client(connection_id: str | None = None) -> None:
    """Close one client or all cached clients during application shutdown."""
    if connection_id is not None:
        client = _clients.pop(connection_id, None)
        if client is not None:
            client.close()
        return
    for client in _clients.values():
        client.close()
    _clients.clear()


def current_connection_id() -> str | None:
    """Return the saved profile selected for the current request, if any."""
    return _current_connection_id.get()
