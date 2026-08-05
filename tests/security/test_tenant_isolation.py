"""Security tests for tenant isolation.

Per architecture section 15.1:
- Cross-tenant IDs, stale ACL cache, search/index leak, task/view handle replay, bulk export.

Per architecture section 11.3:
- Every table and object-store key includes tenant/workspace identity
- Object ACL prefilters retrieval before vector/graph ranking
- Task handles, idempotency keys, approvals, caches, and audit queries are tenant-bound
"""

import pytest

pytestmark = pytest.mark.django_db


class TestTenantIsolation:
    """Test that tenant-scoped models enforce workspace_id filtering."""

    def test_tenant_scoped_manager_filters_by_workspace(self):
        import uuid

        from granveo_core.models import EntityNode

        ws1 = uuid.uuid4()
        ws2 = uuid.uuid4()

        EntityNode.objects.without_tenant_filter().create(
            workspace_id=ws1,
            canonical_name="Entity A",
            type="person",
            status="active",
        )
        EntityNode.objects.without_tenant_filter().create(
            workspace_id=ws2,
            canonical_name="Entity B",
            type="person",
            status="active",
        )

        ws1_entities = EntityNode.objects.for_tenant(ws1).all()
        ws2_entities = EntityNode.objects.for_tenant(ws2).all()

        assert ws1_entities.count() == 1
        assert ws2_entities.count() == 1
        assert ws1_entities.first().canonical_name == "Entity A"
        assert ws2_entities.first().canonical_name == "Entity B"

    def test_cross_tenant_id_cannot_access_other_workspace(self):
        import uuid

        from granveo_core.models import EntityNode

        ws1 = uuid.uuid4()
        ws2 = uuid.uuid4()

        entity = EntityNode.objects.without_tenant_filter().create(
            workspace_id=ws1,
            canonical_name="Secret Entity",
            type="organization",
            status="active",
        )

        ws2_entities = EntityNode.objects.for_tenant(ws2).filter(id_uuid=entity.id_uuid)
        assert ws2_entities.count() == 0

    def test_without_tenant_filter_accesses_all(self):
        import uuid

        from granveo_core.models import EntityNode

        ws1 = uuid.uuid4()
        ws2 = uuid.uuid4()

        EntityNode.objects.without_tenant_filter().create(
            workspace_id=ws1,
            canonical_name="Entity A",
            type="person",
            status="active",
        )
        EntityNode.objects.without_tenant_filter().create(
            workspace_id=ws2,
            canonical_name="Entity B",
            type="person",
            status="active",
        )

        all_entities = EntityNode.objects.without_tenant_filter().all()
        assert all_entities.count() == 2


class TestPolicyEnforcement:
    """Test that policy enforcement blocks unauthorized access."""

    def test_missing_scope_blocks_tool(self):
        from granveo_policy import validate_tool_call

        result = validate_tool_call(
            "knowledge_search",
            {"workspace_id": "ws_test123", "query": "test"},
            granted_scopes=[],
        )
        assert not result.allowed
        assert "Missing required scopes" in (result.reason or "")

    def test_unknown_tool_blocked(self):
        from granveo_policy import validate_tool_call

        result = validate_tool_call(
            "nonexistent_tool",
            {},
            granted_scopes=["granveo:knowledge:read"],
        )
        assert not result.allowed

    def test_write_tool_requires_idempotency_key(self):
        from granveo_policy import validate_tool_call

        result = validate_tool_call(
            "graph_patch_apply",
            {
                "workspace_id": "ws_test123",
                "preview_id": "preview_123",
                "diff_hash": "sha256:" + "a" * 64,
                "if_match_workspace_revision": 1,
            },
            granted_scopes=["granveo:graph:write"],
        )
        assert not result.allowed
        assert "idempotency_key" in (result.reason or "")

    def test_write_tool_requires_revision_precondition(self):
        from granveo_policy import validate_tool_call

        result = validate_tool_call(
            "graph_patch_apply",
            {
                "workspace_id": "ws_test123",
                "preview_id": "preview_123",
                "diff_hash": "sha256:" + "a" * 64,
                "idempotency_key": "key123",
            },
            granted_scopes=["granveo:graph:write"],
        )
        assert not result.allowed
        assert "if_match_workspace_revision" in (result.reason or "")


