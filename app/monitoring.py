"""SQLite-backed metric history and threshold alerts for self-hosted Elastic Lens."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
from typing import Any

ALLOWED_METRICS = {
    "unassigned_shards",
    "storage_used_percent",
    "heap_used_percent",
    "documents_count",
    "indices_count",
    "active_shards",
    "indexing_total",
    "search_total",
    "avg_query_ms",
}
ALLOWED_OPERATORS = {"gt", "gte", "lt", "lte", "eq"}


def _database_path() -> Path:
    configured = os.getenv("ELASTIC_LENS_DATA_DIR")
    directory = Path(configured) if configured else Path.cwd() / "data"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "elastic-lens.sqlite3"


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    return connection


def initialize_monitoring_store() -> None:
    with _connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS metric_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                collected_at TEXT NOT NULL,
                cluster_name TEXT,
                connection_id TEXT,
                status TEXT,
                metrics_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_metric_snapshots_time
                ON metric_snapshots(collected_at);
            CREATE TABLE IF NOT EXISTS alert_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                metric TEXT NOT NULL,
                operator TEXT NOT NULL,
                threshold REAL NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                is_firing INTEGER NOT NULL DEFAULT 0,
                connection_id TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS alert_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_id INTEGER NOT NULL,
                connection_id TEXT,
                fired_at TEXT NOT NULL,
                metric TEXT NOT NULL,
                observed_value REAL NOT NULL,
                threshold REAL NOT NULL,
                message TEXT NOT NULL,
                FOREIGN KEY(rule_id) REFERENCES alert_rules(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_alert_events_time
                ON alert_events(fired_at);
            """
        )
        # Migrate databases created by earlier Elastic Lens releases.
        for table, column in (
            ("metric_snapshots", "connection_id"),
            ("alert_rules", "connection_id"),
            ("alert_events", "connection_id"),
        ):
            columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            if column not in columns:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")


def _metric_values(snapshot: dict[str, Any]) -> dict[str, float | None]:
    total_storage = _number(snapshot.get("storage_total_bytes"))
    available_storage = _number(snapshot.get("storage_available_bytes"))
    heap_max = _number(snapshot.get("heap_max_bytes"))
    heap_used = _number(snapshot.get("heap_used_bytes"))
    return {
        "unassigned_shards": _number(snapshot.get("unassigned_shards")),
        "storage_used_percent": (
            round((1 - available_storage / total_storage) * 100, 2)
            if _positive(total_storage) and available_storage is not None
            else None
        ),
        "heap_used_percent": (
            round(heap_used / heap_max * 100, 2)
            if _positive(heap_max) and heap_used is not None
            else None
        ),
        "documents_count": _number(snapshot.get("documents_count")),
        "indices_count": _number(snapshot.get("indices_count")),
        "active_shards": _number(snapshot.get("active_shards")),
        "indexing_total": _number(snapshot.get("indexing_total")),
        "search_total": _number(snapshot.get("search_total")),
        "avg_query_ms": _number(snapshot.get("avg_query_ms")),
    }


