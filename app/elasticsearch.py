"""Elasticsearch client configuration and lifecycle helpers."""

from functools import lru_cache
import os

from dotenv import load_dotenv
from elasticsearch import Elasticsearch

load_dotenv()


@lru_cache(maxsize=1)
def get_es_client() -> Elasticsearch:
    """Create one shared Elasticsearch client for the application process."""
    url = (
        os.getenv("ELASTICSEARCH_URL")
        or os.getenv("ELASTICSEARCH_NODE")
        or "http://localhost:9200"
    )
    api_key = os.getenv("ELASTICSEARCH_API_KEY")
    username = os.getenv("ELASTICSEARCH_USERNAME") or os.getenv("ELASTICSEARCH_USER")
    password = os.getenv("ELASTICSEARCH_PASSWORD")
    timeout = float(os.getenv("ELASTICSEARCH_REQUEST_TIMEOUT", "30"))

    options: dict[str, object] = {"request_timeout": timeout}
    if api_key:
        options["api_key"] = api_key
    elif username:
        options["basic_auth"] = (username, password or "")

    return Elasticsearch(url, **options)


def close_es_client() -> None:
    """Close the cached client during application shutdown."""
    if get_es_client.cache_info().currsize:
        get_es_client().close()
    get_es_client.cache_clear()