class TestProvenance:
    """Test provenance and citation helpers."""

    def test_sha256_hash_format(self):
        from granveo_provenance import sha256_hash

        h = sha256_hash(b"test content")
        assert h.startswith("sha256:")
        assert len(h) == 71

    def test_text_fingerprint_normalizes(self):
        from granveo_provenance import text_fingerprint

        fp1 = text_fingerprint("Hello, World!")
        fp2 = text_fingerprint("hello world")
        assert fp1 == fp2

    def test_quote_hash_is_deterministic(self):
        from granveo_provenance import compute_quote_hash

        h1 = compute_quote_hash("The quick brown fox")
        h2 = compute_quote_hash("The quick brown fox")
        h3 = compute_quote_hash("The quick brown fox.")
        assert h1 == h2
        assert h1 != h3

    def test_citation_binds_to_source_version(self):
        from granveo_provenance import build_citation

        citation = build_citation(
            evidence_id="ev_01test",
            source_version_id="sv_01test",
            workspace_id="ws_01test",
            quote="Important evidence text",
            stance="supports",
        )
        assert citation.source_version_id == "sv_01test"
        assert citation.quote_hash is not None
        assert citation.stance == "supports"
        assert "sv_01test" in citation.resource_uri

    def test_broken_citation_detected(self):
        from granveo_provenance import verify_citation

        result = verify_citation(
            evidence_id="ev_01",
            source_version_id="sv_01",
            chunk_id="chk_01",
            expected_text_hash="sha256:aaa",
            actual_text_hash="sha256:bbb",
        )
        assert result is not None
        assert result.is_broken

    def test_valid_citation_passes(self):
        from granveo_provenance import verify_citation

        result = verify_citation(
            evidence_id="ev_01",
            source_version_id="sv_01",
            chunk_id="chk_01",
            expected_text_hash="sha256:aaa",
            actual_text_hash="sha256:aaa",
        )
        assert result is None


class TestWorkflowStateMachine:
    """Test workflow state transitions per Appendix A.5."""

    def test_pending_to_running_allowed(self):
        from granveo_core.models.workflow_state import can_transition

        assert can_transition("PENDING", "RUNNING")

    def test_completed_to_running_blocked(self):
        from granveo_core.models.workflow_state import can_transition

        assert not can_transition("COMPLETED", "RUNNING")

    def test_cancelled_is_terminal(self):
        from granveo_core.models.workflow_state import can_transition

        for target in ["RUNNING", "PENDING", "COMPLETED", "CANCELLED"]:
            assert not can_transition("CANCELLED", target)

    def test_running_to_all_intermediate_states(self):
        from granveo_core.models.workflow_state import can_transition

        for target in [
            "APPROVAL_REQUIRED",
            "INPUT_REQUIRED",
            "CHECKPOINTED",
            "COMPLETED",
            "CANCEL_REQUESTED",
            "BUDGET_EXCEEDED",
            "FAILED",
        ]:
            assert can_transition("RUNNING", target)

    def test_failed_can_retry(self):
        from granveo_core.models.workflow_state import can_transition

        assert can_transition("FAILED", "RUNNING")
        assert can_transition("FAILED", "PENDING")


class TestObservabilityRedaction:
    """Test PII and secret redaction in logs."""

    def test_bearer_token_redacted(self):
        from granveo_observability import redact_value

        result = redact_value("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.test.sig")
        assert "[REDACTED" in result
        assert "eyJhbGci" not in result

    def test_api_key_redacted(self):
        from granveo_observability import redact_value

        result = redact_value("api_key=sk-1234567890abcdef")
        assert "[REDACTED" in result

    def test_email_redacted(self):
        from granveo_observability import redact_value

        result = redact_value("Contact: user@example.com")
        assert "[REDACTED" in result
        assert "user@example.com" not in result

    def test_sensitive_dict_keys_redacted(self):
        from granveo_observability import redact_dict

        result = redact_dict(
            {
                "token": "secret-value",
                "data": {"password": "pass123", "safe": "ok"},
            }
        )
        assert result["token"] == "[REDACTED]"
        assert result["data"]["password"] == "[REDACTED]"
        assert result["data"]["safe"] == "ok"
