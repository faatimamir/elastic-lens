"""FastAPI application for exploring and managing Elasticsearch indices."""

from contextlib import asynccontextmanager
import logging
import json
from pathlib import Path
from typing import Any

from elasticsearch.exceptions import (
    ApiError,
    AuthenticationException,
    AuthorizationException,
    BadRequestError,
    NotFoundError,
    TransportError,
)
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field

from app.elasticsearch import close_es_client, get_es_client, reset_current_connection, set_current_connection
from app.index_utils import TEXT_TYPES, get_index_fields, source_value, validate_index

logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parent.parent


class DocumentPayload(BaseModel):
    """Validated document body used by create and replace operations."""

    model_config = ConfigDict(extra="forbid")

    id: str | None = None
    document: dict[str, Any] = Field(
        description="The complete Elasticsearch document _source object."
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    close_es_client()


app = FastAPI(
    title="Elastic Lens API",
    description="A small API and browser UI for inspecting Elasticsearch indices.",
    version="2.0.0",
    lifespan=lifespan,
)
app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static",
)
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    # Keep the {"error": ...} shape consumed by the existing browser UI.
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": "Invalid request", "details": jsonable_encoder(exc.errors())},
    )


def to_http_exception(error: Exception) -> HTTPException:
    """Translate service and Elasticsearch errors into useful API responses."""
    if isinstance(error, HTTPException):
        return error
    if isinstance(error, ValueError):
        return HTTPException(status_code=400, detail=str(error))
    if isinstance(error, NotFoundError):
        return HTTPException(status_code=404, detail="Document or resource not found")
    if isinstance(error, BadRequestError):
        return HTTPException(status_code=400, detail=str(error))
    if isinstance(error, AuthenticationException):
        return HTTPException(status_code=401, detail="Elasticsearch authentication failed")
    if isinstance(error, AuthorizationException):
        return HTTPException(status_code=403, detail="Elasticsearch access was denied")
    if isinstance(error, (ApiError, TransportError)):
        logger.warning("Elasticsearch request failed: %s", error)
        return HTTPException(
            status_code=503,
            detail="Elasticsearch request failed. Check the connection and server logs.",
        )
    logger.exception("Unexpected API error", exc_info=error)
    return HTTPException(status_code=500, detail="An unexpected server error occurred")


def build_field_filter(field_info: dict[str, Any], operator: str, raw_value: Any) -> dict[str, Any]:
    """Build a mapping-aware Elasticsearch filter for one field."""
    field_name = field_info["name"]
    exact_field = field_info.get("exact_field") or field_name
    nested_path = field_info.get("nested_path")
    field_type = field_info.get("type", "")
    allowed = {"eq", "contains", "phrase", "gt", "gte", "lt", "lte", "exists", "missing"}
    if operator not in allowed:
        raise ValueError(f"Unsupported filter operator: {operator}")

    if operator in {"exists", "missing"}:
        clause = {"exists": {"field": field_name}}
        if operator == "missing":
            clause = {"bool": {"must_not": [clause]}}
    elif operator == "eq":
        target = exact_field if field_info.get("supports_exact") else field_name
        if field_type == "text" and not field_info.get("supports_exact"):
            raise ValueError(f"Field '{field_name}' has no keyword subfield for exact matching")
        clause = {"term": {target: raw_value}}
    elif operator in {"contains", "phrase"}:
        if field_type not in TEXT_TYPES:
            raise ValueError(f"'{operator}' is only available for text fields")
        clause = {"match_phrase" if operator == "phrase" else "match": {field_name: raw_value}}
    else:
        if field_type not in {"byte", "short", "integer", "long", "unsigned_long", "half_float", "float", "double", "scaled_float", "date", "date_nanos"}:
            raise ValueError(f"Range filters are not supported for {field_type or 'this'} fields")
        clause = {"range": {field_name: {operator: raw_value}}}

    if nested_path:
        return {"nested": {"path": nested_path, "query": clause}}
    return clause



