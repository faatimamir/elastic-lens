"""Connection profile management endpoints."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from elasticsearch import Elasticsearch
import os
from pydantic import BaseModel, ConfigDict, Field

from app import connections
from app.elasticsearch import close_es_client, reset_current_connection, set_current_connection, get_es_client


router = APIRouter(prefix="/api/connections", tags=["connections"])


class ConnectionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=2048)
    auth_type: str = "none"
    api_key: str | None = None
    username: str | None = None
    password: str | None = None


@router.get("")
def get_connections() -> list[dict[str, Any]]:
    return connections.list_connections()


@router.post("/test")
def test_connection_settings(payload: ConnectionPayload) -> dict[str, Any]:
    """Test submitted settings without saving a connection profile."""
    options: dict[str, Any] = {
        "request_timeout": float(os.getenv("ELASTICSEARCH_REQUEST_TIMEOUT", "30"))
    }
    if payload.auth_type == "api_key":
        if not payload.api_key:
            raise HTTPException(status_code=400, detail="An API key is required")
        options["api_key"] = payload.api_key
    elif payload.auth_type == "basic":
        if not payload.username or not payload.password:
            raise HTTPException(status_code=400, detail="Username and password are required")
        options["basic_auth"] = (payload.username, payload.password)
    elif payload.auth_type != "none":
        raise HTTPException(status_code=400, detail="Unsupported authentication type")

    client = None
    try:
        url = connections._validate_url(payload.url)
        client = Elasticsearch(url, **options)
        info = client.info()
        return {
            "connected": True,
            "cluster": info.get("cluster_name"),
            "version": info.get("version", {}).get("number"),
        }
    except Exception as error:
        from app.main import to_http_exception
        raise to_http_exception(error) from error
    finally:
        if client is not None:
            client.close()


@router.post("", status_code=201)
def add_connection(payload: ConnectionPayload) -> dict[str, Any]:
    secret = None
    if payload.auth_type == "api_key":
        secret = payload.api_key
    elif payload.auth_type == "basic":
        if not payload.username or not payload.password:
            raise HTTPException(status_code=400, detail="Username and password are required")
        secret = json.dumps(
            {"username": payload.username, "password": payload.password},
            separators=(",", ":"),
        )
    elif payload.auth_type != "none":
        raise HTTPException(status_code=400, detail="Unsupported authentication type")

    try:
        return connections.create_connection(
            payload.name,
            payload.url,
            payload.auth_type,
            secret,
        )
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.delete("/{connection_id}")
def remove_connection(connection_id: str) -> dict[str, Any]:
    if not connections.delete_connection(connection_id):
        raise HTTPException(status_code=404, detail="Connection profile not found")
    close_es_client(connection_id)
    return {"deleted": True, "id": connection_id}


@router.post("/{connection_id}/test")
def test_connection(connection_id: str) -> dict[str, Any]:
    token = set_current_connection(connection_id)
    try:
        if connections.get_connection(connection_id) is None:
            raise HTTPException(status_code=404, detail="Connection profile not found")
        info = get_es_client().info()
        return {
            "connected": True,
            "cluster": info.get("cluster_name"),
            "version": info.get("version", {}).get("number"),
        }
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except Exception as error:
        from app.main import to_http_exception
        raise to_http_exception(error) from error
    finally:
        reset_current_connection(token)