def _number(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _positive(value: Any) -> bool:
    number = _number(value)
    return number is not None and number > 0


def record_snapshot(
    snapshot: dict[str, Any],
    retention_days: int = 30,
    connection_id: str | None = None,
) -> dict[str, Any]:
    initialize_monitoring_store()
    collected_at = datetime.now(timezone.utc).isoformat()
    metrics = _metric_values(snapshot)
    with _connect() as db:
        cursor = db.execute(
            "INSERT INTO metric_snapshots(collected_at, cluster_name, connection_id, status, metrics_json) VALUES (?, ?, ?, ?, ?)",
            (
                collected_at,
                snapshot.get("cluster_name"),
                connection_id,
                snapshot.get("status"),
                json.dumps(metrics, separators=(",", ":")),
            ),
        )
        cutoff = (datetime.now(timezone.utc) - timedelta(days=max(1, retention_days))).isoformat()
        db.execute("DELETE FROM metric_snapshots WHERE collected_at < ?", (cutoff,))
        db.execute("DELETE FROM alert_events WHERE fired_at < ?", (cutoff,))
        _evaluate_rules(db, metrics, collected_at, connection_id)
        snapshot_id = cursor.lastrowid
    return {"id": snapshot_id, "collected_at": collected_at, "metrics": metrics}


def _evaluate_rules(
    db: sqlite3.Connection,
    metrics: dict[str, float | None],
    fired_at: str,
    connection_id: str | None,
) -> None:
    rules = db.execute(
        "SELECT * FROM alert_rules WHERE enabled = 1 AND connection_id IS ?",
        (connection_id,),
    ).fetchall()
    for rule in rules:
        value = metrics.get(rule["metric"])
        if value is None:
            continue
        threshold = float(rule["threshold"])
        operator = rule["operator"]
        firing = {
            "gt": value > threshold,
            "gte": value >= threshold,
            "lt": value < threshold,
            "lte": value <= threshold,
            "eq": value == threshold,
        }[operator]
        was_firing = bool(rule["is_firing"])
        if firing and not was_firing:
            message = f'{rule["name"]}: {rule["metric"]} is {value:g} (threshold {operator} {threshold:g})'
            db.execute(
                """INSERT INTO alert_events
                   (rule_id, connection_id, fired_at, metric, observed_value, threshold, message)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (rule["id"], connection_id, fired_at, rule["metric"], value, threshold, message),
            )
        db.execute(
            "UPDATE alert_rules SET is_firing = ? WHERE id = ?",
            (int(firing), rule["id"]),
        )


def list_snapshots(limit: int = 500, connection_id: str | None = None) -> list[dict[str, Any]]:
    initialize_monitoring_store()
    bounded_limit = min(max(limit, 1), 2000)
    with _connect() as db:
        rows = db.execute(
            "SELECT id, collected_at, cluster_name, connection_id, status, metrics_json "
            "FROM metric_snapshots WHERE connection_id IS ? ORDER BY id DESC LIMIT ?",
            (connection_id, bounded_limit),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "collected_at": row["collected_at"],
            "cluster_name": row["cluster_name"],
            "connection_id": row["connection_id"],
            "status": row["status"],
            "metrics": json.loads(row["metrics_json"]),
        }
        for row in reversed(rows)
    ]


def create_alert_rule(
    name: str,
    metric: str,
    operator: str,
    threshold: float,
    connection_id: str | None = None,
) -> dict[str, Any]:
    initialize_monitoring_store()
    clean_name = name.strip()
    if not clean_name or len(clean_name) > 100:
        raise ValueError("Alert name must contain between 1 and 100 characters")
    if metric not in ALLOWED_METRICS:
        raise ValueError("Unsupported alert metric")
    if operator not in ALLOWED_OPERATORS:
        raise ValueError("Unsupported alert comparison")
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
        raise ValueError("Alert threshold must be a number")
    if not math.isfinite(float(threshold)) or threshold < 0:
        raise ValueError("Alert threshold must be a finite, non-negative number")
    if metric in {"storage_used_percent", "heap_used_percent"} and threshold > 100:
        raise ValueError("Percentage alert thresholds must be between 0 and 100")
    with _connect() as db:
        cursor = db.execute(
            "INSERT INTO alert_rules(name, metric, operator, threshold, created_at, connection_id) VALUES (?, ?, ?, ?, ?, ?)",
            (clean_name, metric, operator, float(threshold), datetime.now(timezone.utc).isoformat(), connection_id),
        )
        row = db.execute("SELECT * FROM alert_rules WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return _rule_dict(row)


def _rule_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "metric": row["metric"],
        "operator": row["operator"],
        "threshold": row["threshold"],
        "enabled": bool(row["enabled"]),
        "is_firing": bool(row["is_firing"]),
        "created_at": row["created_at"],
        "connection_id": row["connection_id"],
    }


def list_alert_rules(connection_id: str | None = None) -> list[dict[str, Any]]:
    initialize_monitoring_store()
    with _connect() as db:
        rows = db.execute("SELECT * FROM alert_rules WHERE connection_id IS ? ORDER BY id DESC", (connection_id,)).fetchall()
    return [_rule_dict(row) for row in rows]


def delete_alert_rule(rule_id: int, connection_id: str | None = None) -> bool:
    initialize_monitoring_store()
    with _connect() as db:
        db.execute("PRAGMA foreign_keys=ON")
        cursor = db.execute(
            "DELETE FROM alert_rules WHERE id = ? AND connection_id IS ?",
            (rule_id, connection_id),
        )
    return cursor.rowcount > 0


def list_alert_events(limit: int = 100, connection_id: str | None = None) -> list[dict[str, Any]]:
    initialize_monitoring_store()
    bounded_limit = min(max(limit, 1), 1000)
    with _connect() as db:
        rows = db.execute(
            """SELECT e.id, e.rule_id, r.name AS rule_name, e.fired_at,
                      e.metric, e.observed_value, e.threshold, e.message
               FROM alert_events e LEFT JOIN alert_rules r ON r.id = e.rule_id
               WHERE e.connection_id IS ?
               ORDER BY e.id DESC LIMIT ?""",
            (connection_id, bounded_limit),
        ).fetchall()
    return [dict(row) for row in rows]
