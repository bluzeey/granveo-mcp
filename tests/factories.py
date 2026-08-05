"""factory-boy factories for all Granveo models.

Used by integration, ACL, and retrieval eval tests.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import factory
from factory.django import DjangoModelFactory
from granveo_core.models import (
    Approval,
    Chunk,
    Claim,
    EntityNode,
    Evidence,
    Relation,
    Source,
    SourceVersion,
    StepRun,
    Synthesis,
    WorkflowRun,
    Workspace,
    WorkspaceMembership,
)


def gen_uuid() -> uuid.UUID:
    return uuid.uuid4()


class WorkspaceFactory(DjangoModelFactory):
    class Meta:
        model = Workspace

    id_uuid = factory.LazyFunction(gen_uuid)
    name = factory.Sequence(lambda n: f"Workspace {n}")
    policy = factory.LazyFunction(lambda: {"read_only_research": False})
    residency = None
    revision = 0
    lifecycle_status = "active"


class WorkspaceMembershipFactory(DjangoModelFactory):
    class Meta:
        model = WorkspaceMembership

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace = factory.SubFactory(WorkspaceFactory)
    actor_id = "dev-user"
    role = "editor"
    status = "active"


class SourceFactory(DjangoModelFactory):
    class Meta:
        model = Source

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    type = "url"
    canonical_uri = factory.Sequence(lambda n: f"https://example.com/source-{n}")
    title = factory.Sequence(lambda n: f"Source {n}")
    owner = "Test Owner"
    rights_status = "open"
    status = "active"
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class SourceVersionFactory(DjangoModelFactory):
    class Meta:
        model = SourceVersion

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    source = factory.SubFactory(SourceFactory)
    content_hash = "sha256:abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
    retrieved_at = factory.LazyFunction(lambda: datetime.now(UTC))
    object_key = factory.Sequence(lambda n: f"sources/test-{n}.bin")
    object_size = 1024
    mime_type = "text/html"
    extractor_version = "1.0.0"
    extraction_warnings = []
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class ChunkFactory(DjangoModelFactory):
    class Meta:
        model = Chunk

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    source_version = factory.SubFactory(SourceVersionFactory)
    page = 1
    section = "introduction"
    start_offset = 0
    end_offset = 500
    text = factory.Sequence(
        lambda n: f"This is chunk text content number {n} with some searchable terms."
    )
    text_hash = "sha256:aaaa"
    language = "en"
    extraction_confidence = 0.95
    chunker_version = "1.0.0"
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class EntityNodeFactory(DjangoModelFactory):
    class Meta:
        model = EntityNode

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    canonical_name = factory.Sequence(lambda n: f"Entity {n}")
    type = "person"
    aliases = []
    external_ids = []
    description = "A test entity"
    status = "active"
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class ClaimFactory(DjangoModelFactory):
    class Meta:
        model = Claim

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    normalized_proposition = factory.Sequence(
        lambda n: f"Test claim number {n} states that something is true."
    )
    entity_ids = []
    status = "verified"
    temporal_scope = {}
    extraction_confidence = 0.9
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class EvidenceFactory(DjangoModelFactory):
    class Meta:
        model = Evidence

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    claim = factory.SubFactory(ClaimFactory)
    chunk = factory.SubFactory(ChunkFactory)
    span_start = 0
    span_end = 100
    quotation_hash = "sha256:bbbb"
    quotation_text = "This is the quoted evidence text."
    stance = "supports"
    extractor = "test-extractor-1.0"
    confidence = 0.9
    status = "active"
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class RelationFactory(DjangoModelFactory):
    class Meta:
        model = Relation

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    from_node = factory.SubFactory(EntityNodeFactory)
    to_node = factory.SubFactory(EntityNodeFactory)
    type = "works_for"
    provenance = {"source": "extraction"}
    confidence = 0.85
    status = "accepted"
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class SynthesisFactory(DjangoModelFactory):
    class Meta:
        model = Synthesis

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    title = "Test Synthesis"
    sections = []
    claim_ids = []
    citation_ids = []
    unresolved_issues = []
    version = 1
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class WorkflowRunFactory(DjangoModelFactory):
    class Meta:
        model = WorkflowRun

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    actor_id = "dev-user"
    client_id = "test-client"
    workflow_definition = "conversation_to_graph"
    workflow_definition_version = "1.0.0"
    input_snapshot = {}
    policy_profile = "standard_write"
    state = "PENDING"
    budget = {
        "max_tool_calls": 50,
        "max_cost": 10.0,
        "currency": "USD",
        "tool_calls": 0,
        "observed_cost": 0,
    }
    attempts = 0
    artifacts = []
    partial_artifacts = []
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class StepRunFactory(DjangoModelFactory):
    class Meta:
        model = StepRun

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    workflow_run = factory.SubFactory(WorkflowRunFactory)
    step_name = "extract"
    state = "pending"
    attempts = 0
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


class ApprovalFactory(DjangoModelFactory):
    class Meta:
        model = Approval

    id_uuid = factory.LazyFunction(gen_uuid)
    workspace_id = factory.SelfAttribute("workspace_id_value")
    actor_id = "dev-user"
    scope = "graph_patch"
    diff_hash = "sha256:cccc"
    decision = "pending"
    revision = 0

    class Params:
        workspace_id_value = factory.LazyFunction(gen_uuid)


__all__ = [
    "WorkspaceFactory",
    "WorkspaceMembershipFactory",
    "SourceFactory",
    "SourceVersionFactory",
    "ChunkFactory",
    "EntityNodeFactory",
    "ClaimFactory",
    "EvidenceFactory",
    "RelationFactory",
    "SynthesisFactory",
    "WorkflowRunFactory",
    "StepRunFactory",
    "ApprovalFactory",
]
