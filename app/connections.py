"""Encrypted, per-installation Elasticsearch connection profiles."""

from __future__ import annotations

import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from app.monitoring import _database_path


def _fernet() -> Fernet:
    key = os.getenv("ELASTIC_LENS_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "Set ELASTIC_LENS_ENCRYPTION_KEY before saving connection credentials. "
            "Generate one with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise RuntimeError("ELASTIC_LENS_ENCRYPTION_KEY is not a valid Fernet key") from error


def _connect() -> sqlite3.Connection:
    db = sqlite3.connect(_database_path(), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(
        """CREATE TABLE IF NOT EXISTS connections (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            url TEXT NOT NULL,
            auth_type TEXT NOT NULL,
            encrypted_secret BLOB,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    return db


def _validate_url(url: str) -> str:
    clean = url.strip().rstrip("/")
    parsed = urlparse(clean)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Connection URL must be a valid http:// or https:// URL")
    if parsed.username or parsed.password:
        raise ValueError("Do not put credentials in the connection URL")
    return clean


def list_connections() -> list[dict[str, Any]]:
    with _connect() as db:
        rows = db.execute(
            "SELECT id, name, url, auth_type, created_at FROM connections ORDER BY name COLLATE NOCASE"
        ).fetchall()
    return [dict(row) for row in rows]


def get_connection(connection_id: str) -> dict[str, Any] | None:
    with _connect() as db:
        row = db.execute("SELECT * FROM connections WHERE id = ?", (connection_id,)).fetchone()
    if row is None:
        return None
    secret = None
    if row["encrypted_secret"] is not None:
        try:
            secret = _fernet().decrypt(row["encrypted_secret"]).decode("utf-8")
        except InvalidToken as error:
            raise RuntimeError("Could not decrypt connection credentials; check the encryption key") from error
    return {
        "id": row["id"],
        "name": row["name"],
        "url": row["url"],
        "auth_type": row["auth_type"],
        "secret": secret,
    }


def create_connection(
    name: str,
    url: str,
    auth_type: str,
    secret: str | None = None,
) -> dict[str, Any]:
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 80:
        raise ValueError("Connection name must contain between 1 and 80 characters")
    clean_url = _validate_url(url)
    if auth_type not in {"none", "api_key", "basic"}:
        raise ValueError("Authentication must be none, api_key, or basic")
    if auth_type == "none":
        secret = None
    elif not secret:
        raise ValueError("Credentials are required for the selected authentication type")
    encrypted = _fernet().encrypt(secret.encode("utf-8")) if secret else None
    connection_id = uuid.uuid4().hex
    with _connect() as db:
        db.execute(
            "INSERT INTO connections(id, name, url, auth_type, encrypted_secret) VALUES (?, ?, ?, ?, ?)",
            (connection_id, clean_name, clean_url, auth_type, encrypted),
        )
    return next(item for item in list_connections() if item["id"] == connection_id)


def delete_connection(connection_id: str) -> bool:
    with _connect() as db:
        cursor = db.execute("DELETE FROM connections WHERE id = ?", (connection_id,))
    return cursor.rowcount > 0
