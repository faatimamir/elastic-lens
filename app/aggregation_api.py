"""Mapping-validated Elasticsearch aggregation API."""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.elasticsearch import get_es_client
from app.index_utils import get_index_fields, validate_index

router = APIRouter(prefix="/api/indices/{index}/aggregations", tags=["aggregations"])

NUMERIC_TYPES = {
    "byte", "short", "integer", "long", "unsigned_long", "half_float",
    "float", "double", "scaled_float",
}
DATE_TYPES = {"date", "date_nanos"}
CALENDAR_INTERVALS = {"minute", "hour", "day", "week", "month", "quarter", "year"}


class AggregationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40, pattern=r"^[a-zA-Z][a-zA-Z0-9_]*$")
    type: str
    field: str = Field(min_length=1, max_length=512)
    size: int = Field(default=10, ge=1, le=50)
    interval: str = "day"


class AggregationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    aggregations: list[AggregationSpec] = Field(min_length=1, max_length=8)
    query: str = Field(default="", max_length=500)
    search_field: str = "_all"


@router.post("")
def run_aggregations(index: str, payload: AggregationPayload) -> dict[str, Any]:
    try:
        index = validate_index(index)
        fields = get_index_fields(get_es_client(), index)
        by_name = {item["name"]: item for item in fields}
        built: dict[str, Any] = {}
        for spec in payload.aggregations:
            field = by_name.get(spec.field)
            if field is None:
                raise ValueError(f"Unknown aggregation field: {spec.field}")
            if field.get("nested_path"):
                raise ValueError("Nested-field aggregations are not supported yet")
            kind = spec.type
            if kind == "terms":
                if not field.get("aggregatable"):
                    raise ValueError(f"Field '{spec.field}' does not support terms aggregation")
                if field["type"] == "text" and not field.get("supports_exact"):
                    raise ValueError(f"Field '{spec.field}' has no keyword subfield for terms aggregation")
                target = field.get("exact_field") or spec.field
                built[spec.name] = {
                    "terms": {"field": target, "size": spec.size, "order": {"_count": "desc"}}
                }
            elif kind == "stats":
                if field["type"] not in NUMERIC_TYPES:
                    raise ValueError("Stats aggregations require a numeric field")
                built[spec.name] = {"stats": {"field": spec.field}}
            elif kind == "cardinality":
                if not field.get("aggregatable"):
                    raise ValueError(f"Field '{spec.field}' does not support cardinality aggregation")
                if field["type"] == "text" and not field.get("supports_exact"):
                    raise ValueError(f"Field '{spec.field}' has no keyword subfield for cardinality")
                built[spec.name] = {"cardinality": {"field": field.get("exact_field") or spec.field}}
            elif kind == "date_histogram":
                if field["type"] not in DATE_TYPES:
                    raise ValueError("Date histogram requires a date or date_nanos field")
                if spec.interval not in CALENDAR_INTERVALS:
                    raise ValueError("Unsupported calendar interval")
                built[spec.name] = {
                    "date_histogram": {
                        "field": spec.field,
                        "calendar_interval": spec.interval,
                        "min_doc_count": 0,
                    }
                }
            else:
                raise ValueError(f"Unsupported aggregation type: {kind}")

        query: dict[str, Any] = {"match_all": {}}
        search_text = payload.query.strip()
        if search_text:
            search_field = payload.search_field.strip() or "_all"
            if search_field != "_all" and (
                search_field not in by_name or not by_name[search_field].get("searchable")
            ):
                raise ValueError("Unknown or unsupported search field")
            query = {
                "simple_query_string": {
                    "query": search_text,
                    "fields": ["*"] if search_field == "_all" else [search_field],
                    "default_operator": "and",
                }
            }
        result = get_es_client().search(
            index=index,
            query=query,
            size=0,
            track_total_hits=True,
            aggregations=built,
        )
        return {
            "index": index,
            "total": result.get("hits", {}).get("total", {}).get("value", 0),
            "aggregations": result.get("aggregations", {}),
        }
    except Exception as error:
        from app.main import to_http_exception
        raise to_http_exception(error) from error