def mapping_has_vector_fields(mapping: dict[str, Any]) -> bool:
    """Return whether an index mapping declares a supported vector field."""
    vector_types = {"dense_vector", "sparse_vector", "knn_vector"}

    def contains_vector(properties: dict[str, Any]) -> bool:
        for details in properties.values():
            if not isinstance(details, dict):
                continue
            if details.get("type") in vector_types:
                return True
            if contains_vector(details.get("properties", {})):
                return True
            if contains_vector(details.get("fields", {})):
                return True
        return False

    return contains_vector(mapping.get("mappings", {}).get("properties", {}))


def fields_for(index: str) -> list[dict[str, Any]]:
    return get_index_fields(get_es_client(), validate_index(index))


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={},
    )


@app.get("/api/health")
def health() -> JSONResponse:
    try:
        info = get_es_client().info()
        return JSONResponse(
            {
                "connected": True,
                "cluster": info.get("cluster_name"),
                "version": info.get("version", {}).get("number"),
            }
        )
    except Exception as error:
        logger.warning("Elasticsearch health check failed: %s", error)
        return JSONResponse(
            status_code=503,
            content={"connected": False, "error": str(error)},
        )


@app.get("/api/overview")
def cluster_overview() -> dict[str, Any]:
    """Return live cluster health, shard, resource, and index performance metrics."""
    try:
        es = get_es_client()
        health = es.cluster.health()
        response = es.cat.indices(index="*,-.*", format="json", h="index,docs.count,store.size,health,status")
        rows = list(getattr(response, "body", response))
        rows.sort(key=lambda row: row.get("index", "").lower())

        stats = es.indices.stats(index="*,-.*", metric="store,indexing,search,docs")
        total_stats = stats.get("_all", {}).get("total", {})
        total_bytes = int(total_stats.get("store", {}).get("size_in_bytes", 0))
        per_index_stats = stats.get("indices", {})

        shard_counts = {"active": 0, "relocating": 0, "initializing": 0, "unassigned": 0}
        index_shards: dict[str, dict[str, int]] = {}
        try:
            shard_response = es.cat.shards(index="*,-.*", format="json", h="index,prirep,state")
            for shard in list(getattr(shard_response, "body", shard_response)):
                name = shard.get("index")
                state_name = str(shard.get("state", "")).lower()
                if state_name == "started":
                    state_name = "active"
                if state_name in shard_counts:
                    shard_counts[state_name] += 1
                if name:
                    counts = index_shards.setdefault(name, {"total": 0, "primary": 0})
                    counts["total"] += 1
                    if str(shard.get("prirep", "")).lower() == "p":
                        counts["primary"] += 1
        except Exception:
            logger.info("Could not retrieve shard allocation details")

        cluster_stats = {}
        try:
            cluster_stats = es.cluster.stats()
        except Exception:
            logger.info("Could not retrieve cluster resource statistics")
        nodes = cluster_stats.get("nodes", {})
        fs_total = nodes.get("fs", {}).get("total", {})
        heap = nodes.get("jvm", {}).get("mem", {})

        indices = []
        total_docs = 0
        total_indexing = 0
        total_searches = 0
        total_query_time_ms = 0
        for row in rows:
            docs = int(row.get("docs.count") or 0)
            total_docs += docs
            index_name = row.get("index")
            item_stats = per_index_stats.get(index_name, {}).get("total", {})
            indexing = item_stats.get("indexing", {}).get("index_total", 0)
            indexing_ms = item_stats.get("indexing", {}).get("index_time_in_millis", 0)
            search = item_stats.get("search", {})
            query_total = search.get("query_total", 0)
            query_time = search.get("query_time_in_millis", 0)
            total_indexing += indexing
            total_searches += query_total
            total_query_time_ms += query_time
            try:
                mapping_response = es.indices.get_mapping(index=index_name)
                index_mapping = mapping_response.get(index_name)
                if index_mapping is None and len(mapping_response) == 1:
                    index_mapping = next(iter(mapping_response.values()))
                has_vector = mapping_has_vector_fields(index_mapping) if index_mapping is not None else None
            except Exception:
                logger.info("Could not inspect vector mapping for index %s", index_name)
                has_vector = None
            shard_info = index_shards.get(index_name, {})
            indices.append({
                "name": index_name,
                "documents": docs,
                "size": row.get("store.size") or "0b",
                "health": row.get("health", "unknown"),
                "status": row.get("status", "unknown"),
                "has_vector": has_vector,
                "shards": shard_info.get("total"),
                "primary_shards": shard_info.get("primary"),
                "indexing_total": indexing,
                "indexing_time_ms": indexing_ms,
                "search_total": query_total,
                "search_time_ms": query_time,
                "avg_query_ms": round(query_time / query_total, 2) if query_total else None,
            })

        return {
            "cluster_name": health.get("cluster_name"),
            "status": health.get("status", "unknown"),
            "number_of_nodes": health.get("number_of_nodes", 0),
            "number_of_data_nodes": health.get("number_of_data_nodes", 0),
            "active_shards": health.get("active_shards", 0),
            "active_primary_shards": health.get("active_primary_shards", 0),
            "relocating_shards": health.get("relocating_shards", shard_counts["relocating"]),
            "initializing_shards": health.get("initializing_shards", shard_counts["initializing"]),
            "unassigned_shards": health.get("unassigned_shards", shard_counts["unassigned"]),
            "shard_counts": shard_counts,
            "indices_count": len(indices),
            "documents_count": total_docs,
            "store_bytes": total_bytes,
            "storage_available_bytes": fs_total.get("available_in_bytes"),
            "storage_total_bytes": fs_total.get("total_in_bytes"),
            "heap_used_bytes": heap.get("heap_used_in_bytes"),
            "heap_max_bytes": heap.get("heap_max_in_bytes"),
            "indexing_total": total_indexing,
            "search_total": total_searches,
            "avg_query_ms": round(total_query_time_ms / total_searches, 2) if total_searches else None,
            "indices": indices,
        }
    except Exception as error:
        raise to_http_exception(error) from error


