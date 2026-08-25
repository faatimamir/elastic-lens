import json
import os
import re
from functools import lru_cache

from dotenv import load_dotenv
from elasticsearch import Elasticsearch, NotFoundError
from flask import Flask, jsonify, render_template, request

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "development-only")

INDEX_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]+$")


@lru_cache(maxsize=1)
def es_client():
    # Support both this app's names and the names used by the main AI Attorney app.
    url = (
        os.getenv("ELASTICSEARCH_URL")
        or os.getenv("ELASTICSEARCH_NODE")
        or "http://localhost:9200"
    )
    api_key = os.getenv("ELASTICSEARCH_API_KEY")
    username = os.getenv("ELASTICSEARCH_USERNAME") or os.getenv("ELASTICSEARCH_USER")
    password = os.getenv("ELASTICSEARCH_PASSWORD")
    options = {"request_timeout": 30}
    if api_key:
        options["api_key"] = api_key
    elif username:
        options["basic_auth"] = (username, password or "")
    return Elasticsearch(url, **options)


def valid_index(index):
    if not index or not INDEX_PATTERN.fullmatch(index) or index.startswith("_"):
        raise ValueError("Invalid index name")
    return index


def flatten_properties(properties, prefix=""):
    fields = []
    for name, details in properties.items():
        path = f"{prefix}.{name}" if prefix else name
        field_type = details.get("type", "object")
        if "properties" in details:
            fields.extend(flatten_properties(details["properties"], path))
        else:
            exact_field = path
            if field_type == "text":
                for subfield, subdetails in details.get("fields", {}).items():
                    if subdetails.get("type") in {"keyword", "constant_keyword"}:
                        exact_field = f"{path}.{subfield}"
                        break
            fields.append({
                "name": path,
                "type": field_type,
                "searchable": field_type not in {"object", "nested", "binary"},
                "exact_field": exact_field,
                "supports_exact": field_type != "text" or exact_field != path,
            })
    return fields


def get_fields(index):
    mapping = es_client().indices.get_mapping(index=index)
    properties = mapping[index].get("mappings", {}).get("properties", {})
    return flatten_properties(properties)


def source_value(source, dotted_path):
    value = source
    for part in dotted_path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def error_response(error, status=400):
    message = getattr(error, "message", None) or str(error)
    return jsonify({"error": message}), status


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/health")
def health():
    try:
        info = es_client().info()
        return jsonify({"connected": True, "cluster": info.get("cluster_name"), "version": info.get("version", {}).get("number")})
    except Exception as error:
        return jsonify({"connected": False, "error": str(error)}), 503


@app.get("/api/indices")
def indices():
    try:
        response = es_client().cat.indices(
            index="*,-.*",
            format="json",
            h="index,docs.count,store.size,health,status",
        )
        # Elasticsearch client 9.x returns a ListApiResponse wrapper. Flask's
        # JSON provider needs the plain list stored in its `body` attribute.
        rows = response.body
        rows.sort(key=lambda row: row["index"].lower())
        return jsonify(rows)
    except Exception as error:
        return error_response(error, 503)


@app.get("/api/indices/<index>/fields")
def fields(index):
    try:
        index = valid_index(index)
        return jsonify(get_fields(index))
    except Exception as error:
        return error_response(error)


@app.get("/api/indices/<index>/field-values")
def field_values(index):
    try:
        index = valid_index(index)
        field_name = request.args.get("field", "").strip()
        prefix = request.args.get("q", "").strip()
        field = next((item for item in get_fields(index) if item["name"] == field_name), None)
        if not field or not field["searchable"]:
            raise ValueError("Select a searchable field")

        if field["supports_exact"]:
            terms = {"field": field["exact_field"], "size": 30, "order": {"_count": "desc"}}
            query = ({"match_all": {}} if not prefix
                     else {"match_phrase_prefix": {field_name: {"query": prefix}}})
            result = es_client().search(
                index=index,
                query=query,
                size=0,
                aggregations={"values": {"terms": terms}},
            )
            values = [bucket["key"] for bucket in result["aggregations"]["values"]["buckets"]]
        else:
            query = {"match_all": {}} if not prefix else {"match_phrase_prefix": {field_name: {"query": prefix}}}
            result = es_client().search(index=index, query=query, size=100, source=[field_name])
            values = []
            for hit in result["hits"]["hits"]:
                value = source_value(hit.get("_source", {}), field_name)
                for candidate in value if isinstance(value, list) else [value]:
                    if candidate is not None and str(candidate) not in values:
                        values.append(str(candidate))
            values = values[:30]
        return jsonify(values)
    except Exception as error:
        return error_response(error)


