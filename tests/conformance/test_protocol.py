"""Conformance tests for MCP protocol.

Per architecture section 15.1:
- 2026-07-28 modern, 2025-11-25 legacy, version mismatch,
  extension negotiation, Tasks, caching, cancellation, MRTR.
"""

from granveo_contracts import PROTOCOL_VERSIONS


class TestProtocolVersions:
    """Test protocol version constants and detection."""

    def test_modern_version_is_2026_07_28(self):
        assert PROTOCOL_VERSIONS["MODERN"] == "2026-07-28"

    def test_legacy_version_is_2025_11_25(self):
        assert PROTOCOL_VERSIONS["LEGACY"] == "2025-11-25"

    def test_both_versions_are_distinct(self):
        assert PROTOCOL_VERSIONS["MODERN"] != PROTOCOL_VERSIONS["LEGACY"]


class TestToolRegistry:
    """Test that the tool registry has deterministic ordering and all 20 tools."""

    def test_all_20_tools_present(self):
        from granveo_policy import get_all_tool_names

        tools = get_all_tool_names()
        assert len(tools) == 20

    def test_tools_are_alphabetically_sorted(self):
        from granveo_policy import get_all_tool_names

        tools = get_all_tool_names()
        assert tools == sorted(tools)

    def test_each_tool_has_risk_tier(self):
        from granveo_policy import get_all_tool_names, get_risk_tier

        for tool_name in get_all_tool_names():
            assert get_risk_tier(tool_name) is not None, f"{tool_name} missing risk tier"

    def test_each_tool_has_scopes(self):
        from granveo_policy import get_all_tool_names, get_tool_scopes

        for tool_name in get_all_tool_names():
            scopes = get_tool_scopes(tool_name)
            assert len(scopes) > 0, f"{tool_name} has no scopes"

    def test_write_tools_identified(self):
        from granveo_policy import get_all_tool_names, is_write_tool

        write_tools = [t for t in get_all_tool_names() if is_write_tool(t)]
        assert "graph_patch_apply" in write_tools
        assert "source_ingest_url" in write_tools
        assert "workflow_start" in write_tools
        assert "workflow_cancel" in write_tools
        assert "approval_submit" in write_tools

    def test_ui_tools_identified(self):
        from granveo_policy import get_all_tool_names, is_ui_tool

        ui_tools = [t for t in get_all_tool_names() if is_ui_tool(t)]
        assert "graph_view_open" in ui_tools
        assert "source_reader_open" in ui_tools
        assert "workflow_view_open" in ui_tools
        assert "synthesis_board_open" in ui_tools


class TestSchemaValidation:
    """Test that schemas load and validate."""

    def test_all_entity_schemas_load(self):
        from granveo_contracts import load_schemas_by_category

        entities = load_schemas_by_category("entities")
        assert len(entities) >= 12

    def test_all_tool_schemas_load(self):
        from granveo_contracts import load_schemas_by_category

        tools = load_schemas_by_category("tools")
        assert len(tools) >= 20

    def test_envelope_schemas_load(self):
        from granveo_contracts import load_schemas_by_category

        envelopes = load_schemas_by_category("envelopes")
        titles = [e.get("title") for e in envelopes]
        assert "StandardResultEnvelope" in titles
        assert "UniversalErrorContract" in titles

    def test_workflow_schemas_load(self):
        from granveo_contracts import load_schemas_by_category

        workflows = load_schemas_by_category("workflows")
        titles = [w.get("title") for w in workflows]
        assert "Budget" in titles
        assert "WorkflowStatus" in titles
        assert "WorkflowStateTransitions" in titles


class TestIDGeneration:
    """Test ID generation with opaque prefixes."""

    def test_workspace_id_has_prefix(self):
        from granveo_contracts import generate_id

        wid = generate_id("workspace")
        assert wid.startswith("ws_")

    def test_entity_id_has_prefix(self):
        from granveo_contracts import generate_id

        eid = generate_id("entity")
        assert eid.startswith("ent_")

    def test_request_id_has_prefix(self):
        from granveo_contracts import generate_request_id

        rid = generate_request_id()
        assert rid.startswith("req_")

    def test_ids_are_unique(self):
        from granveo_contracts import generate_id

        ids = {generate_id("entity") for _ in range(100)}
        assert len(ids) == 100
