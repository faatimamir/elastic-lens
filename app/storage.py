"""Shared local SQLite path for self-hosted application data."""

import os
from pathlib import Path


def database_path() -> Path:
    configured = os.getenv("ELASTIC_LENS_DATA_DIR")
    directory = Path(configured) if configured else Path.cwd() / "data"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "elastic-lens.sqlite3"
