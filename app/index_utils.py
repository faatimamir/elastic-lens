"""Pure helpers for index validation and mapping inspection."""

import re
from typing import Any

INDEX_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,254}$")


def validate_index(index: str) -> str:
    """Validate a single concrete index name and block hidden/system indices."""
    if (
        not index
        or not INDEX_PATTERN.fullmatch(index)
        or index.startswith(("_", "."))
    ):
        raise ValueError("Invalid index name or system indices are not accessible")
    return index


def flatten_properties(
    properties: dict[str, Any] | None,
    prefix: str = "",
) -> list[dict[str, Any]]:
    """Flatten Elasticsearch object mappings into selectable leaf fields."""
    fields: list[dict[str, Any]] = []
    for name, details in (properties or {}).items():
        path = f"{prefix}.{name}" if prefix else name
        field_type = details.get("type", "object")

        if "properties" in details:
            fields.extend(flatten_properties(details["properties"], path))
            continue

        exact_field = path
        if field_type == "text":
            for subfield, subdetails in details.get("fields", {}).items():
                if subdetails.get("type") in {"keyword", "constant_keyword"}:
                    exact_field = f"{path}.{subfield}"
                    break

        fields.append(
            {
                "name": path,
                "type": field_type,
                "searchable": field_type not in {"object", "nested", "binary"},
                "exact_field": exact_field,
                "supports_exact": field_type != "text" or exact_field != path,
            }
        )
    return fields


def get_index_fields(es: Any, index: str) -> list[dict[str, Any]]:
    """Load and flatten the mapping for one index."""
    mapping = es.indices.get_mapping(index=index)
    index_mapping = mapping.get(index)
    if index_mapping is None and len(mapping) == 1:
        index_mapping = next(iter(mapping.values()))
    if index_mapping is None:
        raise ValueError(f"Mapping not found for index: {index}")
    properties = index_mapping.get("mappings", {}).get("properties", {})
    return flatten_properties(properties)


def source_value(source: dict[str, Any], dotted_path: str) -> Any:
    """Read a nested value from an Elasticsearch _source using dot notation."""
    value: Any = source
    for part in dotted_path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value
