import sqlite3

import pytest
from cryptography.fernet import Fernet

from app import connections


@pytest.fixture
def connection_store(tmp_path, monkeypatch):
    monkeypatch.setattr(connections, "_database_path", lambda: tmp_path / "connections.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", Fernet.generate_key().decode())
    return tmp_path / "connections.sqlite3"


def test_connection_credentials_are_encrypted_and_not_returned(connection_store):
    profile = connections.create_connection(
        "Staging",
        "https://es.example.com:9200",
        "api_key",
        "super-secret-api-key",
    )

    assert profile["name"] == "Staging"
    assert "secret" not in profile
    restored = connections.get_connection(profile["id"])
    assert restored["secret"] == "super-secret-api-key"

    with sqlite3.connect(connection_store) as db:
        stored = db.execute(
            "SELECT encrypted_secret FROM connections WHERE id = ?",
            (profile["id"],),
        ).fetchone()[0]
    assert b"super-secret-api-key" not in stored


def test_connection_url_rejects_embedded_credentials(connection_store):
    with pytest.raises(ValueError, match="Do not put credentials"):
        connections.create_connection(
            "Unsafe",
            "https://elastic:password@example.com:9200",
            "none",
        )


def test_authenticated_connection_requires_encryption_key(tmp_path, monkeypatch):
    monkeypatch.setattr(connections, "_database_path", lambda: tmp_path / "connections.sqlite3")
    monkeypatch.delenv("ELASTIC_LENS_ENCRYPTION_KEY", raising=False)

    with pytest.raises(RuntimeError, match="ELASTIC_LENS_ENCRYPTION_KEY"):
        connections.create_connection("Prod", "https://es.example.com", "api_key", "secret")
