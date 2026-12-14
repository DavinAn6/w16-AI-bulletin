"""Tool 정의 자체의 계약 검사.

업무 로직이 아니라 schema·required·default·handler 연결의 모순을 잡는다.
"""

import pytest

from tools import definitions, mcp, registry

TOOLS = list(definitions.TOOLS.items())


@pytest.mark.parametrize("name,spec", TOOLS)
def test_tool_metadata_and_schema_shape(name, spec):
    schema = spec["input_schema"]

    assert name
    assert spec["description"].strip()
    assert schema["type"] == "object"
    assert isinstance(schema["properties"], dict)
    assert schema.get("additionalProperties") is False
    assert callable(spec["handler"])


@pytest.mark.parametrize("name,spec", TOOLS)
def test_required_keys_exist_in_properties(name, spec):
    schema = spec["input_schema"]
    required = set(schema.get("required", []))
    properties = set(schema["properties"])

    assert required <= properties


@pytest.mark.parametrize("name,spec", TOOLS)
def test_supported_types_and_bounds(name, spec):
    for field, field_spec in spec["input_schema"]["properties"].items():
        assert field_spec["type"] in {"string", "integer", "boolean"}, field
        if "minLength" in field_spec and "maxLength" in field_spec:
            assert field_spec["minLength"] <= field_spec["maxLength"], field
        if "minimum" in field_spec and "maximum" in field_spec:
            assert field_spec["minimum"] <= field_spec["maximum"], field


@pytest.mark.parametrize("name,spec", TOOLS)
def test_defaults_match_their_own_schema(name, spec):
    for field, field_spec in spec["input_schema"]["properties"].items():
        if "default" not in field_spec:
            continue
        value = registry._validate_value(field, field_spec, field_spec["default"])
        assert value == field_spec["default"], field


def test_list_tools_matches_definitions():
    listed = {tool["name"]: tool for tool in registry.list_tools()}

    assert set(listed) == set(definitions.TOOLS)
    for name, spec in definitions.TOOLS.items():
        assert listed[name]["description"] == spec["description"]
        assert listed[name]["inputSchema"] == spec["input_schema"]
        assert "handler" not in listed[name]


def test_mcp_tools_list_matches_registry():
    assert mcp.list_tools()["tools"] == registry.list_tools()


def test_openai_tools_format():
    tools = registry.openai_tools()
    search = next(
        tool for tool in tools if tool["function"]["name"] == "search_posts"
    )

    assert search["type"] == "function"
    assert search["function"]["description"]
    assert search["function"]["parameters"] == (
        definitions.TOOLS["search_posts"]["input_schema"]
    )


def test_tool_descriptions_disambiguate_listing_and_report():
    tools = {tool["name"]: tool for tool in registry.list_tools()}

    assert "목록" in tools["search_posts"]["description"]
    assert "days" in tools["search_posts"]["description"]
    assert "목록 검색에는 쓰지 않는다" in tools["weekly_report"]["description"]
    assert "먼저 search_posts" in tools["summarize_thread"]["description"]