@app.get("/api/indices")
def list_indices() -> list[dict[str, Any]]:
    try:
        response = get_es_client().cat.indices(
            index="*,-.*",
            format="json",
            h="index,docs.count,store.size,health,status",
        )
        rows = list(getattr(response, "body", response))
        rows.sort(key=lambda row: row["index"].lower())
        return rows
    except Exception as error:
        raise to_http_exception(error) from error


@app.delete("/api/indices/{index}")
def delete_index(index: str) -> dict[str, Any]:
    """Permanently delete one validated, non-system Elasticsearch index."""
    try:
        index = validate_index(index)
        get_es_client().indices.delete(index=index)
        return {"deleted": True, "index": index}
    except Exception as error:
        raise to_http_exception(error) from error


@app.get("/api/indices/{index}/fields")
def list_fields(index: str) -> list[dict[str, Any]]:
    try:
        return fields_for(index)
    except Exception as error:
        raise to_http_exception(error) from error


@app.get("/api/indices/{index}/field-values")
def list_field_values(
    index: str,
    field: str = Query(..., min_length=1),
    q: str = "",
) -> list[str]:
    try:
        index = validate_index(index)
        field_name = field.strip()
        prefix = q.strip()
        field_info = next(
            (item for item in fields_for(index) if item["name"] == field_name),
            None,
        )
        if not field_info or not field_info["searchable"]:
            raise ValueError("Select a searchable field")

        es = get_es_client()
        query: dict[str, Any] = (
            {"match_all": {}}
            if not prefix
            else {"match_phrase_prefix": {field_name: {"query": prefix}}}
        )

        if field_info["supports_exact"]:
            result = es.search(
                index=index,
                query=query,
                size=0,
                aggregations={
                    "values": {
                        "terms": {
                            "field": field_info["exact_field"],
                            "size": 30,
                            "order": {"_count": "desc"},
                        }
                    }
                },
            )
            return [
                str(bucket["key"])
                for bucket in result["aggregations"]["values"]["buckets"]
            ]

        result = es.search(
            index=index,
            query=query,
            size=100,
            source=[field_name],
        )
        values: list[str] = []
        for hit in result["hits"]["hits"]:
            value = source_value(hit.get("_source", {}), field_name)
            candidates = value if isinstance(value, list) else [value]
            for candidate in candidates:
                if candidate is not None and str(candidate) not in values:
                    values.append(str(candidate))
        return values[:30]
    except Exception as error:
        raise to_http_exception(error) from error