@app.get("/api/indices/<index>/documents")
def documents(index):
    try:
        index = valid_index(index)
        page = max(int(request.args.get("page", 1)), 1)
        size = min(max(int(request.args.get("size", 10)), 1), 100)
        query_text = request.args.get("q", "").strip()
        field = request.args.get("field", "_all")
        exact = request.args.get("exact", "false").lower() == "true"
        sort_field = request.args.get("sort_field", "").strip()
        sort_order = request.args.get("sort_order", "asc").lower()
        sort = None
        if sort_field:
            field_info = next((item for item in get_fields(index) if item["name"] == sort_field), None)
            if not field_info:
                raise ValueError("Unknown sort field")
            if field_info["type"] == "text" and not field_info["supports_exact"]:
                raise ValueError("This text field is not sortable because it has no keyword subfield")
            sort_order = sort_order if sort_order in {"asc", "desc"} else "asc"
            sort = [{field_info["exact_field"]: {"order": sort_order, "missing": "_last"}}]
        body = {"match_all": {}}
        if query_text:
            if field != "_all" and exact:
                field_info = next((item for item in get_fields(index) if item["name"] == field), None)
                if not field_info:
                    raise ValueError("Unknown search field")
                body = ({"term": {field_info["exact_field"]: query_text}}
                        if field_info["supports_exact"]
                        else {"match_phrase": {field: query_text}})
            else:
                body = {"simple_query_string": {"query": query_text, "fields": ["*"] if field == "_all" else [field], "default_operator": "and"}}

        # Optional legal navigator: combine an exact Act title and section.
        navigator_filters = []
        available_fields = None
        for parameter, candidate_names in (
            ("act_title", ("act_title", "canonical_act_name", "canonical_title")),
            ("section_number", ("section_number", "section", "section_no")),
        ):
            value = request.args.get(parameter, "").strip()
            if not value:
                continue
            if available_fields is None:
                available_fields = get_fields(index)
            matching_fields = [
                item for name in candidate_names for item in available_fields
                if item["name"] == name
            ]
            if not matching_fields:
                raise ValueError(f"This index has no {parameter.replace('_', ' ')} field")
            alternatives = []
            for field_info in matching_fields:
                if field_info["supports_exact"]:
                    alternatives.append({"term": {field_info["exact_field"]: value}})
                else:
                    alternatives.append({"match_phrase": {field_info["name"]: value}})
            navigator_filters.append({
                "bool": {"should": alternatives, "minimum_should_match": 1}
            })
        if navigator_filters:
            body = {"bool": {"must": [body], "filter": navigator_filters}}
        search_options = {
            "index": index,
            "query": body,
            "from_": (page - 1) * size,
            "size": size,
            "track_total_hits": True,
        }
        if sort:
            search_options["sort"] = sort
        result = es_client().search(**search_options)
        hits = [{"_id": hit["_id"], "_source": hit.get("_source", {}), "_score": hit.get("_score")} for hit in result["hits"]["hits"]]
        return jsonify({"documents": hits, "total": result["hits"]["total"]["value"], "page": page, "size": size})
    except Exception as error:
        return error_response(error)


@app.post("/api/indices/<index>/documents")
def create_document(index):
    try:
        index = valid_index(index)
        payload = request.get_json(force=True)
        source = payload.get("document")
        document_id = str(payload.get("id", "")).strip() or None
        if not isinstance(source, dict):
            raise ValueError("document must be a JSON object")
        result = es_client().index(index=index, id=document_id, document=source, refresh="wait_for")
        return jsonify({"_id": result["_id"], "result": result["result"]}), 201
    except Exception as error:
        return error_response(error)


@app.put("/api/indices/<index>/documents/<path:document_id>")
def update_document(index, document_id):
    try:
        index = valid_index(index)
        source = request.get_json(force=True).get("document")
        if not isinstance(source, dict):
            raise ValueError("document must be a JSON object")
        result = es_client().index(index=index, id=document_id, document=source, refresh="wait_for")
        return jsonify({"_id": result["_id"], "result": result["result"]})
    except Exception as error:
        return error_response(error)


@app.delete("/api/indices/<index>/documents/<path:document_id>")
def delete_document(index, document_id):
    try:
        index = valid_index(index)
        result = es_client().delete(index=index, id=document_id, refresh="wait_for")
        return jsonify({"_id": result["_id"], "result": result["result"]})
    except NotFoundError:
        return jsonify({"error": "Document not found"}), 404
    except Exception as error:
        return error_response(error)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
