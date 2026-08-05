from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from django.utils import timezone
from granveo_core.models import (
    Chunk,
    Claim,
    EntityNode,
    Evidence,
    Relation,
    Source,
    SourceVersion,
    WorkflowRun,
)

from tests.factories import WorkspaceFactory, WorkspaceMembershipFactory

pytestmark = pytest.mark.django_db


ACTOR_ID = "http://localhost:8080/realms/granveo:dev-user"


def internal_headers(workspace_id: str | None = None) -> dict[str, str]:
    headers = {
        "HTTP_X_GRANVEO_ACTOR_ID": ACTOR_ID,
        "HTTP_X_GRANVEO_ISSUER": "http://localhost:8080/realms/granveo",
        "HTTP_X_GRANVEO_SCOPES": "granveo:workspace:list,granveo:knowledge:read",
        "HTTP_X_REQUEST_ID": "req_test_phase1",
    }
    if workspace_id:
        headers["HTTP_X_GRANVEO_WORKSPACE"] = workspace_id
    return headers


def test_workspace_list_returns_only_actor_workspaces(client):
    ws_allowed = WorkspaceFactory(name="Allowed Workspace")
    ws_other = WorkspaceFactory(name="Other Workspace")
    WorkspaceMembershipFactory(workspace=ws_allowed, actor_id=ACTOR_ID, status="active")
    WorkspaceMembershipFactory(workspace=ws_other, actor_id="other-user", status="active")

    response = client.get("/api/workspaces", **internal_headers())

    assert response.status_code == 200
    payload = response.json()
    assert payload["request_id"] == "req_test_phase1"
    assert payload["workspace_id"] is None
    assert len(payload["data"]["items"]) == 1
    assert payload["data"]["items"][0]["id"] == ws_allowed.id_str
    assert payload["data"]["items"][0]["name"] == "Allowed Workspace"


def test_node_get_returns_node_and_neighborhood_counts(client):
    ws = WorkspaceFactory()
    node_a = EntityNode.objects.create(
        workspace_id=ws.id_uuid,
        canonical_name="Node A",
        type="person",
        aliases=[],
        external_ids=[],
        status="active",
    )
    node_b = EntityNode.objects.create(
        workspace_id=ws.id_uuid,
        canonical_name="Node B",
        type="organization",
        aliases=[],
        external_ids=[],
        status="active",
    )
    Relation.objects.create(
        workspace_id=ws.id_uuid,
        from_node=node_a,
        to_node=node_b,
        type="works_for",
        provenance={"source": "user"},
        status="accepted",
    )

    response = client.get(
        f"/api/nodes/{node_a.id_str}",
        **internal_headers(f"ws_{ws.id_uuid.hex}"),
        QUERY_STRING=f"workspace_id=ws_{ws.id_uuid.hex}",
    )

    assert response.status_code == 200
    node = response.json()["data"]["node"]
    assert node["id"] == node_a.id_str
    assert node["canonical_name"] == "Node A"
    assert node["neighborhood_counts"]["outgoing_accepted"] == 1
    assert node["neighborhood_counts"]["incoming_accepted"] == 0


def test_graph_neighborhood_returns_bounded_graph(client):
    ws = WorkspaceFactory()
    node_a = EntityNode.objects.create(
        workspace_id=ws.id_uuid,
        canonical_name="Node A",
        type="person",
        aliases=[],
        external_ids=[],
        status="active",
    )
    node_b = EntityNode.objects.create(
        workspace_id=ws.id_uuid,
        canonical_name="Node B",
        type="organization",
        aliases=[],
        external_ids=[],
        status="active",
    )
    Relation.objects.create(
        workspace_id=ws.id_uuid,
        from_node=node_a,
        to_node=node_b,
        type="works_for",
        provenance={"source": "user"},
        status="accepted",
    )

    response = client.post(
        "/api/graph/neighborhood",
        data=json.dumps(
            {
                "workspace_id": f"ws_{ws.id_uuid.hex}",
                "seed_node_ids": [node_a.id_str],
                "max_depth": 1,
                "max_nodes": 10,
            }
        ),
        content_type="application/json",
        **internal_headers(f"ws_{ws.id_uuid.hex}"),
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["nodes"]) == 2
    assert len(data["edges"]) == 1
    assert data["truncated"] is False