@app.get("/api/indices/{index}/documents")
def list_documents(
    index: str,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    q: str = "",
    field: str = "_all",
    exact: bool = False,
    sort_field: str = "",
    sort_order: str = "asc",
    act_title: str = "",
    section_number: str = "",
    filters: str = "",
    filter_logic: str = "and",
) -> dict[str, Any]:
    try:
        index = validate_index(index)
        query_text = q.strip()
        field = field.strip() or "_all"
        sort_field = sort_field.strip()
        all_fields: list[dict[str, Any]] | None = None

        def find_field(name: str) -> dict[str, Any] | None:
            nonlocal all_fields
            if all_fields is None:
                all_fields = fields_for(index)
            return next((item for item in all_fields if item["name"] == name), None)

        body: dict[str, Any] = {"match_all": {}}
        if query_text:
            if field != "_all" and exact:
                field_info = find_field(field)
                if not field_info:
                    raise ValueError("Unknown search field")
                body = (
                    {"term": {field_info["exact_field"]: query_text}}
                    if field_info["supports_exact"]
                    else {"match_phrase": {field: query_text}}
                )
            else:
                if field != "_all" and not find_field(field):
                    raise ValueError("Unknown search field")
                body = {
                    "simple_query_string": {
                        "query": query_text,
                        "fields": ["*"] if field == "_all" else [field],
                        "default_operator": "and",
                    }
                }

        navigator_filters: list[dict[str, Any]] = []
        for parameter, candidate_names in (
            (act_title.strip(), ("act_title", "canonical_act_name", "canonical_title")),
            (section_number.strip(), ("section_number", "section", "section_no")),
        ):
            if not parameter:
                continue
            if all_fields is None:
                all_fields = fields_for(index)
            matching_fields = [
                item
                for name in candidate_names
                for item in all_fields
                if item["name"] == name
            ]
            if not matching_fields:
                raise ValueError("This index does not contain the requested legal navigator field")

            alternatives: list[dict[str, Any]] = []
            for field_info in matching_fields:
                if field_info["supports_exact"]:
                    alternatives.append(
                        {"term": {field_info["exact_field"]: parameter}}
                    )
                else:
                    alternatives.append(
                        {"match_phrase": {field_info["name"]: parameter}}
                    )
            navigator_filters.append(
                {"bool": {"should": alternatives, "minimum_should_match": 1}}
            )

        if navigator_filters:
            body = {"bool": {"must": [body], "filter": navigator_filters}}

        if filters.strip():
            try:
                filter_items = json.loads(filters)
            except json.JSONDecodeError as error:
                raise ValueError("Filters must be valid JSON") from error
            if not isinstance(filter_items, list) or len(filter_items) > 20:
                raise ValueError("Provide between 1 and 20 filter rules")
            clauses: list[dict[str, Any]] = []
            for item in filter_items:
                if not isinstance(item, dict):
                    raise ValueError("Each filter must be an object")
                field_info = find_field(str(item.get("field", "")))
                if not field_info or not field_info.get("searchable"):
                    raise ValueError(f"Unknown or unsupported filter field: {item.get('field', '')}")
                operator = str(item.get("operator", "eq"))
                raw_value = item.get("value")
                if operator not in {"exists", "missing"} and (raw_value is None or raw_value == ""):
                    raise ValueError(f"A value is required for '{operator}'")
                clauses.append(build_field_filter(field_info, operator, raw_value))
            if clauses:
                if filter_logic.lower() == "or":
                    body = {"bool": {"must": [body], "filter": [{"bool": {"should": clauses, "minimum_should_match": 1}}]}}
                else:
                    body = {"bool": {"must": [body], "filter": clauses}}


        search_options: dict[str, Any] = {
            "index": index,
            "query": body,
            "from_": (page - 1) * size,
            "size": size,
            "track_total_hits": True,
        }
        if sort_field:
            field_info = find_field(sort_field)
            if not field_info:
                raise ValueError("Unknown sort field")
            if field_info["type"] == "text" and not field_info["supports_exact"]:
                raise ValueError(
                    "This text field is not sortable because it has no keyword subfield"
                )
            direction = sort_order.lower()
            if direction not in {"asc", "desc"}:
                direction = "asc"
            sort_options: dict[str, Any] = {"order": direction, "missing": "_last"}
            if field_info.get("nested_path"):
                sort_options["nested"] = {"path": field_info["nested_path"]}
            search_options["sort"] = [{field_info["exact_field"]: sort_options}]

        result = get_es_client().search(**search_options)
        hits = [
            {
                "_id": hit["_id"],
                "_source": hit.get("_source", {}),
                "_score": hit.get("_score"),
            }
            for hit in result["hits"]["hits"]
        ]
        return {
            "documents": hits,
            "total": result["hits"]["total"]["value"],
            "page": page,
            "size": size,
        }
    except Exception as error:
        raise to_http_exception(error) from error


