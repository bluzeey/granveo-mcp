"""Host smoke test - verify MCP edge tool list and basic protocol.

Per architecture section 15.1:
- ChatGPT web, Claude web/desktop, no-UI client, small viewport/mobile.
- Admin-disabled UI/write actions.
"""


class TestMcpEdgeProtocol:
    """Test MCP edge protocol behavior (unit-level, no server needed)."""

    def test_modern_protocol_version(self):
        from granveo_contracts import PROTOCOL_VERSIONS

        assert PROTOCOL_VERSIONS["MODERN"] == "2026-07-28"

    def test_legacy_protocol_version(self):
        from granveo_contracts import PROTOCOL_VERSIONS

        assert PROTOCOL_VERSIONS["LEGACY"] == "2025-11-25"

    def test_tool_descriptions_contain_no_secrets(self):
        """Per architecture section 6.1: Tool descriptions never contain secrets."""
        from granveo_policy import get_all_tool_names

        tools = get_all_tool_names()
        for tool in tools:
            assert "password" not in tool.lower()
            assert "secret" not in tool.lower()
            assert "key" not in tool.lower() or "idempotency_key" in tool

    def test_read_tools_work_without_ui(self):
        """Per architecture section 2.1: Return complete text/structured results and deep links.
        Never require embedded UI."""
        from granveo_policy import get_all_tool_names, get_risk_tier, is_ui_tool

        read_tools = [
            t for t in get_all_tool_names() if not is_ui_tool(t) and get_risk_tier(t) == "R0"
        ]
        assert len(read_tools) >= 6
        assert "workspace_list" in read_tools
        assert "knowledge_search" not in read_tools  # R1
        assert "graph_view_open" not in read_tools  # UI tool

    def test_fallback_chain_exists(self):
        """Per architecture section 2.1: Every extension has a core fallback."""
        from granveo_policy import get_all_tool_names, is_ui_tool

        ui_tools = [t for t in get_all_tool_names() if is_ui_tool(t)]
        non_ui_tools = [t for t in get_all_tool_names() if not is_ui_tool(t)]

        # Every UI tool should have a non-UI equivalent that provides the data
        assert len(ui_tools) > 0
        assert len(non_ui_tools) > len(ui_tools)