def test_source_read_returns_chunk_text(client):
    ws = WorkspaceFactory()
    source = Source.objects.create(
        workspace_id=ws.id_uuid,
        type="url",
        canonical_uri="https://example.com/source",
        title="Source",
        rights_status="open",
        status="active",
    )
    sv = SourceVersion.objects.create(
        workspace_id=ws.id_uuid,
        source=source,
        content_hash="sha256:" + "a" * 64,
        retrieved_at=timezone.now(),
        object_key="sources/test.bin",
        extractor_version="1.0.0",
    )
    Chunk.objects.create(
        workspace_id=ws.id_uuid,
        source_version=sv,
        page=1,
        section="intro",
        start_offset=0,
        end_offset=20,
        text="Phase one source text",
        text_hash="sha256:" + "b" * 64,
        language="en",
        chunker_version="1.0.0",
    )

    response = client.get(
        f"/api/sources/{sv.id_str}/read",
        **internal_headers(f"ws_{ws.id_uuid.hex}"),
        QUERY_STRING=f"workspace_id=ws_{ws.id_uuid.hex}&max_chars=50",
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["source_version_id"] == sv.id_str
    assert "Phase one source text" in data["text"]
    assert data["total_chars"] > 0
    assert len(data["chunks"]) == 1


def test_claim_evidence_groups_by_stance(client):
    ws = WorkspaceFactory()
    source = Source.objects.create(
        workspace_id=ws.id_uuid,
        type="url",
        canonical_uri="https://example.com/source",
        title="Source",
        rights_status="open",
        status="active",
    )
    sv = SourceVersion.objects.create(
        workspace_id=ws.id_uuid,
        source=source,
        content_hash="sha256:" + "a" * 64,
        retrieved_at=timezone.now(),
        object_key="sources/test.bin",
        extractor_version="1.0.0",
    )
    chunk = Chunk.objects.create(
        workspace_id=ws.id_uuid,
        source_version=sv,
        start_offset=0,
        end_offset=20,
        text="Evidence text",
        text_hash="sha256:" + "b" * 64,
        chunker_version="1.0.0",
    )
    claim = Claim.objects.create(
        workspace_id=ws.id_uuid,
        normalized_proposition="A test claim",
        entity_ids=[],
        status="verified",
    )
    Evidence.objects.create(
        workspace_id=ws.id_uuid,
        claim=claim,
        chunk=chunk,
        span_start=0,
        span_end=10,
        quotation_hash="sha256:" + "c" * 64,
        stance="supports",
        extractor="test",
        status="active",
    )

    response = client.post(
        "/api/claims/evidence",
        data=json.dumps(
            {
                "workspace_id": f"ws_{ws.id_uuid.hex}",
                "claim_ids": [claim.id_str],
            }
        ),
        content_type="application/json",
        **internal_headers(f"ws_{ws.id_uuid.hex}"),
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["evidence"]) == 1
    assert len(data["grouped"]["supports"]) == 1
    assert data["grouped"]["contradicts"] == []


def test_source_ingest_status_returns_chunk_count(client):
    ws = WorkspaceFactory()
    source = Source.objects.create(
        workspace_id=ws.id_uuid,
        type="url",
        canonical_uri="https://example.com/source",
        title="Source",
        rights_status="open",
        status="active",
    )
    sv = SourceVersion.objects.create(
        workspace_id=ws.id_uuid,
        source=source,
        content_hash="sha256:" + "a" * 64,
        retrieved_at=timezone.now(),
        object_key="sources/test.bin",
        extractor_version="1.0.0",
        extraction_warnings=["minor warning"],
    )
    Chunk.objects.create(
        workspace_id=ws.id_uuid,
        source_version=sv,
        start_offset=0,
        end_offset=20,
        text="Evidence text",
        text_hash="sha256:" + "b" * 64,
        chunker_version="1.0.0",
    )

    response = client.get(
        f"/api/sources/{sv.id_str}/ingest-status",
        **internal_headers(f"ws_{ws.id_uuid.hex}"),
        QUERY_STRING=f"workspace_id=ws_{ws.id_uuid.hex}",
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["source_version_id"] == sv.id_str
    assert data["chunk_count"] == 1
    assert data["status"] == "completed"


def test_workflow_status_returns_state_and_progress(client):
    ws = WorkspaceFactory()
    run = WorkflowRun.objects.create(
        workspace_id=ws.id_uuid,
        actor_id=ACTOR_ID,
        client_id="test-client",
        workflow_definition="conversation_to_graph",
        workflow_definition_version="1.0.0",
        input_snapshot={},
        policy_profile="standard_write",
        state="RUNNING",
        budget={"tool_calls": 3, "max_tool_calls": 10, "observed_cost": 1.25, "currency": "USD"},
    )

    response = client.get(
        f"/api/workflows/{run.id_str}/status",
        **internal_headers(f"ws_{ws.id_uuid.hex}"),
        QUERY_STRING=f"workspace_id=ws_{ws.id_uuid.hex}",
    )

    assert response.status_code == 200
    workflow = response.json()["data"]["workflow"]
    assert workflow["run_id"] == run.id_str
    assert workflow["state"] == "RUNNING"
    assert workflow["budget"]["tool_calls"] == 3


def test_knowledge_search_endpoint_wraps_hybrid_results(client, monkeypatch):
    ws = WorkspaceFactory()

    fake_result = SimpleNamespace(
        chunk_id="chk_123",
        source_version_id="sv_123",
        text="A matching snippet",
        page=1,
        section="intro",
        start_offset=0,
        end_offset=17,
        text_hash="sha256:" + "d" * 64,
        score_components={"final": 0.91, "lexical": 0.9},
    )

    def fake_hybrid_search(*args, **kwargs):
        return [fake_result], [], None, 7

    monkeypatch.setattr("granveo_core.api.views.hybrid_search", fake_hybrid_search)

    response = client.post(
        "/api/knowledge/search",
        data=json.dumps({"workspace_id": f"ws_{ws.id_uuid.hex}", "query": "matching"}),
        content_type="application/json",
        **internal_headers(f"ws_{ws.id_uuid.hex}"),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["workspace_id"] == f"ws_{ws.id_uuid.hex}"
    assert payload["index_revision"] == 7
    assert payload["data"]["items"][0]["chunk_id"] == "chk_123"
    assert payload["citations"][0]["source_version_id"] == "sv_123"
