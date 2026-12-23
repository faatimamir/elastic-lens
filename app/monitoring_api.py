"""API routes for persisted monitoring history and alert rules."""

from typing import Any
import os

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app import monitoring
from app.elasticsearch import current_connection_id

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


class AlertRulePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    metric: str
    operator: str
    threshold: float


@router.get("/history")
def monitoring_history(limit: int = Query(500, ge=1, le=2000)) -> list[dict[str, Any]]:
    return monitoring.list_snapshots(limit, current_connection_id())


@router.post("/collect")
def collect_monitoring_snapshot() -> dict[str, Any]:
    """Collect and persist a snapshot immediately."""
    from app.main import cluster_overview

    try:
        return monitoring.record_snapshot(
            cluster_overview(),
            retention_days=max(1, int(os.getenv("ELASTIC_LENS_MONITOR_RETENTION_DAYS", "30"))),
            connection_id=current_connection_id(),
        )
    except Exception as error:
        if isinstance(error, HTTPException):
            raise error
        raise HTTPException(status_code=500, detail="Could not collect monitoring metrics") from error


@router.get("/alerts")
def alert_rules() -> list[dict[str, Any]]:
    return monitoring.list_alert_rules(current_connection_id())


@router.post("/alerts", status_code=201)
def add_alert_rule(payload: AlertRulePayload) -> dict[str, Any]:
    try:
        return monitoring.create_alert_rule(
            payload.name,
            payload.metric,
            payload.operator,
            payload.threshold,
            current_connection_id(),
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.delete("/alerts/{rule_id}")
def remove_alert_rule(rule_id: int) -> dict[str, Any]:
    if rule_id < 1 or not monitoring.delete_alert_rule(rule_id, current_connection_id()):
        raise HTTPException(status_code=404, detail="Alert rule not found")
    return {"deleted": True, "id": rule_id}


@router.get("/events")
def alert_events(limit: int = Query(100, ge=1, le=1000)) -> list[dict[str, Any]]:
    return monitoring.list_alert_events(limit, current_connection_id())