@app.post("/api/indices/{index}/documents", status_code=201)
def create_document(index: str, payload: DocumentPayload) -> dict[str, Any]:
    try:
        index = validate_index(index)
        document_id = payload.id.strip() if payload.id else None
        result = get_es_client().index(
            index=index,
            id=document_id,
            document=payload.document,
            refresh="wait_for",
        )
        return {"_id": result["_id"], "result": result["result"]}
    except Exception as error:
        raise to_http_exception(error) from error


@app.put("/api/indices/{index}/documents/{document_id:path}")
def update_document(
    index: str,
    document_id: str,
    payload: DocumentPayload,
) -> dict[str, Any]:
    try:
        index = validate_index(index)
        if not document_id:
            raise ValueError("Document ID is required")
        result = get_es_client().index(
            index=index,
            id=document_id,
            document=payload.document,
            refresh="wait_for",
        )
        return {"_id": result["_id"], "result": result["result"]}
    except Exception as error:
        raise to_http_exception(error) from error


@app.delete("/api/indices/{index}/documents/{document_id:path}")
def delete_document(index: str, document_id: str) -> dict[str, Any]:
    try:
        index = validate_index(index)
        if not document_id:
            raise ValueError("Document ID is required")
        result = get_es_client().delete(
            index=index,
            id=document_id,
            refresh="wait_for",
        )
        return {"_id": result["_id"], "result": result["result"]}
    except Exception as error:
        raise to_http_exception(error) from error


from app.monitoring_api import router as monitoring_router

app.include_router(monitoring_router)


@app.middleware("http")
async def select_cluster_connection(request: Request, call_next):
    """Select a saved Elasticsearch connection for this request only."""
    connection_id = request.headers.get("x-elastic-lens-connection") or None
    token = set_current_connection(connection_id)
    try:
        return await call_next(request)
    finally:
        reset_current_connection(token)


from app.connections_api import router as connections_router

app.include_router(connections_router)

from app.aggregation_api import router as aggregation_router
from app.document_api import router as document_router

app.include_router(aggregation_router)
app.include_router(document_router)
