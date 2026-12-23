"""Bulk document operations and exports."""

import csv
import io
import json
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from app.elasticsearch import get_es_client
from app.index_utils import validate_index

router = APIRouter(prefix="/api/indices/{index}", tags=["documents"])


class DocumentIdsPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1, max_length=500)


def _documents(index: str, ids: list[str]) -> list[dict[str, Any]]:
    index = validate_index(index)
    unique_ids = list(dict.fromkeys(item.strip() for item in ids if item.strip()))
    if not unique_ids:
        raise ValueError("Provide at least one document ID")
    if len(unique_ids) > 500:
        raise ValueError("Export is limited to 500 documents per request")
    result = get_es_client().mget(index=index, ids=unique_ids)
    return [
        {"_id": item["_id"], "_source": item.get("_source", {})}
        for item in result.get("docs", [])
        if item.get("found")
    ]


@router.post("/bulk-documents/delete")
def bulk_delete_documents(index: str, payload: DocumentIdsPayload) -> dict[str, Any]:
    try:
        index = validate_index(index)
        ids = list(dict.fromkeys(item.strip() for item in payload.ids if item.strip()))
        if not ids:
            raise ValueError("Provide at least one document ID")
        operations = [{"delete": {"_index": index, "_id": document_id}} for document_id in ids]
        result = get_es_client().bulk(operations=operations, refresh="wait_for")
        errors = [
            {
                "id": item.get("delete", {}).get("_id"),
                "status": item.get("delete", {}).get("status"),
                "error": item.get("delete", {}).get("error"),
            }
            for item in result.get("items", [])
            if item.get("delete", {}).get("error")
        ]
        return {
            "requested": len(ids),
            "deleted": int(result.get("deleted", 0)),
            "errors": errors,
        }
    except Exception as error:
        from app.main import to_http_exception
        raise to_http_exception(error) from error


@router.post("/export-documents")
def export_documents(
    index: str,
    payload: DocumentIdsPayload,
    format: str = "json",
) -> Response:
    try:
        documents = _documents(index, payload.ids)
        if format == "json":
            content = json.dumps(documents, ensure_ascii=False, indent=2)
            return Response(
                content=content,
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{index}-documents.json"'},
            )
        if format != "csv":
            raise ValueError("Export format must be json or csv")
        field_names = sorted(
            {key for doc in documents for key in doc["_source"].keys() if key != "_id"}
        )
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=["_id", *field_names], extrasaction="ignore")
        writer.writeheader()
        for doc in documents:
            row = {"_id": doc["_id"]}
            for field in field_names:
                value = doc["_source"].get(field)
                cell = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                if isinstance(cell, str) and cell.startswith(("=", "+", "-", "@", "\\t", "\\r")):
                    cell = "'" + cell
                row[field] = cell
            writer.writerow(row)
        return Response(
            content=output.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{index}-documents.csv"'},
        )
    except Exception as error:
        from app.main import to_http_exception
        raise to_http_exception(error) from error
