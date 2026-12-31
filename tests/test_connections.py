import sqlite3

import pytest
from cryptography.fernet import Fernet

from app import connections


@pytest.fixture
def connection_store(tmp_path, monkeypatch):
    monkeypatch.setattr(connections, "database_path", lambda: tmp_path / "connections.sqlite3")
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


def test_authenticated_connection_requires_encryption_key(connection_store, monkeypatch):
    monkeypatch.delenv("ELASTIC_LENS_ENCRYPTION_KEY", raising=False)

    profile = connections.create_connection(
        "Production",
        "https://es.example.com:9200",
        "api_key",
        "secret-api-key",
    )
    key_path = connection_store.with_name("elastic-lens.key")

    assert key_path.exists()
    assert len(key_path.read_bytes()) > 0
    assert connections.get_connection(profile["id"])["secret"] == "secret-api-key"

    # A subsequent process/startup uses the same persisted key.
    monkeypatch.delenv("ELASTIC_LENS_ENCRYPTION_KEY", raising=False)
    assert connections.get_connection(profile["id"])["secret"] == "secret-api-key"


def test_explicit_encryption_key_takes_precedence(tmp_path, monkeypatch):
    monkeypatch.setattr(connections, "database_path", lambda: tmp_path / "connections.sqlite3")
    key = Fernet.generate_key()
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", key.decode())

    assert connections._fernet().encrypt(b"works")
    assert not (tmp_path / "elastic-lens.key").exists()


def test_invalid_encryption_key_fails_with_actionable_error(tmp_path, monkeypatch):
    monkeypatch.setattr(connections, "database_path", lambda: tmp_path / "connections.sqlite3")
    monkeypatch.setenv("ELASTIC_LENS_ENCRYPTION_KEY", "not-a-fernet-key")

    with pytest.raises(RuntimeError, match="encryption key is invalid"):
        connections._fernet()
