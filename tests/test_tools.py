"""Unit tests for tools.registry and tools.handlers."""

import pytest
from tools.registry import get_tool_schema, TOOLS
from tools.handlers import readability_score, jargon_lookup


def test_tool_schemas():
    schema = get_tool_schema("jargon_lookup")
    assert schema["type"] == "object"
    assert "term" in schema["properties"]

    with pytest.raises(ValueError):
        get_tool_schema("non_existent_tool")


def test_tools_dictionary_mapping():
    assert "jargon_lookup" in TOOLS
    assert "generate_analogy" in TOOLS
    assert "readability_score" in TOOLS
    assert callable(TOOLS["readability_score"]["handler"])


def test_readability_score_pure_python():
    simple_text = "The cat sat on the mat."
    score = readability_score(simple_text)
    assert isinstance(score, float)
    assert score < 5.0

    complex_text = "Synchronous execution protocols maintain deterministic consensus via distributed fault tolerance."
    complex_score = readability_score(complex_text)
    assert complex_score > score


def test_jargon_lookup_seed_dict_deterministic():
    definition = jargon_lookup("API")
    assert "digital messenger" in definition.lower() or "application programming interface" in definition.lower()
