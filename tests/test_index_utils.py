import pytest

from app.index_utils import flatten_properties, source_value, validate_index


def test_validate_index_accepts_concrete_names():
    assert validate_index("pakistan_cases-2025") == "pakistan_cases-2025"


@pytest.mark.parametrize("name", ["", "*", "_all", ".security", "bad/index", "two words", "UpperCase", "-invalid"])
def test_validate_index_rejects_unsafe_names(name):
    with pytest.raises(ValueError):
        validate_index(name)


def test_flatten_properties_handles_nested_and_keyword_fields():
    fields = flatten_properties(
        {
            "case": {
                "type": "object",
                "properties": {
                    "title": {
                        "type": "text",
                        "fields": {"keyword": {"type": "keyword"}},
                    },
                    "year": {"type": "integer"},
                },
            }
        }
    )

    assert [field["name"] for field in fields] == ["case.title", "case.year"]
    assert fields[0]["exact_field"] == "case.title.keyword"
    assert fields[0]["supports_exact"] is True
    assert fields[1]["searchable"] is True


def test_flatten_properties_marks_non_searchable_types():
    fields = flatten_properties(
        {
            "metadata": {"type": "object"},
            "payload": {"type": "binary"},
        }
    )

    assert [field["searchable"] for field in fields] == [False, False]


def test_source_value_reads_nested_values_and_missing_paths():
    source = {"case": {"citation": "2025 SCMR 10"}}

    assert source_value(source, "case.citation") == "2025 SCMR 10"
    assert source_value(source, "case.missing") is None
