"""Encrypted, per-installation Elasticsearch connection profiles."""

from __future__ import annotations

import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

from app.storage import database_path


def _persistent_key_path() -> Path:
    """Keep the generated key beside the local database so it survives restarts."""
    return database_path().with_name("elastic-lens.key")


def _load_or_create_key() -> bytes:
    """Load the configured key or create a private, persistent local key.

    An explicit environment key takes precedence for deployments that manage
    secrets centrally. Local installations get an automatically generated key
    stored beside their SQLite database, avoiding a setup-time configuration
    failure while keeping credentials encrypted across application restarts.
    """
    configured = os.getenv("ELASTIC_LENS_ENCRYPTION_KEY", "").strip()
    if configured:
        try:
            return configured.encode("ascii")
        except UnicodeEncodeError as error:
            raise RuntimeError(
                "ELASTIC_LENS_ENCRYPTION_KEY must be a valid Fernet key"
            ) from error

    key_path = _persistent_key_path()
    try:
        # Exclusive creation prevents concurrent workers from overwriting each
        # other's key during the first application startup.
        with key_path.open("xb") as key_file:
            key = Fernet.generate_key()
            key_file.write(key)
            key_file.flush()
            os.fsync(key_file.fileno())
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            # Windows does not support POSIX permission bits in the same way.
            pass
        return key
    except FileExistsError:
        try:
            return key_path.read_bytes().strip()
        except OSError as error:
            raise RuntimeError(
                "Could not read the local Elastic Lens encryption key"
            ) from error
    except OSError as error:
        raise RuntimeError(
            "Could not create the local Elastic Lens encryption key. "
            "Set ELASTIC_LENS_ENCRYPTION_KEY to a persistent Fernet key."
        ) from error


def _fernet() -> Fernet:
    key = _load_or_create_key()
    try:
        return Fernet(key)
    except (TypeError, ValueError) as error:
        raise RuntimeError(
            "The Elastic Lens encryption key is invalid. Set "
            "ELASTIC_LENS_ENCRYPTION_KEY to a valid Fernet key, or remove "
            "the invalid local elastic-lens.key file and restart if no "
            "credentials have been saved with it."
        ) from error


def _connect() -> sqlite3.Connection:
    # Avoid changing journal mode on every request: that PRAGMA needs an
    # exclusive lock and can race when the dashboard issues parallel requests.
    # SQLite's busy timeout lets concurrent readers/writers wait for the lock.
    db = sqlite3.connect(database_path(), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=30000")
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
